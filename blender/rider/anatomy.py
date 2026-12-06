"""Fit Blender Studio's CC0 realistic male to the bicycle.

The sculpt face sets identify sewn anatomical boundaries and the three phalanges
of each finger. All construction below uses metres in the standing mesh. A
temporary Blender armature bends the dressed figure with dual-quaternion skinning.
The riding pose becomes the neutral bind of the smaller runtime skeleton.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import acos, atan2, cos, degrees, exp, pi, radians, sin, sqrt


import bpy
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

V = Vector
X, Y, Z = V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1))
ZERO = V((0, 0, 0))
PEL = V((0, -.022, .856))
WAIST = V((0, -.019, 1.035))
NECK = V((0, -.018, 1.433))
WHITE, SKIN, HAIR = "Rider_SuitWhite", "Rider_Skin", "Rider_Hair"
PAPER = (1., 1., 1.)


def clamp(t):
    return min(1., max(0., t))


def smooth(t):
    t = clamp(t)
    return t*t*(3-2*t)


def turn(deg):
    return Matrix.Rotation(radians(-deg), 3, 'X')


def cycling_stance():
    pelvis = V((0, -.220, 1.039))
    waist = pelvis + turn(30) @ (WAIST-PEL)
    neck = waist + turn(45) @ (NECK-WAIST)
    joints = {"Pelvis": pelvis, "Torso": waist, "Head": neck}
    for s, tag in [(-1, "L"), (1, "R")]:
        sh = V((s*.167, -.042, 1.348))
        joints["UpperArm"+tag] = waist + turn(45) @ (sh-WAIST)
    return joints


def basis(axis, cross):
    axis = axis.normalized()
    side = (cross - axis*cross.dot(axis)).normalized()
    return Matrix((side, axis, side.cross(axis))).transposed()


def fit(a, b, dest, end, cross=X, new_cross=X):
    axis, out = b-a, end-dest
    scale = Matrix.Diagonal(V((1, out.length/axis.length, 1)))
    linear = basis(out, new_cross) @ scale @ basis(axis, cross).transposed()
    result = linear.to_4x4()
    result.translation = dest-linear@a
    return result


class Skeleton:
    """Standing anatomical bind with three poses on one armature.

    ``pose(1)`` is the cycling stance. ``pose(0)`` keeps every limb's fitted
    length and places the pelvis on the saddle, yet leaves the joints in a
    relaxed pattern stance with the arms and legs slightly abducted. Garments
    are cut there and follow the interpolated joints into the riding pose.
    """
    # Abduction of the pattern stance about the forward axis, in degrees.
    SPREAD = {"UpperArmL": 41, "UpperArmR": -41, "ThighL": 7, "ThighR": -7}

    def __init__(self):
        self.segments = {}
        self.transforms = {}
        self.runtime = {}
        self.arm = None

    def add(self, name, parent, a, b, dest, end, cross=X, new_cross=X, runtime=None):
        self.segments[name] = (parent, a, b)
        self.transforms[name] = fit(a, b, dest, end, cross, new_cross)
        self.runtime[name] = runtime or name

    def armature(self):
        if self.arm:
            return self.arm
        data = bpy.data.armatures.new("Standing anatomical bind")
        arm = bpy.data.objects.new(data.name, data)
        bpy.context.collection.objects.link(arm)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode='EDIT')
        for name, (parent, a, b) in self.segments.items():
            bone = data.edit_bones.new(name)
            bone.head, bone.tail = a, b
            if parent:
                bone.parent = data.edit_bones[parent]
            bone.inherit_scale = 'NONE'
        bpy.ops.object.mode_set(mode='OBJECT')
        for name, transform in self.transforms.items():
            pb = arm.pose.bones[name]
            pb.matrix = transform @ pb.bone.matrix_local
            bpy.context.view_layer.update()
        self.target, self.start = {}, {}
        for name in self.segments:
            pb = arm.pose.bones[name]
            self.target[name] = pb.matrix_basis.decompose()
            at_rest = pb.bone.matrix_local.to_quaternion()
            spread = Quaternion(Y, radians(self.SPREAD.get(name, 0)))
            self.start[name] = at_rest.conjugated() @ spread @ at_rest
        self.arm = arm
        return arm

    def pose(self, t, upright=False):
        arm = self.armature()
        for name, (parent, _, _) in self.segments.items():
            loc, rot, scale = self.target[name]
            if parent:
                basis = Matrix.LocRotScale(loc, self.start[name].slerp(rot, t), scale)
            else:
                basis = Matrix.Identity(4) if upright else Matrix.LocRotScale(loc, rot, scale)
            arm.pose.bones[name].matrix_basis = basis
        bpy.context.view_layer.update()

    def skinning(self):
        """Armature-space matrix of every bone relative to its bind."""
        arm = self.armature()
        return {name: arm.pose.bones[name].matrix @ arm.pose.bones[name].bone.matrix_local.inverted()
                for name in self.segments}

    def joint(self, name, tail=False):
        pb = self.armature().pose.bones[name]
        return (pb.tail if tail else pb.head).copy()

    def skinned(self, name, points, faces, weights, anatomical=True):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(points, [], faces)
        mesh.update()
        ob = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(ob)
        groups = {n: ob.vertex_groups.new(name=n) for n in self.segments}
        for i, w in enumerate(weights):
            for bone, value in w.items():
                groups[bone].add([i], value, 'REPLACE')
        modifier = ob.modifiers.new("Pose dressed anatomy", 'ARMATURE')
        modifier.object = self.armature()
        modifier.use_deform_preserve_volume = anatomical
        if anatomical:
            hip = ob.vertex_groups.new(name="Hip flexion correction")
            for i, p in enumerate(points):
                influence = smooth((p.z-.64)/.14)*smooth((1.055-p.z)/.13)
                if influence:
                    hip.add([i], influence, 'REPLACE')
            correction = ob.modifiers.new("Pelvis and thigh volume", "CORRECTIVE_SMOOTH")
            correction.vertex_group = hip.name
            correction.smooth_type = "LENGTH_WEIGHTED"
            correction.iterations = 9
            correction.factor = .62
            correction.use_pin_boundary = True
        return ob

    @staticmethod
    def read(ob):
        deps = bpy.context.evaluated_depsgraph_get()
        return [v.co.copy() for v in ob.evaluated_get(deps).data.vertices]

    @staticmethod
    def discard(ob):
        mesh = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.meshes.remove(mesh)

    def evaluate(self, layers, t=1, upright=False):
        self.pose(t, upright)
        ob = self.skinned("Dressed standing figure", [v.p for v in layers.vertices],
                          [f for f, _ in layers.faces], [v.w for v in layers.vertices])
        result = self.read(ob)
        self.discard(ob)
        return result

    def dispose(self):
        if self.arm:
            data = self.arm.data
            bpy.data.objects.remove(self.arm, do_unlink=True)
            bpy.data.armatures.remove(data)
            self.arm = None


# Stylised hero eye, in millimetre-scale metres about its centre. ``e`` runs
# from the nose toward the temple and ``v`` is up. The eye is long and narrow
# with the outer corner well above the tear duct, and both lids cut the iris.
EYE_X, EYE_Z = .0347, 1.5770
EYE_INNER, EYE_OUTER = (-.0140, -.0016), (.0147, .0022)
EYE_UPPER, EYE_LOWER = .0065, .0049
EYE_DEPTH = .0960
IRIS, PUPIL = .0078, .0031
IRIS_LIFT = .0016


def eye_lids(s):
    """Upper and lower lid margins at fraction ``s`` from the tear duct to the outer corner."""
    e = EYE_INNER[0]+(EYE_OUTER[0]-EYE_INNER[0])*s
    base = EYE_INNER[1]+(EYE_OUTER[1]-EYE_INNER[1])*s
    arch = max(0., 4*s*(1-s))
    return (e, base+EYE_UPPER*arch**.60*(1+.30*(.42-s)), base-EYE_LOWER*arch**.74*(1+.26*(s-.5)))


def eye_outline(count=120):
    half = count//2
    upper = [eye_lids(k/half)[:2] for k in range(half+1)]
    lower = [(eye_lids(k/half)[0], eye_lids(k/half)[2]) for k in range(half-1, 0, -1)]
    return upper+lower


OUTLINE = sorted((atan2(v, e), sqrt(e*e+v*v)) for e, v in eye_outline())


def periodic(table, angle):
    """Interpolate a sorted (angle, value...) table around the circle."""
    angle = (angle+pi) % (2*pi)-pi
    lo, hi = table[-1], table[0]
    for k, row in enumerate(table):
        if row[0] >= angle:
            hi, lo = row, table[k-1]
            break
    a0, a1 = lo[0], hi[0]
    if a0 > a1:
        a0 -= 2*pi
        if angle > a1:
            angle -= 2*pi
    t = (angle-a0)/(a1-a0) if a1 > a0 else 0.
    return tuple(x+(y-x)*t for x, y in zip(lo[1:], hi[1:]))


def cornea(e, v):
    """Forward position of the eye's surface. The temple side falls away with the skull."""
    return EYE_DEPTH-.25*e-20*e*e-24*v*v


