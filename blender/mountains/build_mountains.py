"""Build and inspect the western alpine horizon.

Run Blender 5.3 in background with --python-exit-code 1 --python <this file>.
The system Python on PATH provides NumPy, SciPy and Pillow for the erosion, bake
and comparison plates. Pass -- --review to rerender the two existing GLBs.
IR_REFERENCE can override the reference image directory.
"""

import json
import math
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
MODELS = HERE.parents[1] / "public" / "assets" / "models"
REFERENCE = Path(os.environ.get("IR_REFERENCE", os.environ.get("IR_REFERENCE_DIR", HERE.parent / "ref")))
LENGTH, DEPTH = 4800.0, 1800.0
SIZE = 2048
SUN = (0.60, -0.45, 0.66)
SEED = 31921
TITLES = ("Spruce_Stand", "Spruce_Copse", "Spruce_Outcrop")


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1.0e-8)


def field(s, d, wavelength, seed, cross=None):
    """Band-limited value noise, sampled in metres, including outside the sheet."""
    from scipy.ndimage import map_coordinates

    grid = np.random.default_rng(seed).uniform(-1, 1, (192, 192)).astype("f")
    y, x = np.broadcast_arrays(d / (cross or wavelength) + 41, s / wavelength + 67)
    return map_coordinates(grid, [y, x], order=3, mode="grid-wrap")


def massif(s, d, tier):
    from scipy.interpolate import PchipInterpolator

    # Along-strike summit/col surveys. Different watersheds crest, break, and
    # rise again independently, so the back wall clears the foreground passes.
    # fmt: off
    knots = [
        [(0,82),(280,195),(520,206),(820,140),(1070,245),(1280,258),(1530,145),(1830,86),(2060,152),(2280,195),(2580,140),(2830,121),(3130,218),(3330,233),(3570,150),(3810,94),(4110,175),(4370,213),(4800,110)],
        [(0,202),(290,314),(640,356),(810,271),(1060,407),(1240,482),(1360,490),(1560,448),(1680,414),(1890,258),(2150,318),(2340,408),(2530,463),(2690,455),(3000,341),(3210,279),(3500,370),(3710,472),(3900,460),(4150,325),(4480,248),(4800,191)],
        [(0,271),(300,403),(610,474),(880,435),(1090,336),(1460,425),(1770,500),(1980,519),(2190,469),(2370,347),(2610,418),(2930,536),(3150,509),(3450,440),(3650,396),(3980,479),(4240,502),(4500,411),(4800,303)]]
    # fmt: on
    points = np.array(knots[tier])
    phase = (0.3, 2.7, 5.9)[tier]
    trace = (
        (372, 916, 1495)[tier]
        + (64, 93, 76)[tier] * np.sin(s / 318 + phase)
        + 42 * np.sin(s / 154 - phase)
        + 10 * np.sin(s / 66 + 2 * phase)
        + (43, 67, 47)[tier] * field(s, 0, 276, 125 + tier)
    )
    across = d - trace
    # Oblique spurs diverge down-valley from the spine. Glaciers occupy the
    # broad troughs between them, cutting steep, scalloped cirque headwalls.
    strike = s + across * (0.57 + 0.26 * np.sin(s / 460 - phase))
    strike += 14 * np.sin(across / 88 + s / 231 + phase)
    summit = PchipInterpolator(*points.T)(np.clip(strike, 0, LENGTH))
    summit += 8 * field(strike, 0, 88, 21 + tier) + 3.3 * field(strike, 0, 35, 71 + tier)
    wind = field(strike, d * 0.18, 245, 120 + tier)
    steep = np.where(across < 0, (250, 354, 306)[tier], (173, 205, 218)[tier])
    width = steep * (1 + 0.20 * wind)
    u = np.abs(across) / width
    # Smooth finite crest radius, then an angular wall and a concave apron.
    core = summit * np.exp(-((u * u + 0.0009) ** 0.55 - 0.0009**0.55) * 1.05)
    rng = np.random.default_rng(1430 + tier)
    position = -120.0
    while position < LENGTH + 350:
        radius = rng.uniform(96, 194) * (0.81 if tier == 0 else 1.0)
        path = strike - position + 0.00028 * across**2 * rng.uniform(-1, 1)
        half = radius * (0.53 + 0.59 * smooth(0, 1.3, u))
        lateral = np.abs(path) / half
        # A U section, widened below the headwall, with an occasional hanging
        # floor. Cutting the shoulders separately retains a sharp dividing spur.
        trough = np.exp(-1.12 * lateral**2.65)
        head = rng.uniform(0.08, 0.34) + 0.12 * np.minimum(lateral, 1.0) ** 2
        scour = smooth(head, head + 0.42, u) * np.exp(-0.79 * u)
        core -= summit * trough * scour * rng.uniform(0.34, 0.63)
        position += rng.uniform(219, 505)
    # Rock divides resist the ice. Trace each arête from its crest out to
    # a lopsided buttress; side divides begin midway down the larger spurs.
    position = 110.0
    while position < LENGTH:
        root_d = float(np.interp(position, s[0], trace[0]))
        root_z = np.interp(position, *points.T)
        reach = rng.uniform(0.96, 1.60) * (315, 436, 366)[tier]
        t = (root_d - d) / reach
        run = rng.uniform(-0.68, 1.44) * reach
        bend = rng.uniform(-0.35, 0.35) * reach
        center = position + run * t + bend * np.sin(np.pi * np.clip(t, 0, 1))
        center += 9 * np.sin(t * 9.0 + phase)
        width = rng.uniform(95, 195) * (0.59 + 0.69 * np.clip(t, 0, 1))
        height = root_z * np.maximum(0, 1 - np.maximum(t, 0)) ** 0.89

        def add_spur(surface, path, height, width, weight):
            offset = (s - path) / width
            blade = height * np.exp(-np.abs(offset) * np.where(offset > 0, 1.32, 0.75))
            return surface + weight * np.maximum(blade - surface, 0)

        core = add_spur(core, center, height, width, smooth(0.025, 0.20, t))
        fork = rng.uniform(0.22, 0.43)
        split = np.maximum(t - fork, 0)
        core = add_spur(
            core,
            center + rng.choice((-1, 1)) * reach * 1.22 * split,
            height * (1 - 0.34 * split),
            width * 0.70,
            smooth(fork, fork + 0.12, t),
        )
        position += rng.uniform(305, 640)
    # Erodible tilted rock beds and sub-ridges share the structure of a face.
    warp = 24 * field(s, d, 120, 301 + tier)
    ridge = 0.0
    weight = 1.0
    for i, (wave, amplitude) in enumerate(((165, 39.0), (76, 23.0), (35, 10.5), (16, 3.6))):
        v = 1.0 - np.minimum(1.0, np.abs(field(strike + warp, d * 0.65, wave, 770 + 7 * tier + i)))
        ridge += (v * v - 0.50) * amplitude * weight
        weight = 0.38 + 0.62 * v
    return core + ridge * smooth(15, 130, core) * (0.55 + 0.45 * smooth(0.025, 0.21, u))


