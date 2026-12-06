"""Build and photograph the alpine escarpment. Blender 5.3, Cycles/OptiX.

blender -b -P blender/cliff/build_cliff_kit.py -- build
blender -b -P blender/cliff/build_cliff_kit.py -- review
python blender/cliff/build_cliff_kit.py plates

Set CLIFF_WORK to a scratch working directory and CLIFF_REFERENCE to the crop
if different from the defaults below. For Blender's Python 3.13, install
xatlas 0.0.11 in its Python environment or into CLIFF_WORK/uvpack. The plate
compositor uses the system Python with Pillow and NumPy.

Windows setup for the default work directory:
python -m pip install --target blender/cliff/tmp/uvpack --only-binary=:all: --no-deps --python-version 3.13 xatlas==0.0.11
"""
from itertools import combinations
import argparse
import json
import math
import os
from pathlib import Path
import random
import struct
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
MODELS = HERE.parents[1] / "public/assets/models"
WORK = Path(os.environ.get("CLIFF_WORK", HERE / "tmp"))
REFERENCE = Path(os.environ.get("CLIFF_REFERENCE", Path(os.environ.get("IR_REFERENCE_DIR", HERE.parent / "ref")) / "crops" / "wall_cliff_f01.png"))
NAMES = ("cliff_monolith_a", "cliff_monolith_b", "cliff_buttress")
DIMENSIONS = ((75, 90, 260), (85, 100, 280), (45, 55, 160))  # Blender X, Y, crown Z
SEEDS = (3907, 9413, 5519)
SUN = (.60, -.45, .66)
MAP_SIZE = 2048

if "bpy" in sys.modules or "--" in sys.argv:
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree


