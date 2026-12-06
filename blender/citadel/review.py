"""AO bake, glTF round trip and full-citadel and lower-town review plates."""
import bpy
import json
import math
import struct
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from masonry import NAMES, finial_caps

HERE = Path(__file__).resolve().parent
EXPORT = HERE.parents[1]/'public/assets/models/citadel.glb'
SUN = (.60,-.45,.66)
YAW=math.radians(24)
FOCAL_PIXELS=3000.0


def bake_occlusion(objects):
    # Cast against the *entire* city, from each distinct split-normal vertex.
    # Cosine-weighted hemisphere samples measure access to the sky over two
    # stone-building scales. Same-position points on creases keep distinct AO.
    verts,polys=[],[]
    for o in objects:
        me=o.data
        offset=len(verts)
        verts.extend(v.co.copy() for v in me.vertices)
        polys.extend(tuple(offset+i for i in p.vertices) for p in me.polygons)
    tree=BVHTree.FromPolygons(verts,polys,all_triangles=False)
    rays=[]
    for i in range(28):
        v=(i+.5)/28
        a=i*math.pi*(3-math.sqrt(5))
        rays.append((math.sqrt(v)*math.cos(a),math.sqrt(v)*math.sin(a),math.sqrt(1-v)))
    results=[]
    for o in objects:
        me=o.data
        attr=me.color_attributes.new(name='Color',type='BYTE_COLOR',domain='CORNER')
        me.color_attributes.active_color=attr
        normals=np.empty(len(me.loops)*3,dtype=np.float32)
        me.corner_normals.foreach_get('vector',normals)
        cache={}
        colors=np.ones((len(me.loops),4),dtype=np.float32)
        for loop,n_vals in zip(me.loops,normals.reshape(-1,3)):
            key=(loop.vertex_index,*np.round(n_vals,3))
            val=cache.get(key)
            if val is None:
                n=Vector(n_vals)
                p=me.vertices[loop.vertex_index].co
                u=n.cross(Vector((0,0,1) if abs(n.z)<.95 else (1,0,0))).normalized()
                v=n.cross(u)
                origin=p+n*.075
                occ=0.
                for a,b,c in rays:
                    d=tree.ray_cast(origin,u*a+v*b+n*c,26)[3]
                    if d is not None:
                        occ+=(1-d/26)*.48+.52*max(0,1-d/6.5)
                val=max(.24,1-.78*occ/len(rays))
                cache[key]=val
            colors[loop.index,:3]=val
        attr.data.foreach_set('color',colors.ravel())
        results.append({'mesh':o.name,'samples':len(cache),'range_linear':[round(float(colors[:,:3].min()),4),1]})
        print('AO',results[-1],flush=True)
    return results


def tri_count(objects):
    total=0
    for o in objects:
        o.data.calc_loop_triangles()
        total+=len(o.data.loop_triangles)
    return total


def bounds(objects):
    coords=np.concatenate([np.array([(p.x,p.z,-p.y) for p in
        (o.matrix_world@v.co for v in o.data.vertices)]) for o in objects])
    lo,hi=coords.min(axis=0),coords.max(axis=0)
    return {k:np.round(v,4).tolist() for k,v in [('min',lo),('max',hi),('size',hi-lo)]}


