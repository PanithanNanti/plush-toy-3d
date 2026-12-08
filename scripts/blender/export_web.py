"""Export a light GLB for the web viewer.  -- <out.glb> [target_tris]
- Toy: decimated copy; vertex colour COLOR_0 = (belly mask, blush mask, 0) so the page can recolour it
  for Plush or Jelly at runtime. Material names (Plush, Eye, Line, SideLine) tell the page what is what.
- Grid: an edges-only even grid (voxel remesh) exported as glTF LINES, for the Wire view.
"""
import json
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import common as C  # noqa: E402

a = C.args()
out, target = a[0], int(a[1]) if len(a) > 1 else 90000
sc = bpy.context.scene
src = C.toy()
inf = C.info()

ob = src.copy()
ob.data = src.data.copy()
ob.name = "Toy_web"
sc.collection.objects.link(ob)
for m in list(ob.modifiers):
    ob.modifiers.remove(m)
me = ob.data

# masks at full resolution (the same rules as the render shader)
n = len(me.vertices)
bd = np.empty(n, np.float32)
me.attributes["belly_d"].data.foreach_get("value", bd)
bl = np.empty(n, np.float32)
me.attributes["blush_d"].data.foreach_get("value", bl)
nz = np.empty(n * 3, np.float32)
me.vertices.foreach_get("normal", nz)
nz = nz.reshape(n, 3)[:, 2]


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


belly = smooth(0.006, -0.006, bd) * smooth(0.42, 0.30, nz)  # a little wider: fewer vertices on the web
blush = smooth(0.06, 0.03, bl) * 0.85
if "paint" in me.color_attributes:   # painted toy: ship the final colours (blush mixed in), linear RGB
    pc = np.empty(n * 4, np.float32)
    me.color_attributes["paint"].data.foreach_get("color", pc)
    pc = pc.reshape(n, 4)[:, :3]
    spec_blush = np.array(json.loads(sc["toy_blush"]))
    pc = pc * (1 - blush[:, None]) + spec_blush * blush[:, None]
    me.color_attributes.remove(me.color_attributes["paint"])
    rgba = np.hstack([pc, np.ones((n, 1))]).astype(np.float32).ravel()
else:                                # two-tone toy: masks, the page picks the palette
    rgba = np.stack([belly, blush, np.zeros(n), np.ones(n)], 1).astype(np.float32).ravel()
col = me.color_attributes.new("Mask", "FLOAT_COLOR", "POINT")
col.data.foreach_set("color", rgba)
me.color_attributes.active_color = col
me.color_attributes.render_color_index = me.color_attributes.find("Mask")  # the exporter follows this one
for name in ("belly_d", "blush_d"):
    me.attributes.remove(me.attributes[name])

tris = sum(len(p.vertices) - 2 for p in me.polygons)
dec = ob.modifiers.new("Dec", "DECIMATE")
dec.ratio = min(1.0, target / max(1, tris))
with bpy.context.temp_override(object=ob, active_object=ob):
    bpy.ops.object.modifier_apply(modifier="Dec")
