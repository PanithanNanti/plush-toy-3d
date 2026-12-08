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
                               "bytes": os.path.getsize(out)}))
