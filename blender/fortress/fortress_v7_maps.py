"""Pack registered Poly Haven scan samples into 2K game material atlases."""
from pathlib import Path
import argparse

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
# Rectangles in the 512-pixel thumbnails of the two surveys. Each is inside
# one stone. Geometry supplies the mortar and head joints exactly once.
CASTLE = [(11, 8, 52, 23), (92, 36, 154, 47), (181, 61, 224, 78),
          (304, 62, 351, 81), (362, 146, 416, 160), (201, 172, 247, 184),
          (293, 198, 348, 211), (119, 221, 165, 236)]
MEDIEVAL = [(83, 10, 230, 92), (250, 10, 386, 92), (407, 10, 501, 94),
            (28, 117, 131, 198), (154, 117, 326, 197), (350, 115, 422, 196),
            (18, 222, 153, 298), (204, 218, 280, 297), (310, 221, 463, 298),
            (14, 324, 144, 405), (169, 324, 275, 405), (299, 325, 391, 407),
            (50, 426, 170, 499), (201, 426, 302, 497), (331, 429, 470, 499),
            (95, 22, 205, 85)]
MAPS = ('Diffuse', 'nor_gl', 'AO', 'Rough')


def build_maps(out, source):
    out.mkdir(parents=True, exist_ok=True)
    def load(scan, channel):
        return Image.open(source / f'{scan}_{channel}_2k.png').convert('RGB')
    def write(label, data):
        pixels=np.uint8(np.clip(data,0,255))
        def save(folder, array):
            folder.mkdir(exist_ok=True)
            Image.fromarray(array).save(folder/(label+'.webp'),quality=90,method=6)
        save(out,pixels)
        neutral={'Bath limestone':(187,181,169),'Quarried arris':(128,128,255),
                 'Lime occlusion roughness':(255,215,0)}
        if label in neutral:
            # Each GLB is self-contained. Omit unused chart detail without
            # changing the coordinates or resolution of any sampled texel.
            pixels=pixels.copy()
            rows,cols=pixels.shape[:2]
            pixels[3*rows//4:,cols//2:]=neutral[label]
            save(out/'returns',pixels)
            pixels[3*rows//4:]=neutral[label]
            save(out/'ashlar',pixels)
    atlases = {}
    for channel in MAPS:
        tiles = []
        for name, boxes in [('medieval_blocks_03', MEDIEVAL), ('castle_brick_01', CASTLE)]:
            img = load(name, channel)
            for bounds in boxes:
                rect = tuple(round(px * img.size[i % 2] / 512) for i, px in enumerate(bounds))
                tiles.append(img.crop(rect).resize((512, 256), Image.Resampling.LANCZOS))
        atlas = Image.new('RGB', (2048, 2048))
        for i in range(len(tiles)):
            atlas.paste(tiles[i % len(tiles)], ((i % 4)*512, (i // 4)*256))
        # An uncut seven-course survey for flush masonry on the unexposed
        # returns. The front has individual blocks and uses single-stone charts.
        whole=load('castle_brick_01',channel)
        w,h=whole.size
        return_scan=whole.crop((0,round(h*.054),w,round(h*.419)))
        atlas.paste(return_scan.resize((1024,512),Image.Resampling.LANCZOS),(0,1536))
        if channel=='Diffuse':
            # The cobbled invert has its own neutral, silt-stained material
            # chart on the same atlas. It contains no vegetation.
            from fortress_textures import invert_cobbles, normal_rgb
            _,dome,values=invert_cobbles()
            grain=np.asarray(whole.resize((values.shape[1],values.shape[0])).convert('L')).astype('f')
            grit=(grain-grain.mean())*.15
            cobble_colour=np.stack([base+values*.93+grit for base in (82,82,79)],axis=-1)
            cobbles={'Diffuse':Image.fromarray(np.uint8(np.clip(cobble_colour,0,255))),
                     'nor_gl':Image.fromarray(normal_rgb(dome*2.3)),
                     'AO':Image.fromarray(np.uint8(115+np.clip(dome/4,0,1)*134)).convert('RGB'),
                     'Rough':Image.fromarray(np.uint8(177+np.clip(dome/4,0,1)*41)).convert('RGB')}
        atlas.paste(cobbles[channel].resize((1024,512),Image.Resampling.LANCZOS),(1024,1536))
        atlases[channel] = np.asarray(atlas)
    rgb = atlases['Diffuse'].astype('f')
    luma = rgb @ np.array([.2126,.7152,.0722], dtype='f')
    # Retain scanned mineral and tool marks, balance the iron-brown substrate
    # against the pale limestone of the photographed parapet.
    colour = np.array([187,181,169]) + .58*(rgb-luma[:,:,None]) + (.91*(luma-111))[:,:,None]
    colour[1536:,1024:]=rgb[1536:,1024:]
    write('Bath limestone', colour)
    n = (atlases['nor_gl'].astype('f')-127.5) / 127.5
    n[:,:,:2] *= .73
    n /= np.maximum(.01, np.linalg.norm(n,axis=-1, keepdims=True))
    write('Quarried arris', (n+1)*127.5)
    orm = np.zeros_like(atlases['Diffuse'])
    orm[:,:,0] = atlases['AO'][:,:,0]
    orm[:,:,1] = atlases['Rough'][:,:,0]
    write('Lime occlusion roughness', np.asarray(Image.fromarray(orm).resize((1024,1024), Image.Resampling.LANCZOS)))
    moss = np.asarray(load('mossy_rock','Diffuse').resize((768,768))).astype('f')
    signal = np.clip((moss @ np.array([.22,.65,.13]) - 19)/136,0,1)
    write('Olive bryophytes', np.array([21,38,12]) + signal[:,:,None]*np.array([25,37,10]))
    n = np.asarray(load('mossy_rock','nor_gl').resize((512,512))).astype('f')
    write('Cushion relief', np.array([128,128,255])+(n-np.array([128,128,255]))*.40)


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--source',type=Path,default=HERE/'textures_cc0')
    args=p.parse_args()
    build_maps(HERE/'v7'/'.work'/'maps',args.source)
