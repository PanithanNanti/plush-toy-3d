#!/usr/bin/env python3
"""plush-toy-3d command line. Plain Python 3.9+, no packages needed (Pillow optional, for clip labels).

  python3 toy.py build  specs/shark.json              # model + studio -> toys/shark/toy.blend
  python3 toy.py still  specs/shark.json --variant plush|jelly|chrome|wire [--angle 0] [--quick]
  python3 toy.py story  specs/shark.json [--quick]    # all clip segments + the finished MP4
  python3 toy.py clip   specs/shark.json              # re-assemble the MP4 from rendered segments
  python3 toy.py web    specs/shark.json              # GLB + one-file interactive web page
  python3 toy.py match   specs/cat.json --ref cat.png [--angle 40 --span 60]   # find the picture's camera, score the outline
  python3 toy.py compare specs/cat.json --ref cat.png [--matched | --angle 15] [--variant clay]   # reference vs render sheet

Outputs go to ./toys/<spec name>/ in the current folder (override with --work DIR).
--quick renders small and fast (360x640, few samples) to check a change before the real render.
"""
import argparse
import glob
import json
import os
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
BL = HERE / "blender"
FPS = 24

# The story clip: name, variant, kind, first..last frame of the shared orbit, caption, agent role.
# Frames overlap so each cross-fade blends two renders of the same instant.
STORY = [
    ("shape", "wire", "swim", -48, 11, "ขึ้นรูปจากโค้ด", "Shape"),
    ("plush", "plush", "swim", 0, 107, "ผิวผ้านุ่ม", "Skin"),
    ("jelly", "jelly", "swim", 84, 191, "เปลี่ยนเป็นวุ้นใส", "Skin"),
    ("squish", "jelly", "squish", 0, 83, "ใส่ฟิสิกส์ เด้งดึ๋ง", "Physics"),
]
FADES = [0.5, 1.0, 0.5]  # seconds between consecutive segments
ROLE_COLORS = {"Shape": "#7C5CFF", "Skin": "#1BA7F0", "Physics": "#FF8A1F", "Motion": "#F04E8C", "Audit": "#E5484D"}


def find_blender():
    cands = [os.environ.get("BLENDER_EXE"), shutil.which("blender"),
             "/Applications/Blender.app/Contents/MacOS/Blender"]
    cands += sorted(glob.glob(r"C:\Program Files\Blender Foundation\Blender*\blender.exe"), reverse=True)
    for c in cands:
        if c and os.path.exists(c):
            return c
    sys.exit("Blender not found. Install Blender 5.2+ (blender.org) or set BLENDER_EXE.")