NOSE_DROP, CHIN_SHARE = .0068, 1.14
# Designed mandible in the standing head frame, as (forward, height).
GONION, MENTON = (.012, 1.4980), (.096, 1.4640)
CONDYLE = (-.001, 1.5560)


def jaw_border(y):
    """Height of the mandibular border between the angle and the chin."""
    t = min(1., max(0., (y-GONION[0])/(MENTON[0]-GONION[0])))
    return GONION[1]+(MENTON[1]-GONION[1])*t-.0035*sin(pi*t)


def stylise(p, eyes):
    """Reshape the scanned adult face into a sharp, handsome, stylised hero.

    ``eyes`` holds, for each side, the scanned lid opening as (angle, radius,
    depth) about its centre. Everything is a smooth field over the front of
    the standing head. The cranium, ears and nape keep their scanned form.
    """
    x, y, z = p
    if z < 1.36 or (y < -.035 and z > 1.47):
        return p
    side = 1 if x > 0 else -1
    front = smooth((y-.020)/.045)
    # Larger, lower, almond eyes. Lids are carried outward with the opening and
    # brought to the surface of the new eye so that no socket shadow remains.
    centre_x, centre_z = eyes["centre"]
    e, v = side*x-centre_x, z-centre_z
    r = sqrt(e*e+v*v)
    if r < .040 and y > .055 and r > 1e-6:
        angle = atan2(v, e)
        scanned, depth = periodic(eyes["loop"], angle)
        target, = periodic(OUTLINE, angle)
        reach = 1-smooth((r-scanned)/.024) if r > scanned else 1.
        grown = r*target/scanned if r <= scanned else r+(target-scanned)*reach
        ne = (EYE_X-centre_x)*reach+grown*cos(angle)
        nv = (EYE_Z-centre_z)*reach+grown*sin(angle)
        x, z = side*(centre_x+ne), centre_z+nv
        # Simple lids: a thin shell that leaves the surface of the eye exactly on
        # the drawn outline and thickens into the brow and cheek.
        opening = grown/target
        le, lv = side*x-EYE_X, z-EYE_Z
        if opening < 1:
            y = cornea(le, lv)-.0014
        else:
            shell = cornea(le, lv)+.0005+.0050*(1-exp(-(opening-1)/.24))
            y += (shell-y)*(1-smooth((opening-1.10)/.85))
    ax = abs(x)
    # Clean brow plane: soften the scanned ridge but keep a masculine shelf over the eyes.
    y -= .0016*exp(-((z-1.598)/.0115)**2)*smooth((ax-.006)/.012)*smooth((.070-ax)/.02)*front
    y += .0040*exp(-((z-1.598)/.009)**2)*exp(-(x/.018)**2)*front
    # Slender straight nose with a small crisp tip and narrow wings.
    nose = exp(-(x/.034)**2)*exp(-((z-1.537)/.021)**2)*smooth((y-.092)/.016)
    bridge = exp(-(x/.020)**2)*smooth((z-1.552)/.012)*smooth((1.596-z)/.012)*smooth((y-.092)/.012)
    x *= 1-.46*nose-.16*bridge
    tip = exp(-(x/.011)**2)*exp(-((z-1.546)/.009)**2)*smooth((y-.112)/.012)
    z -= .0060*tip
    y -= .0022*nose*(1-tip)
    # Calm, narrower mouth with flatter lips and corners that do not droop.
    mouth = exp(-(x/.038)**2)*exp(-((z-1.508)/.015)**2)*smooth((y-.085)/.02)
    x *= 1-.02*mouth
    lips = exp(-(x/.024)**2)*smooth((y-.100)/.012)
    y -= .0012*lips*exp(-((z-1.5075)/.0125)**2)
    z += .0021*exp(-((ax-.022)/.008)**2)*exp(-((z-1.508)/.009)**2)*front
    # Defined cheekbones over a lean cheek, and a jaw that runs wide to its
    # angle before turning in to a broad, forward chin.
    hollow = exp(-((z-1.522)/.017)**2)*smooth((ax-.034)/.020)*smooth((y-.015)/.045)
    x *= 1-.050*hollow
    taper = .12*smooth((1.508-z)/.050)
    hold = smooth((z-1.425)/.035)
    x *= 1-taper*hold*smooth((y+.065)/.105)
    chin = exp(-(x/.024)**2)*exp(-((z-1.468)/.017)**2)*smooth((y-.070)/.03)
    y += .0038*chin
    # A longer nose over a short philtrum, and a chin about twice the height
    # of that philtrum: the base of the nose comes down toward the mouth.
    z -= NOSE_DROP*exp(-(x/.030)**2)*smooth((1.582-z)/.032)*(1-smooth((1.531-z)/.013))*smooth((y-.085)/.015)
    if z < 1.508:
        lifted = 1.508-(1.508-z)*CHIN_SHARE if z > 1.455 else z+(1-CHIN_SHARE)*.053*smooth((z-1.390)/.065)
        z += (lifted-z)*smooth((y+.055)/.075)
    # A strong neck. It returns to the scanned trunk under the collar.
    neck = smooth((z-1.365)/.045)*smooth((1.482-z)/.030)*(1-front*smooth((z-1.455)/.02))
    x *= 1+.030*neck
    # Cut jawline: a firm mandibular border from the chin to the angle, the
    # soft tissue under it tucked up toward the throat, and a clean ramus.
    ax = abs(x)
    if 1.40 < z < 1.56 and y > -.045:
        side_face = smooth((ax-.014)/.022)
        # The border and the ramus meet at the angle. Blend them across it so
        # the corner of the jaw stays a clean turn.
        forward = smooth((y-GONION[0]+.006)/.014)
        below = jaw_border(y)-z
        under = smooth(below/.009)*(1-smooth((below-.016)/.034))
        ridge = exp(-(below/.0055)**2)
        behind = GONION[0]-(z-GONION[1])*.10-y
        tuck = smooth(behind/.008)*(1-smooth((behind-.014)/.024))*smooth((z-1.478)/.014)*smooth((1.534-z)/.014)
        x *= 1-forward*(.150*under-.050*ridge*smooth((MENTON[0]-.012-y)/.03))*side_face-(1-forward)*.085*tuck
        throat = under*(1-side_face)*smooth((y-.040)/.030)
        y -= .0105*throat
        z += .0030*throat
    return V((x, y, z))


