"""Render the perspective GLB control, run both TSL draws, and assemble the plate.

python test_reproject.py   (system Python, numpy, scipy, Pillow, ffmpeg, node)
Set BLENDER_PATH and EDGE_PATH if the tools are installed elsewhere.
"""
import hashlib
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from atlas_io import COLOR, DATA, GEOMETRY, HERE, geometry_pixels, srgb

BLENDER = os.environ.get('BLENDER_PATH', 'C:/Program Files/Blender Foundation/Blender 5.3/blender.exe')
SKY = np.array([.32, .49, .72], dtype='f4')


def region(meta):
    """Project the box around the upper portal's front lip, including its feet and crown."""
    review = meta['review']
    a, e = np.radians([review['azimuth_deg'], review['elevation_deg']])
    right = np.array([np.cos(a), 0, -np.sin(a)])
    outward = np.array([np.sin(a)*np.cos(e), np.sin(e), np.cos(a)*np.cos(e)])
    up = np.cross(outward, right)
    points = np.array([[x, h, -15.8] for x in (-12, 182) for h in (194, 378)]) - meta['center']
    dist, width, size = (review[k] for k in ('distance', 'plane_width', 'resolution'))
    uv = (points @ np.stack((right, -up), axis=1)) * (dist/width/(dist-points@outward))[:, None]
    pixels = (.5+uv)*size
    return tuple(np.concatenate((np.floor(pixels.min(axis=0)), np.ceil(pixels.max(axis=0)))).astype(int))


def font(size, bold=False):
    for path in (Path('C:/Windows/Fonts')/('segoeuib.ttf' if bold else 'segoeui.ttf'),
                 Path('/usr/share/fonts/truetype/dejavu')/('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf')):
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default(size=size)


def rgb(frame):
    return np.uint8(np.rint(srgb(frame[..., :3] + (1-frame[..., 3:4])*SKY)*255))


def measure(truth, result, rect):
    x, y, r, b = rect
    t, s = truth[y:b, x:r], result[y:b, x:r]
    ref, got = t[..., 3] >= .5, s[..., 3] >= .5
    union = ref | got
    err = np.abs(rgb(t).astype('f4')-rgb(s).astype('f4')).mean(axis=-1)
    return {'sRGB_MAE_on_silhouette_union_0_255': round(float(err[union].mean()),3),
            'silhouette_IoU': round(float(np.sum(ref & got)/union.sum()),5),
            'false_stone_px': int(np.sum(got & ~ref)), 'false_sky_px': int(np.sum(ref & ~got)),
            'reference_stone_px': int(ref.sum()), 'reference_sky_px': int((~ref).sum())}


def reduced_truth(frame, size=128):
    return np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(channel)).resize(
        (size,size), Image.Resampling.BOX)) for channel in frame.transpose(2,0,1)], axis=-1)


