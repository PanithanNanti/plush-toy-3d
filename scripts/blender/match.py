"""Camera match.  -- <reference image> <out dir> <centre angle> <span>

Finds the orbit angle and camera height where the toy's silhouette overlaps the reference picture's best, then fits
distance and framing to the picture. Writes match.json (the camera, and the overlap as numbers), match_overlay.png
(the toy's outline on the picture) and match_diff.png (grey both, red picture only, blue toy only).
The picture needs a plain background or transparency. One Blender launch, about 60 small silhouette renders.
"""
import json
import math
import os
import sys
import tempfile
import time

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import common as C  # noqa: E402

ref_path, outdir, centre, span = C.args()[:4]
centre, span = float(centre), float(span)
T0 = time.time()


def load(path):
    im = bpy.data.images.load(path)
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(h, w, 4)[::-1]          # top row first


def save(rgb, path):
    h, w = rgb.shape[:2]
    im = bpy.data.images.new("match_out", w, h, alpha=False)
    px = np.ones((h, w, 4), np.float32)
    px[..., :3] = rgb[::-1]
    im.pixels.foreach_set(px.ravel())
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()
    bpy.data.images.remove(im)


def shrink(a, long_side):
    h, w = a.shape[:2]
    f = long_side / max(w, h)
    H, W = max(1, round(h * f)), max(1, round(w * f))
    return a[np.linspace(0, h - 1, H).astype(int)][:, np.linspace(0, w - 1, W).astype(int)]


def picture_mask(a, tol=0.055):
    """The subject: the alpha channel when the picture has one, else everything the plain background does not reach."""
    if a[..., 3].min() < 0.5:
        return a[..., 3] > 0.5
    rgb = a[..., :3]
    bg = np.median(np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]]), axis=0)
    near = np.abs(rgb - bg).max(axis=2) <= tol
    out = np.zeros(near.shape, bool)
    out[0], out[-1], out[:, 0], out[:, -1] = near[0], near[-1], near[:, 0], near[:, -1]
    while True:                               # flood the background in from the border
        g = out.copy()
        g[1:] |= out[:-1]
        g[:-1] |= out[1:]
        g[:, 1:] |= out[:, :-1]
        g[:, :-1] |= out[:, 1:]
        g &= near
        if g.sum() == out.sum():
            return ~out
        out = g


def norm(m, S=256, area=13000.0):
    """Same area, centroid in the middle: takes camera distance and framing out of the comparison."""
    ys, xs = np.nonzero(m)
    if len(xs) < 30:
        return np.zeros((S, S), bool)
    f = math.sqrt(area / len(xs))
    gy, gx = np.mgrid[0:S, 0:S]
    sx = np.rint((gx - S / 2) / f + xs.mean()).astype(int)
    sy = np.rint((gy - S / 2) / f + ys.mean()).astype(int)
    ok = (sx >= 0) & (sx < m.shape[1]) & (sy >= 0) & (sy < m.shape[0])
    out = np.zeros((S, S), bool)
    out[ok] = m[sy[ok], sx[ok]]
    return out


def iou(a, b):
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else 0.0


pic = load(ref_path)
PH, PW = pic.shape[:2]
ref = picture_mask(shrink(pic, 512))
cover = ref.mean()
if not 0.03 < cover < 0.9:
    sys.exit(f"match: could not separate the subject from the background (subject covers {cover:.0%} of the picture). "
             "Use a picture with a plain background or a transparent PNG.")
REFN = norm(ref)

sc = bpy.context.scene
r = sc.render
for ob in sc.objects:                         # the studio backdrop would fill the frame
    if ob.type == "MESH" and ob.name != "Toy":
        ob.hide_render = True
for md in C.toy().modifiers:                  # an outline needs no subdivision; it costs seconds per render
    if md.type == "SUBSURF":
        md.show_render = False
r.engine = "BLENDER_WORKBENCH"
r.film_transparent = True
r.image_settings.file_format, r.image_settings.color_mode = "PNG", "RGBA"
sc.display.shading.light, sc.display.shading.color_type, sc.display.render_aa = "FLAT", "SINGLE", "OFF"
for k in dir(r):
    if k.startswith("use_stamp"):
        setattr(r, k, False)
tmp = os.path.join(tempfile.mkdtemp(), "sil.png")
cam = sc.camera.data
EV = [0]


