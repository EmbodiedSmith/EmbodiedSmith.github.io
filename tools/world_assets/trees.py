"""World page trees: hybrid "game trees" built from scanned Poly Haven trees (all CC0, https://polyhaven.com).

  slender   = tree_small_02   (Poly Haven, CC0)
  olive     = island_tree_02  (Poly Haven, CC0)
  jacaranda = jacaranda_tree  (Poly Haven, CC0)
  fir       = fir_tree_01     (Poly Haven, CC0)

Usage (rerunnable; downloads are cached under /mnt/data/EmbodiedSmith/data/polyhaven/, override with PH_CACHE):
  blender -b -t 4 -P tools/world_assets/trees.py -- rooms/world_trees.glb [key ...]
  python3 tools/world_assets/trees.py --fetch          # download only

Per species: the scan's bark is welded, its twigs (loose pieces under TWIG_LEN long or TWIG_R thick) dropped and
the rest collapse-decimated to ~BARK_TRIS triangles with cylindrical UVs into a shared 2x2 bark atlas holding each
scan's own bark map, tiled. The canopy becomes leaf-cluster cards: the scan's leaf faces are k-means clustered;
CHUNKS chunks of the real leaves and twigs (whole leaves, selected around a cluster centre) are rendered
orthographically with Cycles into one shared RGBA leaf atlas row (half seen from outside, half from above); every
cluster gets three quads (two crossed upright + one lying; fir: the cluster's principal planes) sized to the cluster,
UV'd to a side or top cell, wound to face out of the crown and given normals pointing out from the crown centre
(tipped up by UP_BIAS) so the canopy shades like a volume.
Output: one root per species, tree_<key>, standing at the origin (metres, Y-up), with child meshes
tree_<key>_bark and tree_<key>_leaf. Materials bark and leaf (alpha MASK, cutoff 0.5, double-sided) are shared by
all species; base-colour textures embedded as WEBP; meshopt-compressed (the page has a MeshoptDecoder). Asserts
the file is at most BUDGET bytes. Seeded, but Cycles noise means reruns are near-identical, not byte-identical.
The jacaranda scan is not in flower, so there is no blossom role.
"""
import json
import math
import os
import sys
import urllib.request

CACHE = os.environ.get('PH_CACHE', '/mnt/data/EmbodiedSmith/data/polyhaven')
UA = {'User-Agent': 'Mozilla/5.0 (compatible; asset-fetch)'}
SPECIES = {   # key: (Poly Haven id, target height m, alpha map key)
    'slender': ('tree_small_02', 8.0, 'leaves_alpha'),
    'olive': ('island_tree_02', 6.5, 'leaves_alpha'),
    'jacaranda': ('jacaranda_tree', 9.0, 'leaves_alpha'),
    'fir': ('fir_tree_01', 11.5, 'twig_alpha'),
}
ONE_TREE = {'fir'}           # fir_tree_01 is three firs in a row


def _get(url, dst):
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return dst
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = f'{dst}.{os.getpid()}.part'
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, open(tmp, 'wb') as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    os.replace(tmp, dst)
    return dst


def fetch(pid, alpha_key):
    """Download the 1k glTF (with its bin and textures) and the 1k leaf alpha PNG; returns (gltf path, alpha path)."""
    d = os.path.join(CACHE, pid)
    meta = os.path.join(d, 'files.json')
    if not os.path.exists(meta):
        _get(f'https://api.polyhaven.com/files/{pid}', meta)
    files = json.load(open(meta))
    g = files['gltf']['1k']['gltf']
    for rel, v in g.get('include', {}).items():
        _get(v['url'], os.path.join(d, rel))
    gltf = _get(g['url'], os.path.join(d, os.path.basename(g['url'])))
    a = files[alpha_key]['1k']['png']
    alpha = _get(a['url'], os.path.join(d, 'textures', os.path.basename(a['url'])))
    return gltf, alpha


