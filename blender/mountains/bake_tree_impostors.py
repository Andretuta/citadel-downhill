# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "scipy", "pillow>=10.1", "wgpu==0.33.0"]
# ///
"""Bake the four-tree Spruce_Copse from the alpine GLB.

Run: python -B blender/mountains/bake_tree_impostors.py
With an isolated dependency environment: uv run blender/mountains/bake_tree_impostors.py
Requires Blender 5.3 / Cycles OptiX and system Python with NumPy, SciPy,
Pillow and wgpu (tested with 0.33). BLENDER_PATH and IMPOSTOR_PYTHON can
override the executables.
Blender's -b -P entry point also works.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parents[1] / 'public/assets'
SOURCE = ASSETS / 'models/pine_ridge_trees.glb'
OUTPUT = ASSETS / 'impostors'
REVIEW = HERE / 'review_tree_impostor.png'
PREFIX = 'pine_impostor_'
REFERENCE = HERE.parent / 'experiments/citadel_impostor'
sys.dont_write_bytecode = True
sys.path.insert(0, str(REFERENCE))
GRID, CELL, SS = 8, 256, 4
STAND = 'Spruce_Copse'
SUN = np.array([-.48, .74, .47])
SUN /= np.linalg.norm(SUN)
AMBIENT, KEY = [.74, .75, .77], [.61, .58, .51]
# Coordinates in the 0..7 frame lattice. First camera is a triangle centroid
# between two horizon views and one elevated view. The others cover the reverse
# side and the zenith region. None is used in the atlas.
CHECKS = [(6+2/3, 3+2/3), (.24, 2.43), (3.37, 3.78)]


def unit(vec):
    return vec / np.maximum(np.linalg.norm(vec, axis=-1, keepdims=True), 1e-12)


def decode(grid_xy):
    a, b = 2*np.asarray(grid_xy)/(GRID-1) - 1
    return unit(np.array([(a+b)/2, 1-max(abs(a), abs(b)), (a-b)/2]))


def encode(direction):
    x, y, z = direction
    norm = abs(x) + max(0., y) + abs(z)
    if norm < 1e-12:  # Directly below the stand, choose the +Z horizon view.
        return np.array([GRID-1., 0.])
    p = np.array([x+z, x-z]) / norm
    return (.5 + .5*p)*(GRID-1)


def basis(out):
    # Same azimuth and vertical orientation as the citadel baker.
    right = unit(np.array([out[2], 0., -out[0]])) if np.hypot(out[0], out[2]) > 1e-8 else np.array([1., 0., 0.])
    return right, np.cross(out, right), out


def triangle(direction):
    g = np.clip(encode(direction), 0, GRID-1)
    i, j = np.minimum(np.floor(g).astype(int), GRID-2)
    x, y = g - [i, j]
    if x+y <= 1:
        corners = [(0, 0, 1-x-y), (1, 0, x), (0, 1, y)]
    else:
        corners = [(1, 1, x+y-1), (0, 1, 1-x), (1, 0, 1-y)]
    return [(int((j+dy)*GRID+i+dx), float(w)) for dx, dy, w in corners]


def linear(srgb):
    x = np.asarray(srgb)/255.
    return np.where(x <= .04045, x/12.92, ((x+.055)/1.055)**2.4)


def box_average(frame, size):
    factor = frame.shape[0]//size
    return frame.reshape(size, factor, size, factor, *frame.shape[2:]).mean(axis=(1, 3))


def subpixels(a):
    return a.reshape(CELL, SS, CELL, SS, *a.shape[2:]).swapaxes(1, 2).reshape(CELL, CELL, SS*SS, *a.shape[2:])


def check_rays(scene, center, radius, width, axes, combined, depths):
    """Check decoded axial metres against independent mesh intersections."""
    import bpy
    from bake_impostor import blender_xyz

    right, up, out = axes
    stable = combined[..., 3] == 1
    for shift, axis in [(1, 0), (-1, 0), (1, 1), (-1, 1)]:
        stable &= abs(depths - np.roll(depths, shift, axis)) < .008
    ys, xs = np.nonzero(stable)
    deps = bpy.context.evaluated_depsgraph_get()
    errors = []
    for idx in np.linspace(0, len(xs)-1, min(40, len(xs)), dtype=int):
        y, x = ys[idx], xs[idx]
        start = center+3*radius*out+width*(((x+.5)/CELL-.5)*right+(.5-(y+.5)/CELL)*up)
        ok, pos, *_ = scene.ray_cast(deps, blender_xyz(start), -blender_xyz(out))
        if ok:
            measured = (pos-blender_xyz(center)).dot(blender_xyz(out))
            errors.append(abs(measured - (1-2*depths[y, x])*radius))
    if len(errors) < 10 or np.median(errors) > width/CELL:
        raise ValueError(f'Baked axial depth disagrees with mesh ray casts: {len(errors)} hits, errors {errors}')
    return {'rays': len(errors), 'median_abs_axial_error_m': float(np.median(errors))}


def material(obj, layer):
    """Map authored pigment UV and vertex AO into the requested foliage palette."""
    import bpy
    from bake_impostor import blender_xyz

    mesh = obj.data
    n = len(mesh.loops)
    uv = np.empty((n, 2), 'f4')
    mesh.uv_layers.active.data.foreach_get('uv', uv.ravel())
    ao_attr = mesh.color_attributes.active_color
    ao = np.empty((len(ao_attr.data), 4), 'f4')
    ao_attr.data.foreach_get('color', ao.ravel())
    if ao_attr.domain == 'POINT':
        indices = np.empty(n, 'i4')
        mesh.loops.foreach_get('vertex_index', indices)
        ao = ao[indices]
    bark = uv[:, 1] > .5
    if not bark.any() or bark.all():
        raise ValueError('Expected the two authored bark/foliage pigment rows')
    pigment = np.clip(.82*uv[:, 0] + .52*(ao[:, 0]-.70), 0, 1)[:, None]
    low = np.where(bark[:, None], [48, 34, 23], [38, 72, 20])
    high = np.where(bark[:, None], [77, 56, 36], [70, 115, 34])
    rgba = np.ones((n, 4), 'f4')
    rgba[:, :3] = linear(low) + pigment*(linear(high) - linear(low))
    attr = mesh.color_attributes.new('ImpostorPigment', 'FLOAT_COLOR', 'CORNER')
    attr.data.foreach_set('color', rgba.ravel())
    mat = mesh.materials[0]
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    color = nodes.new('ShaderNodeVertexColor')
    color.layer_name = attr.name
    geo = nodes.new('ShaderNodeNewGeometry')
    emit = nodes.new('ShaderNodeEmission')
    link(emit.outputs[0], next(node for node in nodes if node.type == 'OUTPUT_MATERIAL').inputs['Surface'])
    link(color.outputs['Color'], emit.inputs['Color'])
    for name, socket, kind in [('MappedNormal', 'Normal', 'COLOR'), ('AxialDepth', 'Position', 'VALUE')]:
        aov = layer.aovs.add()
        aov.name, aov.type = name, kind
        output = nodes.new('ShaderNodeOutputAOV')
        output.aov_name = name
        math_node = nodes.new('ShaderNodeVectorMath')
        link(geo.outputs[socket], math_node.inputs[0])
        if kind == 'COLOR':
            math_node.operation = 'MULTIPLY_ADD'
            math_node.inputs[1].default_value = (.5, .5, .5)
            math_node.inputs[2].default_value = (.5, .5, .5)
            link(math_node.outputs['Vector'], output.inputs['Color'])
        else:
            math_node.operation = 'DOT_PRODUCT'
            shift = nodes.new('ShaderNodeMath')
            shift.operation = 'ADD'
            link(math_node.outputs['Value'], shift.inputs[0])
            link(shift.outputs[0], output.inputs['Value'])
            axis = math_node.inputs[1]
            bias = shift.inputs[1]
    # The held-out mesh renders light the original triangles inside Cycles.
    dot = nodes.new('ShaderNodeVectorMath')
    dot.operation = 'DOT_PRODUCT'
    link(geo.outputs['Normal'], dot.inputs[0])
    dot.inputs[1].default_value = blender_xyz(SUN)
    clamp = nodes.new('ShaderNodeMath')
    clamp.operation = 'MAXIMUM'
    clamp.inputs[1].default_value = 0
    link(dot.outputs['Value'], clamp.inputs[0])
    light = nodes.new('ShaderNodeVectorMath')
    light.operation = 'MULTIPLY_ADD'
    link(clamp.outputs[0], light.inputs[0])
    light.inputs[1].default_value, light.inputs[2].default_value = KEY, AMBIENT
    shade = nodes.new('ShaderNodeVectorMath')
    shade.operation = 'MULTIPLY'
    link(light.outputs[0], shade.inputs[0])
    link(color.outputs['Color'], shade.inputs[1])
    return axis, bias, lambda: link(shade.outputs[0], emit.inputs['Color'])


def capture(folder):
    import bpy
    import OpenImageIO as oiio
    from bake_impostor import blender_xyz, orient, y_up

    sha = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(SOURCE))
    scene = bpy.context.scene
    obj = bpy.data.objects[STAND]
    for other in scene.objects:
        other.hide_viewport = other.hide_render = other != obj
    # Remove only the GLB display placement, in memory. Keep the ground pivot.
    obj.location = (0, 0, 0)
    bpy.context.view_layer.update()
    xyz = np.empty((len(obj.data.vertices), 3), 'f4')
    obj.data.vertices.foreach_get('co', xyz.ravel())
    pts = y_up(xyz @ np.array(obj.matrix_world)[:3, :3].T)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    center = (lo+hi)/2
    radius = float(np.linalg.norm(pts-center, axis=1).max())
    width = 2*radius/(1-16/CELL)  # at least 8 clear texels per side, any direction
    obj.data.calc_loop_triangles()
    axis, bias, enable_light = material(obj, scene.view_layers[0])
    scene.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'OPTIX'
    prefs.refresh_devices()
    for device in prefs.devices:
        device.use = device.type == 'OPTIX'
    gpu = [d.name for d in prefs.devices if d.use]
    if not gpu:
        raise RuntimeError('An OptiX GPU is required')
    scene.cycles.device = 'GPU'
    scene.cycles.samples = 1  # one surface per subpixel for matching normal and depth
    scene.cycles.use_adaptive_sampling = scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 0
    scene.cycles.pixel_filter_type = 'BOX'
    scene.render.film_transparent = scene.render.use_persistent_data = True
    scene.render.image_settings.media_type = 'MULTI_LAYER_IMAGE'
    scene.render.image_settings.file_format = 'OPEN_EXR_MULTILAYER'
    scene.render.image_settings.use_exr_interleave = True
    scene.render.image_settings.color_depth = '32'
    scene.render.image_settings.exr_codec = 'NONE'
    scene.render.resolution_x = scene.render.resolution_y = CELL*SS
    scene.render.resolution_percentage = 100
    path = folder/'frame.exr'
    scene.render.filepath = str(path)

    def render():
        bpy.ops.render.render(write_still=True)
        src = oiio.ImageInput.open(str(path))
        try:
            names = list(src.spec().channelnames)
            frame = src.read_image(oiio.FLOAT)
        finally:
            src.close()

        def channels(suffixes):
            return frame[..., [next(k for k, name in enumerate(names) if name.endswith('.'+s)) for s in suffixes]]

        return (channels(['Combined.'+k for k in 'RGBA']),
                channels(['MappedNormal.'+k for k in 'RGB']), channels(['AxialDepth.X'])[..., 0])

    camera = bpy.data.cameras.new('Capture')
    cam = bpy.data.objects.new('Capture', camera)
    scene.collection.objects.link(cam)
    scene.camera = cam
    camera.clip_start, camera.clip_end = .01, 100*radius
    camera.type, camera.ortho_scale = 'ORTHO', width
    meta = {
        'source': SOURCE.name, 'source_sha256': sha, 'source_node': STAND,
        'trees_per_instance': int(obj['trees']), 'source_triangles': len(obj.data.loop_triangles),
        'baker': bpy.app.version_string, 'optix': gpu,
        'axes': 'glTF local metres, Y up; outward points from center toward camera',
        'pivot': [0, 0, 0], 'center': center.tolist(), 'radius': radius,
        'bounds': {'min': lo.tolist(), 'max': hi.tolist()}, 'width': width,
        'grid': [GRID, GRID], 'cell_px': CELL, 'atlas_px': [CELL*GRID]*2,
        'atlas_origin': 'top left; view index = row * 8 + column; texture flipY = false',
        'mapping': {
            'type': 'upper-hemisphere octahedral', 'endpoint_samples': True,
            'encode': 'L=abs(x)+max(y,0)+abs(z); gridXY=7*(0.5+0.5*(x+z,x-z)/L). At nadir use the +Z horizon tile (7,0).',
            'decode': '(a,b)=2*gridXY/7-1; outward=normalize(((a+b)/2,1-max(abs(a),abs(b)),(a-b)/2))',
            'triangle': 'ij=min(floor(gridXY),6); (s,t)=gridXY-ij. If s+t<=1 use 00,10,01 with weights 1-s-t,s,t. Else use 11,01,10 with weights s+t-1,1-s,1-t.',
        },
        'projection': 'p=P-center; cellUV=0.5+(dot(p,right),-dot(p,up))/width; atlasUV=(tile+cellUV)/8',
        'depth': 'A=(1-dot(P-center,outward)/radius)/2; zero front, one back; orthographic axial metres=(1-2*A)*radius',
        'color_format': 'RGBA8 straight sRGB albedo, linear coverage; foliage #264814 to #467322; bark #302217 to #4d3824',
        'geometry_format': 'linear RGBA8 UNORM; RGB=0.5+0.5*normal (glTF Y-up); A=depth, never opacity',
        'sampling': 'Decode both PNGs without alpha premultiplication or browser color conversion. Bind albedo as rgba8unorm-srgb, geometry as rgba8unorm. Clamp to texel centers within the tile; nearest base-level depth, normalize filtered normals. For color mips use tile-local filtering or cap ordinary atlas LOD at 3 (8 texel gutter).',
        'supersampling': {'spatial': [SS, SS], 'cycles_samples_per_subpixel': 1, 'filter': 'box'},
        'dilation': 'nearest covered texel in same tile, including hidden color, normal and depth; source coverage retained',
        'strips': 'eight equal-height top-down bands; strip_intervals=[left,right) normalized to tile width; null if empty; strip_depth_range=[min,max] of stored alpha depth',
        'views': [], 'review': {'sun': SUN.tolist(), 'ambient': AMBIENT, 'key': KEY, 'cameras': []},
    }
    for j in range(GRID):
        for i in range(GRID):
            right, up, out = basis(decode([i, j]))
            orient(cam, center + 3*radius*out, right, up, out)
            axis.default_value = blender_xyz(-out/(2*radius))
            bias.default_value = .5 + float(center @ out)/(2*radius)
            rgba, encoded, depth = render()
            # One representative covered subpixel nearest the tile pixel's center
            # keeps RGB normal and axial depth on the same physical branch.
            alpha = rgba[..., 3]
            sub = np.arange(SS) - (SS-1)/2
            distance = sub[:, None]**2 + sub[None, :]**2
            pick = np.argmin(np.where(subpixels(alpha) > .5, distance.ravel(), np.inf), axis=2)
            yy, xx = np.ogrid[:CELL, :CELL]
            normal = y_up(2*subpixels(encoded)[yy, xx, pick] - 1)
            d = subpixels(depth)[yy, xx, pick]
            combined = box_average(rgba, CELL)
            hit = combined[..., 3] > 0
            if not hit.any() or not np.all((d[hit] >= 0) & (d[hit] <= 1)):
                raise ValueError(f'Invalid surface depth at {i},{j}')
            np.savez(folder/f'cell{j*GRID+i}.npz', color=combined, normal=normal, depth=d)
            check = check_rays(scene, center, radius, width, (right, up, out), combined, d)
            meta['views'].append({'tile': [i, j], 'right': right.tolist(), 'up': up.tolist(),
                                  'outward': out.tolist(), 'offset': [0, 0], 'width': width, 'depth_check': check})
            print(f'Captured tile {i},{j}', flush=True)

    enable_light()
    camera.type, camera.sensor_fit = 'PERSP', 'HORIZONTAL'
    distance = 22*radius
    camera.lens = camera.sensor_width*distance/width
    for k, grid_xy in enumerate(CHECKS):
        right, up, out = basis(decode(grid_xy))
        orient(cam, center+distance*out, right, up, out)
        rgba, _, _ = render()
        np.save(folder/f'truth{k}.npy', box_average(rgba, CELL))
        meta['review']['cameras'].append({'grid_xy': grid_xy, 'outward': out.tolist(),
                                         'distance': distance, 'width': width, 'triangle': triangle(out)})
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != sha:
        raise RuntimeError('Source changed during capture')
    (folder/'capture.json').write_text(json.dumps(meta), encoding='utf8')


def assemble(folder, meta):
    from atlas_io import srgb
    from PIL import Image, PngImagePlugin
    from scipy.ndimage import distance_transform_edt

    color = np.empty((CELL*GRID, CELL*GRID, 4), 'u1')
    geom = np.empty_like(color)
    min_gutter = CELL
    for idx, view in enumerate(meta['views']):
        i, j = view['tile']
        tile = np.s_[j*CELL:(j+1)*CELL, i*CELL:(i+1)*CELL]
        with np.load(folder/f'cell{idx}.npz') as data:
            combined, normal, depth = [data[k] for k in ('color', 'normal', 'depth')]
        a = combined[..., 3]
        hit = a > 0
        nearest = tuple(distance_transform_edt(~hit, return_distances=False, return_indices=True))
        straight = combined[..., :3] / np.maximum(a[..., None], 1e-8)
        color[tile][..., :3] = np.rint(255*srgb(straight[nearest])).astype('u1')
        color[tile][..., 3] = np.rint(255*a).astype('u1')
        if not np.allclose(np.linalg.norm(normal[hit], axis=-1), 1., atol=1e-3):
            raise ValueError(f'Invalid normal in {view["tile"]}')
        geom[tile][..., :3] = np.rint(255*(unit(normal[nearest])*.5+.5).clip(0, 1)).astype('u1')
        geom[tile][..., 3] = np.rint(255*depth[nearest]).astype('u1')
        if (not np.array_equal(geom[tile], geom[tile][nearest])
                or not np.array_equal(color[tile][..., :3], color[tile][nearest][..., :3])):
            raise ValueError(f'Dilation mismatch in {view["tile"]}')
        y, x = np.nonzero(hit)
        min_gutter = min(min_gutter, int(min(y.min(), x.min(), CELL-1-x.max(), CELL-1-y.max())))
        intervals, depth_ranges = [], []
        for band, z in zip(np.array_split(hit, 8), np.array_split(geom[tile][..., 3], 8)):
            occupied = np.flatnonzero(band.any(axis=0))
            intervals.append([occupied[0]/CELL, (occupied[-1]+1)/CELL] if occupied.size else None)
            depth_ranges.append([float(z[band].min()/255), float(z[band].max()/255)] if occupied.size else None)
        view.update(strip_intervals=intervals, strip_depth_range=depth_ranges, coverage_fraction=float(a.mean()))
        if not np.allclose(encode(decode([i, j])), [i, j]):
            raise ValueError('Octahedral round-trip failed')
    if min_gutter < 8:
        raise ValueError(f'Only {min_gutter} texels of gutter')
    meta['min_clear_gutter_px'] = min_gutter
    meta['textures'] = {'albedo_alpha': PREFIX+'albedo_alpha.png', 'normal_depth': PREFIX+'normal_depth.png'}
    srgb_chunk = PngImagePlugin.PngInfo()
    srgb_chunk.add(b'sRGB', bytes([0]))
    for key, pixels, info in [('albedo_alpha', color, srgb_chunk), ('normal_depth', geom, None)]:
        path = folder/meta['textures'][key]
        Image.fromarray(pixels).save(path, pnginfo=info, compress_level=9)
        with Image.open(path) as png:
            decoded = np.asarray(png)
            if png.mode != 'RGBA' or not np.array_equal(pixels, decoded):
                raise ValueError(f'PNG roundtrip failed for {key}')


def gpu_review(folder, meta):
    """Exercise the verified citadel ray tracer on the two reloaded shipping PNGs."""
    import wgpu
    from PIL import Image

    adapter = wgpu.gpu.request_adapter_sync(power_preference='high-performance')
    if adapter.info['adapter_type'].lower() == 'cpu':
        raise RuntimeError('A hardware WebGPU adapter is required for verification')
    dev = adapter.request_device_sync()
    bindings = []
    for key, fmt in [('albedo_alpha', 'rgba8unorm-srgb'), ('normal_depth', 'rgba8unorm')]:
        with Image.open(folder/meta['textures'][key]) as png:
            tex = dev.create_texture(size=(*png.size, 1), format=fmt,
                                     usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST)
            dev.queue.write_texture({'texture': tex}, png.tobytes(), {'bytes_per_row': png.width*4}, tex.size)
        bindings.append({'binding': len(bindings), 'resource': tex.create_view()})
    bindings.append({'binding': 2, 'resource': dev.create_sampler(min_filter='linear', mag_filter='linear')})
    side = dev.create_buffer(size=16, usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST)
    bindings.append({'binding': 3, 'resource': {'buffer': side}})
    ref_shader = (REFERENCE/'reproject.wgsl').read_text(encoding='utf8')
    if ref_shader.count('f32(4 * CELL)') != 1:
        raise ValueError('Reference shader atlas layout changed')
    shader = ref_shader.replace('f32(4 * CELL)', f'f32({GRID} * CELL)')
    entry = """
