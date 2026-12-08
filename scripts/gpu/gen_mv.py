"""Multi-view image -> 3D shape with Hunyuan3D-2mv (run on a CUDA machine).

  python gen_mv.py turnaround.png out_dir [--views front,left,back,three_quarter] [--steps 50] [--octree 380]

turnaround.png: one row of equal-width views, in the order given by --views (default: the order
make by `codex-image` in the skill: front, left side profile, back, three-quarter). Each view is cut out
(rembg), only its largest blob is kept, it is centred on a square canvas, and the views named front / left /
back / right are fed to the model. Writes out_dir/views/*.png, out_dir/shape.glb and out_dir/report.json.
"""
import argparse
import json
import os
import time

import numpy as np
import torch
from PIL import Image
from skimage.measure import label

from hy3dgen.rembg import BackgroundRemover
from hy3dgen.shapegen import Hunyuan3DDiTFlowMatchingPipeline

ap = argparse.ArgumentParser()
ap.add_argument("sheet")
ap.add_argument("out")
ap.add_argument("--views", default="front,left,back,three_quarter")
ap.add_argument("--steps", type=int, default=50)
ap.add_argument("--octree", type=int, default=380)
ap.add_argument("--seed", type=int, default=12345)
a = ap.parse_args()
os.makedirs(os.path.join(a.out, "views"), exist_ok=True)

sheet = Image.open(a.sheet).convert("RGB")
names = a.views.split(",")
W, H = sheet.size
rembg = BackgroundRemover()
model_views = {}
for i, name in enumerate(names):
    cell = sheet.crop((i * W // len(names), 0, (i + 1) * W // len(names), H))
    rgba = rembg(cell).convert("RGBA")
    alpha = np.array(rgba)[:, :, 3] > 127
    lab = label(alpha)
    if lab.max() == 0:
        raise SystemExit(f"view {name}: nothing found after background removal")
    keep = lab == (np.bincount(lab.ravel())[1:].argmax() + 1)          # the main object only
    arr = np.array(rgba)
    arr[:, :, 3] = np.where(keep, arr[:, :, 3], 0)
    ys, xs = np.nonzero(keep)
    crop = Image.fromarray(arr).crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    side = int(max(crop.size) * 1.15)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2))
    sq = sq.resize((512, 512), Image.LANCZOS)
    sq.save(os.path.join(a.out, "views", f"{name}.png"))
    if name in ("front", "left", "back", "right"):
        model_views[name] = sq

pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(
    "tencent/Hunyuan3D-2mv", subfolder="hunyuan3d-dit-v2-mv", variant="fp16")
torch.cuda.reset_peak_memory_stats()
t0 = time.time()
mesh = pipe(image=model_views, num_inference_steps=a.steps, octree_resolution=a.octree, num_chunks=20000,
            generator=torch.manual_seed(a.seed), output_type="trimesh")[0]
gen_s = time.time() - t0
try:  # clean-up passes need pymeshlab; skip them if it is missing
    from hy3dgen.shapegen import DegenerateFaceRemover, FloaterRemover
    mesh = DegenerateFaceRemover()(FloaterRemover()(mesh))
    cleaned = True
except Exception as e:  # noqa: BLE001
    cleaned = f"skipped: {type(e).__name__}"
out = os.path.join(a.out, "shape.glb")
mesh.export(out)
rep = {"glb": out, "views_used": list(model_views), "seconds": round(gen_s, 1),
       "peak_gpu_gb": round(torch.cuda.max_memory_allocated() / 2**30, 1),
       "vertices": int(len(mesh.vertices)), "faces": int(len(mesh.faces)), "cleanup": cleaned,
       "watertight": bool(mesh.is_watertight)}
json.dump(rep, open(os.path.join(a.out, "report.json"), "w"), indent=1)
print("REPORT", json.dumps(rep))