def glb_contract(path):
    with path.open('rb') as stream:
        magic,version,length=struct.unpack('<4sII',stream.read(12))
        jlen,kind=struct.unpack('<I4s',stream.read(8))
        assert magic==b'glTF' and version==2 and kind==b'JSON'
        doc=json.loads(stream.read(jlen))
        _,kind=struct.unpack('<I4s',stream.read(8))
        assert kind==b'BIN\0'
        binary=stream.tell()
        packed={}
        for mat in doc['materials']:
            if mat['name']==NAMES[2]:
                continue
            packed[mat['name']]={}
            for label,texture in [('albedo',mat['pbrMetallicRoughness']['baseColorTexture']),
                                  ('normal',mat['normalTexture'])]:
                assert texture.get('texCoord',0)==0
                tex=doc['textures'][texture['index']]
                sampler=doc['samplers'][tex['sampler']] if 'sampler' in tex else {}
                assert all(sampler.get(axis,10497)==10497 for axis in ('wrapS','wrapT'))
                img=doc['images'][tex['source']]
                assert img['mimeType']=='image/png' and 'uri' not in img
                view=doc['bufferViews'][img['bufferView']]
                stream.seek(binary+view.get('byteOffset',0))
                assert stream.read(8)==b'\x89PNG\r\n\x1a\n'
                stream.read(8)
                assert struct.unpack('>II',stream.read(8))==(1024,1024)
                packed[mat['name']][label]=img['name']
        assert len({v for maps in packed.values() for v in maps.values()})==4
    prims=[p for mesh in doc['meshes'] for p in mesh['primitives']]
    assert all({'COLOR_0','TEXCOORD_0','NORMAL'}<=p['attributes'].keys() for p in prims)
    assert all(p.get('mode',4)==4 for p in prims)
    assert len(prims)==3 and set(m['name'] for m in doc['materials'])==set(NAMES)
    assert {doc['materials'][p['material']]['name'] for p in prims}==set(NAMES)
    return len(prims),sum(doc['accessors'][p['indices']]['count']//3 for p in prims),packed


def check_front(vault):
    # Cast along the rider's -Z travel line into a front-facing archivolt fascia.
    # Also establish the sign of the depth offset by hitting the separate spire
    # through the portal with a second ray from behind the lower bridge.
    scene=bpy.context.scene
    deps=bpy.context.evaluated_depsgraph_get()
    hit,point,n,*_=scene.ray_cast(deps,Vector((85,-250,363.5)),Vector((0,1,0)))
    assert hit and n.y<-.90 and 0<point.y<55,(hit,point,n)
    hit2,spire,*_=scene.ray_cast(deps,Vector((146,75,264)),Vector((0,1,0)))
    assert hit2 and spire.y>115,(hit2,spire)
    # Sweep the pier returns and the inside edges of the archivolts, including
    # the height of the former impost tabs. Stop before the recessed cathedral.
    rays=0
    for z in (245,269,273.5,275.5,282,300,324,339):
        half=72*math.sqrt(1-(max(z-275,0)/72)**2)-.55
        for x in np.linspace(85-half,85+half,31):
            blocked,where,*_=scene.ray_cast(deps,Vector((x,8,z)),Vector((0,1,0)),distance=72)
            assert not blocked,('obstructed upper aperture',x,z,where)
            rays+=1
    # Probe each visible lip at the feet, along both jambs, and at three points
    # around the crown. Every longitudinal band must meet the same depth at all
    # nine positions, including where the semicircle springs from the jamb.
    surveyed=[]
    radius=89.5
    depth=vault['upper portal front Blender Y']
    for step,pitch in zip(vault['archivolt radial steps m'],vault['archivolt step depths m']):
        nose=radius-step*.67
        probes=[(85+side*nose,z) for side in (-1,1) for z in (204,240,275)]
        probes += [(85+nose*math.cos(a),275+nose*math.sin(a)) for a in (math.pi/4,math.pi/2,3*math.pi/4)]
        measured=[]
        for x,z in probes:
            found,lip,*_=scene.ray_cast(deps,Vector((x,10,z)),Vector((0,1,0)))
            assert found and abs(lip.y-depth)<.9,('vault moulding',x,z,lip,depth)
            measured.append(lip.y)
        surveyed.append(round(sum(measured)/len(measured),2))
        radius-=step
        depth+=pitch
    return {'facade_hit_three_xyz_m':[round(point.x,3),round(point.z,3),round(-point.y,3)],
            'hit_face_normal_three':[round(n.x,4),round(n.z,4),round(-n.y,4)],
            'spire_hit_blender_y_m':round(spire.y,3),'clear_upper_aperture_rays':rays,
            'nine_point_jamb_and_crown_survey_blender_y_m_by_order':surveyed}


def check_finials(objects):
    tree=KDTree(sum(len(o.data.vertices) for o in objects))
    for o in objects:
        for v in o.data.vertices:
            tree.insert(o.matrix_world@v.co,v.index)
    tree.balance()
    minimum=math.inf
    for ring in finial_caps:
        corners=[]
        for p in ring:
            actual,_,error=tree.find(p)
            assert error<.002,(p,error)
            corners.append(actual)
        centre=sum(corners,Vector((0,0,0)))/len(corners)
        for a,b in zip(corners,corners[1:]+corners[:1]):
            diameter=2*(b-a).cross(centre-a).length/(b-a).length
            minimum=min(minimum,diameter)
    assert finial_caps and minimum>=.95,minimum
    return {'tips_checked':len(finial_caps),'minimum_diameter_across_flats_m':round(minimum,4)}


def configure():
    scene=bpy.context.scene
    scene.render.engine='CYCLES'
    prefs=bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type='OPTIX'
    prefs.get_devices()
    devices=[]
    for dev in prefs.devices:
        dev.use=dev.type=='OPTIX'
        if dev.use:
            devices.append(dev.name)
    assert devices,'OptiX device required'
    scene.cycles.device='GPU'
    scene.cycles.samples=48
    scene.cycles.use_denoising=True
    scene.cycles.max_bounces=3
    scene.cycles.diffuse_bounces=1
    scene.render.film_transparent=True
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGBA'
    scene.render.image_settings.color_depth='8'
    # The plate assembler reads linear irradiance and two surface properties.
    scene.view_settings.view_transform='Raw'
    scene.world=bpy.data.worlds.new('Cobalt skylight')
    scene.world.use_nodes=True
    bg=scene.world.node_tree.nodes.get('Background')
    # Sample a broad expanse of bright sky over the open valley. Its gradient
    # lights the arch reveals even where the front archivolt blocks direct sun.
    # Cycles records sky irradiance in red; plates.py supplies its cobalt hue.
    world=scene.world.node_tree
    tex=world.nodes.new('ShaderNodeTexCoord')
    sky=world.nodes.new('ShaderNodeVectorMath')
    sky.operation='DOT_PRODUCT'
    sky.inputs[1].default_value=Vector((-.45,-.67,.59)).normalized()
    world.links.new(tex.outputs['Generated'],sky.inputs[0])
    gradient=world.nodes.new('ShaderNodeMath')
    gradient.operation='MULTIPLY_ADD'
    world.links.new(sky.outputs['Value'],gradient.inputs[0])
    gradient.inputs[1].default_value=.21
    gradient.inputs[2].default_value=.24
    world.links.new(gradient.outputs[0],bg.inputs[0])
    bg.inputs[1].default_value=1
    def lamp(name,direction,power,color,angle):
        light=bpy.data.lights.new(name,'SUN')
        light.energy=power
        light.color=color
        light.angle=math.radians(angle)
        obj=bpy.data.objects.new(name,light)
        scene.collection.objects.link(obj)
        obj.rotation_euler=(-Vector(direction)).to_track_quat('-Z','Y').to_euler()
    lamp('Canonical ivory sun',SUN,math.pi,(1,.94731,.83880),.80)
    return scene,devices


def review_surfaces(meshes):
    # Encode three independent values for the same visible intersection. Red
    # records Cycles illumination, including the actual city's cast shadows.
    # Green is world elevation, blue identifies the imported stone finish.
    for obj in meshes:
        mat=obj.data.materials[0]
        nodes=mat.node_tree.nodes
        link=mat.node_tree.links.new
        # Read the actual imported maps, including their UV and normal-map
        # nodes. The plate's blue channel carries finish ID plus local pigment.
        bsdf=next(n for n in nodes if n.type=='BSDF_PRINCIPLED')
        normal=bsdf.inputs['Normal'].links
        albedo=next((n for n in nodes if n.type=='TEX_IMAGE' and n.image.colorspace_settings.name=='sRGB'),None)
        output=next(n for n in nodes if n.type=='OUTPUT_MATERIAL')
        diffuse=nodes.new('ShaderNodeBsdfDiffuse')
        if normal:
            link(normal[0].from_socket,diffuse.inputs['Normal'])
        diffuse.inputs['Color'].default_value=(1,0,0,1)
        reflectance=nodes.new('ShaderNodeMath')
        reflectance.operation='MULTIPLY_ADD'
        link(nodes.new('ShaderNodeLightPath').outputs['Is Diffuse Ray'],reflectance.inputs[0])
        reflectance.inputs[1].default_value=-.68
        reflectance.inputs[2].default_value=1
        if obj.data.color_attributes:
            ao=nodes.new('ShaderNodeVertexColor')
            ao.layer_name=obj.data.color_attributes.active_color.name
            response=nodes.new('ShaderNodeMath')
            response.operation='MULTIPLY_ADD'
            link(ao.outputs['Color'],response.inputs[0])
            response.inputs[1].default_value=.30
            response.inputs[2].default_value=.70
            occluded=nodes.new('ShaderNodeMath')
            occluded.operation='MULTIPLY'
            link(reflectance.outputs[0],occluded.inputs[0])
            link(response.outputs[0],occluded.inputs[1])
            reflectance=occluded
        red=nodes.new('ShaderNodeCombineColor')
        link(reflectance.outputs[0],red.inputs[0])
        link(red.outputs[0],diffuse.inputs['Color'])
        position=nodes.new('ShaderNodeSeparateXYZ')
        link(nodes.new('ShaderNodeNewGeometry').outputs['Position'],position.inputs[0])
        height=nodes.new('ShaderNodeMath')
        height.operation='DIVIDE'
        link(position.outputs['Z'],height.inputs[0])
        height.inputs[1].default_value=560
        data=nodes.new('ShaderNodeCombineColor')
        link(height.outputs[0],data.inputs[1])
        if albedo:
            pigment=nodes.new('ShaderNodeMath')
            pigment.operation='MULTIPLY_ADD'
            link(albedo.outputs['Color'],pigment.inputs[0])
            pigment.inputs[1].default_value=.22
            pigment.inputs[2].default_value=.65 if mat.name==NAMES[1] else .27
            link(pigment.outputs[0],data.inputs[2])
        fields=nodes.new('ShaderNodeEmission')
        link(data.outputs[0],fields.inputs[0])
        layered=nodes.new('ShaderNodeAddShader')
        link(diffuse.outputs[0],layered.inputs[0])
        link(fields.outputs[0],layered.inputs[1])
        link(layered.outputs[0],output.inputs['Surface'])


def camera(scene):
    data=bpy.data.cameras.new('Review lens')
    obj=bpy.data.objects.new('Review camera',data)
    scene.collection.objects.link(obj)
    scene.camera=obj
    data.sensor_fit='HORIZONTAL'
    data.clip_end=8000
    data.clip_start=.5
    return obj


def render(scene,path,w,h):
    scene.render.resolution_x=w
    scene.render.resolution_y=h
    scene.render.resolution_percentage=100
    scene.render.filepath=str(path)
    bpy.ops.render.render(write_still=True)


def reference_camera(cam):
    data=cam.data
    data.type='PERSP'
    data.lens=FOCAL_PIXELS*36/1100
    data.shift_x=0
    data.shift_y=(915-475)/1100
    cam.location=(-73-1100*math.tan(YAW),-1100,20)
    cam.rotation_euler=Vector((math.sin(YAW),math.cos(YAW),0)).to_track_quat('-Z','Y').to_euler()


def render_streets(scene,cam,work):
    # These two lenses use the imported PBR materials directly, under warm
    # sunlight and a cool diffuse sky. The inset resolves individual courses.
    world=scene.world.node_tree
    background=next(n for n in world.nodes if n.type=='BACKGROUND')
    previous=background.inputs['Color'].links[0].from_socket
    tint=world.nodes.new('ShaderNodeVectorMath')
    tint.operation='MULTIPLY'
    world.links.new(previous,tint.inputs[0])
    tint.inputs[1].default_value=(.27,.42,1.55)
    world.links.new(tint.outputs[0],background.inputs['Color'])
    scene.view_settings.view_transform='AgX'
    scene.view_settings.exposure=1.4
    cam.data.type='ORTHO'
    cam.data.shift_y=0
    for name,target,direction,span,w,h in [
        ('streets',(-178,-81,55),(-.42,-1,.30),179,1600,940),
        ('detail',(-187,-81,55),(-.56,-1,.30),32,520,350)]:
        v=Vector(direction).normalized()
        cam.location=Vector(target)+v*460
        cam.rotation_euler=(-v).to_track_quat('-Z','Y').to_euler()
        cam.data.ortho_scale=span
        render(scene,work/(name+'.png'),w,h)
    world.links.new(previous,background.inputs['Color'])
    scene.view_settings.view_transform='Raw'
    scene.view_settings.exposure=0


def render_sheets(reference,draft,meshes):
    scene,devices=configure()
    cam=camera(scene)
    with tempfile.TemporaryDirectory(dir=HERE,prefix='.render-') as temp:
        work=Path(temp)
        if not draft:
            render_streets(scene,cam,work)
        review_surfaces(meshes)
        reference_camera(cam)
        render(scene,work/'reference.png',1100,950)
        views=[('Front',(0,-1,.075)),('Left-3Q',(-.68,-1,.28)),
               ('Right-3Q',(.73,-1,.28)),('High Overview',(-.62,-.89,1.03))]
        if not draft:
            coords=np.concatenate([np.array([tuple(o.matrix_world@p.co) for p in o.data.vertices]) for o in meshes])
            for i,(label,direction) in enumerate(views):
                v=Vector(direction).normalized()
                rot=(-v).to_track_quat('-Z','Y')
                cam.rotation_euler=rot.to_euler()
                right=rot@Vector((1,0,0))
                up=rot@Vector((0,1,0))
                # Fit the actual vertices. Bounding box corners exaggerate the
                # projected span of the diagonal town and the tapering towers.
                px=coords@np.array(right)
                py=coords@np.array(up)
                center=right*float((px.min()+px.max())/2)+up*float((py.min()+py.max())/2)
                cam.location=center+v*1300
                cam.data.type='ORTHO'
                cam.data.shift_y=0
                cam.data.ortho_scale=max(float(np.ptp(px)),float(np.ptp(py))*820/735)*1.09
                render(scene,work/f'view{i}.png',820,735)
        subprocess.run(['python',str(HERE/'plates.py'),str(work),str(reference),str(HERE),
                        'draft' if draft else 'final'],check=True)
    return devices


def finish(meshes,tiers,reference,draft):
    triangles=tri_count(meshes)
    print('SOURCE TRIANGLES',triangles,flush=True)
    if draft:
        render_sheets(reference,True,meshes)
        return
    assert 60000<=triangles<=240000,triangles
    # The game may be loading the asset during a rebuild. Only publish the
    # fully verified GLB, with a same-volume rename after the review renders.
    with tempfile.TemporaryDirectory(dir=HERE,prefix='.export-') as folder:
        verify_export(meshes,tiers,reference,triangles,Path(folder)/EXPORT.name)


def verify_export(meshes,tiers,reference,triangles,asset):
    before=bounds(meshes)
    assert np.allclose(before['min']+before['max'],
        [-314.5479,0,-203.3887,349.0737,560,138.4901],rtol=0,atol=.005),before
    ao=bake_occlusion(meshes)
    EXPORT.parent.mkdir(parents=True,exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(asset),export_format='GLB',export_yup=True,
        export_texcoords=True,export_normals=True,export_vertex_color='ACTIVE',
        export_animations=False,export_cameras=False,export_lights=False,export_extras=False)
    primitives,file_tris,packed=glb_contract(asset)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(asset))
    imported=[o for o in bpy.context.scene.objects if o.type=='MESH']
    after=bounds(imported)
    materials=sorted({m.name for o in imported for m in o.data.materials})
    assert materials==sorted(NAMES),materials
    assert np.allclose(before['min']+before['max'],after['min']+after['max'],atol=.005)
    assert tri_count(imported)==file_tris==triangles
    assert all(o.data.color_attributes and o.data.uv_layers for o in imported)
    assert all(o.matrix_world.translation.length<.00001 for o in imported)
    front=check_front(tiers['3_triumphal_arches'])
    finials=check_finials(imported)
    devices=render_sheets(reference,False,imported)
    asset.replace(EXPORT)
    stats={'asset':'Grand White Citadel','units':'metres','triangles':triangles,
           'bounds_three_y_up_m':after,'pivot_three_xyz_m':[0,0,0],
           'front':{'blender':[0,-1,0],'three_js':[0,0,1],'export_yup':True,
                    'front_turnaround_camera_three_direction_from_asset':[0,.075,1],
                    'fresh_import_raycast':front},
           'materials':materials,'glb_mesh_primitives':primitives,'glb_bytes':EXPORT.stat().st_size,
           'embedded_textures':{'dimensions_px':[1024,1024],'nominal_tile_metres':8,
                'coordinates':'world-scale box projection; meridian unwrap on dome shells','maps':packed},
           'vertex_occlusion':{'attribute':'COLOR_0','source':'Color','hemisphere_rays':28,
               'outer_radius_m':26,'inner_radius_m':6.5,'surfaces':ao},'tiers':tiers,
           'verification':{'fresh_scene_import':True,'triangles':file_tris,'source_bounds_m':before,
               'finial_caps_on_imported_mesh':finials,
               'GLB_COLOR_0_on_every_primitive':True,'GLB_TEXCOORD_0_on_every_primitive':True,
               'renderer':'Cycles OptiX','devices':devices,
               'all_final_views_rendered_from_imported_GLB':True},
           'reference_camera':{'method':'perspective fit to frame_01 crop landmarks, source lens metadata unavailable',
               'focal_length_in_crop_pixels':FOCAL_PIXELS,'crop_px':[1100,950],'azimuth_deg':24,
               'horizon_y_in_crop_px':915,'sun_direction_blender':SUN,
               'sun_direction_blender_unit':list(Vector(SUN).normalized()),
               'sun_color_srgb':'#FFF9EC','shadow_core_srgb':'#385CE6','foothill_fill_srgb':'#858EF1',
               'horizon_srgb':'#CDC6FA',
               'lighting':'single canonical sun and broad sky fill on all five views; height-based valley haze'},
           'visual_review':{'revisions':['Tier 0 recessed lancets, crowned chimneys, open bell-cotes, dormers and crow steps',
               'Vaulted street foundations and arched stair crossings at terrace landings',
               'Tier 1 palace undercrofts, flying buttresses and windowed street elevations',
               'Embedded ashlar and panelled cream stone with tangent-space relief',
               'Lower-town and inset lenses use the imported PBR materials directly'],
               'remaining_differences':['The hidden rear and right elevations are inferred',
               'The review isolates architecture from the foreground cliff, meadow and rider']}}
    stats_path=HERE/'stats.json'
    stats_path.write_text(json.dumps(stats,indent=2)+'\n',encoding='utf-8')
    print('VERIFIED',triangles,after,materials,flush=True)