ERASE = json.loads(os.environ.get("TOY_ERASE_LINES") or "[]")
erased = []
if ERASE:   # closed-eye lines under the page's open eyes: smooth the groove away and paint the fur over it
    me = ob.data
    nn = len(me.vertices)
    M = np.array(ob.matrix_world)
    lco = np.empty(nn * 3)
    me.vertices.foreach_get("co", lco)
    lco = lco.reshape(-1, 3)
    w3 = lco @ M[:3, :3].T + M[:3, 3]
    P = np.stack([w3[:, 0], w3[:, 2], -w3[:, 1]], 1)                    # glTF axes, as the spec has them
    ca = me.color_attributes["Mask"]
    cc = np.empty(nn * 4, np.float32)
    ca.data.foreach_get("color", cc)
    cc = cc.reshape(nn, 4)
    body_v = np.zeros(nn, bool)   # body only (slot 0): never the whiskers or eyes that share this mesh
    for poly in me.polygons:
        if poly.material_index == 0:
            body_v[list(poly.vertices)] = True
    edges = np.empty(len(me.edges) * 2, np.int64)
    me.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    edges = edges[body_v[edges[:, 0]] & body_v[edges[:, 1]]]
    for E in ERASE:
        c, n, r = (np.array(E[k], float) for k in ("center", "normal", "right"))
        n /= np.linalg.norm(n)
        r -= n * (r @ n)
        r /= np.linalg.norm(r)
        u = np.cross(n, r)
        q = P - c
        x, y, z = q @ r, q @ u, q @ n
        a_ = 0.5 * E["line_width"] * 1.8 + 0.02                      # the line with a margin: the carved groove runs ~50 % past the paint
        b_ = 0.5 * E["line_height"] * 1.2 + 0.016
        e = np.sqrt((x / a_) ** 2 + (y / b_) ** 2)
        near = body_v & (np.abs(z) < 0.08)                            # this side of the head only
        inner, ring = near & (e < 1), near & (e >= 1) & (e < 1.8)
        # surface: the AI sculpted a whole closed eyelid here (a ridge and a crease, several cm wide). Cut that
        # patch out and fill it with the smoothest surface that meets the skin around it (biharmonic: position
        # and slope match at the edge), so the head keeps its own curve and the lid is gone
        ag, bg = a_, max(2.2 * b_, 0.075)
        eg = np.sqrt((x / ag) ** 2 + (y / bg) ** 2)
        I = np.nonzero(body_v & (np.abs(z) < 0.1) & (eg < 1))[0]
        nb = [[] for _ in range(nn)]
        for i, j in edges.tolist():
            nb[i].append(j)
            nb[j].append(i)
        inI = np.zeros(nn, bool)
        inI[I] = True
        R = sorted(set(I.tolist()) | {j for i in I for j in nb[i]})          # Laplacian rows that touch the patch
        Cc = sorted(set(R) | {j for i in R for j in nb[i]})
        col = {v: k for k, v in enumerate(Cc)}
        Lm = np.zeros((len(R), len(Cc)))
        for k, i in enumerate(R):
            Lm[k, col[i]] = -1.0
            for j in nb[i]:
                Lm[k, col[j]] += 1.0 / len(nb[i])
        ci = np.array([col[i] for i in I])
        fixed = np.array([v for v in Cc if not inI[v]])
        cf = np.array([col[v] for v in fixed])
        P0 = P.copy()
        # 1. colour first, on the skin as it is: the line's vertices take the fur around them; the nearest ring
        #    vertices count by far the most (1/d^4), so where the line crosses from white to orange fur each
        #    side keeps its own colour instead of a pale mix
        rp, rc = P0[ring], cc[ring, :3]
        wt = 1 / (((P0[inner][:, None, :] - rp[None, :, :]) ** 2).sum(-1) + 1e-8) ** 2
        fur = (rc[None, :, :] * wt[:, :, None]).sum(1) / wt.sum(1)[:, None]
        k = smooth(1.0, 0.8, e[inner])[:, None]
        cc[inner, :3] = cc[inner, :3] * (1 - k) + fur * k
        # 2. shape: the smoothest surface through the skin around the patch; vertices also spread out evenly
        P[I] = np.linalg.lstsq(Lm[:, ci], -Lm[:, cf] @ P[fixed], rcond=None)[0]
        moved = np.linalg.norm(P - P0, axis=1)
        # 3. the vertices slid across the face, so each one takes the colour of the old skin under its new place
        #    (nearest old vertices across the face, ignoring height)
        old = np.nonzero(body_v & (np.abs(z) < 0.1) & (eg < 1.4))[0]
        xy0 = np.stack([(P0[old] - c) @ r, (P0[old] - c) @ u], 1)
        xy1 = np.stack([(P[I] - c) @ r, (P[I] - c) @ u], 1)
        d2 = ((xy1[:, None, :] - xy0[None, :, :]) ** 2).sum(-1)
        near6 = np.argsort(d2, 1)[:, :6]
        w6 = 1 / (np.take_along_axis(d2, near6, 1) + 1e-10)
        cc[I] = (cc[old][near6] * w6[:, :, None]).sum(1) / w6.sum(1)[:, None]
        erased.append({"vertices": int(inner.sum()), "ring": int(ring.sum()), "max_move_mm": round(float(moved.max()) * 1000, 1)})
    w3 = np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1)
    lco = (w3 - M[:3, 3]) @ np.linalg.inv(M[:3, :3]).T
    me.vertices.foreach_set("co", lco.ravel())
    ca.data.foreach_set("color", cc.ravel())
    me.update()

for slot in ob.material_slots:  # name-only materials; the page builds the real ones
    if slot.material and slot.material.name not in ("Plush", "Eye", "Line", "SideLine", "Whisker"):
        slot.material = bpy.data.materials.get("Plush")

# wire grid: edges only -> exported as LINES
grid = src.copy()
grid.data = src.data.copy()
grid.name = "Grid"
sc.collection.objects.link(grid)
for m in list(grid.modifiers):
    grid.modifiers.remove(m)
rm = grid.modifiers.new("R", "REMESH")
rm.mode, rm.voxel_size = "VOXEL", 0.03 * inf["scale"]
with bpy.context.temp_override(object=grid, active_object=grid):
    bpy.ops.object.modifier_apply(modifier="R")
import bmesh  # noqa: E402
bm = bmesh.new()
bm.from_mesh(grid.data)
bmesh.ops.delete(bm, geom=list(bm.faces), context="FACES_ONLY")
bm.to_mesh(grid.data)
bm.free()
grid.data.materials.clear()

for o in list(sc.objects):
    o.select_set(o in (ob, grid))
props = {p.identifier for p in bpy.ops.export_scene.gltf.get_rna_type().properties}
kw = dict(filepath=out, export_format="GLB", use_selection=True, export_apply=True, export_normals=True,
          export_texcoords=False, export_cameras=False, export_lights=False, export_animations=False)
if "export_vertex_color" in props:
    kw["export_vertex_color"] = "ACTIVE"
elif "export_colors" in props:
    kw["export_colors"] = True
if "use_mesh_edges" in props:
    kw["use_mesh_edges"] = True  # loose edges -> LINES primitive (the Grid)
bpy.ops.export_scene.gltf(**{k: v for k, v in kw.items() if k in props or k == "filepath"})
wt = sum(len(p.vertices) - 2 for p in ob.data.polygons)
print("@@JSON@@" + json.dumps({"glb": out, "toy_tris": wt, "grid_edges": len(grid.data.edges),
                               "bytes": os.path.getsize(out)} | ({"erased_lines": erased} if erased else {})))
