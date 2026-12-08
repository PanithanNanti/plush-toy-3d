"""Find the parts the web page animates on a toy's web GLB: ears (tip, base, radius) and closed-eye lines (where open,
blinking eyes go). -- <web.glb> <out.json> [check.png]
Coordinates are the GLB's own (glTF: +Y up), the space the viewer works in, so the result goes into the spec as is:
"ears": [...], "eyes_open": [...]. Check the picture before using it: the markers sit on the ear tips and bases
(red, blue) and on the eye centres (green); the green lines show each eye's width.
- ears: the top of the body, cut lower and lower until it splits into two pieces: their highest points are the tips.
  From each tip the surface is walked in rings (like tail_chain.py); the ear ends where the rings widen into the head.
- eyes: the darkest painted spots (eye lines, mouth); of the three biggest, the two farthest apart are the eyes."""
import heapq
import json
import os
import sys

import bpy
import numpy as np

a = sys.argv[sys.argv.index("--") + 1:]
glb, out = a[0], a[1]
check = a[2] if len(a) > 2 else None
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
bpy.ops.import_scene.gltf(filepath=glb)
ob = bpy.data.objects["Toy_web"]
me = ob.data
n = len(me.vertices)
M = np.array(ob.matrix_world)
co = np.empty(n * 3)
me.vertices.foreach_get("co", co)
co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
nv = np.empty(n * 3)
me.vertices.foreach_get("normal", nv)
nv = nv.reshape(-1, 3) @ M[:3, :3].T
G = lambda p: np.stack([p[..., 0], p[..., 2], -p[..., 1]], -1)   # Blender axes -> glTF axes
P, N = G(co), G(nv)

names = [m.name for m in me.materials]
pmat = np.empty(len(me.polygons), np.int32)
me.polygons.foreach_get("material_index", pmat)
plush = np.zeros(n, bool)
start = np.empty(len(me.polygons), np.int32)
me.polygons.foreach_get("loop_start", start)
tot = np.empty(len(me.polygons), np.int32)
me.polygons.foreach_get("loop_total", tot)
lv = np.empty(len(me.loops), np.int32)
me.loops.foreach_get("vertex_index", lv)
pl_idx = names.index("Plush") if "Plush" in names else 0
for s_, t_ in zip(start[pmat == pl_idx], tot[pmat == pl_idx]):
    plush[lv[s_:s_ + t_]] = True

ed = np.empty(len(me.edges) * 2, np.int64)
me.edges.foreach_get("vertices", ed)
ed = ed.reshape(-1, 2)
ed = ed[plush[ed[:, 0]] & plush[ed[:, 1]]]
ln = np.linalg.norm(P[ed[:, 0]] - P[ed[:, 1]], axis=1)
adj = [[] for _ in range(n)]
for (i, j), l in zip(ed.tolist(), ln.tolist()):
    adj[i].append((j, l))
    adj[j].append((i, l))


def comps(mask):
    """Connected pieces of the vertices in mask, biggest first."""
    seen, out_ = np.zeros(n, bool), []
    for s in np.nonzero(mask)[0]:
        if seen[s]:
            continue
        seen[s], stack, c = True, [s], []
        while stack:
            u = stack.pop()
            c.append(u)
            for v, _ in adj[u]:
                if mask[v] and not seen[v]:
                    seen[v] = True
                    stack.append(v)
        out_.append(np.array(c))
    return sorted(out_, key=len, reverse=True)


def dijkstra(src):
    d = np.full(n, np.inf)
    d[src] = 0
    h = [(0.0, src)]
    while h:
        dd, u = heapq.heappop(h)
        if dd > d[u]:
            continue
        for v, l in adj[u]:
            if dd + l < d[v]:
                d[v] = dd + l
                heapq.heappush(h, (dd + l, v))
    return d


H = P[plush, 1].max() - P[plush, 1].min()
top = P[plush, 1].max()

# ---- ears
ears = []
for k in range(1, 60):
    cut = top - H * 0.005 * k
    pcs = [c for c in comps(plush & (P[:, 1] > cut)) if len(c) >= 20]
    if len(pcs) >= 2:
        break
if len(pcs) >= 2:
    for c in pcs[:2]:
        tip = int(c[np.argmax(P[c, 1])])
        d = dijkstra(tip)
        step, rings, rad = 0.012 * H / 1.5, [], []
        for r in range(1, 60):
            sel = np.nonzero((d >= r * step) & (d < (r + 1) * step))[0]
            if len(sel) < 4:
                break
            cen = P[sel].mean(0)
            rr = float(np.median(np.linalg.norm(P[sel] - cen, axis=1)))
            if r > 6 and rr > rad[-1] + 3.0 * np.median(np.diff(rad[2:])) + 0.004:   # the ring opened into the head
                break
            rings.append(cen)
            rad.append(rr)
        base = rings[-1]
        ears.append({"tip": [round(float(x), 4) for x in P[tip]], "base": [round(float(x), 4) for x in base],
                     "radius": round(rad[-1], 4), "rings": len(rings)})

