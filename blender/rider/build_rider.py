"""Build the Citadel rider. Run with Blender 5.3 -b --factory-startup --python <this file>.

Parts, from the contact patches upwards (metres, Blender +Y forward):
* 700c gumwall tyres, double-wall rims, 24 spokes, flanged hubs, rotors, cassette.
* Butted diamond frame and wishbone stays, raked blades on a 72-degree headset.
* 170 mm cranks, platforms, chain, tension pulleys, saddle, flat bar and cables.
* Blender Studio's male anatomy restyled as a youthful hero, a tailored riding
  shirt over belted, tapered trousers with turn-ups, articulated lace-up boots,
  curled hands and a strand groom: about seven thousand tapered ribbon fibres
  combed into fifty-odd guide locks over a thin, dark skull cap.
* Three collar lugs. The wind-filled cloth is a photographic stand-in in review only.

Rigid parts are batched by pivot. Both garments and the exposed figure use the
named IK nodes as a shared skin with inverse bind matrices in the riding stance.
The review stage is constructed after round-tripping the exported file.
"""
import json
import math
import os
import shutil
import struct
import subprocess
import tempfile
import sys
from pathlib import Path
from collections import defaultdict
from math import sin, cos, pi, exp, sqrt

import bpy
from mathutils import Vector, Quaternion
from mathutils.bvhtree import BVHTree
import numpy as np


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from anatomy import build_character, cycling_stance
from surface_maps import bake, optix

# Pass 10 exports beside the scripts. The orchestrator promotes it into public/.
PASS = "v10"
GLB = HERE / f"rider_bike_{PASS}.glb"
REFERENCE = Path(os.environ.get("RIDER_REFERENCE", Path(os.environ.get("IR_REFERENCE_DIR", HERE.parent / "ref")) / "crops" / "rider_f06.png"))
TAU = 2 * pi
V = Vector
X, Y, Z = V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1))
BLUE, GUM, TREAD, ALLOY, TRIM, SUIT, SKIN, HAIR, BOOT, CAP = (
    "Bike_FrameCobalt", "Bike_TireGum", "Bike_TireTread", "Bike_MetalAlloy",
    "Bike_DarkTrim", "Rider_SuitWhite", "Rider_Skin", "Rider_Hair", "Rider_Boots", "Rider_HairCap")
PALETTE = {
    BLUE: ("2957D8", .49, .25), GUM: ("C98A32", .0, .68), TREAD: ("2C2822", .0, .82),
    ALLOY: ("CAD4E3", .84, .26), TRIM: ("282D37", .32, .41),
    SUIT: ("F2F6FF", .0, .78), SKIN: ("E6B896", .0, .56),
    HAIR: ("FFFFFF", .0, .44), BOOT: ("634636", .0, .53),
    # The liner under the strands: dark chestnut, the colour the strands' roots darken toward.
    CAP: ("3A2413", .0, .62)}
WHITE = (1., 1., 1.)
BROW_PIGMENT = "A78364"
STEEL = (.58, .64, .75)
SOFT = "RiderClothingAndArms"
HEAD_PARTS = {HAIR:"Head", CAP:"Head"}
OUTSOLE_PIVOTS = {"BootL":"PedalLeft","BootR":"PedalRight"}
GARMENTS = {"tee":"Rider_TShirt", "trousers":"Rider_Trousers"}
SKINNED = {SOFT,*GARMENTS.values()}
nodes, rest, parents, materials, sockets = {}, {}, {}, {}, {}
skin_map = {}
fibre_map = defaultdict(dict)
FACE = {}


def srgb(h):
    v = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in v)


def material(name, h, metal, rough):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*srgb(h), 1)
    mat.use_nodes = True
    bs = mat.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = mat.diffuse_color
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    bs.inputs["Coat Weight"].default_value = .32 if name == BLUE else .0
    return mat


def pivot(name, xyz, parent=None):
    p = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(p)
    nodes[name], rest[name], parents[name] = p, V(xyz), parent
    if parent:
        p.parent = nodes[parent]
    p.location = rest[name] - (rest[parent] if parent else V((0, 0, 0)))
    return name


def three(p):
    return (p[0], p[2], -p[1])


def vec(values):
    return [round(float(v), 8) for v in values]


def normalized(x):
    return V(x).normalized()


def blend(a, b, t):
    return V(a).lerp(V(b), t)


def tint(c, f):
    return tuple(i * f for i in c)


class Batch:
    def __init__(self):
        self.v, self.faces, self.mats, self.col, self.weights = [], [], [], [], []
        self.uv, self.loop_uv = {}, {}
        self.uv1, self.uv2, self.tangent = {}, {}, {}
        self.warm = set()

    def vertex(self, p, color, weights):
        i = len(self.v)
        self.v.append(V(p))
        self.col.append(color)
        self.weights.append(weights)
        return i

    def face(self, pts, mat):
        self.faces.append(tuple(pts))
        self.mats.append(mat)


batches = defaultdict(Batch)


def surface(owner, mat, rings, color=WHITE, weights=None, cap=True, reverse=False,
            wrap=True, closed=False, face_material=None):
    batch = batches[owner]
    ids = []
    for j, row in enumerate(rings):
        ids.append([batch.vertex(p, color(j, i) if callable(color) else color,
                                 weights(j, i) if callable(weights) else weights)
                    for i, p in enumerate(row)])
    n = len(ids[0])
    for j in range(len(ids) if closed else len(ids) - 1):
        k = (j + 1) % len(ids)
        for i in range(n if wrap else n - 1):
            h = (i + 1) % n
            q = (ids[j][i], ids[j][h], ids[k][h], ids[k][i])
            batch.face(q[::-1] if reverse else q, face_material(j, i) if face_material else mat)
    if cap and not closed:
        batch.face(ids[0] if reverse else ids[0][::-1], mat)
        batch.face(ids[-1][::-1] if reverse else ids[-1], mat)


def loft(owner, mat, sections, n=12, axis=X, color=WHITE, weights=None):
    """Perpendicular elliptical cross sections along an arbitrary 3D centreline."""
    rings = []
    centers = [V(s[0]) for s in sections]
    for j, (_, width, depth) in enumerate(sections):
        direction = normalized(centers[min(j + 1, len(centers) - 1)] - centers[max(0, j - 1)])
        ref = axis if abs(direction.dot(axis)) < .97 else (Y if abs(direction.y) < .8 else Z)
        a = normalized(ref - direction * direction.dot(ref))
        b = direction.cross(a)
        rings.append([centers[j] + width * cos(TAU*i/n)*a + depth*sin(TAU*i/n)*b for i in range(n)])
    surface(owner, mat, rings, color, weights)


def tube(owner, mat, path, radius, n=8, axis=X, color=WHITE):
    loft(owner, mat, [(p, radius, radius) for p in path], n, axis, color)


def formed(owner, mat, a, b, sections, n=12, color=WHITE, axis=X):
    loft(owner, mat, [(blend(a, b, t), w, d) for t, w, d in sections], n, axis, color)


def rings_x(owner, mat, center, profile, n=64, color=WHITE, band=None, wave=None):
    """Closed lathed cross-section around the wheel/axle X axis."""
    x, y, z = center
    rows = []
    for j, (dx, r) in enumerate(profile):
        rows.append([(x + dx, y + (r + (wave(j,i) if wave else 0))*cos(TAU*i/n),
                      z + (r + (wave(j,i) if wave else 0))*sin(TAU*i/n)) for i in range(n)])
    surface(owner, mat, rows, color, cap=False, closed=True, face_material=band)


def capsule_x(owner, mat, center, length, radius, color=WHITE, n=16):
    x, y, z = center
    sections = [((x+length*t, y, z), radius*r, radius*r)
                for t,r in [(-.5,.78),(-.42,1),(.42,1),(.5,.78)]]
    loft(owner, mat, sections, n, Y, color)


def solve_joint(root, end, a, b, pole):
    d = V(end) - V(root)
    length = d.length
    assert abs(a-b) < length < a+b
    d.normalize()
    side = normalized(V(pole) - d*V(pole).dot(d))
    along = (a*a - b*b + length*length)/(2*length)
    return V(root) + d*along + side*sqrt(a*a - along*along)


BB = V((0, -.06, .28))
HT = V((0, .347, .867))
STEER = V((0, -cos(math.radians(72)), sin(math.radians(72))))
HT_LOW = HT - .153*STEER
SEAT = V((0, -.199, .736))
SADDLE_RISE = .080
SEAT_TOP = V((0, -.257, .885+SADDLE_RISE))
GRIPS, PEDALS = {}, {}


def rig():
    pivot("BikeRoot", (0, 0, 0))
    pivot("FrameGroup", (0, 0, 0), "BikeRoot")
    pivot("ForkGroup", HT, "FrameGroup")
    pivot("FrontWheel", (0, .52, .35), "ForkGroup")
    pivot("RearWheel", (0, -.52, .35), "FrameGroup")
    pivot("CrankGroup", BB, "FrameGroup")
    stance = cycling_stance()
    pivot("RiderRoot", stance["Pelvis"], "BikeRoot")
    pivot("Pelvis", rest["RiderRoot"], "RiderRoot")
    pivot("Torso", stance["Torso"], "Pelvis")
    pivot("Head", stance["Head"], "Torso")
    for s, tag, long in [(-1,"L","Left"),(1,"R","Right")]:
        phase = math.radians(15)
        spindle = BB + V((s*.133, -s*.17*sin(phase), s*.17*cos(phase)))
        PEDALS[tag] = spindle
        pivot("Pedal"+long, spindle, "CrankGroup")
        hip = rest["Pelvis"] + s*.091*X
        ankle = spindle + V((0,-.080,.081))
        knee = solve_joint(hip, ankle, .481, .467, (s*.045,1,.05))
        pivot("Thigh"+tag, hip, "Pelvis")
        pivot("Shin"+tag, knee, "Thigh"+tag)
        pivot("Boot"+tag, ankle, "Shin"+tag)
        shoulder = stance["UpperArm"+tag]
        grip = V((s*.277, .425, 1.020))
        wrist = grip + V((s*.003, -.057, .025))
        # The game's forearm effector is a fixed local palm socket. Fit the
        # elbow to that existing socket so steering reaches the visible grasp.
        elbow = grip - V((-s*.00439379,.2655265,-.08236206))
        pivot("UpperArm"+tag, shoulder, "Torso")
        pivot("Forearm"+tag, elbow, "UpperArm"+tag)
        GRIPS[tag] = grip
        sockets["wrist"+tag] = wrist
    for name, xyz in [("Left",(-.129,.058,1.445)),("Center",(0,.070,1.465)),
                      ("Right",(.129,.058,1.445))]:
        pivot("CapeAnchor"+name, xyz, "Torso")