def runoff(height, step):
    """Route one rainfall event over the steepest of the eight downslope links."""
    rows, cols = height.shape
    index = np.arange(height.size, dtype=np.int32).reshape(height.shape)
    receiver = index.copy()
    slope = np.zeros_like(height)
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
        dest = np.s_[max(0, -dy) : min(rows, rows - dy), max(0, -dx) : min(cols, cols - dx)]
        src = np.s_[max(0, dy) : min(rows, rows + dy), max(0, dx) : min(cols, cols + dx)]
        grade = (height[dest] - height[src]) / (math.hypot(dx, dy) * step)
        take = grade > slope[dest]
        np.copyto(receiver[dest], index[src], where=take)
        np.maximum(slope[dest], grade, out=slope[dest])
    area = np.ones(height.size, dtype="f")
    dest = receiver.ravel()
    for i in np.argsort(height, axis=None)[::-1]:
        j = dest[i]
        if i != j:
            area[j] += area[i]
    return area.reshape(height.shape), slope


def erode(h, step):
    from scipy.ndimage import gaussian_filter

    for _ in range(5):
        area, grade = runoff(h, step)
        power = np.minimum(np.maximum(area**0.32 - 1.15, 0), 8) * np.minimum(grade, 1.5)
        incision = gaussian_filter(power, 0.9) + 0.52 * gaussian_filter(power, 2.7)
        h -= 1.16 * incision * smooth(10, 75, h)
        # Paired conservative talus transport in both horizontal directions.
        for axis in (0, 1):
            delta = np.diff(h, axis=axis)
            moved = 0.15 * np.sign(delta) * np.maximum(abs(delta) - step * 0.95, 0)
            a, b = [slice(None)] * 2, [slice(None)] * 2
            a[axis], b[axis] = slice(1, None), slice(None, -1)
            h[tuple(a)] -= moved
            h[tuple(b)] += moved
    return h


def triangulate(h, step):
    """Progressive TIN. Spend vertices on arêtes and incised channel turns."""
    from scipy.spatial import Delaunay

    y, x = np.indices(h.shape)
    samples = np.column_stack((x.ravel(), y.ravel()))
    heights = h.ravel()
    chosen = ((x % 16 == 0) & (y % 16 == 0)).ravel()
    target = 25300
    while chosen.sum() < target:
        ids = np.flatnonzero(chosen)
        tin = Delaunay(samples[ids])
        cells = tin.find_simplex(samples)
        assert cells.min() >= 0
        transform = tin.transform[cells]
        w = np.einsum("ijk,ik->ij", transform[:, :2], samples - transform[:, 2])
        bary = np.column_stack((w, 1 - w.sum(axis=1)))
        error = abs(heights - np.sum(heights[ids[tin.simplices[cells]]] * bary, axis=1))
        error[chosen] = -1
        order = np.argsort(-error)
        _, first = np.unique(cells[order], return_index=True)
        best = order[np.sort(first)]
        best = best[error[best] >= 0][: target - len(ids)]
        if not len(best):
            break
        chosen[best] = True
    ids = np.flatnonzero(chosen)
    points = samples[ids] * step
    tri = Delaunay(points).simplices.astype("i")
    xyz = np.column_stack((points, heights[ids]))
    normals = np.zeros_like(xyz)
    tn = unit(np.cross(xyz[tri[:, 1]] - xyz[tri[:, 0]], xyz[tri[:, 2]] - xyz[tri[:, 0]]))
    for i in range(3):
        a = unit(xyz[tri[:, (i + 1) % 3]] - xyz[tri[:, i]])
        b = unit(xyz[tri[:, (i + 2) % 3]] - xyz[tri[:, i]])
        angle = np.arccos((a * b).sum(axis=1).clip(-1, 1))
        np.add.at(normals, tri[:, i], tn * angle[:, None])
    return ids, xyz, tri, unit(normals)


