"""Lossless atlas assembly; also used to decode the shipped PNGs for WebGPU."""
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt

HERE = Path(__file__).resolve().parent
COLOR = HERE / 'citadel_impostor_albedo_alpha.png'
GEOMETRY = HERE / 'citadel_impostor_normal_depth.png'
DATA = HERE / 'citadel_impostor_data.json'


def srgb(linear):
    x = np.clip(linear, 0, 1)
    return np.where(x <= .0031308, 12.92*x, 1.055*x**(1/2.4)-.055)


def geometry_pixels(path, width):
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(path),
                                   '-f', 'rawvideo', '-pix_fmt', 'rgba64le', 'pipe:1'])
    return np.frombuffer(raw, dtype='<u2').reshape(-1, width, 4)


def pack(folder):
    meta = json.loads((folder/'metadata.json').read_text())
    n = meta['cell_px']
    color = np.empty((4*n, 4*n, 4), np.uint8)
    geom = np.empty((4*n, 4*n, 4), '<u2')
    for idx, view in enumerate(meta['views']):
        i, j = view['tile']
        tile = np.s_[j*n:(j+1)*n, i*n:(i+1)*n]
        with np.load(folder/f'cell{idx}.npz') as data:
            combined, normal, depth = (data[k] for k in ('color', 'normal', 'depth'))
            alpha = combined[..., 3]
            length = np.linalg.norm(normal, axis=-1)
            valid = data['valid'] & (length > .05) & (alpha > 0)
        assert valid.any() and np.all((depth[valid] >= 0) & (depth[valid] <= 1))
        nearest = tuple(distance_transform_edt(~valid, return_distances=False, return_indices=True))
        # EXR Combined is premultiplied. Preserve partial pixel color when its own Z misses.
        straight = combined[..., :3] / np.maximum(alpha[..., None], 1e-8)
        rgb = np.where(alpha[..., None] > 0, straight, straight[nearest])
        color[tile][..., :3] = np.rint(255*srgb(rgb)).astype(np.uint8)
        color[tile][..., 3] = np.rint(255*np.clip(alpha, 0, 1)).astype(np.uint8)
        normals = normal[nearest]/length[nearest][..., None]
        geom[tile][..., :3] = np.rint((normals*.5+.5).clip(0, 1)*65535).astype('<u2')
        geom[tile][..., 3] = np.rint(depth[nearest]*65535).astype('<u2')
        strips = []
        depth_bounds = []
        for band_index, band in enumerate(np.array_split(color[tile][..., 3], 8)):
            occupied = np.flatnonzero(band.any(axis=0))
            strips.append([float(occupied[0]/n), float((occupied[-1]+1)/n)] if occupied.size else None)
            rows = slice(band_index*n//8,(band_index+1)*n//8)
            hits = geom[tile][rows,...,3][band > 0]
            depth_bounds.append([float(hits.min()/65535),float(hits.max()/65535)] if hits.size else None)
        view['strip_intervals'] = strips
        view['strip_depth_range'] = depth_bounds
        view['coverage_fraction'] = float(alpha.mean())
    Image.fromarray(color).save(COLOR, compress_level=7)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgba64le',
                    '-s', f'{4*n}x{4*n}', '-i', 'pipe:0', '-frames:v', '1',
                    '-pred', 'mixed', '-compression_level', '7', str(GEOMETRY)], input=geom.tobytes(), check=True)
    # In particular, the PNG codec must preserve hidden RGB and data in the alpha plane.
    assert np.array_equal(geometry_pixels(GEOMETRY, 4*n), geom)
    assert np.array_equal(np.asarray(Image.open(COLOR)), color)
    DATA.write_text(json.dumps(meta, indent=2)+'\n', encoding='utf8')


if __name__ == '__main__':
    pack(Path(sys.argv[1]))
