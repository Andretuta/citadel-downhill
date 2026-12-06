"""Build and stage the nine Pass 7 GLBs. Never writes into the runtime model directory."""
import math
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.noise import noise

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import build_fortress as kit
from fortress_v7_geometry import curtain, turret

OUT=HERE/'v7'
WORK=OUT/'.work'
MAPS=WORK/'maps'
SUN=Vector((.79,-.39,.47)).normalized()
NAMES=[kit.NAMES[i] for i in (0,7,8,1,9,2,4,5,6)]


def materials():
    kit.MATERIALS.clear()
    def image(name,linear=False):
        im=bpy.data.images.load(str(MAPS/(name+'.webp')),check_existing=True)
        im.colorspace_settings.name='Non-Color' if linear else 'sRGB'
        return im
    alb=image('Bath limestone')
    normal=image('Quarried arris',True)
    orm=image('Lime occlusion roughness',True)
    moss=image('Olive bryophytes')
    turf=image('Cushion relief',True)
    # The exporter recognizes this exact settings node for occlusionTexture.
    from io_scene_gltf2.blender.com.material_helpers import get_gltf_node_name
    group=bpy.data.node_groups.new(get_gltf_node_name(),'ShaderNodeTree')
    group.interface.new_socket(name='Occlusion',in_out='INPUT',socket_type='NodeSocketFloat')
    for i,label in enumerate(kit.MATERIAL_NAMES):
        mat=bpy.data.materials.new(label)
        kit.MATERIALS.append(mat)
        mat.use_nodes=True
        nt=mat.node_tree
        link=nt.links.new
        p=nt.nodes.get('Principled BSDF')
        p.inputs['Roughness'].default_value=.89
        p.inputs['Metallic'].default_value=0
        def tex(img):
            t=nt.nodes.new('ShaderNodeTexImage')
            t.image=img
            return t.outputs['Color']
        link(tex(moss if i==kit.MOSS else alb),p.inputs['Base Color'])
        n=nt.nodes.new('ShaderNodeNormalMap')
        n.inputs['Strength'].default_value=.66 if i==kit.STONE else .33
        link(tex(turf if i==kit.MOSS else normal),n.inputs['Color'])
        link(n.outputs['Normal'],p.inputs['Normal'])
        if i in (kit.STONE,kit.TRIM):
            separate=nt.nodes.new('ShaderNodeSeparateColor')
            link(tex(orm),separate.inputs[0])
            link(separate.outputs['Green'],p.inputs['Roughness'])
            link(separate.outputs['Blue'],p.inputs['Metallic'])
            occ=nt.nodes.new('ShaderNodeGroup')
            occ.node_tree=group
            link(separate.outputs['Red'],occ.inputs['Occlusion'])


def planting(g,name):
    """Small rooted patches; site each plant on the intersection of two stones."""
    if not ('turret' in name or kit.is_wall(name)):
        kit.grow_on_ledges(name,g)
        return
    rand=random.Random(566+NAMES.index(name))
    tree=BVHTree.FromPolygons(g.verts,g.faces)
    for j in range(27 if kit.is_wall(name) else 24):
        if kit.is_wall(name):
            y=rand.uniform(.45,23.55)
            if name.endswith('_c') and abs(y-kit.DRAIN_Y)<2.6:
                continue
            z=rand.choice((rand.uniform(1.45,3.2),rand.uniform(4.3,8.7),12.13))
            origin=Vector((-3,y,z))
            out=Vector((-1,0,0))
        else:
            spring=13.62 if kit.is_large(name) else 11.53
            ang=rand.random()*math.tau
            out=Vector((math.cos(ang),math.sin(ang),0))
            z=rand.choice((rand.uniform(1.25,3.35),spring-.11,rand.uniform(3.2,spring-.4)))
            origin=out*9+Vector((0,0,z))
        if z<min(13,g.courses[-1][1]):
            origin.z=min((high for _,high in g.courses),key=lambda h:abs(h-z))+.012
        hit=tree.ray_cast(origin,-out,16)[0]
        if hit is None:
            continue
        # The cushion hugs the bedding. A few short blades are free to move.
        along=Vector((-out.y,out.x,0))
        up=Vector((0,0,1))
        width=rand.uniform(.14,.39)
        vs=[]
        for i in range(10):
            angle=i*math.tau/10
            vs.append(tuple(hit+along*(math.cos(angle)*width*rand.uniform(.77,1.19))+
                            up*(math.sin(angle)*.054*rand.uniform(.5,1.45))-out*.017))
        vs.append(tuple(hit+out*.034+up*.008))
        g.part(vs,[(i,(i+1)%10,10) for i in range(10)],kit.MOSS,.57)
        if j%3==0:
            for blade in range(4):
                p=hit+along*rand.uniform(-.65,.65)*width+out*.04
                h=rand.uniform(.095,.21)
                start=len(g.verts)
                g.part([tuple(p-.013*along),tuple(p+.013*along),tuple(p+up*h+along*rand.uniform(-.09,.09))],
                       [(0,1,2)],kit.MOSS,.79)
                g.wind[start+2]=h