def geology(out):
    from PIL import Image
    from scipy.interpolate import LinearNDInterpolator
    from scipy.ndimage import gaussian_filter, map_coordinates

    step = LENGTH / 1024
    d, s = np.mgrid[0:DEPTH:385j, 0:LENGTH:1025j]
    layers = [massif(s, d, i) for i in range(3)]
    h = layers[0]
    for layer in layers[1:]:
        join = np.maximum(1 - abs(h - layer) / 23.0, 0)
        h = np.maximum(h, layer) + 5.75 * join**2
    # Tilted strata generate small scarps where resistant beds intersect a
    # glacial wall. Sandy beds abrade faster; the ledges vanish in the aprons.
    bedding = 0.93 * h - 0.24 * s + 0.31 * d + 24 * field(s, d, 197, 93)
    gd, gs = np.gradient(h, step)
    outcrop = smooth(0.30, 0.94, np.hypot(gd, gs)) * smooth(60, 200, h)
    bedding_break = field(s + 0.62 * d, bedding, 87, 519, 16)
    joint = field(s - 0.42 * d, bedding, 41, 603, 8.6)
    h += outcrop * (9.5 * np.tanh(1.8 * bedding_break) + 3.8 * joint)
    taper = smooth(0, 245, s) * smooth(0, 340, LENGTH - s)
    taper *= smooth(0, 95, d) * smooth(0, 125, DEPTH - d)
    h = erode((h * taper).astype("f"), step)
    area, _ = runoff(h, step)
    flow = gaussian_filter(np.log1p(area).astype("f"), 1.5)
    tier = np.argmax(layers, axis=0).astype("f") * 0.5
    # Horizon occlusion in eight azimuths approximates diffuse sky visibility.
    occ = np.zeros_like(h)
    for iy, ix in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
        horizon = np.zeros_like(h)
        for spacing in (2, 5, 11, 23, 47, 80):
            yy = np.clip(np.arange(h.shape[0]) + iy * spacing, 0, h.shape[0] - 1)
            xx = np.clip(np.arange(h.shape[1]) + ix * spacing, 0, h.shape[1] - 1)
            rise = (h[np.ix_(yy, xx)] - h) / (spacing * step * math.hypot(ix, iy))
            horizon = np.maximum(horizon, rise)
        occ += horizon**2 / (1 + horizon**2)
    ao = np.clip(1.0 - occ / 8, 0, 1)
    ids, xyz, tri, normals = triangulate(h, step)
    low_normals = LinearNDInterpolator(xyz[:, :2], normals)
    gutter = gaussian_filter(h, 6.0) - h
    hd, hs = np.gradient(gaussian_filter(h, 1.55), step)
    slope = np.hypot(hd, hs)
    # Snow lodges in sheltered side-valleys; wind strips convex ribs and steep
    # headwalls. North-facing gullies can keep narrow tongues well below névé.
    exposed_spur = smooth(7, 30, h - gaussian_filter(h, 12))
    accumulation = (
        (h - 255 - 21 * tier) / 111
        + (gutter * 0.058).clip(-0.79, 1.05)
        + 1.03 * (flow - 1.45).clip(-0.35, 2.3)
        - 1.05 * (slope - 0.45)
        + 0.81 * hs
        + 0.22 * hd
        + 0.48 * field(s + 0.46 * d, d * 0.55, 138, 67)
        - 0.62 * exposed_spur
        - 0.28 * outcrop * bedding_break
        - 0.50 * np.maximum(1 - 2 * tier, 0)
        - 2.5 * (1 - smooth(78, 158, h))
    )
    snow = smooth(-0.02, 0.48, accumulation)
    np.savez(
        out / "terrain.npz",
        xyz=xyz,
        faces=tri,
        colors=np.column_stack((ao.ravel()[ids], snow.ravel()[ids], tier.ravel()[ids])),
    )
    atlas = np.empty((SIZE, SIZE, 3), "uint8")
    normal = np.empty_like(atlas)
    for row in range(0, SIZE, 128):
        y, x = np.mgrid[row - 1 : row + 129, 0:SIZE]
        ss, dd = (x + 0.5) / SIZE * LENGTH, (1 - (y + 0.5) / SIZE) * DEPTH
        uv = [dd / step, ss / step]

        def sample(a):
            return map_coordinates(a, uv, order=1, mode="nearest")

        z = map_coordinates(h, uv, order=3, mode="nearest")
        fault = field(ss, dd, 86, 252)
        rockbed = ss * 0.31 + dd + 0.43 * z + 7 * fault
        seam = field(ss + 0.54 * dd, rockbed, 31, 123, 5.3)
        lamina = field(ss - 0.4 * dd, rockbed, 14, 81, 1.9)
        grit = field(ss, dd, 6.2, 47)
        rock = 0.65 * seam + 0.23 * lamina + 0.12 * grit
        mask = smooth(0.055, 0.41, sample(accumulation) + 0.13 * rock + 0.17 * fault)
        relief = z + (1 - mask * 0.77) * (1.49 * seam + 0.46 * lamina + 0.56 * grit)
        gz, gs = np.gradient(relief, -DEPTH / SIZE, LENGTH / SIZE)
        n = unit(np.stack((-gs, -gz, np.ones_like(gs)), axis=-1))
        lo = unit(low_normals(ss.clip(0, LENGTH), dd.clip(0, DEPTH)))
        tangent = unit(np.stack((lo[:, :, 2], np.zeros_like(gs), -lo[:, :, 0]), axis=-1))
        bitangent = np.cross(lo, tangent)
        nts = np.stack([(n * ax).sum(axis=-1) for ax in (tangent, bitangent, lo)], axis=-1)
        normal[row : row + 128] = np.rint((0.5 + 0.5 * nts[1:-1]).clip(0, 1) * 255).astype("uint8")
        # Palette in display sRGB. Input maps are interpreted as sRGB / data
        # respectively by both glTF and the re-imported Blender material.
        cavity = sample(ao)
        tint = np.clip(
            0.40 + 0.71 * sample(hs) + 0.22 * rock + 0.17 * fault - 0.056 * sample(gutter), 0, 1
        )
        exposed = np.array([88, 121, 214]) + tint[:, :, None] * np.array([62, 51, 21])
        bowl = smooth(0.97, 0.66, cavity) * (0.57 + 0.43 * smooth(0, 9, sample(gutter)))
        exposed += (np.array([86, 119, 214]) - exposed) * bowl[:, :, None]
        ice = np.array([232, 236, 255]) + np.clip(0.49 + 0.27 * fault + 0.14 * grit, 0, 1)[
            :, :, None
        ] * [11, 5, 0]
        pixels = exposed + (ice - exposed) * mask[:, :, None]
        atlas[row : row + 128] = np.rint(pixels[1:-1]).clip(0, 255).astype("uint8")
    Image.fromarray(atlas).save(out / "Alpine_Rock_and_Neve.png", optimize=True)
    Image.fromarray(normal).save(out / "Alpine_Erosion_Normal.png", optimize=True)


