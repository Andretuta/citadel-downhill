"""Cut, fit and finish the riding shirt and trousers.

Both garments are cut as grain-straight quad tubes around the figure in the
upright pattern stance (metres, +Y forward). A set-in sleeve closes each
armscye and a gusset joins the legs. The cut shells are carried into the
saddle on the rig and settled there on the seated form, the saddle and each
other with position-based cloth dynamics in the headwind. The settled shells
are pressed and given hems, a rib collar, turn-ups, a belt and raised seams.
"""
from collections import defaultdict
from math import cos, exp, pi, radians, sin, sqrt

import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import convex_hull_2d
from mathutils.interpolate import poly_3d_calc

V = Vector
X, Y, Z = V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1))
SUIT, LEATHER, BRASS = "Rider_SuitWhite", "Rider_Boots", "Bike_MetalAlloy"
TILE = .075                 # metres of cloth per repeat of the weave map
UPPER = (1, 17, 18, 19, 20, 21, 11, 12)
LOWER = (1, 18, 19, 23, 24, 15, 16)
TORSO = (1, 17, 18, 19)


def smooth(t):
    t = min(1., max(0., t))
    return t*t*(3-2*t)


def lerp(a, b, t):
    return a+(b-a)*t


def spline(points, t):
    """Cardinal spline through ``points`` for t in 0..len-1."""
    i = min(len(points)-2, max(0, int(t)))
    f = t-i
    a, b, c, d = (points[min(len(points)-1, max(0, k))] for k in (i-1, i, i+1, i+2))
    return .5*((2*b)+(c-a)*f+(2*a-5*b+4*c-d)*f*f+(3*b-a-3*c+d)*f**3)


class Form:
    """The anatomical fitting form in one pose, with interpolated bone weights."""

    def __init__(self, base, weights, points):
        self.p = [V(p) for p in points]
        self.array = np.array([list(p) for p in points])
        self.faces, self.sets, self.weights = base.faces, base.sets, weights
        self.trees, self.edge_sets = {}, {}

    def tree(self, sets):
        if sets not in self.trees:
            tris = [(f[0], f[j], f[j+1]) for f, k in zip(self.faces, self.sets) if k in sets
                    for j in range(1, len(f)-1)]
            self.trees[sets] = BVHTree.FromPolygons(self.p, tris), tris
        return self.trees[sets]

    def section(self, sets, origin, normal):
        """Points where the form's edges cross a plane."""
        if sets not in self.edge_sets:
            edges = {tuple(sorted(e)) for f, k in zip(self.faces, self.sets) if k in sets
                     for e in zip(f, f[1:]+f[:1])}
            self.edge_sets[sets] = np.array(sorted(edges))
        a, b = self.edge_sets[sets].T
        d = (self.array-np.array(origin))@np.array(normal)
        cut = d[a]*d[b] < 0
        a, b = a[cut], b[cut]
        t = d[a]/(d[a]-d[b])
        return self.array[a]+(self.array[b]-self.array[a])*t[:, None]

    def weight(self, point, sets):
        from anatomy import mix_weights
        tree, tris = self.tree(sets)
        hit, _, index, _ = tree.find_nearest(point)
        tri = tris[index]
        factors = poly_3d_calc([self.p[i] for i in tri], hit)
        return mix_weights([(self.weights[i], max(0., f)) for i, f in zip(tri, factors)])

    def clear(self, point, sets, clearance):
        tree, _ = self.tree(sets)
        hit, normal, _, _ = tree.find_nearest(point)
        gap = (point-hit).dot(normal)
        return point+normal*(clearance-gap) if gap < clearance else point


def hull_radius(points, angles):
    """Distance from the origin to the convex hull of 2D points along each angle."""
    hull = points[convex_hull_2d([tuple(p) for p in points])]
    a, e = hull, np.roll(hull, -1, axis=0)-hull
    u = np.stack([np.cos(angles), np.sin(angles)], axis=1)
    denom = u[:, None, 0]*e[None, :, 1]-u[:, None, 1]*e[None, :, 0]
    denom = np.where(abs(denom) < 1e-12, 1e-12, denom)
    r = (a[:, 0]*e[:, 1]-a[:, 1]*e[:, 0])[None, :]/denom
    s = (a[None, :, 0]*u[:, None, 1]-a[None, :, 1]*u[:, None, 0])/denom
    return np.where((r > 0) & (s > -1e-6) & (s < 1+1e-6), r, np.inf).min(axis=1)


def round_ring(r, sigma):
    n = len(r)
    k = np.arange(-4, 5)
    kernel = np.exp(-.5*(k/sigma)**2)
    kernel /= kernel.sum()
    return sum(w*np.roll(r, j) for j, w in zip(k, kernel))


