"""Strand groom in metres, authored in the standing head frame and posed by the head matrix.

Guides: about fifty smooth locks laid over a shell fitted to the skull. Each is a
spline through a few waypoints, given as a direction from the head centre and a
height over the shell. Fibres: 100 to 160 tapered ribbons per guide, rooted
across and along the lock's footprint at layered depths and gathered
quadratically into the lock's point. A few per lock peel away and trail gently
in the headwind. A thin dark cap hugs the skull beneath them.

Ribbon contract, read by RiderMaterial.ts and the Cycles review:
  UV0.x is 0 and 1 on the two edges and increases along cross(normal, tangent).
  UV0.y and COLOR_0.g are t, from 0 at the root to 1 at the tip of every fibre.
  Each edge sits .000125 + .001075 (1 - t)^1.9 m from the centreline.
  COLOR_0.r is ray-traced occlusion and COLOR_0.b the strand's tone.
  NORMAL points out of the scalp and TANGENT runs, unit length, from root to tip.
"""
from dataclasses import dataclass
from math import asin, atan2, cos, degrees, pi, radians, sin, sqrt
from random import Random

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

V = Vector
HAIR = "Rider_Hair"
CAP = "Rider_HairCap"
CENTRE = V((0, .006, 1.600))
WIND = V((0, -1, .22)).normalized()
ANGLES = (0, .32, .58, .85, 1.03, 1.17, 1.25, 1.32, 1.44, 1.68, 1.83, 1.96, 2.12, 2.52, pi)
HAIRLINE = (1.652, 1.654, 1.655, 1.638, 1.616, 1.577, 1.557, 1.568, 1.589, 1.591,
            1.579, 1.555, 1.534, 1.524, 1.514)
GOLDEN = (sqrt(5)-1)/2
PLASTIC = .7548776662


def smooth(x):
    x = min(1., max(0., x))
    return x*x*(3-2*x)


def lerp(a, b, t):
    return a+(b-a)*t


def half_width(t):
    """Distance of each ribbon edge from its centreline, as RiderMaterial.ts assumes."""
    return .000125+.001075*(1-t)**1.9


def sph(az, el):
    """Unit direction: azimuth from the face toward the rider's right (+X), elevation up."""
    a, e = radians(az), radians(el)
    return V((sin(a)*cos(e), cos(a)*cos(e), sin(e)))


def mer(lateral, sweep):
    """Unit direction on a meridian: ``lateral`` degrees right of the midline, ``sweep``
    degrees over the top from the face (90 is the top, 180 the back)."""
    l, s = radians(lateral), radians(sweep)
    return V((sin(l), cos(l)*cos(s), cos(l)*sin(s)))


def azimuth(p):
    return atan2(p.x, p.y)


def line_height(a, heights=HAIRLINE):
    a = (a+pi) % (2*pi)-pi
    return float(np.interp(abs(a), ANGLES, heights))+.0013*sin(8*a+.3)