# ---- eyes: dark paint
eyes = []
col = None
if me.color_attributes:
    ca = me.color_attributes[0]
    c4 = np.empty(len(ca.data) * 4, np.float32)
    ca.data.foreach_get("color", c4)
    c4 = c4.reshape(-1, 4)[:, :3]
    if ca.domain == "CORNER":
        col = np.zeros((n, 3))
        col[lv] = c4
    else:
        col = c4
if col is not None and "paint" not in os.environ.get("FACE_RIG_SKIP", ""):
    lum = col @ np.array([0.2126, 0.7152, 0.0722])
    upper = plush & (P[:, 1] > P[plush, 1].min() + 0.45 * H)
    thr = min(0.12, float(np.percentile(lum[upper], 2.5)))
    pcs = [c for c in comps(upper & (lum < thr)) if len(c) >= 8][:3]
    if len(pcs) >= 2:
        best = max(((i, j) for i in range(len(pcs)) for j in range(i + 1, len(pcs))),
                   key=lambda ij: np.linalg.norm(P[pcs[ij[0]]].mean(0) - P[pcs[ij[1]]].mean(0)))
        for c in (pcs[best[0]], pcs[best[1]]):
            pts, cen = P[c], P[c].mean(0)
            nrm = N[c].mean(0)
            nrm /= np.linalg.norm(nrm)
            q = pts - cen
            q -= np.outer(q @ nrm, nrm)
            right = np.linalg.svd(q, full_matrices=False)[2][0]
            up = np.cross(nrm, right)
            if up[1] < 0:
                up, right = -up, -right
            u, v = q @ right, q @ up
            # the line's own shape, so the page can draw it back when the eye closes: a smooth arc (a parabola
            # fitted to every dark point) through 15 points, and the band's thickness measured in 14 slices
            arc = np.polyfit(u, v, 2)
            us = np.linspace(u.min(), u.max(), 15)
            path = [[round(float(x), 4), round(float(np.polyval(arc, x)), 4)] for x in us]
            spread = [float(np.ptp(v[m] - np.polyval(arc, u[m]))) for lo, hi in zip(us[:-1], us[1:])
                      if (m := (u >= lo) & (u <= hi)).sum() >= 2]
            eyes.append({"center": [round(float(x), 4) for x in cen], "normal": [round(float(x), 4) for x in nrm],
                         "right": [round(float(x), 4) for x in right], "line_width": round(float(u.max() - u.min()), 4),
                         "line_height": round(float(v.max() - v.min()), 4), "path": path,
                         "thickness": round(float(np.percentile(spread, 30)), 4), "dark_vertices": len(c)})
        eyes.sort(key=lambda e: e["center"][2])

res = {"ears": ears, "eyes_open": eyes}
json.dump(res, open(out, "w"), indent=1)
print("@@JSON@@" + json.dumps({"ears": len(ears), "eyes": len(eyes), "out": out}))

if check:   # one picture: Workbench with the paint, markers on what was found
    from mathutils import Vector
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light, sc.display.shading.color_type = "STUDIO", "VERTEX"
    sc.render.resolution_x = sc.render.resolution_y = 800
    for k in dir(sc.render):
        if k.startswith("use_stamp"):
            setattr(sc.render, k, False)
    if "Grid" in bpy.data.objects:
        bpy.data.objects["Grid"].hide_render = True
    B = lambda p: Vector((p[0], -p[2], p[1]))   # glTF -> Blender
    mk = []

    def mark(p, rgb, r=0.014):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=B(p))
        o = bpy.context.object
        m = bpy.data.materials.new("m")
        m.diffuse_color = (*rgb, 1)
        o.data.materials.append(m)
        mk.append(o)
    for e in ears:
        mark(e["tip"], (1, 0, 0))
        mark(e["base"], (0, 0.3, 1), 0.018)
    for e in eyes:
        c, r = np.array(e["center"]), np.array(e["right"])
        mark(c, (0, 0.8, 0))
        for f in (-0.5, 0.5):
            mark(c + r * e["line_width"] * f, (0, 0.8, 0), 0.008)
    sc.display.shading.color_type = "MATERIAL"
    for o in mk:
        o.display.show_shadows = False
    ob.data.materials.clear()   # body in plain grey so the markers read
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"
    look = np.mean([e["center"] for e in eyes], 0) if eyes else P[plush].mean(0)
    face = np.mean([e["normal"] for e in eyes], 0) if eyes else np.array([1.0, 0, 0])
    face[1] = 0.25
    face /= np.linalg.norm(face)
    tgt = look + np.array([0, 0.1 * H, 0])
    cam.location = B(tgt + face * 4)
    cam.rotation_euler = (B(tgt) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = 0.75 * H
    sc.render.filepath = check
    bpy.ops.render.render(write_still=True)