def wheels():
    for wheel in ("FrontWheel","RearWheel"):
        c = rest[wheel]
        # Twelve-faced section has two distinct shoulders and a wide gum strip.
        profile = [(-.012,.313),(-.0205,.323),(-.0208,.334),(-.018,.341),
                   (-.011,.3475),(0,.350),(.011,.3475),(.018,.341),
                   (.0208,.334),(.0205,.323),(.012,.313)]
        rings_x(wheel, GUM, c, profile, 64,
                band=lambda j,i: TREAD if 3<=j<=6 else GUM)
        rim = [(-.014,.3165),(-.014,.307),(-.005,.2895),(.005,.2895),(.014,.307),(.014,.3165)]
        rings_x(wheel, ALLOY, c, rim[::-1], 64,
                band=lambda j,i: TRIM if j in (1,2,3) else ALLOY)
        hub = [(-.047,.006),(-.046,.012),(-.038,.013),(-.033,.025),(-.029,.025),
               (-.026,.014),(-.016,.011),(.014,.011),(.022,.014),(.025,.025),
               (.029,.025),(.033,.012),(.047,.010),(.047,.006)]
        rings_x(wheel, ALLOY, c, hub, 14)
        capsule_x(wheel, TRIM, c, .126, .006, n=12)
        for i in range(24):
            theta = TAU*i/24
            sign = 1 if i%2 else -1
            unit = V((0,cos(theta),sin(theta)))
            a = c + sign*.029*X + .022*unit
            b = c + sign*.003*X + .294*unit
            tube(wheel, ALLOY, [a,b], .00125, 4, color=STEEL)
            tube(wheel, ALLOY, [b-.010*unit,b+.001*unit], .0021, 4)
        t = normalized((0,.866,-.5))
        tube(wheel, ALLOY, [c+.271*t,c+.291*t], .00255, 8)
        tube(wheel, TRIM, [c+.269*t,c+.274*t], .0031, 8)
        rc = c - .041*X
        # Open swept six-arm spider and a lightly scalloped braking track.
        rings_x(wheel, ALLOY, rc, [(-.001,.064),(-.001,.078),(.001,.078),(.001,.064)], 72,
                wave=lambda j,i: .0013*cos(TAU*i/12) if j in (1,2) else .0)
        for i in range(6):
            a = TAU*i/6
            def spoke(r, t):
                return rc + V((0,r*cos(t),r*sin(t)))
            loft(wheel, ALLOY, [(spoke(.020,a),.0015,.005),
                 (spoke(.047,a+.23),.0015,.005),(spoke(.069,a+.30),.0015,.006)], 6)
        if wheel == "RearWheel":
            for i in range(8):
                r = .068 - i*.0055
                n = 30-i*2
                teeth = i in (0, 7)
                rings_x(wheel, ALLOY, c+(.027+i*.0033)*X,
                        [(-.0009,r*.76),(-.0009,r),(.0009,r),(.0009,r*.76)], n*3 if teeth else n,
                        color=tint(WHITE,.54+i*.045),
                        wave=lambda j,k: .0024 if teeth and j in (1,2) and k%3==1 else 0)
            capsule_x(wheel, TRIM, c+.040*X,.030,.025,n=16)


SADDLE = [((0,y-.015,z+SADDLE_RISE),w,d) for y,z,w,d in
          [(-.351,.899,.035,.011),(-.340,.900,.062,.016),(-.309,.897,.075,.018),
           (-.268,.896,.071,.019),(-.216,.89,.051,.017),(-.166,.889,.026,.012),
           (-.104,.890,.015,.010),(-.095,.890,.007,.007)]]


def saddle_form():
    """The saddle shell as a fitting form for the seat of the trousers."""
    loft("Saddle form",TRIM,SADDLE,16)
    shell=batches.pop("Saddle form")
    return [p.copy() for p in shell.v],list(shell.faces)


def frame():
    f, fork = "FrameGroup", "ForkGroup"
    formed(f, BLUE, BB, HT_LOW+.019*STEER,
           [(0,.026,.032),(.08,.030,.036),(.68,.023,.033),(.91,.024,.033),(1,.024,.028)], 16)
    formed(f, BLUE, SEAT-.021*Z, HT-.025*STEER,
           [(0,.018,.021),(.12,.022,.020),(.53,.020,.016),(.88,.021,.019),(1,.026,.022)],16)
    formed(f, BLUE, BB, SEAT+.012*Z,[(0,.026,.026),(.12,.024,.025),(.85,.018,.021),(1,.019,.021)])
    formed(f, BLUE, HT_LOW, HT,[(0,.029,.029),(.075,.030,.030),(.23,.0245,.026),
                                (.8,.024,.025),(.93,.027,.027),(1,.027,.027)],20)
    capsule_x(f, BLUE, BB,.076,.031,n=20)
    for s in [-1,1]:
        rear = rest["RearWheel"] + (s*.063)*X
        loft(f, BLUE, [(rear,.010,.013),(rear+V((0,.052,.003)),.009,.012),
                       ((s*.061,-.34,.316),.010,.016),((s*.039,-.16,.292),.013,.020),
                       (BB+s*.027*X,.018,.024)])
        loft(f, BLUE, [(rear,.009,.012),((s*.058,-.452,.45),.009,.012),
                       ((s*.037,-.277,.660),.010,.012),(SEAT+V((s*.012,-.004,-.042)),.012,.014)])
        capsule_x(f, ALLOY, rear,.0155,.012,color=STEEL)
        drop = rest["FrontWheel"] + s*.055*X
        loft(fork, BLUE, [(drop,.009,.014),((s*.057,.505,.409),.011,.014),
                          ((s*.052,.457,.540),.013,.019),((s*.038,.413,.669),.016,.025),
                          (HT_LOW+V((s*.012,.004,-.009)),.019,.026)], 14)
        capsule_x(fork, ALLOY, drop,.016,.012)
        # Twin silver flash decals wrap the down tube and the outside fork blade.
        for dh in ([0,.027] if s==1 else []):
            baseline = blend(BB,HT_LOW,.57+dh)
            end = blend(BB,HT_LOW,.583+dh)
            formed(f,ALLOY,baseline,end,[(0,.0250,.0340),(1,.0250,.0340)],16)
    post = SEAT_TOP - .027*Z
    tube(f,TRIM,[SEAT,post],.015,14)
    tube(f,TRIM,[SEAT+.009*Z,SEAT+.022*Z],.021,16)
    for s in [-1,1]:
        tube(f,ALLOY,[V(p)+V((0,-.015,SADDLE_RISE)) for p in
                [(s*.030,-.323,.880),(s*.027,-.278,.852),
                 (s*.022,-.198,.853),(s*.014,-.128,.886)]],.0033,8,color=STEEL)
    loft(f,TRIM,SADDLE,16)
    tube(fork,TRIM,[HT,HT+.092*STEER],.0175,16)
    for h in [.012,.025,.051]:
        tube(fork,ALLOY,[HT+h*STEER,HT+(h+.003)*STEER],.018,16,color=STEEL)
    stem = HT+.074*STEER
    formed(fork,TRIM,stem,(0,.425,1.006),[(0,.022,.018),(.2,.019,.019),(.8,.017,.017),(1,.022,.021)])
    bar = [(-.326,.421,1.022),(-.234,.429,1.017),(-.128,.443,1.009),
           (-.067,.431,1.004),(0,.425,1.006),(.067,.431,1.004),(.128,.443,1.009),
           (.234,.429,1.017),(.326,.421,1.022)]
    tube(fork, ALLOY, bar,.010,12,axis=Z)
    for s in [-1,1]:
        a,b = (s*.233,.429,1.016),(s*.326,.421,1.022)
        formed(fork,TRIM,a,b,[(0,.014,.014),(.04,.015,.015),(.91,.014,.014),(1,.015,.015)],14,axis=Z)
        capsule_x(fork,ALLOY,(s*.325,.421,1.022),.005,.014,n=14)
        tube(fork,TRIM,[(s*.215,.433,1.016),(s*.217,.459,1.005),
                        (s*.236,.473,.999),(s*.281,.475,1.001)],.0048,8)
        hose=[V((s*.210,.437,1.018)),V((s*.147,.543,1.008)),
              V((s*.049,.491,.893)),V((s*.020,.361,.842))]
        curve=[]
        for k in range(11):
            t=k/10
            curve.append((1-t)**3*hose[0]+3*t*(1-t)**2*hose[1]+3*t*t*(1-t)*hose[2]+t**3*hose[3])
        tube(fork,TRIM,curve,.0024,6)
    for w,group in [("RearWheel",f),("FrontWheel",fork)]:
        c=rest[w]+V((-.044,-.049,.053))
        loft(group,TRIM,[(c-.016*Y,.008,.012),(c,.012,.018),(c+.018*Y,.009,.014)],10)


def drive():
    c=BB+.054*X
    crank="CrankGroup"
    tooth_count=40
    rings_x(crank,TRIM,c,[(-.0018,.071),(-.0018,.086),(.0018,.086),(.0018,.071)],
            tooth_count*3, wave=lambda j,i:.003 if j in (1,2) and i%3==1 else 0)
    rings_x(crank, ALLOY,c+.003*X,[(-.001,.076),(-.001,.082),(.001,.082),(.001,.076)],64)
    for i in range(5):
        d=V((0,cos(TAU*i/5),sin(TAU*i/5)))
        formed(crank,TRIM,c+.008*d,c+.078*d,[(0,.005,.011),(.25,.005,.014),(1,.003,.008)])
        capsule_x(crank,ALLOY,c+.071*d,.011,.0032,n=8)
    for s,tag,long in [(-1,"L","Left"),(1,"R","Right")]:
        pedal="Pedal"+long
        p=PEDALS[tag]
        a=BB+s*.057*X
        b=V((s*.089,p.y,p.z))
        formed(crank,TRIM,a,b,[(0,.010,.018),(.12,.010,.020),(.50,.009,.012),
                                (.88,.008,.009),(1,.009,.012)])
        capsule_x(crank,ALLOY,a,.023,.0094)
        capsule_x(pedal,ALLOY,(s*.111,p.y,p.z),.050,.0056)
        loop=[(-.042,-.039),(-.034,-.052),(.035,-.052),(.047,-.040),(.047,.038),
              (.035,.051),(-.036,.051),(-.042,.037),(-.042,-.039)]
        tube(pedal,TRIM,[p+V((dx,dy,0)) for dx,dy in loop],.0068,8,axis=Z)
        for dy in [-.026,0,.026]:
            tube(pedal,ALLOY,[p+V((-.040,dy,0)),p+V((.043,dy,0))],.0043,7,axis=Z,color=STEEL)
    derail = V((.056,-.546,.287))
    jockey = V((.056,-.488,.201))
    tube("FrameGroup",TRIM,[(.065,-.524,.352),(.076,-.535,.322),derail],.009,10)
    for c2 in (derail,jockey):
        rings_x("FrameGroup",TRIM,c2,[(-.003,.005),(-.003,.020),(.003,.020),(.003,.005)],22)
        capsule_x("FrameGroup",ALLOY,c2,.016,.0046)
    formed("FrameGroup",ALLOY,derail+.005*X,jockey+.005*X,
           [(0,.002,.011),(.25,.002,.008),(.78,.002,.007),(1,.002,.010)],8,color=STEEL)
    chain=[(.055,-.059,.366),(.048,-.521,.392),(.048,-.550,.382),(.048,-.564,.354),
           (.049,-.557,.327),(.054,-.526,.298),(.055,-.526,.278),
           (.055,-.504,.201),(.055,-.497,.185),(.055,-.479,.182),(.055,-.058,.194)]
    chain += [(.055,BB.y+.086*cos(t),BB.z+.086*sin(t)) for t in
              [-1.24,-.94,-.63,-.31,0,.31,.63,.94,1.24,pi/2]]
    tube("FrameGroup",TRIM,chain,.0029,6)
    for a,b in zip(chain,chain[1:]):
        count=max(1,round((V(a)-V(b)).length/.0127))
        for j in range(count):
            p,q=blend(a,b,j/count),blend(a,b,(j+.52)/count)
            tube("FrameGroup",ALLOY,[p+.0014*X,q+.0014*X],.0020,4,color=STEEL)