# ---------------------------------------------------------------------------------------------------- Blender part
BUDGET = 700 * 1024          # whole GLB; the World page's extra models share 2 MB
BARK_TRIS = 2500             # target triangles of the decimated trunk and limbs
CLUSTERS = {'slender': 340, 'olive': 380, 'jacaranda': 650, 'fir': 380}   # leaf clusters (3 cards each);
#   jacaranda's fine fronds need small cards to keep enough texels per leaflet
CHUNKS = 4                   # atlas cells per species (one atlas row): half side views, half top views
CELL = 192                   # px per leaf atlas cell; atlas = CHUNKS*CELL x len(SPECIES)*CELL
BARK_CELL = 128              # px per species in the 2x2 bark atlas
WELD = 0.01                 # m: weld distance that stitches the scan pieces before decimation
TWIG_LEN = 0.9               # m: loose bark pieces shorter than this, or thinner than TWIG_R, are twigs,
TWIG_R = 0.02                # m  (mean radius ~ area / (2 pi length)); the leaf cards carry them
BARK_TILES = (2, 8)          # bark map repeats across / up a cell (2 across: the cylindrical wrap)
SEED = 7
WEBP_Q = 60                  # leaf + bark atlas quality: the atlases are most of the byte budget
LEAF_GAIN = 1.15            # brightens the leaf cells: the cards self-shadow where the flat originals did not
PCA_CARDS = {'fir'}          # species whose cards follow the cluster's principal planes
CARD_SD = 2.3               # card half size in standard deviations of its cluster
SLAB = {'jacaranda': 0.45}   # cells see a slab +-SLAB*R deep (default 1): sparser cells for the dense fronds
UP_BIAS = 1.0                # how far the canopy normals tip up from the crown-centre direction
LEAF_WORDS = ('leaves', 'leaf', 'twig')


def _mesh_arrays(me):
    import numpy as np
    n = len(me.polygons)
    ls = np.empty(n, np.int32); me.polygons.foreach_get('loop_start', ls)
    lt = np.empty(n, np.int32); me.polygons.foreach_get('loop_total', lt)
    lv = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', lv)
    co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co)
    mi = np.empty(n, np.int32); me.polygons.foreach_get('material_index', mi)
    ce = np.empty(n * 3, np.float32); me.polygons.foreach_get('center', ce)
    ar = np.empty(n, np.float32); me.polygons.foreach_get('area', ar)
    return dict(ls=ls, lt=lt, lv=lv, co=co.reshape(-1, 3), mi=mi, ce=ce.reshape(-1, 3), ar=ar)


def subset(src, A, fmask, name, uvs=True):
    """New object holding the faces of src where fmask is true (keeps materials and, optionally, UV layers)."""
    import bpy
    import numpy as np
    sel = np.nonzero(fmask)[0]
    lt = A['lt'][sel]
    offs = np.cumsum(lt) - lt
    lidx = np.repeat(A['ls'][sel] - offs, lt) + np.arange(int(lt.sum()))
    used, inv = np.unique(A['lv'][lidx], return_inverse=True)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(used)); me.vertices.foreach_set('co', A['co'][used].ravel())
    me.loops.add(len(lidx)); me.loops.foreach_set('vertex_index', inv.astype(np.int32))
    me.polygons.add(len(sel)); me.polygons.foreach_set('loop_start', offs.astype(np.int32))
    me.polygons.foreach_set('material_index', A['mi'][sel])
    if uvs:
        for L in src.data.uv_layers:
            uv = np.empty(len(src.data.loops) * 2, np.float32); L.data.foreach_get('uv', uv)
            me.uv_layers.new(name=L.name).data.foreach_set('uv', uv.reshape(-1, 2)[lidx].ravel())
        for ca in src.data.color_attributes:         # some scans tint their materials by vertex colour
            n = len(src.data.vertices) if ca.domain == 'POINT' else len(src.data.loops)
            col = np.empty(n * 4, np.float32); ca.data.foreach_get('color', col)
            pick = used if ca.domain == 'POINT' else lidx
            me.color_attributes.new(ca.name, ca.data_type, ca.domain).data.foreach_set('color', col.reshape(-1, 4)[pick].ravel())
    me.update(calc_edges=True)
    for m in src.data.materials:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def face_islands(A, fmask):
    """Connected-component label per face (faces outside fmask get -1): union by shared vertices, label
    propagation with pointer jumping."""
    import numpy as np
    sel = np.nonzero(fmask)[0]
    lt = A['lt'][sel]
    offs = np.cumsum(lt) - lt
    lidx = np.repeat(A['ls'][sel] - offs, lt) + np.arange(int(lt.sum()))
    fv = A['lv'][lidx]                               # loop vertices of the selected faces
    fid = np.repeat(np.arange(len(sel)), lt)
    lab = np.arange(len(A['co']))
    while True:
        m = np.full(len(sel), len(lab)); np.minimum.at(m, fid, lab[fv])
        new = lab.copy(); np.minimum.at(new, fv, m[fid])
        new = new[new]
        if np.array_equal(new, lab):
            break
        lab = new
    out = np.full(len(fmask), -1); out[sel] = lab[fv[offs]]
    return out