class Base:
    def __init__(self, path):
        with bpy.data.libraries.load(str(path), link=False) as (src, dst):
            assert "GEO-body_male_realistic" in src.objects
            dst.objects = ["GEO-body_male_realistic"]
        ob = dst.objects[0]
        mesh = ob.data
        center = (min(v.co.x for v in mesh.vertices) + max(v.co.x for v in mesh.vertices))*.5
        scan = [V((center-v.co.x, -v.co.y, v.co.z)) for v in mesh.vertices]
        self.n = [V((-v.normal.x, -v.normal.y, v.normal.z)).normalized() for v in mesh.vertices]
        self.faces = [tuple(p.vertices) for p in mesh.polygons]
        self.sets = [v.value for v in mesh.attributes[".sculpt_face_set"].data]
        self.parts = defaultdict(set)
        self.incident = [Counter() for p in scan]
        self.neighbors = [set() for p in scan]
        for face, part in zip(self.faces, self.sets):
            self.parts[part].update(face)
            for i, j in zip(face, face[1:]+face[:1]):
                self.incident[i][part] += 1
                self.neighbors[i].add(j)
                self.neighbors[j].add(i)
        # The right lid opening, measured about its centre, serves both eyes.
        lids = sorted(i for i in self.parts[3] if len(self.incident[i]) > 1)
        cx = sum(scan[i].x for i in lids)/len(lids)
        cz = sum(scan[i].z for i in lids)/len(lids)
        loop = sorted((atan2(scan[i].z-cz, scan[i].x-cx), sqrt((scan[i].x-cx)**2+(scan[i].z-cz)**2), scan[i].y)
                      for i in lids)
        eyes = {"centre": (cx, cz), "loop": loop}
        self.p = [stylise(p, eyes) for p in scan]
        self.lids = {i for k in (2, 3) for i in self.parts[k] if len(self.incident[i]) > 1}
        self.refine()
        self.profile()
        self.body_tree = BVHTree.FromPolygons(self.p,self.faces)
        self.tree = BVHTree.FromPolygons(self.p, [f for f,k in zip(self.faces,self.sets)
                                                   if k in (1, 17, 22)])
        bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.meshes.remove(mesh)

    def refine(self):
        """Relax scanned pores, folds and creases on the front of the face into clean planes."""
        hold = {}
        for i, p in enumerate(self.p):
            if not (1.452 < p.z < 1.625 and p.y > .030) or i in self.lids or self.incident[i].keys() & {7, 8}:
                continue
            side = 1 if p.x > 0 else -1
            e, v = side*p.x-EYE_X, p.z-EYE_Z
            eye = smooth((sqrt(e*e+v*v)-.0125)/.008)
            lips = 1-smooth(1.6*exp(-(p.x/.034)**2)*exp(-((p.z-1.5090)/.011)**2))
            nostril = 1.
            edge = smooth((p.y-.030)/.025)*smooth((1.625-p.z)/.02)*smooth((p.z-1.452)/.012)
            hold[i] = .55*eye*lips*nostril*edge
        for _ in range(6):
            previous = list(self.p)
            for i, amount in hold.items():
                near = self.neighbors[i]
                centre = sum((previous[k] for k in near), ZERO.copy())/len(near)
                self.p[i] = previous[i].lerp(centre, amount)
        # Close the scanned nostrils into a soft underside for the nose.
        base = {i: .6*exp(-(self.p[i].x/.020)**2)*exp(-((self.p[i].z-1.5400)/.011)**2)*smooth((self.p[i].y-.096)/.010)
                for i in hold}
        base = {i: amount for i, amount in base.items() if amount > .03}
        for _ in range(12):
            previous = list(self.p)
            for i, amount in base.items():
                near = self.neighbors[i]
                centre = sum((previous[k] for k in near), ZERO.copy())/len(near)
                self.p[i] = previous[i].lerp(centre, amount)

    def midline(self):
        """Front silhouette of the face on the median plane, by millimetre of height."""
        skip = self.parts[7] | self.parts[8] | self.parts[2] | self.parts[3]
        line = {}
        for i, p in enumerate(self.p):
            if abs(p.x) < .006 and p.y > .06 and 1.44 < p.z < 1.66 and i not in skip:
                k = round(p.z*1000)
                line[k] = max(line.get(k, 0.), p.y)
        keys = sorted(line)
        return {k: line[k] if k in line else line[min(keys, key=lambda j: abs(j-k))]
                for k in range(keys[0], keys[-1]+1)}

    def profile(self):
        """Straight nasal dorsum from a set-back nasion to a refined, projecting tip."""
        line = self.midline()
        tip_k = max((k for k in line if 1535 <= k <= 1575), key=lambda k: line[k])
        nasion_k = min((k for k in line if tip_k+16 <= k <= 1598), key=lambda k: line[k])
        nasion = line[nasion_k]-.0058
        tip = line[tip_k]+.0034
        for i, p in enumerate(self.p):
            k = round(p.z*1000)
            if not (tip_k-12 <= k <= nasion_k+8) or p.y < .085 or abs(p.x) > .03:
                continue
            centre = exp(-(p.x/.0095)**2)
            if k >= tip_k:
                t = (k-tip_k)/(nasion_k-tip_k)
                target = tip+(nasion-tip)*min(1., t)+.0004*sin(pi*min(1., t))
                gain = centre*(1 if k <= nasion_k else 1-(k-nasion_k)/8)
            else:
                # Under the tip: carry the projection through the lobule and fade at the base.
                target = line[k]+.0034*(1-(tip_k-k)/12)**2
                gain = centre
            p.y += (target-line[k])*gain*smooth((p.y-.085)/.012)

    def seam(self, a, b):
        pts = self.parts[a] & self.parts[b]
        return sum((self.p[i] for i in pts), ZERO.copy())/len(pts)