class Cloth:
    """A welded quad shell with per-corner cloth coordinates and named rings."""

    def __init__(self, name):
        self.name = name
        self.p, self.pin, self.vuv = [], [], []
        self.faces, self.uvs = [], []
        self.rings, self.paths, self.late = {}, {}, {}

    def vertex(self, p, uv, pin=0.):
        self.p.append(V(p))
        self.vuv.append(uv)
        self.pin.append(pin)
        return len(self.p)-1

    def quad(self, ids, uvs, inside):
        """Add a quad wound so that it faces away from ``inside``."""
        a, b, c, d = (self.p[i] for i in ids)
        normal = (c-a).cross(d-b)
        if normal.dot((a+b+c+d)*.25-inside) < 0:
            ids, uvs = ids[::-1], uvs[::-1]
        self.faces.append(tuple(ids))
        self.uvs.append(tuple(uvs))

    def neighbours(self):
        near = [set() for _ in self.p]
        for face in self.faces:
            for a, b in zip(face, face[1:]+face[:1]):
                near[a].add(b)
                near[b].add(a)
        return near

    def relax(self, free, rounds, factor=.5, points=None):
        points = self.p if points is None else points
        near = self.neighbours()
        for _ in range(rounds):
            previous = [p.copy() for p in points]
            for i in free:
                centre = sum((previous[k] for k in near[i]), V())/len(near[i])
                points[i] = previous[i].lerp(centre, factor)

    def normals(self, points):
        normals = [V() for _ in points]
        for face in self.faces:
            a, b, c, d = (points[i] for i in face)
            n = (c-a).cross(d-b)
            for i in face:
                normals[i] += n
        return [n.normalized() for n in normals]

    def bind(self, form, sets, sk):
        """Carry bone weights over from the form and unpose into the standing bind."""
        from anatomy import mix_weights
        weights = [form.weight(p, sets(i) if callable(sets) else sets) for i, p in enumerate(self.p)]
        near = self.neighbours()
        for _ in range(3):
            weights = [mix_weights([(weights[i], .5)]+[(weights[k], .5/len(near[i])) for k in near[i]])
                       for i in range(len(weights))]
        self.w = weights
        skinning = sk.skinning()
        self.standing = []
        for p, w in zip(self.p, weights):
            blend = Matrix.Diagonal((0, 0, 0, 0))
            for bone, value in w.items():
                blend += skinning[bone]*value
            self.standing.append(blend.inverted()@p)


def ring_uv(i, count, repeats, v):
    return (repeats*i/count, v/TILE)


