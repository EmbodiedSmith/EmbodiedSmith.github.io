# Pack the World's cars from free CC0 models (mint.gg, "Free 3D Models", CC0 1.0, no attribution required):
#   white-suv, gray-crossover-suv, white-electric-hatchback, white-delivery-van
#   https://mint.gg/free-3d-models/<slug>  (download: https://mint.gg/free-3d-models/download/<slug>)
# blender -b -P mint_cars.py -- OUT.glb DIR_WITH_DOWNLOADS
# Each model is one textured mesh (baked colour, normal and ORM maps). Per car this keeps one mesh, scales it to a real
# length, turns the nose to +x, decimates it and shrinks its maps, then exports root car_<type> with child
# car_<type>_body (material "body"). scenery.js multiplies the colour map by tinted(light, dark) and a per-car paint,
# which is why the source cars are white or light grey.
import bpy, bmesh, sys, os, math
from mathutils import Vector, Matrix

CARS = [  # type, file stem, length (m)
    ('suv', 'white-suv', 4.75), ('sedan', 'gray-crossover-suv', 4.5),
    ('hatchback', 'white-electric-hatchback', 4.1), ('van', 'white-delivery-van', 5.9),
]
TRIS = 9000                                   # per car; meshopt keeps ~24 B/tri with uv + normal
MAPS = {'diffuse': 1024, 'orm': 256}             # the normal map is dropped: baked for the dense mesh, it streaked the decimated one
SMOOTH = (0.25, 3)                            # Laplacian smooth (lambda, repeats): irons out the generator's dents and ripples
SHARP = 40                                    # degrees; creases sharper than this keep a hard edge, the rest shade smooth
BUDGET = 1_100_000                            # bytes, the whole GLB

a = sys.argv[sys.argv.index('--') + 1:]
out, src = a[0], a[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
for ty, stem, length in CARS:
    before = set(sc.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(src, stem + '.glb'))
    new = [o for o in sc.objects if o not in before]
    bpy.context.view_layer.update()
    meshes = [o for o in new if o.type == 'MESH']
    assert len(meshes) == 1, (stem, len(meshes))
    o = meshes[0]
    o.data.transform(o.matrix_world); o.parent = None; o.matrix_world.identity()
    for e in new:
        if e is not o:
            bpy.data.objects.remove(e)
    o.data.transform(Matrix.Rotation(math.radians(90), 4, 'Z'))       # source nose points -y; the page wants +x
    pts = [v.co for v in o.data.vertices]
    lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
    s = length / (hi.x - lo.x)
    o.data.transform(Matrix.Scale(s, 4) @ Matrix.Translation((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z)))
    bm = bmesh.new(); bm.from_mesh(o.data)                            # weld the generator's split vertices (1 mm), so
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)          # decimation and smoothing see one closed surface
    bm.to_mesh(o.data); bm.free()
    tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
    bpy.context.view_layer.objects.active = o
    m = o.modifiers.new('ls', 'LAPLACIANSMOOTH'); m.lambda_factor, m.iterations = SMOOTH; m.use_volume_preserve = True
    bpy.ops.object.modifier_apply(modifier='ls')
    m = o.modifiers.new('dec', 'DECIMATE'); m.ratio = min(1, TRIS / tris); m.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier='dec')
    with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
        bpy.ops.mesh.customdata_custom_splitnormals_clear()          # the source's normals belong to the dense mesh
    o.data.shade_smooth(); o.data.set_sharp_from_angle(angle=math.radians(SHARP))
    mat = o.material_slots[0].material
    for n in [n for n in mat.node_tree.nodes if n.type == 'NORMAL_MAP']:
        mat.node_tree.nodes.remove(n)
    mat.name = f'body_{ty}'                    # scenery.js reads the role from the mesh name; material names only need to be unique
    for n in mat.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image:
            n.image.name = f'{ty}_{n.image.name}'
    root = bpy.data.objects.new('car_' + ty, None); sc.collection.objects.link(root)
    o.name = o.data.name = f'car_{ty}_body'; o.parent = root
    print('CAR', ty, tris, '->', sum(len(p.vertices) - 2 for p in o.data.polygons), 'size', tuple(round(v * s, 2) for v in (hi - lo)))
for img in bpy.data.images:
    k = img.name.split('_', 1)[-1].split('.')[0]
    size = MAPS.get(k)
    if size and img.size[0] > size:
        img.scale(size, size)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', use_selection=True, export_yup=True, export_apply=True,
                          export_texcoords=True, export_normals=True, export_materials='EXPORT', export_image_format='WEBP',
                          export_image_quality=80, export_attributes=False, export_vertex_color='NONE',
                          export_lights=False, export_cameras=False, export_meshopt_compression_enable=True)
size = os.path.getsize(out)
print('PACKED', out, size, 'bytes')
assert size < BUDGET, f'{out} is {size} bytes, over {BUDGET}'
