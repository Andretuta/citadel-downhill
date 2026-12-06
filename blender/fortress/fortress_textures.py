"""Baked limestone and alpine ground-cover surfaces. RGB is sRGB; heights are in texels."""
import math

import numpy as np


SIZE = 2048


class NoiseField:
    def __init__(self, seed, size=SIZE):
        self.rng = np.random.default_rng(seed)
        axis = (np.arange(size, dtype=np.float32) + .5) / size
        self.u, self.v = axis[None, :], axis[:, None]

    def noise(self, nx, ny=None, uv=None):
        ny = nx if ny is None else ny
        u, v = (self.u, self.v) if uv is None else uv
        x, y = u * nx, v * ny
        ix, iy = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
        x, y = (x - ix).astype('f'), (y - iy).astype('f')
        x, y = x*x*(3-2*x), y*y*(3-2*y)
        a = self.rng.standard_normal((ny, nx), dtype=np.float32)
        ix, iy = ix % nx, iy % ny
        jx, jy = (ix+1) % nx, (iy+1) % ny
        return ((1-y) * (a[iy, ix]*(1-x) + a[iy, jx]*x)
                + y * (a[jy, ix]*(1-x) + a[jy, jx]*x))


def smooth(low, high, value):
    t = np.clip((value-low)/(high-low), 0, 1)
    return t*t*(3-2*t)


def normal_rgb(height):
    dx = (np.roll(height, 1, 1) - np.roll(height, -1, 1)) * .5
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * .5
    inv = 1 / np.sqrt(1 + dx*dx + dy*dy)
    return np.uint8(np.stack((dx*inv, dy*inv, inv), axis=2)*127.5 + 128)


def quarry(seed):
    field = NoiseField(seed)
    n = field.noise
    u = field.u + .018*n(6, 9) + .0015*n(41, 37)
    v = field.v + .014*n(7, 5) + .0015*n(52, 33)
    uv = u, v
    bedding = n(12, 67, uv)
    inclusions = n(73, 109, uv)
    calcite = np.exp(-14*abs(n(12, 17, uv) + .24*n(43, 61)))
    shale = np.exp(-9*abs(n(9, 38, uv) + .26*n(71, 42)))
    grain = n(623, 748)
    pits = smooth(.60, 1.45, -n(190, 262, uv) - .39*n(397))
    shell = smooth(.7, 1.6, n(326, 214, uv))
    # A mason's pick leaves short banks of broken parallel grooves. Distinct
    # tool angles, warped strata and isolated hard inclusions interrupt them.
    tool = n(23, 28)
    cut = np.zeros_like(pits)
    for a, b, gate in ((74, 111, tool), (-116, 68, -tool)):
        stroke = np.maximum(0, np.cos(math.tau*(a*field.u+b*field.v)+.73*n(13, 18)+.39*n(55, 49)))**5
        cut += stroke*smooth(.38, 1.10, gate+.55*n(77, 60))
    height = (6*bedding+2.7*inclusions+2.7*calcite-2.1*shale-4.2*pits
              +1.4*shell+.52*grain-2.55*cut)
    value = 4*bedding+3.3*inclusions+12*calcite-10*shale-16*pits+6*shell+2.3*grain-7*cut
    return height, value, calcite, shale


def invert_cobbles():
    """Rounded, partly submerged cobbles in the culvert floor's UV chart."""
    rng = np.random.default_rng(94376)
    rows, cols = int(.28*SIZE)+1, SIZE-int(.66*SIZE)
    y,x = np.mgrid[:rows,:cols].astype('f')
    u = x/24 + .26*np.sin(y/32) + .14*np.sin((x+y)/14)
    v = y/19 + .19*np.sin(x/33)
    i,j = np.floor(u).astype(int),np.floor(v).astype(int)
    sites = rng.uniform(.06,.94,(45,43,2))
    tint = rng.uniform(-.6,1,(45,43))
    nearest=np.full_like(u,8);second=nearest.copy()
    mineral=np.zeros_like(u)
    for dy in (-1,0,1):
        for dx in (-1,0,1):
            a,b=(i+dx)%43,(j+dy)%45
            dist=np.hypot(u-i-dx-sites[b,a,0],v-j-dy-sites[b,a,1])
            closer=dist<nearest
            mineral=np.where(closer,tint[b,a],mineral)
            second=np.where(closer,nearest,np.minimum(second,dist))
            nearest=np.minimum(nearest,dist)
    rim=smooth(.02,.31,second-nearest)
    dome=rim*np.maximum(0,1-.64*nearest**2)
    height=4.2*dome
    value=(10+13*mineral)*rim-12*(1-rim)+5*dome
    return np.s_[:rows,-cols:], height, value