def mesh_object(name, positions, faces, uv, colors, mat, smooth_faces=True):
    import bpy

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(positions, [], faces)
    mesh.update()
    uv_layer = mesh.uv_layers.new(name="Surface")
    loops = np.empty(len(mesh.loops), dtype="i")
    mesh.loops.foreach_get("vertex_index", loops)
    uv_layer.data.foreach_set("uv", np.asarray(uv, dtype="f")[loops].ravel())
    attribute = mesh.color_attributes.new("Baked_Data", "FLOAT_COLOR", "POINT")
    rgba = np.column_stack((colors, np.ones(len(colors)))).astype("f")
    attribute.data.foreach_set("color", rgba.ravel())
    mesh.color_attributes.active_color = attribute
    mesh.polygons.foreach_set("use_smooth", np.full(len(mesh.polygons), smooth_faces))
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    mesh.materials.append(mat)
    return obj


def textured_material(name, albedo, normal=None):
    import bpy

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    pbr = nodes.get("Principled BSDF")
    pbr.inputs["Roughness"].default_value = 0.94
    pbr.inputs["Specular IOR Level"].default_value = 0.18

    def tex(path):
        image = bpy.data.images.load(str(path))
        image.pack()
        node = nodes.new("ShaderNodeTexImage")
        node.image = image
        return node

    base = tex(albedo)
    links.new(base.outputs["Color"], pbr.inputs["Base Color"])
    if normal:
        tex_n = tex(normal)
        tex_n.image.colorspace_settings.name = "Non-Color"
        basis = nodes.new("ShaderNodeNormalMap")
        links.new(tex_n.outputs["Color"], basis.inputs["Color"])
        links.new(basis.outputs["Normal"], pbr.inputs["Normal"])
    return mat


def terrain_mesh(work):
    mat = textured_material(
        "Alpine_Mountain", work / "Alpine_Rock_and_Neve.png", work / "Alpine_Erosion_Normal.png"
    )
    with np.load(work / "terrain.npz") as data:
        s, d, h = data["xyz"].T
        obj = mesh_object(
            "Western_Alpine_Range",
            np.column_stack((-d, s - 600, h)),
            data["faces"],
            np.column_stack((s / LENGTH, d / DEPTH)),
            data["colors"],
            mat,
        )
    obj["COLOR_0"] = "Linear data: R sky visibility, G snow coverage, B depth tier (0/0.5/1)."
    return obj


def pine_palette(work):
    from PIL import Image

    rgb = np.zeros((8, 32, 3), dtype="uint8")
    for a, b, rows in [
        ((67, 53, 37), (108, 88, 56), slice(0, 4)),
        ((40, 73, 21), (62, 104, 32), slice(4, 8)),
    ]:
        rgb[rows] = np.round(np.linspace(a, b, 32)).astype("uint8")
    Image.fromarray(rgb).save(work / "Alpine_Pine_Pigments.png")


class Stand:
    def __init__(self, rng):
        self.rng = rng
        self.vertices, self.faces, self.uv, self.colors = [], [], [], []

    def vertex(self, x, y, z, pigment, ao, bark=False):
        self.vertices.append((x, y, z))
        self.uv.append((max(0.016, min(0.984, pigment)), 0.75 if bark else 0.25))
        self.colors.append((ao, ao, ao))
        return len(self.vertices) - 1

    def tree(self, x, y, h):
        r = self.rng
        lean_x, lean_y = r.uniform(-0.043, 0.043) * h, r.uniform(-0.034, 0.034) * h

        def stem(t):
            return x + lean_x * t * t, y + lean_y * t * t

        old = []
        for t, rad in ((0, 0.012), (0.08, 0.009), (0.5, 0.006), (0.85, 0.0028), (1, 0.0005)):
            base = stem(t)
            ring = [
                self.vertex(
                    base[0] + h * rad * math.cos(k * math.tau / 6),
                    base[1] + h * rad * math.sin(k * math.tau / 6),
                    t * h,
                    0.22 + k / 13,
                    0.70 + 0.20 * t,
                    True,
                )
                for k in range(6)
            ]
            if old:
                for k in range(6):
                    n = (k + 1) % 6
                    self.faces.extend(((old[k], old[n], ring[n]), (old[k], ring[n], ring[k])))
            old = ring
        crown = r.uniform(0.105, 0.21)
        width = h * r.uniform(0.217, 0.298)
        whorls = max(8, round(h * 0.32) + 6)
        shade = r.uniform(0.16, 0.63)
        prevailing = r.uniform(0, math.tau)
        rot = r.uniform(0, math.tau)
        for layer in range(whorls):
            t = layer / whorls
            z = crown + (1 - crown) * t
            base = stem(z)
            reach = width * (1 - t) ** 0.78 * (0.80 + 0.20 * smooth(0, 0.19, t))
            count = r.randint(6, 8) if t < 0.74 else r.randint(4, 6)
            rot += r.uniform(1.65, 2.98)
            for k in range(count):
                a = rot + (k + r.uniform(-0.20, 0.20)) * math.tau / count
                ca, sa = math.cos(a), math.sin(a)
                size = reach * r.uniform(0.78, 1.17) * (1 + 0.13 * math.cos(a - prevailing))
                span = size * r.uniform(0.38, 0.58)
                bend = size * r.uniform(-0.12, 0.12)
                root_z = z * h + r.uniform(-0.018, 0.018) * h
                rise = (0.132 + 0.072 * t) * h * (1 - t) ** 0.67
                fresh = shade + r.uniform(-0.14, 0.14) + 0.19 * t

                def leaf(along, side, up, ao, pigment):
                    off = side * span + bend * along * along
                    return self.vertex(
                        base[0] + ca * size * along - sa * off,
                        base[1] + sa * size * along + ca * off,
                        root_z + up,
                        fresh + pigment,
                        ao,
                    )

                # The rib slopes down from its collar and turns up at the tip.
                # Two offset hanging sprays per side break the lower profile.
                root = leaf(0.015, 0, rise, 0.55, -0.18)
                rib = leaf(0.44, 0, 0.49 * rise, 0.84, 0.05)
                rib2 = leaf(0.76, 0, 0.10 * rise, 0.94, 0.16)
                tip = leaf(1, 0, -size * 0.072, 1, 0.31)
                left, right = [], []
                for side, margin in ((-1, left), (1, right)):
                    for along, spread, up in (
                        (0.24, 0.47, 0.14 * rise),
                        (0.57, 0.90, -0.10 * size),
                        (0.52, 0.42, -0.02 * size),
                        (0.84, 0.64, -0.18 * size),
                        (0.77, 0.23, -0.045 * size),
                        (0.94, 0.20, -0.115 * size),
                    ):
                        margin.append(
                            leaf(
                                along + r.uniform(-0.04, 0.04),
                                side * spread,
                                up + r.uniform(-0.045, 0.045) * size,
                                0.72 + 0.24 * along,
                                0.17 * along,
                            )
                        )
                for side, margin in ((1, left), (-1, right)):
                    a0, a1, a2, a3, a4, a5 = margin
                    faces = [
                        (root, a0, rib),
                        (a0, a1, rib),
                        (rib, a1, a2),
                        (rib, a2, rib2),
                        (a2, a3, rib2),
                        (rib2, a3, a4),
                        (rib2, a4, a5),
                        (rib2, a5, tip),
                    ]
                    self.faces.extend(f if side == 1 else f[::-1] for f in faces)
        # Short terminal leader visible over the top whorl.
        cap = self.vertex(*stem(1), h, fresh + 0.22, 0.99)
        ring = [
            self.vertex(
                stem(0.965)[0] + 0.028 * h * math.cos(k * math.tau / 5),
                stem(0.965)[1] + 0.028 * h * math.sin(k * math.tau / 5),
                (0.933 + r.uniform(-0.012, 0.012)) * h,
                fresh,
                0.89,
            )
            for k in range(5)
        ]
        self.faces.extend((ring[k], ring[(k + 1) % 5], cap) for k in range(5))


