# ESEnv USDZ (Isaac Sim export) -> baked web room for this site (written to ../rooms/<id>.glb):
# one joined mesh, one "Atlas" UV, baked colour atlas (AgX) + ORM (G=rough, B=metal) + equirect env panorama.
#
#   blender -b -P convert.py -- SCENE.usdz ROOM_ID [--stage prep|bake|all] [--open west|east|north|south]
#                                                   [--crop METRES] [--res 4096] [--irr_res RES/4] [--spp 128] [--tris 200000] [--outwards 1]
#
# Stages (each writes into scenes/esenv/work_<ROOM_ID>/):
#   prep  import, fix materials, cut to a diorama, window backdrop, decimate, re-centre  -> prep.blend, look.png
#   bake  pano, join + UV atlas, irradiance/albedo/emission bake, OIDN, ORM, export     -> rooms/<id>.glb ...
#   all   both (default)
# Then: <id>_lo.glb and <id>_lo2.glb via make_room_lo.py (commands in HANDOFF.md).
import bpy, bmesh, sys, os, math, time, json, re, zipfile
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

T0 = time.time()
HERE = os.path.dirname(os.path.abspath(__file__))
ROOMS = os.path.abspath(os.path.join(HERE, "..", "rooms"))
argv = sys.argv[sys.argv.index("--") + 1:]
SRC, RID = os.path.abspath(argv[0]), argv[1]
OPT = {}
i = 2
while i < len(argv):
    OPT[argv[i].lstrip("-")] = argv[i + 1]
    i += 2
STAGE = OPT.get("stage", "all")
WORK = os.path.join(HERE, f"work_{RID}")
os.makedirs(WORK, exist_ok=True)
TEX = os.path.join(WORK, "tex")
os.makedirs(TEX, exist_ok=True)

NOM_X, NOM_Z, NOM_H = 7.0, 6.0, 2.85          # nominal envelope (glTF x width, z depth, y height)
TARGET_TRIS = int(OPT.get("tris", 200000))
OUTWARDS = int(OPT.get("outwards", 0))    # 1: turn faces seen from behind outwards (face_outwards); per room, checked by eye
BAKE_RES = int(OPT.get("res", 4096))
ORM_RES = BAKE_RES // 2
SPP = int(OPT.get("spp", 128))
K_AREA = float(OPT.get("karea", 0.006))        # Isaac light intensities come in far too strong
K_SUN = float(OPT.get("ksun", 0.001))
K_SKY = float(OPT.get("ksky", 1.0))            # window backdrop emission multiplier
EXPOSURE = float(OPT.get("exp", 0.0))
LOOK = OPT.get("look", "AgX - Base Contrast")
LOGF = open(os.path.join(WORK, f"convert_{STAGE}.log"), "a")


def log(*a):
    s = f"[{time.time() - T0:7.1f}s] " + " ".join(str(x) for x in a)
    print(s, flush=True)
    LOGF.write(s + "\n")
    LOGF.flush()


def setup_render(scene):
    scene.render.engine = 'CYCLES'
    cy = scene.cycles
    dev = OPT.get("device", "CPU").upper()  # --device OPTIX (or CUDA) bakes on the GPU; CPU by default, the GPU may be shared
    if dev != 'CPU':
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = dev; prefs.get_devices()
        for d in prefs.devices:
            d.use = d.type == dev
        if not any(d.use for d in prefs.devices):
            log("no", dev, "device, baking on the CPU"); dev = 'CPU'
    cy.device = 'CPU' if dev == 'CPU' else 'GPU'
    scene.render.threads_mode = 'AUTO'
    cy.use_denoising = True
    cy.denoiser = 'OPENIMAGEDENOISE'
    cy.max_bounces = 8
    cy.diffuse_bounces = 4
    cy.glossy_bounces = 3
    cy.transmission_bounces = 4
    cy.sample_clamp_indirect = 6.0
    cy.light_sampling_threshold = 0.01
    cy.use_light_tree = True
    vs = scene.view_settings
    vs.view_transform = 'AgX'
    vs.look = LOOK
    vs.exposure = EXPOSURE
    vs.gamma = 1.0


def bbox_world(o):
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def ntris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


# ======================================================================================= PREP
ENVLIKE = re.compile(r"wall|floor|ceiling|window|glass|door|light|lamp|collision|proxy|bbox|bound", re.I)


def typed_source():
    """The file to import: a wrapper layer (work_<id>/typed.usda) that sublayers the source and repairs two things
    Blender's USD importer trips over.
    Typeless prims (`def "Geometry"` with no type) are skipped by the importer, and the meshes under one lose the
    transforms above it: in scene 11 the counters and wall cabinets landed in the middle of the room, in 17-21 chairs
    lost their seats. Every typeless group below the root becomes an Xform.
    Scenes 17-21 author no upAxis / metersPerUnit in any layer while their data is Z-up metres like the others; USD's
    fallback (Y-up, cm) would make the importer turn and shrink the typed groups. The wrapper states Z and 1 m."""
    from pxr import Usd, UsdGeom, Sdf
    st = Usd.Stage.Open(SRC)
    out = os.path.join(WORK, "typed.usda")
    if os.path.exists(out):
        os.remove(out)
    lay = Sdf.Layer.CreateNew(out)
    lay.subLayerPaths.append(SRC)
    root = st.GetRootLayer().pseudoRoot
    for k in ("upAxis", "metersPerUnit", "defaultPrim", "kilogramsPerUnit"):
        if root.HasInfo(k):
            lay.pseudoRoot.SetInfo(k, root.GetInfo(k))
    for k, v in (("upAxis", "Z"), ("metersPerUnit", 1.0)):
        if not any(l.pseudoRoot.HasInfo(k) for l in st.GetLayerStack()):
            lay.pseudoRoot.SetInfo(k, v)
    n = 0
    for p in st.Traverse():
        if p.GetPath().pathElementCount > 1 and not p.GetTypeName() and any(q != p and q.IsA(UsdGeom.Imageable) for q in Usd.PrimRange(p)):
            Sdf.CreatePrimInLayer(lay, p.GetPath()).typeName = "Xform"
            n += 1
    lay.Save()
    log("typeless groups made Xform", n)
    return out


OUT_DIRS = [Vector(v).normalized() for v in
            ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1),
             (1, 1, 0.6), (1, -1, 0.6), (-1, 1, 0.6), (-1, -1, 0.6), (1, 1, -0.6), (1, -1, -0.6), (-1, 1, -0.6), (-1, -1, -0.6))]
OUT_GRID = 60        # rays per half-width of the object, per direction
OUT_MAX = 2.5        # m: bigger objects are rooms and shells, whose faces rightly look inwards


def face_outwards(o):
    """Turn the faces an object shows the outside world back to front; returns how many (--outwards 1).

    es04's washer casings are two skins under a millimetre apart. Decimation moves faces further than that, so the
    skins cross, and turning faces back to "the nearest original face" picks either skin at random: half of what you
    see of a casing faced inwards. The bake lights a face from its front (grey casing) and the pages cull it as a
    back face. Rays from 14 sides: a face that is the first thing met more often from behind than from in front is
    reversed. A sheet seen equally from both sides is a tie and stays.
    """
    lo, hi = bbox_world(o)
    if max(hi - lo) > OUT_MAX:
        return 0
    bm = bmesh.new()
    bm.from_mesh(o.data)
    if not bm.faces:
        bm.free()
        return 0
    bm.faces.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm)
    pts = [Vector(c) for c in o.bound_box]
    cen = sum(pts, Vector()) / 8
    r = max((p - cen).length for p in pts) or 1e-6
    votes = {}
    for d in OUT_DIRS:
        u = d.orthogonal().normalized()
        v = d.cross(u)
        for i in range(-OUT_GRID, OUT_GRID + 1):
            for j in range(-OUT_GRID, OUT_GRID + 1):
                hit = tree.ray_cast(cen + (u * i + v * j) * (r / OUT_GRID) - d * (r * 1.5), d)
                if hit[0] is not None:
                    votes[hit[2]] = votes.get(hit[2], 0) + (1 if hit[1].dot(d) < 0 else -1)
    wrong = [bm.faces[i] for i, k in votes.items() if k < 0]
    if wrong:
        bmesh.ops.reverse_faces(bm, faces=wrong)
        bm.to_mesh(o.data)
    bm.free()
    return len(wrong)


SKIN_GAP = 0.002     # m: the two skins of a sheet-metal casing are under a millimetre apart
SKIN_MIN = 0.5       # m: smaller objects are left alone (folded towels are layers that close together too)


def drop_inner_skin(o):
    """Delete the inner skin of a double-skinned casing, before decimation; returns the faces removed (--outwards 1).

    Two skins 0.7 mm apart cross each other once decimated: the one behind shades the one in front (grey smudges in
    the bake) and neither side can be told apart afterwards. The inner skin is the one that has the other right
    behind it, back to back, and looks into the object's own inside.
    """
    lo, hi = bbox_world(o)
    if not SKIN_MIN < max(hi - lo) < OUT_MAX:
        return 0
    scale = o.matrix_world.median_scale or 1.0
    bm = bmesh.new()
    bm.from_mesh(o.data)
    tree = BVHTree.FromBMesh(bm)
    eps, gap = 1e-5 / scale, SKIN_GAP / scale
    inner = []
    for f in bm.faces:
        c = f.calc_center_median()
        behind = tree.ray_cast(c - f.normal * eps, -f.normal, gap)
        if behind[0] is None or behind[1].dot(f.normal) > -0.5:
            continue
        if tree.ray_cast(c + f.normal * gap, f.normal, 2.0 / scale)[0] is not None:
            inner.append(f)
    if inner:
        bmesh.ops.delete(bm, geom=inner, context='FACES')
        bm.to_mesh(o.data)
    bm.free()
    return len(inner)