@group(0) @binding(0) var colorAtlas: texture_2d<f32>;
@group(0) @binding(1) var geometryAtlas: texture_2d<f32>;
@group(0) @binding(2) var linearSampler: sampler;
@group(0) @binding(3) var<uniform> frameSide: f32;
@vertex fn vs(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f {
    let xy = array(vec2f(-1,-1), vec2f(3,-1), vec2f(-1,3));
    return vec4f(xy[i], 0, 1);
}
@fragment fn fs(@builtin(position) p: vec4f) -> @location(0) vec4f {
    return compareImpostor(colorAtlas, geometryAtlas, linearSampler, p.xy*OUTPUT_SIZE/frameSide, true);
}
"""
    def vec3(v):
        return 'vec3f('+','.join(f'{x:.10f}' for x in v)+')'

    meta['review']['gpu'] = adapter.info['device']
    meta['review']['shader'] = 'citadel_impostor/reproject.wgsl, three depth-tested sources; level zero'
    frames = []
    for camera in meta['review']['cameras']:
        right, up, out = basis(np.array(camera['outward']))
        views = []
        for idx, weight in camera['triangle']:
            v = meta['views'][idx]
            i, j = v['tile']
            args = [vec3(v[k]) for k in ('right', 'up', 'outward')]
            args += ['vec2f(0)', f'{v["width"]:.10f}', f'vec2i({i},{j})', f'{weight:.10f}']
            views.append('Capture('+','.join(args)+')')
        constants = [f'const CELL: i32 = {CELL};', 'const MISS: f32 = 1e9;',
                     'const VIEWS = array<Capture,3>('+','.join(views)+');']
        for k, v in [('VIEW_RIGHT', right), ('VIEW_UP', up), ('VIEW_OUT', out),
                     ('SUN', SUN), ('AMBIENT', AMBIENT), ('KEY', KEY)]:
            constants.append(f'const {k} = {vec3(v)};')
        for k, v in [('DISTANCE', camera['distance']), ('RADIUS', meta['radius']),
                     ('PLANE_WIDTH', camera['width']), ('OUTPUT_SIZE', CELL)]:
            constants.append(f'const {k} = {v:.10f};')
        module = dev.create_shader_module(code=shader.replace('/* REVIEW_CONSTANTS */', '\n'.join(constants))+entry)
        pipeline = dev.create_render_pipeline(layout='auto', vertex={'module': module, 'entry_point': 'vs'},
                                              fragment={'module': module, 'entry_point': 'fs',
                                                        'targets': [{'format': 'rgba16float'}]})
        group = dev.create_bind_group(layout=pipeline.get_bind_group_layout(0), entries=bindings)
        results = []
        for n in (CELL*2, 32):
            dev.queue.write_buffer(side, 0, np.array([n], 'f4'))
            target = dev.create_texture(size=(n, n, 1), format='rgba16float',
                                        usage=wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.COPY_SRC)
            encoder = dev.create_command_encoder()
            draw = encoder.begin_render_pass(color_attachments=[{'view': target.create_view(), 'load_op': 'clear',
                                                                  'store_op': 'store', 'clear_value': (0, 0, 0, 0)}])
            draw.set_pipeline(pipeline)
            draw.set_bind_group(0, group)
            draw.draw(3)
            draw.end()
            dev.queue.submit([encoder.finish()])
            raw = dev.queue.read_texture({'texture': target}, {'bytes_per_row': n*8}, (n, n, 1))
            rgba = np.frombuffer(raw, '<f2').astype('f4').reshape(n, n, 4)
            if not np.all(np.isfinite(rgba)) or rgba[..., 3].max() < .95:
                raise ValueError('Invalid WebGPU reprojection')
            results.append(box_average(rgba, min(CELL, n)))
            target.destroy()
        frames.append(results)
    return frames


def score(truth, repro):
    from scipy.ndimage import distance_transform_edt

    a, b = truth[..., 3] >= .5, repro[..., 3] >= .5
    union = a | b
    distance = distance_transform_edt(~a)
    return {'silhouette_IoU': round(float((a & b).sum()/union.sum()), 5),
            'excess_opaque_pixels': int((b & ~a).sum()), 'missing_opaque_pixels': int((a & ~b).sum()),
            'excess_opaque_pixels_over_2px_from_mesh': int((b & (distance > 2)).sum()),
            'reference_opaque_pixels': int(a.sum())}


def far_instances(meta, directions, distances, screens, pixels):
    """Project the three source strip volumes into conservative target strips."""
    from itertools import product

    boxes = np.zeros((GRID*GRID, 8, 8, 3))
    occupied = np.zeros((GRID*GRID, 8), dtype=bool)
    w, r = meta['width'], meta['radius']
    for k, v in enumerate(meta['views']):
        right, up, out = [np.array(v[key]) for key in ('right', 'up', 'outward')]
        for b, (uv, depth) in enumerate(zip(v['strip_intervals'], v['strip_depth_range'])):
            if uv is None:
                continue
            occupied[k, b] = True
            # A far fragment samples a color mip up to level 3. Include its support.
            pad = 8/CELL
            for q, (x, y, z) in enumerate(product([uv[0]-pad, uv[1]+pad], [b/8-pad, (b+1)/8+pad],
                                                    [depth[0]-1/255, depth[1]+1/255])):
                boxes[k, b, q] = w*((x-.5)*right+(.5-y)*up) + (1-2*z)*r*out
    rows = np.zeros((len(directions), 10, 4), 'f4')
    # The three unused scalar lanes carry the sun in this instance's local axes.
    rows[:, [1, 2, 4], 3] = SUN
    for k, (out, dist, screen, size) in enumerate(zip(directions, distances, screens, pixels)):
        right, up, _ = basis(out)
        choices, weights = zip(*triangle(out))
        rows[k, 0] = screen
        rows[k, 1, :3], rows[k, 2, :3] = right, up
        rows[k, 3] = [*out, dist]
        rows[k, 4, :3] = choices
        rows[k, 5] = [*weights, np.clip(np.log2(CELL/size), 0, 3)]
        corners = boxes[list(choices)]
        scale = dist/(dist-corners@out)/w
        x, y = .5+(corners@right)*scale, .5-(corners@up)*scale
        left, top, bottom, end = x.min(axis=-1), y.min(axis=-1), y.max(axis=-1), x.max(axis=-1)
        for b, strip in enumerate(rows[k, 6:].reshape(8, 2)):
            hit = occupied[list(choices)] & (bottom >= b/8) & (top <= (b+1)/8)
            if hit.any():
                strip[:] = np.clip([left[hit].min(), end[hit].max()], 0, 1)
    return rows


# Bounded-cost path for distant stands. Capture selection and strip bounds are
# computed once per instance; the fragment shader reads the shipped RGBA8 maps.
FAR_SHADER = """
struct View { right: vec4f, up: vec4f, out: vec4f }
struct Stand {
    screen: vec4f, right: vec4f, up: vec4f, outDistance: vec4f,
    ids: vec4f, weightsLod: vec4f, cuts: array<vec4f, 4>
}
@group(0) @binding(0) var albedo: texture_2d<f32>;
@group(0) @binding(1) var geometry: texture_2d<f32>;
@group(0) @binding(2) var bilinear: sampler;
@group(0) @binding(3) var<storage, read> views: array<View>;
@group(0) @binding(4) var<storage, read> stands: array<Stand>;
struct Vertex {
    @builtin(position) pos: vec4f,
    @location(0) uv: vec2f,
    @location(1) @interpolate(flat) id: u32
}
@vertex fn vs(@builtin(vertex_index) vi: u32, @builtin(instance_index) id: u32) -> Vertex {
    let corners = array(vec2f(0,0),vec2f(0,1),vec2f(1,1),vec2f(0,0),vec2f(1,1),vec2f(1,0));
    let b = vi/6u;
    let c = corners[vi%6u];
    let pair = stands[id].cuts[b/2u];
    let edges = select(pair.xy,pair.zw,b%2u==1u);
    let uv = vec2f(mix(edges.x,edges.y,c.x),(f32(b)+c.y)/8.);
    let s = stands[id].screen;
    return Vertex(vec4f(s.xy+(uv-.5)*vec2f(2,-2)*s.zw,0,1),uv,id);
}
fn project(p: vec3f, v: View) -> vec2f {
    return vec2f(dot(p,v.right.xyz),-dot(p,v.up.xyz))/WIDTH;
}
@fragment fn fs(in: Vertex) -> @location(0) vec4f {
    let inst = stands[in.id];
    let plane = WIDTH*((in.uv.x-.5)*inst.right.xyz+(.5-in.uv.y)*inst.up.xyz);
    let ray = plane/inst.outDistance.w-inst.outDistance.xyz;
    var sum = vec4f(0);
    for (var j=0u;j<3u;j++) {
        let id = u32(inst.ids[j]);
        let v = views[id];
        let tile = vec2i(i32(id%8u),i32(id/8u))*256;
        let base = .5+project(plane,v);
        let slope = project(ray,v)/dot(ray,v.out.xyz);
        let centerDepth = dot(plane,v.out.xyz);
        var uv = base;
        for (var step=0u;step<2u;step++) {
            let texel = clamp(vec2i(floor(uv*256.)),vec2i(0),vec2i(255));
            let depth = textureLoad(geometry,tile+texel,0).a;
            uv = base+slope*((1.-2.*depth)*RADIUS-centerDepth);
        }
        let p = (vec2f(tile)+clamp(uv*256.,vec2f(.5),vec2f(255.5)))/2048.;
        let color = textureSampleLevel(albedo,bilinear,p,inst.weightsLod.w);
        let normal = normalize(textureSampleLevel(geometry,bilinear,p,0.).rgb*2.-1.);
        let sun = vec3f(inst.right.w,inst.up.w,inst.ids.w);
        let lit = color.rgb*(AMBIENT+KEY*max(dot(normal,sun),0.));
        sum += inst.weightsLod[j]*vec4f(color.a*lit,color.a);
    }
    return sum;
}
"""


def far_review(folder, meta):
    import wgpu
    from wgpu.backends.wgpu_native._ffi import lib
    from PIL import Image
    from atlas_io import srgb

    adapter = wgpu.gpu.request_adapter_sync(power_preference='high-performance')
    timed = 'timestamp-query' in adapter.features
    dev = adapter.request_device_sync(required_features=['timestamp-query'] if timed else [])
    # Native backends can return device ticks; convert the actual queue period.
    tick_ns = lib.wgpuQueueGetTimestampPeriod(dev.queue._internal) if timed else None
    bindings = []
    for key, fmt, levels in [('albedo_alpha', 'rgba8unorm-srgb', 4), ('normal_depth', 'rgba8unorm', 1)]:
        with Image.open(folder/meta['textures'][key]) as png:
            raw = np.array(png)
        tex = dev.create_texture(size=(GRID*CELL, GRID*CELL, 1), format=fmt, mip_level_count=levels,
                                 usage=wgpu.TextureUsage.COPY_DST | wgpu.TextureUsage.TEXTURE_BINDING)
        for level in range(levels):
            n = len(raw)
            dev.queue.write_texture({'texture': tex, 'mip_level': level}, raw, {'bytes_per_row': 4*n}, (n, n, 1))
            if level+1 < levels:
                # Power-of-two cells align exactly at these levels. Average in
                # linear light as a WebGPU sRGB mip generator would.
                rgb = box_average(linear(raw[..., :3]).astype('f4'), n//2)
                alpha = box_average(raw[..., 3], n//2)
                raw = np.dstack((np.rint(255*srgb(rgb)), np.rint(alpha))).astype('u1')
        bindings.append({'binding': len(bindings), 'resource': tex.create_view()})
    bindings.append({'binding': 2, 'resource': dev.create_sampler(min_filter='linear', mag_filter='linear',
                                                                  mipmap_filter='linear')})
    table = np.zeros((GRID*GRID, 3, 4), 'f4')
    for k, v in enumerate(meta['views']):
        table[k, :, :3] = [v['right'], v['up'], v['outward']]
    buf = dev.create_buffer_with_data(data=table, usage=wgpu.BufferUsage.STORAGE)
    bindings.append({'binding': 3, 'resource': {'buffer': buf}})
    constants = f'const WIDTH = {meta["width"]:.10f}; const RADIUS = {meta["radius"]:.10f};\n'
    for name, v in [('AMBIENT', AMBIENT), ('KEY', KEY)]:
        constants += f'const {name} = vec3f('+','.join(f'{x:.10f}' for x in v)+');\n'
    module = dev.create_shader_module(code=constants+FAR_SHADER)
    blend = {'src_factor': 'one', 'dst_factor': 'one-minus-src-alpha', 'operation': 'add'}
    pipe = dev.create_render_pipeline(layout='auto', vertex={'module': module, 'entry_point': 'vs'},
                                      fragment={'module': module, 'entry_point': 'fs', 'targets': [
                                          {'format': 'rgba8unorm', 'blend': {'color': blend, 'alpha': blend}}]})

    def render(size, rows, profile=False):
        instances = dev.create_buffer_with_data(data=rows, usage=wgpu.BufferUsage.STORAGE)
        group = dev.create_bind_group(layout=pipe.get_bind_group_layout(0),
                                      entries=[*bindings, {'binding': 4, 'resource': {'buffer': instances}}])
        target = dev.create_texture(size=(*size, 1), format='rgba8unorm',
                                    usage=wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.COPY_SRC)
        ticks, writes = None, None
        if profile and timed:
            queries = dev.create_query_set(type='timestamp', count=2)
            ticks = dev.create_buffer(size=16, usage=wgpu.BufferUsage.QUERY_RESOLVE | wgpu.BufferUsage.COPY_SRC)
            writes = {'query_set': queries, 'beginning_of_pass_write_index': 0, 'end_of_pass_write_index': 1}
        times = []
        for iteration in range(21 if ticks else 1):
            enc = dev.create_command_encoder()
            draw = enc.begin_render_pass(color_attachments=[{'view': target.create_view(), 'load_op': 'clear',
                                                              'clear_value': (0, 0, 0, 0), 'store_op': 'store'}],
                                         timestamp_writes=writes)
            draw.set_pipeline(pipe)
            draw.set_bind_group(0, group)
            draw.draw(8*6, len(rows))
            draw.end()
            if ticks:
                enc.resolve_query_set(queries, 0, 2, ticks, 0)
            dev.queue.submit([enc.finish()])
            if ticks:
                start, end = np.frombuffer(dev.queue.read_buffer(ticks), 'u8')
                if iteration >= 6:
                    times.append(float(end-start)*tick_ns/1e6)
        raw = dev.queue.read_texture({'texture': target}, {'bytes_per_row': 4*size[0]}, (*size, 1))
        frame = np.frombuffer(raw, 'u1').reshape(size[1], size[0], 4)
        return frame.astype('f4')/255, round(float(np.median(times)), 4) if times else None

    controls = []
    for cam in meta['review']['cameras']:
        rows = far_instances(meta, [np.array(cam['outward'])], [cam['distance']], [[0, 0, 1, 1]], [32])
        frame, _ = render((32, 32), rows)
        cut = rows[0, 6:].copy().reshape(8, 2)
        rows[0, 6:] = [0, 1, 0, 1]
        full_card, _ = render((32, 32), rows)
        px = (np.arange(32)+.5)/32
        outside = (px[None, :] < cut[np.arange(32)//4, 0, None]) | (px[None, :] > cut[np.arange(32)//4, 1, None])
        if np.any(full_card[..., 3][outside] > 1/255):
            raise ValueError(f'Cutout lost coverage at {cam["grid_xy"]}: {np.max(full_card[..., 3][outside])}')
        controls.append(frame)
    # Isolated 1080p rim pass. All instances enter the frustum, with varied
    # yaw and distance. Precomputed selection/bounds exclude CPU update time.
    rng = np.random.default_rng(184)
    count = 3000
    screen = (1920, 1080)
    distance = rng.uniform(900, 2600, count)
    size = (1080/(2*np.tan(np.radians(55/2))))*meta['width']/distance
    yaw, el = rng.uniform(-np.pi, np.pi, count), rng.uniform(0, np.radians(10), count)
    dirs = np.column_stack((np.sin(yaw)*np.cos(el), np.sin(el), np.cos(yaw)*np.cos(el)))
    screens = np.column_stack((rng.uniform(-.97, .97, count), rng.uniform(-.25, .25, count),
                               size/screen[0], size/screen[1]))
    rows = far_instances(meta, dirs, distance, screens, size)
    # Random stand yaw rotates a fixed world-space light into local space.
    rows[:, 1, 3] = np.cos(yaw)*SUN[0]+np.sin(yaw)*SUN[2]
    rows[:, 4, 3] = -np.sin(yaw)*SUN[0]+np.cos(yaw)*SUN[2]
    costs = []
    for count in (375, 750, 1500, 3000):
        order = np.argsort(-distance[:count])
        frame, ms = render(screen, rows[order], profile=True)
        covered = int(np.count_nonzero(frame[..., 3] >= .5))
        if covered < count:
            raise ValueError('Forest benchmark drew too little visible coverage')
        if count == 750:
            sky = np.array([.56, .69, .75])
            rgb = srgb(frame[..., :3]+(1-frame[..., 3:])*sky)
            Image.fromarray(np.rint(255*rgb).astype('u1')).save(folder/'forest-control.png')
        costs.append({'instances': count, 'trees': count*meta['trees_per_instance'],
                      'draw_calls': 1, 'covered_pixels_at_half_alpha': covered, 'median_gpu_ms': ms})
    meta['review']['far_pass'] = {
        'shader': 'FAR_SHADER in bake_tree_impostors.py; two depth offsets per source, three-view blend, albedo LOD 0..3',
        'backend': adapter.info['backend_type'], 'device': adapter.info['device'], 'screen_px': screen,
        'timestamp_period_ns': tick_ns,
        'range_m': [900, 2600], 'vertical_FOV_deg': 55, 'tile_footprint_px': [round(float(size.min()), 2), round(float(size.max()), 2)],
        'workload': 'One instanced draw, eight cutout strips per copse, premultiplied blending. Fifteen GPU pass timestamps after six warmups. Instance selection and strip bounds precomputed; excludes game and CPU time.',
        'timings': costs,
    }
    return controls


def make_review(folder, meta, frames, distant):
    from PIL import Image, ImageDraw
    from atlas_io import srgb
    from test_reproject import font

    sky = np.array([.56, .69, .75])
    def composite(premul):
        return Image.fromarray(np.rint(255*srgb(premul[..., :3] + (1-premul[..., 3:4])*sky)).astype('u1'))

    truth = [np.load(folder/f'truth{i}.npy') for i in range(len(frames))]
    for ref, (full, far), cheap, camera in zip(truth, frames, distant, meta['review']['cameras']):
        camera['comparison_256px'] = score(ref, full)
        camera['comparison_native_32px'] = score(box_average(ref, 32), far)
        camera['comparison_far_shader_native_32px'] = score(box_average(ref, 32), cheap)
        if camera['comparison_256px']['silhouette_IoU'] < .9 or camera['comparison_far_shader_native_32px']['silhouette_IoU'] < .86:
            raise ValueError(f'Off-grid silhouette diverged from the mesh at {camera["grid_xy"]}')
    plate = Image.new('RGB', (1456, 960), '#122127')
    draw = ImageDraw.Draw(plate)
    ink, muted = '#edf2e8', '#adbfbd'
    def label(x, y, words, size=18, bold=False, fill=ink):
        draw.text((x, y), words, font=font(size, bold), fill=fill)
    label(30, 20, 'Alpine spruce copse', 38, True)
    height = meta['bounds']['max'][1]-meta['bounds']['min'][1]
    label(31, 76, f'{meta["trees_per_instance"]} trees   /   {height:.1f} m crown height   /   {meta["source_triangles"]:,} source triangles',
          19, fill=muted)
    label(30, 128, 'Upper-hemisphere albedo and coverage', 22, True)
    label(680, 128, 'Held-out perspective', 22, True)
    atlas = Image.open(folder/meta['textures']['albedo_alpha']).convert('RGBA')
    atlas_bg = Image.new('RGB', atlas.size, tuple(np.rint(srgb(sky)*255).astype(int)))
    atlas_bg.paste(atlas, mask=atlas.getchannel('A'))
    atlas_bg = atlas_bg.resize((608, 608), Image.Resampling.LANCZOS)
    plate.paste(atlas_bg, (30, 176))
    for i in range(1, GRID):
        draw.line((30+i*76, 176, 30+i*76, 783), fill='#91a7a6')
        draw.line((30, 176+i*76, 637, 176+i*76), fill='#91a7a6')
    cam = meta['review']['cameras'][0]
    for idx, _ in cam['triangle']:
        i, j = meta['views'][idx]['tile']
        x, y = 30+i*76, 176+j*76
        draw.rectangle((x+1, y+1, x+74, y+74), outline='#cb7939', width=3)
    label(30, 803, '64 orthographic views   ·   256 × 256 px each', 20)
    label(30, 838, 'Copper outlines mark the three views used at right.', 17, fill=muted)
    label(30, 865, '16 coverage samples per texel   ·   Straight sRGB color', 17, fill=muted)
    out = np.array(cam['outward'])
    az, el = np.degrees(np.arctan2(out[0], out[2])), np.degrees(np.arcsin(out[1]))
    label(680, 172, f'{az:.1f}° azimuth   ·   {el:.1f}° elevation   ·   Three equal source weights', 17, fill=muted)
    label(680, 220, 'Original 3D mesh', 20, True)
    label(1065, 220, 'Depth parallax', 20, True)
    for x, frame in zip([680, 1065], [truth[0], frames[0][0]]):
        plate.paste(composite(frame).resize((360, 360), Image.Resampling.LANCZOS), (x, 262))
    label(680, 653, 'Meadow-distance detail', 20, True)
    label(680, 685, 'Native 32 px. Each pair shows mesh, then the timed WebGPU forest shader.', 16, fill=muted)
    for k, (ref, small) in enumerate(zip(truth, distant)):
        x = 680+k*254
        for offset, frame in [(0, box_average(ref, 32)), (106, small)]:
            plate.paste(composite(frame).resize((104, 104), Image.Resampling.NEAREST), (x+offset, 732))
        el = np.degrees(np.arcsin(meta['review']['cameras'][k]['outward'][1]))
        label(x, 850, f'{el:.1f}° elevation', 16, fill=muted)
    iou = cam['comparison_256px']['silhouette_IoU']
    label(680, 895, f'Large pair   ·   {iou:.1%} silhouette overlap at 50% coverage', 18)
    plate.save(folder/REVIEW.name, compress_level=9)


def pack(folder):
    meta = json.loads((folder/'capture.json').read_text(encoding='utf8'))
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != meta['source_sha256']:
        raise RuntimeError('Atlas and GLB revisions differ')
    assemble(folder, meta)
    frames = gpu_review(folder, meta)
    distant = far_review(folder, meta)
    make_review(folder, meta, frames, distant)
    manifest = PREFIX+'data.json'
    (folder/manifest).write_text(json.dumps(meta, indent=2, allow_nan=False)+'\n', encoding='utf8')
    OUTPUT.mkdir(exist_ok=True, parents=True)
    # Publish only after loading and checking the packed PNGs and rendering the plate.
    for name in [*meta['textures'].values(), REVIEW.name, manifest]:
        (folder/name).replace(REVIEW if name == REVIEW.name else OUTPUT/name)
    for camera in meta['review']['cameras']:
        print(camera['grid_xy'], camera['comparison_256px'], camera['comparison_far_shader_native_32px'])
    print(meta['review']['far_pass']['timings'])


def main():
    in_blender = 'bpy' in sys.modules or Path(sys.argv[0]).stem.lower() == 'blender'
    args = sys.argv[sys.argv.index('--')+1:] if in_blender and '--' in sys.argv else ([] if in_blender else sys.argv[1:])
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--capture', type=Path, help=argparse.SUPPRESS)
    ap.add_argument('--pack', type=Path, help=argparse.SUPPRESS)
    opts = ap.parse_args(args)
    if opts.capture:
        capture(opts.capture)
        return
    if opts.pack:
        pack(opts.pack)
        return
    with tempfile.TemporaryDirectory(prefix='.pine-bake-', dir=HERE) as tmp:
        folder = Path(tmp)
        env = {**os.environ, 'TMP': tmp, 'TEMP': tmp, 'TMPDIR': tmp, 'PYTHONDONTWRITEBYTECODE': '1'}
        if in_blender:
            capture(folder)
            subprocess.run([os.environ.get('IMPOSTOR_PYTHON', 'python'), '-B', __file__, '--pack', tmp], env=env, check=True)
        else:
            blender = os.environ.get('BLENDER_PATH', 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe')
            subprocess.run([blender, '-b', '--factory-startup', '--python-exit-code', '1', '-P', __file__,
                            '--', '--capture', tmp], env=env, check=True)
            pack(folder)


if __name__ == '__main__':
    main()