class Scalp:
    STEP_AZ, STEP_EL, EL0 = 4., 3., -84.

    def __init__(self, head, posed, body):
        inverse = head.matrix.inverted()
        points = [inverse@p for p in posed]
        skull = []
        self.points = points
        self.normals = [V((0, 0, 0)) for _ in points]
        self.patches = []
        for face, region in zip(head.base.faces, head.base.sets):
            if region not in (1, 17, 22) or max(points[i].z for i in face) < 1.44:
                continue
            for j in range(1, len(face)-1):
                indices = (face[0], face[j], face[j+1])
                a, b, c = (points[i] for i in indices)
                normal = (b-a).cross(c-a)
                if normal.length_squared < 1e-20:
                    continue
                skull.append(indices)
                for k in indices:
                    self.normals[k] += normal
            if region == 17 and max(points[i].z for i in face) > 1.505:
                self.patches.append(face)
        self.skull = BVHTree.FromPolygons(points, skull, all_triangles=True)
        for n in self.normals:
            n.normalize()
        # Every skin surface near the head: the sculpted brows, lids, eyes and pinnae too.
        skin_points, skin_faces, body_faces = [], [], []
        for batch in (body, head.batch):
            offset = len(skin_points)
            local = [inverse@p for p in batch.v]
            skin_points.extend(local)
            for face in batch.faces:
                if min(local[i].z for i in face) > 1.36:
                    # A bent quad can be exported along either diagonal. Guard both.
                    cuts = ((0, 1, 2), (0, 2, 3), (0, 1, 3), (1, 2, 3)) if len(face) == 4 else \
                        tuple((0, j, j+1) for j in range(1, len(face)-1))
                    tris = [tuple(offset+face[i] for i in cut) for cut in cuts]
                    skin_faces.extend(tris)
                    if batch is body:
                        body_faces.extend(tris)
        self.skin_points = skin_points
        self.skin_faces = skin_faces
        self.collider = BVHTree.FromPolygons(skin_points, skin_faces)
        # The shell is the first skin surface seen from the head centre, smoothed.
        # Seen from inside, the pinnae stand outside it and the eyes behind the lids.
        inner = BVHTree.FromPolygons(skin_points, body_faces)
        azs = np.arange(-180, 180.1, self.STEP_AZ)
        els = np.arange(self.EL0, 90.1, self.STEP_EL)
        grid = np.full((len(els), len(azs)), np.nan)
        for i, el in enumerate(els):
            for j, az in enumerate(azs):
                hit = inner.ray_cast(CENTRE, sph(az, el), .2)[0]
                if hit is not None:
                    grid[i, j] = (hit-CENTRE).length
        for j in range(len(azs)):
            column = grid[:, j]
            good = ~np.isnan(column)
            column[~good] = np.interp(np.flatnonzero(~good), np.flatnonzero(good), column[good])
        grid[-1] = grid[-1].mean()
        for _ in range(3):
            padded = np.vstack([grid[:1], grid, grid[-1:]])
            grid = (padded[:-2]+padded[1:-1]*2+padded[2:])*.25
            grid[:, :-1] = (np.roll(grid[:, :-1], 1, axis=1)+grid[:, :-1]*2+np.roll(grid[:, :-1], -1, axis=1))*.25
            grid[:, -1] = grid[:, 0]
            grid[-1] = grid[-1].mean()
        self.grid = grid

    def radius(self, d):
        az = degrees(atan2(d.x, d.y))
        el = degrees(asin(max(-1., min(1., d.z/d.length))))
        g = self.grid
        i = min(g.shape[0]-1.001, max(0., (el-self.EL0)/self.STEP_EL))
        j = min(g.shape[1]-1.001, (az+180)/self.STEP_AZ)
        i0, j0 = int(i), int(j)
        fi, fj = i-i0, j-j0
        return float((g[i0, j0]*(1-fj)+g[i0, j0+1]*fj)*(1-fi)+(g[i0+1, j0]*(1-fj)+g[i0+1, j0+1]*fj)*fi)

    def gap(self, p):
        """Clearance of ``p`` over the nearest skin surface: its distance, negative
        when it lies on the head's side of that surface (behind a pinna, inside the skin)."""
        hit, normal, _, dist = self.collider.find_nearest(p)
        if hit is None:
            return 1.
        radial = (p-CENTRE).normalized()
        return dist if (p-hit).dot(radial) >= 0 else -dist

    def cap(self, batch, matrix):
        """A thin liner hugging the cranium, darker than any strand over it."""
        rotate = matrix.to_3x3()
        cache = {}
        self.cap_vertices = []

        def vertex(p, n):
            key = tuple(round(c, 6) for c in p)
            if key not in cache:
                margin = p.z-line_height(azimuth(p))-.004
                out = (p-CENTRE).normalized()
                height = .0004+.0008*smooth(margin/.020)
                q = p+n*height
                i = batch.vertex(matrix@q, (.3, 0., .25), None)
                flow = (out.cross(V((0, 0, 1))).cross(out) if abs(out.z) < .98 else V((0, -1, 0)))
                flow = -flow if flow.z > 0 else flow
                batch.uv[i] = (.5, 0.)
                batch.uv1[i] = batch.uv2[i] = (0., 0.)
                batch.tangent[i] = rotate@(flow-n*flow.dot(n)).normalized()
                self.cap_vertices.append((i, q, n))
                cache[key] = i
            return cache[key]

        for face in self.patches:
            corners = [(self.points[i], self.normals[i]) for i in face]
            polygon = []
            for (a, na), (b, nb) in zip(corners[-1:]+corners[:-1], corners):
                fa = a.z-line_height(azimuth(a))-.004
                fb = b.z-line_height(azimuth(b))-.004
                if (fa > 0) != (fb > 0):
                    t = fa/(fa-fb)
                    polygon.append((a.lerp(b, t), na.lerp(nb, t).normalized()))
                if fb > 0:
                    polygon.append((b, nb))
            if len(polygon) >= 3:
                batch.face([vertex(p, n) for p, n in polygon], CAP)


@dataclass
class Guide:
    region: str
    points: list              # (unit direction, height of the lock's underside over the shell)
    width: float              # metres across the root
    thick: float = .006       # depth of the fibre layers over the underside
    gather: float = .92       # share of the width drawn into the point
    tone: float = .5          # COLOR_0.b about which the lock's strands vary
    fibres: int = 0
    stagger: float = .022     # metres of lock over which the roots are spread
    cut: float = 1.           # t at the tip: below 1 for trimmed, blunt fibres