def angle(a, vertex, b):
    """Angle at ``vertex`` in degrees."""
    u, w = (a-vertex).normalized(), (b-vertex).normalized()
    return degrees(acos(max(-1., min(1., u.dot(w)))))


# Ideal male ranges quoted on looksmax.org ratio threads, used to grade the face.
IDEALS = {"FWHR": (1.90, 2.06), "midfaceRatio": (.97, 1.05), "eyeSeparationRatio": (.45, .47),
          "canthalTiltDegrees": (4, 8), "eyeLengthToHeight": (2.5, 3.5), "bigonialToBizygomatic": (.80, .92),
          "chinToPhiltrum": (2.0, 2.5), "mouthToNoseWidth": (1.50, 1.62), "lowerThirdShare": (.33, .36),
          "gonialAngleDegrees": (112, 126), "nasofrontalAngleDegrees": (115, 135),
          "nasolabialAngleDegrees": (90, 105), "chinBehindSubnasaleMm": (-2, 4),
          "ramusToMandible": (.59, .78)}


def face_metrics(base):
    """Landmarks of the finished face in the standing head frame, and the ratios drawn from them."""
    P = base.p
    skip = base.parts[4] | base.parts[5] | base.parts[7] | base.parts[8] | base.parts[2] | base.parts[3]
    face = [P[i] for i in range(len(P)) if 1.44 < P[i].z < 1.66 and P[i].y > -.03 and i not in skip]
    line = {k: V((0, y, k/1000)) for k, y in base.midline().items()}

    def extreme(lo, hi, forward):
        span = [p for p in line.values() if lo <= p.z <= hi]
        return max(span, key=lambda p: p.y) if forward else min(span, key=lambda p: p.y)

    lips = [P[i] for i in base.parts[7] | base.parts[8] if len(base.incident[i]) > 1 and P[i].y > .090]
    seam = [p.z for p in lips if abs(p.x) < .010]
    stomion_z = sum(seam)/len(seam)
    tip = extreme(1.535, 1.575, True)
    nasion = extreme(tip.z+.016, 1.598, False)
    glabella = extreme(nasion.z+.004, 1.612, True)
    # Subnasale: the deepest point of the silhouette behind the chord from the
    # tip of the nose to the upper lip, where the columella meets the lip.
    lip_guess = extreme(stomion_z+.001, stomion_z+.012, True)
    chord = (lip_guess-tip).normalized()
    between = [p for p in line.values() if lip_guess.z < p.z < tip.z]
    subnasale = max(between, key=lambda p: ((p-tip)-chord*(p-tip).dot(chord)).length)
    upper_lip = extreme(stomion_z+.001, subnasale.z-.002, True)
    lower_lip = extreme(stomion_z-.011, stomion_z-.001, True)
    pogonion = extreme(MENTON[1]+.004, stomion_z-.016, True)
    sulcus = extreme(pogonion.z, lower_lip.z, False)
    menton = min((p for p in line.values() if p.z < pogonion.z and p.y > pogonion.y-.020), key=lambda p: p.z)
    stomion = V((0, min(upper_lip.y, lower_lip.y)-.001, stomion_z))
    columella = line[round((subnasale.z+.38*(tip.z-subnasale.z))*1000)]

    def widest(points):
        p = max(points, key=lambda p: abs(p.x))
        return V((abs(p.x), p.y, p.z))
    zygion = widest(p for p in face if 1.548 < p.z < 1.578 and p.y > -.005)
    gonion = widest(p for p in face if abs(p.y-GONION[0]) < .008 and abs(p.z-GONION[1]) < .006)
    condyle = V((gonion.x+.008, CONDYLE[0], CONDYLE[1]))
    jaw_width = widest(p for p in face if abs(p.z-GONION[1]) < .010 and p.y > -.005)
    # Alar base: outward across the wing of the nose, where its surface comes
    # down to within 3.5 mm of the level of the cheek beside it.
    across = {}
    for p in face:
        if subnasale.z+.002 < p.z < subnasale.z+.008 and abs(p.x) < .034:
            k = round(abs(p.x)*500)
            across[k] = max(across.get(k, 0.), p.y)
    cheek = sum(across[k] for k in across if k >= 13)/sum(1 for k in across if k >= 13)
    ks = sorted(k for k in across if k >= 4 and across[k] > cheek-.002)
    edge = ks[-1]/500
    for a0, a1 in zip(ks, ks[1:]):
        if across[a0] > cheek+.0035 >= across[a1]:
            edge = (a0+(a1-a0)*(across[a0]-cheek-.0035)/(across[a0]-across[a1]))/500
            break
    alare = V((edge, cheek+.0035, subnasale.z+.005))
    cheilion = widest(lips)
    inner = V((EYE_X+EYE_INNER[0], cornea(*EYE_INNER), EYE_Z+EYE_INNER[1]))
    outer = V((EYE_X+EYE_OUTER[0], cornea(*EYE_OUTER), EYE_Z+EYE_OUTER[1]))
    pupil = V((EYE_X-.0006, cornea(-.0006, IRIS_LIFT), EYE_Z+IRIS_LIFT))
    eye_height = max(up-down for _, up, down in (eye_lids(k/40) for k in range(41)))
    brow_z = BROW(.42)[1]-BROW(.42)[2]
    trichion = V((0, .094, 1.652))
    marks = {"trichion": trichion, "glabella": glabella, "nasion": nasion, "pronasale": tip, "columella": columella,
             "subnasale": subnasale, "labraleSuperius": upper_lip, "stomion": stomion, "labraleInferius": lower_lip,
             "sulcus": sulcus, "pogonion": pogonion, "menton": menton, "zygion": zygion, "gonion": gonion,
             "condyle": condyle, "jawWidth": jaw_width, "alare": alare, "cheilion": cheilion,
             "medialCanthus": inner, "lateralCanthus": outer, "pupil": pupil,
             "brow": V((EYE_X, glabella.y-.004, brow_z))}
    bizygomatic, bigonial = 2*zygion.x, 2*jaw_width.x
    ipd = 2*pupil.x
    flat = lambda p: V((0, p.y, p.z))
    ratios = {
        "FWHR": bizygomatic/(brow_z-upper_lip.z),
        "midfaceRatio": ipd/(nasion.z-upper_lip.z),
        "eyeSeparationRatio": ipd/bizygomatic,
        "canthalTiltDegrees": degrees(atan2(outer.z-inner.z, outer.x-inner.x)),
        "eyeLengthToHeight": (outer.x-inner.x)/eye_height,
        "bigonialToBizygomatic": bigonial/bizygomatic,
        "chinToPhiltrum": (stomion.z-menton.z)/(subnasale.z-stomion.z),
        "mouthToNoseWidth": cheilion.x/alare.x,
        "lowerThirdShare": (subnasale.z-menton.z)/(trichion.z-menton.z),
        "gonialAngleDegrees": angle(flat(condyle), flat(gonion), flat(menton)),
        "nasofrontalAngleDegrees": angle(glabella, nasion, tip),
        "nasolabialAngleDegrees": angle(columella, subnasale, upper_lip),
        "chinBehindSubnasaleMm": (subnasale.y-pogonion.y)*1000,
        "ramusToMandible": (flat(condyle)-flat(gonion)).length/(flat(gonion)-flat(menton)).length,
    }
    return marks, {k: round(v, 3) for k, v in ratios.items()}