def scatter_leaves(field, cushion):
    """Scatter individual overlapping rosettes and small clover clusters on a torus."""
    rng = field.rng
    size = len(cushion)
    leaves = np.zeros_like(cushion)
    clover = np.zeros_like(cushion)
    # A bank of asymmetric shoots is scattered without a cell grid. Each
    # stamp carries a raised midrib, pointed blade and sun-catching margin.
    for species, count, radius_range in (('moss', 67000, (4, 11)), ('moss', 19000, (10, 21)),
                                         ('clover', 640, (10, 24))):
        layer = clover if species == 'clover' else leaves
        for _ in range(64):
            r = rng.integers(*radius_range)
            y, x = np.mgrid[-r:r+1, -r:r+1].astype('f') / r
            angle = rng.uniform(0, math.tau)
            x, y = x*np.cos(angle)-y*np.sin(angle), (x*np.sin(angle)+y*np.cos(angle))*rng.uniform(.81, 1.29)
            d = np.hypot(x, y)
            theta = np.arctan2(y, x)
            if species == 'clover':
                a = (theta + math.pi/3) % (math.tau/3) - math.pi/3
                axial, width = d*np.cos(a), abs(d*np.sin(a))
                breadth = .32*np.sqrt(np.clip(1-((axial-.55)/.43)**2, 0, 1))
                notch = .12*np.exp(-(width/.095)**2)
                blade = smooth(0, .10, breadth-width)*smooth(0, .10, .99-notch-axial)
                stamp = blade*(.46+.48*axial+.13*np.exp(-width*25))
            else:
                arms = rng.integers(5, 9)
                a = theta + .31*d + .15*np.sin(2*theta+angle)
                reach = .85+.13*np.sin(3*theta-angle)
                blade = np.maximum(0, .5+.5*np.cos(arms*a))**2.8
                length = .12+reach*blade
                stamp = smooth(0, .13, length-d)*(.30+.52*d+.20*blade)
            stamp = np.asarray(stamp, dtype='f')
            for cy, cx in rng.integers(0, size, (count//64, 2)):
                if rng.random() > .12 + .87*cushion[cy, cx]:
                    continue
                value = stamp*rng.uniform(.64, 1.12)
                if r <= cy < size-r and r <= cx < size-r:
                    roi = layer[cy-r:cy+r+1, cx-r:cx+r+1]
                    np.maximum(roi, value, out=roi)
                else:
                    indices = np.ix_(np.arange(cy-r, cy+r+1)%size, np.arange(cx-r, cx+r+1)%size)
                    layer[indices] = np.maximum(layer[indices], value)
    return leaves, clover


def ground_cover():
    f = NoiseField(73391)
    n = f.noise
    warped = f.u+.021*n(8)+.002*n(47), f.v+.024*n(9)+.003*n(51)
    mound = .72*n(12, 15, warped) + .48*n(31, 33, warped) + .22*n(74, 69)
    velvet = n(160, 141)
    soil = n(370, 481)
    # Hummock height governs both the boundary with humus and the survival
    # of individual shoots. Low valleys collect damp soil and exposed grit.
    cushion = smooth(-.98, .43, mound+.20*velvet+.10*soil)
    leaves, clover = scatter_leaves(f, cushion)
    fine = n(690, 813)
    grazing = np.clip(.36 + .24*mound+.13*velvet+.48*leaves+.31*clover+.07*fine, 0, 1)
    palette = np.array([[19,32,10],[43,75,20],[78,123,33],[108,152,46]], dtype='f')
    moss = np.stack([np.interp(grazing, (0,.39,.73,1), ch) for ch in palette.T], axis=2)
    moss += clover[:,:,None] * np.array([6,8,5])
    grit = smooth(.81, 1.51, soil+.38*fine)
    duff = smooth(.50, 1.30, n(159, 77, warped))*smooth(.15, .81, velvet)
    humus = np.stack([base+soil*gain+fine*1.9+grit*pebble+duff*straw
                      for base,gain,pebble,straw in ((24,5,22,19),(31,4,17,10),(15,3,12,4))], axis=2)
    alb = humus + (moss-humus)*cushion[:,:,None]
    h = (12*mound + 3.3*velvet + .52*fine)*cushion + 5.3*leaves + 5.4*clover + 1.7*soil*(1-cushion)
    return np.uint8(np.clip(alb, 0, 255)), normal_rgb(h)