class Path:
    """Arc-length table of a guide: directions, heights and the lift that clears the skin."""

    def __init__(self, scalp, guide, samples=56):
        pts = guide.points
        dirs = [p[0].normalized() for p in pts]
        hs = [p[1] for p in pts]
        dirs = [dirs[0]*2-dirs[1]]+dirs+[dirs[-1]*2-dirs[-2]]
        hs = [hs[0]]+hs+[hs[-1]]
        raw = []
        for k in range(samples*4+1):
            x = k/(samples*4)*(len(pts)-1)
            i = min(len(pts)-2, int(x))
            f = x-i
            a, b, c, d = dirs[i:i+4]
            ha, hb, hc, hd = hs[i:i+4]
            w = (-.5*f**3+f*f-.5*f, 1.5*f**3-2.5*f*f+1, -1.5*f**3+2*f*f+.5*f, .5*f**3-.5*f*f)
            u = (a*w[0]+b*w[1]+c*w[2]+d*w[3]).normalized()
            h = ha*w[0]+hb*w[1]+hc*w[2]+hd*w[3]
            raw.append((u, h))
        points = [CENTRE+u*(scalp.radius(u)+h) for u, h in raw]
        arc = [0.]
        for a, b in zip(points, points[1:]):
            arc.append(arc[-1]+(b-a).length)
        self.length = arc[-1]
        self.s = np.linspace(0, 1, samples)
        target = self.s*arc[-1]
        self.dirs, self.h = [], np.zeros(samples)
        k = 0
        for n, x in enumerate(target):
            while k < len(arc)-2 and arc[k+1] < x:
                k += 1
            f = (x-arc[k])/max(1e-9, arc[k+1]-arc[k])
            self.dirs.append(raw[k][0].lerp(raw[k+1][0], f).normalized())
            self.h[n] = lerp(raw[k][1], raw[k+1][1], f)
        self.lift = np.zeros(samples)
        self.scalp = scalp

    def at(self, s):
        x = min(len(self.s)-1.0001, max(0., s*(len(self.s)-1)))
        i = int(x)
        f = x-i
        d = self.dirs[i].lerp(self.dirs[i+1], f).normalized()
        return d, lerp(self.h[i], self.h[i+1], f), lerp(self.lift[i], self.lift[i+1], f)

    def frame(self, s):
        """Direction, height, lift and the lock's side vector (tangent to the shell, across the flow)."""
        e = .5/(len(self.s)-1)
        d, h, lift = self.at(s)
        a, b = self.at(max(0., s-e)), self.at(min(1., s+e))
        pa = CENTRE+a[0]*(self.scalp.radius(a[0])+a[1])
        pb = CENTRE+b[0]*(self.scalp.radius(b[0])+b[1])
        along = (pb-pa).normalized()
        up = (d-along*d.dot(along)).normalized()
        return d, h, lift, up.cross(along)


class Fibre:
    __slots__ = ("guide", "across", "depth", "start", "end", "fly", "fly_dir", "tone", "segments", "centres", "lifts", "cut", "drift")


def gathering(s):
    """Share of the full tip gather reached at ``s``: none over the inner lock, then quadratic."""
    return max(0., (s-.3)/.7)**2


def place(scalp, path, guide, fibre, s, root_height=.0011):
    """Centre of a fibre at guide parameter ``s``."""
    d, h, lift, side = path.frame(s)
    q = gathering(s)
    gather = guide.gather*(.6 if fibre.fly else 1.)
    layer = h+fibre.depth*guide.thick*(1-gather*q)
    rise = smooth((s-fibre.start)*path.length/.016)
    height = root_height+(layer-root_height)*rise+lift
    across = (fibre.across+fibre.drift*(s-.5))*guide.width*.5*(1-gather*q)
    shell = scalp.radius(d)
    u = (d+side*(across/(shell+height))).normalized()
    p = CENTRE+u*(scalp.radius(u)+height)
    if fibre.fly:
        p += fibre.fly_dir*(fibre.fly*smooth((s-.45)/.55)**2)
    return p, u


