"""Photograph the staged GLBs under the SPEC light, including the three exported masks."""
import sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import build_fortress as k
from fortress_v7 import OUT, WORK, SUN, NAMES

k.SUN=SUN
load_asset=k.import_one
def imported(name):
    return load_asset(name,OUT if name in NAMES else k.MODELS)
k.import_one=imported


def shader(mat,name):
    """Sky fill comes from the vertex hemisphere integral; Cycles resolves the sun."""
    kind=mat.name.split('.')[0]
    if kind=='Cliff_Basalt':
        k.paint(mat,k.ROCK)
        return
    nodes=mat.node_tree.nodes; link=mat.node_tree.links.new
    p=next(n for n in nodes if n.type=='BSDF_PRINCIPLED')
    col=next(n for n in nodes if n.type=='TEX_IMAGE' and n.image and
             n.image.colorspace_settings.name=='sRGB').outputs['Color']
    detail=p.inputs['Normal'].links[0].from_socket
    old=next(n for n in nodes if n.type=='OUTPUT_MATERIAL')
    def op(operation,*values):
        n=nodes.new('ShaderNodeMath');n.operation=operation
        for sock,val in zip(n.inputs,values):
            if isinstance(val,bpy.types.NodeSocket): link(val,sock)
            else: sock.default_value=val
        return n.outputs[0]
    def mix(f,a,b,mode='MIX'):
        n=nodes.new('ShaderNodeMixRGB');n.blend_type=mode
        for dest,val in zip(n.inputs,(f,a,b)):
            if isinstance(val,bpy.types.NodeSocket): link(val,dest)
            elif isinstance(val,str): dest.default_value=(*k.rgb_hex(val),1)
            else: dest.default_value=val
        return n.outputs[0]
    def smooth(value,low,high):
        node=nodes.new('ShaderNodeMapRange')
        node.interpolation_type='SMOOTHSTEP'
        link(value,node.inputs['Value'])
        node.inputs['From Min'].default_value=low;node.inputs['From Max'].default_value=high
        return node.outputs['Result']
    v=nodes.new('ShaderNodeVertexColor')
    s=nodes.new('ShaderNodeSeparateColor');link(v.outputs[0],s.inputs[0])
    ao,face,damp=list(s.outputs)[:3]
    nr=nodes.new('ShaderNodeVectorMath');nr.operation='DOT_PRODUCT'
    link(detail,nr.inputs[0]);nr.inputs[1].default_value=(-.63,-.34,.70)
    sky=op('ADD',op('MULTIPLY',nr.outputs['Value'],.26),op('MULTIPLY',ao,.71))
    grain=nodes.new('ShaderNodeRGBToBW');link(col,grain.inputs[0])
    tint=op('ADD',.52,op('MULTIPLY',grain.outputs[0],1.12))
    if kind=='Fortress_Moss':
        shade=mix(.28,col,'15260C')
        shade=mix(.68,shade,ao,'MULTIPLY')
        lit=col
    else:
        shade=mix(sky,'172157','5263BD' if kind=='Fortress_Stone' else '737BC6')
        shade=mix(face,'112015',shade)
        shade=mix(smooth(damp,.09,.54),shade,'1B3012')
        shade=mix(.82,shade,ao,'MULTIPLY')
        shade=mix(.89,shade,tint,'MULTIPLY')
        lit=mix(.73 if kind=='Fortress_TrimLight' else .50,col,'FFF4DF')
        lit=mix(face,'4C503B',lit)
        if 'turret' in name or k.is_wall(name):
            # Match the runtime's explicit turretSun and merlon-cap treatment.
            # The solar direction, occlusion field and local crown height
            # still govern each stone. Actual cast shadows use the Cycles sun.
            coord=nodes.new('ShaderNodeTexCoord')
            sep=nodes.new('ShaderNodeSeparateXYZ');link(coord.outputs['Generated'],sep.inputs[0])
            h=sep.outputs['Z']
            dot=nodes.new('ShaderNodeVectorMath');dot.operation='DOT_PRODUCT'
            link(detail,dot.inputs[0]);dot.inputs[1].default_value=SUN
            signed=dot.outputs['Value']
            vis=smooth(ao,.20,.61)
            direct=smooth(signed,.10,.64)
            large='large' in name
            height=18 if large else 14
            baseline=lambda meters:(meters+2.8)/(height+2.8)
            upper=smooth(h,baseline(3.5),baseline(12.5 if large else 10.5))
            cap=smooth(h,baseline(16.3 if large else 12.85),baseline(16.7 if large else 13.12))
            solar=op('MULTIPLY',op('MULTIPLY',direct,op('MULTIPLY',upper,upper)),.80) if 'turret' in name else 0.
            strength=op('MULTIPLY',op('MAXIMUM',solar,op('MULTIPLY',cap,.15)),op('MULTIPLY',face,vis))
            shade=mix(strength,shade,mix(.68,lit,'FFF5E3'))
    sky_light=nodes.new('ShaderNodeEmission');link(shade,sky_light.inputs[0])
    direct=nodes.new('ShaderNodeBsdfDiffuse');link(lit,direct.inputs[0]);link(detail,direct.inputs['Normal'])
    add=nodes.new('ShaderNodeAddShader');link(sky_light.outputs[0],add.inputs[0]);link(direct.outputs[0],add.inputs[1])
    link(add.outputs[0],old.inputs['Surface'])


