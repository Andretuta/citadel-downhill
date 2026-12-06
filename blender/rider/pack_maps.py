"""Bake the hair-strand maps and the periodic material tiles to PNG."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def save_rgb(directory, name, rgb, colors=160):
    im = Image.fromarray(np.uint8(np.clip(rgb,0,1)*255+.5))
    im.quantize(colors, dither=Image.Dither.NONE).save(directory/f"map_{name}.png", optimize=True)


def fibres(size, rng):
    """Periodic height of combed fibres across a lock, with value and parting masks.

    One texture width spans ten centimetres of hair, so the finest octave is a
    fifth of a millimetre. Bundles of fibres ride on slower clumps, and a few
    deeper partings separate them.
    """
    x = (np.arange(size)+.5)/size
    height = np.zeros(size)
    for cycles, gain in ((9, .12), (23, .17), (57, .24), (131, .20), (293, .14), (509, .09)):
        phase = rng.uniform(0, 2*np.pi, 3)
        wave = (np.sin(2*np.pi*cycles*x+phase[0])
                + .5*np.sin(2*np.pi*(cycles+7)*x+phase[1])+.33*np.sin(2*np.pi*(2*cycles+3)*x+phase[2]))
        height += gain*wave/1.4
    parting = np.zeros(size)
    for centre in rng.uniform(0, 1, 34):
        d = np.abs((x-centre+.5) % 1-.5)
        parting = np.maximum(parting, np.exp(-(d/rng.uniform(.0012, .0030))**2)*rng.uniform(.5, 1))
    return height/np.abs(height).max(), parting


def pack_strands(directory):
    size = 1024
    rng = np.random.default_rng(9051)
    height, parting = fibres(size, rng)
    # glTF V=0 samples the root on the top row. The locks use rows 3% to 87%.
    v = np.clip((np.arange(size)/size-.03)/.84, 0, 1)
    stops = np.array([[0x4E,0x31,0x19],[0x8C,0x5C,0x2E],[0xC9,0x93,0x52]])/255
    linear = ((stops+.055)/1.055)**2.4
    ramp = np.stack([np.interp(v,[0,.36,1],linear[:,k]) for k in range(3)],axis=-1)
    # Fibres drift a little along the lock so the streaks never look ruled.
    rows = np.arange(size)[:,None]
    drift = np.rint(3*np.sin(2*np.pi*rows/size*1.0)+1.5*np.sin(2*np.pi*rows/size*3+1.3)).astype(int)
    columns = (np.arange(size)[None,:]+drift) % size
    streak = height[columns]
    split = parting[columns]
    grain = rng.normal(0,1,(size,size))
    grain = (grain+np.roll(grain,1,0)+np.roll(grain,2,0)+np.roll(grain,3,0)+np.roll(grain,-1,0))/5
    value = 1+.24*streak+.035*grain
    value *= 1-.34*split
    # Sunlit fibres pick out toward the tip, and the root sinks into its own shadow.
    value *= (.88+.20*v**1.2)[:,None]
    warm = 1+.05*streak[:,:,None]*np.array([1,.2,-.8])
    rgb = ramp[:,None,:]*value[:,:,None]*warm
    srgb = np.where(rgb<=.0031308,rgb*12.92,1.055*np.clip(rgb,0,None)**(1/2.4)-.055)
    color = np.uint8(np.clip(srgb,0,1)*255+.5)
    # A neutral swatch under the strand rows carries the painted iris and brows.
    color[928:] = 255
    Image.fromarray(color).save(directory/"map_locks.png",optimize=True)
    # The flow map is read with U along the lock, so its fibres run along the rows.
    relief = height-.55*parting
    slope = np.gradient(relief)*size/420
    across = (np.arange(size)[:,None]+np.rint(3*np.sin(2*np.pi*np.arange(size)[None,:]/size*2)).astype(int)) % size
    tilt = slope[across]+.05*np.roll(grain.T,7,1)
    normal = np.stack([np.zeros_like(tilt),-tilt,np.ones_like(tilt)],axis=-1)
    normal /= np.linalg.norm(normal,axis=2)[:,:,None]
    Image.fromarray(np.uint8(np.rint((normal*.5+.5)*255))).save(directory/"map_flow.png",optimize=True)


def pebble(x,y, cells, rng):
    sites = rng.uniform(.15,.85,(cells,cells,2))
    ix,iy = np.floor(x*cells).astype(int),np.floor(y*cells).astype(int)
    fx,fy = x*cells-ix,y*cells-iy
    near = []
    for dx in (-1,0,1):
        for dy in (-1,0,1):
            offset = sites[(iy+dy)%cells,(ix+dx)%cells]
            near.append((fx-dx-offset[:,:,0])**2+(fy-dy-offset[:,:,1])**2)
    d = np.sqrt(np.partition(near,1,axis=0)[:2])
    return np.tanh((d[1]-d[0])*5)


def finishes(directory):
    rng = np.random.default_rng(760)
    n = 256
    x,y = np.meshgrid((np.arange(n)+.5)/n,(np.arange(n)+.5)/n)
    tau = np.pi*2
    noise = rng.normal(0,1,x.shape)
    def normal(name, height, strength):
        dx = (np.roll(height,-1,1)-np.roll(height,1,1))*strength
        dy = (np.roll(height,-1,0)-np.roll(height,1,0))*strength
        nrm = np.stack([-dx,dy,np.ones_like(dx)],axis=2)
        save_rgb(directory,name,nrm/np.linalg.norm(nrm,axis=2)[:,:,None]*.5+.5)
    def albedo(name, value, warm=0.):
        save_rgb(directory,name,np.stack([value,value-warm,value-warm*1.8],axis=2),96)
    # Plain-woven cotton-linen: warp and weft floats with slubs in both yarns.
    slub = .22*np.sin(tau*(3*y+.4*np.sin(tau*2*x)))+.16*np.sin(tau*(5*x+.3*np.sin(tau*3*y)))
    warp = np.cos(tau*40*x)*(.5+.5*np.cos(tau*20*y))
    weft = np.cos(tau*40*y)*(.5-.5*np.cos(tau*20*x))
    yarn = warp+weft+.35*slub
    yarn[:2,:2] = yarn.mean()      # one flat texel for the whites of the eyes
    normal("weave_n",yarn+.06*noise,.17)
    albedo("weave",.962+.015*yarn+.005*noise)
    hide = .69*pebble(x,y,66,rng)+.31*pebble(x,y,23,rng)+.050*noise
    # The lower half of the boot sheet carries the rubber outsole.
    ribs = np.minimum(abs(np.sin(tau*(9*x+3*y))),abs(np.sin(tau*(9*x-3*y))))
    tread = np.clip((ribs-.19)*3,0,1)
    leather = np.where(y<.5,hide,tread)
    normal("leather_n",leather,.43)
    albedo("leather",np.where(y<.5,.88+.066*hide,.73+.12*tread)+.005*noise,.012)
    canvas = .55*np.sin(tau*(26*x+8*y))+.34*np.sin(tau*(9*x-29*y))+.09*noise
    normal("canvas_n",canvas,.23)
    albedo("canvas",.94+.032*canvas+.006*noise,.008)
    # Alternating siped diamond lugs and a narrow valley between blocks.
    a = abs(((4*x+2*y+.5)%1)-.5)
    b = abs(((4*x-2*y+.5)%1)-.5)
    lug = np.clip((.43-np.maximum(a,b))*15,0,1)
    lug *= 1-.30*np.exp(-((a-.21)/.027)**2)
    normal("gravel_n",lug+.015*noise,1.7)
    albedo("gravel",.69+.22*lug+.018*noise)
    brushed = .35+.024*np.sin(tau*(77*y+.18*np.sin(tau*3*x)))+.012*noise
    save_rgb(directory,"cobalt_orm",np.stack([np.ones_like(x),brushed,np.full_like(x,.67)],axis=2))


if __name__ == "__main__":
    out = Path(sys.argv[1])
    pack_strands(out)
    finishes(out)
