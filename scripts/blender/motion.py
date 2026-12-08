"""Swim loop frames.  -- <outdir> <variant> <first> <last> <total> <WxH> <samples> <engine>
Frame f uses the camera angle of a continuous orbit over frames 0..total-1, so segments rendered
separately (even negative frame numbers for an intro) line up for cross-fades."""
import json
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(__file__))
import common as C  # noqa: E402

outdir, variant, first, last, total, res, samples, engine = C.args()[:8]
first, last, total = int(first), int(last), int(total)
os.makedirs(outdir, exist_ok=True)
C.set_variant(variant)
dev = C.setup_render(res, int(samples), engine)
bend = C.add_wag()
portrait = int(res.split("x")[1]) > int(res.split("x")[0])
for f in range(first, last + 1):
    C.swim_pose(bend, f)
    C.place_camera(-22 + 44 * f / max(1, total - 1), dist=1.12, portrait=portrait)
    bpy.context.scene.render.filepath = os.path.join(outdir, f"{f - first:04d}.png")
    bpy.ops.render.render(write_still=True)
print("@@JSON@@" + json.dumps({"outdir": outdir, "frames": last - first + 1, "device": dev}))
