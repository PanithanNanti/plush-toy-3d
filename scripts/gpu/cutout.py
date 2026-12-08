import sys, numpy as np
from PIL import Image
from hy3dshape.rembg import BackgroundRemover
img = Image.open(sys.argv[1]).convert("RGB"); rgba = BackgroundRemover()(img).convert("RGBA")
al = np.array(rgba)[:, :, 3] > 127; ys, xs = np.nonzero(al)
crop = rgba.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
side = int(max(crop.size) * 1.15); sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
sq.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2)); sq.resize((1024, 1024), Image.LANCZOS).save(sys.argv[2]); print("CUT ok")