def add_hidden_furniture():
    """Arena scenes (11, 13-16) hide parts of their furniture (cabinet doors and side panels, a refrigerator) with
    visibility=invisible; left out, countertops float over empty frames. Import once more with invisible prims and
    keep the extra furniture meshes. Invisible wall/floor/window variants stay out (they would double the shell)."""
    key = lambda o: (re.sub(r"\.\d{3}$", "", o.name), tuple(round(v, 2) for v in sum(bbox_world(o), Vector()) / 2))
    have = {key(o) for o in bpy.data.objects if o.type == 'MESH'}
    before = set(bpy.data.objects)
    bpy.ops.wm.usd_import(filepath=IMPORT_SRC, import_materials=True, import_textures_mode='IMPORT_COPY',
                          import_textures_dir=TEX, import_visible_only=False)
    new = [o for o in bpy.data.objects if o not in before]
    keep = [o for o in new if o.type == 'MESH' and key(o) not in have and not ENVLIKE.search(o.name)
            and not (o.parent and ENVLIKE.search(o.parent.name))]
    for o in keep:                                         # unparent in place before the imported empties go
        mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
    for o in new:
        if o not in keep:
            bpy.data.objects.remove(o)
    log("hidden furniture added", len(keep), sorted({re.sub(r"\.\d{3}$", "", o.name) for o in keep})[:30])


