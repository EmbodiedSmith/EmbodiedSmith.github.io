# Render an Envs cover still of a converted room from its full baked web model (rooms/<id>.glb, the 8192 light-baked
# atlas), shown unlit exactly as the site shows it. Cycles on the GPU.
#   blender -b -P tools/render_still.py -- rooms/<id>.glb media/s<NN>.jpg [WIDTH]
#   blender -b -P tools/render_still.py -- rooms/<id>.glb /tmp/tour/<id>/f_ 1920 tour   (8 s walk-in, PNG frames)
# STILL_CAM=x,y,z,rx,ry,rz (as printed on the CAM line) renders from that camera instead.
# convert.py writes the room with its open (front) side facing glTF +z, i.e. Blender -Y, floor at z=0. The camera stands
# along the open side, a little above head height, at the spot (found by ray casts) that sees furthest into the room.
import bpy, os, sys
from mathutils import Vector

a = sys.argv[sys.argv.index('--') + 1:]
src, out = a[0], a[1]
W = int(a[2]) if len(a) > 2 else 2560
FULL = src.endswith('.blend')                          # convert.py's prep.blend made with --tris 1e9: the dataset scene itself,
if FULL:                                               # every triangle and texture, lit by its own lights
    bpy.ops.wm.open_mainfile(filepath=src)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
sc = bpy.context.scene
ms = [o for o in sc.objects if o.type == 'MESH' and o.visible_get()]
if FULL:                                               # window backdrops: a building face in shade outside reads as a hole
    for m in bpy.data.materials:
        if not m.get('sky') or not m.use_nodes: continue
        nt = m.node_tree; tex = next(n for n in nt.nodes if n.type == 'TEX_IMAGE'); bs = nt.nodes['Principled BSDF']
        mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'SCREEN'; mix.inputs['Factor'].default_value = 1
        mix.inputs['B'].default_value = (0.16, 0.2, 0.27, 1)
        nt.links.new(tex.outputs['Color'], mix.inputs['A']); nt.links.new(mix.outputs['Result'], bs.inputs['Emission Color'])
for o in ([] if FULL else ms):                                   # the atlas already holds the lighting: show it as emission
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
    c = Vector(v[:3]); target = c + cam.rotation_euler.to_matrix() @ Vector((0, 0, -3))   # the tour walks from here too
print('CAM', ','.join(f'{t:.4f}' for t in (*cam.location, *cam.rotation_euler)))
if not FULL:
    sc.world = bpy.data.worlds.new('w'); sc.world.use_nodes = True         # rooms without a ceiling show the site's pale sky
    bg = sc.world.node_tree.nodes['Background']; bg.inputs['Color'].default_value = (0.9, 0.91, 0.93, 1); bg.inputs['Strength'].default_value = 1
    sc.view_settings.view_transform = 'Standard'
if FULL and os.environ.get('STILL_EXP'):                # stops added on top of the scene's own (dim rooms 13-16)
    sc.view_settings.exposure += float(os.environ['STILL_EXP'])
FILL = os.environ.get('STILL_FILL') or (sc.get('still_fill') if FULL else None)   # full.blend of a dim room carries its own
if FULL and FILL:               # W per m² of floor from one warm ceiling panel: rooms with almost no lights of their own
    L = bpy.data.lights.new('fill', 'AREA'); L.shape = 'RECTANGLE'; L.size, L.size_y = w * 0.8, d * 0.8
    L.color = (1.0, 0.95, 0.88); L.energy = float(FILL) * w * d
    lo_ = bpy.data.objects.new('fill', L); sc.collection.objects.link(lo_)
    lo_.location = ((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, min(hi.z, 2.9) - 0.05)
    wn = sc.world.node_tree if sc.world and sc.world.use_nodes else None   # open doorways: pale to the camera, not black; lighting unchanged
    wout = next((n for n in wn.nodes if n.type == 'OUTPUT_WORLD'), None) if wn else None
    if wout and wout.inputs['Surface'].is_linked:
        lp = wn.nodes.new('ShaderNodeLightPath'); pale = wn.nodes.new('ShaderNodeBackground'); pale.inputs['Color'].default_value = (0.8, 0.81, 0.83, 1)
        mx = wn.nodes.new('ShaderNodeMixShader'); wn.links.new(wout.inputs['Surface'].links[0].from_socket, mx.inputs[1])
        wn.links.new(pale.outputs[0], mx.inputs[2]); wn.links.new(lp.outputs['Is Camera Ray'], mx.inputs['Fac']); wn.links.new(mx.outputs[0], wout.inputs['Surface'])
if FULL and os.environ.get('STILL_BOUNCES'):
    sc.cycles.max_bounces = sc.cycles.diffuse_bounces = sc.cycles.glossy_bounces = int(os.environ['STILL_BOUNCES'])
sc.render.engine = 'CYCLES'; sc.cycles.samples = 64; sc.cycles.use_denoising = False
p = bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type = 'OPTIX'; p.get_devices()
for dv in p.devices: dv.use = dv.type == 'OPTIX'
sc.cycles.device = 'GPU'
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, W * 9 // 16, 100
TOUR = len(a) > 3 and a[3] == 'tour'
if TOUR:                                               # a slow walk in from the still's spot: frame 1 is the still
    F = int(os.environ.get('TOUR_FRAMES', 192))        # 8 s at 24 fps
    fwd = target - c; fwd.z = 0; fwd.normalize()
    hit, loc, *_ = sc.ray_cast(dg, c, fwd, distance=60)
    step = max(0.0, min(((loc - c).length if hit else 6) - 1.5, d * 0.35, 2.5))   # stop well short of what is ahead
    end = c + fwd * step
    turn = 0.22 if open_view(end, end + fwd.cross(Vector((0, 0, 1))) * -3) > open_view(end, end + fwd.cross(Vector((0, 0, 1))) * 3) else -0.22
    sc.frame_start, sc.frame_end = 1, F; sc.render.fps = 24
    r0 = cam.rotation_euler.copy()
    cam.location = c; cam.rotation_euler = r0
    cam.keyframe_insert('location', frame=1); cam.keyframe_insert('rotation_euler', frame=1)
    cam.location = end; cam.rotation_euler = (r0.x, r0.y, r0.z + turn)
    cam.keyframe_insert('location', frame=F); cam.keyframe_insert('rotation_euler', frame=F)
    sc.cycles.samples = int(os.environ.get('TOUR_SPP', 128 if FULL else 24))
    if FULL: sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'; sc.cycles.denoising_use_gpu = True
    else: sc.cycles.max_bounces = 0                    # the atlas is already lit
    sc.render.image_settings.file_format = 'PNG'
    sc.render.filepath = out                           # a directory prefix, e.g. /tmp/tour/es04/f_
    bpy.ops.render.render(animation=True)
    print('TOUR', out, F, 'frames, walked', round(step, 2), 'm, turned', turn)
    sys.exit(0)
sc.render.image_settings.file_format = 'JPEG'; sc.render.image_settings.quality = 90
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
print('STILL', out, 'room', round(w, 2), round(d, 2), round(h, 2))
