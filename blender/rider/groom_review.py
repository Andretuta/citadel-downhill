"""Shade the imported groom in the review scene.

The exported strands are flat ribbons, a form for the game's rasteriser. Cycles
renders hair as curves, so each ribbon read back from the GLB becomes one curve
through the midpoints of its rings, with the ribbon's half width as its radius.
The curves take Cycles' Principled Hair BSDF in Chiang's model; the cap under
them is a dark, rough surface darkened by its baked occlusion.
"""
import json
import struct
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

ROOT, TIP = "35200F", "7C5024"     # sRGB pigment of a strand at the root and at the tip
CAP = "3A2413"
COMPONENTS = {5126: ("<f4", None), 5125: ("<u4", None), 5123: ("<u2", 65535.), 5121: ("u1", 255.),
              5122: ("<i2", 32767.), 5120: ("i1", 127.)}


def srgb(h):
    v = [int(h[i:i+2], 16)/255 for i in (0, 2, 4)]
    return tuple(c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4 for c in v)


def read_glb(path):
    raw = Path(path).read_bytes()
    n = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20:20+n])
    start = 28+n
    return doc, raw[start:start+doc["buffers"][0]["byteLength"]]


def accessor(doc, buf, index):
    a = doc["accessors"][index]
    view = doc["bufferViews"][a["bufferView"]]
    dtype, scale = COMPONENTS[a["componentType"]]
    width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
    size = np.dtype(dtype).itemsize
    data = np.ndarray((a["count"], width), dtype=dtype, buffer=buf,
                      offset=view.get("byteOffset", 0)+a.get("byteOffset", 0),
                      strides=(view.get("byteStride", size*width), size)).astype(np.float64)
    if a.get("normalized") and scale:
        data = np.maximum(data/scale, -1.)
    return data


def exported_fibres(obj, glb):
    """Fibres of the exported Rider_Hair primitive, at the vertices Blender imported."""
    doc, buf = read_glb(glb)
    node = next(n for n in doc["nodes"] if n.get("name") == obj.name)
    prim, = doc["meshes"][node["mesh"]]["primitives"]
    attrs = prim["attributes"]
    position = accessor(doc, buf, attrs["POSITION"])
    colour = accessor(doc, buf, attrs["COLOR_0"])
    uv = accessor(doc, buf, attrs["TEXCOORD_0"])
    # Match every exported vertex with the vertex Blender imported for it.
    mesh = obj.data
    world = [obj.matrix_world@v.co for v in mesh.vertices]
    tree = KDTree(len(world))
    for i, p in enumerate(world):
        tree.insert(p, i)
    tree.balance()
    # glTF positions are +Y up and -Z forward; the importer turns them back to Blender's axes.
    to_blender = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=np.float64)
    imported = np.empty((len(position), 3))
    worst = 0.
    for i, p in enumerate(position):
        co, k, d = tree.find(obj.matrix_world@Vector(to_blender@p))
        worst = max(worst, d)
        imported[i] = world[k]
    # Each ring is two vertices, edge 0 then edge 1; a fibre starts at each ring with t = 0.
    roots = np.flatnonzero(colour[0::2, 1] < 1e-6)*2
    ends = list(roots[1:])+[len(position)]
    fibres = []
    for a, b in zip(roots, ends):
        left, right = imported[a:b:2], imported[a+1:b:2]
        assert np.all(uv[a:b:2, 0] < .5) and np.all(uv[a+1:b:2, 0] > .5)
        fibres.append(((left+right)*.5, np.linalg.norm(right-left, axis=1)*.5, float(colour[a, 2]),
                       colour[a:b:2, 0]))
    return fibres, worst


def curves(name, fibres, material):
    data = bpy.data.hair_curves.new(name)
    data.add_curves([len(f[0]) for f in fibres])
    data.position_data.foreach_set("vector", np.concatenate([f[0] for f in fibres]).astype(np.float32).ravel())
    radius = data.attributes.new("radius", "FLOAT", "POINT")
    radius.data.foreach_set("value", np.concatenate([f[1] for f in fibres]).astype(np.float32))
    occ = data.attributes.new("occlusion", "FLOAT", "POINT")
    occ.data.foreach_set("value", np.concatenate([f[3] for f in fibres]).astype(np.float32))
    tone = data.attributes.new("tone", "FLOAT", "CURVE")
    tone.data.foreach_set("value", np.array([f[2] for f in fibres], dtype=np.float32))
    data.materials.append(material)
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    return obj