def make_plate(frames, portal, review):
    bounds = Image.fromarray(np.uint8(frames[0][...,3]>.01)*255).getbbox()
    x, y, r, b = bounds
    full = (x-20, y-20, r+20, b+20)
    pad, col, gap = 24, 505, 16
    plate = Image.new('RGB', (2*pad+3*col+2*gap, 1026), '#101820')
    draw = ImageDraw.Draw(plate)
    draw.text((pad,12),'Grand White Citadel  /  Mega-Arch',font=font(32,True),fill='#f1f4f6')
    draw.text((pad,57), f"Perspective   {review['azimuth_deg']:+.2f}° azimuth   {review['elevation_deg']:+.2f}° elevation     |     3 source views, each weighted ⅓",
              font=font(19),fill='#adbfce')
    labels = ['True 3D mesh','Naive three-view blend','Depth-parallax blend']
    for i, (frame, label) in enumerate(zip(frames, labels)):
        left = pad+i*(col+gap)
        image = Image.fromarray(rgb(frame))
        draw.text((left,107),label,font=font(24,True),fill='white')
        overview = image.crop(full)
        ratio = min(col/overview.width, 405/overview.height)
        overview = overview.resize((round(overview.width*ratio),round(overview.height*ratio)),Image.Resampling.LANCZOS)
        sky_rgb = tuple(map(int, np.rint(srgb(SKY)*255)))
        draw.rectangle((left,148,left+col-1,552),fill=sky_rgb)
        xx, yy = left+(col-overview.width)//2, 148+(405-overview.height)//2
        plate.paste(overview,(xx,yy))
        draw.rectangle((xx+(portal[0]-full[0])*ratio,yy+(portal[1]-full[1])*ratio,
                        xx+(portal[2]-full[0])*ratio,yy+(portal[3]-full[1])*ratio),
                       outline='#ffe686',width=2)
        crop = image.crop(portal)
        draw.text((left,566),'Upper portal and recessed spire',font=font(18),fill='#d5dfe7')
        # Preserve the aspect ratio and use identical magnification for all three columns.
        scale = min(col/crop.width,402/crop.height)
        crop = crop.resize((round(crop.width*scale),round(crop.height*scale)),Image.Resampling.NEAREST)
        plate.paste(crop,(left+(col-crop.width)//2,606))
    plate.save(HERE/'review_impostor_compare.png')


def main():
    options = argparse.ArgumentParser()
    options.add_argument('--rebake', action='store_true', help='Bake and verify the same snapshot of the source GLB')
    args = options.parse_args()
    model = Path(os.environ.get('IMPOSTOR_SOURCE', HERE.parents[2]/'public/assets/models/citadel.glb'))
    with tempfile.TemporaryDirectory(prefix='.verify-', dir=HERE) as temp:
        folder = Path(temp)
        snapshot = folder/model.name
        snapshot.write_bytes(model.read_bytes())
        if snapshot.stat().st_size < 20:
            raise ValueError('Invalid source snapshot')
        env = {**os.environ, 'TMP':temp, 'TEMP':temp, 'TMPDIR':temp, 'IMPOSTOR_SOURCE':str(snapshot)}
        blender = [BLENDER,'-b','--factory-startup','--python-exit-code','1','-P',str(HERE/'bake_impostor.py')]
        if args.rebake:
            subprocess.run(blender, env=env, check=True)
        meta = json.loads(DATA.read_text())
        if hashlib.sha256(snapshot.read_bytes()).hexdigest() != meta['source_sha256']:
            raise ValueError('Source GLB changed since capture. Run with --rebake.')
        n = meta['review']['resolution']
        subprocess.run([*blender,'--','--reference',temp], env=env, check=True)
        with np.load(folder/'truth.npz') as data:
            if data['source_sha256'].item() != meta['source_sha256']:
                raise ValueError('Control render and atlases used different meshes')
            truth = data['combined']
        np.asarray(Image.open(COLOR)).tofile(folder/'albedo.u8')
        g = geometry_pixels(GEOMETRY, meta['atlas_px'][0])
        with (folder/'geometry.f16').open('wb') as out:
            for block in np.array_split(g, 16):
                (block.astype('f4')/65535).astype('<f2').tofile(out)
        del g
        subprocess.run(['node',str(HERE/'run_webgpu.mjs'),temp], env=env, check=True)
        device = json.loads((folder/'device.json').read_text())
        frames = [truth]
        small_truth = reduced_truth(truth)
        mesh_mask = np.fromfile(folder/'mesh128.f16','<f2').reshape(128,128) >= .5
        truth_mask = small_truth[...,3] >= .5
        mesh_iou = np.sum(mesh_mask & truth_mask)/np.sum(mesh_mask | truth_mask)
        if mesh_iou < .97:
            raise ValueError(f'WebGPU timing control disagrees with reference silhouette: {mesh_iou}')
        device['mesh_control_silhouette_IoU'] = float(mesh_iou)
        scores = {'webgpu':device, 'portal_xyxy': list(map(int,region(meta)))}
        for mode in ('naive','parallax'):
            frame = np.fromfile(folder/(mode+'.f16'),'<f2').astype('f4').reshape(n,n,4)
            if not np.isfinite(frame).all() or not .1 < frame[...,3].mean() < .8:
                raise RuntimeError('Invalid GPU readback for '+mode)
            frames.append(frame)
            small_gpu = np.fromfile(folder/(mode+'128.f16'),'<f2').astype('f4').reshape(128,128,4)
            scores[mode] = {'full':measure(truth,frame,(0,0,n,n)),
                            'portal':measure(truth,frame,region(meta)),
                            'far_native_128px_frame':measure(small_truth,small_gpu,(0,0,128,128))}
        make_plate(frames,region(meta),meta['review'])
        print(json.dumps(scores,indent=2), flush=True)


if __name__ == '__main__':
    main()