def active(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def make_mesh(name, vertices, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def apply(obj, kind, **settings):
    active(obj)
    mod = obj.modifiers.new(kind.title(), kind)
    for key, value in settings.items():
        setattr(mod, key, value)
    bpy.ops.object.modifier_apply(modifier=mod.name)


def remove(obj):
    mesh = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    if not mesh.users:
        bpy.data.meshes.remove(mesh)


def points(mesh, attr="co"):
    values = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get(attr, values)
    return values.reshape(-1, 3)


def set_points(mesh, coords):
    mesh.vertices.foreach_set("co", np.asarray(coords, np.float32).ravel())
    mesh.update()


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def smooth(a, b, v):
    x = np.clip((v-a)/(b-a), 0, 1)
    return x*x*(3-2*x)


def halfspace_mesh(planes):
    """Intersect triples of supporting planes, then walk each surviving facet CCW."""
    planes = np.array(planes, dtype=np.float64)
    n, d = planes[:, :3], planes[:, 3]
    ijk = np.array(list(combinations(range(len(d)), 3)))
    mats = n[ijk]
    good = np.abs(np.linalg.det(mats)) > 1e-8
    v = np.linalg.solve(mats[good], d[ijk[good]][:, :, None])[:, :, 0]
    v = v[np.all(v @ n.T <= d + 1e-6, axis=1)]
    v = np.unique(v.round(7), axis=0)
    faces = []
    for normal, distance in zip(n, d):
        ids = np.flatnonzero(abs(v @ normal - distance) < 1e-5)
        if len(ids) < 3:
            continue
        p = v[ids] - np.mean(v[ids], axis=0)
        axis = unit(p[0])
        up = np.cross(unit(normal), axis)
        faces.append(ids[np.argsort(np.arctan2(p @ up, p @ axis))].tolist())
    return v, faces


def prism(rng, center, radii, height, bearing, lean, bedding, chipped=True):
    """A joint-bounded block. Side, bed and spall planes intersect in 3D."""
    rx, ry = radii
    planes = []
    count = rng.choice((6, 7, 7, 8))
    for side in range(count):
        angle = bearing + 2*math.pi*side/count + rng.uniform(-.12, .12)
        a, b = math.cos(angle)/rx, math.sin(angle)/ry
        taper = rng.uniform(-.32, .38) / height
        planes.append((a, b, -a*lean[0] - b*lean[1] + taper, rng.uniform(.88, 1.04)))
    bed_x, bed_y = bedding
    planes.extend(((-bed_x, -bed_y, 1, height/2), (bed_x, bed_y, -1, height/2)))
    if chipped:
        # Oblique spall scars terminate the long joint planes at different heights.
        for i in range(rng.randint(3, 6)):
            angle = bearing + rng.uniform(0, 2*math.pi)
            a, b = math.cos(angle)/rx, math.sin(angle)/ry
            c = rng.choice((-1, 1))*rng.uniform(.85, 2.8)/height
            planes.append((a, b, c-a*lean[0]-b*lean[1], rng.uniform(.90, 1.30)+.16*abs(c*height)))
    v, f = halfspace_mesh(planes)
    return v+center, f


# x, along-wall y, summit fraction, cross-section radii, overall drift to crown.
# The far shoulders keep the kit volumetric; the near ribs frame the fault mouths.
SPINES = (
    [(38,-26,.77,22,20,-3, 4), (43,  0,1.0,27,21,-5, 6), (39,26,.92,25,18,-4,-3),
     (27,-34,.59,18,15,-6, 2), (21,-18,.86,16,14,-6, 4), (24, 7,.73,18,13,-3,-3),
     (20, 30,.84,15,13, 0,-7), (50, 12,.83,18,25, 2, 0)],
    [(45,-30,.86,22,19,-3,-1), (48, -5,.94,22,26,-5, 4), (45,26,1.0,20,21,-7,-2),
     (28,-34,.73,17,14,-8, 1), (24,  0,.91,20,17,-5,-8), (32,29,.66,17,19,-7, 0),
     (44, 42,.80,19,13, 1,-9), (59,  8,.74,15,25, 0, 7), (34,-18,.48,18,12,-1, 1)],
    [(22, -1,1.0,13,14,-4, 3), (23, 13,.76,12,11,-4,-2), (13,-10,.65,10,12,-3, 0),
     (30, -9,.84,12,12,-1, 4), (10,  6,.55, 8,10, 2, 2), (26,-19,.45,11, 9,-1, 4),
     (31, 11,.57,10,13,-2,-3)],
)


def rough_mass(index, rng):
    depth, width, height = DIMENSIONS[index]
    verts, faces = [], []
    spall_rng = random.Random(SEEDS[index]+721)

    def append(v,f):
        offset = len(verts)
        verts.extend(v)
        faces.extend([[a+offset for a in face] for face in f])

    def add(*solid,spall=False):
        v, f = prism(rng, *solid)
        append(v,f)
        if not spall:
            return
        # A small number of original shells survive exfoliation. Anchor each
        # flake on a real joint facet, with its long axis oblique to the bedding.
        candidates = []
        for face in f:
            poly = v[face]
            center = poly.mean(axis=0)
            area = np.cross(poly-center,np.roll(poly,-1,axis=0)-center).sum(axis=0)
            normal = unit(area)
            if abs(normal[2])<.77 and np.linalg.norm(area)>40:
                candidates.append((np.linalg.norm(area)*spall_rng.uniform(.5,1.5),poly,normal))
        candidates.sort(key=lambda item:-item[0])
        for _,poly,normal in candidates[:spall_rng.choice((2,3,4))]:
            center = poly.mean(axis=0)*.79+spall_rng.choice(list(poly))*.21
            up = unit(np.array((0,0,1))-normal*normal[2])
            across = np.cross(normal,up)
            angle = spall_rng.uniform(-.67,.49)
            u = across*math.cos(angle)-up*math.sin(angle)
            zaxis = up*math.cos(angle)+across*math.sin(angle)
            local = poly-center
            wide = min(16,np.ptp(local@u)*spall_rng.uniform(.35,.78))
            tall = min(33,np.ptp(local@zaxis)*spall_rng.uniform(.54,1.14))
            thick = spall_rng.uniform(1.7,4.3) * (1 if index<2 else .70)
            flake, shell = prism(spall_rng,(0,0,0),(wide*.5,thick),tall,spall_rng.uniform(-.4,.4),
                                  (spall_rng.uniform(-.21,.18),spall_rng.uniform(-.08,.07)),(.48,-.36))
            append(flake@np.stack((u,normal,zaxis))+center-normal*.50,shell)

    for j, (x,y,peak,rx,ry,dx,dy) in enumerate(SPINES[index]):
        zmax = height*peak
        count = max(3, round(zmax/rng.uniform(34, 54)))
        cuts = [-17, *[zmax*(k+rng.uniform(-.21,.21))/count for k in range(1,count)], zmax]
        bearing = rng.uniform(-.7, .7)
        phase = rng.uniform(-math.pi, math.pi)
        for k, (lo,hi) in enumerate(zip(cuts, cuts[1:])):
            t = max(0, (hi+lo)/2/zmax)
            foot = math.exp(-max(lo,0)/16)
            nose = 0
            if index == 1 and j in (3,4):
                nose = (13 if j==4 else 6)*smooth(.24,.57,t)*(1-.30*smooth(.81,1,t))
            cx = x + dx*t - nose + 3.8*math.sin(t*5+phase)
            cy = y + dy*t + 4.1*math.sin(t*4+phase)
            size = 1.08-.19*t + rng.uniform(-.05,.07)
            bed = (.12*math.cos(phase), (.23 if index!=1 else -.26)+rng.uniform(-.04,.04))
            if k==len(cuts)-2:
                bed = (.48*math.sin(phase+.4),.52*math.cos(phase))
            add((cx,cy,(hi+lo)/2), (rx*(size+.17*foot),ry*(size+.12*foot)),
                hi-lo+rng.uniform(2,5), bearing+rng.uniform(-.15,.15),
                (dx/zmax+.17*math.sin(phase+k),dy/zmax+.18*math.cos(phase+k)), bed,spall=True)

    # A buried talus fan with a few partially embedded, freshly detached scree blocks.
    for j in range(12 if index<2 else 16):
        if index<2:
            y = (j/11-.5)*width*.94
            x = 6+.11*abs(y)+5*math.sin(j*.94)
        else:
            a = j/16*math.tau
            x, y = 22+16*math.cos(a), 20*math.sin(a)
        rad = rng.uniform(5,11) * (1 if index<2 else .73)
        add((x,y,rng.uniform(0,5)), (rad*1.14,rad*rng.uniform(.8,1.32)),
            rng.uniform(16,36), rng.random()*2, (.33,.12), (.45,-.27))
        for k in range(3):
            size = rad*spall_rng.uniform(.26,.55)
            if index<2:
                out = np.array((-1.,spall_rng.uniform(-.45,.45)))
            else:
                out = unit(np.array((x-22,y)))
            a,b = np.array((x,y))+out*spall_rng.uniform(5.1,10.6)
            add((a,b,spall_rng.uniform(-3,3)),(size,size*spall_rng.uniform(.70,1.4)),
                size*spall_rng.uniform(1.7,3.0),spall_rng.uniform(-1,1),(.23,.04),(.43,-.13))
    return make_mesh("Interlocking joint blocks", verts, faces)


def remesh(obj, size):
    active(obj)
    obj.data.remesh_voxel_size = size
    obj.data.remesh_voxel_adaptivity = 0
    bpy.ops.object.voxel_remesh()


def fault_cuts(obj, index, voxel):
    import openvdb
    # Boolean difference on Blender's OpenVDB distance field, so a thin
    # splinter meeting a joint at a tangent cannot invert an entire shell.
    mesh = obj.data
    mesh.calc_loop_triangles()
    tri = np.empty(len(mesh.loop_triangles)*3,np.int32)
    mesh.loop_triangles.foreach_get("vertices",tri)
    transform = openvdb.createLinearTransform(voxelSize=voxel)
    grid = openvdb.FloatGrid.createLevelSetFromPolygons(points(mesh),tri.reshape(-1,3).astype(np.uint32),
                                                        transform=transform)
    low,high = np.array(grid.evalActiveVoxelBoundingBox())
    field = np.empty(high-low+1,np.float32)
    grid.copyToArray(field,ijk=tuple(low.tolist()))
    x, along, elevation = np.ogrid[low[0]:high[0]+1,low[1]:high[1]+1,low[2]:high[2]+1]
    x,along,elevation = (a.astype(np.float32)*voxel for a in (x,along,elevation))
    # The mouth opens into the valley (-X); converging planes leave a narrow
    # chimney at the back. Pitch and strike differ for every cut.
    faults = (
        [(-6,28,30,210,.033), (18,29,95,247,-.040), (-31,26,2,111,.052)],
        [(-18,32,48,241,.042), (15,39,66,249,-.052), (38,38,11,160,-.034)],
        [(-4,18,17,125,.035), (12,23,38,115,-.062)],
    )[index]
    for y,tip,lo,hi,drift in faults:
        zmid = (lo+hi)/2
        # Side normals include Z, giving the fault a genuine inclined strike.
        throat = 1.0
        slope = .25 if index<2 else .28
        planes = [(-1,0,0,65),(1,0,.045,tip), (slope,1,-drift,tip*slope+throat),
                  (slope,-1,drift,tip*slope+throat),
                  (.86,-.23,1,hi-zmid+.72*tip),(.48,.21,-1,zmid-lo+.32*tip),
                  (.76,.24,.12,.89*tip+3),(.78,-.26,-.09,.93*tip+4)]
        distance = np.full(field.shape,-1e4,np.float32)
        for a,b,c,d in planes:
            side = (a*x+b*(along-y)+c*(elevation-zmid)-d)/math.sqrt(a*a+b*b+c*c)
            np.maximum(distance,side,out=distance)
        np.maximum(field,-distance,out=field)
    np.maximum(field,-10-elevation,out=field)
    result = openvdb.FloatGrid(3*voxel)
    result.transform = transform
    result.copyFromArray(np.clip(field,-3*voxel,3*voxel),ijk=tuple(low.tolist()))
    v,t,q = result.convertToPolygons(isovalue=0)
    replacement = make_mesh("Carved escarpment",v.tolist(),t.tolist()+q.tolist())
    remove(obj)
    return replacement


def tri_count(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


def decimate(obj, target):
    count = tri_count(obj)
    if count>target:
        apply(obj, 'DECIMATE', decimate_type='COLLAPSE', ratio=target/count)
    apply(obj, 'TRIANGULATE', quad_method='BEAUTY', ngon_method='BEAUTY')


def rock_field(p):
    """A skewed 3D joint network. The distance to the F1/F2 bisector puts a
    narrow chipped lip across a broad fracture plane, with no periodic bands."""
    x,y,z = p.T
    q = np.stack((.121*x+.025*z,.163*y+.049*z,.072*z-.025*x+.022*y),axis=1)
    q += .13*np.sin(q[:,[2,0,1]]*1.17)
    cell = np.floor(q).astype(np.int32)
    f1 = np.full(len(q),1e5)
    f2 = f1.copy()
    tone = np.zeros_like(f1)
    for i in (-1,0,1):
        for j in (-1,0,1):
            for k in (-1,0,1):
                c = cell+(i,j,k)
                key = c[:,0]*73.163+c[:,1]*29.327+c[:,2]*57.731
                rnd = np.sin(key[:,None]*np.array((1.07,1.63,.77))+(13.7,39.1,73))*24732.123
                delta = c+.13+.74*(rnd-np.floor(rnd))-q
                dist = np.einsum("ij,ij->i",delta,delta)
                closer = dist<f1
                f2 = np.where(closer,f1,np.minimum(f2,dist))
                f1 = np.minimum(f1,dist)
                tone = np.where(closer,rnd[:,0]%1,tone)
    return np.sqrt(f2)-np.sqrt(f1),tone


def relief(p):
    x,y,z = p.T
    joint,tone = rock_field(p)
    fold = .46*np.sin(.077*y+.029*z)+.37*np.sin(.107*x-.046*z)
    bed = .088*z-.032*y+.029*x+.46*fold+.16*np.sin(.055*z)
    exposure = smooth(.17,.88,np.sin(.082*y+.047*z)+.65*np.sin(.117*x-.034*z))
    fissure = (1-smooth(.015,.24,abs(np.sin(np.pi*bed))))*exposure
    damage = .18+.82*smooth(-.35,.80,np.sin(.076*y-.053*z)+.65*np.sin(.083*x+.028*z))
    breach = (1-smooth(.015,.18,joint))*(.28+.72*tone)*damage
    return .30*(tone-.5)*damage-.49*breach-.27*fissure+.12*fold, np.maximum(fissure*.65,breach)


def geometry(index, rng):
    obj = rough_mass(index,rng)
    voxel = (.72,.74,.43)[index]
    remesh(obj, voxel*1.4)
    obj = fault_cuts(obj,index,voxel)
    apply(obj, 'SMOOTH', factor=.66, iterations=2)
    # Preserve the surveyed crown and skirt through both LOD and bake.
    depth,width,height = DIMENSIONS[index]
    p = points(obj.data)
    p = (p-p.min(axis=0))/np.ptp(p,axis=0)*(depth,width,height+15)+(0,-width/2,-15)
    set_points(obj.data,p)
    high = obj.copy()
    high.data = obj.data.copy()
    bpy.context.collection.objects.link(high)
    high.name = "Weathered source"
    normal = points(high.data,"normal")
    offset,_ = relief(p)
    set_points(high.data, p+normal*offset[:,None])
    decimate(high, (129000,137000,105000)[index])

    apply(obj, 'DECIMATE', decimate_type='DISSOLVE', angle_limit=math.radians(.45))
    decimate(obj, (15300,16500,13200)[index])
    apply(obj,'BEVEL',width=(.28,.32,.20)[index],segments=2,limit_method='ANGLE',
          angle_limit=math.radians(31),affect='EDGES',use_clamp_overlap=True)
    # Weld coincident bevel endpoints before computing tangents or unwrapping.
    apply(obj,'WELD',merge_threshold=.008)
    decimate(obj, (17100,18800,14900)[index])
    for item in (obj, high):
        item.data.materials.clear()
        item.data.polygons.foreach_set("use_smooth", np.ones(len(item.data.polygons),np.bool_))
        item.data.set_sharp_from_angle(angle=math.radians(44))
        item.data.update()
    obj.name = NAMES[index]
    return obj, high


def access_and_bend(obj, radius):
    """Cosine-weighted hemisphere visibility and signed discrete mean curvature."""
    mesh = obj.data
    p, n = points(mesh), unit(points(mesh,"normal"))
    edge = np.empty(len(mesh.edges)*2, np.int32)
    mesh.edges.foreach_get("vertices",edge)
    a,b = edge.reshape(-1,2).T
    direction = unit(p[b]-p[a])
    sums = np.zeros(len(p))
    np.add.at(sums,a,-np.einsum("ij,ij->i",direction,n[a]))
    np.add.at(sums,b, np.einsum("ij,ij->i",direction,n[b]))
    bend = np.clip(.5+2.8*sums/np.maximum(np.bincount(edge,minlength=len(p)),1),0,1)
    tree = BVHTree.FromObject(obj,bpy.context.evaluated_depsgraph_get())
    count = 36
    phi = np.arange(count)*math.pi*(3-math.sqrt(5))
    r = np.sqrt((np.arange(count)+.5)/count)
    local = np.stack((r*np.cos(phi), r*np.sin(phi), np.sqrt(1-r*r)),axis=1)
    # Generate a local orthonormal frame without a pole near the vertical axis.
    tx = unit(np.cross(n, np.where(abs(n[:,2:3])<.87,(0,0,1),(0,1,0))))
    ty = np.cross(n,tx)
    origins = [Vector(q) for q in (p+n*.10)]
    ao = np.ones(len(p))
    for dx,dy,dz in local:
        directions = dx*tx + dy*ty + dz*n
        for idx, (origin, ray) in enumerate(zip(origins, directions)):
            hit = tree.ray_cast(origin,Vector(ray),radius)[3]
            if hit is not None:
                ao[idx] -= (1-(hit/radius)**2)/count
    return np.stack((np.clip(ao,0,1),bend,smooth(.45,.86,n[:,2])),axis=1)


def color_attr(mesh, name, rgb):
    attr = mesh.color_attributes.new(name, 'FLOAT_COLOR','POINT')
    data = np.ones((len(rgb),4),np.float32)
    data[:,:3] = rgb
    attr.data.foreach_set("color",data.ravel())
    mesh.color_attributes.active_color = attr
    return attr


def linear(hex_color):
    rgb = np.array([int(hex_color[k:k+2],16)/255 for k in (0,2,4)])
    return np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)


def blend(a,b,t):
    return a+(b-a)*np.asarray(t)[:,None]


def pigment(high, masks):
    p,n = points(high.data),unit(points(high.data,"normal"))
    x,y,z = p.T
    ao,ridge,ledge = masks.T
    _,crack = relief(p)
    drift = .50*np.sin(.127*x-.086*y+.049*z)+.30*np.sin(.18*y+.077*z)+.20*np.sin(.24*x+.13*z)
    # Prefer a family of valley-facing strike planes. The secondary lobe keeps
    # a detached buttress legible from behind when rotated around a wall end.
    facing = np.maximum(n@unit(np.array([-.37,-.89,.24])),
                        n@unit(np.array([.79,.50,.23]))*.84)
    exposure = facing + 1.12*(ao-.94)+.32*(ridge-.50)+.16*drift
    cobalt = smooth(.535,.74,exposure)
    shade = blend(linear("0E1A0A"),linear("1B2D13"),np.clip(.19+.64*ao+.16*drift,0,1))
    slate = blend(linear("26348A"),linear("3A4EC2"),smooth(.42,1.08,exposure))
    c = blend(shade,slate,cobalt)
    c = blend(c,linear("4A5EE0"),smooth(.57,.89,ridge)*cobalt*.83)
    lichen = ledge*smooth(-.30,.68,drift+.64*(1-ao))*smooth(.88,.45,ridge)
    c = blend(c,linear("1F3811"),lichen*.92)
    c *= (1-.32*crack)[:,None]
    color_attr(high.data, "Fracture pigment", c)


def surface(obj):
    mat = bpy.data.materials.new("Weathered pigment")
    obj.data.materials.append(mat)
    mat.use_nodes = True
    nt = mat.node_tree
    vertex = nt.nodes.new("ShaderNodeVertexColor")
    vertex.layer_name = "Fracture pigment"
    nodes,link = nt.nodes,nt.links.new
    def number(op,a,b):
        node = nodes.new("ShaderNodeMath")
        node.operation = op
        for value,socket in zip((a,b),node.inputs):
            if isinstance(value,bpy.types.NodeSocket):
                link(value,socket)
            else:
                socket.default_value = value
        return node.outputs[0]

    def noise(pos,scale,detail):
        node = nodes.new("ShaderNodeTexNoise")
        link(pos,node.inputs['Vector'])
        node.inputs['Scale'].default_value = scale
        node.inputs['Detail'].default_value = detail
        return node

    pos = nodes.new("ShaderNodeNewGeometry").outputs['Position']
    warp = noise(pos,.17,2)
    distort = nodes.new("ShaderNodeVectorMath")
    distort.operation = 'SCALE'
    link(warp.outputs["Color"],distort.inputs[0])
    distort.inputs['Scale'].default_value = 1.65
    warped = nodes.new("ShaderNodeVectorMath")
    warped.operation = 'ADD'
    link(pos,warped.inputs[0])
    link(distort.outputs[0],warped.inputs[1])
    grain_coords = nodes.new("ShaderNodeVectorMath")
    grain_coords.operation = 'MULTIPLY'
    link(warped.outputs[0],grain_coords.inputs[0])
    grain_coords.inputs[1].default_value = (.49,.57,.26)
    cell = nodes.new("ShaderNodeTexVoronoi")
    cell.feature = 'DISTANCE_TO_EDGE'
    cell.inputs['Scale'].default_value = 1
    link(grain_coords.outputs[0],cell.inputs['Vector'])
    lip = number('MINIMUM',number('MULTIPLY',cell.outputs['Distance'],14),1)
    scattered = noise(pos,.59,2.7).outputs['Fac']
    worn = number('MAXIMUM',0,number('MULTIPLY',number('SUBTRACT',warp.outputs['Fac'],.32),2.0))
    crack = number('MULTIPLY',number('SUBTRACT',1,lip),worn)
    # Sparse chlorite in chips and fine-grained slate across the intact planes.
    tint = nodes.new("ShaderNodeMixRGB")
    link(number('MULTIPLY',crack,.60),tint.inputs[0])
    link(vertex.outputs["Color"],tint.inputs[1])
    tint.inputs[2].default_value = (*linear("101C11"),1)
    value = number('ADD',.72,number('MULTIPLY',scattered,.52))
    finish = nodes.new("ShaderNodeVectorMath")
    finish.operation = 'SCALE'
    link(tint.outputs[0],finish.inputs[0])
    link(value,finish.inputs['Scale'])
    p = nodes.get("Principled BSDF")
    link(finish.outputs[0],p.inputs['Emission Color'])
    p.inputs['Emission Strength'].default_value = 1
    p.inputs['Roughness'].default_value = .9
    height = number('SUBTRACT',number('MULTIPLY',scattered,.38),crack)
    bump = nodes.new("ShaderNodeBump")
    link(height,bump.inputs['Height'])
    bump.inputs['Distance'].default_value = .24
    bump.inputs['Strength'].default_value = .82
    link(bump.outputs['Normal'],p.inputs['Normal'])


def uv_array(mesh):
    uv = np.empty(len(mesh.loops)*2, np.float32)
    mesh.uv_layers.active.uv.foreach_get("vector",uv)
    return uv.reshape(-1,3,2)


def overlap_indices(uv):
    """Exact interior intersection using separating axes; allow shared chart edges."""
    uv = uv.astype(np.float64)
    lo, hi = uv.min(axis=1),uv.max(axis=1)
    cells = {}
    pairs = []
    for i,(a,b) in enumerate(zip(np.floor(lo*64).astype(int),np.floor(hi*64).astype(int))):
        near = set()
        for u in range(a[0],b[0]+1):
            for v in range(a[1],b[1]+1):
                cell = cells.setdefault((u,v),[])
                near.update(cell)
                cell.append(i)
        if near:
            js = np.fromiter(near,dtype=np.int32,count=len(near))
            hit = (hi[js]>lo[i]+1e-9).all(axis=1) & (hi[i]>lo[js]+1e-9).all(axis=1)
            pairs.extend((i,j) for j in js[hit])
    bad = set()
    for start in range(0,len(pairs),12288):
        a,b = np.array(pairs[start:start+12288]).T
        tri,other = uv[a],uv[b]
        edges = np.concatenate((np.roll(tri,-1,axis=1)-tri,np.roll(other,-1,axis=1)-other),axis=1)
        axes = unit(edges[:,:,::-1]*(-1,1))
        s = np.einsum("nki,nji->nkj",axes,tri)
        t = np.einsum("nki,nji->nkj",axes,other)
        inside = np.all(np.minimum(s.max(axis=2),t.max(axis=2))-np.maximum(s.min(axis=2),t.min(axis=2))>1e-7,axis=1)
        bad.update(a[inside].tolist())
        bad.update(b[inside].tolist())
    return bad


def unwrap(obj):
    sys.path.insert(0,str(WORK/"uvpack"))
    import xatlas
    active(obj)
    mesh = obj.data
    triangles = np.empty(len(mesh.loops),np.int32)
    mesh.loops.foreach_get("vertex_index",triangles)
    triangles = triangles.reshape(-1,3).astype(np.uint32)
    atlas = xatlas.Atlas()
    atlas.add_mesh(points(mesh),triangles)
    pack = xatlas.PackOptions()
    pack.resolution = MAP_SIZE
    pack.padding = 5
    options = xatlas.ChartOptions()
    options.max_iterations = 3
    atlas.generate(options,pack)
    remap,indices,coords = atlas[0]
    assert np.array_equal(remap[indices],triangles), "Atlas changed triangle corner order"
    uv_layer = mesh.uv_layers.new(name="Fracture atlas")
    uv_layer.uv.foreach_set("vector",coords[indices].astype(np.float32).ravel())
    # A very thin spall triangle can still fold in float32. Isolate just the
    # offending faces with their own five-texel gutters.
    uv = uv_array(mesh)
    flipped = uv.copy()
    flipped[:,:,1] = 1-flipped[:,:,1]
    bad = overlap_indices(uv) | overlap_indices(flipped)
    ab,ac = uv[:,1]-uv[:,0],uv[:,2]-uv[:,0]
    longest = np.linalg.norm(np.roll(uv,-1,axis=1)-uv,axis=2).max(axis=1)
    altitude = abs(ab[:,0]*ac[:,1]-ab[:,1]*ac[:,0])/np.maximum(longest,1e-12)
    flat = altitude*MAP_SIZE<.025
    bad.update(np.flatnonzero(flat).tolist())
    original = uv.copy()
    for _ in range(4):
        if not bad:
            break
        islands = []
        for i in sorted(bad):
            face = mesh.polygons[i]
            p = np.array([mesh.vertices[j].co[:] for j in face.vertices])
            start = np.argmax(np.linalg.norm(np.roll(p,-1,axis=0)-p,axis=1))
            p = np.roll(p,-start,axis=0)
            u = unit(p[1]-p[0])
            v = np.cross(unit(np.cross(u,p[2]-p[0])),u)
            q = (p-p[0])@np.stack((u,v),axis=1)*.0028
            q[1,0] = max(q[1,0],.55/MAP_SIZE)
            q[2,1] = max(q[2,1],.55/MAP_SIZE)
            q -= q.min(axis=0)
            islands.append((i,np.roll(q,start,axis=0)))
        islands.sort(key=lambda item: -item[1][:,1].max())
        pad = 5/MAP_SIZE
        x,y,row = pad,pad,0
        placed = []
        for i,q in islands:
            w,h = q.max(axis=0)
            if x+w+pad>1:
                x,y,row = pad,y+row+2*pad,0
            placed.append((i,q+(x,y)))
            row = max(row,h)
            x += w+2*pad
        strip = y+row+pad
        assert strip<.55, "Excessive UV fragmentation"
        uv = original*(1-strip)
        uv[:,:,1] += strip
        for i,q in placed:
            uv[i] = q
        mesh.uv_layers.active.uv.foreach_set("vector",uv.ravel())
        exported = uv.copy()
        exported[:,:,1] = 1-exported[:,:,1]
        residual = overlap_indices(uv) | overlap_indices(exported)
        if not residual:
            break
        bad.update(residual)
    assert not overlap_indices(uv_array(mesh)), "Folded UV chart after repack"


def cycles():
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'OPTIX'
    prefs.refresh_devices()
    devices = []
    for device in prefs.devices:
        device.use = device.type=='OPTIX'
        if device.use:
            devices.append(device.name)
    assert devices, "This build requires an OptiX GPU"
    scene.cycles.device = 'GPU'
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 3
    scene.view_settings.view_transform = 'Standard'
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.resolution_percentage = 100
    return devices


def bake(low,high):
    active(low)
    high.select_set(True)
    material = bpy.data.materials.new("Cliff_Basalt")
    material.use_nodes = True
    low.data.materials.append(material)
    nt = material.node_tree
    p = nt.nodes.get("Principled BSDF")
    p.inputs["Roughness"].default_value = .88
    p.inputs["IOR"].default_value = 1.38
    p.inputs["Specular IOR Level"].default_value = .14
    material.use_backface_culling = True
    maps = {}
    for kind in ("EMIT","NORMAL"):
        name = low.name+("_pigment_cavity" if kind=="EMIT" else "_tangent")
        image = bpy.data.images.new(name, MAP_SIZE,MAP_SIZE,alpha=False,is_data=kind=="NORMAL")
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        nt.nodes.active = tex
        bpy.ops.object.bake(type=kind,use_selected_to_active=True,cage_extrusion=.93,
                            max_ray_distance=2.1,margin=4,margin_type='EXTEND',
                            normal_space='TANGENT',use_clear=True)
        image.pack()
        maps[kind] = tex
    pigment_map = maps["EMIT"].outputs['Color']
    nt.links.new(pigment_map,p.inputs['Base Color'])
    # glTF always multiplies baseColor by COLOR_0. Preserve blue on a vertical
    # face with zero blue moss mask via a modest baked skylight contribution.
    nt.links.new(pigment_map,p.inputs['Emission Color'])
    p.inputs['Emission Strength'].default_value = .67
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(maps["NORMAL"].outputs['Color'],nm.inputs['Color'])
    nt.links.new(nm.outputs['Normal'],p.inputs['Normal'])


def progress(message):
    print("CLIFF | "+message, flush=True)


def build(index):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    devices = cycles()
    name = NAMES[index]
    progress(name+" | intersecting geological planes")
    low, high = geometry(index,random.Random(SEEDS[index]))
    progress(f"{name} | {tri_count(low)} low / {tri_count(high)} source triangles")
    assert 12000<=tri_count(low)<=22000 and 80000<=tri_count(high)<=150000
    # Restore the pivot-relative envelope after decimation and beveling.
    p = points(low.data)
    depth,width,height = DIMENSIONS[index]
    s = np.array((depth,width,height+15))/np.ptp(p,axis=0)
    delta = np.array((0,-width/2,-15))-p.min(axis=0)*s
    for item in (high,low):
        set_points(item.data,points(item.data)*s+delta)
    progress(name+" | UV charts")
    unwrap(low)
    color_attr(low.data,"Rock masks",access_and_bend(low,depth*.48))
    progress(name+" | sampling high-poly cavities")
    pigment(high,access_and_bend(high,depth*.48))
    surface(high)
    progress(name+" | selected-to-active OptiX bakes")
    bake(low,high)
    active(low)
    with tempfile.TemporaryDirectory(dir=MODELS,prefix=".cliff-build-") as staging:
        output = Path(staging)/(name+".glb")
        bpy.ops.export_scene.gltf(filepath=str(output),export_format='GLB',
            use_selection=True,export_yup=True,export_texcoords=True,export_normals=True,
            export_tangents=True,export_vertex_color='ACTIVE',export_animations=False,
            export_cameras=False,export_lights=False,export_image_format='AUTO')
        finalize_streams(output)
        output.replace(MODELS/output.name)
    source = dict(source_triangles=tri_count(high),major_interlocking_columns=len(SPINES[index]),
                  cut_fault_chimneys=(3,3,2)[index],bake_device=devices)
    (WORK/(name+".json")).write_text(json.dumps(source))
    progress(name+" | exported")


def read_glb(path):
    payload = path.read_bytes()
    size = struct.unpack_from('<I',payload,12)[0]
    doc = json.loads(payload[20:20+size])
    return doc,memoryview(payload)[28+size:],len(payload)


def accessor(doc,buffer,idx):
    a = doc["accessors"][idx]
    bv = doc["bufferViews"][a["bufferView"]]
    dtype = np.dtype({5121:"u1",5123:"<u2",5125:"<u4",5126:"<f4"}[a["componentType"]])
    dim = {"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4}[a["type"]]
    array = np.ndarray((a["count"],dim),dtype=dtype,buffer=buffer,
        offset=bv.get("byteOffset",0)+a.get("byteOffset",0),
        strides=(bv.get("byteStride",dim*dtype.itemsize),dtype.itemsize))
    return array.astype(np.float64)/np.iinfo(dtype).max if a.get("normalized") else array


def finalize_streams(path):
    """Use RGB for the three semantic channels and provide a stable tangent at
    rare bevel corners where MikkTSpace returned zero on a sub-texel sliver."""
    doc,raw,_ = read_glb(path)
    buf = bytearray(raw)
    prim, = doc['meshes'][0]['primitives']
    attrs = prim['attributes']
    ids = accessor(doc,buf,prim['indices']).reshape(-1,3)
    uv = accessor(doc,buf,attrs['TEXCOORD_0'])
    assert not overlap_indices(uv[ids]), "Folded UV chart in serialized GLB"
    color = doc['accessors'][attrs['COLOR_0']]
    if color['type']=='VEC4':
        old = accessor(doc,buf,attrs['COLOR_0'])
        assert np.allclose(old[:,3],1)
        channels = {5121:1,5123:2,5126:4}[color['componentType']]
        doc['bufferViews'][color['bufferView']].setdefault('byteStride',4*channels)
        color['type'] = 'VEC3'
        for key in ('min','max'):
            if key in color:
                color[key] = color[key][:3]
    tangent = accessor(doc,buf,attrs['TANGENT'])
    invalid = np.flatnonzero(np.linalg.norm(tangent[:,:3],axis=1)<.9)
    if len(invalid):
        p = accessor(doc,buf,attrs['POSITION']).astype(float)
        uv = accessor(doc,buf,attrs['TEXCOORD_0']).astype(float)
        n = accessor(doc,buf,attrs['NORMAL'])
        for vertex in invalid:
            face = ids[np.any(ids==vertex,axis=1)]
            ab,ac = p[face[:,1]]-p[face[:,0]], p[face[:,2]]-p[face[:,0]]
            s,t = uv[face[:,1]]-uv[face[:,0]], uv[face[:,2]]-uv[face[:,0]]
            det = s[:,0]*t[:,1]-t[:,0]*s[:,1]
            u = (ab*t[:,1,None]-ac*s[:,1,None])*np.sign(det)[:,None]
            projected = u-(u@n[vertex])[:,None]*n[vertex]
            best = projected[np.argmax(np.linalg.norm(projected,axis=1))]
            if np.linalg.norm(best)<1e-12:
                edge = ab[np.argmax(np.linalg.norm(ab,axis=1))]
                best = edge-n[vertex]*np.dot(edge,n[vertex])
            tangent[vertex,:3] = unit(best)
    assert np.allclose(np.linalg.norm(tangent[:,:3],axis=1),1,atol=.0005)
    encoded = json.dumps(doc,separators=(',',':')).encode()
    encoded += b' '*(-len(encoded)%4)
    header = struct.pack('<4sIII4s',b'glTF',2,28+len(encoded)+len(buf),len(encoded),b'JSON')
    path.write_bytes(header+encoded+struct.pack('<I4s',len(buf),b'BIN\0')+buf)


def import_rock(index):
    bpy.ops.import_scene.gltf(filepath=str(MODELS/(NAMES[index]+".glb")))
    return next(o for o in bpy.context.selected_objects if o.type=='MESH')


def sampled_recesses(obj,index):
    """Profile X-depth from the valley. Both sides of a cleft must stand proud
    of its floor. Exclude contours at the outer silhouette or buried skirt."""
    depth,width,height = DIMENSIONS[index]
    tree = BVHTree.FromObject(obj,bpy.context.evaluated_depsgraph_get())
    coords = np.arange(-width*.46,width*.46,1.)
    reach = round(width*.14)
    candidates = []
    for z in np.arange(22,height*.91,5):
        hits = [tree.ray_cast(Vector((-5,y,z)),Vector((1,0,0)),depth+10)[0] for y in coords]
        x = np.array([np.nan if point is None else point.x for point in hits])
        for i in range(reach,len(x)-reach):
            window = x[i-reach:i+reach+1]
            if np.isfinite(window).all():
                recess = x[i]-max(window[:reach].min(),window[reach+1:].min())
                if recess>5:
                    candidates.append((recess,coords[i],z))
    selected = []
    for recess,y,z in sorted(candidates,reverse=True):
        if all(abs(y-other[1])>.17*width for other in selected):
            selected.append((recess,y,z))
            if len(selected)==(3,3,2)[index]:
                break
    return [{"depth_behind_both_rims_m":round(float(r),2),"height_m":float(z),
             "along_wall_Z_m":round(float(-y),2)} for r,y,z in selected]


def verify(index,obj):
    name = NAMES[index]
    doc,data,size = read_glb(MODELS/(name+".glb"))
    assert len(doc["meshes"])==len(doc["nodes"])==len(doc["materials"])==1
    assert not any(k in doc["nodes"][0] for k in ("translation","rotation","scale","matrix"))
    prim, = doc["meshes"][0]["primitives"]
    attr = {k:accessor(doc,data,i) for k,i in prim["attributes"].items()}
    p = attr["POSITION"]
    ids = accessor(doc,data,prim["indices"]).reshape(-1,3)
    rgb = attr["COLOR_0"][:,:3]
    assert tri_count(obj)==len(ids) and 12000<=len(ids)<=22000
    assert attr["COLOR_0"].shape[1]==3
    assert np.allclose(np.linalg.norm(attr["TANGENT"][:,:3],axis=1),1,atol=.0005)
    assert np.all(np.isfinite(p))
    tri = p[ids]
    assert np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1).min()>1e-8
    assert np.all(np.ptp(rgb,axis=0)>.28) and 0<=rgb.min()<=rgb.max()<=1
    uv = attr["TEXCOORD_0"][ids]
    assert uv.min()>=-1e-6 and uv.max()<=1+1e-6
    assert not overlap_indices(uv)
    e1,e2 = uv[:,1]-uv[:,0],uv[:,2]-uv[:,0]
    uv_coverage = .5*np.abs(e1[:,0]*e2[:,1]-e1[:,1]*e2[:,0]).sum()
    d,w,h = DIMENSIONS[index]
    bounds = np.stack((p.min(axis=0),p.max(axis=0)))
    assert np.allclose(bounds,((0,-15,-w/2),(d,h,w/2)),atol=.0002)
    m = doc["materials"][0]
    assert m["name"]=="Cliff_Basalt"
    image_refs = {"albedo_cavity":m["pbrMetallicRoughness"]["baseColorTexture"]["index"],
                  "tangent_normal":m["normalTexture"]["index"]}
    maps = {}
    for label,tex in image_refs.items():
        img = doc["images"][doc["textures"][tex]["source"]]
        assert img["mimeType"]=="image/png"
        view = doc["bufferViews"][img["bufferView"]]
        raw = data[view["byteOffset"]:view["byteOffset"]+view["byteLength"]]
        wh = struct.unpack_from(">II",raw,16)
        assert wh==(MAP_SIZE,MAP_SIZE) and len(raw)>20000
        maps[label] = {"resolution_px":wh,"embedded_png_bytes":len(raw)}
    source_file = WORK/(name+".json")
    if source_file.exists():
        source = json.loads(source_file.read_text())
    else:
        source = json.loads((HERE/"stats.json").read_text())["assets"][name]["sculpt"]
    assert 80000<=source["source_triangles"]<=150000
    return dict(sculpt=source, triangles=len(ids), vertices=len(p), bounds_y_up_m={
        "min":bounds[0].round(4).tolist(),"max":bounds[1].round(4).tolist(),
        "size":np.ptp(bounds,axis=0).round(4).tolist()}, pivot_y_up_m=[0,0,0],
        material=m["name"],maps=maps,
        color_0_linear_ranges={label:[round(float(x.min()),5),round(float(x.max()),5)]
                               for label,x in zip(("r_ambient_occlusion","g_signed_curvature","b_upward_ledge"),rgb.T)},
        uv_triangle_coverage_percent=round(float(uv_coverage)*100,2),
        overlapping_uv_triangles=0, sampled_valley_face_recesses=sampled_recesses(obj,index),bytes=size)


def world(fill,background):
    w = bpy.data.worlds.new("Open sky")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    diffuse = nt.nodes.get("Background")
    diffuse.inputs[0].default_value = (*fill,1)
    backdrop = nt.nodes.new("ShaderNodeBackground")
    backdrop.inputs[0].default_value = (*background,1)
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(nt.nodes.new("ShaderNodeLightPath").outputs["Is Camera Ray"],mix.inputs[0])
    nt.links.new(diffuse.outputs[0],mix.inputs[1])
    nt.links.new(backdrop.outputs[0],mix.inputs[2])
    nt.links.new(mix.outputs[0],nt.nodes.get("World Output").inputs[0])


def lamp(name,kind,direction,energy,color,size):
    light = bpy.data.lights.new(name,kind)
    light.energy = energy
    light.color = color
    obj = bpy.data.objects.new(name,light)
    bpy.context.collection.objects.link(obj)
    obj.rotation_euler = (-Vector(direction)).to_track_quat('-Z','Y').to_euler()
    if kind=='SUN':
        light.angle = math.radians(size)
    else:
        light.shape = 'DISK'
        light.size = size
        obj.location = Vector(direction)*260+Vector((0,0,110))
    return obj


def camera():
    cam = bpy.data.objects.new("Survey camera",bpy.data.cameras.new("Survey lens"))
    bpy.context.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    cam.data.clip_end = 5000
    return cam


def look(cam, eye, target):
    cam.location = eye
    cam.rotation_euler = (Vector(target)-Vector(eye)).to_track_quat('-Z','Y').to_euler()


def render(stem,w,h):
    scene = bpy.context.scene
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.filepath = str(WORK/(stem+".png"))
    bpy.ops.render.render(write_still=True)


def material(name,pigment,rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs['Base Color'].default_value = (*pigment,1)
    p.inputs['Roughness'].default_value = rough
    return m


def set_floor(z):
    obj = make_mesh("Studio floor",[(-1700,-1700,z),(1700,-1700,z),(1700,1700,z),(-1700,1700,z)],[(0,1,2,3)])
    obj.data.materials.append(material("Neutral cyclorama",linear("89949A"),.95))
    return obj


def studio(index):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cycles()
    obj = import_rock(index)
    measurements = verify(index,obj)
    d,w,h = DIMENSIONS[index]
    world((.26,.31,.40),linear("9DA9AC"))
    lamp("Broad open-valley key",'SUN',(-.72,-.55,.89),2.0,(.76,.83,1),15)
    lamp("Warm raking rim",'SUN',(.62,.65,1),2.8,(1,.92,.77),10)
    set_floor(-15.35)
    cam = camera()
    cam.data.type = 'ORTHO'
    ctr = Vector((d*.48,0,(h-15)*.49))
    for tag,angle,pad,width,height in [
        ("hero",(-.91,-.55,.31),1.16,620,620),
        ("front",(-1,0,.015),1.19,300,320),
        ("plan",(-.001,0,1),1.29,300,320)]:
        cam.data.ortho_scale = (max(d,w) if tag=="plan" else h+15)*pad
        look(cam,ctr+Vector(angle).normalized()*680,ctr)
        render(f"{NAMES[index]}_{tag}",width,height)
    if index in (0,1):
        # Aim at an exported joint at a measured height rather than a point inside the mesh.
        y,z = ((-24,99),(2,154))[index]
        tree = BVHTree.FromObject(obj,bpy.context.evaluated_depsgraph_get())
        target = tree.ray_cast(Vector((-60,y,z)),Vector((1,0,0)),200)[0]
        assert target is not None
        cam.data.ortho_scale = (77,60)[index]
        look(cam,target+Vector((-170,-77,36)),target)
        if index==1:
            # A neutral grazing-light proof isolates the exported normal bake.
            nt = obj.data.materials[0].node_tree
            bsdf = nt.nodes.get("Principled BSDF")
            for socket in ("Base Color","Emission Color","Emission Strength"):
                for edge in list(bsdf.inputs[socket].links):
                    nt.links.remove(edge)
            bsdf.inputs['Base Color'].default_value = (.23,.27,.27,1)
            bsdf.inputs['Emission Strength'].default_value = 0
            lamp("Raking joint study",'SUN',(-.26,.82,.43),2.5,(1,.96,.85),6)
        render(f"joint_{index}",920,365)
    return measurements


def terrain_height(x,y):
    return 4.5+.17*x-.26*y+1.9*np.sin(.036*y+.014*x)+1.4*np.sin(.066*x-.013*y)


def meadow():
    xs = np.linspace(-230,120,96)
    ys = np.linspace(-310,350,147)
    v = [(x,y,terrain_height(x,y)) for y in ys for x in xs]
    n = len(xs)
    f = [(i,i+1,i+n+1,i+n) for j in range(len(ys)-1) for k in range(n-1) for i in [j*n+k]]
    ground = make_mesh("Meadow bank",v,f)
    m = material("Alpine grass",linear("9BBA46"),1)
    ground.data.materials.append(m)
    nt = m.node_tree
    pos = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    nt.links.new(pos,noise.inputs['Vector'])
    noise.inputs['Scale'].default_value = .43
    noise.inputs['Detail'].default_value = 3
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    for stop,color,e in ((.19,"4F7623",ramp.color_ramp.elements[0]),
                         (.82,"9ABB43",ramp.color_ramp.elements[1])):
        e.position = stop
        e.color = (*linear(color),1)
    nt.links.new(noise.outputs["Fac"],ramp.inputs[0])
    nt.links.new(ramp.outputs[0],nt.nodes.get("Principled BSDF").inputs["Base Color"])
    rng = random.Random(507)
    verts,faces = [],[]
    for _ in range(27000):
        x,y = rng.uniform(-115,15),rng.uniform(-140,140)
        z = terrain_height(x,y)-.07
        tip = rng.uniform(.23,.62)
        for k in range(3):
            dx,dy = rng.uniform(-.24,.24),rng.uniform(-.24,.24)
            a,b = x+dx,y+dy
            i = len(verts)
            verts.extend(((a-.042,b,z),(a+.042,b+.026,z),(a+dx*.42+.13,b+dy*.66,z+tip)))
            faces.append((i,i+1,i+2))
    blades = make_mesh("Bent meadow blades",verts,faces)
    blades.data.materials.append(material("Grass blades",linear("99B83D"),.92))
    return [ground,blades]


def group(name,objects):
    collection = bpy.data.collections.new(name)
    for obj in objects:
        collection.objects.link(obj)
    return collection


def assembly():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cycles()
    rocks = [import_rock(i) for i in range(3)]
    for rock,loc,angle,scale in zip(rocks,[(7,40,-8),(1,-36,8),(-10,4,0)],
                                     (-5,6,-31),((1,1.14,1),(.98,1,.98),(.88,.93,.81))):
        rock.location = loc
        rock.rotation_euler.z = math.radians(angle)
        rock.scale = scale
    grass = meadow()
    world((.12,.16,.25),linear("698CDD"))
    # The game's cliff shadow exclusion only applies to the meadow. The rock
    # has its own full self-shadowing sun; the grass takes the same sun unblocked.
    rock_sun = lamp("Canonical sun on rock",'SUN',SUN,math.pi,(1,.9473,.8388),.80)
    rock_sun.light_linking.receiver_collection = group("Rock receivers",rocks)
    meadow_sun = lamp("Canonical sun on meadow",'SUN',SUN,math.pi,(1,.9473,.8388),.80)
    meadow_sun.light_linking.receiver_collection = group("Meadow receivers",grass)
    meadow_sun.light_linking.blocker_collection = group("Meadow blockers",grass)
    lamp("Open valley skylight",'AREA',(-.64,-.48,.64),72000,(.56,.67,1),215)
    cam = camera()
    cam.data.type = 'PERSP'
    cam.data.lens = 50
    cam.data.shift_x = .17
    look(cam,(-93,-139,terrain_height(-93,-139)+14),(17,-3,62))
    render("escarpment",1024,998)


def review():
    stats = {}
    for i,name in enumerate(NAMES):
        progress("Reimport and studio views | "+name)
        stats[name] = studio(i)
    assembly()
    result = {"units":"metres","axes":"Three.js / glTF +Y up, valley at -X",
              "review":{"geometry":"fresh imports of the shipping GLBs",
                        "renderer":"Cycles / OptiX","sun_toward_world_y_up":[.60,.66,.45]},
              "assets":stats}
    (HERE/"stats.json").write_text(json.dumps(result,indent=2)+"\n",encoding='utf-8')


def plates():
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    paper, ink, muted = "#EDEEE8","#202D31","#506368"
    def font(size,bold=False):
        paths = (["C:/Windows/Fonts/segoeuib.ttf","DejaVuSans-Bold.ttf"] if bold else
                 ["C:/Windows/Fonts/segoeui.ttf","DejaVuSans.ttf"])
        for path in paths:
            try:
                return ImageFont.truetype(path,size)
            except OSError:
                continue
        return ImageFont.load_default(size=size)

    def paste(sheet,path,xy,wh):
        with Image.open(path) as im:
            sheet.paste(ImageOps.fit(im.convert("RGB"),wh,method=Image.Resampling.LANCZOS),xy)

    def header(sheet,title,legend):
        d = ImageDraw.Draw(sheet)
        d.text((48,28),title,font=font(52,True),fill=ink)
        d.text((sheet.width-49,58),legend,font=font(19),fill=muted,anchor='rm')
        d.line((48,110,sheet.width-48,110),fill="#879797",width=2)
        return d

    sheet = Image.new("RGB",(1800,1046),paper)
    d = header(sheet,"Alpine escarpment","CITADEL DOWNHILL   /   ENVIRONMENT ART")
    for x,title,path in [(48,"Reference frame 01",REFERENCE),(906,"Three-piece assembly",WORK/"escarpment.png")]:
        d.text((x,133),title,font=font(27,True),fill=ink)
        if path==REFERENCE:
            with Image.open(path) as ref:
                crop = ref.convert('RGB').crop((50,0,655,590))
                sheet.paste(crop.resize((846,825),Image.Resampling.LANCZOS),(x,188))
        else:
            paste(sheet,path,(x,188),(846,825))
    sheet.save(HERE/"review_compare.png",optimize=True)

    sheet = Image.new("RGB",(1800,1512),paper)
    d = header(sheet,"Fractured alpine cliff kit","MODULAR ROCK   /   GEOMETRY STUDY")
    stats = json.loads((HERE/"stats.json").read_text())["assets"]
    for i,(name,title) in enumerate(zip(NAMES,("Sheer dihedral","Overhanging spur","Freestanding buttress"))):
        x = 48+i*574
        d.text((x,133),title,font=font(31,True),fill=ink)
        a = stats[name]
        d.text((x,183),f"{DIMENSIONS[i][2]:.0f} m crown   /   {a['triangles']:,} triangles",font=font(21),fill=muted)
        paste(sheet,WORK/(name+"_hero.png"),(x,228),(556,556))
        for j,(tag,label) in enumerate((("front","VALLEY ELEVATION"),("plan","PLAN"))):
            sx = x+j*283
            paste(sheet,WORK/(name+"_"+tag+".png"),(sx,801),(273,284))
            d.text((sx,1094),label,font=font(16,True),fill=muted)
    for i,title in enumerate(("Chipped bedding and ridge bevels","Baked normal in grazing light")):
        x = 48+i*859
        d.text((x,1152),title,font=font(27,True),fill=ink)
        paste(sheet,WORK/f"joint_{i}.png",(x,1204),(845,260))
    sheet.save(HERE/"review_kit.png",optimize=True)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("build","review","plates"))
    parser.add_argument("assets",nargs="*",choices=NAMES)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:])
    WORK.mkdir(parents=True,exist_ok=True)
    if args.stage=="build":
        for name in args.assets or NAMES:
            build(NAMES.index(name))
    elif args.stage=="review":
        review()
    else:
        plates()