# (east, along the meadow rim, metres tall), stored around the stand origin.
GROVES = [
    [
        (0, 0, 22),
        (-4, -5, 18.2),
        (2, 7, 16.5),
        (-6, 9, 19.3),
        (3, -10.5, 12.5),
        (-1, 15, 10.8),
        (4, 18.5, 8),
    ],
    [(0, 0, 18.3), (-4.5, -3, 16.8), (2.6, 4.7, 12.3), (-1, 9.4, 9.6)],
    [(0, 0, 20.7), (-3.4, 4.9, 17.4), (3, -5.9, 15.2), (-5, -9.8, 18.1), (2, 9.8, 10.6)],
]


def spruce_meshes(work):
    mat = textured_material("Alpine_Pine", work / "Alpine_Pine_Pigments.png")
    mat.use_backface_culling = False
    trees = []
    for i, grove in enumerate(GROVES):
        model = Stand(random.Random(SEED + 13 * i))
        for tree in grove:
            model.tree(*tree)
        obj = mesh_object(TITLES[i], model.vertices, model.faces, model.uv, model.colors, mat, False)
        obj.location.y = i * 45
        obj["COLOR_0"] = "Linear baked foliage occlusion in R; G and B match R."
        obj["trees"] = len(grove)
        trees.append(obj)
    return trees


def export(objects, path):
    import bpy

    bpy.ops.object.select_all(action="DESELECT")
    for ob in objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_animations=False,
        export_lights=False,
        export_cameras=False,
        export_tangents=path.stem == "alpine_range",
        export_vertex_color="ACTIVE",
        export_extras=True,
        export_keep_originals=False,
    )