def BROW(u):
    """Centre line, height and half thickness of the brow at fraction ``u`` from the bridge."""
    return (.0100+.0455*u, 1.5876+.0040*smooth(u/.60)-.0016*smooth((u-.72)/.28),
            (.00045+.0030*smooth(u/.10))*(1-.78*smooth((u-.48)/.52)))


def skeleton(base, rest, wrists, grips):
    sk = Skeleton()
    top = NECK + .22*Z
    sk.add("Pelvis", None, PEL, WAIST, rest["Pelvis"], rest["Torso"])
    sk.add("Torso", "Pelvis", WAIST, NECK, rest["Torso"], rest["Head"])
    sk.add("Head", "Torso", NECK, top, rest["Head"], rest["Head"]+turn(15)@(top-NECK))
    part_bone = {}
    for s, tag, upper, lower, palm, fingers, thigh, calf, foot in [
        (-1,"L",21,12,9,[80,76,72,68,64],24,15,14),
        (1,"R",20,11,10,[84,88,92,96,100],23,16,13)
    ]:
        sh = V((s*.167, -.042, 1.348))
        el, wr = base.seam(upper, lower), base.seam(lower, palm)
        hip = V((s*.091, PEL.y, PEL.z))
        knee, ankle = base.seam(thigh, calf), base.seam(calf, foot)
        th, sn, boot = ("Thigh"+tag, "Shin"+tag, "Boot"+tag)
        up, fore, twist, hand = ("UpperArm"+tag, "Forearm"+tag, "Twist"+tag, "Hand"+tag)
        sk.add(th, "Pelvis", hip, knee, rest[th], rest[sn])
        sk.add(sn, th, knee, ankle, rest[sn], rest[boot])
        sk.add(up, "Torso", sh, el, rest[up], rest[fore])
        g, wrist = grips[tag], wrists["wrist"+tag]
        roots = [base.seam(palm, k) for k in fingers]
        knuckle = sum(roots[1:], ZERO.copy())/4
        across = roots[4]-roots[1]
        outwards = V((s, -.08, .05))
        dest_knuckle = g+V((s*.001, .003, .024))
        sk.add(fore, up, el, wr, rest[fore], wrist)
        sk.add(twist, fore, el, wr, rest[fore], wrist, across, outwards, fore)
        sk.add(hand, twist, wr, knuckle, wrist, dest_knuckle, across, outwards, fore)
        part_bone.update({upper:up, lower:fore, palm:hand, thigh:th, calf:sn})
        for finger, (start, a) in enumerate(zip(fingers, roots)):
            b, c = base.seam(start, start+1), base.seam(start+1, start+2)
            tips = sorted((base.p[i] for i in base.parts[start+2]),key=lambda p:(p-c).length)
            d = sum(tips[-5:], ZERO.copy())/5
            pa = sk.transforms[hand]@a
            dx = pa.x-g.x
            if finger:
                # From the dorsal knuckle over the grip, curling toward the palm.
                pb = g+V((dx+s*.001, .024-.065*s*dx, .009+.047*s*dx))
                pc = g+V((dx+s*.002, .020-.065*s*dx, -.011+.047*s*dx))
                pd = g+V((dx+s*.001, .003-.065*s*dx, -.021+.047*s*dx))
            else:
                # Opposed thumb follows the near underside, clear of the index.
                pb = g+V((-s*.041, -.023, .000))
                pc = g+V((-s*.043, -.011, -.019))
                pd = g+V((-s*.040, .007, -.017))
            parent = hand
            for j, (startp, endp, dest, end) in enumerate(zip([a,b,c],[b,c,d],[pa,pb,pc],[pb,pc,pd])):
                name = f"{tag}Finger{finger}.{j}"
                # Cross-palm direction preserves the nail side throughout the curl.
                ref = across if finger else X
                sk.add(name,parent,startp,endp,dest,end,ref,outwards,fore)
                part_bone[start+j] = name
                parent = name
            part_bone[start+3] = parent
    return sk, part_bone


