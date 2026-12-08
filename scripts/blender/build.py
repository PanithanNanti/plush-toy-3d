"""Build a plush toy from a JSON spec: lofted body + parts fused by voxel remesh, eyes, stitched
smile/side lines, belly/blush attributes, Plush + Jelly materials, studio, camera. Saves toy.blend.
Run through toy.py:  python3 toy.py build specs/shark.json
Blender args after "--":  <spec.json> <out.blend> [voxel]
"""
import json
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

argv = sys.argv[sys.argv.index("--") + 1:]
SPEC = json.load(open(argv[0], encoding="utf-8"))
SPEC_DIR = os.path.dirname(os.path.abspath(argv[0]))


def spec_path(p):
    return p if os.path.isabs(p) else os.path.join(SPEC_DIR, p)
OUT = argv[1]
VOXEL = float(argv[2]) if len(argv) > 2 else SPEC.get("voxel", 0.005)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
coll = scene.collection
Y, Z = Vector((0, 1, 0)), Vector((0, 0, 1))


def lin(hexstr, alpha=1.0):
    """'#E3657F' (sRGB) -> linear RGBA for Blender."""
    h = hexstr.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, alpha)


def smooth1d(a, sigma):
    r = int(3 * sigma)
    if r < 1:
        return a
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    return np.convolve(np.pad(a, r, mode="edge"), k, mode="valid")


