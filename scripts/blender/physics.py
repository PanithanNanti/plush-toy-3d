"""Squish physics: a coarse lattice cage around the toy gets a real Blender soft body; the toy follows the
cage through a Lattice modifier, so 383k vertices jiggle for the cost of ~50 simulated points.
The toy hops, falls onto the floor (the backdrop is a collider) and squashes, wobbles, hops again.
-- <outdir> <variant> <frames> <WxH> <samples> <engine> <angle_deg>
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import common as C  # noqa: E402

outdir, variant, frames, res, samples, engine, angle = C.args()[:7]
frames, angle = int(frames), float(angle)
DRY = outdir == "DRY"
ONLY = {int(v) for v in os.environ.get("TOY_ONLY", "").split(",") if v}  # debug: render just these frames
if not DRY:
    os.makedirs(outdir, exist_ok=True)
sc = bpy.context.scene
ob, inf = C.toy(), C.info()
s, phys = inf["scale"], inf["physics"]
squish = float(phys.get("squish", 0.5))           # 0 = firm, 1 = very soft
hop = float(phys.get("drop_height", 0.45)) * s

C.set_variant(variant)
dev = C.setup_render(res, int(samples), engine)

# cage = lattice around the toy's local bounding box, parented to the toy
bb = [Vector(c) for c in ob.bound_box]
lo = Vector([min(v[i] for v in bb) for i in range(3)])
hi = Vector([max(v[i] for v in bb) for i in range(3)])
ld = bpy.data.lattices.new("Cage")
ld.points_u, ld.points_v, ld.points_w = 6, 4, 4
ld.interpolation_type_u = ld.interpolation_type_v = ld.interpolation_type_w = "KEY_BSPLINE"
cage = bpy.data.objects.new("Cage", ld)
sc.collection.objects.link(cage)
cage.parent = ob
cage.location = (lo + hi) / 2
cage.scale = (hi - lo) * 1.12
cage.hide_render = True
lat = ob.modifiers.new("Squish", "LATTICE")
lat.object = cage
ob.modifiers.move(ob.modifiers.find("Squish"), 0)

sbm = cage.modifiers.new("Softbody", "SOFT_BODY")
sb = cage.soft_body
G = [float(v) for v in os.environ.get("TOY_SB", "").split(",") if v] or [0.85, 0.55, 0.3]  # stable: tested
sb.use_goal, sb.goal_default, sb.goal_min, sb.goal_max = True, G[0], G[0], G[0]  # lattice points carry no goal weight: pin it
sb.goal_spring, sb.goal_friction = G[1], G[2]
sb.mass, sb.use_edges, sb.pull, sb.push, sb.damping = 1.0, True, 0.6, 0.6, 0.4
sb.use_stiff_quads, sb.shear = True, 0.6
sb.effector_weights.gravity = 0.0          # inertia does the squashing; the rest shape keeps its plush pose
sbm.point_cache.frame_start, sbm.point_cache.frame_end = 0, frames
cyc = bpy.data.objects["Cyc"]
col = cyc.modifiers.new("Collision", "COLLISION")
cyc.collision.thickness_outer, cyc.collision.damping = 0.02 * s, 0.6

# motion: rest -> hop up -> fall to the floor (gravity curve) -> settle -> small hop -> settle
bpy.context.view_layer.update()
world_bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
z0 = ob.location.z
bottom_off = z0 - min(v.z for v in world_bb)               # origin height above the toy's lowest point
floor_z = bottom_off + 0.03 * s                             # toy bottom just above the floor


def height(f):
    t = f / 24.0
    if t < 0.35:
        return z0
    if t < 0.65:                                             # hop up, ease out
        u = (t - 0.35) / 0.30
        return z0 + hop * (1 - (1 - u) ** 2)
    top = z0 + hop
    fall = math.sqrt(2 * (top - floor_z) / 9.81)             # free fall time from the top to the floor
    if t < 0.65 + fall:
        return top - 0.5 * 9.81 * (t - 0.65) ** 2
    t2 = t - (0.65 + fall)
    if 1.2 < t2 < 1.2 + 0.36:                                # second, smaller hop
        u = (t2 - 1.2) / 0.36
        return floor_z + 0.12 * s * 4 * u * (1 - u)
    return floor_z


T_LAND = 0.65 + math.sqrt(2 * (z0 + hop - floor_z) / 9.81)
T_LAND2 = T_LAND + 1.56


def squash(f):
    """Vertical scale: stretch while falling fast, squash on each landing, decaying wobble back to 1."""
    t = f / 24.0
    k = 0.32 * squish
    sz = 1.0
    if 0.65 < t < T_LAND:
        sz = 1 + 0.12 * squish * min(1.0, (t - 0.65) / (T_LAND - 0.65))
    for tl, amp in ((T_LAND, k), (T_LAND2, k * 0.45)):
        if t >= tl:
            u = t - tl
            sz = 1 - amp * math.exp(-4.5 * u) * math.cos(15 * u)
    return sz


portrait = int(res.split("x")[1]) > int(res.split("x")[0])
C.place_camera(angle, dist=1.12, portrait=portrait)
cam = sc.camera
cam.data.dof.use_dof = False
sc.frame_start, sc.frame_end = 0, frames
low = []
for f in range(frames):
    sz = squash(f)
    ob.scale = (1 / math.sqrt(sz), 1 / math.sqrt(sz), sz)            # keep the volume
    ob.location.z = height(f) - bottom_off * (1 - sz)               # scale about the toy's bottom
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    me = ob.evaluated_get(dg).to_mesh()
    mz = [(ob.matrix_world @ v.co).z for i, v in enumerate(me.vertices) if i % 97 == 0]
    ob.evaluated_get(dg).to_mesh_clear()
    rest_h = rest_h if f else max(mz) - min(mz)
    low.append(round((max(mz) - min(mz)) / rest_h, 3))
    if DRY:  # debug: report motion instead of rendering
        print(f"f{f} loc={ob.location.z:.3f} bottom={min(mz):.3f} height_ratio={low[-1]}")
        continue
    if ONLY and f not in ONLY:
        continue
    sc.render.filepath = os.path.join(outdir, f"{f:04d}.png")
    bpy.ops.render.render(write_still=True)
# low[] = toy height / rest height: < 1 means squashed, > 1 stretched. Report the extremes as proof.
print("@@JSON@@" + json.dumps({"outdir": outdir, "frames": frames, "device": dev,
                               "squash_min": min(low), "stretch_max": max(low)}))