def normalize(weights, maximum=8):
    entries = sorted(((k,v) for k,v in weights.items() if v>.0001),key=lambda kv:-kv[1])[:maximum]
    total = sum(v for k,v in entries)
    return {k:v/total for k,v in entries}


def mix_weights(items):
    out = Counter()
    for w, factor in items:
        for name, value in w.items():
            out[name] += value*factor
    return normalize(out)


def anatomical_weights(base, parts, sk):
    weights = []
    for p, incident in zip(base.p, base.incident):
        contributions = []
        for k, count in incident.items():
            if k in (11,12):
                bone = parts[k]
                _, a, b = sk.segments[bone]
                along = (p-a).dot(b-a)/(b-a).length_squared
                t = smooth((along-.21)/.77)
                w = {bone:1-t, "Twist"+bone[-1]:t}
            elif k in parts:
                w = {parts[k]:1}
            elif k in (1,17,19):
                back = smooth((p.z-.948)/.168)
                neck = smooth((p.z-1.374)/.098)
                w = {"Pelvis":1-back, "Torso":back*(1-neck), "Head":neck}
            elif k == 18:
                w = {"Pelvis":1}
            else:
                w = {"Head":1} if p.z>1.4 else {"ShinL" if p.x<0 else "ShinR":1}
            contributions.append((w,count))
        weights.append(mix_weights(contributions))
    # Diffuse across connected edge loops, never between touching fingers or legs.
    for _ in range(6):
        next_weights = []
        for i, near in enumerate(base.neighbors):
            f = .54 if base.p[i].z>.91 or abs(base.p[i].x)<.26 else .30
            next_weights.append(mix_weights([(weights[i],1-f)]
                                + [(weights[k],f/len(near)) for k in near]))
        weights = next_weights
    return weights


@dataclass
class Point:
    p: Vector
    n: Vector
    w: dict

    def between(self, other, t):
        return Point(self.p.lerp(other.p,t), self.n.lerp(other.n,t).normalized(),
                     mix_weights([(self.w,1-t),(other.w,t)]))


class Layers:
    def __init__(self):
        self.vertices, self.colors, self.faces = [], [], []
        self.cache = {}

    def vertex(self, v, color, layer):
        key = (layer, tuple(round(c,7) for c in v.p), color)
        if key not in self.cache:
            self.cache[key] = len(self.vertices)
            self.vertices.append(v)
            self.colors.append(color)
        return self.cache[key]

    def face(self, ids, mat):
        ids = tuple(dict.fromkeys(ids))
        if len(ids)>2:
            self.faces.append((ids,mat))


def clip(points, field):
    out = []
    for a,b in zip(points[-1:]+points[:-1],points):
        fa,fb = field(a.p),field(b.p)
        if (fa<0) != (fb<0):
            if tuple(a.p)<tuple(b.p):
                out.append(a.between(b,fa/(fa-fb)))
            else:
                out.append(b.between(a,fb/(fb-fa)))
        if fb>=0:
            out.append(b)
    return out