def inspect_glb(path):
    from io import BytesIO

    from PIL import Image

    raw = path.read_bytes()
    magic, version, total, size, kind = struct.unpack_from("<4sIIII", raw)
    assert (magic, version, total, kind) == (b"glTF", 2, len(raw), 0x4E4F534A)
    doc = json.loads(raw[20 : 20 + size])
    bin_offset = 28 + size

    def view(i):
        v = doc["bufferViews"][i]
        start = bin_offset + v.get("byteOffset", 0)
        return raw[start : start + v["byteLength"]]

    def accessor(i):
        a = doc["accessors"][i]
        dtype = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]
        n = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
        v = doc["bufferViews"][a["bufferView"]]
        r = np.ndarray(
            (a["count"], n),
            dtype=dtype,
            buffer=view(a["bufferView"]),
            offset=a.get("byteOffset", 0),
            strides=(v.get("byteStride", n * np.dtype(dtype).itemsize), np.dtype(dtype).itemsize),
        )
        return r / np.iinfo(dtype).max if a.get("normalized") else r

    primitives = [p for m in doc["meshes"] for p in m["primitives"]]
    images = {}
    for im in doc.get("images", []):
        assert "uri" not in im
        with Image.open(BytesIO(view(im["bufferView"]))) as image:
            images[im["name"]] = list(image.size)
    counts, colors = [], []
    for p in primitives:
        assert (
            p.get("mode", 4) == 4
            and {"POSITION", "NORMAL", "TEXCOORD_0", "COLOR_0"} <= p["attributes"].keys()
        )
        counts.append(doc["accessors"][p["indices"]]["count"] // 3)
        colors.append(accessor(p["attributes"]["COLOR_0"])[:, :3])
    c = np.vstack(colors)
    assert np.all(np.isfinite(c)) and np.min(c) >= 0 and np.max(c) <= 1.00001
    info = {
        "bytes": len(raw),
        "triangles": sum(counts),
        "primitives": len(primitives),
        "nodes": [n["name"] for n in doc["nodes"]],
        "material": doc["materials"][0]["name"],
        "triangles_per_mesh": dict(zip((m["name"] for m in doc["meshes"]), counts)),
        "embedded_images": images,
        "color_0_min": c.min(axis=0).round(4).tolist(),
        "color_0_max": c.max(axis=0).round(4).tolist(),
    }
    if path.stem == "alpine_range":
        assert info["material"] == "Alpine_Mountain"
        assert len(primitives) == 1 and 30000 <= sum(counts) <= 55000
        assert len(images) == 2 and all(v == [2048, 2048] for v in images.values())
        assert (
            "normalTexture" in doc["materials"][0]
            and "baseColorTexture" in doc["materials"][0]["pbrMetallicRoughness"]
        )
        assert "TANGENT" in primitives[0]["attributes"]
        tiers = np.unique(c[:, 2]).tolist()
        assert np.allclose(tiers, [0, 0.5, 1], atol=0.002)
        info["tier_peaks_m"] = [
            round(float(accessor(primitives[0]["attributes"]["POSITION"])[c[:, 2] == t, 1].max()), 1)
            for t in tiers
        ]
    else:
        assert info["material"] == "Alpine_Pine" and set(info["nodes"]) == set(TITLES)
        assert (
            len(primitives) == 3 and len(doc["materials"]) == 1 and list(images.values()) == [[32, 8]]
        )
        info["stand_tree_heights_m"] = {
            name: [h for _, _, h in group] for name, group in zip(TITLES, GROVES)
        }
    return info


def linear(hex_value):
    rgb = bytes.fromhex(hex_value)
    return tuple(
        v / 255 / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in rgb
    ) + (1.0,)


def new_scene():
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene


def read_assets():
    import bpy

    scene = new_scene()
    included, bounds = {}, {}
    for name in ("alpine_range", "pine_ridge_trees"):
        bpy.ops.import_scene.gltf(filepath=str(MODELS / f"{name}.glb"))
        obs = list(bpy.context.selected_objects)
        bounds[name] = {}
        mins, maxs = [], []
        for ob in obs:
            assert (
                ob.type == "MESH" and ob.data.color_attributes.active_color and len(ob.data.uv_layers)
            )
            # Every vertex after applying the imported node transform, in the
            # actual Y-up application frame. Inspect local stance pivots too.
            pos = np.empty(len(ob.data.vertices) * 3, "f")
            ob.data.vertices.foreach_get("co", pos)
            mx = np.array(ob.matrix_world, dtype=float)
            p = pos.reshape(-1, 3) @ mx[:3, :3].T + mx[:3, 3]
            p = np.column_stack((p[:, 0], p[:, 2], -p[:, 1]))
            lo, hi = p.min(0), p.max(0)
            mins.append(lo)
            maxs.append(hi)
            bounds[name][ob.name] = {
                "pivot_yup_m": [float(v) for v in (mx[0, 3], mx[2, 3], -mx[1, 3])],
                "min_yup_m": lo.round(3).tolist(),
                "max_yup_m": hi.round(3).tolist(),
            }
        lo, hi = np.min(mins, axis=0), np.max(maxs, axis=0)
        bounds[name]["size_xyz_m"] = (hi - lo).round(3).tolist()
        included[name] = sorted(obs, key=lambda ob: ob.name)
    (mountain,) = included["alpine_range"]
    assert bounds["alpine_range"][mountain.name]["pivot_yup_m"] == [0, 0, 0]
    dimensions = bounds["alpine_range"]["size_xyz_m"]
    assert abs(dimensions[0] - DEPTH) < 0.01 and abs(dimensions[2] - LENGTH) < 0.01
    assert 510 < dimensions[1] < 560
    return scene, mountain, included["pine_ridge_trees"], bounds


def optix(scene):
    import bpy

    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "OPTIX"
    p.refresh_devices()
    devices = []
    for device in p.devices:
        device.use = device.type == "OPTIX" and "4070" in device.name
        if device.use:
            devices.append(device.name)
    if not devices:
        raise RuntimeError("An RTX 4070 OptiX device is required for the review renders.")
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.seed = 37
    scene.cycles.max_bounces = 3
    scene.view_settings.view_transform = "Standard"
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    return devices


def light_and_sky(scene):
    import bpy
    from mathutils import Vector

    world = bpy.data.worlds.new("Alpine daylight")
    world.use_nodes = True
    scene.world = world
    nodes, links = world.node_tree.nodes, world.node_tree.links
    fill = nodes.get("Background")
    fill.inputs["Color"].default_value = linear("CAD9FF")
    fill.inputs["Strength"].default_value = 0.42
    ray = nodes.new("ShaderNodeLightPath")
    coords = nodes.new("ShaderNodeTexCoord")
    sep = nodes.new("ShaderNodeSeparateXYZ")
    links.new(coords.outputs["Generated"], sep.inputs[0])
    palette = nodes.new("ShaderNodeValToRGB")
    ramp = palette.color_ramp
    ramp.elements.remove(ramp.elements[1])
    for i, (angle, rgb) in enumerate(
        ((0, "CDC6FA"), (1.2, "C2CEFE"), (5, "86ACFC"), (9, "4883EF"), (18, "395FEA"), (28, "2548E5"))
    ):
        el = ramp.elements.new(math.sin(math.radians(angle))) if i else ramp.elements[0]
        el.color = linear(rgb)
    links.new(sep.outputs["Z"], palette.inputs["Fac"])
    sky = nodes.new("ShaderNodeBackground")
    links.new(palette.outputs["Color"], sky.inputs["Color"])
    mix = nodes.new("ShaderNodeMixShader")
    links.new(ray.outputs["Is Camera Ray"], mix.inputs[0])
    links.new(fill.outputs[0], mix.inputs[1])
    links.new(sky.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], nodes.get("World Output").inputs[0])
    lamp = bpy.data.lights.new("Meadow sun", "SUN")
    lamp.energy = 2.18
    lamp.angle = math.radians(1.1)
    lamp.color = linear("FFF9EC")[:3]
    ob = bpy.data.objects.new("Meadow sun", lamp)
    bpy.context.collection.objects.link(ob)
    ob.rotation_euler = (-Vector(SUN)).to_track_quat("-Z", "Y").to_euler()