def style():
    """The cut: a left side part, a fringe swept over the right brow, a crown whorl
    turning back, sides swept back past the ears and a nape converging in a V."""
    guides = []

    def add(region, points, width, **shape):
        guides.append(Guide(region, [(d, h) for d, h in points], width, **shape))

    # Fringe right of the part: rooted along the top, swept forward and to the right,
    # tips gathered over the upper brow with small openings between them.
    add("fringe", [(mer(-19, 74), .003), (mer(-7, 52), .014), (mer(3, 32), .015), (mer(9, 15), .011), (mer(9, 3), .008),
                   (mer(5, -10), .006)],
        .042, thick=.010, tone=.55)
    add("fringe", [(mer(-13, 94), .005), (mer(2, 70), .020), (mer(16, 45), .020), (mer(26, 22), .015), (mer(30, 2), .009)],
        .052, thick=.012, tone=.6)
    add("fringe", [(mer(4, 106), .007), (mer(16, 82), .026), (mer(34, 58), .026), (mer(46, 30), .022), (mer(52, 10), .020)],
        .056, thick=.014, tone=.5)
    add("fringe", [(mer(22, 112), .009), (mer(36, 90), .030), (mer(54, 66), .030), (mer(68, 45), .027), (mer(75, 32), .032)],
        .058, thick=.014, tone=.62)
    add("fringe", [(mer(6, 54), .002), (mer(9, 40), .008), (mer(12, 26), .008), (mer(14, 13), .007), (mer(15, 3), .006),
                   (mer(12, -7), .005)],
        .040, thick=.007, tone=.45, stagger=.016)
    add("fringe", [(mer(29, 42), .002), (mer(33, 30), .008), (mer(38, 18), .008), (mer(42, 8), .007), (mer(44, 2), .007)],
        .040, thick=.006, tone=.48, stagger=.014)
    add("fringe", [(mer(17, 46), .002), (mer(20, 33), .008), (mer(24, 21), .008), (mer(28, 10), .007), (mer(30, 2), .006)],
        .038, thick=.006, tone=.5, stagger=.014)
    # Left of the part: the smaller side, falling over the left brow and temple.
    add("fringe", [(mer(-25, 76), .003), (mer(-32, 56), .014), (mer(-34, 34), .015), (mer(-31, 14), .010), (mer(-28, 4), .007)],
        .042, thick=.010, tone=.58)
    add("fringe", [(mer(-30, 98), .006), (mer(-46, 74), .022), (mer(-56, 50), .024), (mer(-64, 30), .024), (mer(-68, 18), .028)],
        .054, thick=.013, tone=.52)
    add("fringe", [(mer(-17, 62), .002), (mer(-15, 46), .008), (mer(-11, 28), .009), (mer(-8, 12), .008), (mer(-7, 1), .007),
                   (mer(-9, -8), .006)],
        .040, thick=.007, tone=.42, stagger=.016)
    add("fringe", [(mer(-44, 30), .0015), (mer(-50, 18), .007), (mer(-55, 8), .007), (mer(-57, 2), .007)],
        .036, thick=.006, tone=.44, stagger=.014)
    # Top fill either side of the part, flowing down over the upper sides.
    add("top", [(mer(24, 94), .008), (sph(110, 56), .024), (sph(122, 47), .030), (sph(132, 39), .032), (sph(141, 32), .040)],
        .058, thick=.014, tone=.55)
    add("top", [(mer(-22, 96), .008), (sph(-110, 54), .022), (sph(-122, 45), .028), (sph(-132, 37), .030), (sph(-141, 30), .036)],
        .056, thick=.014, tone=.5)
    # Crown: a whorl left of centre, its locks spiralling out and bending down the back.
    whorl = sph(-172, 50)
    east = V((0, 0, 1)).cross(whorl).normalized()
    north = whorl.cross(east)

    def around(angle, arc):
        a, r = radians(angle), radians(arc)
        return (whorl*cos(r)+(north*cos(a)+east*sin(a))*sin(r)).normalized()

    # The whorl itself: one short lock lying flat and turning around it.
    add("crown", [(around(200, 3), .003), (around(160, 12), .010), (around(132, 22), .014), (around(114, 31), .016)],
        .040, thick=.008, tone=.55, stagger=.010)
    for k, beta in enumerate((-124, -94, -64, -34, -4, 26, 56, 86, 116)):
        beta += 180  # zero points down the back
        # Locks running down the back lift their tips; those turning over the top lie flat.
        over = smooth((abs(beta-180)-50)/60)
        add("crown", [(around(beta, 2), .005), (around(beta+16, 22), lerp(.024, .015, over)), (around(beta+30, 44), lerp(.030, .018, over)),
                      (around(beta+34, 66), lerp(.032, .020, over)), (around(beta+28, 82), lerp(.042, .016, over))],
            .066, thick=.015, tone=.5+.08*sin(k*2.1), stagger=.026)
    for sign in (-1, 1):
        full = 1 if sign > 0 else .9
        # Temple swept back in an arc, tip lifting out of the silhouette.
        add("side", [(sph(sign*56, 36), .004), (sph(sign*70, 29), .016), (sph(sign*90, 19), .022),
                     (sph(sign*110, 10), .028), (sph(sign*126, 4), .052*full)], .056, thick=.012, tone=.56)
        add("side", [(sph(sign*72, 52), .005), (sph(sign*92, 43), .024), (sph(sign*112, 33), .028),
                     (sph(sign*130, 23), .034), (sph(sign*143, 16), .058*full)], .062, thick=.014, tone=.52)
        # Over the top of the ear, flicking out behind it.
        add("side", [(sph(sign*86, 30), .004), (sph(sign*96, 14), .016), (sph(sign*105, -1), .020),
                     (sph(sign*114, -8), .026), (sph(sign*125, -13), .052*full)], .056, thick=.011, tone=.48)
        # Temple fill between the fringe and the swept sides.
        add("side", [(sph(sign*62, 40), .003), (sph(sign*72, 28), .009), (sph(sign*84, 17), .011),
                     (sph(sign*96, 9), .013), (sph(sign*108, 4), .026*full)], .054, thick=.010, tone=.5)
        # The sideburn narrows to a point just in front of the ear.
        add("sideburn", [(sph(sign*77, 24), .002), (sph(sign*76, 12), .0035), (sph(sign*74, 0), .011),
                         (sph(sign*74, -10), .020), (sph(sign*68, -21), .027)], .03466, thick=.005, tone=.5, gather=.91, stagger=.014)
        # Face frame: falls from the temple over the sideburn's top.
        add("side", [(sph(sign*60, 32), .003), (sph(sign*66, 19), .009), (sph(sign*73, 8), .011),
                     (sph(sign*80, -1), .014), (sph(sign*83, -6), .018)], .046, thick=.009, tone=.52)
        # Behind the ear.
        add("side", [(sph(sign*112, 26), .005), (sph(sign*119, 6), .016), (sph(sign*125, -14), .020),
                     (sph(sign*134, -34), .048*full)], .056, thick=.011, tone=.46)
    # Back: two tiers of layers beneath the crown, sweeping asymmetrically, then a V at the nape.
    for az, drift, tone in ((-146, -14, .46), (-166, 10, .5), (176, -12, .44), (156, 14, .48), (136, 8, .44)):
        add("back", [(sph(az, 30), .005), (sph(az+drift*.6, 12), .016), (sph(az+drift, -8), .022),
                     (sph(az+drift*.7, -26), .032)], .060, thick=.012, tone=tone)
    for az, drift, tone, flick in ((-140, 12, .4, .048), (-160, -8, .42, .028), (180, 10, .38, .022),
                                   (160, -10, .4, .028), (140, -12, .4, .048)):
        add("back", [(sph(az, 6), .004), (sph(az+drift*.5, -12), .014), (sph(az+drift, -30), .016),
                     (sph(az+drift*.6, -42), flick)], .056, thick=.010, tone=tone)
    for az in (208, 194, 180, 166, 152):
        toward = 180+(az-180)*.25
        add("nape", [(sph(az, -24), .002), (sph(lerp(az, toward, .5), -38), .008), (sph(toward, -50), .008),
                     (sph(lerp(toward, 180, .5), -60), .007)], .040, thick=.006, tone=.3, gather=.95, stagger=.016)
    # A dark under-bed, close to the scalp beneath the nape layers.
    for az in (200, 180, 160):
        add("bed", [(sph(az, 10), .0015), (sph(az, -14), .003), (sph(lerp(az, 180, .4), -34), .0035),
                    (sph(lerp(az, 180, .7), -50), .003)], .060, thick=.003, tone=.2, gather=.9)
    return guides