def sleeve(p):
    """Standing distance along the upper arm, zero a hand's width inside the sleeve hem."""
    return (abs(p.x)-.167)*.45+(p.y+.042)*.027+(1.348-p.z)*.893-.105


def neck(p):
    """Positive on the skin that shows above the collar and a finger's width under it."""
    return p.z+.25*p.y-1.381


def ridge(x, width):
    return exp(-(x/width)**2)


def face_color(p, part):
    """Warm sunlit skin: peach over the cheeks, nose and ears, a soft natural lip."""
    x, y, z = p
    if part in (7, 8):
        return (.50, .27, .24)
    front = smooth((y-.045)/.035)
    lip = ridge(z-1.5078, .0085)*ridge(x, .026)*smooth((y-.098)/.012)
    line = ridge(z-(1.5082+.9*abs(x)*abs(x)/.02), .0016)*ridge(x, .023)*smooth((y-.098)/.010)
    cheek = ridge(abs(x)-.047, .024)*ridge(z-1.548, .022)*front
    nose = ridge(x, .016)*ridge(z-1.552, .020)*smooth((y-.098)/.014)
    ear = 1. if part in (4, 5) else 0.
    lid = 0.
    red = 1-.035*lip-.07*line-.012*lid
    green = .992-.150*lip-.20*line-.085*cheek-.060*nose-.070*ear-.030*lid
    blue = .985-.170*lip-.23*line-.095*cheek-.062*nose-.085*ear-.030*lid
    return (red, green, blue)


def exposed_skin(base, weights, skin_layer):
    """The head, the neck above the collar, and the arms from inside each sleeve."""
    pts = [Point(p, n, w) for p, n, w in zip(base.p, base.n, weights)]
    for f, k in zip(base.faces, base.sets):
        skin = None
        if k in (1, 17):
            skin = clip([pts[i] for i in f], neck)
        elif k in (20, 21):
            skin = clip([pts[i] for i in f], sleeve)
        elif k in (4, 5, 7, 8, 9, 10, 11, 12, 22) or k >= 64:
            skin = [pts[i] for i in f]
        if skin:
            ids = [skin_layer.vertex(v, face_color(v.p, k), "skin") for v in skin]
            skin_layer.face(ids, SKIN)


class HeadDetails:
    """Eyes, lashes and brows, built in the standing head frame on the stylised face."""
    WHITE_UV = (.004, .004)          # one flat texel of the weave map
    SWATCH_UV = (.5, .962)           # the paint swatch below the strand maps

    def __init__(self, base, matrix, batch):
        self.base,self.matrix,self.batch = base,matrix,batch

    def strip(self, rows, colors, mat, cyclic=False, uv=None):
        ids=[[self.batch.vertex(self.matrix@p, colors(j,i),None)
              for i,p in enumerate(row)] for j,row in enumerate(rows)]
        n=len(ids[0])
        base = self.SWATCH_UV if mat == HAIR else self.WHITE_UV
        for j,row in enumerate(ids):
            for i,index in enumerate(row):
                self.batch.uv[index] = uv(j,i) if uv else (base[0]+.002*i/n, base[1]+.002*j/len(ids))
        for a,b in zip(ids,ids[1:]):
            for i in range(n if cyclic else n-1):
                h=(i+1)%n
                self.batch.face((a[i],a[h],b[h],b[i]),mat)

    def facepoint(self,x,z):
        p,_,_,_=self.base.tree.ray_cast(V((x,.32,z)),-Y,.50)
        return p

    def features(self):
        trim="Bike_DarkTrim"
        for side in (-1,1):
            def point(e,v,lift=0):
                return V((side*(EYE_X+e),cornea(e,v)+lift,EYE_Z+v))
            n=64
            # The white runs under both lids. The lid opening alone cuts its outline.
            rim=[(1.22*r*cos(a),1.22*r*sin(a)) for a,r in
                 ((-2*pi*i/n,periodic(OUTLINE,-2*pi*i/n)[0]) for i in range(n))]
            centre=(-.0006,IRIS_LIFT)
            def ring(radius,lift=0):
                row=[]
                for e,v in rim:
                    de,dv=e-centre[0],v-centre[1]
                    reach=sqrt(de*de+dv*dv)
                    k=1. if radius is None else min(radius,reach*.992)/reach
                    row.append(point(centre[0]+de*k,centre[1]+dv*k,lift))
                return row
            def white(j,i):
                # A soft shadow under the upper lid keeps the eye from staring.
                shade=.5+.5*sin(-2*pi*i/n)
                return (1-.20*shade*(1-j),.985-.20*shade*(1-j),.965-.17*shade*(1-j))
            self.strip([ring(None),ring(IRIS)],white,WHITE,True)
            # Dark limbal ring, layered amber-chestnut stroma, umber pupil.
            def stroma(j,i):
                a=-2*pi*i/n
                low=.5-.5*sin(a)                     # 1 at the bottom of the iris
                fibre=.94+.06*cos(a*17)+.04*cos(a*29+1.3)
                rings=((.15,.075,.032),(.34,.175,.062),(.54,.305,.10),(.40,.215,.075),(.22,.115,.045))[j]
                glow=(1+.42*low*(j in (1,2,3)),1+.52*low*(j in (1,2,3)),1+.25*low*(j in (1,2,3)))
                lid=1-.42*smooth((sin(a)-.10)/.7)*(j<4)
                return tuple(min(1.,c*g*fibre*lid) for c,g in zip(rings,glow))
            radii=(IRIS,IRIS*.90,IRIS*.70,IRIS*.52,PUPIL*1.12)
            self.strip([ring(r,.00006) for r in radii],stroma,HAIR,True)
            self.strip([ring(PUPIL*1.12,.00006),ring(PUPIL*.5,.00008),ring(.00003,.00008)],
                       lambda j,i:(.11,.075,.055),trim,True)
            # Corneal catchlights toward the sun, and a small bounce opposite.
            for de,dv,r in ((-.0027*side,.0032,.0019),(.0030*side,-.0026,.00075)):
                e,v=centre[0]+de*side,centre[1]+dv
                rings=[[point(e+r*f*cos(-2*pi*i/20)*1.08,v+r*f*sin(-2*pi*i/20),lift) for i in range(20)]
                       for f,lift in ((1,.00022),(.6,.00040),(.02,.00046))]
                self.strip(rings,lambda j,i:(1,1,1),WHITE,True)
            # Upper lash line: a crisp dark wedge on the lid margin that thickens to a
            # wing at the outer corner. It stands proud of the lid like real lashes.
            def on_lid(e,v,lift):
                x,z=side*(EYE_X+e),EYE_Z+v
                skin=self.facepoint(x,z)
                return V((x,max(skin.y if skin else 0,cornea(e,v))+lift,z))
            lash,lower,crease=[],[],[]
            for k in range(33):
                t=k/32
                e,up,down=eye_lids(-.02+1.06*t)
                thick=.00050+.00190*smooth(t/.55)*(1-.30*smooth((t-.86)/.14))
                wing=.0018*smooth((t-.80)/.20)
                proud=.00045+.00095*smooth(t/.5)
                root=point(e+wing*.9,up-.00045+wing*.45,.00010)
                top=on_lid(e+wing,up+thick+wing*.55,.00012)
                crest=root.lerp(top,.55)+Y*proud
                lash.append([root,crest,top])
                fade=smooth((t-.42)/.30)
                low_root=point(e,down+.00030,.00010)
                low_top=on_lid(e,down-.00020-.00050*fade,.00030)
                lower.append([low_root,low_root.lerp(low_top,.5)+Y*.00040,low_top])
                arch=sin(pi*min(1,max(0,(t-.08)/.84)))
                crease.append([on_lid(e,up+.0030+.0010*arch,.00045),on_lid(e,up+.0030+.0010*arch+.00055*arch,.00045)])
            if side<0:
                lash,lower,crease=([row[::-1] for row in rows] for rows in (lash,lower,crease))
            self.strip(lash,lambda j,i:(.36,.25,.20) if i else (.30,.20,.16),trim)
            self.strip(lower[19:],lambda j,i:(1.,.80,.68),trim)
            self.strip(crease[3:30],lambda j,i:(.80,.56,.46),SKIN)
            # Tapered brow, low at the bridge and rising to the arch.
            brow=[]
            for j in range(29):
                u=j/28
                x,z,half=BROW(u)
                x*=side
                row=[]
                for t,h in ((-1,.00030),(-.45,.0015),(.15,.0019),(.70,.0013),(1,.00030)):
                    pt=self.facepoint(x,z+half*t)
                    row.append(pt+Y*h)
                brow.append(row)
            if side<0:
                brow=[list(reversed(row)) for row in brow]
            self.strip(brow,lambda j,i:(.105,.058,.026) if 0<i<4 else (.085,.046,.021),HAIR)