def blender(script, *args, blend=None):
    cmd = [find_blender(), "-b"] + ([str(blend)] if blend else []) + [
        "--factory-startup", "--python-exit-code", "1", "-P", str(BL / script), "--", *map(str, args)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    report = [ln.split("@@JSON@@", 1)[1] for ln in p.stdout.splitlines() if "@@JSON@@" in ln]
    if p.returncode != 0:
        tail = "\n".join((p.stdout + p.stderr).splitlines()[-25:])
        sys.exit(f"Blender failed in {script}:\n{tail}")
    for r in report:
        print(r)
    return json.loads(report[-1]) if report else {}


def paths(a):
    spec = pathlib.Path(a.spec).resolve()
    work = pathlib.Path(a.work).resolve() if a.work else pathlib.Path.cwd() / "toys" / spec.stem
    work.mkdir(parents=True, exist_ok=True)
    return spec, work, work / "toy.blend"


def quality(a, portrait=False):
    if a.quick:
        return ("360x640" if portrait else "540x675"), 16, 16
    return ("720x1280" if portrait else "1080x1350"), 64, 96  # plush samples, jelly samples


def cmd_build(a):
    spec, work, blend = paths(a)
    blender("build.py", spec, blend)


def cmd_still(a):
    spec, work, blend = paths(a)
    if not blend.exists():
        cmd_build(a)
    res, sp, sj = quality(a)
    if a.matched:
        res = matched(a, work, 675 if a.quick else 1350)
    samples = 384 if not a.quick else 32
    out = work / f"{a.variant}{'_quick' if a.quick else ''}.png"
    blender("render.py", out, a.variant, res, samples, a.angle, a.engine, blend=blend)


def seg_dir(work, name, quick):
    return work / ("frames_quick" if quick else "frames") / name


def cmd_story(a):
    spec, work, blend = paths(a)
    if not blend.exists():
        cmd_build(a)
    res, sp, sj = quality(a, portrait=True)
    total = STORY[2][4] + 1
    for name, variant, kind, f0, f1, _, _ in STORY:
        d = seg_dir(work, name, a.quick)
        n = f1 - f0 + 1
        if len(glob.glob(str(d / "*.png"))) >= n:
            print(f"{name}: {n} frames already rendered, skipping")
            continue
        samples = {"wire": 16, "plush": sp, "jelly": sj}[variant]
        print(f"{name}: rendering {n} frames ({variant}, {res}, {samples} samples) ...", flush=True)
        if kind == "swim":
            blender("motion.py", d, variant, f0, f1, total, res, samples, "cycles", blend=blend)
        else:
            blender("physics.py", d, variant, n, res, samples, "cycles", 22, blend=blend)
    cmd_clip(a)


def labels(work, spec_name, quick):
    """Per-segment overlay PNGs (agent role tag + Thai caption + material switch). Needs Pillow."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("Pillow not installed: the clip is made without labels (pip install pillow to add them)")
        return []
    W, H = (360, 640) if quick else (720, 1280)
    k = W / 720
    fonts = ["/System/Library/Fonts/Supplemental/SukhumvitSet.ttc", "/System/Library/Fonts/ThonburiUI.ttc",
             "C:/Windows/Fonts/LeelawUI.ttf", "/usr/share/fonts/truetype/noto/NotoSansThai-Bold.ttf"]
    fpath = next((f for f in fonts if os.path.exists(f)), None)

    def font(size, bold=True):
        if not fpath:
            return ImageFont.load_default()
        try:
            return ImageFont.truetype(fpath, int(size * k), index=(5 if bold and fpath.endswith("SukhumvitSet.ttc") else 0))
        except OSError:
            return ImageFont.truetype(fpath, int(size * k))

    out = []
    for i, (name, variant, kind, f0, f1, caption, role) in enumerate(STORY):
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        title = f"{spec_name} | Plush / Jelly"
        f = font(26)
        tw = d.textlength(title, font=f)
        d.rounded_rectangle(((W - tw) / 2 - 22 * k, 60 * k, (W + tw) / 2 + 22 * k, 112 * k), 26 * k,
                            fill=(255, 255, 255, 230))
        d.text(((W - tw) / 2, 68 * k), title, font=f, fill=(40, 40, 50, 255))
        # agent tag with a cursor, like a multiplayer design tool
        col = ROLE_COLORS[role]
        rgb = tuple(int(col[j:j + 2], 16) for j in (1, 3, 5))
        tx, ty = 70 * k, 190 * k
        d.polygon([(tx, ty), (tx, ty + 34 * k), (tx + 10 * k, ty + 25 * k), (tx + 24 * k, ty + 26 * k)], fill=rgb,
                  outline=(255, 255, 255))
        f2 = font(24)
        tag = f"{role} agent"
        d.rounded_rectangle((tx + 26 * k, ty + 26 * k, tx + 46 * k + d.textlength(tag, font=f2), ty + 66 * k), 10 * k,
                            fill=rgb)
        d.text((tx + 36 * k, ty + 28 * k), tag, font=f2, fill=(255, 255, 255))
        # step caption
        f3 = font(44)
        cap = f"{i + 1}. {caption}"
        cw = d.textlength(cap, font=f3)
        d.text(((W - cw) / 2, 900 * k), cap, font=f3, fill=(32, 32, 60, 255))
        if variant in ("plush", "jelly"):  # material switch
            bw, bh, x0, y0 = 400 * k, 84 * k, (W - 400 * k) / 2, 1030 * k
            d.rounded_rectangle((x0, y0, x0 + bw, y0 + bh), 22 * k, fill=(255, 255, 255, 235),
                                outline=(225, 225, 230, 255), width=2)
            for j, opt in enumerate(("Plush", "Jelly")):
                bx = x0 + 8 * k + j * (bw - 16 * k) / 2
                box = (bx, y0 + 8 * k, bx + (bw - 16 * k) / 2 - 4 * k, y0 + bh - 8 * k)
                on = opt.lower() == variant
                d.rounded_rectangle(box, 16 * k, fill=(233, 84, 124, 255) if on else (244, 244, 247, 255))
                f4 = font(30)
                ow = d.textlength(opt, font=f4)
                d.text(((box[0] + box[2] - ow) / 2, box[1] + 10 * k), opt, font=f4,
                       fill=(255, 255, 255) if on else (70, 70, 80))
        p = work / f"label_{name}{'_quick' if quick else ''}.png"
        img.save(p)
        out.append(p)
    return out


def cmd_clip(a):
    spec, work, blend = paths(a)
    name = json.load(open(spec, encoding="utf-8")).get("name", spec.stem)
    ins, lens = [], []
    for seg in STORY:
        d = seg_dir(work, seg[0], a.quick)
        n = len(glob.glob(str(d / "*.png")))
        if n == 0:
            sys.exit(f"segment {seg[0]} has no frames yet: run `toy.py story` first")
        ins += ["-framerate", str(FPS), "-i", str(d / "%04d.png")]
        lens.append(n / FPS)
    labs = labels(work, name, a.quick)
    for p in labs:
        ins += ["-i", str(p)]
    # chain cross-fades; offset = when the next segment starts
    starts, t, chain, prev = [0.0], 0.0, [], "0:v"
    for i, fade in enumerate(FADES):
        t = t + lens[i] - fade
        starts.append(t)
        tag = f"x{i}"
        chain.append(f"[{prev}][{i + 1}:v]xfade=transition=fade:duration={fade}:offset={t:.3f}[{tag}]")
        prev = tag
    last = prev
    if labs:
        chain.append(f"[{last}]format=rgba[b0]")
        last = "b0"
        for i in range(len(STORY)):
            lo = 0 if i == 0 else starts[i] + FADES[i - 1] / 2
            hi = starts[i + 1] + FADES[i] / 2 if i + 1 < len(STORY) else 999
            chain.append(f"[{last}][{len(STORY) + i}:v]overlay=enable='between(t,{lo:.3f},{hi:.3f})'[b{i + 1}]")
            last = f"b{i + 1}"
    chain.append(f"[{last}]format=yuv420p[out]")
    out = work / f"{spec.stem}_story{'_quick' if a.quick else ''}.mp4"
    cmd = ["ffmpeg", "-loglevel", "error", "-y", *ins, "-filter_complex", ";".join(chain), "-map", "[out]",
           "-c:v", "libx264", "-crf", "17", "-preset", "slow", "-movflags", "+faststart", str(out)]
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found (macOS: brew install ffmpeg)")
    subprocess.run(cmd, check=True)
    print(json.dumps({"clip": str(out), "seconds": round(starts[-1] + lens[-1], 2), "bytes": out.stat().st_size}))


def cmd_match(a):
    """Find the camera of the reference picture and score how well the toy's outline overlaps it."""
    spec, work, blend = paths(a)
    if not blend.exists():
        cmd_build(a)
    if not a.ref:
        sys.exit("match needs --ref <reference image>")
    return blender("match.py", pathlib.Path(a.ref).resolve(), work, a.angle, a.span, blend=blend)


def matched(a, work, long_side):
    """Use the matched camera for the renders that follow; returns a resolution with the picture's aspect."""
    mj = work / "match.json"
    if not mj.exists() or (a.ref and json.load(open(mj))["ref"] != str(pathlib.Path(a.ref).resolve())):
        cmd_match(a)
    os.environ["TOY_CAM"] = str(mj)
    w, h = json.load(open(mj))["ref_size"]
    f = long_side / max(w, h)
    return f"{round(w * f)}x{round(h * f)}"


def cmd_compare(a):
    """Reference vs render, whole toy and face close-up, in one sheet to look at (needs Pillow)."""
    from PIL import Image, ImageDraw
    spec, work, blend = paths(a)
    if not blend.exists():
        cmd_build(a)
    if not a.ref:
        sys.exit("compare needs --ref <reference image>")
    sp = json.load(open(spec, encoding="utf-8"))
    face = sp.get("face_center") or next((b["center"] for b in sp.get("blobs", []) if b["name"].lower() == "head"), None)
    res, samples = ("600x600", 24) if a.quick else ("900x900", 96)
    full, close = work / "cmp_full.png", work / "cmp_face.png"
    if a.matched:
        res_full = matched(a, work, 600 if a.quick else 900)
    else:
        res_full = res
    blender("render.py", full, a.variant, res_full, samples, a.angle, "cycles", blend=blend)
    if face:
        blender("render.py", close, a.variant, res, samples, a.angle, "cycles", *face, a.face_dist, blend=blend)
    ref = Image.open(a.ref).convert("RGB")
    H = 600
    def fit(im, h=H):
        return im.resize((round(im.width * h / im.height), h))
    rows = [[fit(ref), fit(Image.open(full).convert("RGB"))]]
    if face:
        top = ref.crop((0, 0, ref.width, round(ref.height * a.ref_head)))   # the head part of the reference
        rows.append([fit(top), fit(Image.open(close).convert("RGB"))])
    if a.matched:   # the outline on the picture, and where the two silhouettes differ
        rows.append([fit(Image.open(work / "match_overlay.png").convert("RGB")), fit(Image.open(work / "match_diff.png").convert("RGB"))])
    W = max(sum(i.width for i in r) for r in rows) + 30
    sheet = Image.new("RGB", (W, H * len(rows) + 10 * (len(rows) + 1)), (255, 255, 255))
    y = 10
    for r in rows:
        x = 10
        for im in r:
            sheet.paste(im, (x, y))
            x += im.width + 10
        y += H + 10
    d = ImageDraw.Draw(sheet)
    d.text((14, 14), "reference", fill=(200, 0, 0))
    d.text((24 + rows[0][0].width, 14), "render", fill=(200, 0, 0))
    out = work / f"compare{'_quick' if a.quick else ''}.png"
    sheet.save(out)
    rep = {"compare": str(out)}
    if a.matched:
        mj = json.load(open(work / "match.json"))
        rep.update({k: mj[k] for k in ("angle", "height", "iou", "picture_only_pct", "toy_only_pct")})
    print(json.dumps(rep))


def cmd_web(a):
    spec, work, blend = paths(a)
    if not blend.exists():
        cmd_build(a)
    glb = work / f"{spec.stem}.glb"
    sp = json.load(open(spec, encoding="utf-8"))
    if sp.get("eyes_open"):   # the page draws open eyes: take the closed-eye lines off the surface it gets
        os.environ["TOY_ERASE_LINES"] = json.dumps(sp["eyes_open"])
    blender("export_web.py", glb, blend=blend)
    os.environ.pop("TOY_ERASE_LINES", None)
    page = work / f"{spec.stem}.html"
    tpl = (HERE.parent / "assets" / "viewer.html").read_text(encoding="utf-8")
    sp = json.load(open(spec, encoding="utf-8"))
    import base64
    data = base64.b64encode(glb.read_bytes()).decode()
    page.write_text(tpl.replace("__GLB_BASE64__", data).replace("__SPEC_JSON__", json.dumps(sp, ensure_ascii=False)),
                    encoding="utf-8")
    print(json.dumps({"glb": str(glb), "page": str(page), "glb_bytes": glb.stat().st_size}))


def cmd_rig(a):
    """Find ears and closed-eye lines on the web GLB for the page's ear physics and blinking eyes.
    Writes rig.json and rig_check.png; add the result to the spec only after looking at the picture."""
    spec, work, blend = paths(a)
    if not blend.exists():
        cmd_build(a)
    glb = work / f"{spec.stem}.glb"
    blender("export_web.py", glb, blend=blend)
    out, check = work / "rig.json", work / "rig_check.png"
    blender("face_rig.py", glb, out, check)
    found = json.load(open(out))
    if a.write:
        sp = json.load(open(spec, encoding="utf-8"))
        sp["ears"] = [{k: e[k] for k in ("tip", "base", "radius")} for e in found["ears"]]
        sp["eyes_open"] = [{k: e[k] for k in ("center", "normal", "right", "line_width", "line_height", "path", "thickness")} for e in found["eyes_open"]]
        for k in ("ears", "eyes_open"):
            if not sp[k]:
                del sp[k]
        spec.write_text(json.dumps(sp, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ears": len(found["ears"]), "eyes_open": len(found["eyes_open"]), "rig": str(out),
                      "check": str(check), "written_to_spec": bool(a.write)}))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["build", "still", "story", "clip", "web", "compare", "match", "rig"])
    p.add_argument("spec")
    p.add_argument("--variant", default="plush", choices=["plush", "jelly", "clay", "chrome", "wire"])
    p.add_argument("--angle", type=float, default=0.0, help="orbit the camera (degrees, + = toward the face)")
    p.add_argument("--engine", choices=["cycles", "eevee"], default="cycles", help="still: eevee renders in seconds, for review rounds")
    p.add_argument("--quick", action="store_true", help="small fast preview render")
    p.add_argument("--work", help="output folder (default: ./toys/<spec name>)")
    p.add_argument("--ref", help="compare, match: the reference picture (plain background or transparent)")
    p.add_argument("--span", type=float, default=180.0, help="match: search this many degrees either side of --angle")
    p.add_argument("--matched", action="store_true", help="compare, still: render from the camera match found (runs match first if needed)")
    p.add_argument("--ref-head", type=float, default=0.55, help="compare: top share of the reference that is the head")
    p.add_argument("--face-dist", type=float, default=0.42, help="compare: close-up distance (fraction of normal)")
    p.add_argument("--write", action="store_true", help="rig: put the ears and eyes found into the spec")
    a = p.parse_args()
    {"build": cmd_build, "still": cmd_still, "story": cmd_story, "clip": cmd_clip, "web": cmd_web,
     "compare": cmd_compare, "match": cmd_match, "rig": cmd_rig}[a.command](a)


if __name__ == "__main__":
    main()