def strand_material():
    """Chiang's Principled Hair: chestnut at the root, warm honey toward the tip."""
    mat = bpy.data.materials.new("Review · strands, Principled Hair (Chiang)")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    hair = nodes.new("ShaderNodeBsdfHairPrincipled")
    hair.model = "CHIANG"
    hair.parametrization = "COLOR"
    info = nodes.new("ShaderNodeHairInfo")
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    ramp.color_ramp.elements[0].position = .02
    ramp.color_ramp.elements[0].color = (*srgb(ROOT), 1)
    ramp.color_ramp.elements[1].position = .96
    ramp.color_ramp.elements[1].color = (*srgb(TIP), 1)
    links.new(info.outputs["Intercept"], ramp.inputs[0])
    tone = nodes.new("ShaderNodeAttribute")
    tone.attribute_name = "tone"
    gain = nodes.new("ShaderNodeMapRange")
    gain.inputs["To Min"].default_value = .86
    gain.inputs["To Max"].default_value = 1.14
    links.new(tone.outputs["Fac"], gain.inputs["Value"])
    # The baked occlusion darkens buried strands as the game's shader does: the under-bed reads deeper.
    occ = nodes.new("ShaderNodeAttribute")
    occ.attribute_name = "occlusion"
    bed = nodes.new("ShaderNodeMapRange")
    bed.inputs["From Min"].default_value = .12
    bed.inputs["From Max"].default_value = .85
    bed.inputs["To Min"].default_value = .55
    links.new(occ.outputs["Fac"], bed.inputs["Value"])
    shade = nodes.new("ShaderNodeMath")
    shade.operation = "MULTIPLY"
    links.new(gain.outputs[0], shade.inputs[0])
    links.new(bed.outputs[0], shade.inputs[1])
    tint = nodes.new("ShaderNodeMix")
    tint.data_type = "RGBA"
    tint.blend_type = "MULTIPLY"
    tint.inputs["Factor"].default_value = 1
    links.new(ramp.outputs["Color"], tint.inputs["A"])
    links.new(shade.outputs[0], tint.inputs["B"])
    links.new(tint.outputs["Result"], hair.inputs["Color"])
    hair.inputs["Roughness"].default_value = .26
    hair.inputs["Radial Roughness"].default_value = .32
    hair.inputs["Coat"].default_value = .12
    hair.inputs["IOR"].default_value = 1.55
    hair.inputs["Offset"].default_value = .035
    hair.inputs["Random Roughness"].default_value = .12
    links.new(hair.outputs[0], out.inputs["Surface"])
    return mat


def shade_cap(obj):
    mesh = obj.data
    mat = bpy.data.materials.new("Review · dark scalp cap")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    paint = nodes.new("ShaderNodeVertexColor")
    paint.layer_name = mesh.color_attributes.active_color.name
    split = nodes.new("ShaderNodeSeparateColor")
    links.new(paint.outputs["Color"], split.inputs["Color"])
    shade = nodes.new("ShaderNodeMath")
    shade.operation = "MULTIPLY_ADD"
    shade.inputs[1].default_value = 1.2
    shade.inputs[2].default_value = .35
    links.new(split.outputs["Red"], shade.inputs[0])
    tint = nodes.new("ShaderNodeMix")
    tint.data_type = "RGBA"
    tint.blend_type = "MULTIPLY"
    tint.inputs["Factor"].default_value = 1
    tint.inputs["A"].default_value = (*srgb(CAP), 1)
    links.new(shade.outputs[0], tint.inputs["B"])
    links.new(tint.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = .55
    mesh.materials.clear()
    mesh.materials.append(mat)


def shade_groom(hair, cap, glb):
    """Replace the imported ribbons with matching curves and shade both layers."""
    fibres, worst = exported_fibres(hair, glb)
    assert worst < 2e-5, f"imported strand vertices drift {worst} m from the file"
    strands = curves("Review strands", fibres, strand_material())
    hair.hide_render = True
    shade_cap(cap)
    scene = bpy.context.scene
    scene.cycles_curves.shape = "THICK"
    scene.cycles_curves.subdivisions = 3
    return {"curves": len(fibres), "points": int(sum(len(f[0]) for f in fibres)),
            "importedVertexDriftMetres": worst, "object": strands.name}