def paint_object(obj):
    for mat in obj.data.materials:
        if not mat.get('v7_shaded'):
            shader(mat,obj.name);mat['v7_shaded']=True

k.paint_import=paint_object


def render(out,key,w,h):
    scene=bpy.context.scene
    scene.render.resolution_x=w;scene.render.resolution_y=h
    scene.render.filepath=str(out/(key+'.png'))
    bpy.ops.render.render(write_still=True)


def frames(out):
    def capture(tmp,name,w,h):
        cam=bpy.context.scene.camera
        bpy.context.scene.cycles.samples=12
        # Pass 6 calibrated this camera against the frame-01 crop.
        render(out,'ward',820,800)
        cam.data.lens=1440.50*36/1920
        cam.data.shift_x=0;cam.data.shift_y=0
        render(out,'full',1440,810)
        # Crop the physical camera, keeping the original perspective and light.
        cam.data.lens=1440.50*36/470
        cam.data.shift_x=(960-1650)/470*-1
        cam.data.shift_y=(540-525)/470
        render(out,'arcade',940,800)
    k.render=capture
    cover=k.assembly(out,wide_review=True)
    print('HILLSIDE CONTACT',cover,flush=True)


def studio(out,name):
    k.reset();scene=k.cycles()
    scene.view_settings.view_transform='Standard'
    scene.cycles.samples=10;scene.cycles.diffuse_bounces=0
    k.world((0,0,0),0,sky=k.rgb_hex('A3AFAA'))
    k.sun(SUN,3.55,k.rgb_hex('FFF9EC'),.55)
    ob=imported(name);paint_object(ob)
    coords=np.array([tuple(v.co) for v in ob.data.vertices])
    ground=0 if name!='aqueduct_arch' else -18
    k.scenery('Studio floor',[(-300,-300,ground-.02),(300,-300,ground-.02),(300,300,ground-.02),(-300,300,ground-.02)],
              [(0,1,2,3)],k.simple_mat('Studio stone',(.54,.56,.51)))
    cam=k.camera();cam.data.type='ORTHO'
    def camera(direction,target,scale):
        d=Vector(direction).normalized()
        cam.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler()
        cam.location=Vector(target)+d*90
        cam.data.ortho_scale=scale
    direction=Vector((-.95,-.62,.45) if name!='gate_arch' else (.52,-1,.39)).normalized()
    rotation=(-direction).to_track_quat('-Z','Y')
    mat=rotation.to_matrix()
    right=np.array(mat@Vector((1,0,0)));up=np.array(mat@Vector((0,1,0)))
    u=coords@right;v=coords@up
    center=right*(u.min()+u.max())/2+up*(v.min()+v.max())/2+np.array(direction)*np.mean(coords@np.array(direction))
    camera(direction,center,max(np.ptp(u),np.ptp(v)*1.44)*1.10)
    render(out,name,600,416)
    if name=='fortress_wall_bay_c':
        camera((-.99,-.22,.135),(.9,12.3,3.22),8.9)
        scene.cycles.samples=20
        render(out,'invert',960,650)
        camera((-1,-.16,.11),(.96,13.7,5.05),15.0)
        scene.cycles.samples=4
        for channel,label in [(0,'visibility'),(1,'joints'),(2,'patina')]:
            for m in ob.data.materials:
                nt=m.node_tree;n=nt.nodes
                vertex=n.new('ShaderNodeVertexColor')
                sep=n.new('ShaderNodeSeparateColor');nt.links.new(vertex.outputs[0],sep.inputs[0])
                e=n.new('ShaderNodeEmission');nt.links.new(sep.outputs[channel],e.inputs[0])
                o=next(node for node in n if node.type=='OUTPUT_MATERIAL')
                nt.links.new(e.outputs[0],o.inputs['Surface'])
            render(out,label,570,300)


def main():
    out=WORK/sys.argv[sys.argv.index('--iteration')+1]
    out.mkdir(exist_ok=True,parents=True)
    frames(out)
    for name in NAMES:
        studio(out,name)
    print('REVIEW COMPLETE',out,flush=True)

if __name__=='__main__':
    main()