def fibres_for(scalp, guides, rng, target=7200):
    paths = [Path(scalp, g) for g in guides]
    sizes = [g.width*p.length for g, p in zip(guides, paths)]
    scale = target/sum(sizes)
    for g, size in zip(guides, sizes):
        g.fibres = int(min(160, max(100, round(size*scale))))
    out = []
    for k, (g, path) in enumerate(zip(guides, paths)):
        seg = 6 if path.length < .075 else 7 if path.length < .14 else 8
        shift = rng.random()
        for n in range(g.fibres):
            f = Fibre()
            f.guide = k
            f.across = 2*((n*GOLDEN+shift) % 1)-1
            layer = (n*PLASTIC+shift*.37) % 1
            f.depth = layer*sqrt(max(0., 1-f.across**2))
            reach = min(.30, g.stagger/path.length)
            f.start = reach*rng.random()**1.6
            f.end = 1-.18*f.across**2-.06*rng.random()-.08*(1-layer)
            f.end = max(f.start+.35, f.end)
            f.fly = rng.uniform(.006, .014) if rng.random() < .05 and g.region not in ("bed", "sideburn") else 0.
            side = path.frame(.8)[3]
            f.fly_dir = (WIND*.55+path.at(.8)[0]*.65+side*rng.uniform(-.45, .45)).normalized()
            f.tone = min(.98, max(.02, g.tone+rng.uniform(-.14, .14)))
            f.segments = seg
            f.cut = g.cut
            # A little wander across the lock, so neighbouring fibres neither run in step nor sit
            # at regular spacings: combed parallel lines read as a lattice where locks overlap.
            f.drift = rng.uniform(-1, 1)*(.05 if g.region in ("fringe", "sideburn", "nape", "bed") else .16)
            f.across += rng.uniform(-.03, .03)
            out.append(f)
    return paths, out