def aerial_material(ob):
    """Consume the packed mask using game semantics after standard glTF import."""
    mat = ob.data.materials[0]
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    pbr = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    img = next(n for n in nodes if n.type == "TEX_IMAGE" and "Rock" in n.image.name)
    links.new(img.outputs[0], pbr.inputs["Base Color"])
    data = nodes.new("ShaderNodeVertexColor")
    data.layer_name = ob.data.color_attributes.active_color.name
    channels = nodes.new("ShaderNodeSeparateColor")
    links.new(data.outputs["Color"], channels.inputs["Color"])

    def math_node(op, a, b):
        m = nodes.new("ShaderNodeMath")
        m.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (float, int)):
                m.inputs[i].default_value = v
            else:
                links.new(v, m.inputs[i])
        return m.outputs[0]

    # Snow is already present in the albedo. R affects only indirect cavity
    # contrast; B and camera distance independently increase optical thickness.
    pigment = nodes.new("ShaderNodeMixRGB")
    pigment.blend_type = "MULTIPLY"
    pigment.inputs[0].default_value = 0.52
    links.new(img.outputs[0], pigment.inputs[1])
    links.new(channels.outputs["Red"], pigment.inputs[2])
    links.new(pigment.outputs[0], pbr.inputs["Base Color"])
    cam = nodes.new("ShaderNodeCameraData")
    distance = math_node("MAXIMUM", math_node("SUBTRACT", cam.outputs["View Distance"], 950), 0.0)
    extinction = math_node("MULTIPLY", distance, 0.000115)
    haze = math_node(
        "MINIMUM",
        0.89,
        math_node("ADD", math_node("MULTIPLY", channels.outputs["Blue"], 0.32), extinction),
    )
    mist = nodes.new("ShaderNodeEmission")
    air = nodes.new("ShaderNodeValToRGB")
    a, b = air.color_ramp.elements
    a.color, b.color = linear("678AE5"), linear("CDC6FA")
    links.new(
        math_node(
            "ADD",
            math_node("MULTIPLY", channels.outputs["Blue"], 0.74),
            math_node("MULTIPLY", extinction, 0.88),
        ),
        air.inputs[0],
    )
    links.new(air.outputs[0], mist.inputs[0])
    blend = nodes.new("ShaderNodeMixShader")
    links.new(haze, blend.inputs[0])
    links.new(pbr.outputs[0], blend.inputs[1])
    links.new(mist.outputs[0], blend.inputs[2])
    output = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
    links.new(blend.outputs[0], output.inputs[0])
    return extinction.node.inputs[1]


def grass_height(x, y):
    rim = 1820 + 60 * np.sin(y / 305) + 26 * np.sin(y / 108)
    return (
        4.3 * np.sin(y / 265 + x / 197)
        + 2.1 * np.sin(y / 94 - x / 131)
        + 20 * np.exp(-(((x - rim) / 92) ** 2))
        + 0.008 * (x - 800)
    )


def meadow():
    import bpy

    xs, ys = np.meshgrid(np.linspace(-160, 3100, 121), np.linspace(-2300, 5300, 205))
    xyz = np.column_stack((xs.ravel(), ys.ravel(), grass_height(xs, ys).ravel()))
    width = xs.shape[1]
    base = np.arange(xs.size).reshape(xs.shape)[:-1, :-1].ravel()
    faces = np.column_stack((base, base + 1, base + width + 1, base + width))
    mesh = bpy.data.meshes.new("Meadow")
    mesh.from_pydata(xyz, [], faces)
    mesh.update()
    mesh.polygons.foreach_set("use_smooth", np.full(len(mesh.polygons), True))
    ob = bpy.data.objects.new("Comparison meadow", mesh)
    bpy.context.collection.objects.link(ob)
    mat = bpy.data.materials.new("Review meadow grass")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    coords = nodes.new("ShaderNodeTexCoord")
    mult = nodes.new("ShaderNodeVectorMath")
    mult.operation = "MULTIPLY"
    mult.inputs[1].default_value = (0.06, 0.018, 0.04)
    links.new(coords.outputs["Object"], mult.inputs[0])
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1
    noise.inputs["Detail"].default_value = 5
    links.new(mult.outputs[0], noise.inputs[0])
    ramp = nodes.new("ShaderNodeValToRGB")
    a, b = ramp.color_ramp.elements
    a.position, a.color = 0.30, linear("8AA535")
    b.position, b.color = 0.72, linear("D2D94B")
    links.new(noise.outputs["Fac"], ramp.inputs[0])
    pbr = nodes.get("Principled BSDF")
    pbr.inputs["Roughness"].default_value = 1
    links.new(ramp.outputs[0], pbr.inputs["Base Color"])
    mesh.materials.append(mat)
    return ob


def camera_render(scene, work, file, size, loc, target, lens, ortho=False):
    import bpy
    from mathutils import Vector

    if scene.camera is None:
        cam = bpy.data.objects.new("Review camera", bpy.data.cameras.new("Review camera"))
        bpy.context.collection.objects.link(cam)
        scene.camera = cam
    cam = scene.camera
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "ORTHO" if ortho else "PERSP"
    if ortho:
        cam.data.ortho_scale = lens
    else:
        cam.data.lens = lens
    cam.data.clip_end = 22000
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.filepath = str(work / file)
    bpy.ops.render.render(write_still=True)


def render_assets(scene, mountain, trees, work):
    import bpy

    light_and_sky(scene)
    extinction = aerial_material(mountain)
    grass = meadow()
    # Preserve the native local origin of each reusable stand mesh.
    for tree in trees:
        tree.hide_render = True
    rng = random.Random(1902)
    instances = []

    def plant(t, x, y, angle, scale):
        ob = bpy.data.objects.new("Meadow rim " + t.name, t.data)
        bpy.context.collection.objects.link(ob)
        ob.location = (x, y, grass_height(x, y) - 0.20)
        ob.rotation_euler.z = angle
        ob.scale = (scale,) * 3
        instances.append(ob)

    stand = {t.name: t for t in trees}
    for name, x, y, angle in (
        ("Spruce_Stand", 1851, -1298, 0.92),
        ("Spruce_Copse", 1841, -1280, -0.31),
        ("Spruce_Outcrop", 1821, -1197, -0.44),
        ("Spruce_Copse", 1828, -578, 0.72),
    ):
        plant(stand[name], x, y, angle, 1.0)
    for row in range(2):
        y = -1390
        while y < 3300:
            x = (
                1784
                + 60 * math.sin(y / 305)
                + 26 * math.sin(y / 108)
                - row * 125
                + rng.uniform(-15, 15)
            )
            t = rng.choice(trees)
            plant(t, x, y, rng.uniform(-0.40, 0.40), rng.uniform(0.79, 1.16))
            y += rng.choice((rng.uniform(22, 46), rng.uniform(100, 238)))
    camera_render(scene, work, "horizon11.png", (974, 372), (2130, -1510, 32), (850, 440, 139), 47)
    camera_render(scene, work, "horizon14.png", (974, 372), (2260, -1070, 30), (1100, 1490, 135), 44)
    grass.hide_render = True
    for o in instances:
        o.hide_render = True
    bpy.ops.mesh.primitive_plane_add(size=45000, location=(0, 0, -2.5))
    floor = bpy.context.object
    mat = bpy.data.materials.new("Review plinth")
    mat.diffuse_color = linear("C5CDDA")
    floor.data.materials.append(mat)
    extinction.default_value = 0.000018
    camera_render(
        scene, work, "survey.png", (1760, 650), (4470, 1060, 2890), (-845, 1790, 113), 5440, True
    )
    scene.cycles.samples = 32
    camera_render(scene, work, "cirque.png", (866, 384), (-138, 1370, 760), (-890, 745, 347), 39)
    mountain.hide_render = True
    for i, t in enumerate(sorted(trees, key=lambda o: TITLES.index(o.name))):
        t.hide_render = False
        t.location = (0, (0, 41, 76)[i], 0)
    floor.location.z = -0.06
    mat.diffuse_color = linear("9BA699")
    camera_render(scene, work, "canopy.png", (866, 384), (115, -2, 35), (0, 34, 10), 112, True)


