"""Build two seamless eight-metre material samples in the supplied staging directory."""
from pathlib import Path
import sys

import numpy as np
from PIL import Image


SIZE = 1024
METRES = 8
v, u = np.indices((SIZE, SIZE), dtype=np.float64) / SIZE


def wash(cols, rows, seed):
    """Periodic soft pigment field with independent brush lengths on each axis."""
    grid = np.random.default_rng(seed).uniform(-1, 1, (rows, cols))
    x, y = u*cols, v*rows
    i, j = x.astype(int), y.astype(int)
    fx, fy = x-i, y-j
    fx, fy = fx*fx*(3-2*fx), fy*fy*(3-2*fy)
    lower = grid[j,i]*(1-fx) + grid[j,(i+1)%cols]*fx
    upper = grid[(j+1)%rows,i]*(1-fx) + grid[(j+1)%rows,(i+1)%cols]*fx
    return lower*(1-fy) + upper*fy


def save_pair(folder, name, pigment, relief):
    rgb = np.uint8(np.clip(pigment, 0, 255).round())
    Image.fromarray(rgb).save(folder / (name + '_Albedo.png'))
    # Relief is in metres. Image rows increase towards -UV.y in glTF's
    # OpenGL tangent convention; an upward-facing slope has positive green.
    dx = (np.roll(relief, -1, 1) - np.roll(relief, 1, 1)) * SIZE / (2*METRES)
    dy = (np.roll(relief, -1, 0) - np.roll(relief, 1, 0)) * SIZE / (2*METRES)
    normal = np.stack((-dx, dy, np.ones_like(dx)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    Image.fromarray(np.uint8(np.round((normal*.5+.5)*255))).save(folder / (name + '_Normal.png'))


def limestone(folder):
    rng = np.random.default_rng(7309)
    clouds = wash(5, 8, 4)
    brush = wash(42, 113, 13)
    coarse = wash(31, 24, 29)
    grit = wash(227, 193, 39)
    # Staggered, unequal ashlar lengths and courses. Both last joints meet
    # their first neighbour when sampled with REPEAT in either direction.
    courses = rng.uniform(.077, .117, 10)
    courses = np.r_[0, np.cumsum(courses / sum(courses))]
    y = (v + .0015*coarse + .0008*grit) % 1
    x = u + .0014*brush
    distance = np.ones_like(u)
    pigment = np.zeros_like(u)
    for k, (a,b) in enumerate(zip(courses,courses[1:])):
        mask = (y>=a) & (y<b)
        widths = rng.uniform(.72, 1.45, 4+k%3)
        edges = np.r_[0,np.cumsum(widths / sum(widths))]
        local = (x[mask] + rng.uniform(0,1)) % 1
        stone = np.searchsorted(edges,local,side='right')-1
        distance[mask] = np.minimum.reduce([y[mask]-a, b-y[mask], local-edges[stone], edges[stone+1]-local])
        pigment[mask] = rng.uniform(-4.8,3.2,len(widths))[stone]
    joint = np.exp(-(distance/.0028)**2)
    bevel = np.exp(-(distance/.0065)**2)
    calcite = np.exp(-((np.sin(2*np.pi*(3*u+5*v+.34*clouds+.12*coarse)))/.19)**2)
    chisels = np.maximum(0, wash(127, 311, 20)-.36)
    tone = pigment + 4*clouds + 2.9*coarse + 2.5*brush + 1.45*grit + 1.7*calcite - 25*joint - 5*bevel
    rgb = np.array([243,240,232]) + tone[:,:,None] + clouds[:,:,None]*[1.5,.3,-1.1]
    save_pair(folder, 'Alabaster', rgb, -.012*joint-.006*bevel+.0022*coarse+.00075*grit-.0023*chisels)


def dome_panels(folder):
    clouds = wash(7, 9, 86)
    streak = wash(80, 13, 92)
    grit = wash(182, 211, 96)
    # Raised meridian ribs on dressed cream panels with fine horizontal joints.
    ribs = np.abs((u*4+.5)%1-.5) / 4
    roll = np.exp(-(ribs/.008)**2)
    piping = np.exp(-((ribs-.012)/.003)**2)
    levels = np.abs((v*5+.5)%1-.5) / 5
    lap = np.exp(-(levels/.0025)**2)
    weather = 3.8*clouds + 2.8*streak + 1.2*grit - 9*lap
    rgb = np.array([248,232,197]) + weather[:,:,None] + roll[:,:,None]*[2,-4,-13] - 8*piping[:,:,None]
    save_pair(folder, 'CreamPanels', rgb, .028*roll-.005*piping-.005*lap+.0022*streak+.0008*grit)


if __name__ == '__main__':
    target = Path(sys.argv[1])
    limestone(target)
    dome_panels(target)