def build_character(source_path, rest, wrists, grips, body_batch, head_batch, garments, strands, scalp,
                    saddle=None):
    from drape import tailor, bind_garment
    base = Base(source_path)
    sk, parts = skeleton(base, rest, wrists, grips)
    weights = anatomical_weights(base, parts, sk)
    skin = Layers()
    exposed_skin(base, weights, skin)

    form = Layers()
    form.vertices = [Point(p, n, w) for p, n, w in zip(base.p, base.n, weights)]
    form.faces = [(f, SKIN) for f, k in zip(base.faces, base.sets) if k in (1, 11, 12, 15, 16, 17, 18, 19, 20, 21, 23, 24)]
    made, seated, cloth_info = tailor(sk, base, weights, form, saddle)

    def runtime_weights(weights):
        w = Counter()
        for name, value in weights.items():
            w[sk.runtime[name]] += value
        return normalize(w, 4)
    for kind, garment in made.items():
        bind_garment(garment, garments[kind], runtime_weights)
    posed = sk.evaluate(skin)
    ids = [body_batch.vertex(p, col, runtime_weights(v.w))
           for p, col, v in zip(posed, skin.colors, skin.vertices)]
    body_batch.warm.update(ids)
    for face, mat in skin.faces:
        body_batch.face([ids[i] for i in face], mat)
    head = HeadDetails(base, sk.transforms["Head"], head_batch)
    head.features()
    from groom import build_groom
    groom = build_groom(head, strands, scalp, seated, body_batch)
    bones = len(sk.segments)
    marks, ratios = face_metrics(base)
    face = {"landmarksBlender": {k: [round(c, 5) for c in sk.transforms["Head"]@p] for k, p in marks.items()},
            "landmarksStandingHeadFrame": {k: [round(c, 5) for c in p] for k, p in marks.items()},
            "ratios": ratios, "forumIdealRanges": {k: list(v) for k, v in IDEALS.items()},
            "withinIdeal": sorted(k for k, v in ratios.items() if IDEALS[k][0] <= v <= IDEALS[k][1]),
            "outsideIdeal": sorted(k for k, v in ratios.items() if not IDEALS[k][0] <= v <= IDEALS[k][1])}
    sk.dispose()
    return {"source": source_path.name, "object": "GEO-body_male_realistic", "license": "CC0 1.0",
            "sourceVertices": len(base.p), "sourcePolygons": len(base.faces),
            "standingHeight": round(max(p.z for p in base.p)-min(p.z for p in base.p), 6),
            "pose": "dual-quaternion armature with length-weighted corrective smoothing",
            "standingRigBones": bones,
            "garments": {kind: {"shellVertices": len(g.cloth.p), "shellQuads": len(g.cloth.faces),
                                "finishedFaces": len(g.faces)} for kind, g in made.items()},
            "clothSimulation": {"solver": "position-based dynamics, colour-batched Gauss-Seidel, static seated form",
                                **cloth_info}, "groom": groom, "face": face}
