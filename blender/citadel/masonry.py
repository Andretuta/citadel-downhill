"""Closed masonry solids in a local facade frame. Front is local -Y."""
from collections import Counter
from contextlib import contextmanager
from math import cos, sin, pi, sqrt
from pathlib import Path
import subprocess
import tempfile

import bpy
import numpy as np

STONE, CREAM, RECESS = range(3)
NAMES = ("Citadel_Limestone", "Citadel_DomeCream", "Citadel_DarkRecess")
parts = Counter()
tiers = {}
vertices = [[], [], []]
faces = [[], [], []]
smooth_faces = [[], [], []]
finial_caps = []
shell_uvs = [{}, {}, {}]
TILE_METRES = 8
frame = (0.0, 0.0, 1.0, 0.0)


@contextmanager
def site(x, y, angle=0):
    global frame
    previous = frame
    ox, oy, c, s = frame
    ca, sa = cos(angle), sin(angle)
    frame = (ox+c*x-s*y, oy+s*x+c*y, c*ca-s*sa, s*ca+c*sa)
    try:
        yield
    finally:
        frame = previous


def solid(points, polygons, material=STONE, smooth=()):
    ox, oy, c, s = frame
    offset = len(vertices[material])
    base = len(faces[material])
    vertices[material].extend((ox+c*x-s*y, oy+s*x+c*y, z) for x, y, z in points)
    faces[material].extend(tuple(offset+i for i in poly) for poly in polygons)
    smooth_faces[material].extend(base+i for i in smooth)


def prism(outline, low, high, material=STONE):
    n = len(outline)
    points = [(x, y, z) for z in (low, high) for x, y in outline]
    polys = [tuple(reversed(range(n))), tuple(range(n, 2*n))]
    polys += [(i, (i+1)%n, (i+1)%n+n, i+n) for i in range(n)]
    solid(points, polys, material)


def box(x, y, z, w, d, h, material=STONE, bevel=0):
    a, b = w/2, d/2
    if bevel:
        t = min(bevel, a*.48, b*.48)
        xy = [(-a+t,-b),(a-t,-b),(a,-b+t),(a,b-t),(a-t,b),(-a+t,b),(-a,b-t),(-a,-b+t)]
    else:
        xy = [(-a,-b),(a,-b),(a,b),(-a,b)]
    prism([(x+u,y+v) for u,v in xy], z, z+h, material)


def elevation(outline, y, depth, material=STONE):
    # Counterclockwise X/Z outline viewed from the player.
    n = len(outline)
    points = [(x, d, z) for d in (y,y+depth) for x,z in outline]
    polys = [tuple(range(n)), tuple(reversed(range(n,2*n)))]
    polys += [(i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n)]
    solid(points, polys, material)


def hipped_roof(x, y, eave, w, d, rise, hip=.24):
    # Ridge runs along local Y. Shorten its ends for a hip or use the full
    # length for a gable. The underside is closed for projecting eaves.
    a,b=w/2,d/2
    end=b*(1-hip)
    points=[(x-a,y-b,eave),(x+a,y-b,eave),(x+a,y+b,eave),(x-a,y+b,eave),
            (x,y-end,eave+rise),(x,y+end,eave+rise)]
    solid(points,[(3,2,1,0),(0,1,4),(1,2,5,4),(2,3,5),(3,0,4,5)])


def carved_face(width, y, base, height, openings):
    """Stone face with blind, splayed openings cut into it. Each opening gives
    local centre, sill, width, height, recess depth and back-wall material."""
    top=base+height
    def surface(profile,material=STONE):
        solid(profile,[tuple(range(len(profile)))],material)
    def flat(outline):
        surface([(x,y,z) for x,z in outline])
    def strip(left,right):
        if right>left:
            flat([(left,base),(right,base),(right,top),(left,top)])
    cursor=-width/2
    for x,sill,w,h,depth,back in sorted(openings):
        r=w/2
        left,right=x-r,x+r
        assert left>=cursor and right<=width/2 and 0<=sill and sill+h<=height
        strip(cursor,left)
        low=base+sill
        rise=min(h*.42,r*1.42)
        arch=[(x+u,low+h-rise+v) for u,v in curve(r,rise,True,6)]
        flat(arch+[(right,top),(left,top)])
        if sill:
            flat([(left,base),(right,base),(right,low),(left,low)])
        outline=[(left,low),(right,low)]+list(reversed(arch))
        outer=[(u,y,v) for u,v in outline]
        inner=[(x+(u-x)*.70,y+depth,low+h*.5+(v-low-h*.5)*.91) for u,v in outline]
        for i in range(len(outer)):
            j=(i+1)%len(outer)
            surface([outer[i],outer[j],inner[j],inner[i]])
        surface(inner,back)
        cursor=right
    strip(cursor,width/2)


