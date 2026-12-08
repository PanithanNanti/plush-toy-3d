"""Still image.  -- <out.png> <variant plush|jelly|chrome|wire> <WxH> <samples> <angle_deg> <engine>"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(__file__))
import common as C  # noqa: E402

A = C.args()
out, variant, res, samples, angle, engine = A[:6]
target = [float(v) for v in A[6:9]] if len(A) >= 9 else None   # close-up aim point (toy coordinates)
dist = float(A[9]) if len(A) > 9 else 1.0
C.set_variant(variant)
dev = C.setup_render(res, int(samples), engine)
C.place_camera(float(angle), dist=dist, portrait=int(res.split("x")[1]) > int(res.split("x")[0]), target=target)
bpy.context.scene.render.filepath = out
bpy.ops.render.render(write_still=True)
print("@@JSON@@" + __import__("json").dumps({"out": out, "variant": variant, "device": dev}))
