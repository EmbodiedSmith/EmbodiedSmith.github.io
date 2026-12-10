# Build the world's street furniture from scanned Poly Haven models as one small GLB: a lamp post, a bench, two ferns.
# Each is one object standing on the ground at the origin, with only its colour texture kept, reduced in size.
# usage: blender -b -P props.py -- ASSET_DIR OUT.glb
import bpy, sys, os
import numpy as np
A, OUT = sys.argv[sys.argv.index('--') + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)

def bring(name):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(A, name, name + '.gltf'))
    return [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
def plain(mat, size, alpha_png=None):
    nt = mat.node_tree; bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    for inp in ('Normal', 'Roughness', 'Metallic'):
        for l in list(bsdf.inputs[inp].links): nt.links.remove(l)
    bsdf.inputs['Metallic'].default_value = 0.0; bsdf.inputs['Roughness'].default_value = 0.7
    for n in list(nt.nodes):
        if n.type == 'TEX_IMAGE' and not n.outputs['Color'].links and not n.outputs['Alpha'].links: nt.nodes.remove(n)
    if alpha_png:
        tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(alpha_png); tex.image.colorspace_settings.name = 'Non-Color'
        nt.links.new(tex.outputs['Color'], bsdf.inputs['Alpha'])
    for n in nt.nodes:
        if n.type == 'TEX_IMAGE' and n.image and max(n.image.size) > size: n.image.scale(size, size)
def join(objs, name, ratio=None):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1: bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active; o.name = name; o.data.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if ratio:
        m = o.modifiers.new('d', 'DECIMATE'); m.ratio = ratio; bpy.ops.object.modifier_apply(modifier='d')
    co = np.empty(len(o.data.vertices) * 3, dtype=np.float32); o.data.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    c = (co.min(axis=0) + co.max(axis=0)) / 2
    for v in o.data.vertices: v.co.x -= c[0]; v.co.y -= c[1]; v.co.z -= co[:, 2].min()
    print('OBJ', name, 'tris', sum(len(p.vertices) - 2 for p in o.data.polygons), 'size', (co.max(axis=0) - co.min(axis=0)).round(2))
    return o

lamp = bring('street_lamp_01')
for m in {s.material for o in lamp for s in o.material_slots}: plain(m, 512)
join(lamp, 'lamp', 0.2)

seat = bring('modular_street_seating')
# one complete bench from the modular set: the 1.85 m seat between its single and double legs. Picked by name, not position:
# the set's 'suspended_support' pieces hang under a seat with no legs and float 10 cm below this one; connectors join modules.
BENCH = {'seat', 'seat_back', 'legs_single', 'legs_double', 'arm_rest_01', 'arm_rest_02', 'back_support_l', 'back_support_r', 'crossbar'}
keep = [o for o in seat if o.name.split('.')[0] in BENCH]
assert len(keep) == len(BENCH), sorted(o.name for o in keep)
for o in seat:
    if o not in keep: bpy.data.objects.remove(o)
for m in {s.material for o in keep for s in o.material_slots}: plain(m, 256)
join(keep, 'bench', 0.45)

fern = sorted(bring('fern_02'), key=lambda o: -len(o.data.polygons))
for m in {s.material for o in fern for s in o.material_slots}: plain(m, 512, os.path.join(A, 'fern_02', 'textures', 'fern_02_alpha_1k.png'))
for o in fern[2:]: bpy.data.objects.remove(o)
join([fern[0]], 'fern_a'); join([fern[1]], 'fern_b')

bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_image_format='WEBP', export_image_quality=82, export_apply=True,
                          export_tangents=False, export_cameras=False, export_lights=False, export_animations=False, use_selection=True)