def chamber(x,y,z,w,d,h,front=(),west=(),chamfer=1.0):
    # Chambers meet the terrace at z. The west elevation is visible in the
    # reference camera and has its own window placement.
    a,b=w/2,d/2
    c=min(chamfer,a*.4,b*.4)
    outline=[(-a+c,-b),(a-c,-b),(a,-b+c),(a,b-c),
             (a-c,b),(-a+c,b),(-a,b-c),(-a,-b+c)]
    with site(x,y):
        points=[(u,v,level) for level in (z,z+h) for u,v in outline]
        polys=[tuple(reversed(range(8))),tuple(range(8,16))]
        for i in (1,2,3,4,5,7):
            j=(i+1)%8
            polys.append((i,j,j+8,i+8))
        solid(points,polys)
        carved_face(w-2*c,-b,z,h,front)
        with site(0,0,-pi/2):
            carved_face(d-2*c,-a,z,h,west)


def lathe(x, y, rings, n=12, material=STONE, smooth=False, phase=0, finial=False, unwrap_shell=False):
    points = []
    loops = []
    for z,r in rings:
        ring = []
        for i in range(n if r else 1):
            a = phase + i*2*pi/n
            ring.append(len(points))
            points.append((x+r*cos(a),y+r*sin(a),z))
        loops.append(ring)
    polys = []
    curved = []
    # Integer repeats bring the last course or rib round to the first.
    # Measure V along the meridian; each pole wedge gets its own UV tip.
    meridian = 0
    repeats = max(1,round(2*pi*max(r for _,r in rings)/TILE_METRES))
    for level,(lo, hi) in enumerate(zip(loops, loops[1:])):
        dz = rings[level+1][0] - rings[level][0]
        dr = rings[level+1][1] - rings[level][1]
        upper = meridian + sqrt(dz*dz + dr*dr)/TILE_METRES
        for i in range(n):
            j=(i+1)%n
            if len(lo)==1:
                face=(lo[0],hi[j],hi[i])
            elif len(hi)==1:
                face=(lo[i],lo[j],hi[0])
            else:
                face=(lo[i],lo[j],hi[j],hi[i])
            curved.append(len(polys))
            if unwrap_shell:
                left,right = i*repeats/n,(i+1)*repeats/n
                coords = [(left,meridian),(right,meridian),(right,upper),(left,upper)]
                if len(hi)==1:
                    coords = coords[:2] + [((left+right)/2,upper)]
                elif len(lo)==1:
                    coords = [((left+right)/2,meridian)] + coords[2:]
                shell_uvs[material][len(faces[material])+len(polys)] = coords
            polys.append(face)
        meridian = upper
    if len(loops[0])>1:
        polys.append(tuple(reversed(loops[0])))
    if len(loops[-1])>1:
        polys.append(tuple(loops[-1]))
    solid(points,polys,material,curved if smooth else ())
    if finial:
        finial_caps.append(vertices[material][-n:])


def dome(x,y,z,r,h,n=16,onion=False,material=CREAM):
    steps=4 if n<=12 else 8
    profile = [(0,1),(.18,1.10),(.4,1.02),(.64,.73),(.83,.36),(1,0)] if onion else [
        (sin(i*pi/(steps*2)),cos(i*pi/(steps*2))) for i in range(steps)] + [(1,0)]
    lathe(x,y,[(z+h*v,r*k) for v,k in profile],n,material,True,unwrap_shell=True)


def curve(rx, rise, pointed, segments):
    if pointed:
        # Two circular arcs sharing a pointed apex.
        half=segments//2
        out=[]
        for i in range(2*half+1):
            t=i/half-1
            h=sqrt(max(0,4-(1+abs(t))**2))/sqrt(3)
            out.append((rx*t,rise*h))
        return out
    return [(-rx*cos(pi*i/segments),rise*sin(pi*i/segments)) for i in range(segments+1)]


def wall(x,y,base,w,depth,top,bays,r,spring,rise,pointed=False,segments=8):
    # A single extruded arcade outline. Every bay is open all the way through.
    left=x-w/2
    contour=[(left,base)]
    arc=curve(r,rise,pointed,segments)
    for i in range(bays):
        mid=left+w*(i+.5)/bays
        if spring>base:
            contour.append((mid-r,base))
        contour.extend((mid+dx,spring+dz) for dx,dz in arc)
        if spring>base:
            contour.append((mid+r,base))
    contour += [(left+w,base),(left+w,top),(left,top)]
    elevation(contour,y,depth)