def cobbled_invert(g):
    rand=random.Random(6142)
    for j in range(13):
        for i in range(10):
            x=.60+j*.38+rand.uniform(-.026,.026)
            y=kit.DRAIN_Y-1.36+i*.286+.081*(j%2)
            k=len(g.faces)
            ring=[]
            for s in range(7):
                a=s*math.tau/7
                ring.append((x+math.cos(a)*rand.uniform(.15,.20),y+math.sin(a)*rand.uniform(.113,.158),kit.DRAIN_FLOOR+.009))
            g.part(ring+[(x+.02,y,kit.DRAIN_FLOOR+rand.uniform(.038,.076))],
                   [(s,(s+1)%7,7) for s in range(7)],kit.STONE,.65)
            g.smooth_faces.update(range(k,len(g.faces)))


def bake(ob,g):
    mesh=ob.data
    if hasattr(g,'chart'):
        bm=bmesh.new();bm.from_mesh(mesh)
        tone=bm.faces.layers.float['quarry']
        bmesh.ops.delete(bm,geom=[f for f in bm.faces if abs(f[tone]-.199)<1e-5],context='FACES')
        bm.to_mesh(mesh);bm.free();mesh.update()
    xyz=[v.co.copy() for v in mesh.vertices]
    polys=[tuple(p.vertices) for p in mesh.polygons]
    grade=-18.01 if ob.name=='aqueduct_arch' else -.015
    # The ground is present only for the sky-visibility integral. Cantilevers
    # and stone-to-stone intersections are traced against the actual asset.
    n=len(xyz)
    ground=[(-80,-80,grade),(80,-80,grade),(80,80,grade),(-80,80,grade)]
    tree=BVHTree.FromPolygons(xyz+ground,polys+[tuple(range(n,n+4))])
    face_data=mesh.attributes['masonry_face'].data
    tones=mesh.attributes['quarry'].data
    normals=np.zeros((len(mesh.loops),3),dtype='f')
    rgba=np.ones((len(mesh.loops),4),dtype='f')
    uvs=np.zeros((len(mesh.loops),2),dtype='f')
    key=lambda p:tuple(round(float(k),5) for k in p)
    keys=[key(pos) for pos in xyz]
    chart=getattr(g,'chart',{})
    radial=getattr(g,'radial',set())
    # Metre-scale stain fields join adjacent blocks. Separate fine growth
    # follows the joints and is sampled only once per physical vertex.
    wet=[]
    for x,y,z in xyz:
        along=math.atan2(y,x)*4.1 if 'turret' in ob.name else y
        runoff=max(0,noise((along*.75,3.13,z*.13))+.18)**1.4
        wick=math.exp(-max(0,z-grade)/3.3)
        age=.5+noise((x*1.6,y*1.6,z*.61))
        wet.append(max(0.,min(.84,(.11+.82*wick+.80*runoff)*max(.09,age))))
    golden=math.pi*(3-math.sqrt(5))
    hemi=[]
    for j in range(64):
        r=math.sqrt((j+.5)/64)
        hemi.append((r*math.cos(j*golden),r*math.sin(j*golden),math.sqrt(1-r*r)))
    turret_name='turret' in ob.name
    wall_name=kit.is_wall(ob.name)
    Z=Vector((0,0,1))
    Y=Vector((0,1,0))
    for p in mesh.polygons:
        normal=p.normal
        center=p.center
        if normal.length_squared<.001:
            continue
        is_moss=mesh.materials[p.material_index].name=='Fortress_Moss'
        is_trim=mesh.materials[p.material_index].name=='Fortress_TrimLight'
        face=face_data[p.index].value
        ax=max(range(3),key=lambda k:abs(normal[k]))
        ia,ib=((1,2),(0,2),(0,1))[ax]
        tone=tones[p.index].value
        ix=int(tone*1909)%24
        known=[chart.get(keys[i]) for i in p.vertices]
        # Radial interpolation on the quarry face and turned molding, confined
        # to their own surface. The shoulder does not bleed into the arris.
        radial_face=turret_name and all(keys[i] in radial for i in p.vertices)
        cen_rad=Vector((center.x,center.y,0)).normalized()
        molding=turret_name and is_trim and normal.dot(cen_rad)>.95
        lining=ob.name=='fortress_wall_bay_c' and (kit.wet_lining(p,xyz) or
                    (center.x>=.49 and abs(center.y-kit.DRAIN_Y)<kit.DRAIN_R+.06 and
                     center.z<kit.DRAIN_SPRING+kit.DRAIN_R+.025))
        tangent=normal.cross(Z if abs(normal.z)<.88 else Y).normalized()
        bitan=normal.cross(tangent)
        dirs=[tangent*a+bitan*b+normal*c for a,b,c in hemi]
        # Integrate a sky brighter above the horizon. The full hemisphere still
        # contributes; an upward-facing cornice receives much more of the dome.
        weights=[.23+.77*max(0,d.z)**.65 for d in dirs]
        open_weight=sum(weights)
        scale=min(1.0,1.42/(max(xyz[i][ia] for i in p.vertices)-min(xyz[i][ia] for i in p.vertices)+.01),
                  .73/(max(xyz[i][ib] for i in p.vertices)-min(xyz[i][ib] for i in p.vertices)+.01))
        for j,li in enumerate(p.loop_indices):
            vi=mesh.loops[li].vertex_index
            pos=xyz[vi]
            toward=center-pos
            origin=pos+toward.normalized()*min(.022,toward.length*.18)+normal*.0015
            visibility=0.
            for direction,weight in zip(dirs,weights):
                hit,_,_,dist=tree.ray_cast(origin,direction,4.5)
                # Below the horizon distant ground returns a little bounce;
                # it cannot supply unoccluded skylight beneath the arcade.
                open_sky=1 if direction.z>=0 else .18
                visibility+=weight*(open_sky if hit is None else .15*(dist/4.5)**1.7)
            sky_fraction=visibility/open_weight
            ao=.045+.955*sky_fraction**1.35*(.63+.37*max(0.,normal.z))
            if not is_moss:
                if face<.05:
                    ao=.045+(ao-.045)*(.185 if turret_name or wall_name else .48)
                if lining:
                    ao=.045+(ao-.045)*(.69 if pos.x<1.45 else .31)
            normals[li]=normal
            if radial_face or molding:
                rnormal=Vector((pos.x,pos.y,0)).normalized()
                turned=(rnormal*math.hypot(normal.x,normal.y)+Z*normal.z).normalized()
                normals[li]=turned.lerp(normal,.21 if radial_face else 0).normalized()
            elif is_moss and p.use_smooth:
                normals[li]=mesh.vertices[vi].normal
            if is_moss:
                rgba[li,:3]=(ao,0,.64+.28*tones[p.index].value)
                uvs[li]=(pos[ia]/2.45,pos[ib]/2.45)
                continue
            damp=0
            if not lining:
                h=pos.z-grade
                damp=min(.86,wet[vi]*(1.17-.53*ao)+(.13 if face<.05 else 0))
                if is_trim:
                    damp*=.20
            rgba[li,:3]=(ao,face,damp)
            if abs(tone-.196)<.0001:
                along=pos.y if ax==0 else pos.x
                origin_y=center.y if ax==0 else center.x
                u=along/7.2-math.floor(origin_y/7.2)
                v=pos.z/2.68-math.floor(center.z/2.68)
                uvs[li]=(.001+.498*u,.001+.248*v)
            elif ob.name=='fortress_wall_bay_c' and normal.z>.20 and center.z<kit.DRAIN_FLOOR+.26 and abs(center.y-kit.DRAIN_Y)<1.60 and center.x<kit.DRAIN_BACK:
                u=min(.997,max(.003,(pos.x+3.0)/8.55))
                v=min(.997,max(.003,(pos.y-kit.DRAIN_Y+1.65)/3.30))
                uvs[li]=(.50+.50*u,.25*v)
            elif known[j]:
                uvs[li]=known[j]
            else:
                # Keep each generic coping or return face inside its own scan crop.
                u=.49+(pos[ia]-center[ia])*scale*.56
                v=.50+(pos[ib]-center[ib])*scale*1.02
                uvs[li]=((ix%4+min(.98,max(.02,u)))/4,1-(ix//4+1-min(.98,max(.02,v)))/8)
    uv=mesh.uv_layers.new(name='Survey stone charts')
    uv.data.foreach_set('uv',uvs.ravel())
    colors=mesh.color_attributes.new(name='Fortress surface',type='FLOAT_COLOR',domain='CORNER')
    colors.data.foreach_set('color',rgba.ravel())
    mesh.color_attributes.active_color=colors
    mesh.color_attributes.render_color_index=0
    mesh.normals_split_custom_set(normals)
    for name in ('soil_mantle','quarry','masonry_face'):
        mesh.attributes.remove(mesh.attributes[name])


def build(name):
    kit.reset()
    materials()
    i=NAMES.index(name)
    kit.rng.seed(749+i)
    makers=(lambda:curtain(0),lambda:curtain(1),lambda:curtain(2),lambda:turret(True),
            lambda:turret(True,1),lambda:turret(False),kit.aqueduct,kit.gate,kit.ramp)
    mesh=makers[i]()
    if i==2:
        cobbled_invert(mesh)
    planting(mesh,name)
    obj=kit.make_object(name,mesh)
    print('BVH BAKE',name,len(obj.data.polygons),flush=True)
    bake(obj,mesh)
    kit.breeze(obj)
    bpy.context.view_layer.objects.active=obj
    obj.select_set(True)
    dest=OUT/(name+'.glb')
    bpy.ops.export_scene.gltf(filepath=str(WORK/(name+'.glb')),export_format='GLB',use_selection=True,
          export_yup=True,export_apply=False,export_image_format='AUTO',export_image_quality=90,
          export_vertex_color='ACTIVE',export_attributes=True,export_animations=True,
          export_morph_normal=False,export_try_sparse_sk=True,export_force_sampling=False)
    from fortress_v7_pack import compact
    compact(WORK/(name+'.glb'),dest,MAPS)
    print('STAGED',name,dest.stat().st_size,flush=True)


def main():
    WORK.mkdir(parents=True,exist_ok=True)
    if '--prepare-maps' in sys.argv or '--source' in sys.argv or not (MAPS/'ashlar'/'Bath limestone.webp').is_file():
        cmd=[shutil.which('python'),str(HERE/'fortress_v7_maps.py')]
        if '--source' in sys.argv:
            cmd+=['--source',sys.argv[sys.argv.index('--source')+1]]
        subprocess.run(cmd,check=True)
    names=sys.argv[sys.argv.index('--only')+1:] if '--only' in sys.argv else NAMES
    for name in names:
        build(name)

