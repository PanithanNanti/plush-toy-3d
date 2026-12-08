"""Shared helpers for the Blender-side scripts (imported, never run on its own)."""
import json
import math
import os
import sys

import bpy
from mathutils import Vector


def args():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def toy():
    return bpy.data.objects["Toy"]


def info():
    sc = bpy.context.scene
    return {"target": Vector(sc["toy_target"]), "scale": float(sc["toy_scale"]), "name": sc["toy_name"],
            "wag": json.loads(sc["toy_wag"]), "physics": json.loads(sc["toy_physics"])}


def set_variant(variant):
    """plush | jelly | chrome | wire. Slot 0 is the body; wire swaps every slot and shows a sparse cage."""
    ob, mats = toy(), bpy.data.materials
    if variant == "wire":
        wm = mats.get("WireMat") or mats.new("WireMat")
        b = next(n for n in wm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Base Color"].default_value = (0.0, 0.22, 1.0, 1)
        b.inputs["Emission Color"].default_value = (0.0, 0.35, 1.0, 1)
        b.inputs["Emission Strength"].default_value = 0.7
        for i in range(len(ob.data.materials)):
            ob.data.materials[i] = wm
        for m in ob.modifiers:  # subdividing first would make the remesh below ~10x slower per frame
            if m.type == "SUBSURF":
                m.show_render = m.show_viewport = False
        grid = ob.modifiers.new("WireGrid", "REMESH")  # even quad grid reads as a clean construction cage
        grid.mode, grid.voxel_size, grid.adaptivity = "VOXEL", 0.03 * info()["scale"], 0.0
        wf = ob.modifiers.new("Wire", "WIREFRAME")
        wf.thickness, wf.use_replace = 0.0035 * info()["scale"], True
        return
    ob.data.materials[0] = mats[{"plush": "Plush", "jelly": "Jelly", "chrome": "Chrome", "clay": "Clay"}[variant]]
    if variant == "clay" and os.environ.get("TOY_PLAIN"):  # form review: one plain colour, no paint
        nt = mats["Clay"].node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        for l in list(bsdf.inputs["Base Color"].links):
            nt.links.remove(l)
        bsdf.inputs["Base Color"].default_value = (0.62, 0.58, 0.54, 1)
    if variant == "chrome":  # stripes in the world expose any ripple in the surface
        w = bpy.context.scene.world.node_tree
        bg = next(n for n in w.nodes if n.type == "BACKGROUND")
        wave = w.nodes.new("ShaderNodeTexWave")
        wave.inputs["Scale"].default_value = 6
        w.links.new(wave.outputs["Color"], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 1.0


def setup_render(res, samples, engine="cycles", jelly=False):
    sc = bpy.context.scene
    rx, ry = (int(v) for v in res.split("x"))
    r = sc.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = rx, ry, 100
    r.image_settings.file_format = "PNG"
    for k in dir(r):  # Blender writes the .blend path, date and host into every PNG's text chunks: keep them out
        if k.startswith("use_stamp"):
            setattr(r, k, False)
    if engine == "eevee":
        r.engine = "BLENDER_EEVEE"
        sc.eevee.taa_render_samples = samples
        return "EEVEE"
    r.engine = "CYCLES"
    c = sc.cycles
    device = "CPU"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            if any(d.type != "CPU" for d in prefs.devices):
                for d in prefs.devices:
                    d.use = True
                device = "GPU"
                break
        except TypeError:
            continue
    c.device, c.samples, c.use_denoising = device, samples, True
    c.max_bounces, c.transmission_bounces, c.volume_bounces, c.transparent_max_bounces = 16, 16, 4, 16
    return f"CYCLES/{device}"


def place_camera(angle_deg=0.0, dist=1.0, lens=62, portrait=False, height=0.0, target=None):
    """Orbit the saved 3/4-front camera around the toy by angle_deg (positive = toward the face).
    target: a point in the toy's own coordinates to aim at instead of its centre (face close-ups)."""
    sc, inf = bpy.context.scene, info()
    cam, tgt, s = sc.camera, inf["target"], inf["scale"]
    if target is not None:
        bpy.context.view_layer.update()
        tgt = toy().matrix_world @ Vector(target)
    base = Vector((2.50, -2.75, 0.43 + height)) * s
    a = math.radians(angle_deg)
    rot = Vector((base.x * math.cos(a) - base.y * math.sin(a), base.x * math.sin(a) + base.y * math.cos(a), base.z))
    cam.location = tgt + rot * dist
    cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.sensor_fit = "HORIZONTAL" if portrait else "AUTO"
    cam.data.dof.focus_distance = (tgt + Vector((0.35 * s, 0, 0)) - cam.location).length
    if target is not None:
        cam.data.dof.focus_distance = (tgt - cam.location).length


def add_wag():
    """Tail wag: bend around Z, pivot just behind the head; returns the modifier to animate."""
    ob, inf = toy(), info()
    piv = bpy.data.objects.new("WagPivot", None)
    bpy.context.scene.collection.objects.link(piv)
    piv.parent = ob
    piv.location = (inf["wag"].get("pivot_x", 0.25), 0, 0)
    piv.rotation_euler = (0, 0, math.pi)
    bend = ob.modifiers.new("Wag", "SIMPLE_DEFORM")
    axis = "Y" if inf["wag"].get("axis") == "vertical" else "Z"  # vertical = whale/dolphin flukes, side = fish
    bend.deform_method, bend.deform_axis, bend.origin, bend.limits = "BEND", axis, piv, (0.5, 1.0)
    ob.modifiers.move(ob.modifiers.find("Wag"), 0)
    return bend


def swim_pose(bend, f, fps=24):
    ob, inf = toy(), info()
    period = inf["wag"].get("period_s", 1.6)
    t = f / fps
    ph = 2 * math.pi * t / period
    bend.angle = math.radians(inf["wag"].get("angle_deg", 28)) * math.sin(ph)
    if "base_z" not in ob:
        ob["base_z"] = ob.location.z
    ob.location.z = ob["base_z"] + 0.05 * inf["scale"] * math.sin(2 * math.pi * t / 4.0)
    ob.rotation_euler = (math.radians(3) * math.sin(ph + 1.0), 0,
                         ob.get("base_yaw", 0.0) + math.radians(6) * math.sin(ph - 1.2))