def weight(a, b=None, t=0):
    if not b or t <= .00001:
        return {a:1.}
    return {b:1.} if t >= .99999 else {a:1-t,b:t}


def boots():
    for tag in ["L","R"]:
        owner="Boot"+tag
        ankle=rest[owner]
        spindle=PEDALS[tag]
        # The plantar contact face sits at platform top. Toe box, welt and scalloped topline.
        base=spindle.z+.0066
        outline=[(-.067,.010),(-.064,.026),(-.056,.033),(-.038,.036),(-.009,.034),
                 (.020,.031),(.048,.038),(.077,.044),(.102,.045),(.127,.042),
                 (.151,.035),(.168,.024),(.177,.011),(.179,.003)]
        sign=1 if tag=="R" else -1
        def last_offset(y):
            return -sign*.009*min(1,max(0,(y-.060)/.115))
        def sole_curve(y):
            return .010*max(0,(y-.108)/.071)**1.7+.002*max(0,(-y-.045)/.022)**1.5
        def shoe_shell(slices,color,mat):
            rows=[]
            for zf,scale in slices:
                outline_points=[(-w,y) for y,w in outline]+[(w,y) for y,w in reversed(outline)]
                rows.append([V((ankle.x+x*scale+last_offset(y),ankle.y+y,base+zf+sole_curve(y)))
                             for x,y in outline_points])
            surface(owner,mat,rows,color,reverse=True,cap=False)
            batch=batches[owner]
            for j in (0,-1):
                edge=[batch.vertex(p,color,None) for p in rows[j]]
                for k in range(len(outline)-1):
                    quad=(edge[k],edge[k+1],edge[-k-2],edge[-k-1])
                    batch.face(quad if j==0 else quad[::-1],mat)
        shoe_shell([(0,.97),(.0025,1.018),(.009,1.015),(.012,.985)],(.26,.27,.28),BOOT)
        shoe_shell([(.010,.99),(.0125,1.02),(.015,.985)],(.94,.79,.62),BOOT)
        # Last the vamp over the metatarsals, taper into the waist and curve
        # the topline around the malleoli. Keep the toe and heel on one last.
        shin=rest["Shin"+tag]
        direction=normalized(shin-ankle)
        sections=[(.014,-.064,.178,.041),(.022,-.063,.173,.042),
                  (.032,-.061,.153,.040),(.041,-.059,.123,.040),
                  (.052,-.056,.098,.039)]
        rows=[]
        n=32
        for j,(h,heel,toe,w) in enumerate(sections):
            row=[]
            for i in range(n):
                angle=TAU*i/n
                f=(sin(angle)+1)*.5
                y=heel+(toe-heel)*f
                width=w*(.90+.16*f)*abs(cos(angle))**.84
                if j<3:
                    width=float(np.interp(y,*zip(*outline)))*(.973-j*.020)*min(1,abs(cos(angle))*5)
                row.append(V((ankle.x+last_offset(y)+math.copysign(width,cos(angle)),
                          ankle.y+y,base+h+sole_curve(y)*max(0,1-j/4))))
            rows.append(row)
        # A wider elliptical opening accommodates the oblique intersection
        # of the shin with the boot top, particularly at top dead centre.
        lateral=normalized(X-direction*direction.x)
        forward=direction.cross(lateral)
        def opening(distance,rx,ry,i):
            a=TAU*i/n
            return ankle+direction*(distance-.003*cos(2*a))+lateral*rx*cos(a)+forward*ry*sin(a)
        # Loft the instep into a fitted oblique throat. The lacing follows the
        # same continuous ramp as the ankle inclines over the high pedal.
        lower=rows[4]
        for j,t in enumerate((.23,.42,.61,.79,.90,.97,1.),5):
            radius=.034+( .0018 if j in (9,10) else 0)
            rows.append([lower[i].lerp(opening(.074,radius,radius+.001,i),t) for i in range(n)])
        rows.append([opening(.068,.031,.032,i) for i in range(n)])
        influence=[0,0,0,0,.01,.04,.09,.21,.56,.78,.86,.9,.9]
        def boot_weight(j):
            shaft=float(np.interp(j,range(len(rows)),influence))
            ankle_weight=.18*min(shaft,1-shaft)
            return {k:v for k,v in ((OUTSOLE_PIVOTS[owner],1-shaft-ankle_weight),
                    (owner,ankle_weight),("Shin"+tag,shaft)) if v>0}
        surface(SOFT,BOOT,rows,weights=lambda j,i:boot_weight(j),
                color=lambda j,i:(.52,.48,.44) if j>=10 else WHITE,cap=False)
        # A narrow leather lining closes the view into the shaft when the shin
        # swings to the opposite pedal phase. It moves with the tucked cuff.
        lining=[[opening(h,r,r+.001,2*i) for i in range(n//2)] for h,r in
                ((.039,.028),(.067,.031),(.085,.028))]
        surface(SOFT,BOOT,lining,(.46,.41,.36),weights={"Shin"+tag:1.},cap=False)
        # Use the same ruled surface for the panels, seams, eyelets and laces.
        # Interpolating on its triangles prevents the trim cutting into the last.
        def sample(j,i,offset):
            jj=min(int(j),len(rows)-2)
            u=j-jj
            ii=math.floor(i)%n
            v=i-math.floor(i)
            a,b=rows[jj][ii],rows[jj][(ii+1)%n]
            c,d=rows[jj+1][(ii+1)%n],rows[jj+1][ii]
            if v>u:
                p=a+(b-a)*v+(c-b)*u
                normal=(b-a).cross(c-a).normalized()
            else:
                p=a+(c-d)*v+(d-a)*u
                normal=(c-a).cross(d-a).normalized()
            return p+normal*offset
        def sewn_panel(first,last,lo,hi,color):
            batch=batches[SOFT]
            grid=[]
            for j in range(first,last+1):
                strip=[]
                for i in range(lo,hi+1):
                    strip.append(batch.vertex(sample(j,i,.0018),color,boot_weight(j)))
                grid.append(strip)
            for row,next_row in zip(grid,grid[1:]):
                for a,b,c,d in zip(row,row[1:],next_row[1:],next_row):
                    batch.face((a,b,c,d),BOOT)
        # Structured heel counter and two quarter facings leave the vamp exposed.
        sewn_panel(1,6,16,32,(.69,.69,.65))
        sewn_panel(3,8,1,5,(.72,.70,.66))
        sewn_panel(3,8,11,15,(.72,.70,.66))
        sewn_panel(3,8,6,10,(.86,.82,.77))
        def cord(path,r,colors,mat=BOOT):
            sections=[(pos,r,r) for pos,j in path]
            loft(SOFT,mat,sections,4,color=colors,weights=lambda k,i:boot_weight(path[k][1]))
        for i in (5,11):
            seam=[(sample(j/2,i,.0023),j/2) for j in range(6,17)]
            cord(seam,.0008,(.49,.40,.32))
            for j in range(3,8):
                cord([(sample(j+t,i+(.3 if i==5 else -.3),.0024),j+t) for t in (.10,.54)],
                     .0007,(1.,.86,.67))
        # Lace paths climb the front of the instep; badge-size gunmetal
        # grommets seat each crossing. Their weights match the leather below.
        for j in range(3,8):
            for left,right in ((5.8,10.2),(10.2,5.8)):
                path=[]
                for k in range(7):
                    u=k/6
                    row=j+u*.89
                    path.append((sample(row,left+(right-left)*u,.0035+.0012*sin(pi*u)),row))
                cord(path,.00175,(.40,.33,.25))
                center=sample(j,left,.0024)
                du=normalized(sample(j,left+.1,.002)-sample(j,left-.1,.002))
                dv=normalized(sample(j+.1,left,.002)-sample(j-.1,left,.002))
                ring=[[center+(du*cos(TAU*k/8)+dv*sin(TAU*k/8))*r for k in range(8)]
                      for r in (.0023,.0040)]
                surface(SOFT,ALLOY,ring,(.47,.39,.27),weights=boot_weight(j),cap=False)
        # A curved cap seam accentuates the change in slope ahead of the laces.
        cord([(sample(2.40,i/2,.0015),2.4) for i in range(0,33)],.0008,(.65,.55,.46))


def key_xyz(p):
    return tuple(round(float(k),6) for k in p)


def create_meshes():
    all_pts,all_faces=[],[]
    for batch in batches.values():
        offset=len(all_pts)
        all_pts.extend(batch.v)
        all_faces.extend([tuple(offset+i for i in f) for f in batch.faces])
    tree=BVHTree.FromPolygons(all_pts,all_faces)
    shirt=batches[GARMENTS["tee"]]
    shoulder_surface=BVHTree.FromPolygons(shirt.v,shirt.faces)
    for name in ("CapeAnchorLeft","CapeAnchorCenter","CapeAnchorRight"):
        p=rest[name]
        hit=shoulder_surface.ray_cast(V((p.x,p.y,rest["Head"].z+.19)),-Z,.40)[0]
        if hit is not None:
            rest[name]=hit+.002*Z
            nodes[name].location=rest[name]-rest["Torso"]
    rays=[]
    for j in range(40):
        r=sqrt((j+.5)/40)
        a=2.39996322973*j
        rays.append((r*cos(a),r*sin(a),sqrt(1-r*r)))
    meshes=[]
    for owner,batch in batches.items():
        name=owner if owner in SKINNED or owner in HEAD_PARTS else owner+"Geometry"
        parent="BikeRoot" if owner in SKINNED else OUTSOLE_PIVOTS.get(owner,HEAD_PARTS.get(owner,owner))
        origin=rest[parent]
        mesh=bpy.data.meshes.new(name)
        # Weld shared anatomical boundaries while preserving paint and skin weights.
        seen,index,verts,cols,wgts={},[],[],[],[]
        for p,col,w in zip(batch.v,batch.col,batch.weights):
            key=(key_xyz(p),col,tuple(sorted((j,round(v,7)) for j,v in w.items()))) if w else len(index)
            if key not in seen:
                seen[key]=len(verts)
                verts.append(p-origin)
                cols.append(col)
                wgts.append(w)
            index.append(seen[key])
        faces=[]
        face_materials=[]
        cloth_uv=[]
        visited=set()
        for source,(face, mat) in enumerate(zip(batch.faces,batch.mats)):
            mapped=tuple(dict.fromkeys(index[i] for i in face))
            key=tuple(sorted(mapped))
            if len(mapped)>2 and key not in visited:
                faces.append(mapped)
                face_materials.append(mat)
                cloth_uv.append(batch.loop_uv.get(source) if len(mapped)==len(face) else None)
                visited.add(key)
        mesh.from_pydata(verts,[],faces)
        mesh.update()
        ob=bpy.data.objects.new(name,mesh)
        bpy.context.collection.objects.link(ob)
        ob.parent=nodes[parent]
        mesh_mats=list(dict.fromkeys(batch.mats))
        for mat in mesh_mats:
            mesh.materials.append(materials[mat])
        for poly,mat in zip(mesh.polygons,face_materials):
            poly.material_index=mesh_mats.index(mat)
            poly.use_smooth=len(poly.vertices)<=4 or owner in HEAD_PARTS
        assert not mesh.validate(clean_customdata=False), "Invalid geometry: "+owner
        uv=mesh.uv_layers.new(name="Surface coordinates")
        if owner in HEAD_PARTS:
            # Strands and cap: UV0 across and along the fibre. No map is sampled.
            loops=np.empty(len(mesh.loops),dtype=np.int32)
            mesh.loops.foreach_get("vertex_index",loops)
            uv_per_vertex=np.array([batch.uv[i] for i in range(len(verts))],dtype=np.float32)
            uv_per_vertex[:,1]=1-uv_per_vertex[:,1]
            uv.data.foreach_set("uv",uv_per_vertex[loops].ravel())
            for i,v in enumerate(mesh.vertices):
                fibre_map[name][key_xyz(three(v.co))]=three(batch.tangent[i])
        for poly,mat,tailored in zip(mesh.polygons,face_materials,cloth_uv) if owner not in HEAD_PARTS else ():
            loopids=list(poly.loop_indices)
            if tailored:
                for k,coord in zip(loopids,tailored):
                    uv.data[k].uv=coord
                continue
            points=[mesh.vertices[mesh.loops[k].vertex_index].co+origin for k in loopids]
            axis=max(range(3),key=lambda j:abs(poly.normal[j]))
            wheel_angles=[]
            for k,p in zip(loopids,points):
                i=mesh.loops[k].vertex_index
                if i in batch.uv or mat==HAIR:
                    u,v=batch.uv.get(i,(.5,.962))
                    # glTF uses a top-left origin. V=0 is the top row of each map.
                    coord=(u,1-v)
                elif mat in (GUM,TREAD):
                    d=p-rest[owner]
                    u=math.atan2(d.z,d.y)/TAU
                    v=math.atan2(d.x,math.hypot(d.y,d.z)-.330)/TAU
                    if wheel_angles:
                        u+=round(wheel_angles[0][0]-u)
                        v+=round(wheel_angles[0][1]-v)
                    wheel_angles.append((u,v))
                    coord=(u*(26 if mat==TREAD else 18),v*2+.5)
                elif mat==BOOT:
                    tag="L" if p.x<0 else "R"
                    ankle=rest["Boot"+tag]
                    base=PEDALS[tag].z+.0066
                    if max(q.z for q in points)<base+.015:
                        coord=((p.y-ankle.y)*14,.25+(p.x-ankle.x)*3.6)
                    elif axis==2:
                        coord=((p.y-ankle.y)*7,.75+(p.x-ankle.x)*4.5)
                    else:
                        coord=(p[1-axis]*7,.98-min(.46,max(0,(p.z-base)*3.1)))
                else:
                    scale=.075 if mat==SUIT else .10
                    coord=(p[(axis+1)%3]/scale,p[(axis+2)%3]/scale)
                uv.data[k].uv=coord
        attr=mesh.color_attributes.new(name="Occlusion",type="FLOAT_COLOR",domain="POINT")
        mesh.color_attributes.active_color=attr
        colors=np.empty((len(verts),4),dtype=np.float32)
        for i,v in enumerate(mesh.vertices):
            pos=v.co+origin
            n=v.normal.normalized()
            tangent=n.cross(X if abs(n.x)<.8 else Y).normalized()
            bitangent=n.cross(tangent)
            occ=0.
            reach=.11 if owner in SKINNED or owner=="Head" else .065
            for rx,ry,rz in rays:
                direction=tangent*rx+bitangent*ry+n*rz
                hit,_,_,dist=tree.ray_cast(pos+n*.00042,direction,reach)
                if hit is not None:
                    occ+=(1-dist/reach)**.70
            ao=min(.70,occ/len(rays))
            col=cols[i]
            colors[i]=(col[0]*(1-.48*ao),col[1]*(1-.39*ao),col[2]*(1-.22*ao),1)
            if owner in HEAD_PARTS:
                # The groom traced its own occlusion through the strands above.
                colors[i]=(col[0],col[1],col[2],1)
            elif i in batch.warm:
                colors[i]=(col[0]*(1-.15*ao),col[1]*(1-.26*ao),col[2]*(1-.30*ao),1)
            if owner in SKINNED:
                k=key_xyz(three(pos))
                if k in skin_map:
                    assert all(abs(skin_map[k].get(j,0)-wgts[i].get(j,0))<1e-5 for j in skin_map[k].keys()|wgts[i].keys())
                skin_map[k]=wgts[i]
        attr.data.foreach_set("color",colors.ravel())
        meshes.append(ob)
    return meshes


def unpack_glb(path):
    raw=path.read_bytes()
    assert raw[:4]==b"glTF" and struct.unpack_from("<I",raw,8)[0]==len(raw)
    n=struct.unpack_from("<I",raw,12)[0]
    doc=json.loads(raw[20:20+n])
    start=28+n
    return doc,bytearray(raw[start:start+doc["buffers"][0]["byteLength"]])


def save_glb(path,doc,buf):
    doc["buffers"][0]["byteLength"]=len(buf)
    body=json.dumps(doc,separators=(",",":")).encode()
    body+=b" "*(-len(body)%4)
    buf.extend(b"\0"*(-len(buf)%4))
    path.write_bytes(struct.pack("<4sII",b"glTF",2,28+len(body)+len(buf))+
                    struct.pack("<I4s",len(body),b"JSON")+body+struct.pack("<I4s",len(buf),b"BIN\0")+buf)


COMPONENT={5126:"<f4",5125:"<u4",5123:"<u2",5121:"u1",5122:"<i2",5120:"i1"}


def accessor(doc,buf,idx):
    a=doc["accessors"][idx]
    view=doc["bufferViews"][a["bufferView"]]
    dtype=COMPONENT[a["componentType"]]
    width={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4,"MAT4":16}[a["type"]]
    return np.ndarray((a["count"],width),dtype=dtype,buffer=buf,
                      offset=view.get("byteOffset",0)+a.get("byteOffset",0),
                      strides=(view.get("byteStride",np.dtype(dtype).itemsize*width),np.dtype(dtype).itemsize))


def values(doc,buf,idx):
    """An accessor as floats, normalized integers mapped back to [-1, 1] or [0, 1] as a loader reads them."""
    a=doc["accessors"][idx]
    data=accessor(doc,buf,idx).astype(np.float64)
    if a.get("normalized"):
        data=np.maximum(data/{5121:255.,5123:65535.,5120:127.,5122:32767.}[a["componentType"]],-1.)
    return data


def compact(doc,buf):
    """Keep only the accessors and buffer views still referenced, packed end to end."""
    used=set()
    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            used.update(prim["attributes"].values())
            if "indices" in prim:
                used.add(prim["indices"])
    for skin in doc.get("skins",[]):
        used.add(skin["inverseBindMatrices"])
    accessors={old:new for new,old in enumerate(sorted(used))}
    views=sorted({doc["accessors"][a]["bufferView"] for a in used}|{img["bufferView"] for img in doc.get("images",[])})
    out=bytearray()
    remap={}
    packed=[]
    for old in views:
        view=dict(doc["bufferViews"][old])
        out.extend(b"\0"*(-len(out)%4))
        start=view.get("byteOffset",0)
        chunk=buf[start:start+view["byteLength"]]
        view["byteOffset"]=len(out)
        out.extend(chunk)
        remap[old]=len(packed)
        packed.append(view)
    doc["bufferViews"]=packed
    doc["accessors"]=[{**doc["accessors"][old],"bufferView":remap[doc["accessors"][old]["bufferView"]]}
                      for old in sorted(used)]
    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            prim["attributes"]={k:accessors[v] for k,v in prim["attributes"].items()}
            if "indices" in prim:
                prim["indices"]=accessors[prim["indices"]]
    for skin in doc.get("skins",[]):
        skin["inverseBindMatrices"]=accessors[skin["inverseBindMatrices"]]
    for img in doc.get("images",[]):
        img["bufferView"]=remap[img["bufferView"]]
    return out


def bind_soft_mesh(path):
    # Blender bones carry implicit bone-roll bases. Serialising the standard glTF
    # skin here preserves the runtime's neutral, world-aligned local rotation axes.
    doc,buf=unpack_glb(path)
    names={n["name"]:i for i,n in enumerate(doc["nodes"])}
    joints=[j for j in rest if j in ("Pelvis","Torso","Head","PedalLeft","PedalRight") or
            any(j.startswith(k) for k in ("UpperArm","Forearm","Thigh","Shin","Boot"))]
    def add(data,dtype,gltf_type,kind,target=None,normalized=False,stride=None,bounds=False):
        data=np.asarray(data,dtype=dtype)
        buf.extend(b"\0"*(-len(buf)%4))
        view={"buffer":0,"byteOffset":len(buf),"byteLength":data.nbytes}
        if target:
            view["target"]=target
        if stride:
            view["byteStride"]=stride
        doc["bufferViews"].append(view)
        buf.extend(data.tobytes())
        width={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4,"MAT4":16}[gltf_type]
        entry={"bufferView":len(doc["bufferViews"])-1,"componentType":kind,"count":len(data),"type":gltf_type}
        if normalized:
            entry["normalized"]=True
        if bounds:
            entry["min"]=[float(v) for v in data[:,:width].min(axis=0)]
            entry["max"]=[float(v) for v in data[:,:width].max(axis=0)]
        doc["accessors"].append(entry)
        return len(doc["accessors"])-1
    matrices=[]
    for j in joints:
        inv=np.eye(4)
        inv[:3,3]=-np.array(three(rest[j]))
        matrices.append(inv.T.reshape(-1))
    ibm=add(matrices,"<f4","MAT4",5126)
    def bind_primitive(prim):
        attrs=prim["attributes"]
        positions=accessor(doc,buf,attrs["POSITION"]).copy()
        indices,weights=[],[]
        for pos in positions:
            w=skin_map[key_xyz(pos)]
            ids=[joints.index(j) for j in w]
            indices.append(ids+[0]*(4-len(ids)))
            weights.append(list(w.values())+[0.]*(4-len(w)))
        attrs["JOINTS_0"]=add(indices,"u1","VEC4",5121,34962)
        attrs["WEIGHTS_0"]=add(weights,"<f4","VEC4",5126,34962)
    for name in SKINNED:
        soft=doc["nodes"][names[name]]
        for prim in doc["meshes"][soft["mesh"]]["primitives"]:
            bind_primitive(prim)
        soft["skin"]=0
    # The strands replace the exporter's stand-in primitive, packed for the runtime:
    # float positions, normal and tangent as normalized bytes (KHR_mesh_quantization),
    # UV0 as normalized shorts, COLOR_0 as normalized bytes, 32-bit indices.
    fib=batches[HAIR].fibres
    prim=doc["meshes"][doc["nodes"][names[HAIR]]["mesh"]]["primitives"][0]
    axes=lambda a:np.column_stack((a[:,0],a[:,2],-a[:,1]))
    count=len(fib["position"])
    def snorm(a,w):
        out=np.zeros((count,4),dtype="i1")
        out[:,:3]=np.clip(np.rint(a*127),-127,127)
        out[:,3]=w
        return out
    colour=np.rint(np.clip(fib["color"],0,1)*255).astype("u1")
    prim["attributes"]={
        "POSITION":add(axes(fib["position"]-np.array(rest["Head"])),"<f4","VEC3",5126,34962,bounds=True),
        "NORMAL":add(snorm(axes(fib["normal"]),0),"i1","VEC3",5120,34962,normalized=True,stride=4),
        "TANGENT":add(snorm(axes(fib["tangent"]),127),"i1","VEC4",5120,34962,normalized=True),
        "TEXCOORD_0":add(np.rint(fib["uv"]*65535),"<u2","VEC2",5123,34962,normalized=True),
        "COLOR_0":add(colour,"u1","VEC4",5121,34962,normalized=True)}
    prim["indices"]=add(fib["indices"].reshape(-1),"<u4","SCALAR",5125,34963)
    prim["mode"]=4
    for key in ("extensionsUsed","extensionsRequired"):
        doc.setdefault(key,[])
        if "KHR_mesh_quantization" not in doc[key]:
            doc[key].append("KHR_mesh_quantization")
    # Cap tangents follow the fibres' fall over it.
    for name in ("Rider_HairCap",):
        prim=doc["meshes"][doc["nodes"][names[name]]["mesh"]]["primitives"][0]
        attrs=prim["attributes"]
        pos=accessor(doc,buf,attrs["POSITION"])
        normal=accessor(doc,buf,attrs["NORMAL"]).astype(float)
        fibre=np.array([fibre_map[name][key_xyz(p)] for p in pos],dtype=float)
        fibre-=normal*np.sum(fibre*normal,axis=1)[:,None]
        fibre/=np.maximum(1e-9,np.linalg.norm(fibre,axis=1))[:,None]
        attrs["TANGENT"]=add(np.column_stack((fibre,np.ones(len(fibre)))),"<f4","VEC4",5126,34962)
    with tempfile.TemporaryDirectory(dir=HERE,prefix=".map-bake-") as tmp:
        bake_info,images=bake(Path(tmp))
    # Both pedal spindles and the rider joints influence the boots. BikeRoot
    # is their common ancestor, including while the fork and crank are moving.
    doc["skins"]=[{"name":"RiderIK","joints":[names[j] for j in joints],
                   "skeleton":names["BikeRoot"],"inverseBindMatrices":ibm}]
    doc["images"],doc["textures"]=[],[]
    doc["samplers"]=[{"magFilter":9729,"minFilter":9987,"wrapS":10497,"wrapT":10497}]
    texture={}
    # The strands carry their pigment in COLOR_0 and the shader: their old lock maps stay out.
    images={k:v for k,v in images.items() if k not in ("map_locks","map_flow")}
    for key,png in sorted(images.items()):
        buf.extend(b"\0"*(-len(buf)%4))
        view=len(doc["bufferViews"])
        doc["bufferViews"].append({"buffer":0,"byteOffset":len(buf),"byteLength":len(png)})
        buf.extend(png)
        i=len(doc["images"])
        texture[key.removeprefix("map_")]={"index":i}
        doc["images"].append({"name":key,"mimeType":"image/png","bufferView":view})
        doc["textures"].append({"source":i,"sampler":0})
    maps={SUIT:("weave","weave_n",.42),
          BOOT:("leather","leather_n",.46),GUM:("canvas","canvas_n",.58),
          TREAD:("gravel","gravel_n",1.)}
    for mat in doc["materials"]:
        name=mat["name"]
        pbr=mat["pbrMetallicRoughness"]
        if name in maps:
            albedo,normal,strength=maps[name]
            pbr["baseColorTexture"]=texture[albedo]
            mat["normalTexture"]={**texture[normal],"scale":strength}
        if name==HAIR:
            mat.update(alphaMode="OPAQUE",doubleSided=True)
            # The mean of Pass 9's lock map, so the brows sharing this material keep their tint.
            pbr.update(roughnessFactor=.40,metallicFactor=0,baseColorFactor=[*srgb(BROW_PIGMENT),1])
            # The sheen stretches across the fibres, a quarter turn from the tangent.
            mat.setdefault("extensions",{})["KHR_materials_anisotropy"]={
                "anisotropyStrength":.70,"anisotropyRotation":pi/2}
            mat["extensions"]["KHR_materials_specular"]={"specularFactor":.55}
            used=doc.setdefault("extensionsUsed",[])
            for extension in ("KHR_materials_anisotropy","KHR_materials_specular"):
                if extension not in used:
                    used.append(extension)
        if name==BLUE:
            pbr.update(roughnessFactor=1,metallicFactor=1,metallicRoughnessTexture=texture["cobalt_orm"])
    # BikeRoot owns both the skinned surface and its skeleton, so a loader can
    # detach the entire asset from the glTF scene and animate that root directly.
    save_glb(path,doc,compact(doc,buf))
    return bake_info


def strand_contract(doc,buf,prim):
    """Check the strand primitive exactly as written against the ribbon contract the game reads."""
    a=prim["attributes"]
    assert set(a)=={"POSITION","NORMAL","TANGENT","TEXCOORD_0","COLOR_0"}, sorted(a)
    P,N=values(doc,buf,a["POSITION"]),values(doc,buf,a["NORMAL"])
    T,UV,C=values(doc,buf,a["TANGENT"]),values(doc,buf,a["TEXCOORD_0"]),values(doc,buf,a["COLOR_0"])
    assert np.all(T[:,3]==1)
    T=T[:,:3]
    t=C[:,1]
    assert np.abs(UV[:,1]-t).max()<.004, "UV0.y and COLOR_0.g disagree"
    roots=np.flatnonzero(t[0::2]==0)
    ends=np.append(roots[1:],len(P)//2)
    segments=ends-roots-1
    assert 6500<=len(roots)<=8000 and segments.min()>=6 and segments.max()<=8, (len(roots),segments.min(),segments.max())
    assert np.all(UV[0::2,0]==0) and np.all(UV[1::2,0]==1) and np.all(t[0::2]==t[1::2])
    e0,e1=P[0::2],P[1::2]
    n,tangent=N[0::2],T[0::2]
    side=np.cross(n,tangent)
    across=np.einsum("ij,ij->i",e1-e0,side)/np.linalg.norm(e1-e0,axis=1)/np.linalg.norm(side,axis=1)
    assert across.min()>0, "UV0.x does not increase along cross(normal, tangent)"
    ring_t=UV[0::2,1]
    expected=2*(.000125+.001075*(1-ring_t)**1.9)
    width_error=np.abs(np.linalg.norm(e1-e0,axis=1)/expected-1)
    assert width_error.max()<.01, width_error.max()
    unit=max(np.abs(np.linalg.norm(N,axis=1)-1).max(),np.abs(np.linalg.norm(T,axis=1)-1).max())
    assert unit<.02, unit
    mid=(e0+e1)*.5
    centre=np.array(three(V(batches[HAIR].fibres["centre"])-rest["Head"]))
    outward=np.einsum("ij,ij->i",mid-centre,n)
    assert outward.min()>0, "a strand normal faces into the head"
    ring=np.arange(len(mid))
    last=np.isin(ring,ends-1)
    step=np.where(last[:,None],mid-np.roll(mid,1,axis=0),np.roll(mid,-1,axis=0)-mid)
    along=np.einsum("ij,ij->i",step,tangent)/np.maximum(np.linalg.norm(step,axis=1),1e-12)
    assert along.min()>.5, along.min()
    assert C[:,0].min()>0 and C[:,0].max()<=1
    index=accessor(doc,buf,prim["indices"]).reshape(-1,3)
    fibre=np.repeat(np.arange(len(roots)),2*(segments+1))
    assert np.all(fibre[index[:,0]]==fibre[index[:,1]]) and np.all(fibre[index[:,0]]==fibre[index[:,2]])
    assert len(index)==2*segments.sum()
    return {"fibres":int(len(roots)),"segments":[int(segments.min()),int(segments.max())],
            "vertices":int(len(P)),"triangles":int(len(index)),
            "uv0AcrossAlongCrossNormalTangent":True,"minimumAcrossDot":float(across.min()),
            "maximumWidthErrorRelative":float(width_error.max()),"maximumUnitLengthError":float(unit),
            "minimumNormalOutwardDot":float(outward.min()),"minimumTangentAlongFibre":float(along.min()),
            "maximumUv0VsColor0G":float(np.abs(UV[:,1]-t).max()),
            "headCentreInHeadNode":[float(c) for c in centre],
            "occlusionRange":[float(C[:,0].min()),float(C[:,0].max())],"meanOcclusion":float(C[:,0].mean())}


def export_and_verify(path):
    bpy.ops.export_scene.gltf(filepath=str(path),export_yup=True,export_vertex_color="ACTIVE",
                              export_animations=False,export_texcoords=True,export_cameras=False,
                              export_lights=False,export_extras=False)
    bake_info=bind_soft_mesh(path)
    doc,buf=unpack_glb(path)
    names={n["name"]:n for n in doc["nodes"]}
    assert set(names).issuperset(rest)
    assert {m["name"] for m in doc["materials"]}==set(PALETTE)
    hair_mesh=doc["meshes"][names[HAIR]["mesh"]]
    assert len(hair_mesh["primitives"])==1
    hair_prim=hair_mesh["primitives"][0]
    hair_triangles=doc["accessors"][hair_prim["indices"]]["count"]//3
    assert doc["nodes"].index(names[HAIR]) in names["Head"]["children"]
    assert doc["materials"][hair_prim["material"]]["name"]==HAIR
    # The liner has its own material, so only the fibres take the game's strand shader.
    cap_mesh=doc["meshes"][names[CAP]["mesh"]]
    assert [doc["materials"][p["material"]]["name"] for p in cap_mesh["primitives"]]==[CAP]
    contract=strand_contract(doc,buf,hair_prim)
    assert path.stat().st_size<=9_000_000, path.stat().st_size
    triangle_count=0
    primitives=0
    bounds_min=np.full(3,np.inf)
    bounds_max=-bounds_min
    for name,node in names.items():
        if name in rest:
            local=rest[name]-(rest[parents[name]] if parents[name] else V((0,0,0)))
            assert np.allclose(node.get("translation",(0,0,0)),three(local),atol=2e-6)
            if parents[name]:
                assert doc["nodes"].index(node) in names[parents[name]]["children"]
        if "mesh" not in node:
            continue
        owner=name.removesuffix("Geometry")
        parent=OUTSOLE_PIVOTS.get(owner,HEAD_PARTS.get(owner,owner))
        offset=np.zeros(3) if name in SKINNED else three(rest[parent])
        for p in doc["meshes"][node["mesh"]]["primitives"]:
            assert "COLOR_0" in p["attributes"]
            if name in SKINNED:
                assert np.allclose(accessor(doc,buf,p["attributes"]["WEIGHTS_0"]).sum(axis=1),1)
            coords=accessor(doc,buf,p["attributes"]["POSITION"])+offset
            bounds_min=np.minimum(bounds_min,coords.min(axis=0))
            bounds_max=np.maximum(bounds_max,coords.max(axis=0))
            triangle_count+=doc["accessors"][p["indices"]]["count"]//3
            primitives+=1
    print("RIDER TRIANGLES",triangle_count,flush=True)
    cap_prim=doc["meshes"][names["Rider_HairCap"]["mesh"]]["primitives"][0]
    cap_tris=doc["accessors"][cap_prim["indices"]]["count"]//3
    assert 35000<=triangle_count-hair_triangles<=65000, triangle_count
    assert abs(bounds_min[1])<2e-6
    sides={}
    for tag,long in [("L","Left"),("R","Right")]:
        shoulder,elbow=rest["UpperArm"+tag],rest["Forearm"+tag]
        hip,knee,ankle=rest["Thigh"+tag],rest["Shin"+tag],rest["Boot"+tag]
        grip,spindle,wrist=GRIPS[tag],PEDALS[tag],sockets["wrist"+tag]
        sides[long]={"thigh":(knee-hip).length,"shin":(ankle-knee).length,
                     "upperArm":(elbow-shoulder).length,"forearmToWrist":(wrist-elbow).length,
                     "forearmToGrip":(grip-elbow).length,"gripWorld":vec(three(grip)),
                     "gripInFork":vec(three(grip-HT)),"gripInForearm":vec(three(grip-elbow)),
                     "wristInForearm":vec(three(wrist-elbow)),"pedalSpindleWorld":vec(three(spindle)),
                     "ankleFromSpindle":vec(three(ankle-spindle)),
                     "ballContactInBoot":vec(three(spindle+.0066*Z-ankle)),
                     "kneeWorld":vec(three(knee))}
    stats={"coordinateSystem":"Three.js, metres, +X rider right, +Y up, -Z forward; positions XYZ",
           "triangles":triangle_count,"meshCount":len(doc["meshes"]),"primitives":primitives,
           "bytes":path.stat().st_size,"bounds":{"min":vec(bounds_min),"max":vec(bounds_max),
           "size":vec(bounds_max-bounds_min)},"materials":list(PALETTE),"wheelRadius":.35,
           "wheelbase":1.04,"crankRadius":.17,"wheelAndCrankAxisLocal":[1,0,0],
           "spokesPerWheel":24,"pedalPlatformTopAboveSpindle":.0066,
           "steeringAxisLocal":vec(three(STEER)),"headAngleDegrees":72,
           "rig":{"nodes":{n:{"parent":parents[n],"local":vec(names[n].get("translation",(0,0,0))),
                              "world":vec(three(rest[n]))} for n in rest},"limbs":sides},
           "vertexAO":{"attribute":"COLOR_0","raysPerVertex":40,"tint":"cool contact shadow"},
           "skin":{"name":"RiderIK","jointCount":len(doc["skins"][0]["joints"]),
                   "meshes":sorted(SKINNED),"restRotations":"identity; inverse bind matrices in metres"}}
    # Import into a scene emptied of all authoring objects, material overrides and cameras.
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path),bone_heuristic="BLENDER")
    imported={o.name for o in bpy.context.scene.objects}
    bones={b.name for o in bpy.context.scene.objects if o.type=="ARMATURE" for b in o.data.bones}
    assert set(rest)<=imported|bones, sorted(set(rest)-(imported|bones))
    deps=bpy.context.evaluated_depsgraph_get()
    actual=[]
    for ob in bpy.context.scene.objects:
        if ob.type=="MESH" and ob.name in names:
            ev=ob.evaluated_get(deps)
            actual.extend(three(ev.matrix_world@v.co) for v in ev.data.vertices)
    assert np.allclose(np.min(actual,axis=0),bounds_min,atol=2e-5)
    assert np.allclose(np.max(actual,axis=0),bounds_max,atol=2e-5)
    def imported_surface(name, material_name=None):
        obj=bpy.data.objects[name].evaluated_get(deps)
        mesh=obj.data
        return BVHTree.FromPolygons([obj.matrix_world@v.co for v in mesh.vertices],
            [tuple(p.vertices) for p in mesh.polygons
             if material_name is None or mesh.materials[p.material_index].name==material_name])
    fibers=imported_surface(HAIR)
    hair_object=bpy.data.objects[HAIR].evaluated_get(deps)
    intersections=0
    crossings={}
    # Every strand triangle against the whole imported skin with its ears, the lids,
    # eyes and brows, and the shirt collar.
    for label,obstacle in (("skin, ears and kit",imported_surface(SOFT)),("eyes, lids and brows",imported_surface("HeadGeometry")),
                           ("shirt",imported_surface(GARMENTS["tee"]))):
        crossings[label]=0
        for lock_face,_ in fibers.overlap(obstacle):
            poly=hair_object.data.polygons[lock_face]
            print("STRAND CUTS",label,vec(hair_object.matrix_world@poly.center),flush=True)
            intersections+=1
            crossings[label]+=1
    assert intersections==0, f"{intersections} fiber intersections with imported skin/face"
    stats["verification"]={"freshBlenderImport":True,"namedPivotsChecked":len(rest),
                           "hierarchyAndLocalPositionsChecked":True,"boundsCheckedOnEvaluatedMeshes":True,
                           "allPrimitivesHaveColor0":True,"normalizedSkinWeights":True,
                           "exportedStrandTriangles":hair_triangles,"exportedCapTriangles":cap_tris,
                           "strandTriangleCrossings":crossings,"strandContract":contract,
                           "fileBytesBudget":9_000_000,"allMapsEmbedded":True}
    stats["surfaceMaps"]={}
    for mat in doc["materials"]:
        pbr=mat["pbrMetallicRoughness"]
        result={}
        for channel,src in (("albedo",pbr.get("baseColorTexture")),("normal",mat.get("normalTexture")),
                            ("metallicRoughness",pbr.get("metallicRoughnessTexture"))):
            if src:
                img=doc["images"][doc["textures"][src["index"]]["source"]]
                assert "bufferView" in img and "uri" not in img
                result[channel]=img["name"]
        if result:
            stats["surfaceMaps"][mat["name"]]=result
    assert set(stats["surfaceMaps"])=={SUIT,BOOT,GUM,TREAD,BLUE}
    return stats,bake_info


FOLLOW=(.334832,-.031940,-.161388,3.08958,1060.0,419.397,289.0)


def cubic(points,t):
    """Cardinal spline, interpolating photographed fold landmarks."""
    x=min(len(points)-1,max(0,t)*(len(points)-1))
    i=min(len(points)-2,int(x))
    f=x-i
    a,b,c,d=[np.array(points[min(len(points)-1,max(0,k))]) for k in [i-1,i,i+1,i+2]]
    return .5*((2*b)+(-a+c)*f+(2*a-5*b+4*c-d)*f*f+(-a+3*b-3*c+d)*f**3)


def preview_cape():
    cape=material("ReviewVermilion","EF5622",0,.69)
    satin=cape.node_tree.nodes.get("Principled BSDF")
    satin.inputs["Emission Color"].default_value=(*srgb("D5470C"),1)
    satin.inputs["Emission Strength"].default_value=.39
    verts,faces=[],[]
    cols,rows=62,53
    az,el,roll,dist,fl,px,py=FOLLOW
    view=V((sin(az)*cos(el),cos(az)*cos(el),-sin(el)))
    right=normalized(view.cross(Z))
    up=right.cross(view)
    ax=np.array(right*cos(roll)+up*sin(roll))
    ay=np.array(up*cos(roll)-right*sin(roll))
    look=np.array(view)
    def screen(p):
        q=np.array(p)-[0,0,.8]
        d=dist+look@q
        return np.array([px+fl*(ax@q)/d,py-fl*(ay@q)/d])
    def drape(uv,y):
        u,v=uv
        system=np.array([fl*ax-(u-px)*look,fl*ay+(v-py)*look])
        rhs=np.array([(u-px)*dist,-(v-py)*dist])-system[:,1]*y
        x,z=np.linalg.solve(system[:,[0,2]],rhs)
        return (x,y,z+.8)
    anchors=[rest["CapeAnchor"+k] for k in ("Left","Center","Right")]
    garment=batches[GARMENTS["tee"]]
    shirt=BVHTree.FromPolygons(garment.v,garment.faces)
    camera=V((0,0,.8))-view*dist
    # Digitised cloth cross sections of rider_f06: the collar flares over the
    # left sleeve, a central ridge catches light, and the free edge curls downwind.
    folios=[
        [(313,74),(324,65),(342,53),(365,42),(386,38),(403,37),(419,34)],
        [(329,99),(347,91),(372,75),(395,59),(414,47),(430,36),(446,23)],
        [(352,122),(380,113),(405,95),(432,68),(452,42),(469,23),(486,17)],
        [(381,140),(411,132),(441,107),(464,72),(489,46),(516,31),(547,30)],
        [(413,149),(448,138),(479,107),(506,69),(535,47),(572,44),(622,55)],
        [(454,148),(487,132),(510,87),(539,54),(581,73),(628,108),(678,114)]]
    for j in range(rows):
        t=j/(rows-1)
        for i in range(cols):
            u=i/(cols-1)
            root=cubic(anchors,u)
            profile=[screen(root)]+[cubic(row,u) for row in folios]
            uv=cubic(profile,t)
            envelope=sin(pi*t)**.65
            y=root[1]-.730*t**.79+.068*sin(pi*2*u+5*t)*envelope-.057*u*t
            y+=envelope*(.054*sin(4.7*pi*u-5*t)+.024*sin(7.6*pi*u+2*t))
            p=V(drape(uv,y))
            if t<.58:
                ray=(p-camera).normalized()
                hit=shirt.ray_cast(camera,ray,(p-camera).length+.013)[0]
                if hit is not None:
                    p=hit-ray*.013
            verts.append(p)
            if i and j:
                k=j*cols+i
                faces.append((k-cols-1,k-1,k,k-cols))
    mesh=bpy.data.meshes.new("Review cloth")
    mesh.from_pydata(verts,[],faces)
    mesh.materials.append(cape)
    ob=bpy.data.objects.new("Review cloth",mesh)
    bpy.context.collection.objects.link(ob)
    for p in mesh.polygons:
        p.use_smooth=True
    hem=ob.modifiers.new("Bound hem thickness","SOLIDIFY")
    hem.thickness=.002
    return ob


def light(name,kind,point,aim,energy,color,size):
    data=bpy.data.lights.new(name,kind)
    data.energy=energy
    data.color=color
    if kind=="AREA":
        data.shape="DISK"
        data.size=size
    else:
        data.angle=size
    ob=bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(ob)
    ob.location=point
    ob.rotation_euler=(V(aim)-ob.location).to_track_quat("-Z","Y").to_euler()
    return ob


def stage():
    s=bpy.context.scene
    s.render.engine="CYCLES"
    enabled=optix(s)
    s.cycles.samples=32
    s.cycles.use_denoising=True
    s.cycles.max_bounces=12
    s.cycles.glossy_bounces=8
    s.cycles.transmission_bounces=8
    s.cycles.transparent_max_bounces=32
    s.render.threads_mode="FIXED"
    s.render.threads=5
    s.render.image_settings.file_format="PNG"
    s.render.image_settings.color_mode="RGB"
    s.render.resolution_percentage=100
    s.view_settings.view_transform="Standard"
    s.world=bpy.data.worlds.new("Review skylight")
    s.world.use_nodes=True
    bg=s.world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value=(.095,.17,.69,1)
    bg.inputs[1].default_value=.32
    key=light("High afternoon sun","SUN",(.60,-.45,.66),(0,0,0),2.65,srgb("FFF9EC"),.035)
    light("Broad sky","AREA",(-2.4,-2.6,3.4),(0,0,.85),38,(.43,.55,1),3)
    light("Sun bounce","AREA",(2.3,.9,2.6),(0,0,.95),58,(1,.86,.64),2)
    s.view_settings.look="None"
    s.view_settings.exposure=-.42
    bpy.ops.mesh.primitive_plane_add(size=180,location=(0,0,-.0008))
    floor=bpy.context.object
    studio=material("Review studio","B9C6CF",0,.84)
    meadow=material("Review meadow","6D9034",0,.96)
    nt=meadow.node_tree
    tex=nt.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value=3.2
    tex.inputs["Detail"].default_value=4
    tc=nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"],tex.inputs[0])
    ramp=nt.nodes.new("ShaderNodeValToRGB")
    for el,h in zip(ramp.color_ramp.elements,["36551C","8EAE42"]):
        el.color=(*srgb(h),1)
    nt.links.new(tex.outputs["Fac"],ramp.inputs[0])
    bounce=nt.nodes.new("ShaderNodeMixRGB")
    bounce.inputs[1].default_value=(.065,.092,.14,1)
    paths=nt.nodes.new("ShaderNodeLightPath")
    nt.links.new(paths.outputs["Is Camera Ray"],bounce.inputs[0])
    nt.links.new(ramp.outputs[0],bounce.inputs[2])
    nt.links.new(bounce.outputs[0],nt.nodes.get("Principled BSDF").inputs["Base Color"])
    floor.data.materials.append(meadow)
    cam=bpy.data.objects.new("Review camera",bpy.data.cameras.new("Review camera"))
    bpy.context.collection.objects.link(cam)
    s.camera=cam
    return s,cam,floor,studio,key,enabled


def place_camera(cam,pos,target,scale,roll=0):
    cam.location=V(pos)
    cam.rotation_mode="QUATERNION"
    rot=(V(target)-cam.location).to_track_quat("-Z","Y")
    cam.rotation_quaternion=rot@Quaternion(Z,roll)
    cam.data.shift_x=cam.data.shift_y=0
    cam.data.type="ORTHO"
    cam.data.ortho_scale=scale


def hair_portraits(s,cam,floor,key,output):
    from anatomy import NECK, turn
    # Level these orthographic views with the posed head so the brow, ears
    # and neck occupy the same plane as the four painted references.
    orientation=turn(15)
    target=rest["Head"]+orientation@(V((0,.003,1.567))-NECK)
    up=orientation@Z
    floor.hide_render=True
    s.render.film_transparent=True
    s.render.image_settings.color_mode="RGBA"
    s.cycles.samples=192
    s.cycles.adaptive_threshold=.012
    s.cycles.use_denoising=True
    s.world.node_tree.nodes.get("Background").inputs[0].default_value=(.69,.66,.62,1)
    s.world.node_tree.nodes.get("Background").inputs[1].default_value=.68
    s.view_settings.view_transform="Khronos PBR Neutral"
    s.view_settings.exposure=-.30
    key.data.energy=.75
    key.data.angle=.30
    light("Portrait softbox","AREA",(-.55,.9,2.25),target,24,(1,.97,.93),.63)
    light("Hair edge light","AREA",(.4,-.65,2.2),target,11,(1,.91,.77),.75)
    from mathutils import Matrix
    frames={}
    for name,angle,scale,size in (("front",0,.38,640),("profile",-90,.38,640),("nape",180,.38,640),
                                  ("threequarter",-39,.38,640),("measure_front",0,.27,1000),("measure_profile",-90,.27,1000)):
        az=math.radians(angle)
        direction=orientation@V((sin(az),cos(az),0))
        aim=target if scale>.3 else target+up*-.022
        place_camera(cam,aim+direction*.9,aim,scale)
        # Preserve the tilted local vertical for the two oblique views too.
        right=up.cross(direction).normalized()
        cam.rotation_quaternion=Matrix((right,up,direction)).transposed().to_quaternion()
        s.render.resolution_x=s.render.resolution_y=size
        s.render.filepath=str(output/("head_"+name+".png"))
        bpy.ops.render.render(write_still=True)
        frames[name]={"aim":list(aim),"right":list(right),"up":list(up),"scale":scale,"size":size}
    return frames


def reviews(output):
    from groom_review import shade_groom
    # Cycles draws the exported ribbons as the curves they stand for.
    strands=shade_groom(bpy.data.objects[HAIR],bpy.data.objects["Rider_HairCap"],output/GLB.name)
    cloth=preview_cape()
    s,cam,floor,studio,key,devices=stage()
    with tempfile.TemporaryDirectory(dir=HERE,prefix=".rider-review-") as tmp:
        tmp=Path(tmp)
        def render(name,size):
            s.render.resolution_x,s.render.resolution_y=size
            s.render.filepath=str(tmp/(name+".png"))
            bpy.ops.render.render(write_still=True)
        # Perspective solved from the f06 axles, wheel silhouettes, grip, saddle and crown.
        az,el,roll,dist,fl,px,py=FOLLOW
        forward=V((sin(az)*cos(el),cos(az)*cos(el),-sin(el)))
        target=V((0,0,.8))
        place_camera(cam,target-dist*forward,target,1,roll)
        cam.data.type="PERSP"
        cam.data.sensor_fit="HORIZONTAL"
        cam.data.sensor_width=36
        cam.data.lens=36*fl/750
        cam.data.shift_x=(375-px)/750
        cam.data.shift_y=(py-375)/750
        render("follow",(750,750))
        cloth.hide_render=True
        floor.material_slots[0].material=studio
        bpy.context.scene.world.node_tree.nodes.get("Background").inputs[0].default_value=(.29,.42,.83,1)
        key.data.angle=.21
        for name,pos,target,scale in [
                ("rear",(-2.0,-3.3,1.75),(0,-.01,.87),2.02),
                ("side",(4,0,1.34),(0,0,.87),2.10),
                ("front",(1.95,3.75,1.86),(0,0,.87),2.02),
                ("drive",(2.65,.81,1.12),(.02,-.16,.34),1.02),
                ("portrait",(.66,1.31,1.72),(0,.166,1.601),.605)]:
            place_camera(cam,pos,target,scale)
            if name=="portrait":
                s.cycles.samples=96
                s.cycles.use_denoising=False
            render(name,(700,760) if name in ("rear","side","front") else (1056,566))
        s.cycles.samples=64
        s.cycles.use_denoising=True
        for name,pos,target,scale in [
                ("cloth_rear",(-1.25,-2.9,2.75),(0,-.10,1.03),1.12),
                ("cloth_side",(4,-.1,1.08),(0,-.06,.98),1.22),
                ("cloth_front",(1.75,3.0,1.75),(0,-.04,1.02),1.12),
                ("cloth_detail",(1.9,-2.3,1.45),(.07,-.17,.80),.74)]:
            place_camera(cam,pos,target,scale)
            render(name,(900,900))
        frames=hair_portraits(s,cam,floor,key,tmp)
        (tmp/"face.json").write_text(json.dumps({"frames":frames,**FACE}),encoding="utf-8")
        # Pillow runs in system Python. Blender's bundled Python needs only numpy.
        assemble = """
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import sys
tmp, target, ref, head_ref=map(Path,sys.argv[1:5])
tag=sys.argv[5]
def image(name):
    return Image.open(tmp/(name+'.png')).convert('RGB')
cmp=Image.new('RGB',(1500,750))
cmp.paste(Image.open(ref).convert('RGB'),(0,0))
cmp.paste(image('follow'),(750,0))
cmp.save(target/('review_compare_'+tag+'.png'))
w=700
paper=Image.new('RGB',(2124,1338),(235,239,242))
draw=ImageDraw.Draw(paper)
try:
    font=ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf',19)
except OSError:
    font=ImageFont.load_default(size=19)
for name, label, x, y in [('rear','Rear three-quarter',0,0),('side','Drive side',w+12,0),
    ('front','Front three-quarter',(w+12)*2,0),('drive','Drivetrain and boots',0,772),
    ('portrait','Hair and face',1068,772)]:
    paper.paste(image(name),(x,y))
    draw.text((x+18,y+14),label,font=font,fill=(35,49,62),stroke_width=1,stroke_fill=(215,223,228))
paper.save(target/('review_turnaround_'+tag+'.png'))
cloth=Image.new('RGB',(1812,1812),(235,239,242))
draw=ImageDraw.Draw(cloth)
for k,(name,label) in enumerate([('cloth_rear','Rear three-quarter, chase angle'),('cloth_side','Drive side'),
        ('cloth_front','Front three-quarter'),('cloth_detail','Waist, seat and knee')]):
    x,y=k%2*912,k//2*912
    cloth.paste(image(name),(x,y))
    draw.text((x+18,y+14),label,font=font,fill=(35,49,62),stroke_width=1,stroke_fill=(215,223,228))
cloth.save(target/('review_clothes_'+tag+'.png'))
plate=Image.open(head_ref).convert('RGB')
tile=640
pairs=Image.new('RGB',(tile*4,tile*2+72),(205,205,204))
draw=ImageDraw.Draw(pairs)
for i,(view,label) in enumerate([('front','Front'),('profile','Left profile'),
                                 ('nape','Rear nape'),('threequarter','Front three-quarter')]):
    cx=i%2*512
    cy=i//2*512
    x=i%2*tile*2
    y=i//2*(tile+36)
    ref_tile=plate.crop((cx,cy,cx+512,cy+512)).resize((tile,tile),Image.Resampling.LANCZOS)
    pairs.paste(ref_tile,(x,y+36))
    portrait=Image.open(tmp/('head_'+view+'.png')).convert('RGBA')
    pairs.paste(portrait,(x+tile,y+36),portrait)
    draw.text((x+14,y+5),label+'  /  Reference',font=font,fill=(39,40,42))
    draw.text((x+tile+14,y+5),label+'  /  rider_bike_'+tag+'.glb · Cycles',font=font,fill=(39,40,42))
pairs.save(target/('review_face_hair_'+tag+'.png'))
# Measurement sheet: landmarks from the mesh, projected into two orthographic portraits.
import json, math
data=json.loads((tmp/'face.json').read_text())
marks, ratios, ideals = data['landmarksBlender'], data['ratios'], data['forumIdealRanges']
small=ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf',17)
def project(view,p,mirror=1):
    f=data['frames'][view]
    d=[(p[0]*mirror if k==0 else p[k])-f['aim'][k] for k in range(3)]
    u=sum(a*b for a,b in zip(d,f['right'])); v=sum(a*b for a,b in zip(d,f['up']))
    return (f['size']*(.5+u/f['scale']),f['size']*(.5-v/f['scale']))
sheet=Image.new('RGB',(2000+560,1000),(236,238,240))
def on_grey(name):
    im=Image.open(tmp/name).convert('RGBA')
    back=Image.new('RGBA',im.size,(205,205,204,255)); back.alpha_composite(im)
    return back.convert('RGB')
front=on_grey('head_measure_front.png'); side=on_grey('head_measure_profile.png')
for im,view in ((front,'measure_front'),(side,'measure_profile')):
    d=ImageDraw.Draw(im)
    P=lambda name,mirror=1: project(view,marks[name],mirror)
    def seg(a,b,colour,width=2): d.line([a,b],fill=colour,width=width)
    def dot(a,colour=(255,255,255)): d.ellipse([a[0]-3,a[1]-3,a[0]+3,a[1]+3],fill=colour,outline=(20,20,20))
    cyan,lime,rose,gold,white=(0,220,255),(120,255,90),(255,90,140),(255,210,60),(255,255,255)
    if view=='measure_front':
        seg(P('zygion',-1),P('zygion'),cyan); seg(P('jawWidth',-1),P('jawWidth'),lime)
        seg(P('pupil',-1),P('pupil'),gold)
        for side_ in (-1,1):
            seg(P('medialCanthus',side_),P('lateralCanthus',side_),rose)
            a=P('medialCanthus',side_); seg(a,(P('lateralCanthus',side_)[0],a[1]),white,1)
        x0,x1=P('zygion',-1)[0],P('zygion')[0]
        for name,colour in (('trichion',white),('brow',cyan),('nasion',gold),('subnasale',white),('labraleSuperius',cyan),('stomion',rose),('menton',white)):
            y=P(name)[1]; seg((x0-18,y),(x1+18,y),colour,1); d.text((x1+24,y-11),name,font=small,fill=(20,24,30))
        seg(P('alare',-1),P('alare'),gold); seg(P('cheilion',-1),P('cheilion'),rose)
        seg(P('gonion',-1),P('menton'),lime,1); seg(P('gonion'),P('menton'),lime,1)
        for n in ('zygion','jawWidth','alare','cheilion','pupil','gonion'):
            dot(P(n)); dot(P(n,-1))
    else:
        for a,b,colour in (('glabella','nasion',gold),('nasion','pronasale',gold),
                           ('subnasale','labraleSuperius',rose),('condyle','gonion',lime),('gonion','menton',lime),
                           ('pronasale','pogonion',cyan)):
            seg(P(a),P(b),colour)
        a=P('subnasale'); seg((a[0],a[1]-40),(a[0],P('menton')[1]+20),white,1)
        seg(P('columella'),P('subnasale'),rose)
        for n in ('glabella','nasion','pronasale','subnasale','labraleSuperius','stomion','labraleInferius','sulcus','pogonion','menton','gonion','condyle'):
            dot(P(n)); d.text((P(n)[0]+8,P(n)[1]-10),n,font=small,fill=(20,24,30))
sheet.paste(front,(0,0)); sheet.paste(side,(1000,0))
d=ImageDraw.Draw(sheet)
d.text((2020,24),'Face ratios  /  measured on the mesh',font=font,fill=(30,34,40))
d.text((2020,52),'ideal = looksmax.org ratio threads',font=small,fill=(90,96,104))
y=96
for name,value in ratios.items():
    lo,hi=ideals[name]; ok=lo<=value<=hi
    d.rectangle([2020,y+4,2032,y+16],fill=(60,170,90) if ok else (220,150,40))
    d.text((2042,y-2),name,font=small,fill=(30,34,40))
    d.text((2330,y-2),f'{value:g}',font=small,fill=(30,34,40))
    d.text((2420,y-2),f'{lo:g} to {hi:g}',font=small,fill=(110,116,124))
    y+=30
sheet.save(target/('review_face_metrics_'+tag+'.png'))
"""
        subprocess.run([shutil.which("python"),"-c",assemble,str(tmp),str(output),str(REFERENCE),
                        str(HERE/"refs/rider_hair_closeup.png"),PASS],check=True)
    return {"engine":"Cycles","device":"OptiX","hardware":devices,"samples":32,"portraitSamples":96,
            "hairComparison":{"reference":"rider_hair_closeup.png","samples":192,"tilePixels":640,
                              "shader":"Cycles Principled Hair BSDF (Chiang) on curves rebuilt from the exported ribbons",
                              "strands":strands,
                              "viewAzimuthDegrees":[0,-90,180,-39]},
            "sunDirectionBlender":vec(normalized((.60,-.45,.66))),
            "reference":REFERENCE.name,"comparisonCamera":{"azimuthDegrees":math.degrees(az),
            "elevationDegrees":math.degrees(el),"rollDegrees":math.degrees(roll),
            "focalLengthPx":fl,"principalPointPx":[px,py],"fit":"single-image landmark estimate"}}


def publish(source,target):
    """Move a finished file into place. Scanners and viewers hold Windows files briefly."""
    import time
    for attempt in range(40):
        try:
            source.replace(target)
            return
        except PermissionError:
            time.sleep(.5)
    shutil.copyfile(source,target)


def build(work):
    path=work/GLB.name
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name,(h,m,r) in PALETTE.items():
        materials[name]=material(name,h,m,r)
    rig()
    wheels()
    frame()
    drive()
    anatomy = build_character(Path(__file__).with_name("base_male_cc0.blend"),
                             rest, sockets, GRIPS, batches[SOFT], batches["Head"],
                             {kind:batches[name] for kind,name in GARMENTS.items()},
                             batches[HAIR],batches["Rider_HairCap"],saddle_form())
    boots()
    create_meshes()
    stats,bake_info=export_and_verify(path)
    leg=stats["rig"]["limbs"]["Left"]
    direction=rest["Head"]-rest["Pelvis"]
    stats["bikeFit"]={"saddleRiseMetres":SADDLE_RISE,"spineForwardDegrees":math.degrees(math.atan2(direction.y,direction.z)),
        "leftPedalClock":"5:30","rightPedalClock":"11:30",
        "restLeftLegExtension":(rest["BootL"]-rest["ThighL"]).length/(leg["thigh"]+leg["shin"])}
    ankle_bdc=BB+V((-.133,-.080,.081-.17))
    stats["bikeFit"]["bottomDeadCenterLegExtension"]=(rest["ThighL"]-ankle_bdc).length/(leg["thigh"]+leg["shin"])
    stats["surfaceMapBake"]=bake_info
    reach = subprocess.run([shutil.which("node"),str(HERE/"verify_reach.mjs"),str(path)],
                           input=json.dumps(stats),text=True,capture_output=True)
    if reach.returncode:
        raise RuntimeError(reach.stderr)
    stats["verification"]["jointReach"] = json.loads(reach.stdout)
    stats["anatomy"]=anatomy
    FACE.update(anatomy["face"])
    stats["reviews"]=reviews(work)
    (work/f"stats_{PASS}.json").write_text(json.dumps(stats,indent=2)+"\n",encoding="utf-8")
    for name in (f"review_compare_{PASS}.png",f"review_turnaround_{PASS}.png",f"review_face_hair_{PASS}.png",
                 f"review_clothes_{PASS}.png",f"review_face_metrics_{PASS}.png",f"stats_{PASS}.json",GLB.name):
        publish(work/name,HERE/name)
    print("Verified rider, bike, soft skin and three review sheets.",flush=True)


def main():
    with tempfile.TemporaryDirectory(dir=HERE,prefix=".rider-build-") as tmp:
        build(Path(tmp))


if __name__=="__main__":
    main()

