"""Find a toy's tail as a chain of points (tip -> root) by walking the surface: -- <out.json> [step] [max_len]
The tail tip is the surface point farthest (along the mesh) from the middle of the body; from the tip, vertices are
grouped by surface distance into rings; each ring gives a chain point (centre) and a radius. The chain stops where
the rings suddenly widen (the tail meets the body). Coordinates: mesh-local, Blender axes."""
import heapq, json, os, sys
import bpy, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import common as C  # noqa: E402
a = C.args(); out = a[0]; step = float(a[1]) if len(a) > 1 else 0.035; max_len = float(a[2]) if len(a) > 2 else 1.6
ob = C.toy(); me = ob.data
body_idx = [i for i, p in enumerate(me.polygons)]
mats = [m.name if m else "" for m in me.materials]
keep = np.zeros(len(me.vertices), bool)
for p in me.polygons:  # body surface only (no eyes, lines or whiskers)
    if mats and mats[p.material_index] not in ("Plush", ""):
        continue
    keep[list(p.vertices)] = True
n = len(me.vertices); co = np.empty(n * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
ed = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", ed); ed = ed.reshape(-1, 2)
ed = ed[keep[ed[:, 0]] & keep[ed[:, 1]]]
ln = np.linalg.norm(co[ed[:, 0]] - co[ed[:, 1]], axis=1)
adj = [[] for _ in range(n)]
for (i, j), l in zip(ed.tolist(), ln.tolist()):
    adj[i].append((j, l)); adj[j].append((i, l))
def dijkstra(src):
    d = np.full(n, np.inf); d[src] = 0; h = [(0.0, src)]
    while h:
        dd, u = heapq.heappop(h)
        if dd > d[u]: continue
        for v, l in adj[u]:
            nd = dd + l
            if nd < d[v]: d[v] = nd; heapq.heappush(h, (nd, v))
    return d
kv = np.nonzero(keep)[0]
mid = (co[kv].min(0) + co[kv].max(0)) / 2; mid[2] = co[kv][:, 2].min() + 0.35 * (co[kv][:, 2].max() - co[kv][:, 2].min())
start = kv[np.argmin(np.linalg.norm(co[kv] - mid, axis=1))]
d0 = dijkstra(start); d0[~np.isfinite(d0)] = -1
tip = int(np.argmax(d0)); dt = dijkstra(tip)
pts, rad = [], []
for k in range(int(max_len / step)):
    sel = np.nonzero((dt >= k * step) & (dt < (k + 1) * step))[0]
    if len(sel) < 3: break
    c = co[sel].mean(0); r = float(np.median(np.linalg.norm(co[sel] - c, axis=1)))
    if k > 4 and r > 1.8 * np.median(rad[2:]):  # the ring opened up: we reached the body
        break
    pts.append(c.tolist()); rad.append(r)
res = {"tip_vertex": tip, "points": [[round(x, 4) for x in p] for p in pts], "radius": [round(r, 4) for r in rad],
       "length": round(len(pts) * step, 3), "object_rotation_z_deg": round(float(np.degrees(ob.rotation_euler.z)), 2)}
json.dump(res, open(out, "w"))
print("@@JSON@@" + json.dumps({k: res[k] for k in ("tip_vertex", "length", "object_rotation_z_deg")} | {"n": len(pts), "tip": res["points"][0], "end": res["points"][-1], "r": res["radius"][:3] + res["radius"][-3:]}))
