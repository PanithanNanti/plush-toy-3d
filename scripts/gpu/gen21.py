"""Single image -> shape with Hunyuan3D-2.1.  python gen21.py image.png out_dir [--seed N] [--octree 384] [--steps 50]"""
import argparse, json, os, time
import numpy as np, torch
from PIL import Image
from hy3dshape.pipelines import Hunyuan3DDiTFlowMatchingPipeline
from hy3dshape.rembg import BackgroundRemover
ap = argparse.ArgumentParser(); ap.add_argument("image"); ap.add_argument("out")
ap.add_argument("--seed", type=int, default=12345); ap.add_argument("--octree", type=int, default=384); ap.add_argument("--steps", type=int, default=50)
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
img = Image.open(a.image).convert("RGB")
rgba = BackgroundRemover()(img).convert("RGBA")
al = np.array(rgba)[:, :, 3] > 127; ys, xs = np.nonzero(al)
crop = rgba.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
side = int(max(crop.size) * 1.15); sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
sq.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2)); sq = sq.resize((512, 512), Image.LANCZOS)
sq.save(os.path.join(a.out, "input.png"))
pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained("tencent/Hunyuan3D-2.1")
torch.cuda.reset_peak_memory_stats(); t0 = time.time()
mesh = pipe(image=sq, num_inference_steps=a.steps, octree_resolution=a.octree, generator=torch.manual_seed(a.seed))[0]
rep = {"seconds": round(time.time() - t0, 1), "peak_gpu_gb": round(torch.cuda.max_memory_allocated() / 2**30, 1),
       "faces": int(len(mesh.faces)), "watertight": bool(mesh.is_watertight)}
mesh.export(os.path.join(a.out, "shape.glb")); json.dump(rep, open(os.path.join(a.out, "report.json"), "w"))
print("REPORT", json.dumps(rep))
