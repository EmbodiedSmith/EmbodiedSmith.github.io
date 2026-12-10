# Low-detail copy of a baked room GLB for the web pages: fewer triangles, smaller atlas.
# blender -b --python make_room_lo.py -- IN.glb OUT.glb RATIO TEXSIZE [nonormals]
# TEXSIZE 'auto': 4096 for rooms over 80 m² of floor (classroom, factory, the long homes), else 2048, so big rooms stay as sharp as small ones.
# 'nonormals' leaves vertex normals out: the site's room viewer draws the baked texture unlit and never reads them.
import bpy, sys
import numpy as np
args = sys.argv[sys.argv.index('--') + 1:]
src, dst, ratio, size = args[0], args[1], float(args[2]), args[3]
normals = 'nonormals' not in args[4:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
if size == 'auto':
    xs = [(o.matrix_world @ v.co) for o in meshes for v in o.data.vertices]
    area = (max(v.x for v in xs) - min(v.x for v in xs)) * (max(v.y for v in xs) - min(v.y for v in xs))
    size = 4096 if area > 80 else 2048
    print('LO texsize', size, 'for floor', round(area, 1), 'm2')
size = int(size)


def drop_buried(meshes, gap=0.005, mostly=0.6):
    """Delete faces that lie under another surface less than `gap` in front of them: too close for the depth buffer,
    so the two flicker or show through each other in patches.
    - a face wholly covered goes (a floor slab under its 0.5 mm finish layer: es05, es08, es17);
    - a connected piece that is mostly covered goes whole (the washers of es04 have a grey inner skin a millimetre
      behind the white casing; decimated, bits of it poke through, and those bits are not themselves covered)."""
    import bmesh
    from mathutils.bvhtree import BVHTree
    n = 0
    verts, tris = [], []
    for o in meshes:
        o.data.calc_loop_triangles(); base = len(verts)
        verts += [o.matrix_world @ v.co for v in o.data.vertices]
        tris += [tuple(base + i for i in t.vertices) for t in o.data.loop_triangles]
    tree = BVHTree.FromPolygons(verts, tris)
    for o in meshes:
        mw, nm = o.matrix_world, o.matrix_world.to_3x3()
        bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table()
        centre_under, dead = {}, set()
        for f in bm.faces:
            d = (nm @ f.normal).normalized()
            under = lambda q: tree.ray_cast(q + d * 1e-4, d, gap)[0] is not None
            c = mw @ f.calc_center_median()
            centre_under[f.index] = under(c)
            if centre_under[f.index] and all(under((mw @ v.co).lerp(c, 0.02)) for v in f.verts):   # corners pulled in a little: a ray along the cover's edge misses
                dead.add(f.index)
        seen = set()
        for f0 in bm.faces:                                # connected pieces
            if f0.index in seen: continue
            seen.add(f0.index); piece, todo = [], [f0]
            while todo:
                f = todo.pop(); piece.append(f)
                for v in f.verts:
                    for g in v.link_faces:
                        if g.index not in seen: seen.add(g.index); todo.append(g)
            area = sum(f.calc_area() for f in piece)
            if len(piece) > 1 and area > 0 and sum(f.calc_area() for f in piece if centre_under[f.index]) > mostly * area:
                dead.update(f.index for f in piece)
        n += len(dead)
        bmesh.ops.delete(bm, geom=[bm.faces[i] for i in dead], context='FACES'); bm.to_mesh(o.data); bm.free()
    print('LO buried faces dropped', n)


def lift_thin(meshes, gap=0.005, clear=0.006):
    """Raise upward faces that sit less than `gap` above another upward surface to `clear` above it (floor markings
    0.1 mm over the classroom floor, a 1 mm mat over part of the home's floor). drop_buried cannot take the surface
    below: it is one big face that is only partly covered. Lowest first, so a stack of thin layers spreads out."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    DOWN, n = Vector((0, 0, -1)), 0
    for _ in range(3):
        verts, tris = [], []
        for o in meshes:
            o.data.calc_loop_triangles(); base = len(verts); nm = o.matrix_world.to_3x3()
            verts += [o.matrix_world @ v.co for v in o.data.vertices]
            tris += [tuple(base + i for i in t.vertices) for t in o.data.loop_triangles if (nm @ t.normal).normalized().z > 0.99]
        tree, moved = BVHTree.FromPolygons(verts, tris), 0
        for o in meshes:
            mw, nm, up = o.matrix_world, o.matrix_world.to_3x3(), {}
            for p in o.data.polygons:
                if (nm @ p.normal).normalized().z < 0.99: continue
                d = tree.ray_cast(mw @ p.center + DOWN * 2e-5, DOWN, gap)[3]
                if d is None: continue
                for v in p.vertices: up[v] = max(up.get(v, 0.0), clear - d)
            for v, dz in up.items(): o.data.vertices[v].co += mw.inverted().to_3x3() @ Vector((0, 0, dz))
            moved += len(up)
        n += moved
        if not moved: break
    print('LO thin layers: vertices raised', n)


drop_buried(meshes)
lift_thin(meshes)
before = sum(len(o.data.polygons) for o in meshes)
import bmesh
from mathutils.bvhtree import BVHTree
turned = 0
BIG = 0.05   # m²: faces this large are the room's shell (floor, walls); at low ratios the collapse ate them whole (es04, es12)
for o in meshes:
    bpy.context.view_layer.objects.active = o
    keep = {v for p in o.data.polygons if p.area * o.matrix_world.median_scale ** 2 > BIG for v in p.vertices}
    g = o.vertex_groups.new(name='dec')
    g.add([v.index for v in o.data.vertices if v.index not in keep], 1.0, 'REPLACE')   # only these may collapse
    ref = BVHTree.FromPolygons([v.co.copy() for v in o.data.vertices], [tuple(p.vertices) for p in o.data.polygons])
    m = o.modifiers.new('dec', 'DECIMATE'); m.decimate_type = 'COLLAPSE'; m.ratio = ratio
    m.use_collapse_triangulate = True; m.vertex_group = 'dec'
    bpy.ops.object.modifier_apply(modifier='dec')
    # the collapse turns some triangles inside out; the pages draw front faces only, so those become holes onto
    # whatever is behind (es04's washers went dark). Turn each back to agree with the surface it came from.
    bm = bmesh.new(); bm.from_mesh(o.data)
    wrong = [f for f in bm.faces if (lambda nor: nor is not None and nor.dot(f.normal) < -0.2)(ref.find_nearest(f.calc_center_median())[1])]
    if wrong: bmesh.ops.reverse_faces(bm, faces=wrong); bm.to_mesh(o.data)
    bm.free(); turned += len(wrong)
after = sum(len(o.data.polygons) for o in meshes)
def fill_empty(img):
    """Give the atlas's unbaked texels (exactly black, a third of the image) the colour of the nearest baked ones.

    Seen from far the GPU samples small mip levels, where the black between tiny islands mixes into them: es04's
    washer towers (310k triangles each, thousands of islands) went grey in the overview and white only close up."""
    w, h = img.size
    px = np.empty(w * h * 4, np.float32); img.pixels.foreach_get(px)
    rgb = px.reshape(h, w, 4)[:, :, :3]
    cover = (rgb.max(2) > 0).astype(np.float32)[:, :, None]
    levels = [(rgb * cover, cover)]
    while levels[-1][0].shape[0] > 1:                       # pull: each level averages only the baked texels below it
        c, k = levels[-1]
        s = lambda a: a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]
        levels.append((s(c), s(k)))
    c, k = levels[-1]; up = c / np.maximum(k, 1e-6)
    for c, k in reversed(levels[:-1]):                      # push: empty texels take the coarser level's colour
        up = np.where(k > 0, c / np.maximum(k, 1e-6), up.repeat(2, 0).repeat(2, 1))
    rgb[:] = up
    img.pixels.foreach_set(px)
    return float(1 - cover.mean())


for img in bpy.data.images:
    if img.size[0] >= 1024 and img.size[0] == img.size[1] and img.size[0] & (img.size[0] - 1) == 0:
        print('LO empty texels filled', img.name, round(fill_empty(img), 3))
    if img.size[0] > size:
        img.scale(size, size)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=dst, export_format='GLB', use_selection=True, export_yup=True,
                          export_normals=normals, export_texcoords=True, export_image_format='WEBP', export_image_quality=80,
                          export_meshopt_compression_enable=True,   # WebP + meshopt: less than half the bytes of JPEG + plain buffers; the pages' loaders need MeshoptDecoder
                          export_lights=False, export_cameras=False, export_materials='EXPORT', export_attributes=False,
                          export_vertex_color='NONE')
print('LO', src, before, '->', after, 'turned back', turned)