def cut_trousers(form, sk):
    """Relaxed tapered trousers: a 64-column yoke that divides over a gusset into two legs."""
    cloth = Cloth("Trousers")
    N, NL, G = 64, 38, 6
    crotch = min(p.z for p, hit in ((p, abs(p.x) < .02) for p in form.p) if hit and .70 < p.z < .82
                 and abs(p.y+.02) < .05)
    top, split = .992, crotch+.034
    rows = round((top-split)/.019)
    centre_y = -.020
    theta = np.radians(-90+np.arange(N)*360/N)
    grid = []
    for r in range(rows+1):
        z = lerp(top, split, r/rows)
        pts = form.section(LOWER, (0, 0, z), (0, 0, 1))[:, :2]-(0, centre_y)
        radius = hull_radius(pts, theta)
        grade = smooth((top-z)/.075)
        # Room to sit: the seat is cut full and eases back into the waistband.
        seat = .006+.018*exp(-((z-.868)/.062)**2)
        ease = .012+seat*np.maximum(0, -np.sin(theta))**2+.006*np.maximum(0, np.sin(theta))**2
        radius = round_ring(radius+lerp(.0045, ease, grade), 1.3)
        grid.append([cloth.vertex((radius[i]*cos(theta[i]), centre_y+radius[i]*sin(theta[i]), z),
                                  ring_uv(i, N, 13, -z), 1. if r < 2 else .45 if r == 2 else 0.)
                     for i in range(N)])
    for r in range(rows):
        for i in range(N):
            h = (i+1) % N
            ids = (grid[r][i], grid[r+1][i], grid[r+1][h], grid[r][h])
            uvs = (ring_uv(i, N, 13, -cloth.p[ids[0]].z), ring_uv(i, N, 13, -cloth.p[ids[1]].z),
                   ring_uv(i+1, N, 13, -cloth.p[ids[2]].z), ring_uv(i+1, N, 13, -cloth.p[ids[3]].z))
            cloth.quad(ids, uvs, V((0, centre_y, cloth.p[ids[0]].z)))
    front, back = cloth.p[grid[rows][N//2]], cloth.p[grid[rows][0]]
    gusset = [grid[rows][N//2]]
    for m in range(1, G):
        p = front.lerp(back, m/G)
        p.z -= (split-crotch+.026)*sin(pi*m/G)**.75
        gusset.append(cloth.vertex((0, p.y, p.z), (0, 0)))
    gusset.append(grid[rows][0])
    cloth.rings["waist"] = grid
    cloth.rings["legs"] = {}
    for side, tag in ((1, "R"), (-1, "L")):
        hip, knee, ankle = sk.joint("Thigh"+tag), sk.joint("Shin"+tag), sk.joint("Shin"+tag, True)
        start = hip.lerp(knee, (hip.z-split)/(hip.z-knee.z))
        cuff = ankle+(knee-ankle).normalized()*.058
        thigh, shin = (knee-start).length, (cuff-knee).length
        count = round((thigh+shin)/.0215)
        if side > 0:
            ring = [grid[rows][i] for i in range(N//2+1)]+gusset[1:G]
            angles = np.radians(-151.58+np.arange(NL)*360/NL)
        else:
            ring = [grid[rows][(N//2+i) % N] for i in range(N//2+1)]+gusset[G-1:0:-1]
            angles = np.radians(28.42+np.arange(NL)*360/NL)
        inner = pi if side > 0 else 0.
        first = [cloth.p[i].copy() for i in ring]
        leg, lengths, knee_ring = [ring], [0.], None
        sets = (23, 16, 18, 19) if side > 0 else (24, 15, 18, 19)
        centre0 = None
        for j in range(1, count+1):
            d = (thigh+shin)*j/count
            # Round the knee so that the rows never fold over each other.
            def axis(d):
                return start.lerp(knee, d/thigh) if d < thigh else knee.lerp(cuff, (d-thigh)/shin)
            c = (axis(max(0, d-.05))+axis(d)*2+axis(min(thigh+shin, d+.05)))*.25
            tangent = (axis(min(thigh+shin, d+.05))-axis(max(0, d-.05))).normalized()
            normal = (-Z).lerp(tangent, smooth(d/.22)).normalized()
            e1 = (X-normal*normal.x).normalized()
            e2 = (-normal).cross(e1)
            pts = form.section(sets, c, normal)
            pts = pts[(pts[:, 0]*side > .002) & (np.linalg.norm(pts-np.array(c), axis=1) < .19)]
            flat = np.stack([(pts-np.array(c))@np.array(e1), (pts-np.array(c))@np.array(e2)], axis=1)
            middle = flat[convex_hull_2d([tuple(p) for p in flat])].mean(axis=0)
            end = smooth((d-(thigh+shin-.11))/.09)
            middle = middle*(1-end)
            radius = hull_radius(flat-middle, angles)
            inside = np.maximum(0, np.cos(angles-inner))**2
            if d <= thigh:
                radius = radius+lerp(.019, .010, inside)
                # Fall from the quadriceps to the knee without hugging the kneecap.
                if knee_ring is not None:
                    radius = np.maximum(radius, knee_ring*lerp(.975, .955, inside))
                knee_ring = radius.copy()
            else:
                f = (d-thigh)/shin
                taper = lerp(knee_ring, .0485+.0015*np.sin(angles)**2, f**.85)
                radius = np.maximum(radius+.008*(1-end), taper)
            radius = round_ring(radius, 1.2)
            row = []
            blend = smooth(j/3.6)
            for k in range(NL):
                p = c+e1*(middle[0]+radius[k]*cos(angles[k]))+e2*(middle[1]+radius[k]*sin(angles[k]))
                if blend < 1:
                    if centre0 is None:
                        centre0 = sum(first, V())/NL
                    carried = first[k]+(c+e1*middle[0]+e2*middle[1]-centre0)
                    p = carried.lerp(p, blend)
                row.append(cloth.vertex(p, ring_uv(k, NL, 8, -(.8-d))))
                if count-j < 3:
                    cloth.late[row[-1]] = (.97, .8, .45)[count-j]
            leg.append(row)
            lengths.append(d)
        # Even out the taper along each crease so the silhouette is a clean line.
        for _ in range(2):
            for k in range(NL):
                column = [cloth.p[leg[j][k]].copy() for j in range(len(leg))]
                for j in range(2, len(leg)-1):
                    cloth.p[leg[j][k]] = column[j]*.5+(column[j-1]+column[j+1])*.25
        for j in range(count):
            for k in range(NL):
                h = (k+1) % NL
                ids = (leg[j][k], leg[j+1][k], leg[j+1][h], leg[j][h])
                va, vb = -(.8-lengths[j]), -(.8-lengths[j+1])
                uvs = (ring_uv(k, NL, 8, va), ring_uv(k, NL, 8, vb), ring_uv(k+1, NL, 8, vb), ring_uv(k+1, NL, 8, va))
                inside_point = sum((cloth.p[i] for i in leg[j]), V())/NL
                cloth.quad(ids, uvs, inside_point.lerp(sum((cloth.p[i] for i in leg[j+1]), V())/NL, .5))
        cloth.rings["legs"][tag] = leg
    free = [i for i, pin in enumerate(cloth.pin) if pin < 1]
    for i in range(len(cloth.p)):
        cloth.p[i] = form.clear(cloth.p[i], LOWER, .009 if cloth.pin[i] < 1 else .0045)
    cloth.relax([i for i in free if cloth.p[i].z < split+.03 and cloth.p[i].z > split-.09], 3, .45)
    for i in range(len(cloth.p)):
        cloth.p[i] = form.clear(cloth.p[i], LOWER, .009 if cloth.pin[i] < 1 else .0045)
    cloth.bind(form, LOWER, sk)
    return cloth


# Standing height of the shirt hem at the centre back, centre front and sides.
HEM = (1.001, 1.037, 1.024)


def cut_shirt(form, sk):
    """Crew-neck shirt: a 72-column body with a shoulder yoke and two set-in sleeves."""
    cloth = Cloth("Shirt")
    N, YOKE, ARM, HALF = 72, 5, 7, 4
    centre_y = -.020
    theta = np.radians(-90+np.arange(N)*360/N)
    underarm = 1.252
    hem_back, hem_front, hem_side = HEM
    body_rows = round((underarm-hem_side)/.0195)

    def ring_at(z, ease):
        pts = form.section(TORSO, (0, 0, z), (0, 0, 1))[:, :2]-(0, centre_y)
        return hull_radius(pts, theta)+ease

    chest = round_ring(ring_at(underarm, .011), 1.6)
    radii = [chest]
    for r in range(1, body_rows+1):
        z = lerp(underarm, hem_side, r/body_rows)
        radii.append(round_ring(np.maximum(ring_at(z, .0135), radii[-1]*.976), 1.6))

    def shoulder(a):
        c, s = cos(a), sin(a)
        deep = .122 if s > 0 else .113
        x = .192*np.sign(c)*abs(c)**.87
        y = -.035+deep*np.sign(s)*abs(s)**.87
        return V((x, y, 1.392*c*c+(1.338 if s > 0 else 1.370)*s*s))

    forward = V((0, cos(radians(22)), -sin(radians(22))))

    def neckline(a):
        c, s = cos(a), sin(a)
        return V((0, -.024, 1.409))+X*(.087*c)+forward*((.071 if s > 0 else .066)*s)+Z*(.015*c*c)

    grid = []
    total = YOKE+ARM+body_rows
    for r in range(total+1):
        row = []
        for i in range(N):
            a = theta[i]
            low = V((chest[i]*cos(a), centre_y+chest[i]*sin(a), underarm))
            if r <= YOKE+ARM:
                knots = [low-Z*.07, low, shoulder(a), neckline(a), neckline(a)*2-shoulder(a)]
                t = 3-r/YOKE if r <= YOKE else 2-(r-YOKE)/ARM
                p = spline(knots, t)
            else:
                k = r-YOKE-ARM
                hem = hem_side+(hem_back-hem_side)*max(0, -sin(a))**2+(hem_front-hem_side)*max(0, sin(a))**2
                z = lerp(underarm, hem, k/body_rows)
                p = V((radii[k][i]*cos(a), centre_y+radii[k][i]*sin(a), z))
            row.append(cloth.vertex(p, (0, 0), 1. if r == 0 else .55 if r == 1 else 0.))
        grid.append(row)
    for i in range(len(cloth.p)):
        cloth.p[i] = form.clear(cloth.p[i], UPPER, .0095 if cloth.pin[i] < 1 else .006)
    # Cloth coordinates follow the measured drop of the centre-back line.
    drop = [0.]
    for r in range(total):
        drop.append(drop[-1]+(cloth.p[grid[r+1][N//4]]-cloth.p[grid[r][N//4]]).length)
    cloth.rings.update(body=grid, sleeves={})
    holes = set()
    for centre in (N//4, 3*N//4):
        holes |= {(r, i) for r in range(YOKE, YOKE+ARM) for i in range(centre-HALF, centre+HALF)}
    for r in range(total):
        for i in range(N):
            if (r, i) in holes:
                continue
            h = (i+1) % N
            ids = (grid[r][i], grid[r+1][i], grid[r+1][h], grid[r][h])
            uvs = (ring_uv(i, N, 14, -drop[r]), ring_uv(i, N, 14, -drop[r+1]),
                   ring_uv(i+1, N, 14, -drop[r+1]), ring_uv(i+1, N, 14, -drop[r]))
            cloth.quad(ids, uvs, V((0, centre_y, min(1.36, cloth.p[ids[0]].z))))
    used = {i for f in cloth.faces for i in f}
    shoulder_joint, elbow = sk.joint("UpperArmR"), sk.joint("ForearmR")
    for side, tag, centre in ((1, "R", N//4), (-1, "L", 3*N//4)):
        mirror = V((side, 1, 1))
        joint = V((side*shoulder_joint.x, shoulder_joint.y, shoulder_joint.z))
        along = ((elbow-shoulder_joint)*mirror).normalized()
        bottom, top = YOKE+ARM, YOKE
        front = side       # column step toward the chest
        loop = [(bottom, centre+front*k) for k in range(HALF+1)]
        loop += [(r, centre+front*HALF) for r in range(bottom-1, top-1, -1)]
        loop += [(top, centre+front*k) for k in range(HALF-1, -HALF-1, -1)]
        loop += [(r, centre-front*HALF) for r in range(top+1, bottom+1)]
        loop += [(bottom, centre-front*k) for k in range(HALF-1, 0, -1)]
        count = len(loop)
        scye = V((side*.187, -.040, 1.324))
        lean = V((side*sin(radians(6)), 0, cos(radians(6))))
        ids = [grid[r][i] for r, i in loop]
        for m, i in enumerate(ids):
            a = 2*pi*m/count
            cloth.p[i] = scye+Y*(.070*sin(a))-lean*(.071*cos(a))
        near = set(ids)
        free = [grid[r][i % N] for r in range(1, YOKE+ARM+5) for i in range(centre-HALF-7, centre+HALF+8)
                if grid[r][i % N] in used and grid[r][i % N] not in near]
        cloth.relax(free, 6, .5)
        for i in free:
            cloth.p[i] = form.clear(cloth.p[i], UPPER, .0095 if cloth.pin[i] < 1 else .006)
        cuff = joint+along*.212
        rings, stations = [ids], 9
        plane = V((side*cos(radians(6)), 0, -sin(radians(6))))
        for j in range(1, stations+1):
            f = j/stations
            c = scye.lerp(cuff, f)
            normal = plane.lerp(along, smooth(f*1.25)).normalized()
            fore = (Y-normal*normal.y).normalized()
            up = (Z-normal*normal.z-fore*fore.z).normalized()
            wide, tall = lerp(.070, .069, f), lerp(.071, .071, f)
            row = []
            for m in range(count):
                a = 2*pi*m/count
                p = form.clear(c+fore*(wide*sin(a))-up*(tall*cos(a)), UPPER, .011)
                row.append(cloth.vertex(p, (0, 0)))
            rings.append(row)
        for j in range(stations):
            for m in range(count):
                h = (m+1) % count
                quad = (rings[j][m], rings[j+1][m], rings[j+1][h], rings[j][h])
                va, vb = -.0215*j, -.0215*(j+1)
                uvs = (ring_uv(m, count, 6, va), ring_uv(m, count, 6, vb),
                       ring_uv(m+1, count, 6, vb), ring_uv(m+1, count, 6, va))
                cloth.quad(quad, uvs, scye.lerp(cuff, (j+.5)/stations))
        cloth.rings["sleeves"][tag] = rings
    # Drop the unused vertices inside the armscyes.
    used = sorted({i for f in cloth.faces for i in f})
    remap = {old: new for new, old in enumerate(used)}
    cloth.p = [cloth.p[i] for i in used]
    cloth.pin = [cloth.pin[i] for i in used]
    cloth.vuv = [cloth.vuv[i] for i in used]
    cloth.faces = [tuple(remap[i] for i in f) for f in cloth.faces]
    cloth.rings["body"] = [[remap.get(i, -1) for i in row] for row in grid]
    cloth.rings["sleeves"] = {tag: [[remap[i] for i in row] for row in rings]
                              for tag, rings in cloth.rings["sleeves"].items()}
    cloth.layout = dict(columns=N, yoke=YOKE, arm=ARM, half=HALF, rows=total)
    cloth.bind(form, UPPER, sk)
    return cloth


class Collider:
    """Static triangle soup that cloth must stay outside of."""

    def __init__(self, parts):
        points, tris = [], []
        for part_points, part_faces in parts:
            offset = len(points)
            points.extend(V(p) for p in part_points)
            tris.extend((offset+f[0], offset+f[j], offset+f[j+1]) for f in part_faces for j in range(1, len(f)-1))
        self.tree = BVHTree.FromPolygons(points, tris)

    def planes(self, x):
        hits, normals = np.empty_like(x), np.empty_like(x)
        nearest = self.tree.find_nearest
        for i, p in enumerate(x):
            hit, normal, _, _ = nearest(p)
            hits[i], normals[i] = hit, normal
        return hits, normals


def links(cloth):
    """Weave, bias and fold-resisting links of a quad shell as index pairs."""
    weave, bias, across = set(), set(), set()
    edge_faces = defaultdict(list)
    for f, face in enumerate(cloth.faces):
        for k in range(4):
            a, b = face[k], face[(k+1) % 4]
            weave.add((min(a, b), max(a, b)))
            edge_faces[min(a, b), max(a, b)].append((f, k))
        bias.add((min(face[0], face[2]), max(face[0], face[2])))
        bias.add((min(face[1], face[3]), max(face[1], face[3])))
    for (a, b), sides in edge_faces.items():
        if len(sides) == 2:
            ends = []
            for f, k in sides:
                face = cloth.faces[f]
                first, second = face[k], face[(k+1) % 4]
                before, after = face[(k-1) % 4], face[(k+2) % 4]
                ends.append({first: before, second: after})
            for v in (a, b):
                i, j = ends[0][v], ends[1][v]
                across.add((min(i, j), max(i, j)))
    return [np.array(sorted(group)) for group in (weave, bias, across)]


def settle(cloth, start, collider, fabric, report):
    """Relax a posed shell with position-based dynamics under gravity and the headwind.

    Rest lengths come from the flat pattern. The "ease" share relieves edges
    that the riding pose stretches, as an articulated cut does. The "fold"
    share is the pattern length kept where the pose shortens an edge.
    """
    from mathutils.kdtree import KDTree
    x = np.array([list(p) for p in start])
    pattern = np.array([list(p) for p in cloth.p])
    n = len(x)
    free = 1-np.array(cloth.pin)
    for i, pin in cloth.late.items():
        free[i] = 1-pin
    free = np.clip(free, 0, 1)
    groups = links(cloth)
    first = np.concatenate([g[:, 0] for g in groups])
    second = np.concatenate([g[:, 1] for g in groups])
    flat = np.linalg.norm(pattern[second]-pattern[first], axis=1)
    posed = np.linalg.norm(x[second]-x[first], axis=1)
    rest = flat+fabric["ease"]*np.maximum(0, posed-flat)-(1-fabric["fold"])*np.maximum(0, flat-posed)
    kinds = np.concatenate([np.full(len(g), k) for k, g in enumerate(groups)])
    stretch = np.array([fabric["weave"], fabric["bias"], 0.])[kinds]
    squeeze = np.array([fabric["weave"]*.9, fabric["bias"]*.6, fabric["bend"]])[kinds]
    loose = np.minimum(1, free*1e6)
    w1, w2 = loose[first], loose[second]
    share = np.maximum(w1+w2, 1e-9)
    w1, w2 = w1/share, w2/share
    # Colour the links so that no vertex appears twice in a batch. Each batch
    # is then projected exactly, as a Gauss-Seidel sweep, in one vector step.
    taken = [set() for _ in range(n)]
    colour = np.empty(len(first), dtype=int)
    for k, (i, j) in enumerate(zip(first.tolist(), second.tolist())):
        c = 0
        while c in taken[i] or c in taken[j]:
            c += 1
        colour[k] = c
        taken[i].add(c)
        taken[j].add(c)
    batches = [np.flatnonzero(colour == c) for c in range(colour.max()+1)]
    quads = np.array(cloth.faces)
    near = cloth.neighbours()
    wide = [set(a) | {k for j in a for k in near[j]} | {i} for i, a in enumerate(near)]
    anchor = x.copy()
    velocity = np.zeros_like(x)
    dt = 1/90
    gust = np.array(fabric["wind"])
    speed = np.linalg.norm(gust)
    into = -gust/speed
    pairs = np.zeros((0, 2), dtype=int)
    gap = fabric.get("layer", .005)
    for step in range(fabric["steps"]):
        hits, normals = collider.planes(x)
        diag1, diag2 = x[quads[:, 2]]-x[quads[:, 0]], x[quads[:, 3]]-x[quads[:, 1]]
        face_normal = np.cross(diag1, diag2)
        vertex_normal = np.zeros_like(x)
        for k in range(4):
            for axis in range(3):
                vertex_normal[:, axis] += np.bincount(quads[:, k], face_normal[:, axis], minlength=n)
        vertex_normal /= np.maximum(1e-12, np.linalg.norm(vertex_normal, axis=1))[:, None]
        ramp = min(1, step/(.35*fabric["steps"]))
        facing = vertex_normal@into
        # Dynamic pressure on the windward cloth, a light pull downstream on the lee.
        push = -vertex_normal*np.maximum(0, facing)[:, None]*speed*ramp
        push += gust[None, :]*(fabric.get("drag", .18)*ramp)
        velocity = (velocity+dt*(push+np.array([0, 0, -9.81*fabric["gravity"]])))*fabric.get("damping", .93)
        target = x+velocity*dt*free[:, None]
        if step % 5 == 0:
            tree = KDTree(n)
            for i, p in enumerate(target):
                tree.insert(p, i)
            tree.balance()
            found = [(i, j) for i, p in enumerate(target) for _, j, _ in tree.find_range(p, gap)
                     if j > i and j not in wide[i]]
            pairs = np.array(found, dtype=int).reshape(-1, 2)
        for _ in range(fabric["solves"]):
            for batch in batches:
                i, j = first[batch], second[batch]
                d = target[j]-target[i]
                length = np.maximum(1e-9, np.linalg.norm(d, axis=1))
                strain = length-rest[batch]
                pull = (np.where(strain > 0, stretch[batch], squeeze[batch])*strain/length)[:, None]*d
                target[i] += pull*w1[batch, None]
                target[j] -= pull*w2[batch, None]
            if len(pairs):
                d = target[pairs[:, 1]]-target[pairs[:, 0]]
                length = np.maximum(1e-9, np.linalg.norm(d, axis=1))
                apart = (np.maximum(0, gap-length)*.5/length)[:, None]*d
                for axis in range(3):
                    target[:, axis] += (np.bincount(pairs[:, 1], apart[:, axis], minlength=n)
                                        - np.bincount(pairs[:, 0], apart[:, axis], minlength=n))*loose*.5
            depth = fabric["clearance"]-np.einsum("ij,ij->i", target-hits, normals)
            target += normals*(np.maximum(0, depth)*loose)[:, None]
        # Held hems are drawn part of the way back to where the body carries them.
        target = anchor+(target-anchor)*free[:, None]
        velocity = (target-x)/dt
        touching = fabric["clearance"]-np.einsum("ij,ij->i", target-hits, normals) > -.0015
        velocity[touching] *= 1-fabric.get("grip", .5)
        x = target
    # Press out solver chatter, then seat the cloth back on the form.
    order = np.flatnonzero(free >= 1)
    adjacency = [np.array(sorted(near[i])) for i in range(n)]
    for _ in range(fabric.get("press", 2)):
        pressed = x.copy()
        for i in order:
            pressed[i] = x[i]*.62+x[adjacency[i]].mean(axis=0)*.38
        hits, normals = collider.planes(pressed)
        depth = fabric["clearance"]-np.einsum("ij,ij->i", pressed-hits, normals)
        x = pressed+normals*np.maximum(0, depth)[:, None]
    report.update(steps=fabric["steps"], solvesPerStep=fabric["solves"], links=int(len(first)),
                  layerContacts=int(len(pairs)), residualSpeed=float(np.sqrt((velocity**2).sum(axis=1)).mean()),
                  restStrain=float(np.mean(np.abs(np.linalg.norm(x[second]-x[first], axis=1)-rest)[kinds == 0]
                                           / rest[kinds == 0])))
    return [V(p) for p in x]


def posed_shell(sk, cloth):
    ob = sk.skinned(cloth.name, cloth.standing, cloth.faces, cloth.w, anatomical=False)
    points = sk.read(ob)
    sk.discard(ob)
    return points


def tailor(sk, base, weights, form_layers, saddle=None, only=None):
    """Cut both garments in the pattern stance and settle them on the seated rider."""
    u0 = sk.evaluate(form_layers, 0, True)
    sk.pose(0, True)
    fit = Form(base, weights, u0)
    trousers, shirt = cut_trousers(fit, sk), cut_shirt(fit, sk)
    sk.pose(1)
    faces = [f for f, _ in form_layers.faces]
    seated = sk.evaluate(form_layers)
    info = {"trousers": {}, "tee": {}}
    wind = (0, -1, -.10)
    ground = [(seated, faces)]+([saddle] if saddle else [])
    body = Collider([(seated, faces)])
    legs = posed_shell(sk, trousers)
    if only != "tee":
        legs = settle(trousers, legs, Collider(ground), dict(
            weave=.94, bias=.5, bend=.30, ease=1., fold=.28, gravity=.7, clearance=.0045,
            wind=[c*6. for c in wind], steps=170, solves=14, grip=.6), info["trousers"])
    lower = finish_trousers(trousers, legs, body)
    tee = posed_shell(sk, shirt)
    if only != "trousers":
        # The shirt falls over the finished waistband, belt and buckle.
        dressed = Collider([(seated, faces), (lower.p, [f for f, _, _ in lower.faces])])
        tee = settle(shirt, tee, dressed, dict(
            weave=.95, bias=.4, bend=.11, ease=.55, fold=.72, gravity=.5, clearance=.0050,
            wind=[c*17. for c in wind], steps=190, solves=18, grip=.5, drag=.10), info["tee"])
    upper = finish_shirt(shirt, tee, body)
    # Where the hem lands against the belt, for cutting the shirt length.
    waist, grid = trousers.rings["waist"], shirt.rings["body"]
    info["tee"]["hemAboveBeltTopMetres"] = {}
    for name, column, seam in (("back", 0, 0), ("side", len(grid[0])//4, len(waist[0])//4),
                               ("front", len(grid[0])//2, len(waist[0])//2)):
        up = (legs[waist[0][seam]]-legs[waist[2][seam]]).normalized()
        belt_top = legs[waist[0][seam]].lerp(legs[waist[1][seam]], .26)
        info["tee"]["hemAboveBeltTopMetres"][name] = round((tee[grid[-1][column]]-belt_top).dot(up), 4)
    return {"trousers": lower, "tee": upper}, seated, info


class Garment:
    """A settled shell plus the finishing a tailor adds, ready to bind to the rig."""

    def __init__(self, cloth, points):
        self.cloth = cloth
        self.p = [p.copy() for p in points]
        self.n = cloth.normals(points)
        self.out = list(self.n)
        self.w = list(cloth.w)
        self.paint = [(1., 1., 1.)]*len(points)
        self.faces = [(f, SUIT, uv) for f, uv in zip(cloth.faces, cloth.uvs)]

    def vertex(self, p, like, out, paint=1.):
        self.p.append(V(p))
        self.w.append(self.w[like])
        self.out.append(out)
        self.paint.append(paint if isinstance(paint, tuple) else (paint,)*3)
        return len(self.p)-1

    def quad(self, ids, material=SUIT, uvs=None):
        a, b, c, d = (self.p[i] for i in ids)
        normal = (c-a).cross(d-b)
        if normal.dot(sum((self.out[i] for i in ids), V())) < 0:
            ids = ids[::-1]
            uvs = uvs[::-1] if uvs else None
        if uvs is None:
            # Trims are narrower than a weave repeat: lay each on its own grain.
            a, b, c, d = (self.p[i] for i in ids)
            wide, tall = (b-a).length/TILE, (d-a).length/TILE
            uvs = ((0, 0), (wide, 0), (wide, tall), (0, tall))
        self.faces.append((tuple(ids), material, tuple(uvs)))

    def band(self, rings, material=SUIT, closed=True, uv=None):
        for j, (a, b) in enumerate(zip(rings, rings[1:])):
            count = len(a)
            for i in range(count if closed else count-1):
                h = (i+1) % count
                uvs = [uv(j, i), uv(j, i+1), uv(j+1, i+1), uv(j+1, i)] if uv else None
                self.quad((a[i], a[h], b[h], b[i]), material, uvs)

    def lip(self, ring, inner, thickness=.0025, depth=.011):
        """Turn a cut edge back on itself so the hem shows its thickness."""
        edge, back = [], []
        for i, k in zip(ring, inner):
            p, n = self.p[i], self.n[i]
            away = (p-self.p[k]).normalized()
            edge.append(self.vertex(p-n*thickness, i, away, .86))
            reach = min(1., depth/max(1e-6, (self.p[k]-p).length))
            back.append(self.vertex(p.lerp(self.p[k], reach)-n*thickness, i, -n, .62))
        self.band([ring, edge, back])

    def welt(self, path, closed=False, half=.0034, lift=.0011, tone=.70):
        """Raised, top-stitched seam along a chain of shell edges."""
        faces = self.cloth.faces
        if not hasattr(self, "edge_faces"):
            self.edge_faces = defaultdict(list)
            for face in faces:
                for k in range(4):
                    self.edge_faces[frozenset((face[k], face[(k+1) % 4]))].append((face, k))
        crown = {}
        for i in path:
            if i not in crown:
                crown[i] = self.vertex(self.p[i]+self.n[i]*lift, i, self.n[i], 1.)
        flank = {}

        def side(a, x):
            if (a, x) not in flank:
                d = self.p[x]-self.p[a]
                reach = min(half, .42*d.length)
                flank[a, x] = self.vertex(self.p[a]+d.normalized()*reach+self.n[a]*.00035, a, self.n[a], tone)
            return flank[a, x]

        steps = list(zip(path, path[1:]+(path[:1] if closed else [])))
        for a, b in steps:
            for face, k in self.edge_faces[frozenset((a, b))]:
                before, after = face[(k-1) % 4], face[(k+2) % 4]
                first, second = face[k], face[(k+1) % 4]
                near = {first: before, second: after}
                self.quad((crown[a], crown[b], side(b, near[b]), side(a, near[a])))


def finish_shirt(cloth, points, body):
    g = Garment(cloth, points)
    layout, grid = cloth.layout, cloth.rings["body"]
    N, yoke, arm, rows = layout["columns"], layout["yoke"], layout["arm"], layout["rows"]
    # Rib-knit crew collar: a raised band that climbs the base of the neck.
    seam, rise, crest, fold, tuck = [], [], [], [], []
    for i in range(N):
        a, b = grid[0][i], grid[1][i]
        p, n = g.p[a], g.n[a]
        up = (p-g.p[b]).normalized()
        rib = .93 if i % 2 else 1.
        seam.append(g.vertex(p-up*.0025+n*.0005, a, n, .66))
        rise.append(g.vertex(p-up*.0010+n*.0031, a, n, .95*rib))
        crest.append(g.vertex(p+up*.0085+n*.0036, a, n, rib))
        fold.append(g.vertex(p+up*.0170+n*.0026, a, (up+n).normalized(), .96*rib))
        tuck.append(g.vertex(p+up*.0165-n*.0012, a, -n, .70))
    for ring in (crest, fold, tuck):
        hits, normals = body.planes(np.array([list(g.p[i]) for i in ring]))
        for i, hit, normal in zip(ring, hits, normals):
            gap = (g.p[i]-V(hit)).dot(V(normal))
            floor = .0045 if ring is not tuck else .0018
            if gap < floor:
                g.p[i] += V(normal)*(floor-gap)
    g.band([seam, rise, crest, fold, tuck])
    # Hems.
    g.lip(grid[rows], grid[rows-1])
    g.welt(grid[rows-1], closed=True, lift=.0007, tone=.74)
    for tag, rings in cloth.rings["sleeves"].items():
        g.lip(rings[-1], rings[-2])
        g.welt(rings[-2], closed=True, lift=.0007, tone=.74)
        g.welt(rings[0], closed=True, lift=.0012)
    for column in (N//4, 3*N//4):
        g.welt([grid[r][column] for r in range(yoke+1)])
        g.welt([grid[r][column] for r in range(yoke+arm, rows)], lift=.0008, tone=.78)
    return g


def finish_trousers(cloth, points, body):
    g = Garment(cloth, points)
    waist, legs = cloth.rings["waist"], cloth.rings["legs"]
    N = len(waist[0])
    g.lip(waist[0], waist[1], depth=.008)
    # Leather belt over the waistband.
    def station(i, t):
        """Point and normal ``t`` rows below the waistband top."""
        r = min(len(waist)-2, int(t))
        f = t-r
        a, b = waist[r][i % N], waist[r+1][i % N]
        return g.p[a].lerp(g.p[b], f), g.n[a].lerp(g.n[b], f).normalized(), a

    top, bottom = .26, 1.88
    profile = [(top, .0010, .62), (top, .0046, .9), (lerp(top, bottom, .5), .0052, 1.), (bottom, .0046, .9), (bottom, .0010, .62)]
    belt = []
    for t, off, tone in profile:
        ring = []
        for i in range(N):
            p, n, like = station(i, t)
            ring.append(g.vertex(p+n*off, like, n, tone))
        belt.append(ring)
    g.band(belt, LEATHER, uv=lambda j, i: (i*.42, .60+.075*j))
    # Belt loops in the cloth of the trousers.
    for i in (0, 9, 21, 27, 37, 43, 55):
        rows = []
        for t, off in ((top-.24, .0012), (top-.05, .0072), (lerp(top, bottom, .5), .0078), (bottom+.05, .0072), (bottom+.24, .0012)):
            p, n, like = station(i, max(0, t))
            q, _, _ = station(i+1, max(0, t))
            along = (q-p).normalized()
            rows.append([g.vertex(p+n*(off-(.0010 if abs(e) > .9 else 0))+along*(e*.0052), like,
                                  (n+along*e*.6).normalized(), .78 if abs(e) > .9 else 1.) for e in (-1, -.55, .55, 1)])
        g.band(rows, closed=False)
    # Matte brass frame buckle and the belt's free end.
    c, n, like = station(N//2, lerp(top, bottom, .5))
    left, _, _ = station(N//2+1, lerp(top, bottom, .5))
    right, _, _ = station(N//2-1, lerp(top, bottom, .5))
    along = (left-right).normalized()
    up = along.cross(n).normalized()
    if up.z < 0:
        up = -up
    brass = (.78, .60, .30)
    c = c+n*.0072
    path = []
    wide, tall, corner = .0215, .0200, .006
    for k in range(20):
        a = 2*pi*k/20
        ex = max(-1, min(1, cos(a)*1.25))
        ey = max(-1, min(1, sin(a)*1.25))
        path.append(c+along*(wide*ex)+up*(tall*ey))
    path = [(path[k-1]+path[k]*2+path[(k+1) % 20])*.25 for k in range(20)]
    rings = []
    for q in range(5):
        a = 2*pi*q/5
        ring = []
        for k, centre in enumerate(path):
            radial = (centre-c)
            radial = (radial-n*radial.dot(n)).normalized()
            offset = radial*(cos(a)*.0026)+n*(sin(a)*.0022)
            ring.append(g.vertex(centre+offset, like, offset.normalized(), brass))
        rings.append(ring)
    g.band(rings+[rings[0]], BRASS, uv=lambda j, i: (.1*i, .1*j))
    prong = [[g.vertex(c+along*(wide*e)+n*(.0016+.0012*cos(2*pi*q/4))+up*(.0012*sin(2*pi*q/4)), like,
                       n*cos(2*pi*q/4)+up*sin(2*pi*q/4), brass) for q in range(4)] for e in (-.96, .25)]
    g.band(prong, BRASS, uv=lambda j, i: (.1*i, .1*j))
    tail = []
    for step in range(9):
        i = N//2+.35+step*.68
        base, frac = int(i), i-int(i)
        row = []
        taper = 1-.55*smooth((step-6)/2)
        for t, off, tone in ((.5-.5*taper, .0058, .66), (.5-.44*taper, .0086, .92), (.5, .0090, 1.), (.5+.44*taper, .0086, .92), (.5+.5*taper, .0058, .66)):
            pa, na, like_a = station(base, lerp(top, bottom, t))
            pb, nb, _ = station(base+1, lerp(top, bottom, t))
            row.append(g.vertex(pa.lerp(pb, frac)+na.lerp(nb, frac).normalized()*off, like_a, na, tone))
        tail.append(row)
    g.band(tail, LEATHER, closed=False, uv=lambda j, i: (j*.3, .62+.07*i))
    # Turn-ups.
    for tag, leg in legs.items():
        hem, mid, upper = leg[-1], leg[-2], leg[-3]
        g.lip(hem, mid, thickness=.0024, depth=.012)
        rings = [[g.vertex(g.p[i]+g.n[i]*off+V((0, 0, rise)), i, out(i), tone) for i in ring]
                 for ring, off, rise, tone, out in (
                     (upper, .0004, .0012, .60, lambda i: g.n[i]),
                     (upper, .0040, 0, .93, lambda i: (g.n[i]+Z).normalized()),
                     (mid, .0043, 0, 1., lambda i: g.n[i]),
                     (hem, .0040, 0, .95, lambda i: g.n[i]),
                     (hem, .0002, -.0006, .66, lambda i: -Z))]
        g.band(rings)
        k = 16
        g.welt([row[k] for row in leg[:-2]], lift=.0009, tone=.76)
    g.welt([row[N//4] for row in waist[2:]], lift=.0009, tone=.76)
    g.welt([row[3*N//4] for row in waist[2:]], lift=.0009, tone=.76)
    g.welt([row[0] for row in waist[2:]], lift=.0009, tone=.76)
    g.welt([waist[r][N//2+1] for r in range(2, 9)]+[waist[8][N//2]], lift=.0008, tone=.74)
    # Patch pockets on the seat.
    for columns in (range(4, 12), range(53, 61)):
        columns = list(columns)
        patch, skirt = [], []
        for r in range(3, 9):
            patch.append([g.vertex(g.p[waist[r][i]]+g.n[waist[r][i]]*.0022, waist[r][i], g.n[waist[r][i]],
                                   .9 if r == 4 else 1.) for i in columns])
        g.band(patch, closed=False)
        rim = [patch[0][k] for k in range(len(columns))]+[patch[r][-1] for r in range(1, 6)]
        rim += [patch[-1][k] for k in range(len(columns)-2, -1, -1)]+[patch[r][0] for r in range(4, 0, -1)]
        base = [g.vertex(g.p[i]-g.out[i]*.0019, i, g.out[i], .58) for i in rim]
        centre = sum((g.p[i] for i in rim), V())/len(rim)
        for i, b in zip(rim, base):
            g.out[b] = (g.p[i]-centre).normalized()
        g.band([rim, base])
    return g


def bind_garment(garment, batch, runtime_weights):
    ids = [batch.vertex(p, paint, runtime_weights(w)) for p, paint, w in zip(garment.p, garment.paint, garment.w)]
    for face, material, uvs in garment.faces:
        batch.loop_uv[len(batch.faces)] = uvs
        batch.face([ids[i] for i in face], material)