def plates(work):
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    def font(size, bold=False):
        names = ("segoeuib.ttf", "DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf", "DejaVuSans.ttf")
        for name in names:
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                continue
        return ImageFont.load_default(size=size)

    bg = (245, 246, 243)
    ink = (29, 42, 45)
    label = (65, 85, 85)

    def text(draw, x, y, string, size, color=ink, bold=False):
        draw.text((x, y), string, fill=color, font=font(size, bold), anchor="lt")

    def paste(p, im, box):
        x, y, w, h = box
        p.paste(ImageOps.fit(im.convert("RGB"), (w, h), method=Image.Resampling.LANCZOS), (x, y))

    def load(name):
        return Image.open(work / name)

    compare = Image.new("RGB", (1836, 857), bg)
    dr = ImageDraw.Draw(compare)
    text(dr, 29, 21, "Western alpine horizon", 32, bold=True)
    text(dr, 29, 74, "REFERENCE   /   Frame 11", 18, label, True)
    text(dr, 929, 74, "MEADOW VIEW   /   Western approach", 18, label, True)
    paste(
        compare,
        Image.open(REFERENCE / "frames/frame_11.png").crop((0, 493, 604, 723)),
        (29, 104, 878, 335),
    )
    paste(compare, load("horizon11.png"), (929, 104, 878, 335))
    text(dr, 29, 463, "REFERENCE   /   Frame 14 meadow crop", 18, label, True)
    text(dr, 929, 463, "MEADOW VIEW   /   Down the valley", 18, label, True)
    paste(
        compare,
        Image.open(REFERENCE / "crops/grass_mountains_f14.png").crop((0, 128, 518, 326)),
        (29, 493, 878, 335),
    )
    paste(compare, load("horizon14.png"), (929, 493, 878, 335))
    compare.save(HERE / "review_compare.png")
    overview = Image.new("RGB", (1816, 1199), bg)
    dr = ImageDraw.Draw(overview)
    text(dr, 28, 20, "Western alpine range", 32, bold=True)
    text(dr, 28, 72, "TERRAIN SURVEY   /   Three watersheds along the western rim", 18, label, True)
    paste(overview, load("survey.png"), (28, 102, 1760, 619))
    text(dr, 28, 750, "MAIN MASSIF   /   Arêtes and snow couloirs", 19, label, True)
    text(dr, 922, 750, "MEADOW RIM   /   Three spruce stands", 19, label, True)
    paste(overview, load("cirque.png"), (28, 786, 866, 384))
    paste(overview, load("canopy.png"), (922, 786, 866, 384))
    overview.save(HERE / "review_overview.png")


def build():
    import bpy

    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    python = os.environ.get("IR_PYTHON") or shutil.which("python")
    if not python:
        raise RuntimeError("Set IR_PYTHON to a Python executable with numpy, scipy and pillow.")

    def external(cmd, work):
        subprocess.run([python, "-B", str(Path(__file__).resolve()), cmd, str(work)], check=True)

    with tempfile.TemporaryDirectory(prefix=".build-", dir=HERE) as tmp:
        work = Path(tmp)
        if "--review" not in args:
            new_scene()
            external("geology", work)
            external("palette", work)
            export([terrain_mesh(work)], MODELS / "alpine_range.glb")
            export(spruce_meshes(work), MODELS / "pine_ridge_trees.glb")
        scene, mountain, trees, bounds = read_assets()
        devices = optix(scene)
        render_assets(scene, mountain, trees, work)
        external("plates", work)
        external("inspect", work)
        stats = json.loads((work / "inspect.json").read_text())
        stats.update(
            {
                "blender": bpy.app.version_string,
                "engine": "Cycles",
                "device": "OPTIX",
                "gpu": devices,
                "sun_direction_blender": unit(np.array(SUN)).round(6).tolist(),
                "reimport_bounds_yup_m": bounds,
                "usage": {
                    "alpine_range": "Place the origin west of the route. Mesh extends from local X=0 to -1800. The review eye is 2130–2260 m east of the origin. Data COLOR_0 must be read separately from the albedo texture.",
                    "pine_ridge_trees": "Instance one named mesh geometry per stand around its local origin. The three display nodes are spaced along -Z.",
                },
            }
        )
        (HERE / "stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] in ("geology", "palette", "plates", "inspect"):
        operation, folder = sys.argv[1], Path(sys.argv[2])
        if operation == "inspect":
            stats = {n: inspect_glb(MODELS / f"{n}.glb") for n in ("alpine_range", "pine_ridge_trees")}
            (folder / "inspect.json").write_text(json.dumps(stats))
        else:
            {"geology": geology, "palette": pine_palette, "plates": plates}[operation](folder)
    else:
        build()
