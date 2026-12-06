"""Citadel Downhill | The outer ward

Part inventory, in load order. The crop wall_cliff_f01 supplies the taper of
the drums, the narrow horizontal ashlar, and the brackets under the lip.
The castle_f01 springers, nested moldings and high open gallery supply the
bridge and gate vocabulary. Blender +Y follows the road; +Z is elevation.

Curtain: recessed backing, individual rock-faced ashlar, splayed feet, drains,
corbels, covered wall walk, merlons. Towers: core, coursed wedge stones,
canted brackets, collar, paved fighting deck, battlements. Escarpment:
jointed face, slipping beds, detached fracture scales, crest and back.
Viaduct: paired vaults, three orders of voussoirs, fluted piers, coping rails.
Gateway: four arch orders, clustered responds, open gallery, four pinnacles.
Launch: continuous curved pavement, stacked flank stones, ramped curb caps.
Each module carries physical turf, lichen skirts and grass fans. Fortress
stone COLOR_0 is linear AO / block face / damp growth. On the separate
Fortress_Moss primitive the blue channel describes the density of living cover.

Run with Blender 5.3 in background mode. --assets-only skips review photography.
The review and verification load the existing public/assets/models/cliff_slab.glb.
Reviews use system Python with Pillow for page layout. IR_REFERENCE_DIR can
override the default reference root. All texture and geometry generation is local.
"""
import json
import math
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = HERE.parents[1] / "public" / "assets" / "models"
REFERENCE = Path(os.environ.get("IR_REFERENCE_DIR", HERE.parent / "ref")) / "crops" / "wall_cliff_f01.png"
NAMES = ["fortress_wall_bay", "fortress_turret_large", "fortress_turret_small",
         "cliff_slab", "aqueduct_arch", "gate_arch", "bastion_ramp",
         "fortress_wall_bay_b", "fortress_wall_bay_c", "fortress_turret_large_b"]
TITLES = ["Curtain wall", "Great turret", "Watch turret", "Basalt escarpment",
          "Aqueduct span", "Gallery gate", "Bastion kicker", "Repaired curtain",
          "Culvert curtain", "Breached great turret"]
BUDGETS = [(4000, 19500), (5000, 20000), (2500, 10000), (8000, 22000),
           (5000, 14000), (4000, 11900), (1500, 7300),
           (4000, 19500), (4000, 19500), (5000, 20000)]


def is_wall(name):
    return name.startswith("fortress_wall_bay")


def is_large(name):
    return name.startswith("fortress_turret_large")