def stage_prep():
    from pxr import Usd, UsdGeom, UsdShade, Gf
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    _st = Usd.Stage.Open(SRC); ARENA = _st.GetPrimAtPath("/World/Arena").IsValid()   # before the import: afterwards the lookup fails
    global IMPORT_SRC
    IMPORT_SRC = typed_source()
    t = time.time()
    bpy.ops.wm.usd_import(filepath=IMPORT_SRC, import_materials=True, import_textures_mode='IMPORT_COPY',
                          import_textures_dir=TEX, import_visible_only=True, import_proxy=True)
    # proxy too, for any object that has nothing else; in the dataset proxies are collision hulls of objects that
    # also have render geometry, and those are dropped below (see RENDERED).
    if ARENA:
        add_hidden_furniture()
    TIMES = {"import": time.time() - t}
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    log("imported", len(meshes), "meshes", sum(ntris(o) for o in meshes), "tris")

    # ---------------------------------------------------------------- map Blender objects -> USD prims
    # (Blender keeps no prim path; match by prim name + world bbox centre)
    stage = Usd.Stage.Open(IMPORT_SRC)                            # the wrapper: its material bindings are the ones imported
    bbc = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_, UsdGeom.Tokens.render])
    bbp = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_, UsdGeom.Tokens.render, UsdGeom.Tokens.proxy])
    obj_of = lambda path: "/".join(str(path).split("/")[:4])      # /World/<group>/<object>
    RENDERED = set()                                              # objects with their own default/render geometry
    by_name = {}
    for prim in stage.Traverse():
        if not prim.IsA(UsdGeom.Gprim):
            continue
        im = UsdGeom.Imageable(prim)
        if im.ComputePurpose() != UsdGeom.Tokens.proxy and im.ComputeVisibility() != UsdGeom.Tokens.invisible:
            RENDERED.add(obj_of(prim.GetPath()))
        r = bbp.ComputeWorldBound(prim).ComputeAlignedRange()
        if r.IsEmpty():
            continue
        c = (r.GetMin() + r.GetMax()) / 2
        by_name.setdefault(prim.GetName(), []).append((prim, Vector((c[0], c[1], c[2]))))
    PATH = {}
    for o in meshes:
        base = re.sub(r"\.\d{3}$", "", o.name)
        cands = by_name.get(base) or []
        lo, hi = bbox_world(o)
        c = (lo + hi) / 2
        best = min(cands, key=lambda pc: (pc[1] - c).length, default=None)
        if best is not None and (best[1] - c).length < 0.05:
            PATH[o.name] = best[0]
    log("matched", len(PATH), "of", len(meshes), "objects to USD prims")

    # ---------------------------------------------------------------- materials Blender skipped
    # Blender's USD importer ignores material bindings on implicit shapes (Cube/Cylinder prims): racks, posts,
    # mullions, legs, the ceiling ... all came in white. Rebuild them from the bound UsdPreviewSurface.
    zf = zipfile.ZipFile(SRC)
    znames = set(zf.namelist())
    MAT_CACHE = {}

    def fill_empty(img):
        """Some assets ship their colour texture as a baked atlas on black (es03's woven armchairs and sofa). Decimation
        moves UVs off the islands onto that black, which bakes in as black scribbles along every edge: give the empty
        texels the colour of the nearest painted ones (pull-push, as make_room_lo.py does for our own atlas)."""
        w, h = img.size
        if w != h or w < 256 or w & (w - 1):
            return
        px = np.empty(w * h * 4, np.float32); img.pixels.foreach_get(px)
        rgb = px.reshape(h, w, 4)[:, :, :3]
        cover = (rgb.max(2) > 0.004).astype(np.float32)[:, :, None]
        if not 0.2 < cover.mean() < 0.9:                 # whole black (a screen) or barely any: leave it
            return
        levels = [(rgb * cover, cover)]
        while levels[-1][0].shape[0] > 1:
            c, k = levels[-1]
            s4 = lambda a: a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]
            levels.append((s4(c), s4(k)))
        c, k = levels[-1]; up = c / np.maximum(k, 1e-6)
        for c, k in reversed(levels[:-1]):
            up = np.where(k > 0, c / np.maximum(k, 1e-6), up.repeat(2, 0).repeat(2, 1))
        rgb[:] = up
        img.pixels.foreach_set(px)
        # the bake must see the filled pixels, not the file: write them out and point the image there
        img.filepath_raw = os.path.join(TEX, 'filled_' + re.sub(r'\W', '_', img.name) + '.png')
        img.file_format = 'PNG'
        img.save()
        FILLED.append(img.name)

    FILLED = []

    def tex_image(asset, colorspace):
        p = asset.path if hasattr(asset, "path") else str(asset)
        p = p.lstrip("./")
        if p not in znames:
            return None
        dst = os.path.join(TEX, os.path.basename(p))
        if not os.path.exists(dst):
            with open(dst, "wb") as f:
                f.write(zf.read(p))
        fresh = not any(i.filepath == dst for i in bpy.data.images)
        img = bpy.data.images.load(dst, check_existing=True)
        img.colorspace_settings.name = 'sRGB' if colorspace == 'sRGB' else 'Non-Color'
        if fresh and colorspace == 'sRGB':
            fill_empty(img)
        return img

    def build_material(mat_prim):
        key = str(mat_prim.GetPath())
        if key in MAT_CACHE:
            return MAT_CACHE[key]
        um = UsdShade.Material(mat_prim)
        surf = um.ComputeSurfaceSource()[0]
        m = bpy.data.materials.new("usd_" + mat_prim.GetName())
        m.use_nodes = True
        nt = m.node_tree
        b = nt.nodes["Principled BSDF"]
        MAT_CACHE[key] = m
        if not surf or surf.GetIdAttr().Get() != "UsdPreviewSurface":
            return m
        uvn = nt.nodes.new("ShaderNodeUVMap")
        uvn.uv_map = "st"
        tex_nodes = {}

        def texnode(sh):
            k = str(sh.GetPath())
            if k in tex_nodes:
                return tex_nodes[k]
            fa = sh.GetInput("file")
            cs = sh.GetInput("sourceColorSpace")
            img = tex_image(fa.Get(), cs.Get() if cs else "auto") if fa else None
            if img is None:
                tex_nodes[k] = None
                return None
            tn = nt.nodes.new("ShaderNodeTexImage")
            tn.image = img
            vec = uvn.outputs[0]
            st_in = sh.GetInput("st")
            if st_in and st_in.HasConnectedSource():
                src = UsdShade.Shader(st_in.GetConnectedSources()[0][0].source.GetPrim())
                if src.GetIdAttr().Get() == "UsdTransform2d":
                    mp = nt.nodes.new("ShaderNodeMapping")
                    sc = src.GetInput("scale").Get() if src.GetInput("scale") else None
                    ro = src.GetInput("rotation").Get() if src.GetInput("rotation") else None
                    tr = src.GetInput("translation").Get() if src.GetInput("translation") else None
                    if sc is not None:
                        mp.inputs["Scale"].default_value = (sc[0], sc[1], 1)
                    if ro is not None:
                        mp.inputs["Rotation"].default_value = (0, 0, math.radians(ro))
                    if tr is not None:
                        mp.inputs["Location"].default_value = (tr[0], tr[1], 0)
                    nt.links.new(vec, mp.inputs[0])
                    vec = mp.outputs[0]
            nt.links.new(vec, tn.inputs[0])
            sep = nt.nodes.new("ShaderNodeSeparateColor")
            nt.links.new(tn.outputs["Color"], sep.inputs[0])
            tex_nodes[k] = (tn, sep)
            return tex_nodes[k]

        def wire(name, target, is_color):
            inp = surf.GetInput(name)
            if not inp:
                return False
            if inp.HasConnectedSource():
                info = inp.GetConnectedSources()[0][0]
                tnp = texnode(info.source)
                if tnp:
                    tn, sep = tnp
                    ch = info.sourceName
                    if is_color:
                        nt.links.new(tn.outputs["Color"], target)
                    else:
                        nt.links.new(sep.outputs[{"r": 0, "g": 1, "b": 2}.get(ch, 0)] if ch in "rgb" else tn.outputs["Alpha"], target)
                    return True
            v = inp.Get()
            if v is None:
                return False
            if is_color:
                target.default_value = (v[0], v[1], v[2], 1.0)
            else:
                target.default_value = float(v)
            return True

        wire("diffuseColor", b.inputs["Base Color"], True)
        wire("metallic", b.inputs["Metallic"], False)
        wire("roughness", b.inputs["Roughness"], False)
        if surf.GetInput("emissiveColor") and wire("emissiveColor", b.inputs["Emission Color"], True):
            ec = b.inputs["Emission Color"]
            if ec.is_linked or max(ec.default_value[:3]) > 0:
                b.inputs["Emission Strength"].default_value = 1.0
        op = surf.GetInput("opacity")
        if op and op.Get() is not None and op.Get() < 0.99:
            b.inputs["Alpha"].default_value = float(op.Get())
        ni = surf.GetInput("normal")
        if ni and ni.HasConnectedSource():
            tnp = texnode(ni.GetConnectedSources()[0][0].source)
            if tnp:
                nm = nt.nodes.new("ShaderNodeNormalMap")
                nm.inputs["Strength"].default_value = 0.6
                nt.links.new(tnp[0].outputs["Color"], nm.inputs["Color"])
                nt.links.new(nm.outputs[0], b.inputs["Normal"])
        return m

    fixed = 0
    for o in meshes:
        # keep a material only if it can render: Blender 5's USD import can leave one with an empty node tree
        # (ESEnv-2k scene_12's floor), which Cycles draws black
        if any(s.material and s.material.node_tree and any(n.type == 'BSDF_PRINCIPLED' for n in s.material.node_tree.nodes)
               for s in o.material_slots):
            continue
        prim = PATH.get(o.name)
        if prim is None:
            continue
        mp, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()
        if not mp:
            continue
        m = build_material(mp.GetPrim())
        o.data.materials.clear()
        o.data.materials.append(m)
        fixed += 1
    log("materials rebuilt for", fixed, "implicit-shape objects from", len(MAT_CACHE), "USD materials")
    # what is still unrenderable had no USD binding to rebuild from: a neutral plaster rather than black
    fallback = None
    for o in meshes:
        if any(s.material and s.material.node_tree and any(n.type == 'BSDF_PRINCIPLED' for n in s.material.node_tree.nodes)
               for s in o.material_slots):
            continue
        if fallback is None:
            fallback = bpy.data.materials.new("Fallback")
            fallback.use_nodes = True
            fallback.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.75, 0.73, 0.7, 1)
        o.data.materials.clear()
        o.data.materials.append(fallback)
        fixed += 1

    # Some assets keep their colour texture only in the Isaac (MDL) graph and their UsdPreviewSurface is a flat
    # grey (scene_05's conference table). Take the texture from the MDL graph for those.
    def mdl_texture(mat_prim):
        for sh in Usd.PrimRange(mat_prim):
            if sh.GetTypeName() != "Shader":
                continue
            s_ = UsdShade.Shader(sh)
            i = s_.GetInput("diffuse_texture")                       # OmniPBR
            if i and not i.HasConnectedSource() and i.Get() is not None:
                img = tex_image(i.Get(), "sRGB")
                if img:
                    return img
            i = s_.GetInput("base_color_texture")                    # gltf/pbr: a lookup shader holds the file
            if i and i.HasConnectedSource():
                t = UsdShade.Shader(i.GetConnectedSources()[0][0].source.GetPrim()).GetInput("texture")
                if t and t.Get() is not None:
                    img = tex_image(t.Get(), "sRGB")
                    if img:
                        return img
        return None

    MDL_CACHE = {}
    mdl_fixed = 0
    for o in meshes:
        prim = PATH.get(o.name)
        if prim is None or len(o.material_slots) != 1 or not o.material_slots[0].material:
            continue
        m = o.material_slots[0].material
        b = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None) if m.use_nodes else None
        if b is None or b.inputs["Base Color"].is_linked:
            continue
        mp, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()
        if not mp:
            continue
        key = str(mp.GetPath())
        if key not in MDL_CACHE:
            img = mdl_texture(mp.GetPrim())
            m2 = None
            if img:
                m2 = m.copy()
                tn = m2.node_tree.nodes.new("ShaderNodeTexImage")
                tn.image = img
                b2 = next(n for n in m2.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
                m2.node_tree.links.new(tn.outputs["Color"], b2.inputs["Base Color"])
            MDL_CACHE[key] = m2
        if MDL_CACHE[key]:
            o.material_slots[0].material = MDL_CACHE[key]
            mdl_fixed += 1
    for m in bpy.data.materials:                     # the USD importer's own materials too, not only the rebuilt ones
        bsdf = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None) if m.use_nodes else None
        link = bsdf.inputs["Base Color"].links[0] if bsdf and bsdf.inputs["Base Color"].is_linked else None
        img = link.from_node.image if link and link.from_node.type == 'TEX_IMAGE' else None
        if img and img.name not in FILLED and img.size[0]:
            fill_empty(img)
    log("colour textures on black filled at the edges:", len(FILLED), FILLED[:6])
    if OPT.get("normalmaps", "1") == "0":            # --normalmaps 0: bake without them
        cut_n = 0
        for m in bpy.data.materials:
            for n in (m.node_tree.nodes if m.use_nodes else []):
                if n.type == 'BSDF_PRINCIPLED' and n.inputs["Normal"].is_linked:
                    m.node_tree.links.remove(n.inputs["Normal"].links[0]); cut_n += 1
        log("normal maps left out:", cut_n)
    log("colour texture taken from the MDL graph for", mdl_fixed, "objects,", sum(1 for v in MDL_CACHE.values() if v), "materials")

    # ---------------------------------------------------------------- room envelope
    def ppath(o):
        p = PATH.get(o.name)
        return str(p.GetPath()) if p else ""

    # Floor and ceiling are looked up in the USD stage, not by Blender object name: scenes differ in whether
    # "Floor" is the mesh itself (scene_01) or an Xform around it (scene_03).
    best = None
    for prim in stage.Traverse():
        n = prim.GetName().lower()
        if n != "floor" and not (n.startswith("shell__") and n.endswith("_floor")):   # classroom/game room: /World/Shell__exp_room0_floor
            continue
        r = bbc.ComputeWorldBound(prim).ComputeAlignedRange()
        if r.IsEmpty():
            continue
        area = (r.GetMax()[0] - r.GetMin()[0]) * (r.GetMax()[1] - r.GetMin()[1])
        if area < 4:                       # a "floor" inside a piece of furniture (es17's recycling bin)
            continue
        if best is None or area > best[0]:
            best = (area, prim, r)
    shell = stage.GetPrimAtPath("/World/Shell")
    if not best and shell:                 # home-style stages (es17): /World/Shell holds walls, ceilings; the floor is a variant
        r = bbc.ComputeWorldBound(shell).ComputeAlignedRange()
        vf = stage.GetPrimAtPath("/World/VariantFloors")
        vr = bbc.ComputeWorldBound(vf).ComputeAlignedRange() if vf else None
        fz = vr.GetMax()[2] if vr and not vr.IsEmpty() else r.GetMin()[2]
        lo, hi = r.GetMin(), r.GetMax()
        best = (0, shell, Gf.Range3d(Gf.Vec3d(lo[0], lo[1], fz), Gf.Vec3d(hi[0], hi[1], fz)))
        room_root = "/World/Shell"
    assert best, "no Floor prim in the stage"
    if best[1] != shell:
        room_root = str(best[1].GetPath().GetParentPath())   # e.g. /World/Room
    flo, fhi = Vector(tuple(best[2].GetMin())), Vector(tuple(best[2].GetMax()))
    SHELL = best[1].GetName().lower().startswith("shell__")     # shell parts sit loose under /World beside the furniture
    ENV = [o for o in meshes if ("/Shell__" in ppath(o) if SHELL else ppath(o).startswith(room_root + "/"))]
    IX0, IY0, IX1, IY1 = flo.x, flo.y, fhi.x, fhi.y      # interior = floor slab
    FZ = fhi.z
    # any depth: ESEnv-2k scenes nest it (task_0/recessed_ceiling/Geometry/ceiling)
    cz = [bbc.ComputeWorldBound(c).ComputeAlignedRange() for c in Usd.PrimRange(stage.GetPrimAtPath(room_root))
          if c.GetName().lower() in ("ceiling", "ceilings") or (SHELL and c.GetName().lower().startswith("shell__") and c.GetName().lower().endswith("_ceiling"))]
    cz = [r.GetMin()[2] for r in cz if not r.IsEmpty()]
    H = (min(cz) if cz else FZ + 2.8) - FZ
    log("room", room_root, "interior x", round(IX0, 3), round(IX1, 3), "y", round(IY0, 3), round(IY1, 3),
        "height", round(H, 3), "envelope objects", [o.name for o in ENV])

    def inside(c, m=0.3):
        return IX0 - m < c.x < IX1 + m and IY0 - m < c.y < IY1 + m and FZ - m < c.z < FZ + H + m

    # ---------------------------------------------------------------- lights + world
    lights = [o for o in bpy.data.objects if o.type == 'LIGHT']
    for l in lights:
        l.data.energy *= K_SUN if l.data.type == 'SUN' else K_AREA
        if l.data.type == 'SUN':
            d = l.matrix_world.to_3x3() @ Vector((0, 0, -1))
            log("sun direction", tuple(round(v, 2) for v in d), "angle", round(math.degrees(l.data.angle), 1))
    fill = float(OPT.get("fill", 0))         # --fill W: Arena scenes (13-16) ship with one weak lamp or none; add a ceiling panel
    if fill > 0:
        ld = bpy.data.lights.new("fill_ceiling", 'AREA')
        ld.shape, ld.size, ld.size_y = 'RECTANGLE', 0.6 * (IX1 - IX0), 0.6 * (IY1 - IY0)
        ld.energy, ld.color = fill, (1.0, 0.96, 0.9)
        lo = bpy.data.objects.new("fill_ceiling", ld)
        lo.location = ((IX0 + IX1) / 2, (IY0 + IY1) / 2, FZ + H - 0.05)   # area lights shine down -z
        scene.collection.objects.link(lo)
        lights.append(lo)
    log("lights", [(l.name, l.data.type, round(l.data.energy, 1)) for l in lights])
    w = bpy.data.worlds.new("World")
    scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0, 0, 0, 1)
    setup_render(scene)

    # ---------------------------------------------------------------- window panes and the view outside
    def mat_alpha(o):
        a = 1.0
        for s in o.material_slots:
            m = s.material
            if m and m.use_nodes:
                b = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
                if b:
                    a = min(a, b.inputs["Alpha"].default_value if not b.inputs["Alpha"].is_linked else 1.0,
                            1.0 - b.inputs["Transmission Weight"].default_value)
        return a

    panes = []
    for o in meshes:
        lo, hi = bbox_world(o)
        c, d = (lo + hi) / 2, hi - lo
        if not inside(c) or max(d) < 0.6 or min(d) > 0.05:
            continue
        if "glass" in o.name.lower() or mat_alpha(o) < 0.4:
            panes.append(o)
    def sprawls(o):                        # much larger than the room (ground plane, city ring): not part of it
        lo, hi = bbox_world(o)
        return o not in ENV and (hi.x - lo.x > (IX1 - IX0) + 2 or hi.y - lo.y > (IY1 - IY0) + 2)

    exterior = [o for o in meshes if o not in panes and (not inside((bbox_world(o)[0] + bbox_world(o)[1]) / 2)
                                                        or "/Exterior/" in ppath(o) or sprawls(o))]
    log("window panes", [p.name for p in panes], "exterior objects", len(exterior))

    room_c = Vector(((IX0 + IX1) / 2, (IY0 + IY1) / 2, FZ + H / 2))
    backdrops = []
    for k, p in enumerate(panes):
        lo, hi = bbox_world(p)
        c, d = (lo + hi) / 2, hi - lo
        ax = min(range(3), key=lambda i: d[i])            # pane normal axis (x or y)
        n = Vector((0, 0, 0))
        n[ax] = 1.0 if c[ax] > room_c[ax] else -1.0
        u = Vector((0, 0, 1)).cross(n).normalized()       # horizontal along the wall
        PAD, OUT_D = 0.6, 0.35
        half_w = abs(d.dot(u)) / 2 + PAD
        z0, z1 = lo.z - 0.45, hi.z + 0.45
        plane_c = Vector((c.x, c.y, (z0 + z1) / 2)) + n * OUT_D
        dist_in = abs((c - room_c)[ax]) + OUT_D
        eye = plane_c - n * dist_in
        cam = bpy.data.objects.new(f"WinCam{k}", bpy.data.cameras.new(f"WinCam{k}"))
        scene.collection.objects.link(cam)
        cam.location = eye
        cam.rotation_euler = n.to_track_quat('-Z', 'Y').to_euler()
        cam.data.sensor_fit = 'HORIZONTAL'
        cam.data.angle = 2 * math.atan(half_w / dist_in)
        cam.data.clip_start = dist_in - 0.05
        cam.data.clip_end = 2000
        rx = 2048
        ry = max(64, int(round(rx * (z1 - z0) / (2 * half_w))))
        scene.render.resolution_x, scene.render.resolution_y = rx, ry
        scene.render.resolution_percentage = 100
        # only the outside world renders
        keep = set(exterior)
        hid = []
        for o in bpy.data.objects:
            if o.type == 'MESH' and o not in keep and not o.hide_render:
                o.hide_render = True
                hid.append(o)
        scene.camera = cam
        scene.cycles.samples = 48
        scene.view_settings.view_transform = 'Standard'
        scene.view_settings.look = 'None'
        scene.view_settings.exposure = 0.0
        scene.render.image_settings.file_format = 'OPEN_EXR'
        scene.render.image_settings.color_depth = '32'
        outp = os.path.join(WORK, f"window_view{k}.exr")
        scene.render.filepath = outp
        t = time.time()
        bpy.ops.render.render(write_still=True)
        TIMES[f"window_view{k}"] = time.time() - t
        for o in hid:
            o.hide_render = False
        setup_render(scene)
        bpy.data.objects.remove(cam)
        # emissive backdrop just outside the opening, projected so it lines up from the room centre
        bm = bmesh.new()
        corners = [plane_c - u * half_w + Vector((0, 0, z0 - plane_c.z)), plane_c + u * half_w + Vector((0, 0, z0 - plane_c.z)),
                   plane_c + u * half_w + Vector((0, 0, z1 - plane_c.z)), plane_c - u * half_w + Vector((0, 0, z1 - plane_c.z))]
        vs_ = [bm.verts.new(v) for v in corners]
        f = bm.faces.new(vs_)
        bm.normal_update()
        if f.normal.dot(-n) < 0:
            f.normal_flip()
        uvl = bm.loops.layers.uv.new("st")
        # camera looks along n with u to its right: image x follows u from the camera's view
        for lp in f.loops:
            q = lp.vert.co - plane_c
            lp[uvl].uv = (q.dot(u) / (2 * half_w) + 0.5, (q.z) / (z1 - z0) + 0.5)
        me = bpy.data.meshes.new(f"WindowBackdrop{k}")
        bm.to_mesh(me)
        bm.free()
        bo = bpy.data.objects.new(f"WindowBackdrop{k}", me)
        scene.collection.objects.link(bo)
        m = bpy.data.materials.new(f"WindowBackdrop{k}")
        m.use_nodes = True
        nt = m.node_tree
        b = nt.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (0, 0, 0, 1)
        b.inputs["Specular IOR Level"].default_value = 0.0
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = bpy.data.images.load(outp)
        tn.image.colorspace_settings.name = 'Linear Rec.709'
        tn.extension = 'EXTEND'
        nt.links.new(tn.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = K_SKY
        m["sky"] = True
        me.materials.append(m)
        bo.visible_shadow = False      # sunlight still comes in through the opening
        bo["backdrop"] = True
        backdrops.append(bo)
    log("window backdrops", [b.name for b in backdrops], "outside view render s",
        round(sum(v for k_, v in TIMES.items() if k_.startswith("window")), 1))

    # ---------------------------------------------------------------- choose the open side
    cams = {c.name.lower(): c for c in bpy.data.objects if c.type == 'CAMERA'}
    ov = cams.get("overview") or next(iter(cams.values()), None)
    if ov is None:                         # scenes 11+ ship without cameras: a stand-in looking north from the room's south side
        ov = bpy.data.objects.new("overview", bpy.data.cameras.new("overview")); bpy.context.scene.collection.objects.link(ov)
        ov.location = ((IX0 + IX1) / 2, IY0 - 1.0, 1.6); ov.rotation_euler = (math.radians(90), 0, 0); bpy.context.view_layer.update()   # outside: the crop then falls on the wall
    fwd = ov.matrix_world.to_3x3() @ Vector((0, 0, -1))
    side = OPT.get("open")
    CUT = side != "none"                   # --open none keeps all four walls (the site's viewer hides walls itself)
    if not side or not CUT:
        side = ("west" if fwd.x > 0 else "east") if abs(fwd.x) >= abs(fwd.y) else ("south" if fwd.y > 0 else "north")
    AX, SGN = {"west": (0, -1), "east": (0, 1), "south": (1, -1), "north": (1, 1)}[side]
    wall_coord = (IX0, IX1, IY0, IY1)[AX * 2 + (1 if SGN > 0 else 0)]
    camc = ov.matrix_world.translation[AX]
    crop = float(OPT["crop"]) if "crop" in OPT else (camc - SGN * 0.05 if (camc - wall_coord) * SGN < 0 else wall_coord - SGN * (0.35 if room_root == "/World/Shell" else 0.03))
    # 3 cm in: a zero-thickness wall on the line must go too; /World/Shell homes measure from the walls' outer face
    if not CUT:
        crop = wall_coord + SGN * 1e6      # nothing lies beyond it
    log("overview cam", tuple(round(v, 2) for v in ov.matrix_world.translation), "fwd", tuple(round(v, 2) for v in fwd),
        "-> open side", side, "crop at", AX and "y" or "x", "=", round(crop, 3))

    def beyond(v):                         # True if coordinate v lies on the removed (open) side of the crop
        return (v - crop) * SGN > 0

    # ---------------------------------------------------------------- delete: exterior, glass, helpers, open side
    dead = set(exterior) | set(panes)
    for o in meshes:
        n_ = o.name.lower()
        if "collision" in n_ or "collider" in n_ or "proxy" in n_:
            dead.add(o)
        prim = PATH.get(o.name)
        if prim is not None:
            pur = UsdGeom.Imageable(prim).ComputePurpose()
            if pur == UsdGeom.Tokens.guide or (pur == UsdGeom.Tokens.proxy and obj_of(prim.GetPath()) in RENDERED):
                dead.add(o)
    # An object made of several meshes (a trolley: frame, shelves, wheels) stays or goes as one, by the centre of the
    # whole object; decided mesh by mesh, the cut left half a trolley with its boxes in the air. Only for objects under
    # 3 m: a larger "object" is a group of furniture, or part of the room.
    whole = {}
    groups = {}
    for o in meshes:
        prim = PATH.get(o.name)
        if o not in dead and o not in ENV and prim is not None:
            groups.setdefault(obj_of(prim.GetPath()), []).append(o)
    for g, os_ in groups.items():
        boxes = [bbox_world(o) for o in os_]
        glo = Vector([min(b[0][i] for b in boxes) for i in range(3)]); ghi = Vector([max(b[1][i] for b in boxes) for i in range(3)])
        if len(os_) > 1 and max(ghi - glo) < 3.0 and beyond(glo[AX]) != beyond(ghi[AX]):
            for o in os_:
                whole[o] = not beyond((glo[AX] + ghi[AX]) / 2)
    log("objects across the cut kept / removed whole", len({obj_of(PATH[o.name].GetPath()) for o, k in whole.items() if k}),
        len({obj_of(PATH[o.name].GetPath()) for o, k in whole.items() if not k}))
    straddle = []
    for o in meshes:
        if o in dead:
            continue
        if o in whole:
            if not whole[o]:
                dead.add(o)
            continue
        lo, hi = bbox_world(o)
        c = (lo + hi) / 2
        a, b_ = lo[AX], hi[AX]
        if beyond(a) and beyond(b_):
            dead.add(o)                    # wholly on the open side (incl. that wall)
        elif beyond(a) != beyond(b_):
            big = max(hi - lo) > 1.5 or o in ENV
            if big:
                straddle.append(o)
            elif beyond(c[AX]):
                dead.add(o)
    if not CUT:
        straddle = []
    if OPT.get("trim", "0") == "1":
        # --trim 1, for an orbiting viewer that hides the ceiling and the near walls: skirting boards would stay
        # behind as dark lines along the floor edge, and ceiling-mounted light panels as plates floating in the air
        for o in meshes:
            if o in dead or o in ENV:
                continue
            lo, hi = bbox_world(o)
            d = hi - lo
            if lo.z > FZ + H - 0.15:
                dead.add(o)
            elif hi.z < FZ + 0.25 and (
                    (d.x < 0.08 and d.y > 1.0 and (abs(lo.x - IX0) < 0.08 or abs(hi.x - IX1) < 0.08)) or
                    (d.y < 0.08 and d.x > 1.0 and (abs(lo.y - IY0) < 0.08 or abs(hi.y - IY1) < 0.08))):
                dead.add(o)
    log("removing", len(dead), "objects; bisecting", [o.name for o in straddle])
    ENV = [o for o in ENV if o not in dead]          # removed objects must not be touched again
    for o in dead:
        bpy.data.objects.remove(o)
    for l in [o for o in bpy.data.objects if o.type == 'CAMERA' and o != ov]:
        bpy.data.objects.remove(l)

    # flatten hierarchy (keep world transforms), drop empties
    for o in list(bpy.data.objects):
        if o.parent:
            mw = o.matrix_world.copy()
            o.parent = None
            o.matrix_world = mw
    for o in [o for o in bpy.data.objects if o.type == 'EMPTY']:
        bpy.data.objects.remove(o)
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    # own the mesh data (instances may share it) - needed for bisect / decimate / transforms
    seen = set()
    for o in meshes:
        if o.data.users > 1 or o.data.name in seen:
            o.data = o.data.copy()
        seen.add(o.data.name)

    def cut(o):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        mw = o.matrix_world
        bm.transform(mw)
        no = Vector((0, 0, 0))
        no[AX] = SGN
        co = Vector((0, 0, 0))
        co[AX] = crop
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no, clear_outer=True, clear_inner=False)
        bm.transform(mw.inverted())
        bm.to_mesh(o.data)
        bm.free()

    for o in straddle:
        if o.name in bpy.data.objects:
            cut(o)

    # envelope: keep only the room-facing skin (like the kitchen's single-sided walls); outer faces would
    # show around the diorama and block the open top in the lattice
    EPS = 0.01
    for o in ENV:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        mw = o.matrix_world
        bm.transform(mw)
        bm.normal_update()
        kill = []
        for f in bm.faces:
            c = f.calc_center_median()
            nrm = f.normal
            outer = ((nrm.x > 0.9 and c.x > IX1 + EPS) or (nrm.x < -0.9 and c.x < IX0 - EPS) or
                     (nrm.y > 0.9 and c.y > IY1 + EPS) or (nrm.y < -0.9 and c.y < IY0 - EPS) or
                     (nrm.z < -0.9 and c.z < FZ - EPS) or (nrm.z > 0.9 and c.z > FZ + H + EPS) or
                     c.z < FZ - EPS or                     # floor slab sides: unlit, they bake black
                     (nrm.z < -0.9 and c.z < FZ + EPS))    # wall undersides: a dark line once the viewer hides the wall
            if outer:
                kill.append(f)
        bmesh.ops.delete(bm, geom=kill, context='FACES')
        bm.transform(mw.inverted())
        bm.to_mesh(o.data)
        bm.free()

    # a wall modelled as one face looking out (es12's south wall, the one with the door) is invisible from inside and bakes
    # its light from the street: where a side has (almost) no room-facing skin, turn its outward faces round
    PLANE = 0.06
    def side_of(c, nrm):
        for k, ax, edge, sgn in (('x0', 0, IX0, -1), ('x1', 0, IX1, 1), ('y0', 1, IY0, -1), ('y1', 1, IY1, 1)):
            if abs(c[ax] - edge) < PLANE and abs(nrm[ax]) > 0.9 and FZ - EPS < c.z < FZ + H + EPS:
                return k, nrm[ax] * sgn > 0           # (side, faces out)
        return None, False
    skin = {}
    for o in ENV:
        n3 = o.matrix_world.to_3x3()
        for f in o.data.polygons:
            k, out = side_of(o.matrix_world @ f.center, (n3 @ f.normal).normalized())
            if k:
                skin.setdefault(k, [0.0, 0.0])[out] += f.area
    turn = {k for k, (inn, out) in skin.items() if out > 1.0 and inn < 0.2 * out}
    if turn:
        print("outward-only walls turned to face the room:", sorted(turn), flush=True)
        for o in ENV:
            bm = bmesh.new(); bm.from_mesh(o.data); mw = o.matrix_world; bm.transform(mw); bm.normal_update()
            flip = [f for f in bm.faces if (lambda kv: kv[0] in turn and kv[1])(side_of(f.calc_center_median(), f.normal))]
            if flip:
                bmesh.ops.reverse_faces(bm, faces=flip)
            bm.transform(mw.inverted()); bm.to_mesh(o.data); bm.free()

    # ceiling luminaires: thin emissive panels at the area lights (seen by the camera, invisible to other rays)
    lum_m = bpy.data.materials.new("Luminaire")
    lum_m.use_nodes = True
    lb = lum_m.node_tree.nodes["Principled BSDF"]
    lb.inputs["Base Color"].default_value = (0.9, 0.9, 0.9, 1)
    lb.inputs["Emission Color"].default_value = (1.0, 0.97, 0.92, 1)
    lb.inputs["Emission Strength"].default_value = float(OPT.get("klum", 6.0))
    lum_m["emit_only"] = True
    for l in [o for o in bpy.data.objects if o.type == 'LIGHT' and o.data.type == 'AREA']:
        p = l.matrix_world.translation
        if beyond(p[AX]) or l.data.energy <= 0:
            continue
        sx = l.data.size * l.matrix_world.to_scale().x
        sy = (l.data.size_y if l.data.shape in ('RECTANGLE', 'ELLIPSE') else l.data.size) * l.matrix_world.to_scale().y
        if sx * sy > 1.6:            # big diffuse fill lights stay invisible
            continue
        bm = bmesh.new()
        z = FZ + H - 0.004
        f = bm.faces.new([bm.verts.new((p.x + dx * sx / 2, p.y + dy * sy / 2, z)) for dx, dy in ((-1, -1), (-1, 1), (1, 1), (1, -1))])
        bm.normal_update()
        if f.normal.z > 0:
            f.normal_flip()
        me = bpy.data.meshes.new("Luminaire")
        bm.to_mesh(me)
        bm.free()
        lo_ = bpy.data.objects.new("Luminaire", me)
        scene.collection.objects.link(lo_)
        me.materials.append(lum_m)
        lo_.visible_diffuse = lo_.visible_glossy = lo_.visible_shadow = lo_.visible_transmission = False

    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    TIMES["clean"] = time.time() - T0 - TIMES["import"]
    log("after cut:", len(meshes), "meshes", sum(ntris(o) for o in meshes), "tris")

    # ---------------------------------------------------------------- decimation to the web budget
    t = time.time()
    info = []
    for o in meshes:
        lo, hi = bbox_world(o)
        diag = (hi - lo).length
        info.append((o, ntris(o), diag))
    total0 = sum(n for _, n, _ in info)

    def plan(dens):
        return [min(n, max(48, int(dens * d * d))) for _, n, d in info]

    lo_d, hi_d = 1.0, 1e7
    for _ in range(60):
        mid = math.sqrt(lo_d * hi_d)
        if sum(plan(mid)) > TARGET_TRIS:
            hi_d = mid
        else:
            lo_d = mid
    targets = plan(lo_d)
    log("decimation density", round(lo_d), "tris/m^2(diag); planned", sum(targets), "from", total0)
    turned = inside_out = skinned = 0
    dg = bpy.context.evaluated_depsgraph_get()
    for (o, n, d), tg in zip(info, targets):
        me = o.data
        cn = me.attributes.get("custom_normal")     # imported custom normals don't survive decimation
        if cn is not None:
            me.attributes.remove(cn)
        if OUTWARDS:
            skinned += drop_inner_skin(o)
        ref = None
        if tg < n * 0.9:
            ref = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
            # weld first: the scenes' props come with split vertices, and collapsing those tears them into ribbons
            bm = bmesh.new()
            bm.from_mesh(me)
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0002)
            bm.to_mesh(me)
            bm.free()
            n = max(1, ntris(o))
            ratio = min(1.0, tg / n)
            md = o.modifiers.new("dec", 'DECIMATE')
            md.decimate_type = 'COLLAPSE'
            md.ratio = ratio
            md.use_collapse_triangulate = True
            dg.update()
            new = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
            o.modifiers.remove(md)
            old = o.data
            o.data = new
            if old.users == 0:
                bpy.data.meshes.remove(old)
            # boundary-heavy meshes (split seams) barely reduce: weld and retry once
            if ntris(o) > tg * 1.8 and tg > 0:
                bm = bmesh.new()
                bm.from_mesh(o.data)
                bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
                bm.to_mesh(o.data)
                bm.free()
                md = o.modifiers.new("dec", 'DECIMATE')
                md.ratio = min(1.0, tg / max(1, ntris(o)))
                md.use_collapse_triangulate = True
                dg.update()
                new = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
                o.modifiers.remove(md)
                old = o.data
                o.data = new
                bpy.data.meshes.remove(old)
        if ref is not None:
            # The collapse turns some triangles inside out (a third of a washer tower's in es04). A camera does not
            # care, but the bake lights a face from its front: those came out as grey patches on a white casing.
            # Turn each face back to agree with the surface it came from.
            bm = bmesh.new()
            bm.from_mesh(o.data)
            wrong = []
            for f in bm.faces:
                nor = ref.find_nearest(f.calc_center_median())[1]
                if nor is not None and nor.dot(f.normal) < -0.2:
                    wrong.append(f)
            if wrong:
                bmesh.ops.reverse_faces(bm, faces=wrong)
                bm.to_mesh(o.data)
                turned += len(wrong)
            bm.free()
        if OUTWARDS:
            inside_out += face_outwards(o)
        for p in o.data.polygons:
            p.use_smooth = True
        o.data.set_sharp_from_angle(angle=math.radians(35))
    log("faces turned back after decimation", turned)
    log("inside-out faces turned outwards", inside_out)
    log("inner-skin faces dropped", skinned)
    TIMES["decimate"] = time.time() - t
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    log("decimated:", sum(ntris(o) for o in meshes), "tris in", round(TIMES["decimate"], 1), "s")

    # ---------------------------------------------------------------- re-centre: open side -> -Y (glTF +Z)
    # rotate about Z so the open side's outward normal becomes -Y
    out_n = Vector((0, 0, 0))
    out_n[AX] = SGN
    ang = math.atan2(-1, 0) - math.atan2(out_n.y, out_n.x)
    R = Matrix.Rotation(ang, 4, 'Z')
    # extents of the kept interior after the cut, in rotated frame
    ix0, ix1, iy0, iy1 = IX0, IX1, IY0, IY1
    if not CUT:
        pass
    elif AX == 0:
        ix0, ix1 = (crop, IX1) if SGN < 0 else (IX0, crop)
    else:
        iy0, iy1 = (crop, IY1) if SGN < 0 else (IY0, crop)
    pts = [R @ Vector((x, y, 0)) for x in (ix0, ix1) for y in (iy0, iy1)]
    rx0, rx1 = min(p.x for p in pts), max(p.x for p in pts)
    ry0, ry1 = min(p.y for p in pts), max(p.y for p in pts)
    width, depth = rx1 - rx0, ry1 - ry0
    s = min(1.0, NOM_X / width, NOM_Z / depth, NOM_H / H) if OPT.get("fit", "1") == "1" else 1.0   # --fit 0: real size
    T = Matrix.Translation((-(rx0 + rx1) / 2 * s, -(ry0 + ry1) / 2 * s, -FZ * s))
    M = T @ Matrix.Scale(s, 4) @ R
    for o in bpy.data.objects:
        o.matrix_world = M @ o.matrix_world
        if o.type == 'LIGHT' and o.data.type != 'SUN':
            o.data.energy *= s * s
    # bake object scale into mesh data so the join/UV/normals see true geometry
    for o in [o for o in bpy.data.objects if o.type == 'MESH']:
        o.data.transform(o.matrix_world)
        o.matrix_world = Matrix.Identity(4)
    meta = {"src": SRC, "id": RID, "open_side": side if CUT else "none", "crop": crop if CUT else None, "scale": s,
            "real_interior_m": {"x": [IX0, IX1], "y": [IY0, IY1], "height": H},
            "kept_width_m": width, "kept_depth_m": depth, "final_width": width * s, "final_depth": depth * s,
            "final_height": H * s, "rot_deg": math.degrees(ang), "M": [list(r) for r in M],
            "cams": {c.name: [list(r) for r in c.matrix_world] for c in bpy.data.objects if c.type == 'CAMERA'},
            "cam_angle": {c.name: c.data.angle for c in bpy.data.objects if c.type == 'CAMERA'},
            "times": TIMES, "tris": sum(ntris(o) for o in bpy.data.objects if o.type == 'MESH')}
    log("fit: rot", round(math.degrees(ang)), "scale", round(s, 4), "kept", round(width, 2), "x", round(depth, 2),
        "m, height", round(H, 2), "-> final", round(width * s, 2), "x", round(depth * s, 2), "x", round(H * s, 2))
    # the original camera's whole-room context: also copy the 'opposite' camera if present
    json.dump(meta, open(os.path.join(WORK, "meta.json"), "w"), indent=1)

    # unused datablocks out
    bpy.data.orphans_purge(do_recursive=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(WORK, "prep.blend"), compress=False)
    log("saved prep.blend")

    # look-dev render from the official overview camera (unbaked materials)
    if OPT.get("look_render", "1") == "1":
        render_look(scene, os.path.join(WORK, "look.png"), int(OPT.get("look_spp", 32)))