def kmeans(P, k, rng, iters=20):
    import numpy as np
    C = P[rng.choice(len(P), k, replace=False)]
    for _ in range(iters):
        d = (P * P).sum(1)[:, None] - 2 * P @ C.T + (C * C).sum(1)[None]
        lab = d.argmin(1)
        for j in range(k):
            m = lab == j
            C[j] = P[m].mean(0) if m.any() else P[rng.integers(len(P))]
    return C, lab


def load_scan(key):
    """Import the scan, join it, stand it at the origin and scale it to the target height. Returns the object."""
    import bpy
    import numpy as np
    from mathutils import Matrix, Vector
    pid, height, ak = SPECIES[key]
    gltf, alpha = fetch(pid, ak)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=gltf)
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == 'MESH']
    names = [o.name for o in new]
    if key in ONE_TREE:                              # the scan holds several trees: keep the tallest
        meshes = [max(meshes, key=lambda o: max((o.matrix_world @ Vector(b)).z for b in o.bound_box))]
    for o in meshes:
        o.data = o.data.copy() if o.data.users > 1 else o.data
        o.data.transform(o.matrix_world); o.parent = None; o.matrix_world = Matrix()
    bpy.ops.object.select_all(action='DESELECT')
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    for name in names:
        if name in bpy.data.objects and bpy.data.objects[name] is not ob:
            bpy.data.objects.remove(bpy.data.objects[name])
    co = np.empty(len(ob.data.vertices) * 3, np.float32); ob.data.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    z0, z1 = co[:, 2].min(), co[:, 2].max()
    foot = co[co[:, 2] < z0 + 0.03 * (z1 - z0)][:, :2].mean(0)
    s = height / (z1 - z0)
    ob.data.transform(Matrix.Scale(s, 4) @ Matrix.Translation((-foot[0], -foot[1], -z0)))
    for m in ob.data.materials:                      # leaf alpha comes as a separate map; drop normal maps
        nt = m.node_tree
        bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if not bsdf:
            continue
        for l in list(bsdf.inputs['Normal'].links):
            nt.links.remove(l)
        for inp, v in (('Subsurface Weight', 0.0), ('Transmission Weight', 0.0), ('Specular IOR Level', 0.2)):
            if inp in bsdf.inputs:
                for l in list(bsdf.inputs[inp].links):
                    nt.links.remove(l)
                bsdf.inputs[inp].default_value = v
        if any(w in m.name.lower() for w in LEAF_WORDS):
            tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(alpha, check_existing=True)
            tex.image.colorspace_settings.name = 'Non-Color'
            src = next((l.from_socket for l in bsdf.inputs['Base Color'].links), None)
            if src is not None and src.node.type == 'TEX_IMAGE':   # same UVs as the colour map
                for l in src.node.inputs['Vector'].links:
                    nt.links.new(l.from_socket, tex.inputs['Vector'])
            nt.links.new(tex.outputs['Color'], bsdf.inputs['Alpha'])
    print(key, pid, 'scale', round(s, 3), 'faces', len(ob.data.polygons), [m.name for m in ob.data.materials], flush=True)
    return ob


