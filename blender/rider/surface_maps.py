"""Baked material maps and Cycles review-device selection."""
import shutil
import subprocess
from pathlib import Path

import bpy


def optix(scene):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    devices = []
    for device in prefs.devices:
        device.use = device.type == "OPTIX"
        if device.use:
            devices.append(device.name)
    assert devices, "An OptiX device is required to render the reviews"
    scene.cycles.device = "GPU"
    return devices


def bake(directory):
    subprocess.run([shutil.which("python"), str(Path(__file__).with_name("pack_maps.py")),
                    str(directory)], check=True)
    return {"resolution":[1024,1024], "method":"procedural combed fibres, shared by the pigment and flow maps",
            "gradientSRGB":["#4E3119","#8C5C2E","#C99352"], "alpha":"opaque",
            "uvSets":{"0":"across each blade, root to tip","1":"pigment lookup","2":"flow lookup, U along the fibre"}}, {p.stem:p.read_bytes() for p in directory.glob("map_*.png")}