def render_look(scene, path, spp, cam_name="overview", pct=50):
    cam = bpy.data.objects.get(cam_name) or next(o for o in bpy.data.objects if o.type == 'CAMERA')
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    scene.render.resolution_percentage = pct
    scene.cycles.samples = spp
    scene.cycles.use_denoising = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_depth = '8'
    scene.render.filepath = path
    t = time.time()
    bpy.ops.render.render(write_still=True)
    log("look render", path, spp, "spp", round(time.time() - t, 1), "s")


# ======================================================================================= BAKE
def stage_bake():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(WORK, "prep.blend"))
    scene = bpy.context.scene
    setup_render(scene)
    cy = scene.cycles
    meta = json.load(open(os.path.join(WORK, "meta.json")))
    TIMES = meta.setdefault("times", {})

    # ---------------------------------------------------------------- env panorama (reflections in the viewer)
    t = time.time()
    pc = bpy.data.objects.new("PanoCam", bpy.data.cameras.new("PanoCam"))
    scene.collection.objects.link(pc)
    pc.data.type = 'PANO'
    pc.data.panorama_type = 'EQUIRECTANGULAR'
    pc.location = (0, 0, 1.4)
    pc.rotation_euler = (math.radians(90), 0, 0)
    scene.camera = pc
    scene.render.resolution_x, scene.render.resolution_y = 2048, 1024
    scene.render.resolution_percentage = 100
    cy.samples = int(OPT.get("pano_spp", 64))
    cy.use_denoising = True
    scene.render.image_settings.file_format = 'JPEG'
    scene.render.image_settings.quality = 90
    env_path = os.path.join(ROOMS, f"{RID}_env.jpg")
    scene.render.filepath = env_path
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(pc)
    TIMES["pano"] = time.time() - t
    log("panorama", round(TIMES["pano"], 1), "s")

    # ---------------------------------------------------------------- join + UV atlas
    t = time.time()
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    for o in meshes:                      # one UV layer called "st"/"UVMap" for materials, plus the atlas
        if not o.data.uv_layers:
            o.data.uv_layers.new(name="st")
    # unify the source-UV name so materials keep reading it after join
    for o in meshes:
        uvs = o.data.uv_layers
        if uvs[0].name != "st":
            uvs[0].name = "st"
        while len(uvs) > 1:
            uvs.remove(uvs[1])
    for m in bpy.data.materials:
        if m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == 'UVMAP':
                    n.uv_map = "st"
    # Some assets come as triangle soup, every triangle with its own three vertices (es03's sofa and armchairs). The
    # atlas unwrap then makes every triangle an island a few texels wide, the bake margin around them bleeds into
    # their neighbours, and the furniture shows black scribbles along every edge. Weld those before unwrapping.
    # Partly split meshes (es03's reading sofa, es19's armchair) do the same in places, so every mesh is welded; the
    # shading normals are kept as they were (welding alone would smooth across hard edges).
    welded = 0
    for o in meshes:
        me_ = o.data
        if len(me_.polygons) < 50:
            continue
        nrm = [tuple(c.vector) for c in me_.corner_normals]
        bm = bmesh.new(); bm.from_mesh(me_)
        n0 = len(bm.verts)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        if len(bm.verts) == n0:
            bm.free(); continue
        welded += n0 - len(bm.verts)
        bm.to_mesh(me_); bm.free()
        if len(me_.loops) == len(nrm):
            me_.normals_split_custom_set(nrm)
    log("triangle-soup vertices welded:", welded)
    bpy.ops.object.select_all(action='DESELECT')
    for o in meshes:
        o.select_set(True)
    room = max(meshes, key=lambda o: len(o.data.polygons))
    bpy.context.view_layer.objects.active = room
    bpy.ops.object.join()
    room = bpy.context.view_layer.objects.active
    room.name = room.data.name = "Room"
    me = room.data
    # weld coincident verts per material island? no: keep topology, only weld exact duplicates inside objects
    me.uv_layers.new(name="Atlas")
    me.uv_layers.active = me.uv_layers["Atlas"]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(55), island_margin=0.0, area_weight=0.0,
                             correct_aspect=True, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    # texel density: rarely seen surfaces smaller, floor larger
    SC = {}
    for i, m in enumerate(me.materials):
        nm = (m.name if m else "").lower()
        SC[i] = 1.0
    bm = bmesh.new()
    bm.from_mesh(me)
    uvl = bm.loops.layers.uv["Atlas"]
    bm.normal_update()
    # scale by face orientation/height: ceiling (down-facing near the top) 0.35, floor 1.15
    top = max(v.co.z for v in bm.verts)
    # a hall (the factory: 350 m² under a steel roof 5.5 m up) has four times the surface of a room in the same atlas,
    # so half the texels per metre. There the roof structure overhead and the undersides of benches and shelves, which
    # nobody looks at closely, give up most of their share to the floor and what stands on it.
    xs, ys = [v.co.x for v in bm.verts], [v.co.y for v in bm.verts]
    vast, HIGH = (max(xs) - min(xs)) * (max(ys) - min(ys)) > 200, 3.5
    def weight(f):
        c = f.calc_center_median()
        if f.normal.z < -0.9 and c.z > top - 0.05:
            return 0.35
        if f.normal.z > 0.9 and c.z < 0.02:
            return 1.15
        if vast and c.z > HIGH:
            return 0.45
        if vast and f.normal.z < -0.9:
            return 0.5
        return 1.0
    # One scale per UV island, about the island's centre: scaling each face about its own centre (as this did) pulls
    # an island's faces apart but leaves it the same size on the atlas, so nothing is freed for the others.
    seen = set()
    for f0 in bm.faces:
        if f0.index in seen:
            continue
        seen.add(f0.index)
        island, todo = [], [f0]
        while todo:
            f = todo.pop()
            island.append(f)
            for l in f.loops:
                for o in l.link_loops:                      # the faces across this edge
                    g = o.face
                    ov = o if o.vert == l.vert else o.link_loop_next   # that face's loop at the same vertex
                    if g.index not in seen and (ov[uvl].uv - l[uvl].uv).length < 1e-6:
                        seen.add(g.index)
                        todo.append(g)
        area = sum(f.calc_area() for f in island) or 1.0
        k = sum(weight(f) * f.calc_area() for f in island) / area
        if abs(k - 1.0) < 0.02:
            continue
        uvs = [l[uvl] for f in island for l in f.loops]
        cu = sum((u.uv for u in uvs), Vector((0, 0))) / len(uvs)
        for u in uvs:
            u.uv = cu + (u.uv - cu) * k
    bm.to_mesh(me)
    bm.free()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    # FRACTION margin: a fixed gap of ~6 px at 8192. The default SCALED margin with tens of thousands of small islands
    # left ~90% of the atlas empty (148 px/m in the hotel room instead of ~470).
    bpy.ops.uv.pack_islands(rotate=True, margin_method='FRACTION', margin=0.0007, shape_method='AABB')
    bpy.ops.object.mode_set(mode='OBJECT')
    # pack_islands can leave the largest island (the floor) a couple of percent outside the square; texels out
    # there are never baked and show as a black band. Fit the whole layout back inside, keeping its proportions.
    uvd = me.uv_layers["Atlas"].data
    uva = np.empty(len(uvd) * 2, np.float32)
    uvd.foreach_get("uv", uva)
    uva = uva.reshape(-1, 2)
    u0, u1 = uva.min(0), uva.max(0)
    PAD = 0.002
    uva = (uva - u0) / float((u1 - u0).max()) * (1 - 2 * PAD) + PAD
    uvd.foreach_set("uv", uva.ravel())
    me.update()
    log("atlas layout was", [round(float(v), 3) for v in u0], [round(float(v), 3) for v in u1], "-> fitted inside the square")
    me.uv_layers["st"].active_render = True
    me.uv_layers.active = me.uv_layers["Atlas"]
    TIMES["uv"] = time.time() - t
    me.calc_loop_triangles()
    log("joined + atlas UV:", len(me.loop_triangles), "tris,", round(TIMES["uv"], 1), "s")

    # ---------------------------------------------------------------- bake: irradiance x albedo + emission
    ALL_MATS = [m for m in me.materials if m]
    METAL_SRC = {}
    for m in ALL_MATS:
        b = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None) if m.use_nodes else None
        if b:
            mi = b.inputs["Metallic"]
            METAL_SRC[m.name] = mi.links[0].from_socket if mi.is_linked else mi.default_value
            for l in list(mi.links):
                m.node_tree.links.remove(l)
            mi.default_value = 0.0          # metals bake as their diffuse colour; the viewer adds reflections

    def set_target(image):
        for m in ALL_MATS:
            nt = m.node_tree
            tn = nt.nodes.get("BAKE_TARGET") or nt.nodes.new("ShaderNodeTexImage")
            tn.name = "BAKE_TARGET"
            tn.image = image
            for n_ in nt.nodes:
                n_.select = False
            tn.select = True
            nt.nodes.active = tn

    bpy.ops.object.select_all(action='DESELECT')
    room.select_set(True)
    bpy.context.view_layer.objects.active = room
    scene.render.bake.margin = 6
    scene.render.bake.margin_type = 'EXTEND'
    cy.use_denoising = False
    R = BAKE_RES
    # lighting is smooth: baked at a quarter of the atlas and scaled up (16x fewer samples); colour keeps the full atlas
    RI = int(OPT.get("irr_res", R // 4))

    def bake(kind, passes, spp, name, res=R):
        img = bpy.data.images.new(name, res, res, alpha=False, float_buffer=True)
        set_target(img)
        cy.samples = spp
        t = time.time()
        bpy.ops.object.bake(type=kind, pass_filter=passes, margin=6, use_clear=True)
        dt = time.time() - t
        TIMES["bake_" + name] = dt
        a = np.empty(res * res * 4, np.float32)
        img.pixels.foreach_get(a)
        log("bake", name, kind, sorted(passes), spp, "spp:", round(dt, 1), "s; mean", float(a.reshape(-1, 4)[:, :3].mean()))
        return img, a.reshape(-1, 4)

    irr_img, _ = bake('DIFFUSE', {'DIRECT', 'INDIRECT'}, SPP, "irradiance", RI)
    alb_img, alb = bake('DIFFUSE', {'COLOR'}, int(OPT.get("alb_spp", 4)), "albedo")
    emi_img, emi = bake('EMIT', set(), int(OPT.get("alb_spp", 4)), "emission")

    # OIDN on the irradiance (smooth signal: denoises far better than the textured combined bake)
    t = time.time()
    dn = bpy.data.scenes.new("Denoise")
    dn.render.resolution_x = dn.render.resolution_y = RI
    dn.render.resolution_percentage = 100
    dn.render.engine = 'BLENDER_WORKBENCH'
    c2 = bpy.data.objects.new("DNCam", bpy.data.cameras.new("DNCam"))
    dn.collection.objects.link(c2)
    dn.camera = c2
    if hasattr(dn, "compositing_node_group"):      # Blender 5+: compositor is a node group, output via Group Output
        tr = bpy.data.node_groups.new("Denoise", "CompositorNodeTree")
        tr.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
        dn.compositing_node_group = tr
        nc = tr.nodes.new("NodeGroupOutput")
    else:
        dn.use_nodes = True
        tr = dn.node_tree
        for n_ in list(tr.nodes):
            tr.nodes.remove(n_)
        nc = tr.nodes.new("CompositorNodeComposite")
    ni = tr.nodes.new("CompositorNodeImage")
    ni.image = irr_img
    nd = tr.nodes.new("CompositorNodeDenoise")
    if "Prefilter" in nd.inputs:                     # Blender 5+: options became inputs
        nd.inputs["Prefilter"].default_value = 'Accurate'
        nd.inputs["HDR"].default_value = True
    else:
        nd.prefilter = 'ACCURATE'
        nd.use_hdr = True
    tr.links.new(ni.outputs["Image"], nd.inputs["Image"])
    tr.links.new(nd.outputs["Image"], nc.inputs[0])
    dn.render.image_settings.file_format = 'OPEN_EXR'
    dn.render.image_settings.color_depth = '32'
    dn.view_settings.view_transform = 'Standard'
    dn_path = os.path.join(WORK, "_irr_dn.exr")
    dn.render.filepath = dn_path
    bpy.ops.render.render(write_still=True, scene=dn.name)
    dimg = bpy.data.images.load(dn_path)
    if RI != R:
        dimg.scale(R, R); irr_img.scale(R, R)       # bilinear; the bake margin keeps island edges from bleeding
    irr = np.empty(R * R * 4, np.float32)
    dimg.pixels.foreach_get(irr)
    irr = irr.reshape(-1, 4)
    raw = np.empty(R * R * 4, np.float32)
    irr_img.pixels.foreach_get(raw)
    raw = raw.reshape(-1, 4)
    bad = ~np.isfinite(irr).all(1)
    irr[bad] = raw[bad]
    amb = float(OPT.get("amb", 0))                   # --amb 0.2: a floor under the lighting, so furniture backs that
    # stood against a wall are dim, not black, once the viewer hides it. Measured after exposure: in the dim scenes
    # (--exp 1.5, es13-16) a raw 0.2 floor lifted nearly every texel and flattened all shading
    amb /= max(1.0, 2.0 ** EXPOSURE)
    if amb > 0:
        irr[:, :3] = np.maximum(irr[:, :3], amb)
    col = alb.copy()
    col[:, :3] = alb[:, :3] * irr[:, :3] + emi[:, :3]
    col[:, 3] = 1.0
    out = bpy.data.images.new("AtlasLin", R, R, alpha=False, float_buffer=True)
    out.pixels.foreach_set(col.ravel())
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_depth = '8'
    atlas_png = os.path.join(WORK, "_atlas.png")
    out.save_render(atlas_png, scene=scene)           # through AgX + look + exposure, like the kitchen
    TIMES["denoise_compose"] = time.time() - t
    log("atlas composed + saved through", scene.view_settings.view_transform, scene.view_settings.look,
        "exp", scene.view_settings.exposure, round(TIMES["denoise_compose"], 1), "s")

    # ---------------------------------------------------------------- ORM bake (G roughness, B metal)
    t = time.time()
    orm = bpy.data.images.new("ORM", ORM_RES, ORM_RES, alpha=False, float_buffer=True)
    for m in ALL_MATS:
        nt = m.node_tree
        b = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        outn = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output), None) or \
            next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None) or \
            nt.nodes.new("ShaderNodeOutputMaterial")     # some Blender 5 USD imports leave a tree without one
        em = nt.nodes.new("ShaderNodeEmission")
        cc = nt.nodes.new("ShaderNodeCombineColor")
        cc.inputs[0].default_value = 0.0
        nt.links.new(cc.outputs[0], em.inputs["Color"])
        em.inputs["Strength"].default_value = 1.0
        if b is None or m.get("sky") or m.get("emit_only"):
            cc.inputs[1].default_value, cc.inputs[2].default_value = 1.0, 0.0
        else:
            ri = b.inputs["Roughness"]
            if ri.is_linked:
                nt.links.new(ri.links[0].from_socket, cc.inputs[1])
            else:
                cc.inputs[1].default_value = ri.default_value
            ms = METAL_SRC.get(m.name, 0.0)
            if isinstance(ms, float):
                cc.inputs[2].default_value = ms
            else:
                nt.links.new(ms, cc.inputs[2])
        for l in list(outn.inputs["Surface"].links):
            nt.links.remove(l)
        nt.links.new(em.outputs[0], outn.inputs["Surface"])
    R2 = ORM_RES
    scene.render.bake.margin = 4
    set_target(orm)
    cy.samples = 1
    bpy.ops.object.bake(type='EMIT', margin=4, use_clear=True)
    arr = np.empty(R2 * R2 * 4, np.float32)
    orm.pixels.foreach_get(arr)
    ob = bpy.data.images.new("ORMout", R2, R2, alpha=False)
    ob.colorspace_settings.name = 'Non-Color'
    arr = arr.reshape(-1, 4)
    arr[:, 0] = 0.0
    arr[:, 3] = 1.0
    ob.pixels.foreach_set(arr.ravel())
    ob.filepath_raw = os.path.join(ROOMS, f"{RID}_orm.jpg")
    ob.file_format = 'JPEG'
    scene.render.image_settings.quality = 92
    ob.save()
    TIMES["orm"] = time.time() - t
    log("orm saved", round(TIMES["orm"], 1), "s")

    # ---------------------------------------------------------------- final material + export
    fin = bpy.data.images.load(atlas_png)
    fin.colorspace_settings.name = 'sRGB'
    fm = bpy.data.materials.new("RoomBaked")
    fm.use_nodes = True
    b = fm.node_tree.nodes["Principled BSDF"]
    tn = fm.node_tree.nodes.new("ShaderNodeTexImage")
    tn.image = fin
    fm.node_tree.links.new(tn.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 1.0
    if OPT.get("extras", "1") == "0":
        # --extras 0: the window backdrops and ceiling light panels lit the bake, but an orbiting viewer that hides
        # the ceiling and the near walls would show them floating in the air. Leave them out of the model.
        drop = {i for i, m_ in enumerate(me.materials) if m_ and (m_.name.startswith("WindowBackdrop") or m_.name.startswith("Luminaire"))}
        bm = bmesh.new()
        bm.from_mesh(me)
        gone = [f for f in bm.faces if f.material_index in drop]
        bmesh.ops.delete(bm, geom=gone, context='FACES')
        bm.to_mesh(me)
        bm.free()
        log("left out", len(gone), "backdrop / light-panel faces")
    me.materials.clear()
    me.materials.append(fm)
    for uv in list(me.uv_layers):
        if uv.name != "Atlas":
            me.uv_layers.remove(uv)
    me.uv_layers["Atlas"].active_render = True
    for p in me.polygons:
        p.material_index = 0
    for a in [a for a in me.attributes if not a.name.startswith(".") and a.name not in ("position", "sharp_face", "Atlas")]:
        try:
            me.attributes.remove(a)
        except Exception:
            pass
    wm = room.modifiers.new("wn", 'WEIGHTED_NORMAL')
    wm.mode = 'FACE_AREA'
    wm.weight = 50
    wm.keep_sharp = True
    bpy.ops.object.modifier_apply(modifier=wm.name)
    bpy.ops.object.select_all(action='DESELECT')
    room.select_set(True)
    bpy.context.view_layer.objects.active = room
    glb = os.path.join(ROOMS, f"{RID}.glb")
    bpy.ops.export_scene.gltf(filepath=glb, export_format='GLB', use_selection=True, export_yup=True, export_apply=True,
                              export_normals=True, export_image_format='JPEG', export_image_quality=88,
                              export_materials='EXPORT', export_lights=False, export_cameras=False, export_attributes=False,
                              export_vertex_color='NONE')
    me.calc_loop_triangles()
    meta["glb_tris"] = len(me.loop_triangles)
    meta["times"] = TIMES
    json.dump(meta, open(os.path.join(WORK, "meta.json"), "w"), indent=1)
    for p in (dn_path,):
        try:
            os.remove(p)
        except OSError:
            pass
    log("TRIS", len(me.loop_triangles), "GLB bytes", os.path.getsize(glb))


if STAGE in ("prep", "all"):
    stage_prep()
if STAGE in ("bake", "all"):
    stage_bake()
log("done", STAGE)
