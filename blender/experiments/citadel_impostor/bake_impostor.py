"""Blender -b --factory-startup --python-exit-code 1 -P bake_impostor.py

Optional: -- --reference DIRECTORY renders only the independent perspective control.
The PNG packer uses the system Python (numpy, Pillow, scipy) and ffmpeg.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import bpy
import numpy as np
import OpenImageIO as oiio
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
MODEL = Path(os.environ.get('IMPOSTOR_SOURCE', HERE.parents[2] / 'public/assets/models/citadel.glb'))
CELL = 1024
ANGLES_X = np.linspace(-40, 40, 4)
ANGLES_Y = np.linspace(-4, 26, 4)
SUN = np.array([-.48, .74, .47])
SUN /= np.linalg.norm(SUN)
AMBIENT = [.24, .32, .49]
KEY = [.75, .65, .49]


def blender_xyz(v):
    return Vector((float(v[0]), -float(v[2]), float(v[1])))


def y_up(v):
    return v[..., [0, 2, 1]] * np.array([1, 1, -1], dtype=np.float32)


def frame(azimuth, elevation):
    a, e = np.radians([azimuth, elevation])
    right = np.array([math.cos(a), 0., -math.sin(a)])
    outward = np.array([math.sin(a)*math.cos(e), math.sin(e), math.cos(a)*math.cos(e)])
    return right, np.cross(outward, right), outward


def setup(reference):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(MODEL))
    scene = bpy.context.scene
    meshes = [o for o in scene.objects if o.type == 'MESH']
    coords = []
    triangle_count = 0
    for obj in meshes:
        mesh = obj.data
        xyz = np.empty(len(mesh.vertices)*3, np.float32)
        mesh.vertices.foreach_get('co', xyz)
        mat = np.asarray(obj.matrix_world)
        coords.append(y_up(xyz.reshape(-1, 3) @ mat[:3, :3].T + mat[:3, 3]))
        mesh.calc_loop_triangles()
        triangle_count += len(mesh.loop_triangles)
    points = np.concatenate(coords)
    center = (points.min(axis=0) + points.max(axis=0)) * .5
    radius = float(np.linalg.norm(points-center, axis=1).max())
    aov = scene.view_layers[0].aovs.add()
    aov.name = 'MappedNormal'
    aov.type = 'COLOR'
    for mat in {m for o in meshes for m in o.data.materials}:
        # Keep the imported base-color factor and COLOR_0 graph (vertex AO).
        nodes = mat.node_tree.nodes
        link = mat.node_tree.links.new
        bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
        base = bsdf.inputs['Base Color']
        normal_input = bsdf.inputs['Normal']
        normal_socket = (normal_input.links[0].from_socket if normal_input.is_linked
                         else nodes.new('ShaderNodeNewGeometry').outputs['Normal'])
        # The normal-map node returns the perturbed world-space shading normal.
        # An explicit AOV retains it even though the color capture is unlit emission.
        normal_aov = nodes.new('ShaderNodeOutputAOV')
        normal_aov.aov_name = aov.name
        encode = nodes.new('ShaderNodeVectorMath')
        encode.operation = 'MULTIPLY_ADD'
        encode.inputs[1].default_value = (.5,.5,.5)
        encode.inputs[2].default_value = (.5,.5,.5)
        link(normal_socket, encode.inputs[0])
        link(encode.outputs['Vector'], normal_aov.inputs['Color'])
        output = next(n for n in nodes if n.type == 'OUTPUT_MATERIAL')
        emit = nodes.new('ShaderNodeEmission')
        if base.is_linked:
            link(base.links[0].from_socket, emit.inputs['Color'])
        else:
            emit.inputs['Color'].default_value = base.default_value
        if reference:
            dot = nodes.new('ShaderNodeVectorMath')
            dot.operation = 'DOT_PRODUCT'
            link(normal_socket, dot.inputs[0])
            dot.inputs[1].default_value = blender_xyz(SUN)
            positive = nodes.new('ShaderNodeMath')
            positive.operation = 'MAXIMUM'
            positive.inputs[1].default_value = 0
            link(dot.outputs['Value'], positive.inputs[0])
            light = nodes.new('ShaderNodeVectorMath')
            light.operation = 'MULTIPLY_ADD'
            link(positive.outputs[0], light.inputs[0])
            light.inputs[1].default_value = KEY
            light.inputs[2].default_value = AMBIENT
            shade = nodes.new('ShaderNodeVectorMath')
            shade.operation = 'MULTIPLY'
            if base.is_linked:
                link(base.links[0].from_socket, shade.inputs[0])
            else:
                shade.inputs[0].default_value = base.default_value[:3]
            link(light.outputs[0], shade.inputs[1])
            link(shade.outputs[0], emit.inputs['Color'])
        link(emit.outputs[0], output.inputs['Surface'])

    scene.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'OPTIX'
    prefs.refresh_devices()
    for device in prefs.devices:
        device.use = device.type == 'OPTIX' and '4070' in device.name
    gpu = [d.name for d in prefs.devices if d.use]
    if not gpu:
        raise RuntimeError('RTX 4070 OptiX device required')
    scene.cycles.device = 'GPU'
    scene.cycles.samples = 16
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 0
    scene.cycles.pixel_filter_type = 'BOX'
    scene.render.use_persistent_data = True
    scene.render.film_transparent = True
    scene.view_layers[0].use_pass_z = True
    scene.render.image_settings.media_type = 'MULTI_LAYER_IMAGE'
    scene.render.image_settings.file_format = 'OPEN_EXR_MULTILAYER'
    scene.render.image_settings.use_exr_interleave = True
    scene.render.image_settings.color_depth = '32'
    scene.render.resolution_x = scene.render.resolution_y = CELL
    scene.render.resolution_percentage = 100
    data = bpy.data.cameras.new('Capture')
    cam = bpy.data.objects.new('Capture', data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    data.clip_start = .1
    data.clip_end = radius * 12
    return scene, cam, points, center, radius, gpu, triangle_count


def render(scene, folder):
    path = folder / 'frame.exr'
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    src = oiio.ImageInput.open(str(path))
    spec = src.spec()
    names = list(spec.channelnames)
    # OIIO's default auto-associated alpha affects e.g. PNG, not these EXR passes.
    img = np.asarray(src.read_image(oiio.FLOAT))
    src.close()
    def channels(suffixes):
        return img[..., [next(i for i, name in enumerate(names) if name.endswith('.'+s)) for s in suffixes]]
    combined = channels(['Combined.' + k for k in 'RGBA'])
    encoded = channels(['MappedNormal.' + k for k in 'RGB'])
    normal = y_up(2*encoded - combined[..., 3:4])
    depth = channels(['Depth.Z'])[..., 0]
    return combined, normal, depth


def orient(cam, position, right, up, outward):
    cam.location = blender_xyz(position)
    cam.rotation_euler = Matrix([blender_xyz(v) for v in (right, up, outward)]).transposed().to_euler()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--reference', type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    source_hash = hashlib.sha256(MODEL.read_bytes()).hexdigest()
    scene, cam, points, center, radius, gpu, tris = setup(bool(args.reference))
    if hashlib.sha256(MODEL.read_bytes()).hexdigest() != source_hash:
        raise RuntimeError('Source GLB changed during import. Retry the capture.')
    # Upper triangle of the first azimuth / elevation cell.
    az, el = (ANGLES_X[0]+2*ANGLES_X[1])/3, (ANGLES_Y[0]+2*ANGLES_Y[1])/3
    distance = 6*radius
    width = 1.67*radius
    meta = {
        'source': MODEL.name, 'source_sha256': source_hash,
        'source_triangles': tris, 'baker': bpy.app.version_string, 'optix': gpu,
        'axes': 'glTF object metres; Y up, +Z toward valley, +azimuth toward +X',
        'center': center.tolist(), 'radius': radius,
        'azimuth_deg': ANGLES_X.tolist(), 'elevation_deg': ANGLES_Y.tolist(),
        'grid': [4, 4], 'cell_px': CELL, 'atlas_px': [4*CELL, 4*CELL],
        'atlas_origin': 'top left; columns increase in azimuth, rows in elevation',
        'projection': 'orthographic; (u,v)=(0.5,0.5)+(dot(P-center,right)-offset[0],offset[1]-dot(P-center,up))/width',
        'depth': '(radius-dot(P-center,outward))/(2*radius); zero front, one back',
        'color_format': 'RGBA8 straight sRGB albedo and linear coverage',
        'geometry_format': 'linear RGBA16 UNORM PNG; RGB = Y-up unit normal * .5 + .5; A = axial depth',
        'dilation': 'nearest valid surface in the same cell, entire transparent domain; original coverage retained',
        'strips': 'eight equal-height top-to-bottom bands; [left,right) texel edges normalized to cell width, null if empty',
        'review': {'azimuth_deg': az, 'elevation_deg': el, 'distance': distance, 'plane_width': width,
                   'resolution': CELL, 'sun': SUN.tolist(), 'ambient': AMBIENT, 'key': KEY},
        'views': [],
    }
    if args.reference:
        args.reference.mkdir(exist_ok=True, parents=True)
        right, up, outward = frame(az, el)
        orient(cam, center+outward*distance, right, up, outward)
        cam.data.type = 'PERSP'
        cam.data.sensor_fit = 'HORIZONTAL'
        cam.data.lens = cam.data.sensor_width * distance / width
        combined, _, depth = render(scene, args.reference)
        np.savez(args.reference / 'truth.npz', combined=combined, depth=depth, source_sha256=source_hash)
        return
    with tempfile.TemporaryDirectory(prefix='.bake-', dir=HERE) as tmp:
        folder = Path(tmp)
        cam.data.type = 'ORTHO'
        for j, elev in enumerate(ANGLES_Y):
            for i, azi in enumerate(ANGLES_X):
                right, up, outward = frame(azi, elev)
                xy = (points-center) @ np.stack([right, up], axis=1)
                lo, hi = xy.min(axis=0), xy.max(axis=0)
                offset = (lo+hi)*.5
                span = float(max(hi-lo)*1.035)
                origin = center+3*radius*outward+right*offset[0]+up*offset[1]
                orient(cam, origin, right, up, outward)
                cam.data.ortho_scale = span
                combined, normal, depth = render(scene, folder)
                valid = np.isfinite(depth) & (depth > 1.9*radius) & (depth < 4.1*radius)
                # Cycles' orthographic Z pass starts at the camera near clip plane.
                # Calibrate its offset below against a scene ray at opaque pixels.
                ref_errors = []
                deps = bpy.context.evaluated_depsgraph_get()
                for y in range(18, CELL, 47):
                    for x in range(18, CELL, 47):
                        if combined[y, x, 3] < .999 or not valid[y, x]:
                            continue
                        start = origin + span*((x+.5)/CELL-.5)*right + span*(.5-(y+.5)/CELL)*up
                        found, pos, *_ = scene.ray_cast(deps, blender_xyz(start), -blender_xyz(outward))
                        if found:
                            ref_errors.append((blender_xyz(start)-pos).dot(blender_xyz(outward))-depth[y,x])
                correction = float(np.median(ref_errors))
                if abs(correction) > 1:
                    raise RuntimeError(f'Unexpected Z pass bias {correction}')
                # Flat/sloped faces and subpixel sampling introduce scatter. Use only the
                # actual camera origin conventions, never an arbitrary per-tile adjustment.
                correction = min((0., cam.data.clip_start), key=lambda c: abs(c-correction))
                linear = (depth.astype(np.float64)+correction-2*radius)/(2*radius)
                np.savez(folder / f'cell{j*4+i}.npz', color=combined, normal=normal,
                         depth=linear.astype('f4'), valid=valid)
                meta['views'].append({'tile': [i,j], 'azimuth_deg': azi, 'elevation_deg': elev,
                                      'right': right.tolist(), 'up': up.tolist(), 'outward': outward.tolist(),
                                      'offset': offset.tolist(), 'width': span,
                                      'median_z_error_after_correction_m': float(np.median(np.abs(np.array(ref_errors)-correction)))})
                print(f'Captured tile {i},{j}', flush=True)
        (folder / 'metadata.json').write_text(json.dumps(meta), encoding='utf8')
        subprocess.run([os.environ.get('IMPOSTOR_PYTHON', 'python'), str(HERE/'atlas_io.py'), str(folder)], check=True)


if __name__ == '__main__':
    main()