def sil(angle, height, dist=1.0, shift=(0.0, 0.0), long_side=384):
    f = long_side / max(PW, PH)
    r.resolution_x, r.resolution_y, r.resolution_percentage = max(8, round(PW * f)), max(8, round(PH * f)), 100
    C.place_camera(angle, dist=dist, height=height)
    cam.sensor_fit, cam.shift_x, cam.shift_y = "AUTO", shift[0], shift[1]
    r.filepath = tmp
    bpy.ops.render.render(write_still=True)
    EV[0] += 1
    return load(tmp)[..., 3] > 0.5


best = [-1.0, centre, 0.0]


def sweep(angles, heights, dist=1.0):
    for h in heights:
        for a in angles:
            v = iou(norm(sil(a, h, dist)), REFN)
            if v > best[0]:
                best[:] = [v, a, h]


step = max(5.0, span / 12)
n = int(span // step)
sweep([centre + i * step for i in range(-n, n + 1) if -180 <= i * step < 180], [0.0])
sweep([best[1] + d for d in (-9, -6, -3, 3, 6, 9)], [best[2]])
sweep([best[1]], [x / 5 for x in range(-3, 8)])
sweep([best[1]], [best[2] + d for d in (-0.15, -0.1, -0.05, 0.05, 0.1, 0.15)])
sweep([best[1] + d for d in (-4, -3, -2, -1, 1, 2, 3, 4)], [best[2]])
norm_iou, angle, height = best

ys, xs = np.nonzero(ref)
ra, rcx, rcy = ref.mean(), xs.mean() / ref.shape[1], ys.mean() / ref.shape[0]
dist, shift, long_px = 1.0, [0.0, 0.0], max(PW, PH)


def frame():                                  # same size and place in the frame as in the picture
    global dist
    for _ in range(5):
        m = sil(angle, height, dist, shift)
        ys, xs = np.nonzero(m)
        if not len(xs):
            break
        dist *= math.sqrt(m.mean() / ra)
        shift[0] += (xs.mean() / m.shape[1] - rcx) * PW / long_px
        shift[1] -= (ys.mean() / m.shape[0] - rcy) * PH / long_px


frame()
best[0] = -1.0                                # distance changes the perspective: settle angle and height again at it
sweep([angle + d for d in (-2, -1, 0, 1, 2)], [height], dist)
sweep([best[1]], [best[2] + d for d in (-0.1, -0.05, 0.05, 0.1)], dist)
norm_iou, angle, height = best
frame()

m = sil(angle, height, dist, shift, 512)[:ref.shape[0], :ref.shape[1]]
ref = ref[:m.shape[0], :m.shape[1]]
both, only_ref, only_toy = m & ref, ref & ~m, m & ~ref
diff = np.ones(m.shape + (3,), np.float32)
diff[both], diff[only_ref], diff[only_toy] = (0.6, 0.6, 0.6), (0.88, 0.24, 0.24), (0.2, 0.43, 0.9)
os.makedirs(outdir, exist_ok=True)
save(diff, os.path.join(outdir, "match_diff.png"))

big = shrink(pic, min(1024, long_px))[..., :3].copy()
M = sil(angle, height, dist, shift, max(big.shape[:2]))[:big.shape[0], :big.shape[1]]
big = big[:M.shape[0], :M.shape[1]]
inner = M.copy()
inner[1:] &= M[:-1]
inner[:-1] &= M[1:]
inner[:, 1:] &= M[:, :-1]
inner[:, :-1] &= M[:, 1:]
edge = M & ~inner
for _ in range(2):                            # 2 px wider, so the line survives a downscale
    e = edge.copy()
    e[1:] |= edge[:-1]
    e[:-1] |= edge[1:]
    e[:, 1:] |= edge[:, :-1]
    e[:, :-1] |= edge[:, 1:]
    edge = e
big[edge] = (1.0, 0.1, 0.85)
save(big, os.path.join(outdir, "match_overlay.png"))

out = {"angle": round(angle, 2), "height": round(height, 3), "dist": round(dist, 4), "shift": [round(v, 4) for v in shift],
       "iou": round(iou(m, ref), 4), "norm_iou": round(norm_iou, 4),
       "picture_only_pct": round(100 * only_ref.sum() / ref.sum(), 1), "toy_only_pct": round(100 * only_toy.sum() / ref.sum(), 1),
       "ref": os.path.abspath(ref_path), "ref_size": [PW, PH], "renders": EV[0], "seconds": round(time.time() - T0, 1),
       "overlay": os.path.join(outdir, "match_overlay.png"), "diff": os.path.join(outdir, "match_diff.png")}
json.dump(out, open(os.path.join(outdir, "match.json"), "w"), indent=1)
print("@@JSON@@" + json.dumps(out))