def clear_guides(scalp, guides, paths, passes=4):
    """Raise each lock's underside wherever any part of its width would touch skin."""
    probe = Fibre()
    probe.fly, probe.depth, probe.start, probe.drift = 0., 0., 0., 0.
    for _ in range(passes):
        moved = 0.
        for g, path in zip(guides, paths):
            need = np.zeros(len(path.s))
            for i, s in enumerate(path.s):
                wanted = lerp(.0010, .0026, smooth(s*path.length/.02))
                for a in (-1, -.5, 0, .5, 1):
                    probe.across = a
                    p, _ = place(scalp, path, g, probe, s)
                    need[i] = max(need[i], wanted-scalp.gap(p))
            need = np.maximum(need, 0)
            if need.max() <= 0:
                continue
            # Spread each correction smoothly along the lock so it never kinks.
            spread = np.zeros_like(need)
            for i, v in enumerate(need):
                if v > 0:
                    spread = np.maximum(spread, v*np.exp(-((np.arange(len(need))-i)/3.)**2))
            path.lift = np.minimum(path.lift+spread*1.05, .030)
            moved = max(moved, need.max())
        if moved < 2e-5:
            break


def build_fibres(scalp, guides, paths, fibres):
    for f in fibres:
        g, path = guides[f.guide], paths[f.guide]
        f.centres = [place(scalp, path, g, f, lerp(f.start, f.end, k/f.segments))[0] for k in range(f.segments+1)]
        f.lifts = [0.]*(f.segments+1)


def ribbons(fibres):
    """Ribbon vertices for every fibre in the head frame: edge 0 then edge 1 at each ring."""
    pos, nrm, tan, uv, owner = [], [], [], [], []
    for index, f in enumerate(fibres):
        c = f.centres
        n = len(c)-1
        for k in range(n+1):
            t = k/n*f.cut
            along = (c[min(n, k+1)]-c[max(0, k-1)]).normalized()
            out = (c[k]-CENTRE).normalized()
            up = (out-along*out.dot(along)).normalized()
            side = up.cross(along)
            w = half_width(t)
            for e, sign in ((0, -1), (1, 1)):
                pos.append(c[k]+side*(sign*w))
                nrm.append(up)
                tan.append(along)
                uv.append((float(e), t))
                owner.append((index, k))
    return pos, nrm, tan, uv, owner


def triangles(fibres):
    tris, base = [], 0
    for f in fibres:
        for k in range(f.segments):
            a0, a1, b0, b1 = base+2*k, base+2*k+1, base+2*k+2, base+2*k+3
            tris.append((a0, b0, a1))
            tris.append((a1, b0, b1))
        base += 2*(f.segments+1)
    return tris


def clear_skin(scalp, fibres):
    """Lift any ring of a fibre whose ribbon cuts the face, ears, eyes, brows or neck."""
    tris = triangles(fibres)
    first = []
    base = 0
    for f in fibres:
        first.append(base)
        base += f.segments*2
    owner = []
    for i, f in enumerate(fibres):
        owner.extend([i]*(f.segments*2))
    for attempt in range(40):
        pos = ribbons(fibres)[0]
        hits = BVHTree.FromPolygons(pos, tris, all_triangles=True, epsilon=.0003).overlap(scalp.collider)
        if not hits:
            return attempt
        bump = {}
        for tri, _ in hits:
            i = owner[tri]
            k = (tri-first[i])//2
            for j, amount in ((k, .0012), (k+1, .0012), (k-1, .0006), (k+2, .0006)):
                if 0 <= j <= fibres[i].segments:
                    bump[i, j] = max(bump.get((i, j), 0.), amount)
        for (i, j), amount in bump.items():
            c = fibres[i].centres[j]
            fibres[i].centres[j] = c+(c-CENTRE).normalized()*amount
            fibres[i].lifts[j] += amount
    raise ValueError(f"{len(hits)} unresolved strand and skin intersections")


# The game's strand shader moves every ribbon vertex at run time (RiderMaterial.ts, hairMaterial).
# It widens each ribbon to a minimum on-screen width, then lets the outer length flutter by t^2:
# a sideways wave and shiver, a pulse along NORMAL and, with speed, a push back along the head
# node's +Z (the world's -Y). At full speed a tip moves up to 2.2 cm, enough to drive fringe tips
# into the brow and sideburns into the ear. Those tips are floated clear of every extreme here.
GAME_WIND = {"speedsMetresPerSecond": (21., 26.), "fullSpeed": 26., "chaseDistanceMetres": 3.65,
        "verticalFovDegrees": 70., "viewportPixels": 1080, "minimumPixels": .8}


def flutter_states():
    """Extremes of the run-time displacement: speed share, sideways wave and normal pulse."""
    return [(speed/GAME_WIND["fullSpeed"], side, pulse) for speed in GAME_WIND["speedsMetresPerSecond"]
            for side in (-1., 0., 1.) for pulse in (-1., 1.)]