def loft(name, rings, n=40, p=2.0):
    """rings: (center, u, v, a, b). Closed tube with fan caps; p>2 gives a pillow (superellipse) section."""
    bm = bmesh.new()
    loops = []
    for c, u, v, a, b in rings:
        loop = []
        for k in range(n):
            t = 2 * math.pi * k / n
            ct, st = math.cos(t), math.sin(t)
            ce, se = math.copysign(abs(ct) ** (2 / p), ct), math.copysign(abs(st) ** (2 / p), st)
            loop.append(bm.verts.new(c + u * (a * ce) + v * (b * se)))
        loops.append(loop)
    for l0, l1 in zip(loops, loops[1:]):
        for k in range(n):
            bm.faces.new((l0[k], l0[(k + 1) % n], l1[(k + 1) % n], l1[k]))
    for loop, (c, *_), rev in ((loops[0], rings[0], True), (loops[-1], rings[-1], False)):
        cv = bm.verts.new(c)
        for k in range(n):
            bm.faces.new((cv, loop[(k + 1) % n], loop[k]) if rev else (cv, loop[k], loop[(k + 1) % n]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


# ---------------- body: along X, head at +X ----------------
B = SPEC.get("body")
parts = []
BODY_X = BODY_ZC = None
if B:
  u = np.linspace(0, 1, B.get("rings", 360))
  ts = 0.5 * (1 - np.cos(np.pi * u))
  sig = B.get("smooth", 4)
  rz = smooth1d(np.interp(ts, B["t"], B["height"]), sig)
  ry = smooth1d(np.interp(ts, B["t"], B["width"]), sig)
  zc = smooth1d(np.interp(ts, B["t"], B["center_z"]), sig)
  xs = B["nose_x"] - B["length"] * ts
  for key, end in (("snout", "head"), ("tail_round", "tail")):  # elliptic end caps (C1-smooth)
      tn = B.get(key, 0.14 if end == "head" else 0)
      if tn > 0:
          s = ts if end == "head" else 1 - ts
          env = np.sqrt(np.clip(1 - (1 - np.minimum(s / tn, 1)) ** 2, 0, 1))
          rz, ry = rz * env, ry * env
  rz, ry = np.maximum(0.01, rz), np.maximum(0.01, ry)
  BODY_X, BODY_ZC = xs[::-1].copy(), zc[::-1].copy()
  parts.append(loft("Body", [(Vector((x, 0, z)), Y, Z, b, a) for x, z, a, b in zip(xs, zc, rz, ry)], n=192))


# ---------------- parts (fins, ears, legs, horns ...) ----------------
def catmull(pts, n):
    """n+1 points along a Catmull-Rom curve through pts (end points repeated)."""
    P = [pts[0]] + pts + [pts[-1]]
    out = []
    for i in range(n + 1):
        g = i / n * (len(pts) - 1)
        k = min(int(g), len(pts) - 2)
        t = g - k
        p0, p1, p2, p3 = P[k], P[k + 1], P[k + 2], P[k + 3]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    return out


def part(name, cs, w, th, flat, tip_round=0.72, section=2.7):
    """Tube through centres cs; width w / thickness th go [start, end]; flat = axis the part is thin along."""
    steps = len(cs) - 1
    axis = {"y": Y, "z": Z, "x": Vector((1, 0, 0))}[flat]
    rings, v = [], None
    for i, c in enumerate(cs):
        s = i / steps
        t = (cs[min(i + 1, steps)] - cs[max(i - 1, 0)]).normalized()
        if v is None:
            v = axis - t * axis.dot(t)
            if v.length < 1e-3:
                v = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
                v = v - t * v.dot(t)
        else:
            v = v - t * v.dot(t)          # parallel transport: no flips along curved paths
        v.normalize()
        uu = t.cross(v).normalized()
        r = math.sqrt(max(0.0, 1 - max(0.0, (s - tip_round) / (1 - tip_round)) ** 2))
        a = max(0.012, (w[1] + (w[0] - w[1]) * (1 - s ** 1.6)) * r)
        b = max(0.010, (th[1] + (th[0] - th[1]) * (1 - s)) * (0.35 + 0.65 * r))
        rings.append((c, uu, v.copy(), a / 2, b / 2))
    return loft(name, rings, n=128, p=section)


def mirrored(v, sd):
    return Vector((v[0], v[1] * sd, v[2]))


# head pose: everything tagged "group": "head" (and the face) turns and tilts about the neck
from mathutils import Euler  # noqa: E402
HEAD = SPEC.get("head")
if HEAD:
    HPIV = Vector(HEAD["pivot"])
    HROT = Euler((math.radians(HEAD.get("roll_deg", 0)), -math.radians(HEAD.get("pitch_deg", 0)),
                  math.radians(HEAD.get("yaw_deg", 0)))).to_matrix()
else:
    HPIV, HROT = Vector((0, 0, 0)), Matrix.Identity(3)


def hp(v, on=True):
    """A point of the head, posed."""
    v = Vector(v)
    return HPIV + HROT @ (v - HPIV) if (HEAD and on) else v


def hd(v, on=True):
    """A direction on the head, posed."""
    v = Vector(v)
    return HROT @ v if (HEAD and on) else v


def in_head(item, face_default=False):
    return item.get("group", "head" if face_default else "") == "head"


for P in SPEC.get("parts", []):
    for sd in ((1, -1) if P.get("mirror") else (1,)):
        if "path" in P:
            cs = catmull([mirrored(q, sd) for q in P["path"]], 120)
        else:
            base, tip, sweep = mirrored(P["base"], sd), mirrored(P["tip"], sd), mirrored(P.get("sweep", [0, 0, 0]), sd)
            cs = [base.lerp(tip, i / 90) + sweep * ((i / 90) ** 2) for i in range(91)]
        cs = [hp(c, in_head(P)) for c in cs]
        parts.append(part(P["name"], cs, P["width"], P["thickness"], P.get("flat", "y"),
                          P.get("tip_round", 0.72), P.get("section", 2.7)))

# blobs: ellipsoids (heads, cheeks, paws, bellies); they fuse with everything else in the remesh
for K in SPEC.get("blobs", []):
    for sd in ((1, -1) if K.get("mirror") else (1,)):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=128, v_segments=64, radius=1.0)
        rx, ry_, rz_ = (math.radians(d) for d in K.get("rot_deg", [0, 0, 0]))
        hr = HROT.to_4x4() if (HEAD and in_head(K)) else Matrix.Identity(4)
        m = (Matrix.Translation(hp(mirrored(K["center"], sd), in_head(K))) @ hr
             @ Euler((rx * sd, ry_, rz_ * sd)).to_matrix().to_4x4() @ Matrix.Diagonal((*K["radii"], 1)))
        bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
        me_ = bpy.data.meshes.new(K["name"])
        bm.to_mesh(me_)
        bm.free()
        o_ = bpy.data.objects.new(K["name"], me_)
        coll.objects.link(o_)
        parts.append(o_)

MESH = SPEC.get("mesh")


def apply_mods(ob):
    for name in [mo.name for mo in ob.modifiers]:
        with bpy.context.temp_override(object=ob, active_object=ob):
            bpy.ops.object.modifier_apply(modifier=name)


if MESH:  # a sculpted mesh from an image-to-3D model replaces the hand-built shape
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=spec_path(MESH["file"]))
    imp = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    for o in [o for o in bpy.data.objects if o not in before and o.type != "MESH"]:
        o.select_set(False)
    body = imp[0]
    with bpy.context.temp_override(active_object=body, object=body, selected_objects=imp,
                                   selected_editable_objects=imp):
        if len(imp) > 1:
            bpy.ops.object.join()
    body.parent = None
    body.matrix_world = body.matrix_world.copy()
    with bpy.context.temp_override(object=body, active_object=body, selected_objects=[body],
                                   selected_editable_objects=[body]):
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    # turn the face to +X, stand on z = 0, scale to the wanted height
    turn = {"+x": 0, "-y": 90, "-x": 180, "+y": -90}[MESH.get("front", "-y")]
    me0 = body.data
    me0.transform(Matrix.Rotation(math.radians(turn), 4, "Z"))
    co0 = np.empty(len(me0.vertices) * 3)
    me0.vertices.foreach_get("co", co0)
    co0 = co0.reshape(-1, 3)
    lo0, hi0 = co0.min(0), co0.max(0)
    k = MESH.get("height", 1.5) / (hi0[2] - lo0[2])
    me0.transform(Matrix.Diagonal((k, k, k, 1)) @ Matrix.Translation(Vector((-(lo0[0] + hi0[0]) / 2, -(lo0[1] + hi0[1]) / 2, -lo0[2]))))
    if MESH.get("head"):  # swap in a head made on its own (sharper face): cut the old head off, sink the new one in
        HD = MESH["head"]
        cb = np.empty(len(me0.vertices) * 3)
        me0.vertices.foreach_get("co", cb)
        cb = cb.reshape(-1, 3)
        zc = HD["cut_z"]
        hb = cb[(cb[:, 2] > zc) & (cb[:, 2] < HD.get("skull_top", 1.2))]
        hc = (hb.min(0) + hb.max(0)) / 2
        top = cb[:, 2].max()
        bm = bmesh.new()
        bm.from_mesh(me0)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z > zc], context="VERTS")
        bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
        bm.to_mesh(me0)
        bm.free()
        before_h = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=spec_path(HD["file"]))
        hobs = [o for o in bpy.data.objects if o not in before_h and o.type == "MESH"]
        hob = hobs[0]
        hob.parent = None
        with bpy.context.temp_override(object=hob, active_object=hob, selected_objects=[hob],
                                       selected_editable_objects=[hob]):
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        hm = hob.data
        hm.transform(Matrix.Rotation(math.radians(turn), 4, "Z"))
        ch = np.empty(len(hm.vertices) * 3)
        hm.vertices.foreach_get("co", ch)
        ch = ch.reshape(-1, 3)
        lo1, hi1 = ch.min(0), ch.max(0)
        z_bottom = zc - HD.get("sink", 0.06)
        kh = (top - z_bottom) / (hi1[2] - lo1[2]) * HD.get("scale", 1.0)
        c1 = (lo1 + hi1) / 2
        hm.transform(Matrix.Translation(Vector((hc[0] + HD.get("offset_x", 0), hc[1], z_bottom)))
                     @ Matrix.Diagonal((kh, kh, kh, 1))
                     @ Matrix.Translation(Vector((-c1[0], -c1[1], -lo1[2]))))
        with bpy.context.temp_override(active_object=body, object=body, selected_objects=[body, hob],
                                       selected_editable_objects=[body, hob]):
            bpy.ops.object.join()
        print("@@JSON@@" + json.dumps({"head_scale": round(kh, 3), "head_centre": [round(float(v), 3) for v in hc]}))
    if MESH.get("cut"):  # remove extra parts the model invented (a second tail): boxes in toy coordinates
        bm = bmesh.new()
        bm.from_mesh(me0)
        boxes = [(Vector(c["min"]), Vector(c["max"])) for c in MESH["cut"]]
        gone = [v for v in bm.verts if any(all(a[i] <= v.co[i] <= b[i] for i in range(3)) for a, b in boxes)]
        bmesh.ops.delete(bm, geom=gone, context="VERTS")
        loose = [v for v in bm.verts if not v.link_faces]
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
        # keep the largest connected piece (drops tail scraps cut loose from the body)
        seen, best = set(), []
        for v0 in bm.verts:
            if v0 in seen:
                continue
            comp, st = [], [v0]
            seen.add(v0)
            while st:
                v = st.pop()
                comp.append(v)
                for e in v.link_edges:
                    w = e.other_vert(v)
                    if w not in seen:
                        seen.add(w)
                        st.append(w)
            if len(comp) > len(best):
                best = comp
        keep = set(best)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v not in keep], context="VERTS")
        edges = [e for e in bm.edges if e.is_boundary]
        new = bmesh.ops.holes_fill(bm, edges=edges, sides=0)["faces"]
        tri = bmesh.ops.triangulate(bm, faces=new)["faces"]
        patch = [v.co.copy() for v in {v for f in tri for v in f.verts}]
        bmesh.ops.subdivide_edges(bm, edges=list({e for f in tri for e in f.edges}), cuts=3, use_grid_fill=True)
        bm.verts.ensure_lookup_table()
        kd = KDTree(len(bm.verts))
        for i, v in enumerate(bm.verts):
            kd.insert(v.co, i)
        kd.balance()
        ring = {bm.verts[i] for p in patch for (_, i, _) in kd.find_range(p, 0.06)}
        for _ in range(30):
            bmesh.ops.smooth_vert(bm, verts=list(ring), factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bm.to_mesh(me0)
        bm.free()
        print("@@JSON@@" + json.dumps({"cut_removed": len(gone), "holes_filled": len(new)}))
    tris0 = sum(len(f.vertices) - 2 for f in me0.polygons)
    if MESH.get("cut") or MESH.get("head"):  # a fine voxel remesh welds the filled cap into one clean surface
        rmc = body.modifiers.new("Weld", "REMESH")
        rmc.mode, rmc.voxel_size, rmc.adaptivity = "VOXEL", MESH.get("cut_voxel", 0.0035), 0.0
    dec = body.modifiers.new("Dec", "DECIMATE")
    dec.ratio = min(1.0, MESH.get("tris", 300000) / max(1, tris0))
    smm = body.modifiers.new("Smooth", "SMOOTH")
    smm.factor, smm.iterations = 0.5, MESH.get("smooth", 2)
    apply_mods(body)
    if MESH.get("flatten"):  # press a bump or pit back onto the sphere fitted to the surface around it
        mf = body.data
        cfl = np.empty(len(mf.vertices) * 3)
        mf.vertices.foreach_get("co", cfl)
        cfl = cfl.reshape(-1, 3)
        for F in MESH["flatten"]:
            c0, rad = np.array(F["center"]), F["radius"]
            d = np.linalg.norm(cfl - c0, axis=1)
            ringv = cfl[(d > rad) & (d < rad * 1.7)]
            A = np.c_[2 * ringv, np.ones(len(ringv))]
            sol = np.linalg.lstsq(A, (ringv ** 2).sum(1), rcond=None)[0]
            sc, sr = sol[:3], math.sqrt(sol[3] + (sol[:3] ** 2).sum())
            m = d < rad * 1.2
            v = cfl[m] - sc
            onsphere = sc + v / np.linalg.norm(v, axis=1)[:, None] * sr
            t = np.clip((rad * 1.2 - d[m]) / (rad * 0.4), 0, 1)
            w = (t * t * (3 - 2 * t))[:, None]
            cfl[m] = cfl[m] * (1 - w) + onsphere * w
        mf.vertices.foreach_set("co", cfl.ravel())
        mf.update()
    if MESH.get("masses"):  # add sculpt masses (cheek tufts, chest ruff): SDF union + fillet, the surface only grows
        MS = MESH["masses"]
        bm_m = bmesh.new()
        for E in MS["ellipsoids"]:
            mat = (Matrix.Translation(Vector(E["center"])) @ Euler([math.radians(a) for a in E.get("rot_deg", [0, 0, 0])]).to_matrix().to_4x4()
                   @ Matrix.Diagonal((*E["radii"], 1)))
            bmesh.ops.create_uvsphere(bm_m, u_segments=48, v_segments=24, radius=1.0, matrix=mat)
        me_m = bpy.data.meshes.new("Masses")
        bm_m.to_mesh(me_m)
        bm_m.free()
        ob_m = bpy.data.objects.new("Masses", me_m)
        bpy.context.scene.collection.objects.link(ob_m)
        ng = bpy.data.node_groups.new("ToyMasses", "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        N, Lk = ng.nodes, ng.links
        gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
        oi = N.new("GeometryNodeObjectInfo")
        oi.inputs["Object"].default_value = ob_m
        oi.transform_space = "RELATIVE"
        sdfs = []
        for src in (gi.outputs[0], oi.outputs["Geometry"]):
            m2s = N.new("GeometryNodeMeshToSDFGrid")
            m2s.inputs["Voxel Size"].default_value = MS.get("voxel", 0.01)
            m2s.inputs["Band Width"].default_value = 30
            Lk.new(src, m2s.inputs["Mesh"])
            sdfs.append(m2s.outputs[0])
        un = N.new("GeometryNodeSDFGridBoolean")
        un.operation = "UNION"
        gin = next(x for x in un.inputs if x.is_multi_input)
        for g in sdfs:
            Lk.new(g, gin)
        fil = N.new("GeometryNodeSDFGridFillet")
        fil.inputs["Iterations"].default_value = MS.get("fillet", 40)
        Lk.new(un.outputs[0], fil.inputs["Grid"])
        g2m = N.new("GeometryNodeGridToMesh")
        g2m.inputs["Threshold"].default_value = 0.0
        Lk.new(fil.outputs[0], g2m.inputs["Grid"])
        Lk.new(g2m.outputs[0], go.inputs[0])
        guide = body.copy()
        guide.data = body.data.copy()
        bpy.context.scene.collection.objects.link(guide)
        guide.modifiers.new("gn", "NODES").node_group = ng
        dg = bpy.context.evaluated_depsgraph_get()
        tree = BVHTree.FromObject(guide, dg)
        mb = body.data
        nv = len(mb.vertices)
        cm = np.empty(nv * 3)
        mb.vertices.foreach_get("co", cm)
        cm = cm.reshape(-1, 3)
        nm = np.empty(nv * 3)
        mb.vertices.foreach_get("normal", nm)
        nm = nm.reshape(-1, 3)
        a3, b3 = np.array(MS["min"]), np.array(MS["max"])
        inside = np.all((cm >= a3) & (cm <= b3), axis=1)
        moved, cnt = 0.0, 0
        grown = np.zeros(nv, bool)
        for i in np.nonzero(inside)[0]:
            near = tree.find_nearest(Vector(cm[i]))[0]
            if near is None:
                continue
            d = np.array(near) - cm[i]
            if float(np.dot(d, nm[i])) > 0.002:  # grow only: never carve the face or the paws
                edge = min(float(np.min(cm[i] - a3)), float(np.min(b3 - cm[i])))
                t = min(1.0, edge / MS.get("feather", 0.06))
                cm[i] = cm[i] + d * (t * t * (3 - 2 * t))
                moved, cnt = max(moved, float(np.linalg.norm(d))), cnt + 1
                grown[i] = True
        mb.vertices.foreach_set("co", cm.ravel())
        mb.update()
        bpy.data.objects.remove(guide)
        bpy.data.objects.remove(ob_m)
        bmg = bmesh.new()
        bmg.from_mesh(mb)
        bmg.verts.ensure_lookup_table()
        ring = set(int(i) for i in np.nonzero(grown)[0])
        for _ in range(2):
            ring |= {e.other_vert(bmg.verts[i]).index for i in list(ring) for e in bmg.verts[i].link_edges}
        sv = [bmg.verts[i] for i in ring]
        for _ in range(MS.get("smooth", 10)):
            bmesh.ops.smooth_vert(bmg, verts=sv, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bmg.to_mesh(mb)
        bmg.free()
        print("@@JSON@@" + json.dumps({"masses_grown": cnt, "masses_max_cm": round(moved * 100, 1)}))
    if MESH.get("blend"):  # SDF fillet: fill concave creases (a ledge under the head) inside boxes, leave convex forms
        for BL in MESH["blend"]:
            ng = bpy.data.node_groups.new("ToyBlend", "GeometryNodeTree")
            ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
            ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
            gi, go = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
            m2s = ng.nodes.new("GeometryNodeMeshToSDFGrid")
            m2s.inputs["Voxel Size"].default_value = BL.get("voxel", 0.012)
            m2s.inputs["Band Width"].default_value = 30
            fil = ng.nodes.new("GeometryNodeSDFGridFillet")
            fil.inputs["Iterations"].default_value = BL.get("iterations", 200)
            g2m = ng.nodes.new("GeometryNodeGridToMesh")
            g2m.inputs["Threshold"].default_value = 0.0
            ng.links.new(gi.outputs[0], m2s.inputs["Mesh"])
            ng.links.new(m2s.outputs[0], fil.inputs["Grid"])
            ng.links.new(fil.outputs[0], g2m.inputs["Grid"])
            ng.links.new(g2m.outputs[0], go.inputs[0])
            guide = body.copy()
            guide.data = body.data.copy()
            bpy.context.scene.collection.objects.link(guide)
            gm = guide.modifiers.new("gn", "NODES")
            gm.node_group = ng
            dg = bpy.context.evaluated_depsgraph_get()
            tree = BVHTree.FromObject(guide, dg)
            mb = body.data
            cb2 = np.empty(len(mb.vertices) * 3)
            mb.vertices.foreach_get("co", cb2)
            cb2 = cb2.reshape(-1, 3)
            a3, b3, f = np.array(BL["min"]), np.array(BL["max"]), BL.get("feather", 0.06)
            gap = np.linalg.norm(np.maximum(np.maximum(a3 - cb2, cb2 - b3), 0), axis=1)
            wgt = np.clip(1 - gap / f, 0, 1)
            wgt = wgt * wgt * (3 - 2 * wgt)
            for EX in BL.get("exclude", []):  # keep parts such as the tail out of the blend, feathered
                e0, e1, ef = np.array(EX["min"]), np.array(EX["max"]), EX.get("feather", 0.05)
                eg = np.linalg.norm(np.maximum(np.maximum(e0 - cb2, cb2 - e1), 0), axis=1)
                ew = np.clip(eg / ef, 0, 1)
                wgt = wgt * ew * ew * (3 - 2 * ew)
            wgt = wgt * BL.get("amount", 1.0)
            moved = 0.0
            for i in np.nonzero(wgt > 0.01)[0]:
                near = tree.find_nearest(Vector(cb2[i]))[0]
                if near is not None:
                    new = cb2[i] * (1 - wgt[i]) + np.array(near) * wgt[i]
                    moved = max(moved, float(np.linalg.norm(new - cb2[i])))
                    cb2[i] = new
            mb.vertices.foreach_set("co", cb2.ravel())
            mb.update()
            bpy.data.objects.remove(guide)
            bmb = bmesh.new()  # untangle the verts that were pulled together in the old crease
            bmb.from_mesh(mb)
            bmb.verts.ensure_lookup_table()
            sv = [bmb.verts[int(i)] for i in np.nonzero(wgt > 0.2)[0]]
            for _ in range(BL.get("smooth", 12)):
                bmesh.ops.smooth_vert(bmb, verts=sv, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
            bmb.to_mesh(mb)
            bmb.free()
            print("@@JSON@@" + json.dumps({"blend_max_move_cm": round(moved * 100, 2)}))
    if MESH.get("relax"):  # inside boxes (toy coordinates) pull the surface onto a coarse, heavily smoothed copy:
        mr = body.data       # removes lumps, pits and creases that per-vertex smoothing cannot reach on a dense mesh
        cr = np.empty(len(mr.vertices) * 3)
        mr.vertices.foreach_get("co", cr)
        cr = cr.reshape(-1, 3)
        moved = 0.0
        for R in MESH["relax"]:
            a3, b3, f = np.array(R["min"]), np.array(R["max"]), R.get("feather", 0.05)
            gap = np.linalg.norm(np.maximum(np.maximum(a3 - cr, cr - b3), 0), axis=1)
            wgt = np.clip(1 - gap / f, 0, 1)
            wgt = wgt * wgt * (3 - 2 * wgt)
            proxy = body.copy()
            proxy.data = body.data.copy()
            bpy.context.scene.collection.objects.link(proxy)
            proxy.data.vertices.foreach_set("co", cr.ravel())
            dp = proxy.modifiers.new("D", "DECIMATE")
            dp.ratio = min(1.0, R.get("proxy_tris", 12000) / max(1, len(proxy.data.polygons)))
            apply_mods(proxy)
            bmp = bmesh.new()
            bmp.from_mesh(proxy.data)
            pv = [v for v in bmp.verts if all(a3[i] - 2 * f <= v.co[i] <= b3[i] + 2 * f for i in range(3))]
            for _ in range(R.get("iterations", 20)):
                bmesh.ops.smooth_vert(bmp, verts=pv, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
            tree = BVHTree.FromBMesh(bmp)
            for i in np.nonzero(wgt > 0.01)[0]:
                hitp = tree.find_nearest(Vector(cr[i]))[0]
                if hitp is not None:
                    new = cr[i] * (1 - wgt[i]) + np.array(hitp) * wgt[i]
                    moved = max(moved, float(np.linalg.norm(new - cr[i])))
                    cr[i] = new
            bmp.free()
            bpy.data.objects.remove(proxy)
        mr.vertices.foreach_set("co", cr.ravel())
        mr.update()
        print("@@JSON@@" + json.dumps({"relax_max_move_cm": round(moved * 100, 2)}))
    if MESH.get("neck_fill"):  # fill a pinched neck: radius grows straight from the shoulders to under the head
        NF = MESH["neck_fill"]
        z0, z1 = NF["z"]
        cx, cy = NF["center"]
        me1 = body.data
        nv = len(me1.vertices)
        cf = np.empty(nv * 3)
        me1.vertices.foreach_get("co", cf)
        cf = cf.reshape(-1, 3)
        dx, dy = cf[:, 0] - cx, cf[:, 1] - cy
        rr, aa = np.hypot(dx, dy), np.arctan2(dy, dx)
        NB = 72
        bins = ((aa + math.pi) / (2 * math.pi) * NB).astype(int) % NB

        def ring(z):
            out = np.zeros(NB)
            m = np.abs(cf[:, 2] - z) < 0.012
            for b in range(NB):
                sel = rr[m & (bins == b)]
                out[b] = sel.max() if len(sel) else 0
            for _ in range(3):  # smooth around the ring
                out = (np.roll(out, 1) + out * 2 + np.roll(out, -1)) / 4
            return out
        r0, r1 = ring(z0), ring(z1)
        band = (cf[:, 2] > z0) & (cf[:, 2] < z1)
        t = np.clip((cf[:, 2] - z0) / (z1 - z0), 0, 1)
        target = (1 - t) * r0[bins] + t * r1[bins]
        w = np.sin(np.pi * t) ** 0.5 * NF.get("amount", 1.0)  # full in the middle of the band, none at its ends
        lim = math.radians(NF.get("max_angle_deg", 115))  # leave the back (and a tail there) alone
        w = w * np.clip((lim - np.abs(aa)) / 0.5, 0, 1)
        grow = np.where(band & (target > rr), np.minimum((target - rr) * w, NF.get("max_grow", 0.06)), 0)
        k = np.where(rr > 1e-6, (rr + grow) / np.maximum(rr, 1e-6), 1)
        cf[:, 0], cf[:, 1] = cx + dx * k, cy + dy * k
        me1.vertices.foreach_set("co", cf.ravel())
        me1.update()
        bm = bmesh.new()
        bm.from_mesh(me1)
        bv = [v for v in bm.verts if z0 - 0.03 < v.co.z < z1 + 0.03]
        for _ in range(NF.get("smooth", 15)):
            bmesh.ops.smooth_vert(bm, verts=bv, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bm.to_mesh(me1)
        bm.free()
        print("@@JSON@@" + json.dumps({"neck_fill_moved": int((grow > 0.002).sum()), "max_cm": round(float(grow.max()) * 100, 1)}))
    for slot in list(body.material_slots):
        slot.material = None
    body.data.materials.clear()
    body.name = "Body"
else:
    body = parts[0]
    with bpy.context.temp_override(active_object=body, object=body, selected_objects=parts,
                                   selected_editable_objects=parts):
        assert bpy.ops.object.join() == {"FINISHED"}
    rm = body.modifiers.new("Remesh", "REMESH")
    rm.mode, rm.voxel_size, rm.adaptivity = "VOXEL", VOXEL, 0.0
    sm = body.modifiers.new("Smooth", "LAPLACIANSMOOTH")
    sm.iterations, sm.lambda_factor, sm.use_volume_preserve = 30, 0.5, True
    sm2 = body.modifiers.new("Smooth2", "SMOOTH")
    sm2.factor, sm2.iterations = 0.5, 12
    apply_mods(body)
body.data.shade_smooth()
bvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())


def hit(origin, direction, head=True):
    """Ray from a point inside the toy; face features ride the head pose unless head=False."""
    origin, direction = hp(origin, head), hd(direction, head)
    loc, nor, _, _ = bvh.ray_cast(Vector(origin), Vector(direction).normalized())
    assert loc is not None, f"ray missed the body: origin={origin} dir={direction} (move the origin inside the body)"
    return loc, nor


extras = []  # (kind, object)

# ---------------- eyes ----------------
E = SPEC.get("eyes")
if E:
    for sd in (1, -1):
        d = E["dir"]
        loc, nor = hit(E["origin"], (d[0], d[1] * sd, d[2]))
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=24, radius=E["radius"])
        bmesh.ops.scale(bm, vec=(1, 1, E.get("flatten", 0.72)), verts=bm.verts)
        rot = nor.to_track_quat("Z", "Y").to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=Matrix.Translation(loc - nor * E.get("sink", 0.012)) @ rot, verts=bm.verts)
        me = bpy.data.meshes.new("Eye")
        bm.to_mesh(me)
        bm.free()
        me.shade_smooth()
        ob = bpy.data.objects.new("Eye", me)
        coll.objects.link(ob)
        extras.append(("eye", ob))


def stitch(name, pts, radius, taper=1.0, caps=True):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = "3D", radius, 4, caps
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for k, (p, (loc, nor)) in enumerate(zip(sp.points, pts)):
        q = loc + nor * (radius * 0.35)
        p.co = (q.x, q.y, q.z, 1)
        p.radius = 1.0 + (taper - 1.0) * k / max(1, len(pts) - 1)   # taper < 1: thinner toward the tip
    cob = bpy.data.objects.new(name + "_cu", cu)
    coll.objects.link(cob)
    me = bpy.data.meshes.new_from_object(cob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(cob)
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


# ---------------- smile: an arc of rays from inside the head ----------------
S = SPEC.get("smile")
if S:
    pts = []
    for i in range(41):
        f = -1 + 2 * i / 40
        phi, th = math.radians(S["spread_deg"] * f), math.radians(S["pitch_deg"] + S["lift_deg"] * f * f)
        pts.append(hit(S["origin"], (math.cos(th) * math.cos(phi), math.cos(th) * math.sin(phi), math.sin(th))))
    extras.append(("line", stitch("Smile", pts, S.get("thickness", 0.0055))))

# ---------------- arcs: closed eyes, little mouths, brows ----------------
for A in SPEC.get("arcs", []):
    for sd in ((1, -1) if A.get("mirror") else (1,)):
        pts = []
        for i in range(31):
            f = -1 + 2 * i / 30
            if A.get("vertical"):   # spread runs up-down at one yaw: short vertical strokes
                phi = math.radians((A["yaw_deg"] + A.get("lift_deg", 0) * f * f) * sd)
                th = math.radians(A["pitch_deg"] + A["spread_deg"] * f)
            else:
                phi = math.radians((A["yaw_deg"] + A["spread_deg"] * f) * sd)
                th = math.radians(A["pitch_deg"] + A.get("lift_deg", 0) * f * f)
            pts.append(hit(A["origin"], (math.cos(th) * math.cos(phi), math.cos(th) * math.sin(phi), math.sin(th))))
        extras.append(("line", stitch("Arc", pts, A.get("thickness", 0.006))))

# ---------------- sticks: whiskers that leave the surface ----------------
for W in SPEC.get("sticks", []):
    for sd in ((1, -1) if W.get("mirror", True) else (1,)):
        phi, th = math.radians(W["yaw_deg"] * sd), math.radians(W["pitch_deg"])
        loc, nor = hit(W["origin"], (math.cos(th) * math.cos(phi), math.cos(th) * math.sin(phi), math.sin(th)),
                       in_head(W, True))
        o = W["out"]
        out = hd(Vector((o[0], o[1] * sd, o[2])), in_head(W, True)).normalized()
        L = W.get("length", 0.2)
        lift, sink = W.get("lift", 0.0), W.get("sink", 0.01)   # lift: rise off the cheek so the strand never dips into the fur
        ns = W.get("steps", 48)   # many points: a coarse chord cuts into a curved cheek between points
        pts = [(loc - nor * sink + out * (L * i / ns) + nor * (lift * L * (i / ns) ** 0.7) + Vector((0, 0, -0.25 * L * (i / ns) ** 2)), nor)
               for i in range(ns + 1)]
        clear = W.get("clearance", 0.006)   # keep every point of the strand above the fur, so it never dips in and out
        fixed = [pts[0]]
        for p_, n_ in pts[1:]:
            near, nn, _, _ = bvh.find_nearest(p_)
            if near is not None:
                d = (p_ - near).dot(nn)
                if d < clear:
                    p_ = p_ + nn * (clear - d)
            fixed.append((p_, n_))
        extras.append(("whisker", stitch("Whisker", fixed, W.get("thickness", 0.004), W.get("taper", 0.3), caps=False)))

# ---------------- side lines (gills, whiskers, stripes) ----------------
for L in SPEC.get("side_lines", []):
    for sd in (1, -1):
        for gx in L["x"]:
            pts = []
            z0, z1 = L["z_range"]
            mid, half = (z0 + z1) / 2, (z1 - z0) / 2
            for i in range(21):
                zz = z0 + (z1 - z0) * i / 20
                bow = L.get("bow", 0.0) * (1 - ((zz - mid) / half) ** 2)
                pts.append(hit((gx + bow, 0, L.get("origin_z", 0.0)), (0, sd, zz), in_head(L)))
            extras.append(("side", stitch("SideLine", pts, L.get("thickness", 0.0035))))

CHEEKS = []
C = SPEC.get("cheeks")
if C:
    CHEEKS = [hit(C["origin"], (C["dir"][0], C["dir"][1] * sd, C["dir"][2]))[0] for sd in (1, -1)]

# ---------------- materials ----------------
COL = SPEC["colors"]


def principled(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def node(nt, kind, x, y, **inputs):
    n = nt.nodes.new(kind)
    n.location = (x, y)
    for k, v in inputs.items():
        n.inputs[k].default_value = v
    return n


def math_node(nt, op, x, y, b=None):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation, n.location = op, (x, y)
    if b is not None:
        n.inputs[1].default_value = b
    return n


def masks(nt):
    L = nt.links
    bd = nt.nodes.new("ShaderNodeAttribute")
    bd.attribute_name, bd.location = "belly_d", (-1400, 300)
    bl = nt.nodes.new("ShaderNodeAttribute")
    bl.attribute_name, bl.location = "blush_d", (-1400, -100)
    geo = node(nt, "ShaderNodeNewGeometry", -1400, 100)
    sep = node(nt, "ShaderNodeSeparateXYZ", -1200, 100)
    L.new(geo.outputs["Normal"], sep.inputs[0])

    def ramp(src, lo, hi, x, y):
        r = node(nt, "ShaderNodeMapRange", x, y)
        r.interpolation_type = "SMOOTHSTEP"
        r.inputs["From Min"].default_value, r.inputs["From Max"].default_value = lo, hi
        L.new(src, r.inputs["Value"])
        return r.outputs["Result"]

    below = ramp(bd.outputs["Fac"], 0.002, -0.002, -1200, 300)       # under the belly line
    down = ramp(sep.outputs["Z"], 0.42, 0.30, -1000, 100)             # not facing up: tops stay main colour
    belly = math_node(nt, "MULTIPLY", -800, 300)
    L.new(below, belly.inputs[0])
    L.new(down, belly.inputs[1])
    blush = ramp(bl.outputs["Fac"], 0.06, 0.03, -1200, -100)
    sq = math_node(nt, "DIVIDE", -1200, 500, b=0.004)                  # seam groove = gaussian(belly_d)
    L.new(bd.outputs["Fac"], sq.inputs[0])
    p2 = math_node(nt, "POWER", -1000, 500, b=2.0)
    L.new(sq.outputs[0], p2.inputs[0])
    neg = math_node(nt, "MULTIPLY", -850, 500, b=-1.0)
    L.new(p2.outputs[0], neg.inputs[0])
    ex = math_node(nt, "EXPONENT", -700, 500)
    L.new(neg.outputs[0], ex.inputs[0])
    seam = math_node(nt, "MULTIPLY", -550, 500)
    L.new(ex.outputs[0], seam.inputs[0])
    L.new(down, seam.inputs[1])
    return belly.outputs[0], blush, seam.outputs[0]


def base_color(nt, belly, blush, main, under, cheek):
    m1 = nt.nodes.new("ShaderNodeMix")
    m1.data_type, m1.location = "RGBA", (-400, 300)
    m1.inputs["A"].default_value, m1.inputs["B"].default_value = main, under
    nt.links.new(belly, m1.inputs["Factor"])
    m2 = nt.nodes.new("ShaderNodeMix")
    m2.data_type, m2.location = "RGBA", (-200, 300)
    m2.inputs["B"].default_value = cheek
    fac = math_node(nt, "MULTIPLY", -400, 100, b=0.85 if CHEEKS else 0.0)
    nt.links.new(blush, fac.inputs[0])
    nt.links.new(fac.outputs[0], m2.inputs["Factor"])
    nt.links.new(m1.outputs["Result"], m2.inputs["A"])
    return m2.outputs["Result"]


PAINT = bool(SPEC.get("paint") or (MESH and MESH.get("project")))


def paint_base(nt, lighten=0.0):
    """Base colour from the painted vertex colours (+ blush), optionally lightened for jelly."""
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name, at.location = "paint", (-700, 300)
    col_ = at.outputs["Color"]
    if lighten:
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type, mx.location = "RGBA", (-500, 300)
        mx.inputs["Factor"].default_value, mx.inputs["B"].default_value = lighten, (1, 1, 1, 1)
        nt.links.new(col_, mx.inputs["A"])
        col_ = mx.outputs["Result"]
    return col_


def mat_plush():
    m = bpy.data.materials.new("Plush")
    nt = m.node_tree
    b = principled(m)
    belly, blush, seam = masks(nt)
    if PAINT:
        m2 = nt.nodes.new("ShaderNodeMix")
        m2.data_type, m2.location = "RGBA", (-200, 300)
        m2.inputs["B"].default_value = lin(COL["blush"])
        nt.links.new(paint_base(nt), m2.inputs["A"])
        fac = math_node(nt, "MULTIPLY", -400, 100, b=0.85 if CHEEKS else 0.0)
        nt.links.new(blush, fac.inputs[0])
        nt.links.new(fac.outputs[0], m2.inputs["Factor"])
        nt.links.new(m2.outputs["Result"], b.inputs["Base Color"])
    else:
        nt.links.new(base_color(nt, belly, blush, lin(COL["main"]), lin(COL["belly"]), lin(COL["blush"])),
                     b.inputs["Base Color"])
    for k, v in {"Roughness": 0.88, "Sheen Weight": SPEC.get("material", {}).get("sheen", 0.6), "Sheen Roughness": 0.35,
                 "Specular IOR Level": 0.3}.items():
        b.inputs[k].default_value = v
    b.inputs["Sheen Tint"].default_value = lin(COL.get("sheen", "#FFE9EE"))
    tc = node(nt, "ShaderNodeTexCoord", -800, -400)
    nz = node(nt, "ShaderNodeTexNoise", -600, -400, Scale=900.0, Detail=4.0)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    hgt = math_node(nt, "MULTIPLY_ADD", -350, -300)
    nt.links.new(seam, hgt.inputs[0])
    hgt.inputs[1].default_value = -1.2
    nt.links.new(nz.outputs["Fac"], hgt.inputs[2])
    bump = node(nt, "ShaderNodeBump", 100, -300, Strength=0.35, Distance=0.002)
    nt.links.new(hgt.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def mat_jelly():
    m = bpy.data.materials.new("Jelly")
    nt = m.node_tree
    b = principled(m)
    belly, blush, _ = masks(nt)
    if PAINT:
        nt.links.new(paint_base(nt, lighten=0.3), b.inputs["Base Color"])
    else:
        nt.links.new(base_color(nt, belly, blush, lin(COL["jelly_main"]), lin(COL["jelly_belly"]), lin(COL["blush"])),
                     b.inputs["Base Color"])
    for k, v in {"Transmission Weight": 1.0, "Roughness": 0.06, "IOR": 1.38, "Coat Weight": 0.6,
                 "Coat Roughness": 0.02}.items():
        b.inputs[k].default_value = v
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    vol = node(nt, "ShaderNodeVolumeAbsorption", 400, -300, Density=2.5)
    vol.inputs["Color"].default_value = lin(COL["jelly_tint"])
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    return m


def mat_clay():
    """Smooth soft-vinyl look of 3D cartoon art: matte-satin, a little subsurface glow, no fuzz."""
    m = bpy.data.materials.new("Clay")
    nt = m.node_tree
    b = principled(m)
    belly, blush, _ = masks(nt)
    if PAINT:
        nt.links.new(paint_base(nt), b.inputs["Base Color"])
    else:
        nt.links.new(base_color(nt, belly, blush, lin(COL["main"]), lin(COL["belly"]), lin(COL["blush"])),
                     b.inputs["Base Color"])
    for k, v in {"Roughness": 0.5, "Specular IOR Level": 0.35, "Subsurface Weight": 0.25,
                 "Subsurface Scale": 0.03, "Coat Weight": 0.08, "Coat Roughness": 0.3}.items():
        b.inputs[k].default_value = v
    return m


def mat_chrome():
    m = bpy.data.materials.new("Chrome")
    b = principled(m)
    b.inputs["Metallic"].default_value, b.inputs["Roughness"].default_value = 1.0, 0.0
    return m


def mat_no_shadow(m):
    """Thin strands: no shadow and no reflection (both read as grooves or dotted lines on the fur)."""
    nt = m.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    src = out.inputs["Surface"].links[0].from_socket
    lp, tr, mix = nt.nodes.new("ShaderNodeLightPath"), nt.nodes.new("ShaderNodeBsdfTransparent"), nt.nodes.new("ShaderNodeMixShader")
    mx = nt.nodes.new("ShaderNodeMath")   # nor in reflections: a white strand mirrored in the fur shows as dotted lines
    mx.operation = "MAXIMUM"
    nt.links.new(lp.outputs["Is Shadow Ray"], mx.inputs[0])
    nt.links.new(lp.outputs["Is Glossy Ray"], mx.inputs[1])
    nt.links.new(mx.outputs[0], mix.inputs["Fac"])
    nt.links.new(src, mix.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return m


def mat_simple(name, color, rough, spec=0.5, coat=0.0):
    m = bpy.data.materials.new(name)
    b = principled(m)
    b.inputs["Base Color"].default_value = color
    b.inputs["Roughness"].default_value = rough
    b.inputs["Specular IOR Level"].default_value = spec
    b.inputs["Coat Weight"].default_value = coat
    return m


M = {"plush": mat_plush(), "jelly": mat_jelly(), "chrome": mat_chrome(), "clay": mat_clay()}
for mm in M.values():
    mm.use_fake_user = True
SLOT = {"eye": mat_simple("Eye", lin(COL.get("eye", "#0B0B0D")), 0.08, 0.35, coat=0.5),
        "line": mat_simple("Line", lin(COL["line"]), 0.9, 0.1),
        "side": mat_simple("SideLine", lin(COL.get("side_line", COL["line"])), 0.75),
        "whisker": mat_no_shadow(mat_simple("Whisker", lin(COL.get("whisker", "#FFF6EC")), 0.85, 0.15))}
body.data.materials.append(M["plush"])
for kind, ob in extras:
    ob.data.materials.append(SLOT[kind])
NB = len(body.data.vertices)  # body vertices come first after the join; extras (whiskers, eyes) follow
objs = [body] + [o for _, o in extras]
if len(objs) > 1:
    with bpy.context.temp_override(active_object=body, object=body, selected_objects=objs,
                                   selected_editable_objects=objs):
        assert bpy.ops.object.join() == {"FINISHED"}
body.name = body.data.name = "Toy"

# ---------------- shader attributes ----------------
me = body.data
n = len(me.vertices)
co = np.empty(n * 3)
me.vertices.foreach_get("co", co)
co = co.reshape(n, 3)
x, z = co[:, 0], co[:, 2]
BL = SPEC.get("belly", {})
if BL.get("enabled", True) and B and not PAINT:
    zline = np.interp(x, BODY_X, BODY_ZC) + BL.get("offset", -0.005)
    cs = BL.get("chin_start_x", B["nose_x"] - 0.27)
    zline -= BL.get("chin_drop", 0.07) * np.clip((x - cs) / max(1e-3, B["nose_x"] - cs), 0, 1) ** 2
    zline -= 0.6 * np.clip((BL.get("tail_x", B["nose_x"] - B["length"] + 0.15) - x) / 0.12, 0, 1)
    belly_d = z - zline
else:
    belly_d = np.full(n, 10.0)
me.attributes.new("belly_d", "FLOAT", "POINT").data.foreach_set("value", belly_d.astype(np.float32))
d = np.min([np.linalg.norm(co - np.array(c), axis=1) for c in CHEEKS], axis=0) if CHEEKS else np.full(n, 10.0)
me.attributes.new("blush_d", "FLOAT", "POINT").data.foreach_set("value", d.astype(np.float32))


def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def project_views(co, nor, P):
    """Colour each vertex from the turnaround views that see it: reads the pictures, then runs the colour maths."""
    views = []
    for name, fname in P["views"].items():
        flip = fname.startswith("mirror:")
        img = bpy.data.images.load(spec_path(fname.split(":", 1)[1] if flip else fname))
        img.colorspace_settings.name = "Non-Color"   # raw sRGB numbers; converted to linear below
        Wi, Hi = img.size
        px = np.empty(Wi * Hi * 4, np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(Hi, Wi, 4)              # row 0 = bottom of the picture
        views.append((name, np.ascontiguousarray(px[:, ::-1]) if flip else px))
    return project_views_py(co, nor, P, views)


def project_views_py(co, nor, P, views):
    """The colour maths: orthographic projection, the view facing the surface most wins (weight = cos^sharp),
    views blocked by other geometry are skipped."""
    cams = {"front": (Vector((1, 0, 0)), Vector((0, 1, 0))), "left": (Vector((0, 1, 0)), Vector((-1, 0, 0))),
            "back": (Vector((-1, 0, 0)), Vector((0, -1, 0))), "right": (Vector((0, -1, 0)), Vector((1, 0, 0)))}
    # occlusion test against the body alone: whiskers, eyes and lines must not shade the projected colours
    polys = [list(p.vertices) for p in body.data.polygons if max(p.vertices) < NB]
    tree = BVHTree.FromPolygons([tuple(c) for c in co[:NB]], polys)
    acc = np.zeros((len(co), 3))
    wsum = np.zeros(len(co))
    for name, px in views:
        Hi, Wi = px.shape[:2]
        alpha = px[:, :, 3] > 0.5
        for _ in range(P.get("erode", 0)):  # drop the soft cut-out edge, it holds background colour
            alpha = alpha & np.roll(alpha, 1, 0) & np.roll(alpha, -1, 0) & np.roll(alpha, 1, 1) & np.roll(alpha, -1, 1)
        ys, xs = np.nonzero(alpha)
        d, r = cams[name]
        u, v = co @ np.array(r), co[:, 2]
        ub, vb = u[:NB], v[:NB]   # fit the picture to the body only, never to whisker tips
        s_ = (ys.max() - ys.min()) / (vb.max() - vb.min())            # fit heights, centre widths
        su = (xs.max() - xs.min()) / (ub.max() - ub.min()) if P.get("fit") in ("box", "runs") else s_  # box: fit width too
        pxu = (xs.min() + xs.max()) / 2 + (u - (ub.min() + ub.max()) / 2) * su
        pxv = ys.min() + (v - vb.min()) * s_
        if P.get("fit") == "runs":  # match the model's silhouette to the picture's, run by run, row then column
            def runs(line):
                d = np.diff(np.r_[0, line.astype(np.int8), 0])
                return list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0] - 1))

            def warp(a_, b_, coord, other, axis):
                # a_: picture mask, coord: vertex position along the scan line, other: which line it is on
                mm = np.zeros_like(a_)
                ci = np.clip(np.round(coord).astype(int), 0, a_.shape[1 - axis] - 1)
                oi = np.clip(np.round(other).astype(int), 0, a_.shape[axis] - 1)
                if axis == 0:
                    mm[oi, ci] = True
                else:
                    mm[ci, oi] = True
                for _ in range(2):
                    mm = mm | np.roll(mm, 1, 0) | np.roll(mm, -1, 0) | np.roll(mm, 1, 1) | np.roll(mm, -1, 1)
                new = coord.copy()
                for line in range(a_.shape[axis]):
                    sel = np.nonzero(oi == line)[0]
                    if not len(sel):
                        continue
                    pr = runs(a_[line] if axis == 0 else a_[:, line])
                    mr = runs(mm[line] if axis == 0 else mm[:, line])
                    if not pr or len(pr) != len(mr):
                        continue
                    c = coord[sel]
                    k = np.array([min(range(len(mr)), key=lambda j: max(mr[j][0] - x, 0, x - mr[j][1])) for x in c])
                    m0 = np.array([mr[j][0] for j in k]); m1 = np.array([mr[j][1] for j in k])
                    p0 = np.array([pr[j][0] for j in k]); p1 = np.array([pr[j][1] for j in k])
                    new[sel] = p0 + (c - m0) / np.maximum(m1 - m0, 1) * (p1 - p0)
                return new
            pxu = warp(alpha, None, pxu, pxv, 0)    # rows: left/right edges of every part line up
            pxv = warp(alpha, None, pxv, pxu, 1)    # columns: top/bottom edges line up
        iu = np.clip(np.round(pxu).astype(int), 0, Wi - 1)
        iv = np.clip(np.round(pxv).astype(int), 0, Hi - 1)
        c_ = px[iv, iu, :3]
        rgb_ = np.where(c_ <= 0.04045, c_ / 12.92, ((c_ + 0.055) / 1.055) ** 2.4)
        w = np.clip(nor @ np.array(d), 0, 1) ** P.get("sharp", 4) * alpha[iv, iu] * P.get("weights", {}).get(name, 1.0)
        dv = Vector(d)
        for i in np.nonzero(w > 0.01)[0]:                          # occlusion: is something in front?
            hitp = tree.ray_cast(Vector(co[i]) + dv * 0.004, dv)[0]
            if hitp is not None:
                w[i] = 0.0
        acc += rgb_ * w[:, None]
        wsum += w
    out = acc / np.maximum(wsum, 1e-6)[:, None]
    miss = wsum < P.get("min_weight", 1e-6)  # grazing views smear stretched edge pixels: fill those instead
    if miss.any():  # seen by no view (under the chin, between legs): take the nearest painted vertex
        from mathutils.kdtree import KDTree
        kd = KDTree(int((~miss).sum()))
        idx = np.nonzero(~miss)[0]
        for j, i in enumerate(idx):
            kd.insert(Vector(co[i]), j)
        kd.balance()
        for i in np.nonzero(miss)[0]:
            out[i] = out[idx[kd.find(Vector(co[i]))[1]]]
        if P.get("fill"):  # unseen far side (single-view model): one colour, blended in near the seen edge
            h = P["fill"].lstrip("#")
            fc = np.array([int(h[k:k + 2], 16) / 255 for k in (0, 2, 4)])
            fc = np.where(fc <= 0.04045, fc / 12.92, ((fc + 0.055) / 1.055) ** 2.4)
            facing = nor @ np.array(cams["front"][0])
            t = np.clip((P.get("fill_from", 0.0) - facing) / 0.3, 0, 1)[:, None] * miss[:, None]
            out = out * (1 - t) + fc * t
    for LB in P.get("lift_dark", []):  # painted-in shadows (under the chin): replace very dark colours inside a box
        a3, b3 = np.array(LB["min"]), np.array(LB["max"])
        lum = out @ np.array([0.2126, 0.7152, 0.0722])
        inside = np.all((co >= a3) & (co <= b3), axis=1)
        bad = inside & (lum < LB.get("below", 0.10))
        good = np.nonzero(inside & (lum > LB.get("above", 0.25)))[0]
        if bad.any() and len(good):
            from mathutils.kdtree import KDTree
            kd2 = KDTree(len(good))
            for j, i in enumerate(good):
                kd2.insert(Vector(co[i]), j)
            kd2.balance()
            for i in np.nonzero(bad)[0]:
                near3 = kd2.find_n(Vector(co[i]), 6)
                out[i] = np.mean([out[good[j]] for _, j, _ in near3], axis=0)
    gain = P.get("gain", 1.0)   # the pictures carry their own lighting; lift or lower it
    return np.clip(out * gain, 0, 1)


if PAINT:
    rgb = np.tile(np.array(lin(COL["main"])[:3]), (n, 1))
    if MESH and MESH.get("project"):
        nv = np.empty(n * 3)
        me.vertices.foreach_get("normal", nv)
        t_proj = __import__("time").perf_counter()
        rgb = project_views(co, nv.reshape(n, 3), MESH["project"])
        print("@@JSON@@" + json.dumps({"project_s": round(__import__("time").perf_counter() - t_proj, 3)}))
    co_body = co
    if HEAD:
        Hinv = np.array(HROT.inverted())
        co_head = (co - np.array(HPIV)) @ Hinv.T + np.array(HPIV)
    for R in SPEC.get("paint", []):
        co = co_head if (HEAD and in_head(R)) else co_body
        for sd in ((1, -1) if R.get("mirror") else (1,)):
            c = np.array([R["center"][0], R["center"][1] * sd, R["center"][2]])
            dd = np.sqrt((((co - c) / np.array(R["radii"])) ** 2).sum(1))
            w = sstep(1.0, 1.0 - R.get("soft", 0.15), dd)
            if R.get("type") == "stripes":     # bands across 'dir' inside the region, slightly wavy
                dv = np.array(R["dir"], float)
                dv /= np.linalg.norm(dv)
                ph = (co @ dv) / R.get("period", 0.08) + R.get("wobble", 0.15) * np.sin(co @ np.array([7.0, 11.0, 5.0]))
                band = np.abs(ph - np.floor(ph) - 0.5) * 2          # 0 at a band centre, 1 between bands
                w = w * sstep(R.get("width", 0.4) + 0.08, R.get("width", 0.4) - 0.08, band)
            rgb = rgb * (1 - w[:, None]) + np.array(lin(R["color"])[:3]) * w[:, None]
    co = co_body
    pa = me.color_attributes.new("paint", "FLOAT_COLOR", "POINT")
    pa.data.foreach_set("color", np.hstack([rgb, np.ones((n, 1))]).astype(np.float32).ravel())

# float the toy above the floor, measure it
GAP = SPEC.get("stage", {}).get("hover", 0.25)
body.location = (0, 0, GAP - float(co[:, 2].min()))
body.rotation_euler.z = math.radians(SPEC.get("stage", {}).get("yaw_deg", 0))
body["base_yaw"] = body.rotation_euler.z
sub = body.modifiers.new("Subsurf", "SUBSURF")
sub.levels, sub.render_levels = 0, 0 if MESH else 1  # an AI mesh is already dense: subdividing 600k faces only slows renders
bpy.context.view_layer.update()
world_co = [body.matrix_world @ Vector(c) for c in body.bound_box]
lo = Vector([min(v[i] for v in world_co) for i in range(3)])
hi = Vector([max(v[i] for v in world_co) for i in range(3)])
target = (lo + hi) / 2
SCALE = max(body.dimensions) / 1.84  # the shark the studio was tuned on is 1.84 m long
scene["toy_target"] = list(target)
scene["toy_scale"] = SCALE
scene["toy_name"] = SPEC.get("name", "Toy")
scene["toy_wag"] = json.dumps(SPEC.get("wag", {}))
scene["toy_physics"] = json.dumps(SPEC.get("physics", {}))
scene["toy_blush"] = json.dumps(list(lin(COL["blush"])[:3]))

# ---------------- studio ----------------
CAM_OFF = Vector((2.50, -2.75, 0.43))
cam_loc = target + CAM_OFF * SCALE
fwd = target - cam_loc
yaw = math.atan2(fwd.y, fwd.x) - math.pi / 2
bm = bmesh.new()
prof = [(-30.0, 0.0)] + [(3.0 + 2.5 * math.sin(math.pi / 2 * i / 12), 2.5 * (1 - math.cos(math.pi / 2 * i / 12)))
                        for i in range(13)] + [(5.5, 30.0)]
rows = [[bm.verts.new((xw, py * SCALE, pz * SCALE)) for py, pz in prof] for xw in (-30.0, 30.0)]
for i in range(len(prof) - 1):
    bm.faces.new((rows[0][i], rows[1][i], rows[1][i + 1], rows[0][i + 1]))
cme = bpy.data.meshes.new("Cyc")
bm.to_mesh(cme)
bm.free()
cme.shade_smooth()
cyc = bpy.data.objects.new("Cyc", cme)
cyc.rotation_euler.z = yaw
coll.objects.link(cyc)
cme.materials.append(mat_simple("Backdrop", lin(SPEC.get("stage", {}).get("backdrop", "#F4F4F6")), 0.9, 0.2))

for name, rel, energy, size, colr in (("Key", (0.55, -2.8, 1.98), 1000, 1.8, (1, 0.97, 0.94)),
                                      ("Fill", (3.15, 0.8, 0.58), 110, 2.0, (0.92, 0.95, 1)),
                                      ("Rim", (-2.65, 1.8, 1.98), 650, 1.6, (1, 1, 1)),
                                      ("Top", (-0.05, 0, 3.38), 80, 3.0, (1, 1, 1))):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy, ld.color = energy * SCALE ** 2, colr
    ld.shape, ld.size, ld.size_y = "RECTANGLE", size * SCALE, size * SCALE * 0.7
    lo_ = bpy.data.objects.new(name, ld)
    lo_.location = target + Vector(rel) * SCALE
    lo_.rotation_euler = (target - lo_.location).to_track_quat("-Z", "Y").to_euler()
    coll.objects.link(lo_)

camd = bpy.data.cameras.new("Cam")
camd.lens = 62
camd.dof.use_dof, camd.dof.aperture_fstop = True, 5.6
cam = bpy.data.objects.new("Cam", camd)
cam.location = cam_loc
cam.rotation_euler = fwd.to_track_quat("-Z", "Y").to_euler()
camd.dof.focus_distance = (target + Vector((0.35 * SCALE, 0, 0)) - cam_loc).length
coll.objects.link(cam)
scene.camera = cam

w = bpy.data.worlds.new("World")
scene.world = w
bg = next(nd for nd in w.node_tree.nodes if nd.type == "BACKGROUND")
bg.inputs["Color"].default_value, bg.inputs["Strength"].default_value = (0.70, 0.72, 0.76, 1), 0.18
scene.render.engine = "CYCLES"
try:
    scene.view_settings.view_transform, scene.view_settings.look = "Khronos PBR Neutral", "None"
    scene.view_settings.exposure = SPEC.get("stage", {}).get("exposure", -1.5)  # the studio lights are hot: keeps colours rich
except TypeError as e:
    print("colour management:", e)

bpy.ops.wm.save_as_mainfile(filepath=OUT)
tris = sum(len(p.vertices) - 2 for p in me.polygons)
print("@@JSON@@" + json.dumps({"tris": tris, "dims_m": [round(v, 3) for v in body.dimensions],
                               "parts": len(SPEC.get("parts", [])), "out": OUT}))
