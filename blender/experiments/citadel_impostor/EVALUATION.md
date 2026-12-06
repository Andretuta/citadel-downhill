# Grand White Citadel impostor evaluation

**Keep the 3D Citadel, including its far LOD, for this implementation.** Ray stepping recovers the recessed spire and the shape of the open arch at the tested valley angle. The eight-strip impostor still cost 0.304 ms to draw at 128 × 128 on the RTX 4070. The textured 239,654-triangle GLB took 0.043 ms in the same isolated WebGPU harness. The two impostor textures also occupy 192 MiB of GPU memory before mipmaps.

## What the rider would see

In the middle panel the naive blend puts two distinct, translucent spires in the opening. Several copies of the right jamb extend into the sky. In the right panel the spire has a single shaft and tip in the same place as the mesh render, with clear sky on both sides. In the magnified crop, small blue breaks remain in the concentric arch ribs and across the bridge railing. The thin left inside edge is ragged. The spire holds together much better than the masonry where foreground stone gives way to the distant background. [Open the three-way comparison](review_impostor_compare.png).

The perspective camera was 2,727.82 model metres from the capture center, at −22.22° azimuth and +2.67° elevation. This is the angular centroid of the views at (−13.33°, −4°), (−40°, +6°) and (−13.33°, +6°). Each contributes one third before visibility rejection. In the supplied asset, the upper opening has a 72 m inner radius and a 144 m clear span. The spire center is 112.2 m behind the front lip. Measurements here use local GLB metres, before the game's placement scale.

| Measure against independent Cycles mesh render | Naive blend | Depth parallax |
|---|---:|---:|
| Whole-frame silhouette overlap, 1024² | 78.00% | 97.90% |
| Upper-portal crop silhouette overlap | 77.32% | 98.02% |
| Sky pixels incorrectly filled with stone in the crop | 3,357 | 93 |
| Stone pixels incorrectly opened to sky in the crop | 5,571 | 621 |
| Mean absolute portal RGB error, 0–255 | 20.50 | 6.61 |
| Whole-frame silhouette overlap, native 128² draw | 77.67% | 98.28% |

The portal crop covers 240 × 252 pixels, including 36,015 stone pixels and 24,465 sky pixels in the reference. Silhouette overlap is intersection over union at 50% coverage. RGB error uses the union of both silhouettes, composited against identical blue sky. For the far-size test, the GPU shaded one sample per output pixel, and the reference was area-filtered from 1024². The native far-size RGB error was 13.59 levels with parallax and 18.14 with the naive blend. The test covers one held-out direction and two screen sizes. Temporal stability, LOD transitions, game lighting and mobile hardware remain unmeasured.

## Capture and reconstruction

Blender 5.3.0 / Cycles OptiX on the RTX 4070 rendered sixteen orthographic views at 1024², with 16 samples per pixel. Columns span −40° to +40° azimuth and rows span −4° to +26° elevation. Each cell fits the projected mesh with a 3.5% framing margin. Albedo retains the imported color textures and vertex color. An explicit shader pass captures the normal-mapped surface in glTF Y-up coordinates. Depth is the first-hit axial distance normalized across the 909.27 m sphere diameter. The capture center is (17.263, 280.000, −32.449) m. [Capture and per-view cutout data](citadel_impostor_data.json).

Each tile extends the nearest valid surface's depth, normal and hidden color throughout transparent space while keeping the measured silhouette alpha. The GPU reads depth from the nearest texel. This keeps adjacent samples on the arch lip and distant spire from creating a false surface between them. The color and normal lookups are bilinear and clamped within the selected cell. The independent perspective control uses the full GLB with matched directional light and ambient fill.

The TSL material runs a WGSL fragment function in Three.js r187 on WebGPU. The naive path projects the ray's intersection with the center plane into all three views. The corrected path marches the actual perspective ray through the sphere against each depth field, using up to 128 intervals and seven binary refinements per crossing. It selects the nearest accepted hit and projects that **one object-space point** into all three sources. Sources with incompatible depth or empty coverage drop out, and the remaining barycentric weights are renormalized. A single depth layer has no sample for masonry hidden behind another surface in all selected captures. Thin features can also fall between march samples.

## Cost

| Resource | Encoded bytes | Decimal MB | GPU base level |
|---|---:|---:|---:|
| Albedo and coverage, 4096² RGBA8 | 13,777,372 | 13.78 | 64 MiB, sRGB RGBA8 |
| Y-up normal and axial depth, 4096² RGBA16 PNG | 50,031,773 | 50.03 | 128 MiB, RGBA16F |
| **Atlas pair** | **63,809,145** | **63.81** | **192 MiB** |
| Source GLB, including textures | 20,801,204 | 20.80 | — |

The decoded PNGs matched the packed integer arrays in every channel. Across all fully transparent texels, dilated depth ranged from 0.138 to 0.873. A check against the alpha atlas also confirmed that all 128 strip intervals contain their band's occupied texels. The harness converts the 16-bit geometry PNG to half-float for GPU sampling. It uses the base level only. The atlas pair would require about 256 MiB with a complete mip chain in those formats.

| Isolated 128² WebGPU draw | Median GPU pass |
|---|---:|
| Naive three-view quad | 0.007 ms |
| Depth parallax, full quad | 0.338 ms |
| Depth parallax, eight conservative strips | 0.304 ms |
| Textured 3D GLB, three draws | 0.043 ms |

Each timing is the median of 11 GPU timestamp measurements after four warm-up draws. The cutout covered 69.7% of the review frame and reproduced the full-quad output bit for bit at both resolutions. Source strips enclose each horizontal band's occupied texels and depth range. Projecting those bounds into the review camera gives eight conservative draw strips. The mesh control submitted all 239,654 triangles and its silhouette overlapped the area-filtered Cycles control by 99.29%. It uses stock glTF materials with a directional and ambient light. These measurements cover an isolated draw on one desktop GPU.

The 10,000-tree case would amortize a shared atlas across instances, but this Citadel run provides no foliage coverage, wind, or overdraw measurements. It does not establish that the same 4K pair and march budget would pay for a tree stand.

## Reproduce

Run from this directory with the repository's Node dependencies installed. The verifier uses system Python with NumPy, SciPy and Pillow, ffmpeg, Blender 5.3 with an OptiX RTX 4070, and a WebGPU-capable Microsoft Edge. Set `BLENDER_PATH`, `EDGE_PATH`, or `IMPOSTOR_PYTHON` for alternate executable locations.

```powershell
python -B test_reproject.py --rebake
```

This command takes a temporary snapshot of the read-only input, bakes both atlases, renders the GLB control, runs the WebGPU comparisons, writes the plate, and prints the measurements. Use `python -B test_reproject.py` to verify existing atlases against a matching source. The evaluated GLB SHA-256 was `cc5846317020b39ed05de410318d22e41188f60fd9ea63614fcf2340be42b8ca`.