def is_leaf(m):
    return any(w in m.name.lower() for w in LEAF_WORDS)


def drop_small_parts(bm, min_extent, min_radius=0.0):
    """Delete the loose parts of bm shorter than min_extent (bounding-box diagonal, m) or, taken as one tube,
    thinner than min_radius."""
    import bmesh
    from mathutils import Vector
    bm.faces.ensure_lookup_table()
    seen, dead = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        part, stack = [], [f]
        seen.add(f.index)
        while stack:
            g = stack.pop(); part.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index); stack.append(h)
        pts = [v.co for g in part for v in g.verts]
        lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
        length = (hi - lo).length
        if length < min_extent or sum(g.calc_area() for g in part) / (2 * math.pi * length) < min_radius:
            dead.extend(part)
    bmesh.ops.delete(bm, geom=dead, context='FACES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')


def make_bark(key, ob, A, leafmat):
    """Trunk and limbs: merged, decimated, crumbs dropped, cylindrical UVs; returns the object and its atlas cell."""
    import bmesh
    import bpy
    import numpy as np
    low = subset(ob, A, ~leafmat[A['mi']], f'tree_{key}_bark', uvs=False)
    low.data.materials.clear()
    bm = bmesh.new(); bm.from_mesh(low.data)          # the glTF import splits vertices at every seam
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=WELD)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.split_edges(bm, edges=[e for e in bm.edges if len(e.link_faces) > 2])   # fins block the collapse
    drop_small_parts(bm, TWIG_LEN, TWIG_R)                   # the scans model twigs as thousands of separate pieces
    bm.to_mesh(low.data); bm.free()
    bpy.ops.object.select_all(action='DESELECT'); bpy.context.view_layer.objects.active = low; low.select_set(True)
    for _ in range(6):                               # open scan pieces stall a single collapse pass
        n = sum(len(p.vertices) - 2 for p in low.data.polygons)
        if n <= BARK_TRIS * 1.05:
            break
        dec = low.modifiers.new('d', 'DECIMATE'); dec.ratio = BARK_TRIS / n; dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier='d')
    bm = bmesh.new(); bm.from_mesh(low.data)
    drop_small_parts(bm, 0.12)                       # crumbs the collapse leaves of thin limbs
    bm.to_mesh(low.data); bm.free()
    low.name = low.data.name = f'tree_{key}_bark'
    for p in low.data.polygons:
        p.use_smooth = True
    # Cylindrical UVs about the trunk axis (a seam-free unwrap of the decimated twigs would split nearly every
    # vertex); the cell holds the scan's main bark map tiled BARK_TILES times, so the wrap stays inside the cell.
    me = low.data
    co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    lv = np.empty(len(me.loops), np.int32); me.loops.foreach_get('vertex_index', lv)
    ls = np.empty(len(me.polygons), np.int32); me.polygons.foreach_get('loop_start', ls)
    u = (np.arctan2(co[lv, 1], co[lv, 0]) / (2 * np.pi) + 0.5)
    fu = u.reshape(-1, 3)                                # all triangles after the collapse decimation
    wrap = (fu.max(1) - fu.min(1)) > 0.5
    fu[wrap] = np.where(fu[wrap] < 0.5, fu[wrap] + 1, fu[wrap])
    v = co[lv, 2] / co[:, 2].max()
    uv = np.c_[fu.ravel() / 2 * 0.98 + 0.01, v * 0.98 + 0.01].astype(np.float32)
    me.uv_layers.new(name='UVMap').data.foreach_set('uv', uv.ravel())
    barkmats = [i for i, m in enumerate(ob.data.materials) if not leafmat[i]]
    main = max(barkmats, key=lambda i: A['ar'][A['mi'] == i].sum())
    img = next(n.image for n in ob.data.materials[main].node_tree.nodes
               if n.type == 'TEX_IMAGE' and n.image and 'diff' in n.image.name)
    w, h = img.size
    px = np.empty(w * h * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(h, w, 4)
    tx, ty = BARK_TILES
    tw, th = BARK_CELL // tx, BARK_CELL // ty
    tile = px[:h - h % th, :w - w % tw].reshape(th, h // th, tw, w // tw, 4).mean((1, 3))
    cell = np.tile(tile, (ty, tx, 1))
    cell[..., 3] = 1
    print(key, 'bark map', img.name, 'tris', len(me.polygons), 'verts', len(me.vertices), flush=True)
    return low, cell


def leaf_clusters(A, leafmask, k, rng):
    """k-means of the scan's leaf faces (area-weighted sample). Returns centres, per-cluster point sets, sample."""
    import numpy as np
    idx = np.nonzero(leafmask)[0]
    w = A['ar'][idx].astype(np.float64); w /= w.sum()
    samp = A['ce'][rng.choice(idx, min(80000, len(idx)), p=w)]
    C, lab = kmeans(samp, k, rng)
    return C, lab, samp


def render_chunks(key, ob, A, leafmat, C, lab, samp, R, crown_c, rng):
    """Render CHUNKS sphere-shaped pieces of the real leaf geometry orthographically into RGBA cells."""
    import bpy
    import numpy as np
    from mathutils import Vector
    cnt = np.bincount(lab, minlength=len(C))
    order = np.argsort(-cnt)
    order = order[len(order) // 5:]                  # typical clusters, not the densest knots, spread out
    picks = []
    for j in order:
        if len(picks) == CHUNKS:
            break
        if all(np.linalg.norm(C[j] - C[p]) > 2.5 * R for p in picks):
            picks.append(j)
    sc = bpy.context.scene
    for o in sc.objects:
        o.hide_render = True
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 64; sc.cycles.use_denoising = False
    sc.cycles.max_bounces = 3; sc.cycles.transparent_max_bounces = 32
    sc.render.film_transparent = True; sc.render.resolution_x = sc.render.resolution_y = CELL
    sc.render.resolution_percentage = 100
    sc.render.threads_mode = 'FIXED'; sc.render.threads = 4
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.view_settings.exposure = 0
    sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
    w = bpy.data.worlds.get('cellsky') or bpy.data.worlds.new('cellsky'); w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (1, 1, 1, 1); w.node_tree.nodes['Background'].inputs[1].default_value = 1.0
    sc.world = w
    sun = bpy.data.objects.new('cellsun', bpy.data.lights.new('cellsun', 'SUN')); sc.collection.objects.link(sun)
    sun.data.energy = 2.0; sun.data.angle = math.radians(15)       # front-top light, as the original cards had
    cam = bpy.data.objects.new('cellcam', bpy.data.cameras.new('cellcam')); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = 2 * R
    bark = [i for i, m in enumerate(ob.data.materials) if not is_leaf(m)]
    twig = np.zeros(len(ob.data.materials), bool)   # the bark material with the most faces is the twigs'
    twig[max(bark, key=lambda i: (A['mi'] == i).sum())] = True
    isl = face_islands(A, leafmat[A['mi']] | twig[A['mi']])
    ok = isl >= 0                                    # whole leaves and twigs, kept or dropped by their centre,
    _, inv = np.unique(isl[ok], return_inverse=True)  # so a chunk's outline is ragged like the crown's
    w = A['ar'][ok].astype(np.float64)
    cen = np.stack([np.bincount(inv, w * A['ce'][ok, i]) for i in range(3)], 1) / np.maximum(np.bincount(inv, w), 1e-12)[:, None]
    fcen = np.zeros_like(A['ce']); fcen[ok] = cen[inv]
    cells = []
    for k, j in enumerate(picks):
        c = C[j]
        d = fcen - c
        out = Vector((c[0] - crown_c[0], c[1] - crown_c[1], 0))
        out = out.normalized() if out.length > 1e-3 else Vector((1, 0, 0))
        side = k < CHUNKS // 2                       # first half of the cells seen from outside, the rest from above
        view = np.array(out) if side else np.array((0.0, 0.0, 1.0))
        # the slab is cut from the geometry, not by camera clipping: clipped leaves would still cast shadows
        fm = ok & ((d * d).sum(1) < (0.85 * R) ** 2) & (np.abs(d @ view) < R * SLAB.get(key, 1.0))
        chunk = subset(ob, A, fm, f'{key}_chunk{k}')
        if side:
            cam.location = Vector(c) + out * 30
            cam.rotation_euler = (-out).to_track_quat('-Z', 'Y').to_euler()
        else:
            cam.location = Vector(c) + Vector((0, 0, 30)); cam.rotation_euler = (0, 0, 0)
        sun.rotation_euler = (-(out * 0.8 + Vector((0, 0, 1.0)))).normalized().to_track_quat('-Z', 'Y').to_euler()
        cam.data.clip_start, cam.data.clip_end = 30 - 2 * R, 30 + 2 * R
        path = f'/tmp/trees_{key}_cell{k}.png'
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(chunk)
        im = bpy.data.images.load(path)
        px = np.empty(CELL * CELL * 4, np.float32); im.pixels.foreach_get(px)
        bpy.data.images.remove(im)
        px = px.reshape(CELL, CELL, 4)
        px[..., :3] = np.minimum(px[..., :3] * LEAF_GAIN, 1)
        cells.append(px)
    bpy.data.objects.remove(cam); bpy.data.objects.remove(sun)
    def mean(cs):
        return np.mean([c[..., :3][c[..., 3] > 0.5].mean(0) for c in cs], axis=0)
    h = CHUNKS // 2                                  # top views see the sunlit leaf tops: match them to the sides
    gain = mean(cells[:h]).mean() / max(mean(cells[h:]).mean(), 1e-3)
    for c in cells[h:]:
        c[..., :3] = np.minimum(c[..., :3] * gain, 1)
    return cells


def make_canopy(key, C, lab, samp, crown_c, crown_r, R, row, rng):
    """Three cards per cluster on its principal planes, UV'd to this species' atlas row, spherical normals."""
    import bpy
    import numpy as np
    from mathutils import Matrix, Vector
    verts, faces, uvs, nrm = [], [], [], []
    for j, c in enumerate(C):
        P = samp[lab == j]
        if len(P) < 8:
            continue
        if key in PCA_CARDS:                         # cards on the cluster's principal planes (flat fir sprays)
            ev, evec = np.linalg.eigh(np.cov((P - c).T))
            sd = np.sqrt(np.maximum(ev[::-1], 1e-6)); ax = evec[:, ::-1].T        # largest first
        else:                                        # two crossed upright cards and one lying card
            a = rng.uniform(0, math.pi)
            ax = np.array([(math.cos(a), math.sin(a), 0.0), (-math.sin(a), math.cos(a), 0.0), (0.0, 0.0, 1.0)])
            q = P - c
            sh = math.sqrt(max(np.linalg.eigvalsh(np.cov(q[:, :2].T)).max(), 1e-6))
            sd = np.array([sh, sh, max(q[:, 2].std(), 1e-3)])
        half = np.clip(sd * CARD_SD, 0.7 * R, 1.3 * R)
        half = np.maximum(half, 0.75 * half.max())
        jit = Matrix.Rotation(rng.uniform(-0.25, 0.25), 3, Vector(rng.normal(size=3)).normalized())
        for a, b in ((0, 1), (0, 2), (1, 2)):
            u, v = jit @ Vector(ax[a]) * half[a], jit @ Vector(ax[b]) * half[b]
            if abs(u.normalized().z) > abs(v.normalized().z):                       # texture up = most upright axis
                u, v = v, u
            if v.z < 0:
                v = -v
            if rng.random() < 0.5:
                u = -u
            flat = abs(u.normalized().cross(v.normalized()).z) > 0.7       # lying cards take a top-view cell
            cell = rng.integers(CHUNKS // 2) + (CHUNKS // 2 if flat else 0)
            u0, u1 = cell / CHUNKS, (cell + 1) / CHUNKS
            v0, v1 = 1 - (row + 1) / len(SPECIES), 1 - row / len(SPECIES)
            base = len(verts)
            cv = Vector(c)
            for su, sv, uv in ((-1, -1, (u0, v0)), (1, -1, (u1, v0)), (1, 1, (u1, v1)), (-1, 1, (u0, v1))):
                p = cv + u * su + v * sv
                verts.append(tuple(p)); uvs.append(uv)
                g = (np.array(p) - crown_c) / crown_r ** 2                         # ellipsoid gradient, tipped
                g = g / (np.linalg.norm(g) + 1e-9) + (0, 0, UP_BIAS)               # towards the sky: leaves
                nrm.append(tuple(g / np.linalg.norm(g)))                            # transmit light

            # front face outwards: renderers flip the normal of a double-sided face seen from behind, and the
            # cards a viewer outside the crown sees are mostly the ones facing out
            outward = np.dot(np.cross(np.array(u), np.array(v)), (np.array(cv) - crown_c) / crown_r ** 2) >= 0
            faces.append((base, base + 1, base + 2, base + 3) if outward else (base + 3, base + 2, base + 1, base))
    me = bpy.data.meshes.new(f'tree_{key}_leaf')
    me.from_pydata(verts, [], faces)
    L = me.uv_layers.new(name='UVMap')
    L.data.foreach_set('uv', np.array([uvs[i] for f in faces for i in f], np.float32).ravel())
    me.normals_split_custom_set_from_vertices(nrm)
    ob = bpy.data.objects.new(me.name, me); bpy.context.scene.collection.objects.link(ob)
    return ob


def build_species(key, row, rng):
    import bpy
    import numpy as np
    ob = load_scan(key)
    A = _mesh_arrays(ob.data)
    leafmat = np.array([is_leaf(m) for m in ob.data.materials])
    leafmask = leafmat[A['mi']]
    C, lab, samp = leaf_clusters(A, leafmask, CLUSTERS[key], rng)
    crown_c = samp.mean(0)
    crown_r = np.maximum(np.percentile(np.abs(samp - crown_c), 90, axis=0), 0.3)
    sd_max = [np.sqrt(np.linalg.eigvalsh(np.cov((samp[lab == j] - C[j]).T)).max()) for j in range(len(C)) if (lab == j).sum() >= 8]
    R = float(np.median(sd_max)) * CARD_SD           # chunk radius = typical card half size: leaves at true scale
    cells = render_chunks(key, ob, A, leafmat, C, lab, samp, R, crown_c, rng)
    bark, bark_px = make_bark(key, ob, A, leafmat)
    leaf = make_canopy(key, C, lab, samp, crown_c, crown_r, R, row, rng)
    me = ob.data
    bpy.data.objects.remove(ob); bpy.data.meshes.remove(me)
    for blk in (bpy.data.meshes, bpy.data.materials, bpy.data.images):
        for d in list(blk):
            if d.users == 0:
                blk.remove(d)
    print(key, 'clusters', len(C), 'chunk R', round(R, 3), 'crown c', crown_c.round(2), 'r', crown_r.round(2), flush=True)
    return bark, bark_px, leaf, cells


def material(name, img, mask):
    import bpy
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; bsdf = nt.nodes['Principled BSDF']
    bsdf.inputs['Roughness'].default_value = 0.9 if not mask else 0.75
    t = nt.nodes.new('ShaderNodeTexImage'); t.image = img
    nt.links.new(t.outputs['Color'], bsdf.inputs['Base Color'])
    m.use_backface_culling = False                    # decimated twigs are open ribbons
    if mask:                                          # glTF exporter reads Round(alpha) as alphaMode MASK, cutoff 0.5
        r = nt.nodes.new('ShaderNodeMath'); r.operation = 'ROUND'
        nt.links.new(t.outputs['Alpha'], r.inputs[0]); nt.links.new(r.outputs[0], bsdf.inputs['Alpha'])
    return m


def atlas_image(name, arr):
    import bpy
    import numpy as np
    h, w = arr.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.pixels.foreach_set(np.ascontiguousarray(arr, np.float32).ravel())
    img.pack()
    return img


def stats(key, bark, leaf):
    import numpy as np
    out = {}
    pts = []
    for role, o in (('bark', bark), ('leaf', leaf)):
        out[role] = sum(len(p.vertices) - 2 for p in o.data.polygons)
        co = np.empty(len(o.data.vertices) * 3, np.float32); o.data.vertices.foreach_get('co', co); pts.append(co.reshape(-1, 3))
        if role == 'leaf':
            lp = pts[-1]
    P = np.concatenate(pts)
    size = P.max(0) - P.min(0)
    rh = np.hypot(lp[:, 0], lp[:, 1])
    out['size_wdh_m'] = [round(float(size[0]), 2), round(float(size[1]), 2), round(float(size[2]), 2)]
    out['crown_r_p90_m'] = round(float(np.percentile(rh, 90)), 2)
    out['crown_r_max_m'] = round(float(rh.max()), 2)
    out['crown_base_m'] = round(float(np.percentile(lp[:, 2], 5)), 2)
    return out


def main():
    import bpy
    import numpy as np
    args = sys.argv[sys.argv.index('--') + 1:]
    out = os.path.abspath(args[0])
    keys = args[1:] or list(SPECIES)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rng = np.random.default_rng(SEED)
    leaf_atlas = np.zeros((len(SPECIES) * CELL, CHUNKS * CELL, 4), np.float32)
    bark_atlas = np.zeros((2 * BARK_CELL, 2 * BARK_CELL, 4), np.float32)
    built = {}
    for key in keys:
        row = list(SPECIES).index(key)
        bark, bark_px, leaf, cells = build_species(key, row, rng)
        r0 = (len(SPECIES) - 1 - row) * CELL          # image rows run bottom-up
        for k, c in enumerate(cells):
            leaf_atlas[r0:r0 + CELL, k * CELL:(k + 1) * CELL] = c
        bx, by = row % 2, row // 2
        bark_atlas[by * BARK_CELL:(by + 1) * BARK_CELL, bx * BARK_CELL:(bx + 1) * BARK_CELL] = bark_px
        uv = np.empty(len(bark.data.loops) * 2, np.float32); bark.data.uv_layers[0].data.foreach_get('uv', uv)
        uv = np.round((uv.reshape(-1, 2) + (bx, by)) / 2 * 2048) / 2048   # short mantissas pack far smaller
        bark.data.uv_layers[0].data.foreach_set('uv', uv.ravel())
        built[key] = (bark, leaf)
    bark_atlas[..., 3] = 1
    mats = {'bark': material('bark', atlas_image('trees_bark', bark_atlas), False),
            'leaf': material('leaf', atlas_image('trees_leaf', leaf_atlas), True)}
    report = {}
    for key, (bark, leaf) in built.items():
        root = bpy.data.objects.new(f'tree_{key}', None); bpy.context.scene.collection.objects.link(root)
        for role, o in (('bark', bark), ('leaf', leaf)):
            o.data.materials.clear(); o.data.materials.append(mats[role])
            o.name = o.data.name = f'tree_{key}_{role}'; o.parent = root
        report[key] = stats(key, bark, leaf)
    for o in list(bpy.context.scene.objects):
        if o.type not in ('MESH', 'EMPTY') or not (o.name.startswith('tree_')):
            bpy.data.objects.remove(o)
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', use_selection=False, export_yup=True, export_apply=True,
                              export_texcoords=True, export_normals=True, export_tangents=False, export_materials='EXPORT',
                              export_image_format='WEBP', export_image_quality=WEBP_Q, export_attributes=False,
                              export_vertex_color='NONE', export_lights=False, export_cameras=False,
                              export_draco_mesh_compression_enable=False, export_meshopt_compression_enable=True)
    size = os.path.getsize(out)
    print('TREES', json.dumps(report), flush=True)
    print('WROTE', out, size, 'bytes', flush=True)
    assert size <= BUDGET, f'{out} is {size} bytes, over the {BUDGET} byte budget'


if __name__ == '__main__':
    if '--fetch' in sys.argv:
        for key, (pid, _, ak) in SPECIES.items():
            print(key, fetch(pid, ak), flush=True)
    else:
        main()