def archivolt(x,y,z0,spring,rx,rz,width,depth,segments=42):
    # A projecting fillet, sloping bevel and flat face on each stepped order.
    profiles=[(0,depth),(0,.85),(.34,.18),(.83,-.35),
              (width-.60,0),(width,.8),(width,depth)]
    points=[]
    for rad,d in profiles:
        r=rx+rad
        path=[(-r,z0)]+[(u,spring+v) for u,v in curve(r,rz+rad,False,segments)]+[(r,z0)]
        points.extend((x+u,y+d,z) for u,z in path)
    n=segments+3
    p=len(profiles)
    polys=[]
    for i in range(p):
        j=(i+1)%p
        polys.extend((i*n+k,i*n+k+1,j*n+k+1,j*n+k) for k in range(n-1))
    polys += [tuple(i*n for i in range(p)),tuple(i*n+n-1 for i in reversed(range(p)))]
    solid(points,polys)


def gallery(x,y,z,w,h,bays,depth=1.5,point=True,open_back=False):
    stride=w/bays
    rx=stride*.35
    rise=min(h*.28,rx*(1.7 if point else 1))
    spring=z+h-rise-min(1.0,h*.13)
    wall(x,y,z,w,depth,z+h,bays,rx,spring,rise,point,4 if stride<7.6 else 6)
    if not open_back:
        box(x,y+depth+.5,z,w,.6,h,RECESS)


def needle(x,y,z,r,h,n=4):
    # Measure across flats, including on four-sided spires. A capped stone tip
    # retains a readable pixel at the establishing distance.
    tip=.48/cos(pi/n)
    lathe(x,y,[(z,max(r,tip)),(z+h*.91,max(r*.10,tip)),(z+h,tip)],n,STONE,
          phase=pi/4,finial=True)


def pinnacle(x,y,z,r,h):
    lathe(x,y,[(z,r*.86),(z+h*.37,r*.74),(z+h*.40,r),(z+h*.44,r*.9)],6)
    needle(x,y,z+h*.44,r*.88,h*.56,6)


def architectural_uvs(mesh, material):
    coords=np.empty((len(mesh.vertices),3),np.float32)
    mesh.vertices.foreach_get('co',coords.ravel())
    indices=np.empty(len(mesh.loops),np.int32)
    mesh.loops.foreach_get('vertex_index',indices)
    x,y,z=coords[indices].T
    normals=np.empty((len(mesh.polygons),3),np.float32)
    mesh.polygons.foreach_get('normal',normals.ravel())
    sizes=np.empty(len(mesh.polygons),np.int32)
    mesh.polygons.foreach_get('loop_total',sizes)
    normals=np.repeat(normals,sizes,axis=0)
    axis=np.argmax(abs(normals),axis=1)
    nx,ny,nz=normals.T
    u=np.choose(axis,[np.where(nx>0,y,-y),np.where(ny<0,x,-x),np.where(nz>0,x,-x)])
    uv=np.column_stack((u,np.where(axis==2,y,z)))/TILE_METRES
    for face,coords in shell_uvs[material].items():
        poly=mesh.polygons[face]
        uv[poly.loop_start:poly.loop_start+poly.loop_total]=coords
    layer=mesh.uv_layers.new(name='Masonry')
    layer.uv.foreach_set('vector',uv.ravel())


def materialize():
    result=[]
    palette=[(.91,.885,.825),(.98,.88,.63),(.43,.45,.60)]
    for m,name in enumerate(NAMES):
        mat=bpy.data.materials.new(name)
        mat.diffuse_color=(*palette[m],1)
        mat.use_nodes=True
        bsdf=mat.node_tree.nodes.get('Principled BSDF')
        bsdf.inputs['Base Color'].default_value=(*palette[m],1)
        bsdf.inputs['Roughness'].default_value=.84
        mesh=bpy.data.meshes.new(name.split('_')[1])
        mesh.from_pydata(vertices[m],[],faces[m])
        mesh.materials.append(mat)
        mesh.update()
        architectural_uvs(mesh,m)
        for i in smooth_faces[m]:
            mesh.polygons[i].use_smooth=True
        obj=bpy.data.objects.new(name.split('_')[1],mesh)
        bpy.context.collection.objects.link(obj)
        result.append(obj)
    here=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(dir=here,prefix='.tiles-') as temp:
        subprocess.run(['python',str(here/'stone_tiles.py'),temp],check=True)
        for obj,tile in zip(result,('Alabaster','CreamPanels')):
            mat=obj.data.materials[0]
            nodes=mat.node_tree.nodes
            link=mat.node_tree.links.new
            bsdf=nodes.get('Principled BSDF')
            normal=nodes.new('ShaderNodeNormalMap')
            normal.uv_map='Masonry'
            link(normal.outputs['Normal'],bsdf.inputs['Normal'])
            for channel,target in [('Albedo',bsdf.inputs['Base Color']),('Normal',normal.inputs['Color'])]:
                image=bpy.data.images.load(str(Path(temp)/(tile+'_'+channel+'.png')))
                if channel=='Normal':
                    image.colorspace_settings.name='Non-Color'
                image.pack()
                tex=nodes.new('ShaderNodeTexImage')
                tex.image=image
                link(tex.outputs['Color'],target)
    return result
