# Render an Envs cover still of a converted room from its full baked web model (rooms/<id>.glb, the 8192 light-baked
# atlas), shown unlit exactly as the site shows it. Cycles on the GPU.
#   blender -b -P tools/render_still.py -- rooms/<id>.glb media/s<NN>.jpg [WIDTH]
# STILL_CAM=x,y,z,rx,ry,rz (as printed on the CAM line) renders from that camera instead.
# convert.py writes the room with its open (front) side facing glTF +z, i.e. Blender -Y, floor at z=0. The camera stands
# along the open side, a little above head height, at the spot (found by ray casts) that sees furthest into the room.
import bpy, os, sys
from mathutils import Vector

a = sys.argv[sys.argv.index('--') + 1:]
src, out = a[0], a[1]
W = int(a[2]) if len(a) > 2 else 2560
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
sc = bpy.context.scene
ms = [o for o in sc.objects if o.type == 'MESH']
for o in ms:                                   # the atlas already holds the lighting: show it as emission
    for slot in o.material_slots:
        m = slot.material
        if not m or not m.use_nodes: continue
        nt = m.node_tree
        tex = next((n for n in nt.nodes if n.type == 'TEX_IMAGE'), None)
        outn = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
        if not tex: continue
        tex.interpolation = 'Cubic'
        em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(tex.outputs['Color'], em.inputs['Color'])
        nt.links.new(em.outputs['Emission'], outn.inputs['Surface'])
pts = [o.matrix_world @ Vector(c) for o in ms for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
w, d, h = hi.x - lo.x, hi.y - lo.y, hi.z - lo.z
cam = bpy.data.objects.new('still', bpy.data.cameras.new('still')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 20
eye = min(2.3, h * 0.72)                               # a little above head height, looking across the room
dg = bpy.context.evaluated_depsgraph_get()
def open_view(c, t):                                   # how far you can see from c towards t: median of a small fan of rays
    base = (t - c).normalized(); ds = []
    for dx in (-0.3, -0.15, 0, 0.15, 0.3):
        for dz in (-0.15, 0, 0.1):
            v = (base + Vector((dx, 0, dz))).normalized()
            hit, loc, *_ = sc.ray_cast(dg, c, v, distance=60)
            ds.append((loc - c).length if hit else 60)
    return sorted(ds)[len(ds) // 2]
best = None                                            # stand along the open front: the spot that sees furthest into the room
for fx in (0.08, 0.2, 0.35, 0.5, 0.65, 0.8, 0.92):
    for fy in (0.1, 0.2):
        c = Vector((lo.x + w * fx, lo.y + d * fy, eye))
        t = Vector((lo.x + w * (1 - fx * 0.6 if fx > 0.5 else 0.4 + fx * 0.6), lo.y + d * 0.72, 0.6))
        score = min(open_view(c, t), d)
        if not best or score > best[0] + 0.3: best = (score, c, t)
_, c, target = best
cam.location = c
cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
if os.environ.get('STILL_CAM'):                        # a fixed camera (x,y,z,rx,ry,rz) from an earlier run: before/after pairs
    v = [float(t) for t in os.environ['STILL_CAM'].split(',')]
    cam.location, cam.rotation_euler = v[:3], v[3:]
print('CAM', ','.join(f'{t:.4f}' for t in (*cam.location, *cam.rotation_euler)))
sc.world = bpy.data.worlds.new('w'); sc.world.use_nodes = True         # rooms without a ceiling show the site's pale sky
bg = sc.world.node_tree.nodes['Background']; bg.inputs['Color'].default_value = (0.9, 0.91, 0.93, 1); bg.inputs['Strength'].default_value = 1
sc.view_settings.view_transform = 'Standard'
sc.render.engine = 'CYCLES'; sc.cycles.samples = 64; sc.cycles.use_denoising = False
p = bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type = 'OPTIX'; p.get_devices()
for dv in p.devices: dv.use = dv.type == 'OPTIX'
sc.cycles.device = 'GPU'
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, W * 9 // 16, 100
sc.render.image_settings.file_format = 'JPEG'; sc.render.image_settings.quality = 90
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
print('STILL', out, 'room', round(w, 2), round(d, 2), round(h, 2))