def fluttered(pos, nrm, tan, uv, back, state):
    """Ribbon vertices displaced as the game's vertex stage displaces them, for one extreme."""
    sp, wave, pulse = state
    t = uv[:, 1:2]
    side = np.cross(nrm, tan)
    side /= np.linalg.norm(side, axis=1)[:, None]
    px = 2*np.tan(np.radians(GAME_WIND["verticalFovDegrees"]/2))/GAME_WIND["viewportPixels"]
    wanted = min(GAME_WIND["chaseDistanceMetres"]*px*GAME_WIND["minimumPixels"]*.5, .0045)*(1-.7*t*t)
    authored = .000125+.001075*(1-t)**1.9
    widen = side*(2*uv[:, 0:1]-1)*np.maximum(wanted-authored, 0)
    amp = t*t*(sp*.016+.0025)
    delta = side*wave+nrm*(.5*pulse+.35*sp)+back[None, :]*(1.2*sp)
    return pos+widen+delta*amp


def clear_wind(scalp, fibres, back, margin=.0006, attempts=40):
    """Float any ring whose ribbon the game's flutter would drive into skin, and the rest of
    the fibre toward its tip with it. Floats are horizontal in the head frame wherever the skin
    faces forward or sideways, so the fringe keeps its place in front view and the sides in profile.
    Returns the passes taken and the largest float of any ring, in metres."""
    tris = triangles(fibres)
    owner, first = [], []
    for i, f in enumerate(fibres):
        first.append(len(owner))
        owner.extend([i]*(f.segments*2))
    ring0, n = [], 0
    for f in fibres:
        ring0.append(n)
        n += f.segments+1
    back = np.array(tuple(back))
    states = flutter_states()
    floated = 0.
    for attempt in range(attempts):
        pos, nrm, tan, uv, _ = ribbons(fibres)
        P = np.array([tuple(v) for v in pos])
        N = np.array([tuple(v) for v in nrm])
        T = np.array([tuple(v) for v in tan])
        UV = np.array(uv)
        need = {}
        for state in states:
            moved = fluttered(P, N, T, UV, back, state)
            tree = BVHTree.FromPolygons(moved.tolist(), tris, all_triangles=True)
            for tri, _ in tree.overlap(scalp.collider):
                i = owner[tri]
                k = (tri-first[i])//2
                for j in (k, k+1):
                    r = ring0[i]+j
                    a, b = moved[2*r], moved[2*r+1]
                    depth = margin+np.linalg.norm(b-a)*.5-scalp.gap(V(tuple((a+b)*.5)))
                    need[i, j] = max(need.get((i, j), 0.), depth, .0004)
        if not need:
            return attempt, floated
        by_fibre = {}
        for (i, j), v in need.items():
            by_fibre.setdefault(i, {})[j] = v
        for i, wanted in by_fibre.items():
            f = fibres[i]
            for k in range(1, f.segments+1):
                # Rigid toward the tip from each ring that needs it, easing in before it.
                amount = max(v*(1. if k >= j else np.exp(-((j-k)/2.)**2)) for j, v in wanted.items())
                if amount < 1e-5:
                    continue
                c = f.centres[k]
                normal = scalp.collider.find_nearest(c)[1]
                normal = normal if normal.dot(c-CENTRE) > 0 else -normal
                flat = V((normal.x, normal.y, 0))
                direction = flat.normalized() if flat.length > .5 else normal
                f.centres[k] = c+direction*amount
                f.lifts[k] += amount
                floated = max(floated, f.lifts[k])
    raise ValueError("strand tips still meet skin under the game's flutter")


def occlusion(scalp, points, normals, hair, rays=20, reach=.028):
    """Ray-traced occlusion by the strands above and the skin around each point."""
    dirs = []
    for j in range(rays):
        r = sqrt((j+.5)/rays)
        a = 2.39996322973*j
        dirs.append((r*cos(a), r*sin(a), sqrt(1-r*r)))
    out = []
    for p, n in zip(points, normals):
        t = n.cross(V((1, 0, 0)) if abs(n.x) < .8 else V((0, 1, 0))).normalized()
        b = n.cross(t)
        o = p+n*.0004
        occ = 0.
        for x, y, z in dirs:
            d = t*x+b*y+n*z
            hit = hair.ray_cast(o, d, reach)
            dist = hit[3] if hit[0] is not None else None
            skin = scalp.collider.ray_cast(o, d, reach)
            if skin[0] is not None and (dist is None or skin[3] < dist):
                dist = skin[3]
            if dist is not None:
                occ += (1-dist/reach)**.5
        out.append(max(.06, 1-occ/rays))
    return out


