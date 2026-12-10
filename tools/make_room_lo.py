# Low-detail copy of a baked room GLB for the web pages: fewer triangles, smaller atlas.
# blender -b --python make_room_lo.py -- IN.glb OUT.glb RATIO TEXSIZE [nonormals]
# TEXSIZE 'auto': 4096 for rooms over 80 m² of floor (classroom, factory, the long homes), else 2048, so big rooms stay as sharp as small ones.
# 'nonormals' leaves vertex normals out: the site's room viewer draws the baked texture unlit and never reads them.
import bpy, sys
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


def drop_buried(meshes, gap=0.005):
    """Delete upward faces that lie wholly under another surface less than `gap` above them (a floor slab under its
    0.5 mm finish layer: es05, es08, es17). The two are too close for the depth buffer and flicker from a distance."""
    import bmesh
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    UP, n = Vector((0, 0, 1)), 0
    verts, tris = [], []
    for o in meshes:
        o.data.calc_loop_triangles(); base = len(verts)
        verts += [o.matrix_world @ v.co for v in o.data.vertices]
        tris += [tuple(base + i for i in t.vertices) for t in o.data.loop_triangles]
    tree = BVHTree.FromPolygons(verts, tris)
    under = lambda q: tree.ray_cast(q + UP * 1e-4, UP, gap)[0] is not None
    for o in meshes:
        mw, nm = o.matrix_world, o.matrix_world.to_3x3()
        bm = bmesh.new(); bm.from_mesh(o.data)
        dead = []
        for f in bm.faces:
            if (nm @ f.normal).normalized().z < 0.99: continue
            c = mw @ f.calc_center_median()
            if under(c) and all(under((mw @ v.co).lerp(c, 0.02)) for v in f.verts): dead.append(f)   # corners pulled in a little: a ray along the cover's edge misses
        n += len(dead)
        bmesh.ops.delete(bm, geom=dead, context='FACES'); bm.to_mesh(o.data); bm.free()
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
BIG = 0.05   # m²: faces this large are the room's shell (floor, walls); at low ratios the collapse ate them whole (es04, es12)
for o in meshes:
    bpy.context.view_layer.objects.active = o
    keep = {v for p in o.data.polygons if p.area * o.matrix_world.median_scale ** 2 > BIG for v in p.vertices}
    g = o.vertex_groups.new(name='dec')
    g.add([v.index for v in o.data.vertices if v.index not in keep], 1.0, 'REPLACE')   # only these may collapse
    m = o.modifiers.new('dec', 'DECIMATE'); m.decimate_type = 'COLLAPSE'; m.ratio = ratio
    m.use_collapse_triangulate = True; m.vertex_group = 'dec'
    bpy.ops.object.modifier_apply(modifier='dec')
after = sum(len(o.data.polygons) for o in meshes)
for img in bpy.data.images:
    if img.size[0] > size:
        img.scale(size, size)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=dst, export_format='GLB', use_selection=True, export_yup=True,
                          export_normals=normals, export_texcoords=True, export_image_format='WEBP', export_image_quality=80,
                          export_meshopt_compression_enable=True,   # WebP + meshopt: less than half the bytes of JPEG + plain buffers; the pages' loaders need MeshoptDecoder
                          export_lights=False, export_cameras=False, export_materials='EXPORT', export_attributes=False,
                          export_vertex_color='NONE')
print('LO', src, before, '->', after)
