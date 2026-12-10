# Render a scanned tree as three upright "cards": the tree seen level from three directions 60 degrees apart, on a
# transparent ground, with one vertical axis through the foot of the trunk at the centre of every picture.
# usage: blender -b -P tree_cards.py -- TREE.gltf LEAVES_ALPHA.png OUT_PREFIX [width_px=1024] [exposure=0]
# writes OUT_PREFIX_0.png .. _2.png and OUT_PREFIX.json {"half": half width in m, "height": m}
import bpy, sys, math, json
import numpy as np
from mathutils import Vector
src, alpha_png, out = sys.argv[sys.argv.index('--') + 1:][:3]
rest = sys.argv[sys.argv.index('--') + 4:]
WPX = int(rest[0]) if rest else 1024
EXPO = float(rest[1]) if len(rest) > 1 else 0.0

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
sc = bpy.context.scene
for m in bpy.data.materials:
    nt = m.node_tree; bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if not bsdf: continue
    for name in ('Normal',):                                  # the scan's normal maps cost time and add nothing at this size
        for l in list(bsdf.inputs[name].links): nt.links.remove(l)
    if 'leaves' in m.name:
        tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(alpha_png); tex.image.colorspace_settings.name = 'Non-Color'
        nt.links.new(tex.outputs['Color'], bsdf.inputs['Alpha'])
        try: bsdf.inputs['Subsurface Weight'].default_value = 0.0
        except Exception: pass

pts = []
for o in sc.objects:
    if o.type != 'MESH': continue
    co = np.empty(len(o.data.vertices) * 3, dtype=np.float32); o.data.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    M = np.array(o.matrix_world); pts.append(co @ M[:3, :3].T + M[:3, 3])
P = np.concatenate(pts)
zmin, zmax = float(P[:, 2].min()), float(P[:, 2].max())
foot = P[P[:, 2] < zmin + 0.12][:, :2].mean(axis=0)
rad = np.hypot(P[:, 0] - foot[0], P[:, 1] - foot[1])
half = float(np.percentile(rad, 99.9)) * 1.02
H = (zmax - zmin) * 1.02
print('foot', foot, 'half', half, 'height', H, 'verts', len(P))

w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = (1.0, 1.0, 1.0, 1); bg.inputs[1].default_value = 1.15
sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); sc.collection.objects.link(sun)
sun.data.energy = 2.6; sun.data.angle = math.radians(18); sun.rotation_euler = (math.radians(38), 0, math.radians(35))

cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.clip_start = 0.1; cam.data.clip_end = 200
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 96; sc.cycles.use_denoising = False
sc.cycles.max_bounces = 4; sc.cycles.transparent_max_bounces = 24
sc.render.film_transparent = True
sc.render.resolution_x = WPX; sc.render.resolution_y = int(round(WPX * H / (2 * half))); sc.render.resolution_percentage = 100
cam.data.ortho_scale = max(2 * half, H)
sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.view_settings.exposure = EXPO
sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'; sc.render.image_settings.color_depth = '8'
for k in range(3):
    a = math.radians(60 * k)
    c = Vector((foot[0] + math.cos(a) * 60, foot[1] + math.sin(a) * 60, zmin + H / 2))
    cam.location = c
    d = Vector((foot[0], foot[1], zmin + H / 2)) - c
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = f'{out}_{k}.png'
    bpy.ops.render.render(write_still=True)
json.dump({'half': half, 'height': H, 'px': [sc.render.resolution_x, sc.render.resolution_y]}, open(out + '.json', 'w'))
