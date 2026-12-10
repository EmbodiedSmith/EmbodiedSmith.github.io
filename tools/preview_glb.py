# Render a baked room GLB unlit (like the site viewer) from a high corner: blender -b -P preview_glb.py -- IN.glb OUT.png
import bpy, sys, math
from mathutils import Vector
src, out = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
sc = bpy.context.scene
ms = [o for o in sc.objects if o.type == 'MESH']
for o in ms:                                  # unlit: baked colour straight to emission
    for s in o.material_slots:
        nt = s.material.node_tree
        tex = next(n for n in nt.nodes if n.type == 'TEX_IMAGE')
        em = nt.nodes.new('ShaderNodeEmission'); outn = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
        nt.links.new(tex.outputs[0], em.inputs[0]); nt.links.new(em.outputs[0], outn.inputs[0])
import bmesh
for o in ms:                                  # cutaway: drop ceiling, cull back faces (near walls)
    bm = bmesh.new(); bm.from_mesh(o.data)
    zt = max(v.co.z for v in bm.verts) - 0.25
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if min(v.co.z for v in f.verts) > zt], context='FACES')
    bm.to_mesh(o.data); bm.free()
    for s in o.material_slots: s.material.use_backface_culling = True
pts = [o.matrix_world @ Vector(c) for o in ms for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
c = (lo + hi) / 2; r = (hi - lo).length
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam)
cam.location = c + Vector((0.55, -0.75, 0.9)).normalized() * r * 1.1
cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
cam.data.lens = 30; sc.camera = cam
sc.render.engine = 'BLENDER_EEVEE'; sc.view_settings.view_transform = 'Standard'
sc.render.resolution_x, sc.render.resolution_y = 1280, 800
sc.render.filepath = out; bpy.ops.render.render(write_still=True)