def build_groom(head, batch, cap, posed, body, target=7200):
    rng = Random(720643)
    scalp = Scalp(head, posed, body)
    scalp.cap(cap, head.matrix)
    guides = style()
    paths, fibres = fibres_for(scalp, guides, rng, target)
    clear_guides(scalp, guides, paths)
    build_fibres(scalp, guides, paths, fibres)
    repairs = clear_skin(scalp, fibres)
    # The game's wind, in the head frame: back along the head node's +Z, which is the world's -Y.
    back = head.matrix.to_3x3().inverted()@V((0, -1, 0))
    wind_passes, wind_float = clear_wind(scalp, fibres, back)
    repairs += clear_skin(scalp, fibres)
    pos, nrm, tan, uv, owner = ribbons(fibres)
    tris = triangles(fibres)
    hair = BVHTree.FromPolygons(pos, tris, all_triangles=True)
    # One occlusion sample per ring, shared by its two edges.
    ring_points = pos[0::2]
    ring_points = [(a+b)*.5 for a, b in zip(pos[0::2], pos[1::2])]
    ring_ao = occlusion(scalp, ring_points, nrm[0::2], hair)
    cap_ao = occlusion(scalp, [q for _, q, _ in scalp.cap_vertices], [n for _, _, n in scalp.cap_vertices], hair)
    for (i, _, _), ao in zip(scalp.cap_vertices, cap_ao):
        cap.col[i] = (max(.05, .55*ao), 0., .25)
    m = head.matrix
    r = m.to_3x3()
    colours = []
    for (index, k), (e, t) in zip(owner, uv):
        colours.append((ring_ao[len(colours)//2], t, fibres[index].tone, 1.))
    batch.fibres = {
        "position": np.array([tuple(m@p) for p in pos], dtype=np.float64),
        "normal": np.array([tuple((r@n).normalized()) for n in nrm], dtype=np.float64),
        "tangent": np.array([tuple((r@t).normalized()) for t in tan], dtype=np.float64),
        "uv": np.array(uv, dtype=np.float64),
        "color": np.array(colours, dtype=np.float64),
        "indices": np.array(tris, dtype=np.uint32),
        "segments": np.array([f.segments for f in fibres], dtype=np.int32),
        "centre": tuple(m@CENTRE)}
    # The exporter needs a node with this material. Its primitive is replaced after export.
    first = 2*(fibres[0].segments+1)
    ids = [batch.vertex(m@pos[i], (1., uv[i][1], .5), None) for i in range(first)]
    for i in ids:
        batch.uv[i] = uv[i]
        batch.uv1[i] = batch.uv2[i] = (0., 0.)
        batch.tangent[i] = r@tan[i]
    for a, b, c in tris[:fibres[0].segments*2]:
        batch.face((ids[a], ids[b], ids[c]), HAIR)
    regions = {}
    for g in guides:
        regions.setdefault(g.region, [0, 0])
        regions[g.region][0] += 1
        regions[g.region][1] += g.fibres
    lengths = [p.length for p in paths]
    rings = sum(f.segments+1 for f in fibres)
    return {"mesh": HAIR, "cap": CAP, "capMaterial": CAP, "technique": "guide locks filled with tapered ribbon fibres over a dark skull cap",
            "guides": len(guides), "fibres": len(fibres), "fibresPerGuide": [min(g.fibres for g in guides), max(g.fibres for g in guides)],
            "segmentsPerFibre": sorted({f.segments for f in fibres}), "vertices": 2*rings, "triangles": len(tris),
            "flyaways": sum(1 for f in fibres if f.fly), "flyawayShare": round(sum(1 for f in fibres if f.fly)/len(fibres), 4),
            "tipGather": [min(g.gather for g in guides), max(g.gather for g in guides)],
            "guideRegions": {k: {"guides": v[0], "fibres": v[1]} for k, v in regions.items()},
            "guideLengthCm": [round(min(lengths)*100, 1), round(max(lengths)*100, 1)],
            "skinClearanceRepairPasses": repairs,
            "gameFlutterClearance": {"passes": wind_passes, "largestTipFloatMm": round(wind_float*1000, 2),
                                     "states": len(flutter_states()), **GAME_WIND},
            "maximumGuideLiftMm": round(max(float(p.lift.max()) for p in paths)*1000, 2),
            "occlusion": {"rays": 20, "reachMetres": .028, "ringMean": round(float(np.mean(ring_ao)), 3),
                          "capMean": round(float(np.mean(cap_ao)), 3)},
            "ribbon": {"halfWidthMetres": ".000125 + .001075 (1 - t)^1.9", "uv0": "x: edge 0/1 along cross(normal, tangent); y: t",
                       "color0": {"r": "ray-traced occlusion", "g": "t", "b": "strand tone"},
                       "normal": "out of the scalp", "tangent": "unit, root to tip"}}
