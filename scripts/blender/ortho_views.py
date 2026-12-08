import bpy, sys, math
from mathutils import Vector
outdir = sys.argv[sys.argv.index("--") + 1]
sc = bpy.context.scene
ob = max([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: len(o.data.vertices))
ob.rotation_euler = (0, 0, 0)
import bmesh
if "nowhisk" in sys.argv:  # drop whisker strands so the mask is the body outline only
    wi = [i for i, m in enumerate(ob.data.materials) if m and "hisker" in m.name]
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in wi], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(ob.data); bm.free()
for o in bpy.data.objects:
    if o.type == "MESH" and o is not ob: o.hide_render = True
for m in list(ob.modifiers):
    if m.type == "SUBSURF": m.show_render = False
mat = bpy.data.materials.new("PlainClay"); bsdf = mat.node_tree.nodes.get("Principled BSDF")
bsdf.inputs["Base Color"].default_value = (0.75, 0.73, 0.71, 1); bsdf.inputs["Roughness"].default_value = 0.7
ob.data.materials.clear(); ob.data.materials.append(mat)
bpy.context.view_layer.update()
bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
lo = Vector([min(v[i] for v in bb) for i in range(3)]); hi = Vector([max(v[i] for v in bb) for i in range(3)]); c = (lo + hi) / 2
cam = bpy.data.objects.new("OC", bpy.data.cameras.new("OC")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = "ORTHO"; cam.data.ortho_scale = max(hi - lo) * 1.15
sun = bpy.data.objects.new("Key", bpy.data.lights.new("Key", "SUN")); sc.collection.objects.link(sun); sun.data.energy = 3
sc.render.resolution_x = sc.render.resolution_y = 1024; sc.render.film_transparent = True
for k in dir(sc.render):  # keep the .blend path and date out of the PNG text chunks
    if k.startswith("use_stamp"):
        setattr(sc.render, k, False)
# name: camera offset direction (the side it looks from), z-rotation of the camera
views = {"front": (Vector((1, 0, 0)), 90), "left": (Vector((0, 1, 0)), 180), "back": (Vector((-1, 0, 0)), -90), "right": (Vector((0, -1, 0)), 0)}
for name, (d, rz) in views.items():
    cam.location = c + d * 10; cam.rotation_euler = (math.radians(90), 0, math.radians(rz))
    sun.rotation_euler = cam.rotation_euler
    sc.render.filepath = f"{outdir}/" + ("mask_" if "nowhisk" in sys.argv else "clay_") + f"{name}.png"; bpy.ops.render.render(write_still=True)
print("VIEWS done")