def layout(tmp):
    from PIL import Image, ImageDraw, ImageFont
    def typeface(size, bold=False):
        fonts = ["C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
                 "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"]
        for name in fonts:
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                pass
        return ImageFont.load_default(size=size)

    reference = Image.open(REFERENCE).convert("RGB")
    view = Image.open(tmp / "assembly.png").convert("RGB")
    w, h = reference.size
    paper, ink, soft = "#ebebe5", "#202e35", "#52636a"
    compare = Image.new("RGB", (2*w+5,h+54), paper)
    compare.paste(reference, (0,0))
    compare.paste(view.resize((w,h), Image.Resampling.LANCZOS), (w+5,0))
    d = ImageDraw.Draw(compare)
    for x,title,meta in [(0,"Reference","WALL / FRAME 01"), (w+5,"Outer ward","CYCLES / ASSEMBLED KIT")]:
        d.text((x+17,h+11),title,font=typeface(23,True),fill=ink)
        d.text((x+w-17,h+19),meta,font=typeface(13),fill=soft,anchor="ra")
    compare.save(HERE / "review_compare.png")

    sheet = Image.new("RGB", (1920,2640), paper)
    d = ImageDraw.Draw(sheet)
    d.text((48,25),"Fortress masonry",font=typeface(55,True),fill=ink)
    d.text((1870,52),"CITADEL DOWNHILL    /    ENVIRONMENT KIT",font=typeface(20),fill=soft,anchor="ra")
    d.line((49,108,1871,108),fill="#829398",width=2)
    stats = json.loads((HERE / "stats.json").read_text())["assets"]
    views = [(3,(48,130,400,1174))]
    for j,i in enumerate([0,7,8,1,9,2,4,5,6]):
        views.append((i,(466+(j%3)*475,130+(j//3)*592,456,582)))
    details = ["24 m module", "9 m diameter", "4.8 m diameter", "240 m face",
               "36 m span", "18 m clear opening", "4.2 m rise", "24 m module",
               "24 m module", "9 m diameter"]
    for i,(x,y,w,h) in views:
        photo = Image.open(tmp / (NAMES[i]+".png")).convert("RGB")
        main_h=h-219
        sheet.paste(photo.resize((w,main_h),Image.Resampling.LANCZOS),(x,y))
        tw=(w-8)//3; th=round(tw*.65)
        for j,(suffix,view_name) in enumerate([("front","ELEVATION"),("side","SIDE"),("top","PLAN")]):
            sx=x+j*(tw+4);sy=y+main_h+5
            ortho=Image.open(tmp/(NAMES[i]+"_"+suffix+".png")).convert("RGB")
            sheet.paste(ortho.resize((tw,th),Image.Resampling.LANCZOS),(sx,sy))
            d.text((sx,sy+th+3),view_name,font=typeface(11),fill=soft)
        label_y=y+main_h+th+30
        d.text((x,label_y),TITLES[i],font=typeface(25,True),fill=ink)
        d.text((x,label_y+38),f"{details[i]}    /    {stats[NAMES[i]]['triangles']:,} triangles",
               font=typeface(16),fill=soft)
    for j,(i,label) in enumerate([(7,"Settlement crack and rubble repair"),
                                  (8,"Drain mouth and colluvial bank"),(9,"Breached turret crown")]):
        x=48+j*614
        photo=Image.open(tmp/(NAMES[i]+"_detail.png")).convert("RGB")
        sheet.paste(photo.resize((596,245),Image.Resampling.LANCZOS),(x,1912))
        d.text((x,2165),label,font=typeface(19,True),fill=ink)
    for y,i,label in [(1332,3,"Fractured basalt"),(1578,1,"Moss on the corbel ledge")]:
        photo=Image.open(tmp/(NAMES[i]+"_detail.png")).convert("RGB")
        sheet.paste(photo.resize((400,165),Image.Resampling.LANCZOS),(48,y))
        d.text((48,y+177),label,font=typeface(17),fill=ink)
    for x,key,title in [(48,"quarry","Quarry limestone in neutral light"),
                        (972,"moss","Moss, clover and humus in neutral light")]:
        photo=Image.open(tmp/("surface_"+key+".png")).convert("RGB")
        sheet.paste(photo.resize((898,350),Image.Resampling.LANCZOS),(x,2220))
        d.text((x,2580),title,font=typeface(19,True),fill=ink)
    sheet.save(HERE / "review_kit.png")


if "--layout" in sys.argv:
    layout(Path(sys.argv[sys.argv.index("--layout")+1]))
    sys.exit()

sys.path.insert(0, str(HERE))
from fortress_textures import NoiseField, SIZE, ground_cover, invert_cobbles, normal_rgb, quarry, smooth

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from mathutils.noise import noise, voronoi

PI, TAU = math.pi, math.tau
sin, cos = math.sin, math.cos
STONE, TRIM, ROCK, MOSS = 0, 1, 2, 3
MATERIAL_NAMES = ["Fortress_Stone", "Fortress_TrimLight", "Cliff_Basalt", "Fortress_Moss"]
SUN = Vector((.60, -.45, .66)).normalized()
MATERIALS = []
rng = random.Random(117)
DRAIN_Y, DRAIN_SPRING, DRAIN_R = 12.4, 3.13, 1.53
DRAIN_FLOOR, DRAIN_ENTRY, DRAIN_BACK = 1.33, .46, 5.45


def near_bore(points, margin=0):
    """Conservative triangle/arch overlap, including faces spanning the opening."""
    xs,ys,zs=zip(*points)
    if max(xs)<DRAIN_ENTRY-margin or min(xs)>DRAIN_BACK+margin or max(zs)<DRAIN_FLOOR-margin:
        return False
    dy=max(0,min(ys)-DRAIN_Y,DRAIN_Y-max(ys))
    dz=max(0,min(zs)-DRAIN_SPRING)
    return dy*dy+dz*dz<=(DRAIN_R+margin)**2


def wet_lining(poly,coords):
    # A jamb return can run the full height of the wall. Its centroid alone
    # cannot identify the exposed portion bordering the tunnel.
    xyz=[coords[i] for i in poly.vertices]
    if poly.center.x<DRAIN_ENTRY and abs(poly.center.y-DRAIN_Y)<DRAIN_R+.2 and poly.normal.z>.2:
        # The narrow cobbled outfall continues below the threshold onto the bank.
        if all(p[0]<=.57 and abs(p[1]-DRAIN_Y)<=DRAIN_R+.15 for p in xyz):
            return True
    if not near_bore(xyz,.016):
        return False
    x,y,z=poly.center
    dy=abs(y-DRAIN_Y)
    return ((x>=.765 and dy<=DRAIN_R+.02 and
             (abs(dy-DRAIN_R)<.022 or math.hypot(dy,max(0,z-DRAIN_SPRING))<DRAIN_R+.028))
            or (dy<DRAIN_R+.02 and z<=DRAIN_FLOOR+.17 and x>=DRAIN_ENTRY))


def packed_image(name,pixels,normal=False):
    height,width=pixels.shape[:2]
    import OpenImageIO as oiio
    with tempfile.TemporaryDirectory(dir=HERE,prefix=".texture-") as scratch:
        path=Path(scratch)/"map.jpg"
        spec=oiio.ImageSpec(width,height,3,oiio.UINT8)
        spec.attribute("CompressionQuality",94 if normal else 91)
        # Preserve independent tangent X/Y components at full chroma resolution.
        spec.attribute("jpeg:subsampling","4:4:4")
        out=oiio.ImageOutput.create(str(path))
        assert out.open(str(path),spec) and out.write_image(np.ascontiguousarray(pixels))
        out.close()
        data=path.read_bytes()
    im=bpy.data.images.new(name,width=width,height=height,alpha=False)
    im.source='FILE';im.filepath_raw="//"+name+".jpg"
    im.colorspace_settings.name='Non-Color' if normal else 'sRGB'
    im.pack(data=data,data_len=len(data))
    return im


def make_materials():
    # The standalone legacy cliff supplies its own embedded basalt textures.
    leaf_color, leaf_normal = ground_cover()
    turf = packed_image("Alpine moss - humus, fronds and clover", leaf_color)
    moss = packed_image("Bryophyte leaf and cushion relief", leaf_normal, True)
    for i,base in enumerate([(.40,.43,.54),(.78,.77,.72),(.055,.071,.113),(1,1,1)]):
        mat=bpy.data.materials.new(MATERIAL_NAMES[i])
        mat.diffuse_color=(*base,1)
        mat.use_nodes=True
        nt=mat.node_tree
        p=nt.nodes.get("Principled BSDF")
        p.inputs["Base Color"].default_value=(*base,1)
        p.inputs["Roughness"].default_value=.87
        tex=nt.nodes.new("ShaderNodeTexImage")
        if i==MOSS:
            tex.image=moss
        pigment=nt.nodes.new("ShaderNodeTexImage")
        if i==MOSS:
            pigment.image=turf
        nt.links.new(pigment.outputs["Color"],p.inputs["Base Color"])
        n=nt.nodes.new("ShaderNodeNormalMap"); n.inputs["Strength"].default_value=[.74,.32,.83,.76][i]
        nt.links.new(tex.outputs["Color"],n.inputs["Color"])
        nt.links.new(n.outputs["Normal"],p.inputs["Normal"])
        MATERIALS.append(mat)


class Fabric:
    """One mesh per module, disconnected physical construction pieces."""
    def __init__(self):
        self.verts=[]; self.faces=[]; self.mats=[]; self.tones=[]; self.face_masks=[]
        self.bank_faces=set()
        self.smooth_faces=set()
        self.turf_ledges=[]
        self.beds=[]      # Course elevations and actual head joints along the facade.
        self.drains=[]    # (tangent metres, outlet elevation, plume length, wet width)
        self.wind={}      # Flexible blade vertices and their maximum travel in metres.

    def part(self,vs,fs,mat=STONE,tone=1.0,mask=1):
        start=len(self.verts)
        self.verts.extend(vs)
        self.faces.extend(tuple(start+i for i in f) for f in fs)
        self.mats.extend([mat]*len(fs)); self.tones.extend([tone]*len(fs))
        self.face_masks.extend([mask]*len(fs))

    def discard_face(self,index):
        del self.faces[index],self.mats[index],self.tones[index],self.face_masks[index]

    def loft(self,rings,mat=STONE,tone=1.0,closed=False):
        n=len(rings[0]); k=len(rings)
        fs=[]
        for i in range(k if closed else k-1):
            for j in range(n):
                a=i*n+j; b=i*n+(j+1)%n
                c=((i+1)%k)*n+(j+1)%n; d=((i+1)%k)*n+j
                fs.append((a,b,c,d))
        if not closed:
            fs.extend([tuple(reversed(range(n))),tuple(range((k-1)*n,k*n))])
        self.part([v for ring in rings for v in ring],fs,mat,tone)

    def block(self,x0,x1,y0,y1,z0,z1,mat=STONE,edge=0,tone=1,mask=1):
        def rect(z,b):
            return [(x0+b,y0+b,z),(x1-b,y0+b,z),(x1-b,y1-b,z),(x0+b,y1-b,z)]
        e=min(edge,(x1-x0)*.22,(y1-y0)*.22,(z1-z0)*.22)
        first=len(self.faces)
        self.loft([rect(z0, e),rect(z0+e,0),rect(z1-e,0),rect(z1,e)] if e>0
                  else [rect(z0,0),rect(z1,0)],mat,tone)
        if not mask:
            self.face_masks[first+3]=0   # meadow side of the backing volume

    def disc(self,profile,n,mat=STONE,cx=0,cy=0,phase=0,tone=1):
        self.loft([[(cx+r*cos(TAU*i/n+phase),cy+r*sin(TAU*i/n+phase),z)
                    for i in range(n)] for r,z in profile],mat,tone)

    def prism(self,section,d0,d1,axis='x',mat=STONE,tone=1):
        f=(lambda u,z,d:(d,u,z)) if axis=='x' else (lambda u,z,d:(u,d,z))
        self.loft([[f(u,z,d) for u,z in section] for d in (d0,d1)],mat,tone)


def stone_skin(g,rim,centre,mat,tone,detailed=True):
    """Inset samples keep a wet bevel, rivulet and dry quarry face distinct
    after glTF interpolates the growth field across a single running stone."""
    middle=len(g.verts);centre=Vector(centre)
    if detailed:
        g.verts.extend(tuple(centre.lerp(Vector(g.verts[i]),.54)) for i in rim)
    peak=len(g.verts);g.verts.append(tuple(centre))
    for j,a in enumerate(rim):
        k=(j+1)%len(rim)
        if detailed:
            g.faces.append((a,rim[k],middle+k,middle+j))
            g.mats.append(mat);g.tones.append(tone);g.face_masks.append(1)
        g.faces.append((middle+j,middle+k,peak) if detailed else (a,rim[k],peak))
        g.mats.append(mat);g.tones.append(tone);g.face_masks.append(1)


def ashlar(g,y0,y1,z0,z1,face,back,side=1,mat=STONE,detailed=True):
    """Two clipped corners and a broad, irregular bevel around a rock face."""
    if y1-y0<.085 or z1-z0<.045:
        return
    w=y1-y0; h=z1-z0
    chip=min(w*.26,h*rng.uniform(.13,.58)); slope=rng.uniform(-1,1)*min(.077,z0*.9)*min(w,1)
    yz=[(y0+chip,z0),(y1,z0+slope),(y1,z1-chip*.65),(y1-chip*.8,z1),
        (y0,z1-slope),(y0,z0+chip*.8)]
    inset=min(rng.uniform(.065,.15),w*.11,h*.19)
    mid=(y0+y1)/2; high=(z0+z1)/2
    tilt=rng.uniform(-.085,.085)
    front=[(face+side*(rng.uniform(-.034,.034)+tilt*(y-mid)/w),mid+(y-mid)*(1-2*inset/w),
            high+(z-high)*(1-2*inset/h)) for y,z in yz]
    first=len(g.faces)
    g.loft([[(back,y,z) for y,z in yz],[(face+side*rng.uniform(.08,.14),y,z) for y,z in yz],front],
           mat,rng.uniform(.72,1))
    g.face_masks[first:first+6]=[0]*6   # recessed returns behind the chipped arris
    g.discard_face(-2)  # the back cap lies entirely inside the backing
    # Sample inside the face as well as on its arris. This keeps a clean stone
    # centre when the joint surrounding it is completely colonised.
    rim=g.faces[-1];tone=g.tones[-1];g.discard_face(-1)
    stone_skin(g,rim,np.mean(front,axis=0),mat,tone,detailed)


def splits(a,b,step,stagger=0):
    n=max(1,round((b-a)/step))
    cuts=[a]+[a+(i+stagger+rng.uniform(-.29,.24))*(b-a)/n for i in range(1,n)]+[b]
    return zip(cuts,cuts[1:])


def fallen_stone(g,point,along,out,width,height,mat=STONE):
    """An angular detached flake, half buried in soil or in a broken wall head."""
    base=Vector(point)
    up=Vector((0,0,1))
    phase=rng.uniform(0,TAU)
    rim=[]
    for j in range(6):
        a=phase+TAU*(j+rng.uniform(-.15,.15))/6
        rim.append(along*width*cos(a)+out*width*.65*sin(a))
    vs=[tuple(base+r-up*height*.70) for r in rim]
    vs.extend(tuple(base+r*rng.uniform(.52,.89)+up*height*rng.uniform(.30,.89)) for r in rim)
    vs.append(tuple(base+rim[0]*.26+up*height))
    g.part(vs,[(i,(i+1)%6,(i+1)%6+6,i+6) for i in range(6)]+
           [(i+6,(i+1)%6+6,12) for i in range(6)],mat,rng.uniform(.44,.82))


def broken_tooth(g,point,along,out,width,depth,height,damage,highest=None):
    """A surviving bedding footprint, with a sheared shoulder and an inclined top."""
    p=Vector(point)
    corners=[(-.50,-.35),(-.32,-.50),(.43,-.50),(.50,-.33),
             (.50,.25),(.25,.50),(-.41,.50),(-.50,.34)]
    windward=rng.choice([-1,1])
    along_tilt=rng.uniform(-.13,.13);out_tilt=rng.uniform(-.12,.12)
    rim=[(u+rng.uniform(-.045,.045),v+rng.uniform(-.04,.04)) for u,v in corners]
    loss=[height*(rng.uniform(.03,.16)+damage*max(0,.5+windward*u)) for u,v in rim]
    lift=max(height-k for k in loss)
    rings=[]
    for layer in range(3):
        ring=[]
        for (u,v),chip in zip(rim,loss):
            z=height-chip+(highest-p.z-lift if highest is not None else 0)
            rise=(0,max(.03,z-rng.uniform(.05,.15)),z)[layer]
            contraction=(.94,1,rng.uniform(.67,.88))[layer]
            ring.append(tuple(p+along*(width*u*contraction+rise*along_tilt)+
                              out*(depth*v*contraction+rise*out_tilt)+Vector((0,0,rise))))
        rings.append(ring)
    g.loft(rings,TRIM,rng.uniform(.54,.99))


def talus(g,variant,radius=0,back=False):
    """A continuous soil mantle from the buried wall contact to the downhill toe.
    The two ends of every curtain use the same profile for modular joins."""
    perimeter=TAU*radius if radius else 24
    sections=(32 if radius>2 else 26) if radius else (18 if back else 36)
    phase=1.73*variant+(.91 if back else 0)
    def profile(s):
        a=TAU*s/perimeter
        blend=1 if radius else sin(a*.5)**2
        swell=.50*sin(2*a+phase)+.30*cos(3*a-1.1*phase)+.20*sin(5*a+.6)
        h=1.83+blend*((.53 if variant==1 else .20)+1.15*swell)
        if variant==2 and not radius and not back:
            h=max(1.32,h-.88*math.exp(-((s-DRAIN_Y)/2.05)**2))
        flare=2.57+blend*(.68*cos(2*a+phase)+.27*sin(5*a-phase))
        # Interpolation across the inscribed polygon slightly shortens its radius.
        return max(1.21,min(3.2,h)),max(1.86 if radius else 1.81,min(3.5,flare))
    def frame(s):
        if radius:
            a=TAU*s/perimeter
            out=Vector((cos(a),sin(a),0))
            return radius*out,Vector((-sin(a),cos(a),0)),out
        return (Vector((5.84 if back else .87,s,0)),Vector((0,1,0)),
                Vector((1 if back else -1,0,0)))
    def surface(s,t):
        origin,along,out=frame(s)
        h,w=profile(s)
        # The toe disappears below grade, so even the downslope side has depth.
        distances=[-.83,-.08,.12*w,.41*w,.68*w,.86*w,w,w+.78,w+1.55,-.83]
        heights=[h-.09,h,h*.95,h*.61,h*.25,h*.095,0,-1.20,-2.8,-2.8]
        if variant==2 and not radius:
            # A washed-out notch feathers sideways into the undisturbed slope.
            # Leave the buried skirt continuous below the stone threshold.
            bank=max(0,min(1,(2.95-abs(s-DRAIN_Y))/.90))
            bank=bank*bank*(3-2*bank)
            if not back and t<6:
                heights[t]=min(heights[t],heights[t]*(1-bank)+1.22*bank)
        if 1<=t<=5:
            # Run wavelets across the contours. The crest slips under the ashlar
            # in irregular lobes; modular ends and the submerged toe stay fixed.
            fade=1 if radius else sin(PI*s/perimeter)**2
            flutter=fade*(.11*sin(TAU*7*s/perimeter+phase+.53*t)
                          +.07*cos(TAU*13*s/perimeter+.37*t))
            distances[t]+=flutter
            if t==1:
                distances[t]-=.14*fade
        if variant==2 and not radius and back:
            distances[t]+=bank*max(0,-.25-distances[t])
        return origin+out*distances[t]+Vector((0,0,heights[t]))
    strips=[[tuple(surface(j*perimeter/sections,t)) for t in range(10)]
            for j in range(sections+(0 if radius else 1))]
    # Open at the mating planes; both ends of a bay have identical turf normals.
    # Closed radial and longitudinal sections keep the soil solid when hillside grade falls.
    fs=[]
    for j in range(sections):
        for k in range(10):
            a=j*10+k;b=j*10+(k+1)%10
            c=((j+1)%len(strips))*10+(k+1)%10;d=((j+1)%len(strips))*10+k
            fs.append((a,b,c,d))
    if not radius:
        fs.extend([tuple(reversed(range(10))),tuple(range(sections*10,sections*10+10))])
    start=len(g.faces)
    g.part([p for row in strips for p in row],fs,MOSS)
    g.bank_faces.update(range(start,start+len(fs)))
    for j in range(len(fs)):
        g.tones[start+j]=.32+.095*sin(2.3*(j%10)+phase)+.13*cos(.08*(j//10))
    for j in range(6 if back else (15 if 0<radius<2 else 24)):
        s=rng.uniform(.65,perimeter-.65); k=rng.choice((2,3,3,4))
        origin,along,out=frame(s)
        p=surface(s,k).lerp(surface(s,k+1),rng.random())
        width=rng.uniform(.13,.52)
        fallen_stone(g,p,along,out,width,width*rng.uniform(.40,.79))
    if variant==2 and not radius and not back:
        apron=[]
        for row,k in enumerate((2,3,4,5,6,7)):
            width=(1.59,1.55,1.29,1.06,.85,.66)[row]
            drift=.14*sin(.78*row)
            for s in (-1,-.76,0,.76,1):
                p=surface(DRAIN_Y+drift+s*width,k)
                if row==0:
                    p.x=.56
                    p.z=DRAIN_FLOOR+.006
                else:
                    p.z+=.09-.23*abs(s)**4
                apron.append(tuple(p))
        faces=[(5*i+j,5*i+j+1,5*i+j+6,5*i+j+5) for i in range(5) for j in range(4)]
        g.part(apron,faces,STONE,.51)


def culvert(g,center,spring,r):
    """Blind drain with a deep return, dark back wall and individually settled arch stones."""
    left,right=center-r,center+r
    g.block(5.45,5.84,left,right,-.02,spring+r+.02,tone=.40,mask=0)
    g.block(.46,5.46,left,right,1.10,1.33,tone=.40)
    rings=[]
    for a in np.linspace(0,PI,22):
        y=center+r*cos(a);z=spring+r*sin(a)
        rings.append([(1.39,y,z),(5.84,y,z),(5.84,y,12.42),(1.39,y,12.42)])
    start=len(g.faces)
    g.loft(rings,STONE,.56)
    for j in reversed(range(len(rings)-1)):
        g.discard_face(start+4*j+2)  # buried against the continuous wall walk
    for j in range(13):
        rings=[]
        for a in ((j+.024)*PI/13,(j+.976)*PI/13):
            rings.append([(x,center+rr*cos(a),spring+rr*sin(a)) for x,rr in
                          [(1.54,r+.48),(rng.uniform(.60,.77),r+.50),(.56,r+.36),
                           (.63,r+.055),(.79,r),(1.54,r)]])
        g.loft(rings,STONE,rng.uniform(.59,.96))
    for side in (-1,1):
        a,b=sorted((center+side*r,center+side*(r+.46)))
        for j in range(5):
            ashlar(g,a,b,spring*j/5+.016,spring*(j+1)/5-.016,.62,1.53)
    for j in range(14):
        x=.65+(j%5)*.95+rng.uniform(0,.33)
        y=left+.40+(j//5)*.96+rng.uniform(-.16,.14)
        start=len(g.faces)
        fallen_stone(g,(x,y,DRAIN_FLOOR+.015),Vector((0,1,0)),Vector((1,0,0)),
                     rng.uniform(.22,.43),rng.uniform(.085,.20))
        g.smooth_faces.update(range(start,len(g.faces)))
    # Low-relief coursed returns. Slightly proud beds and broken bevels catch
    # the mouth light; the dark lime bed shows through between adjacent stones.
    mason=random.Random(9563)
    for side in (-1,1):
        for row in range(4):
            bottom=DRAIN_FLOOR+row*(spring-DRAIN_FLOOR)/4
            top=bottom+(spring-DRAIN_FLOOR)/4-.021
            joints=[1.35]+[1.35+i*.99+.23*(row%2)+mason.uniform(-.13,.13) for i in (1,2,3)]+[5.45]
            for a,b in zip(joints,joints[1:]):
                plane=center+side*r
                front=plane-side*mason.uniform(.026,.057)
                vs=[(a+.012,plane,bottom),(b-.012,plane,bottom),(b-.012,plane,top),(a+.012,plane,top),
                    (a+.048,front,bottom+.018),(b-.043,front,bottom+.026),
                    (b-.059,front,top-.029),(a+.053,front,top-.022)]
                g.part(vs,[(4,5,6,7),(1,2,6,5),(2,3,7,6),(3,0,4,7)],STONE,mason.uniform(.49,.71))


def wall(variant=0):
    g=Fabric()
    sockets=[(5.5,18.5),(3.8,),(19.4,)][variant]
    buttresses=[(1.8,9,16.6,22.4),(1.8,16.1,22.4),(3.35,8.4,21.6)][variant]
    drain,spring,radius=DRAIN_Y,DRAIN_SPRING,DRAIN_R
    cuts=[0,24]+[y+d for y in sockets for d in (-.29,.29)]
    if variant==2:
        cuts.extend([drain-radius,drain+radius])
        culvert(g,drain,spring,radius)
    cuts.sort()
    g.block(.66,5.84,0,24,-2.8,.03,tone=.54,mask=0)
    # Masonry returns into two deep arrow loops on the outer face.
    for a,b in zip(cuts,cuts[1:]):
        if variant==2 and a<drain<b:
            continue
        if any(a<s<b for s in sockets):
            g.block(1.94,5.84,a,b,0,12.42,tone=.54,mask=0)
            g.block(1.39,1.95,a,b,0,5.15,mask=0)
            g.block(1.39,1.95,a,b,7.22,12.42,mask=0)
        else:
            g.block(1.39,5.84,a,b,0,12.42,tone=.57,mask=0)
    n=[19,17,21][variant]
    beds=np.cumsum([rng.uniform(.48,1.43) for _ in range(n)])
    levels=[0]+list(12.23*beds/beds[-1])
    def bed(z,y):
        return z+.19*sin(PI*z/12.23)*(sin(TAU*y/24+.38*z+variant)+.57*sin(3*TAU*y/24-.36*z))
    def fault(z):
        return [6.3,8.4,17.7][variant]+.43*z+.25*sin(z*2.1+variant)
    # Preserve solid flat mating ends; stagger vertical joints through every course.
    for i,(z0,z1) in enumerate(zip(levels,levels[1:])):
        joints=[]
        gaps=[]
        if z1>5.15 and z0<7.22:
            gaps.extend((y-.29,y+.29) for y in sockets)
        if variant==2 and z0<spring+radius+.42:
            width=math.sqrt(max(0,(radius+.42)**2-max(0,z0-spring)**2))
            gaps.append((drain-width,drain+width))
        edges=sorted([0,24]+[v for gap in gaps for v in gap])
        ranges=list(zip(edges[::2],edges[1::2]))
        for a,b in ranges:
            limits=[a]+[r for _,r in splits(a,b,rng.uniform(1.59,3.52),(i%2)*.37)]
            crack=fault((z0+z1)/2)
            broken=(3.3 if variant==1 else 6)<z0<(12.3 if variant==1 else 10.4) and a+.55<crack<b-.55
            if broken:
                limits=sorted([v for v in limits if v in (a,b) or abs(v-crack)>.44]+[crack])
            for l,r in zip(limits,limits[1:]):
                joints.extend((l,r))
                start=len(g.verts)
                face=1.06-.31*max(0,1-z0/3)+rng.uniform(-.155,.12)
                # Frost split through neighbouring courses, widened by settlement.
                spread=.11 if variant==1 else .061
                left=l+(.032+spread if broken and l==crack else .032)
                right=r-(.032+spread if broken and r==crack else .032)
                repaired=((l+r)*.5-[6.3,11.1,18.1][variant])**2/7+((z0-[3.8,6.7,6.2][variant])/2.25)**2<1
                if repaired:
                    mid=z0+(z1-z0)*rng.uniform(.40,.66)
                    for bot,top in [(z0,mid),(mid,z1)]:
                        for u,v in splits(left,right,.72):
                            ashlar(g,u+.018,v-.018,bot+.016,top-.015,face+rng.uniform(.03,.24),1.55,
                                   detailed=False)
                elif rng.random()<.037 and z0>2:
                    # An eroded socket retains one small wedge in a recessed bed.
                    ashlar(g,left,left+(right-left)*rng.uniform(.20,.49),z0+.036,z1-.14,face+.16,1.58,
                           detailed=False)
                else:
                    ashlar(g,left,right,z0+.028,z1-.026,face,1.53,
                           detailed=z0>(4.1 if variant==2 else 2.6))
                for k in range(start,len(g.verts)):
                    x,y,z=g.verts[k]
                    if broken:
                        y+=(fault(z)-crack)*max(0,1-abs(y-crack)/.58)
                    g.verts[k]=(x,y,bed(z,y))
        g.beds.append((z0,z1,sorted(set(joints))))
    for y in sockets:
        for s in [-1,1]:
            cy=y+s*.35
            g.block(1.02,1.98,cy-.065,cy+.065,5.03,7.26,edge=.028)
        g.prism([(y-.51,7.18),(y,7.47),(y+.51,7.18),(y+.46,7.58),
                 (y,7.84),(y-.46,7.58)],.97,1.58,mat=TRIM)
        g.block(.91,1.63,y-.47,y+.47,5.03,5.19,edge=.04)
    for y in buttresses:
        shoulder_row=round(n*(.62 if variant==2 and y==8.4 else .79))
        toe=lambda z: .05+.95*(z/9.4)
        bed_start=len(g.faces)
        g.loft([[(toe(z)+.15,y-w,z),(1.43,y-w,z),(1.43,y+w,z),(toe(z)+.15,y+w,z)]
                for z,w in ((0,.72),(levels[shoulder_row]-.07,.59))])
        g.face_masks[bed_start+3]=0
        for i,(z0,z1) in enumerate(zip(levels[:shoulder_row],levels[1:shoulder_row+1])):
            w=.84-.17*z0/9.4
            reach=rng.uniform(-.045,.075);w+=rng.uniform(-.05,.05)
            shoulder=rng.uniform(.09,.20)
            first=len(g.faces)
            g.loft([[(toe(z)+reach,y-w+shoulder,z),(toe(z)+reach+shoulder,y-w,z+.016),
                     (1.51,y-w,z),(1.51,y+w,z),(toe(z)+reach+shoulder*.68,y+w,z),
                     (toe(z)+reach,y+w-shoulder,z-.014)]
                    for z in (z0+.032,z1-.029)],tone=rng.uniform(.72,.94))
            g.discard_face(first+2)  # rear return is buried in the curtain core
        g.block(0,.99,y-.95,y+.95,0,.28,edge=.045)
        shoulder=levels[shoulder_row]
        g.loft([[(x,y+v,z) for x,v in [(front,-.56),(front+.12,-.74),(1.50,-.70),
                                          (1.50,.67),(front+.13,.72),(front,.59)]]
                for front,z in [(.86,shoulder-.24),(.54,shoulder-.06),(.58,shoulder+.036)]])
        tread=g.faces[-1];g.discard_face(-1)
        stone_skin(g,tread,(.85,y,shoulder+.036),STONE,1)
        g.turf_ledges.append((.66,y,shoulder+.036,-1,0,.88))
    # Sloping corbels support the wall walk and cast an alternating shadow ribbon.
    for i in range(41):
        y=(i+.5)*24/41
        g.loft([[(x,y+dy,z) for x,dy in [(front,-w),(1.48,-w),(1.48,w),(front,w)]]
                for z,front,w in [(11.58,1.04,.13),(12.12,.62,.185),(12.44,.52,.185)]])
    g.block(.54,6,0,24,12.38,12.69,TRIM)
    g.face_masks[-3]=0   # front bed visible between the coping stones
    for l,r in splits(0,24,1.72):
        lip=[(.56,12.39),(.46,12.39),(.42,12.43),(.42,12.66),(.45,12.69),(.56,12.69)]
        g.loft([[(x,y,z) for x,z in lip] for y in (l+.026,r-.026)],TRIM)
    g.block(.52,1.25,0,24,12.69,13.20,STONE)
    g.block(5.37,5.91,0,24,12.69,13.13,STONE)
    count=[19,17,20][variant]
    for i in range(count):
        y=(i+.5)*24/count+rng.uniform(-.12,.12)
        along,out=Vector((0,1,0)),Vector((-1,0,0))
        if variant==1 and i in (9,10):
            fallen_stone(g,(.88,y,13.20),along,out,.27,.12)
            g.turf_ledges.append((.81,y,13.20,-1,0,.73))
            continue
        scar=i in [(3,11),(8,11),(5,14)][variant]
        height=rng.uniform(.34,.57) if scar else rng.uniform(.64,.83)
        broken_tooth(g,(.90,y,13.17),along,out,rng.uniform(.68,1.02),.80,
                     height,.68 if scar else rng.uniform(.12,.38),highest=14 if i==0 else None)
    for count,lip,width in [(20,13.20,.35),(41,12.34,.22)]:
        for i in range(count):
            g.drains.append((i*24/count,lip,6+1.87*sin(i*2.399+lip),width))
    for y in sockets:
        g.drains.append((y,5.03,4.94,.48))
    talus(g,variant)
    talus(g,variant,back=True)
    g.buttresses=buttresses
    g.sockets=sockets
    return g


def sector(g,section,a,b,steps=1,mat=STONE,tone=1):
    g.loft([[(r*cos(t),r*sin(t),z) for r,z in section]
            for t in np.linspace(a,b,steps+1)],mat,tone)


def turret(large,variant=0):
    g=Fabric()
    R,H,n,joints,courses=(4.5,18,28,14,21 if variant else 22) if large else (2.4,14,18,10,15)
    shaft=R*(.778 if large else .815); spring=H*(.788 if large else .85)
    g.disc([(shaft*.976,-2.8),(shaft*.945,0),(shaft*.874,spring),(shaft*.90,H*.915)],2*joints,tone=.62)
    g.face_masks[:]=[0]*len(g.faces)
    g.face_masks[-2:]=[1,1]
    beds=np.r_[0,np.cumsum([rng.uniform(.48,1.65) for _ in range(courses)])]
    beds*=spring/beds[-1]
    def bed(z,a):
        return z+sin(PI*z/spring)*(.205*sin(2*a+.32*z+variant)+.078*sin(5*a-.56*z))
    def fissure(z):
        return 2.31+.113*z+.069*sin(z*2.5+variant)
    for row in range(courses):
        z0,z1=beds[row:row+2]
        base=shaft*(1-.065*row/courses)
        blocks=joints+rng.randint(-4,3)
        widths=np.array([rng.uniform(.59,1.65) for _ in range(blocks)])
        cuts=list(np.r_[0,np.cumsum(widths)/sum(widths)*TAU]+rng.uniform(-.8,.8))
        crack=fissure((z0+z1)/2)
        cracked=(2.1 if variant else 5.2)<z0<spring-.4
        if cracked:
            cuts=sorted([v for v in cuts if abs(v-crack)>.16]+[crack])
        g.beds.append((z0,z1,sorted(t*shaft%(TAU*shaft) for t in cuts[:-1])))
        stones=[]
        for a,b in zip(cuts,cuts[1:]):
            angle=(a+b)*.5
            patch=((angle-(3.74 if variant else 2.64))/.75)**2+((z0/spring-.45)/.20)**2<1
            if patch:
                middle=rng.uniform(.38,.61)
                stones.extend([(a,b,0,middle),(a,(a+b)*.5,middle,1),((a+b)*.5,b,middle,1)])
            elif z0>1.9 and rng.random()<(.064 if variant else .030):
                # Expose a deep section of the mortar core behind a broken face.
                stones.append((a,a+(b-a)*rng.uniform(.21,.50),0,.72))
            else:
                stones.append((a,b,0,1))
        for a,b,v0,v1 in stones:
            r=base+rng.uniform(-.058,.20)*R/4.5
            # Each block has a chipped six-sided outline and an inset, gently
            # crowned face. The buried ring terminates inside the mortar drum.
            chips=[
                (rng.uniform(.06,.20),0),(1,rng.uniform(0,.10)),(1,rng.uniform(.56,.84)),
                (rng.uniform(.68,.96),1),(0,rng.uniform(.89,1)),(0,rng.uniform(.13,.47))]
            if (row+round(a*joints/TAU))%2:
                chips=[(1-u,v) for u,v in reversed(chips)]
            inner=[];face=[];wa=rng.uniform(.025,.065);hz=rng.uniform(.047,.112)
            tilt=rng.uniform(-.085,.085)
            def point(u,v,rad):
                v=v0+(v1-v0)*v
                nominal=z0+.024+v*(z1-z0-.048)
                la=.013+(.035 if cracked and a==crack else 0)
                rb=.013+(.035 if cracked and b==crack else 0)
                ang=a+la+u*(b-a-la-rb)
                if cracked:
                    ang+=(fissure(nominal)-crack)*max(0,1-abs(ang-crack)/.16)
                z=bed(nominal,ang)
                return (rad*cos(ang),rad*sin(ang),z)
            for u,v in chips:
                inner.append(point(u,v,base*.905))
                face.append(point(wa+u*(1-2*wa),hz+v*(1-2*hz),
                                  r+tilt*(u-.5)+rng.uniform(-.029,.029)))
            crown=point(rng.uniform(.34,.69),rng.uniform(.42,.64),r+rng.uniform(.015,.065))
            sides=[(j,(j+1)%6,(j+1)%6+6,j+6) for j in range(6)]
            start=len(g.verts);tone=rng.uniform(.70,1)
            g.part(inner+face,sides,STONE,tone)
            azimuth=(a+b)/2
            shaded=cos(azimuth)*SUN.x+sin(azimuth)*SUN.y<.25
            stone_skin(g,list(range(start+6,start+12)),crown,STONE,tone,shaded and v1-v0>.8 and z0>2.1)
    g.disc([(shaft*1.02,0),(shaft*1.02,H*.026),(shaft*.99,H*.038)],2*joints)
    g.disc([(shaft*.957,spring-.28),(shaft*1.025,spring-.18),(shaft*1.025,spring+.03),
            (shaft*.98,spring+.13)],2*n,TRIM)
    for j in ([2,9,16,20,24] if large else [2,8,12]):
        a=TAU*(j+.5)/n
        g.turf_ledges.append((shaft*1.009*cos(a),shaft*1.009*sin(a),spring+.066,
                              cos(a),sin(a),.80 if large else .49))
    # Each cantilever has a narrow heel, an angled belly and a square springer.
    for i in range(n):
        t=i*TAU/n
        rings=[]
        for z,ro,w in [(spring,shaft*.99,.19),(spring+.26,R*.795,.23),
                      (H*.871,R*.955,.24),(H*.891,R*.979,.255)]:
            w*=TAU*R/n
            rings.append([(r*cos(t)-s*sin(t),r*sin(t)+s*cos(t),z)
                          for r,s in [(shaft*.90,-w),(ro,-w),(ro,w),(shaft*.90,w)]])
        g.loft(rings,STONE,rng.uniform(.80,1))
    # One turned molding around the opening avoids end caps buried inside the collar.
    molding=[(.69,.883),(.953,.883),(.977,.890),(.977,.903),(.961,.907),
             (.963,.937),(1,.940),(1,.947),(.979,.950),(.979,.961),(.725,.961)]
    # The failed arc ends in two exposed fracture faces. A lower, rough bed
    # spans the gap where the carved lip and two whole teeth have fallen away.
    a0=TAU*30/(2*n);a1=TAU*34/(2*n)
    def lost(a):
        return variant and a0<a%TAU<a1
    start=len(g.faces)
    angles=np.linspace(a1,a0+TAU,2*n-3) if variant else np.arange(2*n)*TAU/(2*n)
    def carved_ring(a,end):
        ring=[]
        for r,z in molding:
            skew=.046*sin(r*16+z*41)*max(0,(z-.89)/.07) if end else 0
            ring.append((R*r*cos(a+skew),R*r*sin(a+skew),H*z))
        return ring
    g.loft([carved_ring(a,variant and k in (0,len(angles)-1)) for k,a in enumerate(angles)],
           STONE,closed=not variant)
    stop=len(g.faces)-(2 if variant else 0)
    for k in range(start,stop):
        if (k-start)%len(molding) in (1,2,5,6,7,9):
            g.mats[k]=TRIM
        if (k-start)%len(molding)==4:
            g.mats[k]=TRIM;g.face_masks[k]=0   # inset fascia behind jointed collar
    if variant:
        seat=[(.69,.883),(.95,.883),(.974,.892),(.972,.911),
              (.92,.920),(.82,.914),(.71,.923)]
        sector(g,[(r*R,z*H) for r,z in seat],a0-.045,a1+.045,4,STONE,.60)
    # Jointed fascia stones bridge the bracket heads below the upper molding.
    for i in range(n):
        if lost(TAU*(i+.5)/n):
            continue
        sector(g,[(R*.95,H*.905),(R*.978,H*.906),(R*.979,H*.934),
                  (R*.952,H*.936)],TAU*(i+.017)/n,TAU*(i+.983)/n,2 if large else 1,TRIM,rng.uniform(.73,.99))
    g.disc([(R*.74,H*.901),(R*.74,H*.923)],2*n)
    for i in range(n):
        a=TAU*(i+.46+rng.uniform(-.13,.13))/n
        out=Vector((cos(a),sin(a),0));along=Vector((-sin(a),cos(a),0))
        foot=out*R*.857+Vector((0,0,H*(.917 if lost(a) else .958)))
        pitch=TAU*R/n
        if lost(a) or (not variant and i==round(n*.63)):
            fallen_stone(g,foot+Vector((0,0,.05)),along,out,.25 if large else .16,.17)
            if not variant:
                g.turf_ledges.append((foot.x,foot.y,H*.961,out.x,out.y,.45))
            else:
                for shift in (-.34,.29):
                    fallen_stone(g,foot+along*shift,along,out,.26,.20)
                g.turf_ledges.append((foot.x,foot.y,H*.917,out.x,out.y,.55))
        else:
            damaged=i%n in (4,n//2+2,n-4)
            height=H*.042*(rng.uniform(.39,.69) if damaged else rng.uniform(.74,1))
            broken_tooth(g,foot,along,out,pitch*rng.uniform(.47,.77),R*.212,height,
                         .72 if damaged else rng.uniform(.14,.41),highest=H if i==1 else None)
        pitch=TAU*shaft/n
        for phase,lip,width in [(.94,H*.96,.32),(.50,H*.883,.29)]:
            g.drains.append(((i+phase)*pitch,lip,6+1.9*sin(i*2.4+lip),width*(1 if large else .76)))
    if variant:
        for a in (2.37,3.44,3.58,4.72):
            g.drains.append((a*shaft,spring+.30,10.7,.61))
    talus(g,variant,radius=shaft)
    return g


def cliff():
    g=Fabric()
    joints=29; beds=28
    widths=np.array([rng.uniform(.75,2.9) for _ in range(joints)])
    edges=np.r_[0,np.cumsum(80*widths/widths.sum())]
    stations=[]
    # Sharp breaks and undercut lips occur at different positions on each joint.
    for j in range(joints):
        for f in [0,.12,rng.uniform(.26,.38),rng.uniform(.53,.70),.87]:
            stations.append((j,f))
    stations.append((joints-1,1))
    step_noise=[rng.uniform(-1,1) for _ in range(joints)]
    levels=[0]+[(i+rng.uniform(-.26,.26))/beds for i in range(1,beds)]+[1]
    vs=[]; fs=[]; tones=[]
    def geology(j,f,t):
        y=edges[j]+(edges[j+1]-edges[j])*f
        u=TAU*y/80
        drift=sin(PI*y/80)*(2.5*sin(5.1*t+u)+1.9*t+1.2*sin(21*t+2*u)
                             +.83*sin(36*t+3*u)+.6*sin(7*u+11*t))
        # Regional folding changes orientation along strike. Vertical spacing is
        # deliberately asynchronous; there is no row of aligned fracture tips.
        h=t*(213+9*cos(u)+14*sin(2*u-.7)+7*sin(5*u+.5)+3*cos(11*u))
        h+=sin(PI*t)*(2.3*sin(2*u+7*t)+2.1*sin(8*u-3*t))
        broad=12+6*sin(u+1.3*t)+5*cos(3*u-2*t)+2.6*sin(7*u+5*t)
        peak=(1-abs(2*f-1))**.58
        pitch=.49+.51*sin(16.0*t+j*2.31+2.2*sin(7*t+j))
        cleavage=peak*(1.0+6.8*pitch+1.8*step_noise[j])
        fault=sin(32*t+2*u+1.33*sin(3*u+7*t))
        beds_shift=1.6*sin(25*t+2*u)+1.8*sin(13*t+u)+1.85*math.tanh(4*fault)
        return (broad+7*t-cleavage+beds_shift,y-40+drift,h)
    for k,t in enumerate(levels):
        for j,f in stations:
            vs.append(geology(j,f,t))
    stride=len(stations)
    for k in range(beds):
        for j in range(stride-1):
            a=k*stride+j; b=a+1; c=a+stride; d=c+1
            fs += [(a,b,d),(a,d,c)] if (j+k)%3 else [(a,b,c),(b,d,c)]
            tone=.74+.12*sin(j*.9)+.07*sin(j*3.7+k*.61)
            tones += [tone,tone*rng.uniform(.95,1.035)]
    # Across the crest, strata form broken terraces rather than extruding the
    # front silhouette wholesale to the back of the slab.
    def inland(k,j,depth):
        x,y,z=vs[k*stride+j]
        u=TAU*(y+40)/80; q=levels[k]
        xx=x+(55+3.4*cos(3*u+2*q)+2.9*sin(5*u-3*q)-x)*depth
        bed=8*sin(3*u+depth*4.1)+6*sin(6*u-2.7*depth)
        zz=z-q*depth*(19+bed)-q*sin(PI*depth)*(6-5*cos(5*u+3*depth))
        return (xx,y,zz)
    depths=[0,.22,.53,.78,1]
    def surface(lattice):
        grid=[]
        for row in lattice:
            grid.append(list(range(len(vs),len(vs)+len(row))));vs.extend(row)
        for a,b in zip(grid,grid[1:]):
            for j in range(len(a)-1):
                fs.extend([(a[j],a[j+1],b[j]),(a[j+1],b[j+1],b[j])]); tones.extend([.80,.83])
    for k in [0,beds]:
        surface([[inland(k,j,d) for j in range(stride)] for d in depths])
    for j in [0,stride-1]:
        surface([[inland(k,j,d) for d in depths] for k in range(beds+1)])
    surface([[inland(k,j,1) for j in range(stride)] for k in [0,7,14,21,beds]])
    g.part(vs,fs,ROCK)
    g.tones[:]=tones
    # Spalled plates overlap the main joints. Each lens has a steep fracture
    # plane, a thin return to the mother rock, and an oblique broken toe.
    for _ in range(150):
        j=rng.randrange(1,joints-1); t=rng.uniform(.065,.93)
        x,y,z=geology(j,.5,t)
        w=min(rng.uniform(.5,2.2),.50*(edges[j+1]-edges[j])+.35)
        h=rng.uniform(2.7,11); s=rng.uniform(-2.4,2.4)
        outline=[(y-w+s,z-h*.72),(y+w*.27+s,z-h),(y+w,z-h*.24),
                 (y+w*.62-s,z+h*.82),(y-w*.26-s,z+h),(y-w*1.15,z+h*.18)]
        front=[(x-1.25+(.47*i if i<3 else -.10*i),yy,zz) for i,(yy,zz) in enumerate(outline)]
        # A second frost break truncates the end of some scales.
        if rng.random()<.28:
            front[1]=tuple(Vector(front[1]).lerp(Vector(front[3]),rng.uniform(.16,.42)))
        back=[(x+1.65,yy,zz) for yy,zz in outline]
        hinge=(x-rng.uniform(1.6,2.8),y-.27*w,z+.13*h)
        g.part(back+front+[hinge],[tuple(range(6))]+[(i,(i+1)%6,(i+1)%6+6,i+6) for i in range(6)]
               +[(i+6,(i+1)%6+6,12) for i in range(6)],ROCK,rng.uniform(.62,.95))
    v=np.array(g.verts)
    lo=v.min(axis=0); hi=v.max(axis=0)
    v=(v-lo)/(hi-lo)*[60,80,240]+[0,-40,0]
    g.verts=v.tolist()
    return g


def arch_point(axis,u,d,z):
    return (d,u,z) if axis=='x' else (u,d,z)


def vault(g,axis,center,spring,r,half,top,d0,d1,n=28):
    """Full-depth extrados/spandrel volume with a clear semicircular intrados."""
    pts=[(center+half,spring)]+[(center+r*cos(a),spring+r*sin(a))
                                for a in np.linspace(0,PI,n+1)]+[(center-half,spring)]
    # Quad strips between the soffit and the horizontal bed avoid fan-shaped shading.
    rings=[[arch_point(axis,u,d0,z),arch_point(axis,u,d1,z),
            arch_point(axis,u,d1,top),arch_point(axis,u,d0,top)] for u,z in pts]
    g.loft(rings,STONE,.88)


def archivolts(g,axis,center,spring,r,orders,stone_width,throat,step,n):
    for side in [-1,1]:
        for o in range(orders):
            ri=r+o*stone_width; ro=ri+stone_width
            d=side*(throat+(o+1)*step)
            # The fascia, chamfer, fillet and deep soffit are all cut into each voussoir.
            profile=[(ri,d-side*(step+.16)),(ri,d-side*.095),(ri+.085,d),
                     (ro-.085,d),(ro,d-side*.055),(ro,d-side*(step+.16))]
            # A recessed strip of bedding is visible through each radial joint.
            bed=d-side*.14
            vs=[arch_point(axis,center+rr*cos(a),bed,spring+rr*sin(a))
                for a in np.linspace(0,PI,n+1) for rr in (ri,ro)]
            g.part(vs,[(j,j+1,j+3,j+2) for j in range(0,2*n,2)],
                   TRIM if o%2==0 else STONE,mask=0)
            for j in range(n):
                angles=((j+.019)*PI/n,(j+.981)*PI/n)
                rings=[]
                worn=rng.randrange(2)
                chip=rng.uniform(.08,.34) if rng.random()<.28 else rng.uniform(.02,.09)
                for k,a in enumerate(angles):
                    ring=[]
                    for idx,(rr,dd) in enumerate(profile):
                        arris=k==worn and idx in (2,3)
                        rr+=chip*.33 if arris and idx==2 else 0
                        recess=side*chip if arris else 0
                        ring.append(arch_point(axis,center+rr*cos(a),dd-recess,spring+rr*sin(a)))
                    rings.append(ring)
                g.loft(rings,TRIM if o%2==0 else STONE,rng.uniform(.83,1))
                g.face_masks[-2:]=[0,0]  # radial joint beds in the archivolt


def flute(g,cx,cy,z0,z1,r,small=False):
    # A shallow concave scallop between each pair of fillets cuts cleanly into the shaft.
    count=7 if small else 10
    sect=[(TAU*(j+off)/count,fac) for j in range(count)
          for off,fac in [(0,1),(.21,.99),(.56,.80)]]
    g.loft([[(cx+r*k*cos(a),cy+r*k*sin(a),z) for a,k in sect] for z in (z0,z1)],TRIM,.93)
    for z,flip in [(z0,1),(z1,-1)]:
        g.disc([(r*1.22,z),(r*1.22,z+flip*.13),(r*1.04,z+flip*.25)],count,TRIM,cx,cy)


def paving(g,a,b,width,rows,height,stations=()):
    """Tessellate the actual riding surface, including its flush mortar joints."""
    def strip(left,right,y0,y1,tone,mask=1):
        levels=[y0]+[y for y in stations if y0<y<y1]+[y1]
        vs=[(x,y,height(y)) for y in levels for x in (left,right)]
        faces=[(i,i+1,i+3,i+2) for i in range(0,len(vs)-2,2)]
        g.part(vs,faces,STONE,tone,mask)
    for row in range(rows):
        y0=a+(b-a)*row/rows; y1=a+(b-a)*(row+1)/rows
        strip(-width/2,width/2,y0,y0+.022,.53,0)
        for left,right in splits(-width/2,width/2,2.17,(row%2)*.39):
            edge=left if left==-width/2 else left+.022
            if edge>left:
                strip(left,edge,y0+.022,y1,.54,0)
            strip(edge,right,y0+.022,y1,rng.uniform(.75,1))


def roundel(g,u,z,axis,d,side,r):
    # The four broad lobes are raised around a recessed central boss.
    rings=[]
    for a in [TAU*j/16 for j in range(16)]:
        shape=r*(.88+.12*cos(4*a))
        rings.append([arch_point(axis,u+rr*cos(a),d+side*dd,z+rr*sin(a))
                      for rr,dd in [(r,0),(r,.11),(shape*.73,.15),(shape*.63,.04)]])
    g.loft(rings,TRIM,closed=True)


def aqueduct():
    g=Fabric()
    spring=-9.45; r=6.65
    for c in [-9,9]:
        vault(g,'x',c,spring,r,9,-.69,-3.04,3.04)
        archivolts(g,'x',c,spring,r,3,.54,2.98,.35,18)
    for pos,width in [(-18,1),(0,2),(18,1)]:
        a=max(-18,pos-2.35); b=min(18,pos+2.35)
        g.block(-3.03,3.03,a,b,-18,spring,edge=.10)
        centers=[pos-.72,pos+.72] if width==2 else [pos+.94 if pos<0 else pos-.94]
        for x in [-3.06,3.06]:
            for y in centers:
                flute(g,x,y,-17.12,spring-.24,.54)
        for z,h,xx in [(-18,.54,3.67),(-17.47,.38,3.48),(spring-.38,.38,3.69)]:
            g.block(-xx,xx,a,b,z,z+h,TRIM,edge=.055)
        # The outer arch orders descend into matching rectangular responds.
        for edge,sign in [(a,1),(b,-1)]:
            if abs(edge)==18:
                continue
            for o in range(3):
                y0=edge+sign*(o+.02)*.54; y1=edge+sign*(o+.98)*.54
                x=2.98+(o+1)*.35
                g.block(-x,x,min(y0,y1),max(y0,y1),-17.40,spring,TRIM if o%2==0 else STONE,.035)
    g.block(-4.23,4.23,-18,18,-1.15,-.68,TRIM)
    g.block(-4.50,4.50,-18,18,-.68,0,STONE)
    # The flags replace the top polygon, leaving one unbroken collision surface.
    g.discard_face(-1)
    paving(g,-18,18,9,25,lambda y:0)
    for side in [-1,1]:
        roundel(g,0,-4.3,'x',side*3.04,side,1.03)
    for side in [-1,1]:
        c=side*4.1
        g.block(c-.285,c+.285,-18,18,0,.56,STONE)
        g.block(c-.37,c+.37,-18,18,.51,.75,TRIM,.05)
        for j in range(24):
            y=-18+(j+.5)*1.5
            g.block(c-.296,c+.296,y-.72,y+.72,.08,.47,STONE,.035,rng.uniform(.81,.98))
    return g


def pinnacle(g,x,y):
    g.block(x-.54,x+.54,y-.54,y+.54,22.45,23.18,TRIM,.075)
    g.block(x-.39,x+.39,y-.39,y+.39,23.1,24.35,STONE,.075)
    g.block(x-.47,x+.47,y-.47,y+.47,24.16,24.36,TRIM,.045)
    g.disc([(.57,24.30),(.13,25.43),(.095,25.62),(.018,26)],4,TRIM,x,y,PI/4)


def gate():
    g=Fabric(); r=9; spring=9.2
    vault(g,'y',0,spring,r,13.46,20.96,-1.12,1.12,34)
    archivolts(g,'y',0,spring,r,4,.61,1.07,.31,16)
    for side in [-1,1]:
        for u in [-9.4,9.4]:
            roundel(g,u,18.35,'y',side*1.12,side,1.01)
    for s in [-1,1]:
        a,b=sorted((s*9,s*13.46))
        g.block(a,b,-1.12,1.12,0,spring)
        for o in range(4):
            a,b=sorted((s*(9+o*.61),s*(9+(o+1)*.61)))
            depth=1.07+(o+1)*.31
            g.block(a,b,-depth,depth,0,spring,TRIM if o%2==0 else STONE,.035)
        a,b=sorted((s*11.46,s*13.6))
        g.block(a,b,-1.68,1.68,0,22.57,STONE,.075)
        g.block(a-.14,b+.14,-2.35,2.35,0,.63,TRIM,.11)
        g.block(a-.05,b+.05,-2.12,2.12,.63,.94,STONE,.09)
        for face in [-1,1]:
            for u in [11.68,12.61,13.40]:
                flute(g,s*u,face*1.78,.91,19.96,.27,True)
            for u in [12.13,13.03]:
                c=s*u; rad=.442; d=face*1.93
                poly=[(c-rad,18.90),(c-rad*.56,19.76),(c,20.27),(c+rad*.56,19.76),
                      (c+rad,18.90),(c+rad*.70,19.09),(c+rad*.39,19.70),
                      (c,20.01),(c-rad*.39,19.70),(c-rad*.70,19.09)]
                g.prism(poly,d-.13,d+.13,axis='y',mat=TRIM)
        for face in [-1,1]:
            pinnacle(g,s*12.68,face*1.48)
    g.block(-13.74,13.74,-2.50,2.5,20.75,21.10,TRIM,.075)
    # Through gallery. The two rows have real daylight behind each lancet.
    count=19; pitch=26.8/count
    for face in [-1,1]:
        d=face*1.78
        for j in range(count+1):
            u=-13.4+j*pitch
            g.block(u-.15,u+.15,d-.185,d+.185,21.08,22.94,TRIM)
        for j in range(count):
            c=-13.4+(j+.5)*pitch
            h=pitch*.5
            section=[(c-h,22.31),(c-.32,22.79),(c,23.09),
                     (c+.32,22.79),(c+h,22.31),(c+h,23.31),(c-h,23.31)]
            g.prism(section,d-.195,d+.195,axis='y',mat=TRIM)
    g.block(-13.69,13.69,-2.12,2.12,23.26,23.58,TRIM,.065)
    return g


def ramp():
    g=Fabric()
    height=lambda y: 4.2*(max(0,y)/18)**1.84
    steps=48
    ys=np.linspace(0,18,steps+1)
    # The first transverse edge is shared by the top and underside at z=0.
    sec=[(0,0),(18,0)]+[(float(y),height(y)) for y in ys[:0:-1]]
    n=len(sec)
    vs=[(x,y,z) for x in (-3.79,3.79) for y,z in sec]
    g.part(vs,[tuple(range(n)),tuple(range(n,2*n)),(0,1,n+1,n),(1,2,n+2,n+1)],STONE,.88)
    g.face_masks[:2]=[0,0]
    paving(g,0,18,7.58,16,lambda y:float(np.interp(y,ys,[height(v) for v in ys])),ys)
    for side in [-1,1]:
        for row in range(9):
            z=row*.47
            start=18*((z+.055)/4.2)**(1/1.84)
            if start>=18:
                break
            for a,b in splits(start,18,1.31,(row%2)*.31):
                a+=.017; b-=.017
                if b-a<.12:
                    continue
                mid=(a+b)*.5
                yl=[b,mid,a]
                section=[(a,z+.012),(b,z+.012)]+[(y,min(z+.448,height(y)-.012)) for y in yl]
                front=side*rng.uniform(3.85,3.96)
                chip=min((b-a)*.29,rng.uniform(.07,.31))
                section.insert(2,(b,section[2][1]-min(.14,(section[2][1]-z)*.42)))
                section[3]=(b-chip,min(z+.448,height(b-chip)-.012))
                g.prism(section,side*3.70,front,tone=rng.uniform(.69,.96))
        joints=[2.6*j+.17*sin(2*j) for j in range(1,7)]
        curb_ys=sorted([*np.linspace(0,18,48),*(y+d for y in joints for d in (-.022,.022))])
        rings=[]
        for y in curb_ys:
            top=height(y)
            rise=.135*min(1,y*.8,(18-y)*.8)
            rings.append([(side*x,y,z) for x,z in [(3.47,max(0,top-.075)),(4,max(0,top-.075)),
                        (4,top+rise*.62),(3.95,top+rise),(3.52,top+rise),(3.47,top+rise*.56)]])
        first=len(g.faces)
        g.loft(rings,TRIM,.94)
        for k,(a,b) in enumerate(zip(curb_ys,curb_ys[1:])):
            if any(abs((a+b)/2-y)<.022 for y in joints):
                g.face_masks[first+6*k:first+6*(k+1)]=[0]*6
        # At the flush launch entry this section is a single horizontal edge.
        g.discard_face(-2)
    return g


def grow_on_ledges(name,g):
    """Find the step in the real surface with horizontal rays, then wrap a
    cushion and its hanging skirt around that lip. Blades root in the cushion."""
    randomizer=random.Random(8801+NAMES.index(name))
    uniform=randomizer.uniform
    tree=BVHTree.FromPolygons(g.verts,g.faces)
    bounds=np.asarray(g.verts)
    lo,hi=bounds.min(axis=0)-1e-6,bounds.max(axis=0)+1e-6
    colonies=[]
    def plant(x,y,z,nx,ny,width,curtain=False):
        normal=Vector((nx,ny,0)).normalized()
        tangent=Vector((-normal.y,normal.x,0))
        center=Vector((x,y,z))
        def surface(u,v):
            return tree.ray_cast(center+tangent*u+Vector((0,0,v))+normal*125,-normal,260)[0]
        # Catch a joint a little above or below the seed, including wandering courses.
        best=-1e8; anchor=None
        for j in range(-5,6):
            v=j*.095*min(3,max(.6,width))
            point=surface(0,v)
            above=surface(0,v+.045*min(6,width))
            if point is None or above is None:
                continue
            step=(point-above).dot(normal)-abs(j)*.003
            if step>best:
                anchor=point;best=step
        if anchor is None:
            return
        center=anchor
        vs=[];fs=[];pigments=[];wind={}
        def skin(u,h):
            contact=surface(u,h)
            if contact is None:
                return None
            depth=(contact-center).dot(normal)
            if abs(depth)>max(.65,width*1.1):
                return None
            # Above a lip the next ray can land on the backing stone. Let
            # a pillow curl over the lip rather than stretching a face across a slot.
            depth=max(-width*.20,min(width*.32,depth))
            return center+tangent*u+Vector((0,0,h))+normal*depth
        def vertex(u,h,bulge):
            contact=skin(u,h)
            if contact is None:
                return None
            p=contact+normal*bulge
            vs.append(tuple(p))
            return len(vs)-1
        def face(face_ids,tone):
            if None not in face_ids:
                fs.append(face_ids);pigments.append(tone)

        height=width*uniform(.16,.24)
        bark=uniform(.12,.43)
        roots=[];grass_roots=[];up=Vector((0,0,1))
        for lobe in range(2):
            u=(lobe-.5)*width*uniform(.24,.42)
            w=width*uniform(.26,.47);h=height*uniform(.72,1.13)
            point,n,_,_=tree.ray_cast(center+tangent*u+normal*125,-normal,260)
            if point is None or abs((point-center).dot(normal))>width*.60:
                continue
            if n.dot(normal)<0:
                n=-n
            # Set cushions on the actual tread where one exists. On a sheer
            # face their intersecting root rings instead follow the local rock.
            ledge,top,_,_=tree.ray_cast(point-normal*.045*width+up*height,-up,height*1.6)
            # The construction BVH precedes winding correction. A downward
            # first hit identifies the tread with either input winding.
            on_tread=ledge is not None and abs(top.z)>.55
            if on_tread:
                point,n=ledge,(top if top.z>0 else -top)
            axis=(tangent-n*tangent.dot(n)).normalized()
            other=n.cross(axis)
            offset=len(vs)
            perimeter=[]
            for j in range(6):
                a=TAU*(j+uniform(-.19,.19))/6
                rim=axis*w*cos(a)*uniform(.68,1.17)+other*h*sin(a)*uniform(.64,1.27)
                perimeter.append(rim)
                # Trace each rim into its own local piece of masonry. This
                # avoids a flat hexagon hanging across two uneven blocks.
                edge=point+rim
                hit=tree.ray_cast(edge+n*h*.82,-n,h*1.32)[0]
                vs.append(tuple((hit if hit is not None else edge)-n*h*.19))
            for j,rim in enumerate(perimeter):
                vs.append(tuple(point+rim*uniform(.62,.83)+n*h*uniform(.18,.38)))
                k=(j+1)%6
                face((offset+j,offset+k,offset+6+k,offset+6+j),bark)
            for sign in (-1,1):
                crown=point+axis*(sign*w*.30)+n*h*uniform(.44,.68)
                vs.append(tuple(crown))
                roots.append((crown,axis,w))
                if on_tread:
                    grass_roots.append(roots[-1])
            for a,b,peak in [(0,1,7),(1,2,7),(2,3,6),(3,4,6),
                             (4,5,6),(5,0,7),(2,6,7),(5,7,6)]:
                face((offset+6+a,offset+6+b,offset+6+peak),bark+uniform(.17,.35))
        if not roots:
            return
        if curtain:
            for _ in range(randomizer.randint(2,3)):
                u=uniform(-.46,.46)*width
                length=width*uniform(.36,1.02)
                w=width*uniform(.035,.075)
                drift=width*uniform(-.29,.29)
                last=None
                for j,f in enumerate([0,.26,.65,1]):
                    s=u+drift*f+sin(1.8*PI*f)*w*1.22
                    v=-height*.28-f*length
                    span=w*(1-f)
                    if j==3:
                        tip=vertex(s,v,.022)
                        face((*last,tip),bark+.09)
                    else:
                        pair=(vertex(s-span,v,.021),vertex(s+span,v+.22*span,.032))
                        if last:
                            face((last[0],last[1],pair[1],pair[0]),bark+uniform(.01,.18))
                        last=pair
        # Splayed sedge fans with folded tips, in small groups along the moss lip.
        for _ in range(randomizer.randint(7,11) if grass_roots else 0):
            root,axis,w=randomizer.choice(grass_roots)
            foot=root+axis*uniform(-.11,.11)*w-up*width*.024
            length=min(.67,width*uniform(.22,.57)) if name!="cliff_slab" else width*uniform(.18,.39)
            direction=tangent*uniform(-1.10,1.10)+normal*uniform(.04,.53)
            lean=direction*length
            span=(tangent+normal*uniform(-.6,.6))*length*uniform(.020,.049)
            mid=foot+Vector((0,0,length*.67))+lean*.43
            tip=foot+Vector((0,0,length*uniform(.81,1)))+lean
            idx=len(vs)
            vs.extend(map(tuple,[foot-span,foot+span,mid+span*.54,mid-span*.54,tip]))
            wind.update({idx+2:length*.36,idx+3:length*.36,idx+4:length})
            shade=uniform(.56,.99)
            face((idx,idx+1,idx+2,idx+3),shade-.16)
            face((idx+3,idx+2,idx+4),shade)
        if not fs:
            return
        # Keep whole leaves and pillows inside the modular envelope. Where a
        # lobe reaches a kit boundary discard that face, never flatten a tuft.
        valid=[all(lo[k]<=p[k]<=hi[k] for k in range(3)) and
               (name!="bastion_ramp" or p[2]<4.2*(p[1]/18)**1.84-.02) and
               (name!="aqueduct_arch" or p[2]<-.02) for p in vs]
        def clears_drain(f):
            points=[vs[v] for v in f]
            if any(x<.70 and abs(y-DRAIN_Y)<1.61 and z<1.53 for x,y,z in points):
                return False
            return not near_bore(points,.04+.44*max(wind.get(v,0) for v in f))
        kept=[(f,t) for f,t in zip(fs,pigments) if all(valid[v] for v in f)
              and (name!="fortress_wall_bay_c" or clears_drain(f))]
        if not kept:
            return
        used=sorted({v for f,_ in kept for v in f});remap={v:i for i,v in enumerate(used)}
        first=len(g.faces);start=len(g.verts)
        g.part([vs[i] for i in used],[tuple(remap[v] for v in f) for f,_ in kept],MOSS)
        g.wind.update({start+remap[i]:w for i,w in wind.items() if i in remap})
        g.tones[first:]=[t for _,t in kept]
        colonies.append(tuple(anchor))

    if is_wall(name):
        for y in g.buttresses:
            for z,w in [(.64,.95),(2.0,.72),(5.1,.62)]:
                plant(1,y+uniform(-.37,.34),z,-1,0,w,z>4)
        for y in [2.6,4.1,5.55,5.95,8.5,11.4,14.8,15.4,18.55,21.6]:
            plant(1,y,uniform(11.63,12.37),-1,0,uniform(.49,.98),True)
        for y in g.sockets:
            plant(1,y,5.17,-1,0,.57,True)
            plant(1,y,7.52,-1,0,.56,True)
        for y in [3.4,7.5,11.4,16.4,19.3]:
            plant(1,y,uniform(.45,4.7),-1,0,uniform(.45,1.05),True)
        # Fans spread sideways from moist buttress returns. Stagger patches
        # through the lower courses instead of constructing a level green belt.
        for y in g.buttresses:
            for k in range(6):
                along=y+(-1 if k%2 else 1)*uniform(.58,1.22)
                plant(1,along,uniform(.32,3.5) if k<4 else uniform(3.5,8.8),
                      -1,0,uniform(.78,1.36),k%3==0)
        for j in range(5):
            plant(1,(j+.45)*24/9,uniform(.32,1.78),-1,0,uniform(.72,1.28))
        if name.endswith("_c"):
            for y,z,w in [(9.8,8.2,1.6),(10.3,7.6,1.4),(10.8,6.9,1.2),(10.3,5.9,1.5),
                          (11.1,5.1,.73),(13.65,4.55,.43),(14.08,4.03,.48)]:
                plant(1,y,z,-1,0,w,True)
    elif "turret" in name:
        large=is_large(name); spring=14.18 if large else 11.9
        for j in range(29 if large else 15):
            a=j*2.39996+uniform(-.19,.19)
            z=randomizer.choice([spring-.19,spring+.18,spring*1.10,uniform(.68,3.1),uniform(2.1,spring-.8)])
            width=uniform(.44,1.08)* (1 if large else .66)
            plant(0,0,z,cos(a),sin(a),width,j%4!=0)
        for j in range(36 if large else 14):
            a=j*2.39996+.16*sin(j)
            z=uniform(.38,3.5) if j%3 else spring+uniform(-.92,.12)
            width=uniform(.75,1.40)*(1 if large else .65)
            plant(0,0,z,cos(a),sin(a),width,j%3==0)
        if name.endswith("_b"):
            for j in range(13):
                a=3.49+.058*sin(j*.6)+uniform(-.10,.10)
                plant(0,0,spring-j*.64,cos(a),sin(a),uniform(.82,1.36),True)
    elif name=="cliff_slab":
        # Rock cleavage exposes small inclined shelves at the top of spalls.
        # Seed their actual exposed upper faces, separately from the hanging
        # cushions on the steep sides of the same clefts.
        candidates=[]
        for face in g.faces:
            points=[Vector(g.verts[i]) for i in face]
            p=sum(points,Vector())/len(points)
            if not (10<p.z<210 and abs(p.y)<36):
                continue
            normal=(points[1]-points[0]).cross(points[2]-points[0]).normalized()
            if abs(normal.z)<.55:
                continue
            view=Vector((-1,-.08,.14)).normalized()
            if tree.ray_cast(p+view*.06,view,100)[0] is None:
                candidates.append(p)
        randomizer.shuffle(candidates)
        for p in candidates:
            if any((p-Vector(q[:3])).length<5 for q in g.turf_ledges):
                continue
            g.turf_ledges.append((*p,-1,0,uniform(.75,1.42)))
            if len(g.turf_ledges)>=11:
                break
        for j in range(41):
            y=uniform(-36,36);z=uniform(9,210)
            for k in range(randomizer.randint(2,4)):
                plant(0,y+uniform(-1.5,1.5),z-k*uniform(.8,2.3),-1,0,uniform(1.2,3.25),True)
    elif name=="aqueduct_arch":
        for s in [-1,1]:
            for y in [-16.9,-1.2,.8,16.85]:
                for z in [-17.42,-9.65]:
                    plant(0,y,z,s,0,uniform(.62,1.03),True)
            for y in [-15.6,-11.4,-8.1,-2.9,1.3,6.5,10,13.7,16]:
                plant(0,y,-1.18,s,0,uniform(.62,.92),True)
            for y in [-17,-16,-1,1,16,17]:
                plant(0,y,uniform(-17.4,-15.9),s,0,uniform(.80,1.25))
    elif name=="gate_arch":
        for s in [-1,1]:
            for x in [-12.8,-11.9,11.7,12.65]:
                for z in [.70,9.18,19.93]:
                    plant(x,0,z,0,s,uniform(.42,.82),z>.9)
            for x in [-9.3,-6,2.3,6.5,10]:
                plant(x,0,20.68,0,s,uniform(.50,.77),True)
            for x in [-12.9,-11.8,11.65,12.82]:
                plant(x,0,uniform(.32,1.1),0,s,uniform(.64,1.1))
    else:
        for side in [-1,1]:
            for j in range(25):
                y=uniform(6.7,17.3)
                z=uniform(.15,4.2*(y/18)**1.84-.18)
                plant(0,y,z,side,0,uniform(.24,.54),j%3==0)
    for x,y,z,nx,ny,width in g.turf_ledges:
        # A horizontal turf bed between corbel heels / on the shoulder coping.
        # Sink the rim in the tread. The grass fans all share roots on its dome.
        outward=Vector((nx,ny,0));along=Vector((-ny,nx,0));up=Vector((0,0,1))
        origin=Vector((x,y,z))
        origin=tree.ray_cast(origin+up*.15,-up,.35)[0]
        if origin is None:
            continue
        colonies.append(tuple(origin));roots=[]
        for shift,size in [(-.20,1),(.24,.67)]:
            p=origin+along*(shift*width)
            rings=[]
            outline=[uniform(.63,1.24) for _ in range(7)]
            for lift,r in [(-.039,1),(.049,.65)]:
                ring=[]
                for j in range(7):
                    a=TAU*j/7;h=lift+uniform(-.022,.022)
                    ring.append(tuple(p+along*(cos(a)*width*.39*r*size*outline[j])+
                                      outward*(sin(a)*width*.15*r*size*outline[j])+up*h*width))
                rings.append(ring)
            cap=p+up*(.115*width*size)
            vs=rings[0]+rings[1]+[tuple(cap)]
            sides=[(j,(j+1)%7,(j+1)%7+7,j+7) for j in range(7)]
            dome=[(j+7,(j+1)%7+7,14) for j in range(7)]
            g.part(vs,sides+dome,MOSS,uniform(.38,.54));roots.append(cap)
        for j in range(25):
            root=(randomizer.choice(roots)+along*uniform(-.19,.19)*width+
                  outward*uniform(-.045,.045)*width-up*.027)
            length=width*uniform(.13,.51)
            lean=along*uniform(-1.25,1.25)+outward*uniform(-.12,.76)
            half=(along+outward*uniform(-.7,.7))*length*uniform(.025,.052)
            mid=root+(up*.62+lean*.40)*length
            tip=root+(up*uniform(.76,.96)+lean)*length
            if j<10:
                start=len(g.verts)
                g.part([tuple(p) for p in [root-half,root+half,mid+half*.56,mid-half*.56,tip]],
                       [(0,1,2,3),(3,2,4)],MOSS,uniform(.70,.99))
                g.tones[-2]*=.67
                g.wind.update({start+2:length*.36,start+3:length*.36,start+4:length})
            else:
                g.wind[len(g.verts)+2]=length
                g.part([tuple(p) for p in [root-half,root+half,tip]],[(0,1,2)],MOSS,uniform(.52,.94))
    return colonies


def make_object(name,g):
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(g.verts,[],g.faces)
    mesh.update()
    obj=bpy.data.objects.new(name,mesh); bpy.context.collection.objects.link(obj)
    used=sorted(set(g.mats))
    for i in used:
        mesh.materials.append(MATERIALS[i])
    # Face tone is kept on the bmesh so recalculation preserves its association.
    mesh.polygons.foreach_set("material_index",np.asarray([used.index(i) for i in g.mats],dtype=np.int32))
    for i in g.smooth_faces:
        mesh.polygons[i].use_smooth=True
    tone_layer=mesh.attributes.new("quarry", 'FLOAT','FACE')
    tone_layer.data.foreach_set("value",np.array(g.tones,dtype=np.float32))
    joints=mesh.attributes.new("masonry_face",'FLOAT','FACE')
    joints.data.foreach_set("value",np.array(g.face_masks,dtype=np.float32))
    banks=mesh.attributes.new("soil_mantle",'BOOLEAN','FACE')
    banks.data.foreach_set("value",np.array([i in g.bank_faces for i in range(len(g.faces))],dtype=bool))
    flex=mesh.attributes.new("_WIND",'FLOAT','POINT')
    bend=np.zeros(len(g.verts),dtype=np.float32)
    for index,travel in g.wind.items():
        bend[index]=travel
    flex.data.foreach_set("value",bend)
    bm=bmesh.new(); bm.from_mesh(mesh)
    if name=="cliff_slab":
        bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=.00001)
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    bmesh.ops.dissolve_degenerate(bm,edges=list(bm.edges),dist=.000001)
    bm.to_mesh(mesh); bm.free(); mesh.update()
    for p in mesh.polygons:
        if mesh.materials[p.material_index].name==MATERIAL_NAMES[MOSS]:
            mating_end=is_wall(name) and abs(p.normal.y)>.999 and min(abs(p.center.y),abs(24-p.center.y))<.0001
            p.use_smooth=not mating_end
    return obj


def saturate(x):
    return max(0.,min(1.,x))


class MortarBeds:
    """Unwrap the actual coursing around the drum or along the curtain."""
    def __init__(self,name,fabric):
        self.radius=4.5*.778 if is_large(name) else (2.4*.815 if name=="fortress_turret_small" else 0)
        self.buttresses=getattr(fabric,"buttresses",())
        self.period=TAU*self.radius if self.radius else 24.
        self.beds=fabric.beds
        self.tops=np.array([hi for _,hi,_ in self.beds])
        self.drains=fabric.drains
        cols=math.ceil(self.period/.045)
        rows=1+math.ceil(max((lip for _,lip,_,_ in self.drains),default=0)/.075)
        self.water=np.zeros((rows,cols))
        along=np.arange(cols)*self.period/cols
        for source,lip,length,width in self.drains:
            # Follow each outlet independently. A filament peels off toward
            # the nearest real vertical mortar joint when the course changes.
            path=source
            for row in range(int(lip/.075),max(-1,int((lip-length)/.075)-1),-1):
                z=row*.075;drop=(lip-z)/length
                joint=self.offset(source,z)
                path+=.17*(source+max(-.48,min(.48,joint))-path)
                meander=.055*sin(z*3.1+source)*drop
                core=source+(path-source)*drop+meander
                dist=(along-core+self.period/2)%self.period-self.period/2
                wet_width=width*(1.05-.78*drop)
                plume=np.exp(-(dist/wet_width)**2)
                fork=np.exp(-((dist-(path-core)) / (.047+.065*(1-drop)))**2)
                load=(.70+.30*sin(source*2.74+lip))*(1-drop**3)
                self.water[row]=np.maximum(self.water[row],load*np.maximum(plume,.82*fork))

    def offset(self,t,z):
        _,_,joints=self.beds[min(int(self.tops.searchsorted(z)),len(self.beds)-1)]
        return min(((v-t+self.period/2)%self.period-self.period/2 for v in joints),key=abs)

    def sample(self,x,y,z):
        if not self.beds:
            return 0.,0.
        t=(math.atan2(y,x)*self.radius if self.radius else y)%self.period
        lo,hi,_=self.beds[min(int(self.tops.searchsorted(z)),len(self.beds)-1)]
        distance=min(abs(z-lo),abs(z-hi),abs(self.offset(t,z))) if z<=self.tops[-1] else 1
        row=round(z/.075);col=round(t/self.period*self.water.shape[1])%self.water.shape[1]
        water=self.water[row,col] if 0<=row<len(self.water) else 0.
        return math.exp(-(distance/.145)**2),water


def growth_sites(name,coords,colonies,beds):
    tree=KDTree(len(colonies))
    for i,(x,y,z) in enumerate(colonies):
        tree.insert((x,y,z*.82),i)
    tree.balance()
    sites=[]
    for x,y,z in coords:
        _,_,distance=tree.find((x,y,z*.82))
        roots=math.exp(-(distance/.84)**2)
        margin,runoff=beds.sample(x,y,z)
        # F2-F1 gives narrow connecting ridges at cell edges. Colony texture
        # varies at a second, metre-scale frequency along entire courses.
        distances,_=voronoi((x*1.93+3.6,y*1.93,z*2.4))
        ridges=math.exp(-7*abs(distances[1]-distances[0]))
        patch=.5+.68*noise((x*.53+2.9,y*.61,z*.36+.77))
        h=max(0,z+(18 if name=="aqueduct_arch" else 0))
        wick=math.exp(-h/1.4)*saturate((3.5-h)/.50)
        junction=0.
        if is_wall(name) and x<1.75:
            side=min(abs(abs(y-b)-.83) for b in beds.buttresses)
            junction=max(math.exp(-(side/.40)**2),math.exp(-(min(y,24-y)/1.45)**2))
        elif beds.radius:
            junction=math.exp(-((x-.44*beds.radius)/(.37*beds.radius))**2)
        sites.append((margin,runoff,roots,ridges,patch,wick,junction))
    return sites


def moss_weight(site,n,ao,face,crown,sun_visible):
    margin,water,roots,ridges,patch,wick,junction=site
    sun=n.dot(SUN);crevice=1-ao
    # The most sun-exposed coping stays bleached. Dew survives on ledges
    # protected by a lip, and shaded surfaces have 2.2x survival.
    if crown and sun>.25:
        return 0.
    exposure=saturate((sun-.15)/.10) if sun_visible else 0.
    survival=2.2*(1-exposure)+.37*exposure
    if n.z>.35 and ao<.55 and not sun_visible:
        survival=2.2
    seed=max(1-face,margin)
    moisture=(.067+.51*wick*(1+.59*margin)+.56*water+.34*roots+
              .18*junction*math.exp(-max(0,ao-.55)*5)+.20*crevice+.32*(patch-.50))
    saturation=moisture*survival
    # At 0.7 saturation a continuous mat can cross a block centre.
    film=max(0,saturation-.70)*1.38
    rim=seed*(.20+.43*ridges+.23*crevice)*saturation
    contact=roots**2*saturate((.94-ao)/.42) if n.z>.35 else 0.
    return max(contact,saturate((film+rim+.21*water*survival-.13)*1.50))


def stone_bounds(mesh,xyz):
    """Find individual stones before glTF splits their vertices at UV seams."""
    parent=list(range(len(xyz)))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    for edge in mesh.edges:
        a,b=edge.vertices
        parent[root(a)]=root(b)
    ids=np.array([root(i) for i in range(len(xyz))])
    low=xyz.copy();high=xyz.copy()
    np.minimum.at(low,ids,xyz);np.maximum.at(high,ids,xyz)
    return ids,(low+high)*.5,high-low


def patina_atlas(obj,beds):
    """Bake relief and pigment into the same per-module facade, plan and wet-return charts."""
    mesh=obj.data
    xyz=np.array([v.co[:] for v in mesh.vertices])
    axis=0 if obj.name=="gate_arch" else 1
    start=0 if beds.radius else xyz[:,axis].min()
    length=beds.period if beds.radius else np.ptp(xyz[:,axis])
    bottom,top=xyz[:,2].min(),xyz[:,2].max()
    field=NoiseField(2449+NAMES.index(obj.name))
    px,py=field.u,field.v
    cloud=field.noise
    drain=obj.name=="fortress_wall_bay_c"
    facade_low=.295 if drain else .005
    facade_high=.73
    z=bottom+(top-bottom)*(py-facade_low)/(facade_high-facade_low)
    strata=cloud(8,13)
    salts=np.clip(.71*cloud(13,17)+.48*cloud(47,39)-.6,0,1)
    oxide=np.clip(.8*cloud(9,8)+.42*cloud(36,23)-.57,0,1)
    rain=np.clip(.46*cloud(77,4)+.22*cloud(158,14),0,1)
    if beds.beds:
        rows=np.clip(np.rint(z/.075).astype(int),0,beds.water.shape[0]-1)
        cols=(px*beds.water.shape[1]).astype(int)
        rain=.45*rain+beds.water[rows,cols]*((z>=0)&(z<(beds.water.shape[0]-.5)*.075))
    rain*=py<.75
    relief,grain,calcite,shale=quarry(8791+NAMES.index(obj.name))
    if drain:
        # The deep end is coursed rubble. The rear chart has its own mortar
        # joints so even the lowest-light surface resolves into individual stones.
        row=(py-.759)/.220*6.3+.073*cloud(40,45)
        across=(px-.738)/.202*4.1+.48*(np.floor(row)%2)+.10*cloud(18,33)
        joint=np.minimum(abs((row+.5)%1-.5),abs((across+.5)%1-.5))
        back_chart=(py>.75)&(px>.70)
        seam=(1-smooth(.012,.065,joint))*back_chart
        relief-=3.5*seam
        grain-=19*seam
        floor,cobble_height,cobble_value=invert_cobbles()
        relief[floor]=.45*relief[floor]+cobble_height
        grain[floor]=.50*grain[floor]+cobble_value
    cut_normal=packed_image(f"{obj.name} limestone cut relief",normal_rgb(relief[::-1]*.84),True)
    light=grain+14*strata+5*cloud(27,19)+11*salts
    # Elevation UV carries unique, metre-scale staining across block joints.
    # Rock grain sampled here survives a plain glTF material and its mip chain.
    for kind,base in [(STONE,(179,179,177)),(TRIM,(216,214,202))]:
        pigment=np.stack([c+light+oxide*ox-rain*wet+calcite*lime-shale*clay
                          for c,ox,wet,lime,clay in zip(base,(18,3,-18),(47,44,50),
                                                       (7,5,-2),(-3,0,-5))],axis=2)
        if drain:
            # The two springers and the invert occupy separate metric charts.
            # The damp graphite tone falls away with distance from the opening.
            chart_u=np.where(px<.335,.014,np.where(px<.664,.342,.673))
            falloff=np.clip(1-(px-chart_u)/.309,0,1)**1.45
            falloff=np.where(back_chart,.06,falloff)
            for k,(base_wet,edge) in enumerate([(40,62),(47,64),(53,66)]):
                damp=base_wet+edge*falloff+.82*grain+4.2*strata-6*rain
                pigment[:,:,k]=np.where((py<.28)|back_chart,damp,pigment[:,:,k])
        im=packed_image(f"{obj.name} {MATERIAL_NAMES[kind]} patina",
                        np.uint8(np.clip(pigment[::-1],0,255)))
        nt=MATERIALS[kind].node_tree
        bsdf=nt.nodes.get("Principled BSDF")
        tex=bsdf.inputs["Base Color"].links[0].from_node
        tex.image=im
        normal=next(n for n in nt.nodes if n.type=='NORMAL_MAP')
        normal.inputs['Color'].links[0].from_node.image=cut_normal
        uv=next((n for n in nt.nodes if n.type=='UVMAP'),None) or nt.nodes.new("ShaderNodeUVMap")
        uv.uv_map="Elevation UV"
        nt.links.new(uv.outputs['UV'],tex.inputs['Vector'])
        if kind==STONE:
            # The roughness follows the same chart boundaries in any PBR viewer.
            rough=np.clip(.86-.085*rain+.0012*grain,.62,.94)
            if drain:
                wet=.36+.07*falloff+.0025*grain
                rough=np.where((py<.28)|back_chart,np.clip(wet,.25,.59),rough)
            channel=np.uint8(255*rough[::4,::4])
            orm=np.stack((np.full_like(channel,255),channel,np.zeros_like(channel)),axis=2)
            packed=nt.nodes.get("Wet limestone roughness")
            if packed is None:
                packed=nt.nodes.new("ShaderNodeTexImage");packed.name="Wet limestone roughness"
                sep=nt.nodes.new("ShaderNodeSeparateColor")
                nt.links.new(packed.outputs['Color'],sep.inputs[0])
                nt.links.new(sep.outputs[1],bsdf.inputs["Roughness"])
                nt.links.new(sep.outputs[2],bsdf.inputs["Metallic"])
                nt.links.new(uv.outputs['UV'],packed.inputs['Vector'])
            packed.image=packed_image(f"{obj.name} surface roughness",orm[::-1],True)
    layer=mesh.uv_layers.new(name="Elevation UV")
    result=np.empty((len(mesh.loops),2),dtype=np.float32)
    primary=np.empty_like(result)
    mesh.uv_layers[0].data.foreach_get("uv",primary.ravel())
    u=(np.arctan2(xyz[:,1],xyz[:,0])/TAU)%1 if beds.radius else (xyz[:,axis]-start)/length
    v=(xyz[:,2]-bottom)/(top-bottom)
    plan=(xyz[:,:2]-xyz[:,:2].min(axis=0))/np.ptp(xyz[:,:2],axis=0)
    components,centres,extents=stone_bounds(mesh,xyz)
    variation=np.random.default_rng(761+NAMES.index(obj.name)).uniform(-1,1,(len(xyz),4))
    for poly in mesh.polygons:
        ids=list(poly.vertices);s=u[ids]
        if beds.radius and np.ptp(s)>.5:
            s=np.where(s<.5,s+1,s)
        elevation=facade_low+(facade_high-facade_low)*v[ids]
        # Decks, copings and wall ends need a two-dimensional mineral field.
        # Projecting the front elevation through them stretches one row of texels.
        if abs(poly.normal.z)>.65:
            s=.01+(.675 if drain else .98)*plan[ids,axis]
            elevation=.76+.23*plan[ids,1-axis]
        elif not beds.radius and abs(poly.normal[axis])>.73:
            s=.05+.9*plan[ids,1-axis]
        solid=mesh.materials[poly.material_index].name!=MATERIAL_NAMES[MOSS]
        block=components[ids[0]]
        if solid and max(extents[block])<=4.85 and extents[block,2]<=2.15:
            # One offset and grain direction per connected stone. Keep quarry
            # grain at close-up density; the centre still selects weathering
            # from this stone's actual elevation and runoff zone on the facade.
            normal_axis=max(range(3),key=lambda k:abs(poly.normal[k]))
            a,b=((1,2),(0,2),(0,1))[normal_axis]
            du,dv=(xyz[ids]-centres[block])[:,[a,b]].T
            phase,jitter,turn,zoom=variation[block]
            angle=turn*.19
            du,dv=du*cos(angle)-dv*sin(angle),du*sin(angle)+dv*cos(angle)
            h_span=abs(sin(angle))*extents[block,a]+abs(cos(angle))*extents[block,b]
            density=min(.195+.029*zoom,(facade_high-facade_low-.02)/max(h_span,.02))
            centre_u=(math.atan2(centres[block,1],centres[block,0])/TAU if beds.radius
                      else (centres[block,axis]-start)/length)
            centre_v=facade_low+(facade_high-facade_low)*(centres[block,2]-bottom)/(top-bottom)
            gutter=.006+.5*h_span*density
            centre_v=np.clip(centre_v+.065*jitter,facade_low+gutter,facade_high-gutter)
            s=centre_u+.16*phase+du*density
            elevation=centre_v+dv*density
        if drain and wet_lining(poly,xyz):
            x,y,z=xyz[ids].T
            depth=x-DRAIN_ENTRY
            cross=y-DRAIN_Y+DRAIN_R
            if abs(poly.normal.x)>.80 and poly.center.x>DRAIN_BACK-.1:
                s=.738+.066*cross
                elevation=.759+.066*np.clip(z-DRAIN_FLOOR,0,3.34)
            elif poly.center.z<DRAIN_FLOOR+.21:
                s=.674+.044*(depth+2.10)
                elevation=.018+.044*cross
            else:
                s=(.014 if poly.center.y<DRAIN_Y else .342)+.061*np.maximum(0,depth)
                angle=np.arctan2(np.maximum(0,z-DRAIN_SPRING),abs(y-DRAIN_Y))
                arc=np.minimum(z,DRAIN_SPRING)-DRAIN_FLOOR+angle*DRAIN_R
                elevation=.013+.061*np.clip(arc,0,4.25)
        loops=slice(poly.loop_start,poly.loop_start+poly.loop_total)
        result[loops]=np.stack((s,elevation),axis=1)
        if solid:
            # The game merges masonry primitives and retains only TEXCOORD_0.
            # Explicit glTF elevation UVs and the game's primary UVs must agree.
            primary[loops]=result[loops]
    layer.data.foreach_set("uv",result.ravel())
    mesh.uv_layers[0].data.foreach_set("uv",primary.ravel())
    mesh.uv_layers.active_index=0


def grain_and_occlusion(obj,colonies,beds):
    mesh=obj.data
    coords=[v.co.copy() for v in mesh.vertices]
    polys=[tuple(p.vertices) for p in mesh.polygons]
    tree=BVHTree.FromPolygons(coords,polys)
    uv=mesh.uv_layers.new(name="Quarry UV")
    colors=mesh.color_attributes.new(name="Fortress surface",type='BYTE_COLOR',domain='CORNER')
    mesh.color_attributes.active_color=colors
    mesh.color_attributes.render_color_index=0
    rock=obj.name=="cliff_slab"
    reach=9.0 if rock else 1.24
    # Cosine-weighted Fibonacci samples, rotated into each actual face frame.
    rays=[]
    for i in range(16):
        rr=((i+.5)/16)**.5
        rays.append((rr*cos(i*2.399963),rr*sin(i*2.399963),(1-rr*rr)**.5))
    tone=mesh.attributes["quarry"].data
    mask=mesh.attributes["masonry_face"].data
    sites=growth_sites(obj.name,coords,colonies,beds)
    bank_flags=mesh.attributes["soil_mantle"].data
    variant=NAMES.index(obj.name)
    def cover_uv(pos,ix,iy,bank,phase):
        if bank and is_wall(obj.name):
            rear=pos.x>3
            u=pos.y/4
            v=((pos.x if rear else -pos.x)*.78-pos.z*.72)/3.35
        elif bank and beds.radius:
            u=(math.atan2(pos.y,pos.x)/TAU)%1 * max(3,round(beds.period/3.6))
            v=(math.hypot(pos.x,pos.y)*.78-pos.z*.72)/3.35
        else:
            u,v=pos[ix]/3.12,pos[iy]/3.12
        # Smooth domain warps stay continuous at ring seams and curtain joins.
        angle=TAU*u/(max(3,round(beds.period/3.6)) if bank and beds.radius else 6)
        return (u+.21*sin(angle*2+v*.78+phase)+.09*cos(angle*5-v),
                v+.26*sin(angle*3+phase)+.13*cos(angle*7+1.3*v)+phase)

    rgba=np.ones((len(mesh.loops),4),dtype=np.float32)
    uvs=np.zeros((len(mesh.loops),2),dtype=np.float32)
    for p in mesh.polygons:
        n=p.normal
        if n.length_squared<.01:
            continue
        axis=max(range(3),key=lambda j:abs(n[j]))
        ix,iy=[(1,2),(0,2),(0,1)][axis]
        t=n.cross(Vector((0,0,1)) if abs(n.z)<.9 else Vector((0,1,0))).normalized()
        b=n.cross(t)
        directions=[t*dx+b*dy+n*dz for dx,dy,dz in rays]
        vegetation=mesh.materials[p.material_index].name==MATERIAL_NAMES[MOSS]
        bank=bank_flags[p.index].value
        lining=obj.name=="fortress_wall_bay_c" and not vegetation and wet_lining(p,coords)
        turf_phase=.71*variant
        for li in p.loop_indices:
            index=mesh.loops[li].vertex_index
            pos=coords[index]
            if vegetation:
                u,v=cover_uv(pos,ix,iy,bank,turf_phase)
                if bank and beds.radius and p.center.x>0 and abs(p.center.y)<2 and pos.y<0:
                    u-=max(3,round(beds.period/3.6))
                uvs[li]=(u,v)
            # Step into the face from the corner before sampling. Otherwise two
            # surfaces that meet at a sharp edge occlude themselves at distance 0.
            toward=p.center-pos
            origin=pos+toward.normalized()*min(toward.length*.15,reach*.05)+n*reach*.008
            blocked=0.
            for d in directions:
                _,_,hit,dist=tree.ray_cast(origin,d,reach)
                if hit is not None:
                    blocked+=(1-(dist/reach)**2)
            ao=saturate(1-blocked/len(directions))
            if vegetation:
                shoot=tone[p.index].value+.095*noise(pos*10.2)
                rgba[li,:3]=(ao,0,.57+.43*saturate(shoot))
                continue
            face=mask[p.index].value
            crown=(is_wall(obj.name) and pos.z>=13.16 or
                   "turret" in obj.name and pos.z>=(18 if is_large(obj.name) else 14)*.90)
            sun_visible=n.dot(SUN)>.15 and tree.ray_cast(origin,SUN,reach*8)[0] is None
            damp=0. if lining else moss_weight(sites[index],n,ao,face,crown,sun_visible)
            if (obj.name=="bastion_ramp" and abs(n.z)>.65 and
                    abs(pos.z-4.2*(max(0,pos.y)/18)**1.84)<.03):
                damp*=.12
            rgba[li,:3]=(ao,face,damp)
    colors.data.foreach_set("color",rgba.ravel())
    uv.data.foreach_set("uv",uvs.ravel())
    patina_atlas(obj,beds)
    mesh.attributes.remove(mesh.attributes["soil_mantle"])
    mesh.attributes.remove(mesh.attributes["quarry"])
    mesh.attributes.remove(mesh.attributes["masonry_face"])


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def breeze(obj):
    """Local preview of the meadow wind band. _WIND supplies tip leverage in
    metres for the instanced shader to sample this same band in world space."""
    mesh=obj.data
    bend=np.empty(len(mesh.vertices),dtype=np.float32)
    mesh.attributes["_WIND"].data.foreach_get("value",bend)
    moving=np.flatnonzero(bend)
    assert len(moving)>0
    xyz=np.array([tuple(v.co) for v in mesh.vertices])
    pos=xyz[moving]
    wind=np.array([-.35,-.94]);wind/=np.linalg.norm(wind)
    travel=np.array([wind[0],-wind[1],0])
    def hash21(x,y):
        return np.mod(np.sin(x*127.1+y*311.7)*43758.5453123,1)
    obj.shape_key_add(name="Rest")
    keys=[]
    for sec in (0,2,4,6):
        px,pz=(pos[:,[0,1]]*[1,-1]*.045-wind*sec*5.5*.045).T
        x=np.floor(px);z=np.floor(pz);u=px-x;v=pz-z
        u=u*u*(3-2*u);v=v*v*(3-2*v)
        band=(1-v)*((1-u)*hash21(x,z)+u*hash21(x+1,z))+v*((1-u)*hash21(x,z+1)+u*hash21(x+1,z+1))
        gust=np.clip((band-.55)/.35,0,1)
        delta=bend[moving]*(.10+.30*gust*gust*(3-2*gust))
        key=obj.shape_key_add(name=f"Meadow wind {sec}s")
        bent=xyz.copy()
        bent[moving]=np.clip(pos+delta[:,None]*travel,xyz.min(axis=0),xyz.max(axis=0))
        key.data.foreach_set("co",bent.astype(np.float32).ravel())
        keys.append(key)
    for j in range(5):
        for i,key in enumerate(keys):
            key.value=float(i==j%4)
            key.keyframe_insert(data_path="value",frame=1+j*48)
    # Small meadow flutter persists even in a lull. Two quadrature shapes
    # vary the phase across clumps while roots, cushions and masonry stay fixed.
    phase=TAU*hash21(np.floor(pos[:,0]*2),np.floor(pos[:,1]*2))
    for label,spatial,temporal in [('Sine',np.sin(phase),cos),('Cosine',np.cos(phase),sin)]:
        key=obj.shape_key_add(name="Grass flutter "+label)
        key.slider_min=-1
        bent=xyz.copy()
        bent[moving]=pos+(.018*bend[moving]*spatial)[:,None]*travel
        key.data.foreach_set("co",bent.astype(np.float32).ravel())
        for frame in range(0,193,3):
            key.value=temporal(TAU*11*frame/192)
            key.keyframe_insert(data_path="value",frame=1+frame)
    obj.data.shape_keys.animation_data.action.name="Meadow breeze"
    bpy.context.scene.render.fps=24
    bpy.context.scene.frame_start=1;bpy.context.scene.frame_end=193
    bpy.context.scene.frame_set(1)


def export_assets(directory,names=NAMES):
    reset(); MATERIALS.clear(); make_materials(); MODELS.mkdir(exist_ok=True,parents=True)
    builders=[wall,lambda:turret(True),lambda:turret(False),cliff,aqueduct,gate,ramp,
              lambda:wall(1),lambda:wall(2),lambda:turret(True,1)]
    for name,fn in zip(NAMES,builders):
        if name=="cliff_slab" or name not in names:
            continue
        rng.seed(529+NAMES.index(name))
        fabric=fn()
        beds=MortarBeds(name,fabric)
        colonies=grow_on_ledges(name,fabric)
        ob=make_object(name,fabric)
        ob.data.calc_loop_triangles()
        print(f"BUILD {name}: {len(ob.data.loop_triangles)} triangles",flush=True)
        grain_and_occlusion(ob,colonies,beds)
        breeze(ob)
        bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True)
        bpy.context.view_layer.objects.active=ob
        bpy.ops.export_scene.gltf(filepath=str(directory/(name+".glb")),export_format='GLB',
                                  use_selection=True,export_yup=True,export_apply=False,
                                  export_vertex_color='ACTIVE',export_all_vertex_colors=False,
                                  export_tangents=False,export_attributes=True,export_animations=True,
                                  export_morph_normal=False,export_force_sampling=False,
                                  export_try_sparse_sk=True,export_cameras=False,
                                  export_lights=False,export_extras=False)
        bpy.data.objects.remove(ob,do_unlink=True)


def read_gltf(path):
    raw=path.read_bytes()
    n=struct.unpack_from("<I",raw,12)[0]
    return json.loads(raw[20:20+n]),memoryview(raw)[28+n:],len(raw)


def accessor(gltf,buffer,index):
    acc=gltf["accessors"][index]; view=gltf["bufferViews"][acc["bufferView"]]
    dtype=np.dtype({5121:"u1",5123:"<u2",5125:"<u4",5126:"<f4"}[acc["componentType"]])
    dim={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4}[acc["type"]]
    data=np.ndarray((acc["count"],dim),dtype=dtype,buffer=buffer,
                    offset=view.get("byteOffset",0)+acc.get("byteOffset",0),
                    strides=(view.get("byteStride",dim*dtype.itemsize),dtype.itemsize))
    return data/np.iinfo(dtype).max if acc.get("normalized") else data


def import_one(name,directory=MODELS):
    bpy.ops.import_scene.gltf(filepath=str(directory/(name+".glb")))
    return next(o for o in bpy.context.selected_objects if o.type=='MESH')


def meadow_coverage(ob,name):
    """Unoccluded facade area at even height and tangent intervals. Each ray
    sees either vegetation or the barycentrically interpolated stone B mask."""
    mesh=ob.data
    mesh.calc_loop_triangles()
    faces=list(mesh.loop_triangles)
    verts=[v.co.copy() for v in mesh.vertices]
    tree=BVHTree.FromPolygons(verts,[tuple(f.vertices) for f in faces],all_triangles=True)
    colors=mesh.color_attributes.active_color
    wall=is_wall(name)
    height=18 if is_large(name) else 14
    counts=np.zeros((2,3),dtype=int)
    for h in (np.arange(100)+.5)*height/100:
        for u in (np.arange(140)+.5)/140:
            if wall:
                p=Vector((-8,24*u,h));d=Vector((1,0,0))
            else:
                # Half of the circumference centered opposite the afternoon sun.
                a=math.atan2(-SUN.y,-SUN.x)+(u-.5)*PI
                p=Vector((10*cos(a),10*sin(a),h));d=Vector((-cos(a),-sin(a),0))
            hit,_,i,_=tree.ray_cast(p,d)
            if hit is None:
                continue
            f=faces[i]
            covered=mesh.materials[f.material_index].name.split('.')[0]==MATERIAL_NAMES[MOSS]
            foliage=covered
            if not foliage:
                a,b,c=[verts[k] for k in f.vertices]
                cross=(b-a).cross(c-a)
                w1=(hit-a).cross(c-a).dot(cross)/cross.length_squared
                w2=(b-a).cross(hit-a).dot(cross)/cross.length_squared
                ids=f.loops if colors.domain=='CORNER' else f.vertices
                mask=[colors.data[k].color[2] for k in ids]
                covered=(1-w1-w2)*mask[0]+w1*mask[1]+w2*mask[2]>=.55
            counts[int(h>=height*.5)]+=(int(covered),int(foliage),1)
    return {key:{'growth_percent':round(100*wet/total,2),
                 'sculpted_percent':round(100*foliage/total,2)}
            for key,(wet,foliage,total) in [('lower_half',counts[0]),('whole_facade',counts.sum(axis=0))]}


def verify_wind(ob):
    leverage=np.empty(len(ob.data.vertices),dtype=np.float32)
    ob.data.attributes["_WIND"].data.foreach_get("value",leverage)
    frames=[]
    for frame in (1,7,49,97,145,193):
        bpy.context.scene.frame_set(frame)
        mesh=ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        xyz=np.empty(3*len(mesh.vertices),dtype=np.float32)
        mesh.vertices.foreach_get("co",xyz)
        frames.append(xyz.reshape(-1,3))
    travel=np.linalg.norm(np.ptp(frames,axis=0),axis=1)
    assert travel[leverage==0].max()<1e-6 and travel.max()>.001
    assert np.max(abs(frames[0]-frames[-1]))<1e-5
    bpy.context.scene.frame_set(1)
    return round(float(travel.max()),4)


def verify_banking(ob,name):
    wall=is_wall(name)
    radius=4.5*.778 if is_large(name) else 2.4*.815
    verts=[v.co.copy() for v in ob.data.vertices]
    moss=[tuple(p.vertices) for p in ob.data.polygons if ob.data.materials[p.material_index].name=="Fortress_Moss"]
    # UVs and normals split vertices in glTF. Flood the bank by coincident
    # positions from its buried edge so grass, pillows and loose stones do not
    # count toward the measured crest height or toe width.
    keys=[tuple(round(k,5) for k in v) for v in verts]
    incident={}
    for i,tri in enumerate(moss):
        for v in tri:
            incident.setdefault(keys[v],[]).append(i)
    frontier=[i for i,tri in enumerate(moss) if any(verts[v].z<-2.79 for v in tri)]
    connected=set(frontier)
    while frontier:
        for v in moss[frontier.pop()]:
            for neighbor in incident[keys[v]]:
                if neighbor not in connected:
                    connected.add(neighbor)
                    frontier.append(neighbor)
    stone=[tuple(p.vertices) for p in ob.data.polygons if ob.data.materials[p.material_index].name=="Fortress_Stone"]
    turf=BVHTree.FromPolygons(verts,[moss[i] for i in connected])
    foundation=BVHTree.FromPolygons(verts,stone)
    heights=[];widths=[]
    for j in range(96):
        t=(j+.5)/96
        for rear in (False,True) if wall else (False,):
            normal=Vector((1 if rear else -1,0,0)) if wall else Vector((cos(TAU*t),sin(TAU*t),0))
            contact=Vector((5.84 if rear else .87,24*t,0)) if wall else normal*radius
            # Look up from below the actual skirt, and down on the contact ridge.
            bottom=foundation.ray_cast(contact-normal*.35-Vector((0,0,3.1)),(0,0,1),1)[0]
            crest=turf.ray_cast(contact-normal*.06+Vector((0,0,3.201)),(0,0,-1),4)[0]
            toe=turf.ray_cast(contact+normal*4.3+Vector((0,0,.001)),-normal,4)[0]
            assert bottom is not None and abs(bottom.z+2.8)<.001,(name,"foundation",t)
            assert crest is not None and 1.199<=crest.z<=3.201 and toe is not None,(
                name,"soil contact",t,rear,tuple(crest) if crest else None,tuple(toe) if toe else None)
            heights.append(crest.z);widths.append((toe-contact).dot(normal))
    assert min(widths)>=1.799 and max(widths)<=3.501,(name,min(widths),max(widths))
    return {"skirt_bottom_m":-2.8,"samples":len(heights),
            "crest_above_grade_range_m":[round(min(heights),3),round(max(heights),3)],
            "toe_from_wall_at_grade_range_m":[round(min(widths),3),round(max(widths),3)]}


def verify_drain(ob,tree):
    mesh=ob.data
    coords=[v.co.copy() for v in mesh.vertices]
    colors=mesh.color_attributes.active_color
    moss_faces=[p for p in mesh.polygons if mesh.materials[p.material_index].name=="Fortress_Moss"]
    gust=mesh.attributes["_WIND"].data
    for p in moss_faces:
        assert not near_bore([coords[i] for i in p.vertices],.44*max(gust[i].value for i in p.vertices)),(
            "foliage in drain at full wind",p.index)
    # Check what is actually visible from inside: both springers, the barrel,
    # sill, stones on its floor and the blind end. Sample between courses too.
    count=0
    def check(origin,direction):
        nonlocal count
        hit,_,index,_=tree.ray_cast(origin,direction,10)
        assert hit is not None,("drain leak",origin,direction)
        poly=mesh.polygons[index]
        ids=poly.loop_indices if colors.domain=='CORNER' else poly.vertices
        assert mesh.materials[poly.material_index].name=="Fortress_Stone",("drain material",tuple(hit),
                 origin,direction,mesh.materials[poly.material_index].name)
        assert max(colors.data[i].color[2] for i in ids)<.001,("green lining",tuple(hit),index)
        count+=1
        return hit
    for x in np.linspace(1.58,5.37,19):
        for z in np.linspace(1.70,3.12,9):
            for sign in (-1,1):
                check((x,DRAIN_Y,z),(0,sign,0))
        for angle in np.linspace(.03,PI-.03,31):
            check((x,DRAIN_Y,DRAIN_SPRING),(0,cos(angle),sin(angle)))
        for y in np.linspace(DRAIN_Y-1.40,DRAIN_Y+1.40,17):
            check((x,y,2),(0,0,-1))
    for y in np.linspace(-1.46,1.46,21):
        for z in np.linspace(1.66,DRAIN_SPRING+math.sqrt(DRAIN_R**2-y*y)-.04,17):
            back=check((-2,DRAIN_Y+y,z),(1,0,0))
            assert abs(back.x-DRAIN_BACK)<.001,("obstructed drain",tuple(back))
    return {"back_x_m":DRAIN_BACK,"lining_and_clearance_rays":count,
            "intersecting_vegetation_triangles":0,"maximum_sampled_lining_moss_mask":0}


def verify(directory):
    contracts=[([0,0,-24],[6,14,0]),([-4.5,0,-4.5],[4.5,18,4.5]),
               ([-2.4,0,-2.4],[2.4,14,2.4]),([0,0,-40],[60,240,40]),
               ([-4.5,-18,-18],[4.5,.75,18]),([-13.74,0,-2.5],[13.74,26,2.5]),
               ([-4,0,-18],[4,4.2,0])]
    pivots=["bottom meadow-side entry corner","base center","base center","base at meadow edge, centered along Z",
            "deck center","ground center under arch","entry edge center"]
    stats={}
    wall_seam=None
    for i,name in enumerate(NAMES):
        reset()
        source=MODELS if name=="cliff_slab" else directory
        ob=import_one(name,source)
        ob.data.calc_loop_triangles()
        count=len(ob.data.loop_triangles)
        gltf,buffer,size=read_gltf(source/(name+".glb"))
        ps=gltf["meshes"][0]["primitives"]
        assert sum(gltf["accessors"][p["indices"]]["count"]//3 for p in ps)==count
        assert all("COLOR_0" in p["attributes"] and "TEXCOORD_0" in p["attributes"] for p in ps)
        assert all("normalTexture" in m for m in gltf["materials"])
        assert all("baseColorTexture" in m["pbrMetallicRoughness"] for m in gltf["materials"])
        assert any(ch["target"]["path"]=="weights" for anim in gltf["animations"] for ch in anim["channels"])
        assert all("bufferView" in im for im in gltf["images"])
        assert max(abs(ob.matrix_world[row][col]-(row==col)) for row in range(4) for col in range(4))<1e-5
        coords=np.array([(v.co.x,v.co.z,-v.co.y) for v in ob.data.vertices])
        triangles=coords[np.array([list(t.vertices) for t in ob.data.loop_triangles])]
        double_areas=np.linalg.norm(np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0]),axis=1)
        assert np.all(np.isfinite(coords)) and double_areas.min()>1e-8,(name,"zero-area triangle")
        lo,hi=coords.min(axis=0),coords.max(axis=0)
        banked=is_wall(name) or "turret" in name
        family=0 if is_wall(name) else (1 if is_large(name) else i)
        if banked:
            # The architectural envelope is above ground. The projecting soil
            # mantle and its rock fragments extend the combined asset bounds.
            assert abs(lo[1]+2.8)<.0002 and abs(hi[1]-contracts[family][1][1])<.0002
            if is_wall(name):
                assert abs(lo[2]+24)<.0002 and abs(hi[2])<.0002
                crown=coords[coords[:,1]>12.37]
                assert crown[:,0].max()==6
            else:
                radius=contracts[family][1][0]
                trim=next(p for p in ps if gltf["materials"][p["material"]]["name"]=="Fortress_TrimLight")
                carved=accessor(gltf,buffer,trim["attributes"]["POSITION"])
                crown=carved[carved[:,1]>(17 if is_large(name) else 13)*.95]
                assert np.max(abs(crown[:,[0,2]].max(axis=0)-radius))<.0002
            err=0
        else:
            err=float(np.max(np.abs(np.array([lo,hi])-contracts[i])))
        print(f"VERIFY {name} {count} triangles; bounds {lo} .. {hi}; max error {err:.5f}",flush=True)
        assert err<.0002,(name,"bounds",err)
        assert BUDGETS[i][0]<=count<=BUDGETS[i][1],(name,count,BUDGETS[i])
        mats=[m["name"] for m in gltf["materials"]]
        expected={"Cliff_Basalt","Fortress_Moss"} if i==3 else {"Fortress_Stone","Fortress_TrimLight","Fortress_Moss"}
        assert set(mats)==expected and len(ps)==len(expected)
        image_sizes={}
        for mat in ob.data.materials:
            nodes=mat.node_tree.nodes
            albedo=next(n.image for n in nodes if n.type=='TEX_IMAGE' and
                        n.image and n.image.colorspace_settings.name=='sRGB')
            normal=next(n for n in nodes if n.type=='NORMAL_MAP').inputs['Color'].links[0].from_node.image
            image_sizes[mat.name]={"albedo":list(albedo.size),"normal":list(normal.size)}
            if name!="cliff_slab":
                assert list(albedo.size)==list(normal.size)==[SIZE,SIZE],(name,mat.name)
                if mat.name=="Fortress_Stone":
                    pbr=next(m for m in gltf["materials"] if m["name"]==mat.name)["pbrMetallicRoughness"]
                    assert "metallicRoughnessTexture" in pbr
        cs=ob.data.color_attributes.active_color
        color_data=np.empty(len(cs.data)*4,dtype=np.float32); cs.data.foreach_get("color",color_data)
        imported=color_data.reshape(-1,4)
        stone_ranges={};moss_tris=0
        for prim in ps:
            material=mats[prim["material"]]
            rgb=accessor(gltf,buffer,prim["attributes"]["COLOR_0"])[:,:3]
            assert np.isfinite(rgb).all() and rgb.min()>=0 and rgb.max()<=1
            pol=[p for p in ob.data.polygons if ob.data.materials[p.material_index].name==material]
            inds=[idx for p in pol for idx in (p.loop_indices if cs.domain=='CORNER' else p.vertices)]
            ret=imported[inds,:3]
            assert np.max(abs(ret.min(axis=0)-rgb.min(axis=0)))<.006
            assert np.max(abs(ret.max(axis=0)-rgb.max(axis=0)))<.006
            wind=accessor(gltf,buffer,prim["attributes"]["_WIND"])
            if material=="Fortress_Moss":
                assert np.max(rgb[:,1])==0 and np.min(rgb[:,2])>=.55
                assert wind.min()==0 and wind.max()>.08 and len(prim["targets"])==6
                moss_tris=gltf["accessors"][prim["indices"]]["count"]//3
                assert moss_tris>=100
                continue
            assert wind.max()==0
            assert prim["attributes"].get("TEXCOORD_1") is not None
            assert gltf["materials"][prim["material"]]["pbrMetallicRoughness"]["baseColorTexture"]["texCoord"]==1
            if name!="cliff_slab":
                assert np.array_equal(accessor(gltf,buffer,prim["attributes"]["TEXCOORD_0"]),
                                      accessor(gltf,buffer,prim["attributes"]["TEXCOORD_1"]))
            low=rgb.min(axis=0);high=rgb.max(axis=0)
            assert high[0]-low[0]>.75
            if material in ("Fortress_Stone","Fortress_TrimLight"):
                assert set(np.unique(rgb[:,1]))=={0.,1.} and low[2]==0 and high[2]==1
                ids=accessor(gltf,buffer,prim["indices"]).reshape(-1,3)
                assert (np.ptp(rgb[ids,1],axis=1)==0).all(),"Interpolated face/mortar classification"
                stone_ranges[material]={label:[round(float(a),4),round(float(b),4)]
                                        for label,a,b in zip(["r_ao","g_block_face","b_moss"],low,high)}
            else:
                stone_ranges[material]={"r_ao":[round(float(low[0]),4),round(float(high[0]),4)]}
        stats[name]={"triangles":count,"budget":BUDGETS[i],"bounds_y_up_m":{
            "min":lo.round(5).tolist(),"max":hi.round(5).tolist(),"size":(hi-lo).round(5).tolist()},
            "pivot_y_up_m":[0,0,0],"pivot_contract":pivots[family],"origin_verified":True,
            "material_names":mats,"material_count":len(mats),"primitives":len(ps),
            "color_0_linear_ranges":stone_ranges,"moss_triangles":moss_tris,
            "quarry_normal_and_moss_maps_px":image_sizes["Fortress_Moss"]["normal"],
            "masonry_patina_albedo_px":image_sizes[mats[0]]["albedo"],"embedded_map_dimensions_px":image_sizes,
            "embedded_albedo_and_tangent_normal":mats,
            "wind":{"clip_seconds":8,"attribute":"_WIND, tip leverage in metres",
                    "measured_tip_travel_m":verify_wind(ob),"stationary_roots_and_loop_verified":True},
            "bytes":size}
        if banked:
            stats[name]["colluvial_bank"]=verify_banking(ob,name)
            if is_wall(name):
                moss_polys=[p for p in ob.data.polygons if ob.data.materials[p.material_index].name=="Fortress_Moss"]
                moss_coords=coords[list({v for p in moss_polys for v in p.vertices})]
                for end in [0,-24]:
                    rim={tuple(v) for v in moss_coords[np.abs(moss_coords[:,2]-end)<.00001,:2].round(4)}
                    assert rim and (wall_seam is None or rim==wall_seam),(name,"bank mating edge",end)
                    wall_seam=rim
                stats[name]["colluvial_bank"]["matching_modular_ends"]=True
            stats[name]["visible_meadow_facade"]=meadow_coverage(ob,name)
            print("COVERAGE",name,stats[name]["visible_meadow_facade"],flush=True)
        if i==3:
            def edge(z):
                vertices=coords[np.abs(coords[:,2]-z)<.0001,:2]
                return {tuple(v) for v in vertices.round(3)}
            assert edge(-40)==edge(40),"Cliff cross sections must tile along Z"
            stats[name]["tiling"]="Matching end cross sections at Z=-40 and +40 verified to 1 mm."
        if is_wall(name) or name in ["aqueduct_arch","bastion_ramp","gate_arch"]:
            tree=BVHTree.FromObject(ob,bpy.context.evaluated_depsgraph_get())
            def hit(x,y):
                point=tree.ray_cast(Vector((x,y,50)),Vector((0,0,-1)),100)[0]
                return float(point.z) if point is not None else None
            if is_wall(name):
                for y in np.linspace(.001,23.999,51):
                    for x in [1.55,3,5.15]:
                        assert abs(hit(x,y)-12.69)<.001
                stats[name]["ride_surface"]="Flat wall walk at Y=12.69 m, checked at 153 points; exact 24 m module length."
                if name.endswith("_c"):
                    stats[name]["culvert"]=verify_drain(ob,tree)
                    stats[name]["culvert_back_x_m"]=DRAIN_BACK
            elif name=="aqueduct_arch":
                for y in np.linspace(-17.9,17.9,51):
                    assert all(abs(hit(x,y))<.001 for x in [-3.6,-1.8,0,1.8,3.6])
                    assert all(abs(hit(x,y)-.75)<.001 for x in [-4.35,-4.1,-3.85,3.85,4.1,4.35])
                stats[name]["ride_surface"]="Deck Y=0 and both rail tops Y=0.75, checked at 561 points over 51 stations."
            elif name=="bastion_ramp":
                for y in np.linspace(.001,17.999,73):
                    for x in [-3,0,3]:
                        assert abs(hit(x,y)-4.2*(y/18)**1.84)<.003
                stats[name]["ride_surface"]="Power curve 4.2*(distance/18)^1.84, verified at 219 points."
            else:
                for z in [.12,2,4,7,9]:
                    jambs=[tree.ray_cast((0,0,z),(s,0,0),20)[0] for s in [-1,1]]
                    assert all(p is not None for p in jambs) and abs(jambs[1].x-jambs[0].x-18)<.001
                stats[name]["clear_width_m"]=round(jambs[1].x-jambs[0].x,4)
    triangles=sum(entry["triangles"] for entry in stats.values())
    original_seven=sum(stats[name]["triangles"] for name in NAMES[:7])
    assert original_seven<=100000,original_seven
    return {"units":"meters","up":"+Y","forward":"-Z","total_triangles":triangles,
         "original_seven_triangles":original_seven,
         "coverage_method":"First visible surface from 14,000 equally spaced meadow-side rays per module. Growth includes sculpted flora and stone with interpolated COLOR_0.b >= 0.55.",
         "verification":"Blender 5.3 clean scene reimport per GLB; binary primitive and material inspection",
         "review":{"renderer":"Cycles OptiX, Standard sRGB","camera":"Off-axis perspective fit to the two large turret crowns in wall_cliff_f01",
                   "assembled_wall_variants":[NAMES[i] for i in (0,7,8)],
                   "assembled_large_turret_variants":[NAMES[i] for i in (1,9)],
                   "toward_sun_blender":list(SUN),"cliff_casts_meadow_shadows":False},
         "assets":stats}


def rgb_hex(value):
    srgb=[int(value[i:i+2],16)/255 for i in (0,2,4)]
    return tuple(c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in srgb)


def cycles():
    scene=bpy.context.scene
    scene.render.engine='CYCLES'
    prefs=bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type='OPTIX'; prefs.refresh_devices()
    assert any(dev.type=='OPTIX' for dev in prefs.devices),"OptiX render device unavailable"
    for dev in prefs.devices:
        dev.use=dev.type=='OPTIX'
    scene.cycles.device='GPU'; scene.cycles.samples=18
    scene.cycles.use_denoising=True; scene.cycles.max_bounces=4
    scene.cycles.transparent_max_bounces=2; scene.cycles.seed=923
    scene.render.resolution_percentage=100
    scene.view_settings.view_transform='AgX'
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGB'
    return scene


def world(color,strength,sky=None):
    w=bpy.data.worlds.new("Environment"); bpy.context.scene.world=w; w.use_nodes=True
    n=w.node_tree.nodes; link=w.node_tree.links.new
    bg=n.get("Background"); bg.inputs[0].default_value=(*color,1); bg.inputs[1].default_value=strength
    if sky:
        camera=n.new("ShaderNodeBackground"); camera.inputs[0].default_value=(*sky,1)
        mix=n.new("ShaderNodeMixShader"); light=n.new("ShaderNodeLightPath")
        link(light.outputs["Is Camera Ray"],mix.inputs[0]); link(bg.outputs[0],mix.inputs[1])
        link(camera.outputs[0],mix.inputs[2]); link(mix.outputs[0],n.get("World Output").inputs[0])


def sun(direction,power,color,angle):
    light=bpy.data.lights.new("Sun",'SUN'); light.energy=power
    light.color=color; light.angle=math.radians(angle)
    ob=bpy.data.objects.new("Sun",light); bpy.context.collection.objects.link(ob)
    ob.rotation_euler=(-Vector(direction)).to_track_quat('-Z','Y').to_euler()


def camera():
    cam=bpy.data.objects.new("Review camera",bpy.data.cameras.new("Review lens"))
    bpy.context.collection.objects.link(cam); bpy.context.scene.camera=cam
    cam.data.clip_end=5000
    return cam


def simple_mat(name,color):
    m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
    p=m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value=(*color,1); p.inputs["Roughness"].default_value=.92
    return m


def scenery(name,verts,faces,mat):
    me=bpy.data.meshes.new(name);me.from_pydata(verts,[],faces);me.update()
    ob=bpy.data.objects.new(name,me);bpy.context.collection.objects.link(ob);me.materials.append(mat)
    return ob


def render(tmp,name,w,h):
    scene=bpy.context.scene
    scene.render.resolution_x=w;scene.render.resolution_y=h
    scene.render.filepath=str(tmp/(name+".png"))
    bpy.ops.render.render(write_still=True)


def paint(mat,kind,leaf_maps=None):
    """Decode the exported mask into the SPEC palette. The diffuse lobe takes
    actual Cycles sun visibility. An emission floor retains chromatic shadows."""
    nt=mat.node_tree;nodes=nt.nodes
    normal_node=next((n for n in nodes if n.type=='NORMAL_MAP'),None)
    grains=normal_node.inputs['Color'].links[0].from_node.image if normal_node else None
    strength=normal_node.inputs['Strength'].default_value if normal_node else 1
    color_tex=next((n for n in nodes if n.type=='TEX_IMAGE' and n.image and
                    n.image.colorspace_settings.name=='sRGB'),None)
    albedo=color_tex.image if color_tex else None
    coord_link=color_tex.inputs['Vector'].links if color_tex else ()
    albedo_uv=coord_link[0].from_node.uv_map if coord_link and coord_link[0].from_node.type=='UVMAP' else None
    nodes.clear()
    mat.cycles.emission_sampling='NONE'
    def bind(value,to):
        if isinstance(value,bpy.types.NodeSocket):
            nt.links.new(value,to)
        else:
            to.default_value=value
    def calc(op,a,b):
        node=nodes.new("ShaderNodeMath");node.operation=op
        bind(a,node.inputs[0]);bind(b,node.inputs[1])
        return node.outputs[0]
    def mix(f,a,b,mode='MIX'):
        node=nodes.new("ShaderNodeMixRGB");node.blend_type=mode
        for i,value in enumerate((f,a,b)):
            bind((*rgb_hex(value),1) if isinstance(value,str) else value,node.inputs[i])
        return node.outputs[0]
    def ramp(f,stops):
        node=nodes.new("ShaderNodeValToRGB");bind(f,node.inputs[0])
        cr=node.color_ramp
        for j,(pos,value) in enumerate(stops):
            e=cr.elements[j] if j<2 else cr.elements.new(pos)
            e.position=pos;e.color=(*rgb_hex(value),1)
        return node.outputs[0]
    def dot(a,b):
        node=nodes.new("ShaderNodeVectorMath");node.operation='DOT_PRODUCT'
        bind(a,node.inputs[0]);bind(b,node.inputs[1])
        return node.outputs['Value']
    def field(scale,detail=2):
        tr=nodes.new("ShaderNodeVectorMath");tr.operation='MULTIPLY'
        nt.links.new(coords.outputs['Object'],tr.inputs[0]);tr.inputs[1].default_value=scale
        tex=nodes.new("ShaderNodeTexNoise");tex.inputs['Scale'].default_value=1
        tex.inputs['Detail'].default_value=detail;nt.links.new(tr.outputs[0],tex.inputs[0])
        return tex.outputs['Fac']
    coords=nodes.new("ShaderNodeTexCoord")
    normal=nodes.new("ShaderNodeNewGeometry").outputs["Normal"]
    detail=normal
    if grains:
        tex=nodes.new("ShaderNodeTexImage");tex.image=grains
        nm=nodes.new("ShaderNodeNormalMap");bind(tex.outputs["Color"],nm.inputs["Color"])
        nm.inputs["Strength"].default_value=strength
        detail=nm.outputs["Normal"]
    vertex=nodes.new("ShaderNodeVertexColor")
    sep=nodes.new("ShaderNodeSeparateColor");bind(vertex.outputs["Color"],sep.inputs[0])
    ao,face,damp=list(sep.outputs)[:3]
    ndl=dot(detail if kind in (STONE,TRIM) else normal,SUN)
    if kind in (STONE,TRIM):
        grain=field((2.4,2.4,3.8))
        facing=dot(detail,(-.77,.40,.50))
        sky=calc('ADD',calc('MULTIPLY',facing,.38),calc('MULTIPLY',ao,.33))
        sky=calc('ADD',sky,calc('MULTIPLY',grain,.44))
        blue=ramp(sky,[(.18,"232F67"),(.58,"2D397D"),(.74,"384490"),(.87,"4F59B4")])
        # Damp edges follow the baked channels; the grain breaks up their edges at close range.
        cell=nodes.new("ShaderNodeTexVoronoi");cell.feature='DISTANCE_TO_EDGE'
        bind(coords.outputs['Object'],cell.inputs['Vector']);cell.inputs['Scale'].default_value=6.7
        edge=calc('SUBTRACT',.12,cell.outputs['Distance'])
        wet=calc('ADD',calc('ADD',damp,calc('MULTIPLY',edge,.76)),
                 calc('MULTIPLY',calc('SUBTRACT',grain,.50),.53))
        speck=field((16,16,16),2.2)
        green=ramp(calc('ADD',calc('MULTIPLY',grain,.54),calc('MULTIPLY',speck,.40)),
                   [(.25,"15240B"),(.52,"203611"),(.66,"304F16"),(.84,"4B7421")])
        if leaf_maps:
            # A wet face and the pillow crossing its edge see the same leaflets
            # at the same physical scale, including the tiny grazing highlights.
            uv=nodes.new("ShaderNodeVectorMath");uv.operation='SCALE'
            bind(coords.outputs['Object'],uv.inputs[0]);uv.inputs['Scale'].default_value=1/3.12
            diffuse_leaf,normal_leaf=[nodes.new("ShaderNodeTexImage") for _ in leaf_maps]
            for node,img in zip((diffuse_leaf,normal_leaf),leaf_maps):
                node.image=img;node.projection='BOX';node.projection_blend=.18
                bind(uv.outputs[0],node.inputs['Vector'])
            relief=nodes.new("ShaderNodeNormalMap")
            bind(normal_leaf.outputs['Color'],relief.inputs['Color'])
            angle=dot(relief.outputs['Normal'],(-.67,-.37,.64))
            shoot=calc('ADD',.60,calc('MULTIPLY',angle,.72))
            green=mix(.84,green,mix(.42,diffuse_leaf.outputs['Color'],shoot,'MULTIPLY'))
            level=nodes.new("ShaderNodeRGBToBW");bind(diffuse_leaf.outputs['Color'],level.inputs[0])
            wet=calc('ADD',wet,calc('MULTIPLY',calc('SUBTRACT',level.outputs[0],.084),1.35))
        stain=ramp(wet,[(.29,"000000"),(.71,"FFFFFF")])
        shadow=mix(stain,mix(face,"18280F",blue),green)
        shadow=mix(.50,shadow,ao,'MULTIPLY')
        lit=mix(face,"25341A","F5EFEF" if kind==TRIM else "EAE0D2")
        lit=mix(calc('LESS_THAN',ndl,.30),lit,mix(face,"203118","C9BFD6" if kind==TRIM else "8E86B4"))
        lit=mix(stain,lit,mix(.48,green,"5D8827"))
    elif kind==ROCK:
        bands=field((.28,.39,.042),2.3)
        strike=calc('ADD',calc('MULTIPLY',dot(detail,(-.47,-.76,.45)),.19),bands)
        shadow=ramp(strike,[(.24,"1C2B13"),(.659,"1D2C17"),(.691,"263160"),(.75,"2B3483"),
                            (.84,"3238AE"),(.94,"4150B5")])
        # Only upward-looking rock ledges catch any sun.
        z=nodes.new("ShaderNodeSeparateXYZ");bind(normal,z.inputs[0])
        lit=mix(calc('GREATER_THAN',z.outputs['Z'],.86),shadow,"C9C2D8")
    elif kind==MOSS:
        leaf=ramp(damp,[(.57,"17240F"),(.74,"2F401A"),(.89,"485E20"),(1,"5D8827")])
        fleck=calc('ADD',calc('MULTIPLY',dot(detail,(-.53,-.22,.82)),.29),
                   calc('MULTIPLY',field((28,28,28),2),.84))
        grain=ramp(fleck,[(.10,"364B27"),(.54,"B8C098"),(.77,"FEFFDA")])
        shadow=mix(.63,leaf,grain,'MULTIPLY')
        hemi=ramp(dot(detail,(-.45,-.25,.85)),[(0.0,"718366"),(.46,"B0BD9B"),(.85,"FFFFFF")])
        shadow=mix(.73,shadow,hemi,'MULTIPLY')
        shadow=mix(.34,shadow,ao,'MULTIPLY')
        lit=mix(.24,leaf,"83A447")
    else:
        meadow=field((1.24,.33,1.0),3)
        shadow=ramp(meadow,[(.20,"1B2D0B"),(.78,"243A11")])
        lit=ramp(meadow,[(.19,"5E8D2A"),(.56,"8BA63D"),(.81,"AFBE45")])
    if albedo:
        tex=nodes.new("ShaderNodeTexImage");tex.image=albedo
        if albedo_uv:
            elevation=nodes.new("ShaderNodeUVMap");elevation.uv_map=albedo_uv
            bind(elevation.outputs['UV'],tex.inputs['Vector'])
        # Apply the exported quarry grain to the art-directed lighting bands,
        # preserving the calibrated mean brightness of each material.
        luma=nodes.new("ShaderNodeRGBToBW");bind(tex.outputs['Color'],luma.inputs[0])
        ratio=calc('MULTIPLY',luma.outputs[0],[2.44,1.38,24.,14.3][kind])
        shadow=mix(.31 if kind==ROCK else (.88 if kind==STONE else .65),shadow,ratio,'MULTIPLY')
        lit=mix(.58,lit,ratio,'MULTIPLY')
        if kind==MOSS and albedo.size[0]==SIZE:
            pigment=tex.outputs['Color']
            shadow=mix(.76,pigment,hemi,'MULTIPLY')
            shadow=mix(.50,shadow,ao,'MULTIPLY')
            lit=mix(.15,pigment,"94A94D",'SCREEN')
        if kind==STONE and albedo_uv and "wall_bay_c" in albedo.name:
            height=nodes.new("ShaderNodeSeparateXYZ");bind(elevation.outputs['UV'],height.inputs[0])
            end=calc('MULTIPLY',calc('GREATER_THAN',height.outputs['Y'],.75),
                     calc('GREATER_THAN',height.outputs['X'],.70))
            inside=calc('MAXIMUM',end,calc('LESS_THAN',height.outputs['Y'],.28))
            opening=calc('MAXIMUM',0,dot(detail,(-.87,-.26,.42)))
            light=calc('ADD',.53,calc('MULTIPLY',opening,.56))
            wet_stone=mix(1,tex.outputs['Color'],light,'MULTIPLY')
            wet_stone=mix(.47,wet_stone,ao,'MULTIPLY')
            shadow=mix(inside,shadow,wet_stone)
            lit=mix(inside,lit,tex.outputs['Color'])
    floor=nodes.new("ShaderNodeEmission");bind(shadow,floor.inputs[0])
    diffuse=nodes.new("ShaderNodeBsdfDiffuse")
    # Aim the diffuse lobe into the key so each lit band has a flat value.
    # Back-facing planes and surfaces behind casters receive just the floor.
    delta=mix(1,lit,shadow,'SUBTRACT')
    if kind in ("meadow",TRIM):
        boost=nodes.new("ShaderNodeVectorMath");boost.operation='SCALE'
        bind(delta,boost.inputs[0]);boost.inputs['Scale'].default_value=1.66 if kind=="meadow" else 1.10
        delta=boost.outputs[0]
    bind(mix(calc('GREATER_THAN',ndl,.02),(0,0,0,1),delta),diffuse.inputs['Color'])
    aim=nodes.new("ShaderNodeCombineXYZ")
    for socket,value in zip(aim.inputs,SUN):
        socket.default_value=value
    bind(aim.outputs[0],diffuse.inputs['Normal'])
    result=nodes.new("ShaderNodeAddShader");bind(floor.outputs[0],result.inputs[0])
    bind(diffuse.outputs[0],result.inputs[1])
    out=nodes.new("ShaderNodeOutputMaterial");bind(result.outputs[0],out.inputs[0])


def paint_import(ob):
    foliage=next(m for m in ob.data.materials if m.name.split('.')[0]==MATERIAL_NAMES[MOSS])
    images={n.image.colorspace_settings.name:n.image for n in foliage.node_tree.nodes
            if n.type=='TEX_IMAGE' and n.image}
    for mat in ob.data.materials:
        paint(mat,MATERIAL_NAMES.index(mat.name.split('.')[0]),(images['sRGB'],images['Non-Color']))


def surface_studies(tmp):
    """Neutral-light closeups on a re-imported wall, using its embedded PBR maps."""
    reset();scene=cycles();ob=import_one("fortress_wall_bay_c")
    for mat in ob.data.materials:
        nodes=mat.node_tree.nodes
        base=next(n for n in nodes if n.type=='TEX_IMAGE' and n.image.colorspace_settings.name=='sRGB')
        # COLOR_0 stores the game's three masks. For a material study show
        # the actual albedo without multiplying it by the masks as RGB paint.
        mat.node_tree.links.new(base.outputs['Color'],nodes.get("Principled BSDF").inputs["Base Color"])
    world((.70,.77,.89),.45)
    sun((-.72,-.40,.57),2.0,rgb_hex("FFF2DD"),8)
    cam=camera();cam.data.type='ORTHO'
    tree=BVHTree.FromObject(ob,bpy.context.evaluated_depsgraph_get())
    stone=tree.ray_cast((-4,7.0,6.75),(1,0,0),10)[0]
    moss=tree.ray_cast((-.50,16.93,5),(0,0,-1),10)[0]
    assert stone is not None and moss is not None
    scene.cycles.samples=32
    for label,focus,view,width in (("quarry",stone,(-1,-.30,.14),2.85),
                                  ("moss",moss,(-.59,-.25,.81),1.10)):
        direction=Vector(view).normalized()
        cam.rotation_euler=(-direction).to_track_quat('-Z','Y').to_euler()
        cam.location=focus+direction*6
        cam.data.ortho_scale=width
        render(tmp,"surface_"+label,1100,429)


def studio(tmp,i):
    name=NAMES[i]
    reset(); scene=cycles(); ob=import_one(name)
    world((0,0,0),0,sky=rgb_hex("BDC5BD"))
    sun(SUN,3.14,rgb_hex("FFF9EC"),.29)
    scene.cycles.diffuse_bounces=0
    scene.view_settings.view_transform='Standard'
    paint_import(ob)
    coords=np.array([tuple(v.co) for v in ob.data.vertices])
    lo,hi=coords.min(axis=0),coords.max(axis=0)
    span=max(hi-lo)
    banked=is_wall(name) or "turret" in name
    floor_z=-.002 if banked else lo[2]-.002
    plane=max(span*22,400)
    scenery("Studio floor",[(-plane,-plane,floor_z),(plane,-plane,floor_z),(plane,plane,floor_z),
                           (-plane,plane,floor_z)],[(0,1,2,3)],simple_mat("Studio chalk",(.43,.49,.50)))
    cam=camera();cam.data.type='ORTHO'; cam.data.clip_end=10000
    directions=[(-1,-.82,.58),(-1,-1,.66),(-1,-1,.66),(-1,-.28,.45),
                (-1,-.55,.40),(.55,-1,.36),(-1,-.78,.54),
                (-1,-.49,.49),(-1,-.54,.43),(-1,-.71,.54)]
    direction=Vector(directions[i]).normalized()
    cam.rotation_euler=(-direction).to_track_quat('-Z','Y').to_euler()
    m=cam.rotation_euler.to_matrix()
    right=np.array(m@Vector((1,0,0)));up=np.array(m@Vector((0,1,0)));depth=np.array(direction)
    coords_x,coords_y=coords@right,coords@up
    w,h=(550,1313) if i==3 else (734,584)
    cam.data.ortho_scale=max(np.ptp(coords_x),np.ptp(coords_y)*w/h)*1.19 if w>=h else max(np.ptp(coords_y),np.ptp(coords_x)*h/w)*1.12
    center=right*(coords_x.min()+coords_x.max())*.5+up*(coords_y.min()+coords_y.max())*.5+depth*np.mean(coords@depth)
    cam.location=Vector(center)+direction*(span*3)
    render(tmp,name,w,h)
    if i in (1,3):
        aims={0:(.62,9,10),1:(-2.6,-2.5,14.36),3:(13,0,115)}
        target=Vector(aims[i])
        direction=Vector((-.98,-.24,.23) if i!=1 else (-.84,-.54,.22)).normalized()
        bend=ob.data.attributes["_WIND"].data
        moss=[]
        for p in ob.data.polygons:
            if ob.data.materials[p.material_index].name!="Fortress_Moss":
                continue
            if max(bend[j].value for j in p.vertices)>.08:
                moss.append(p.center.copy())
        tree=BVHTree.FromObject(ob,bpy.context.evaluated_depsgraph_get())
        # Aim at the nearest visible tuft; a lip can hide a patch behind it.
        focus=next(p for p in sorted(moss,key=lambda p:(p-target).length_squared)
                   if tree.ray_cast(p+direction*.022,direction,span*2)[0] is None)
        cam.rotation_euler=(-direction).to_track_quat('-Z','Y').to_euler()
        cam.data.type='PERSP';cam.data.lens=19 if i==0 else 23;cam.data.clip_start=.025
        cam.location=focus+direction*{0:1.15,1:2.35,3:6.5}[i]
        render(tmp,name+"_detail",894,368)
    if i in (7,8,9):
        focus=Vector({7:(1,11.4,7.15),8:(.86,12.4,3.0),9:(-3.6,-1.3,16.8)}[i])
        direction=Vector({7:(-1,-.15,.10),8:(-1,-.25,.14),9:(-.88,-.50,.35)}[i]).normalized()
        cam.rotation_euler=(-direction).to_track_quat('-Z','Y').to_euler()
        cam.data.ortho_scale={7:11,8:11.4,9:11.0}[i]
        cam.location=focus+direction*30
        render(tmp,name+"_detail",894,368)
        if i==8:
            cam.data.ortho_scale=7.75
            cam.location=Vector((1.24,DRAIN_Y,2.90))+direction*30
            scene.cycles.samples=32
            render(tmp,"drain_closeup",1280,800)
    # Technical views use a flat field, allowing strict level cameras without
    # the ground plane obscuring the bottom row of pixels.
    scene.render.film_transparent=False
    cam.data.type='ORTHO'
    bpy.data.objects["Studio floor"].hide_render=True
    world((0,0,0),0,sky=rgb_hex("AFBBB6"))
    scene.cycles.samples=8
    front=(0,-1,0) if i==5 else (-1,0,0)
    side=(-1,0,0) if i==5 else (0,-1,0)
    for key,vec in [("front",front),("side",side),("top",(0,0,1))]:
        direction=Vector(vec)
        cam.rotation_euler=(-direction).to_track_quat('-Z','Y').to_euler()
        m=cam.rotation_euler.to_matrix()
        right=np.array(m@Vector((1,0,0))); up=np.array(m@Vector((0,1,0)))
        u=coords@right;v=coords@up;depth=np.array(direction)
        center=right*(u.min()+u.max())*.5+up*(v.min()+v.max())*.5+depth*np.mean(coords@depth)
        cam.data.ortho_scale=max(np.ptp(u),np.ptp(v)*1.54)*1.10
        cam.location=Vector(center)+direction*(3*span)
        render(tmp,name+"_"+key,308,200)


def assembly(tmp, wide_review=False):
    reset(); scene=cycles()
    world((0,0,0),0,sky=rgb_hex("385CE6"))
    sun(SUN,3.14,rgb_hex("FFF9EC"),.23)
    scene.cycles.diffuse_bounces=0
    scene.view_settings.view_transform='Standard'
    originals={i:import_one(NAMES[i]) for i in (0,1,2,3,7,8,9)}
    buried_toes={}
    for i,ob in originals.items():
        if i!=3:
            buried_toes[i]=[Vector(v) for v in {tuple(v.co) for v in ob.data.vertices if abs(v.co.z+1.2)<.0001}]
            assert buried_toes[i]
    for ob in originals.values():
        paint_import(ob)
        ob.hide_render=True
        ob.hide_viewport=True
    grade=-.16
    for i in (0,3,7,8):
        # Blender decomposes object transforms into TRS, losing a grade shear.
        # Grade the re-imported review mesh once, then instance that mesh.
        mat=Matrix.Identity(4);mat[2][1]=grade
        originals[i].data.transform(mat,shape_keys=True)
    tower_feet=[];toe_samples=[]
    def place(i,x,y,z):
        base=originals[i];ob=bpy.data.objects.new(base.name+" module",base.data)
        bpy.context.collection.objects.link(ob)
        if wide_review and i in (1,9):
            # Representative course placement scales from src/world/placement.ts.
            y+=15;z+=grade*15
            ob.scale=(1.13,1.13,1.16)
        ob.location=(x,y,z)
        if i in buried_toes:
            for v in buried_toes[i]:
                p=ob.location+Vector((v.x*ob.scale.x,v.y*ob.scale.y,v.z*ob.scale.z))
                if i in (0,7,8):
                    p.z+=grade*v.y
                toe_samples.append(p)
        if i in (1,2,9):
            toe_radius=5.25 if i==2 else (10.8 if wide_review else 7.05)
            tower_feet.append((x,y,z,toe_radius))
        if i==3:
            ob.visible_shadow=False
    for j in range(-4,16):
        y=j*24
        curtain=(7,8,0,0,7,8,7,8,0,7,8,0)[j%12]
        # Stagger the curtain joints relative to the towers. In this camera
        # the repaired face and the culvert then look out between two drums.
        entry=y+3.5
        place(curtain,1.22,entry,grade*entry-.42)
        if j%3==0:
            if y>=-24:
                place(9 if j%6==0 else 1,-.35,y,grade*y-.68)
            for offset in ([19.4,44.5,64.0] if j>=0 else [19.4,41.5,58.5]):
                sy=y+offset
                if sy>=-60:
                    place(2,1.63,sy,grade*sy-.54)
    for j in range(-2,4):
        y=j*80;place(3,19,y,grade*y+8)
    verts=[];faces=[]
    xs=[-160,-90,-55,-38,-28,-17,*range(-14,6),8,11,14,17,20,24,30,50,80]
    ys=list(range(-144,441,2))
    if wide_review:
        xs=[-1800,-900,-450,-240]+xs
        ys+=list(range(450,1801,25))
    def turf(x,y):
        if x<5:
            verge=1.13*sin(PI*saturate(-x/32))**1.8+.62*math.exp(-((x-1)/5)**2)
            fall=.355*x
            if wide_review and x< -35:
                fall=-.355*35+.030*(x+35)
            downhill=grade*min(y,450) if wide_review else grade*y
            ground=downhill+fall+.24-verge+.19*sin(.057*y+.18*x)*min(1,abs(x)/10)
            # Fine sediment continues out onto the slope past the modeled turf.
            # Bring the meadow through each toe in world space, including the
            # uphill and downhill sides of unsheared round towers.
            apron=grade*y-.48+.08*(x+1)+.13*sin(.39*y+.29*x)
            def ease(f):
                f=saturate(f)
                return f*f*(3-2*f)
            ground+=max(0,apron-ground)*ease((x+12)/10)
            for cx,cy,base,r in tower_feet:
                if abs(cy-y)>r+6:
                    continue
                d=math.hypot(x-cx,y-cy)
                mud=base-.23-.05*d+.16*sin(.55*x+.43*y)
                ground+=max(0,mud-ground)*ease((r+6-d)/6)
            return ground
        base=float(np.interp(x,[5,8,11,14,17,20,24,30,50,80],
                             [2.0,10,17,22.3,25.6,26.1,25.2,24,23,28]))
        extra=min(1,(x-5)/12)*.044*y
        return base+grade*y+extra+.28*sin(.088*y)
    for y in ys:
        for x in xs:
            verts.append((x,y,turf(x,y)))
    for j in range(len(ys)-1):
        for k in range(len(xs)-1):
            a=j*len(xs)+k;faces.append((a,a+1,a+len(xs)+1,a+len(xs)))
    turf_mat=simple_mat("Meadow turf",(1,1,1));paint(turf_mat,"meadow")
    meadow=[f for f in faces if verts[f[0]][0]<5]
    shelf=[f for f in faces if verts[f[0]][0]>=5]
    scenery("Meadow",verts,meadow,turf_mat)
    # The grassy shelf belongs to the shadow-exempt cliff backdrop.
    scenery("Cliff turf shelf",verts,shelf,turf_mat).visible_shadow=False
    ground=BVHTree.FromPolygons(verts,faces)
    cover=[]
    for p in toe_samples:
        hit=ground.ray_cast((p.x,p.y,p.z+100),(0,0,-1),200)[0]
        assert hit is not None,("outside review meadow",tuple(p))
        cover.append(hit.z-p.z)
    assert min(cover)>0,("exposed hillside skirt",min(cover),tuple(toe_samples[cover.index(min(cover))]))
    # A sliver of the companion asset at the edge restores the reference's
    # distant scale cue when the full environment kit has been built.
    if (MODELS/"citadel.glb").is_file():
        bpy.ops.import_scene.gltf(filepath=str(MODELS/"citadel.glb"))
        backdrop=list(bpy.context.selected_objects)
        for ob in [ob for ob in backdrop if ob.parent is None]:
            ob.location+=Vector((-63,843,-91 if wide_review else -37))
        for mat in {m for ob in backdrop if ob.type=='MESH' for m in ob.data.materials}:
            nt=mat.node_tree;n=nt.nodes
            output=next(node for node in n if node.type=='OUTPUT_MATERIAL')
            surface=output.inputs['Surface'].links[0].from_socket
            haze=n.new('ShaderNodeEmission');haze.inputs[0].default_value=(.54,.64,1,1)
            mix=n.new('ShaderNodeMixShader');mix.inputs[0].default_value=.46
            nt.links.new(surface,mix.inputs[1]);nt.links.new(haze.outputs[0],mix.inputs[2])
            nt.links.new(mix.outputs[0],output.inputs['Surface'])
    # Fine stalks catch a few bright glints along the turf without using textures
    # from the supplied footage in the reconstructed panel.
    local=random.Random(1771);vs=[];fs=[]
    for _ in range(23000):
        x=local.uniform(-37,2);y=local.uniform(-44,158)
        z=turf(x,y)-.028
        h=local.uniform(.045,.15);w=local.uniform(.010,.035)
        a=len(vs);vs.extend([(x-w,y,z),(x+w,y,z),(x+.035,y+.064,z+h)])
        fs.append((a,a+1,a+2))
    scenery("Alpine grass blades",vs,fs,turf_mat)
    cam=camera(); cam.location=(-35.1198,-65.3141,.2497)
    yaw=.0182101; pitch=.144013
    if wide_review:
        cam.location.x-=7.3
        pitch-=.036
    aim=Vector((sin(yaw)*cos(pitch),cos(yaw)*cos(pitch),sin(pitch)))
    cam.rotation_euler=aim.to_track_quat('-Z','Y').to_euler()
    cam.data.sensor_fit='HORIZONTAL';cam.data.sensor_width=36
    cam.data.lens=1440.50*36/820
    # Principal point of the full 1920x1080 shot after its 820x800 crop.
    cam.data.shift_x=(410+140)/820;cam.data.shift_y=(390-400)/820
    render(tmp,"assembly",820,800)
    return {"buried_toe_samples":len(cover),"minimum_meadow_cover_m":round(min(cover),3)}


def main():
    if "--review-only" not in sys.argv:
        with tempfile.TemporaryDirectory(dir=HERE,prefix=".gltf-") as work:
            directory=Path(work)
            export_assets(directory)
            stats=verify(directory)
            for name in NAMES:
                if name=="cliff_slab":
                    continue
                filename=name+".glb"
                (directory/filename).replace(MODELS/filename)
            (HERE/"stats.json").write_text(json.dumps(stats,indent=2)+"\n")
    if "--assets-only" in sys.argv:
        return
    with tempfile.TemporaryDirectory(dir=HERE,prefix=".review-") as work:
        tmp=Path(work)
        ground_check=assembly(tmp)
        stats_path=HERE/"stats.json"
        stats=json.loads(stats_path.read_text())
        stats["review"]["hillside_contact"]=ground_check
        stats_path.write_text(json.dumps(stats,indent=2)+"\n")
        for i in range(len(NAMES)):
            studio(tmp,i)
        surface_studies(tmp)
        interpreter=os.environ.get("IR_LAYOUT_PYTHON") or shutil.which("python")
        subprocess.run([interpreter,str(Path(__file__).resolve()),"--layout",str(tmp)],check=True)
        (tmp/"drain_closeup.png").replace(HERE/"review_drain.png")


if __name__=="__main__":
    try:
        if "--v7" in sys.argv:
            # Stage only. External survey maps can be supplied with
            # --prepare-maps --source <directory>; review uses the staged GLBs.
            import fortress_v7
            fortress_v7.main()
        else:
            main()
    except Exception:
        import traceback
        traceback.print_exc()
        sys.stdout.flush();sys.stderr.flush()
        sys.exit(1)
