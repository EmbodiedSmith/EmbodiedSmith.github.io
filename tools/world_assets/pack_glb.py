# Pack several asset GLBs into one for the World page.
#   blender -b -P pack_glb.py -- OUT.glb PREFIX A.glb [B.glb ...]
# Each input becomes one root object "<PREFIX><file stem>" standing at the origin. Below it, one mesh per part
# role; every mesh's material is shared and named by that role (body, glass, wall, leaf ...), which is what
# scenery.js tints by: tinted(light, dark) per role, so the theme switch reaches every asset.
# Roles come from the input's object names (cad exports label each part) or, failing that, its material names.
import bpy, sys, os, re
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
out, prefix, files = a[0], a[1], a[2:]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
mats = {}


def role_mat(role):
    if role not in mats:
        m = bpy.data.materials.new(role)
        m.diffuse_color = (0.8, 0.8, 0.8, 1)
        mats[role] = m
    return mats[role]


def strip(n):
    return re.sub(r"\.\d{3}$", "", n)


for f in files:
    before = set(sc.objects)
    bpy.ops.import_scene.gltf(filepath=f)
    new = [o for o in sc.objects if o not in before]
    bpy.context.view_layer.update()
    root = bpy.data.objects.new(prefix + os.path.splitext(os.path.basename(f))[0], None)
    sc.collection.objects.link(root)
    by_role = {}
    for o in new:
        if o.type != 'MESH':
            continue
        o.data = o.data.copy()
        o.data.transform(o.matrix_world)                 # bake the cad export's mm->m scale and Y-up rotation
        o.parent = None
        o.matrix_world.identity()
        mname = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else ""
        role = strip(o.name) if not o.name.startswith(("Mesh", "Object")) else strip(mname) or "part"
        role = role.split("/")[-1]
        o.data.materials.clear()
        o.data.materials.append(role_mat(role))
        by_role.setdefault(role, []).append(o)
    for role, objs in by_role.items():                   # one mesh per role under the root
        bpy.ops.object.select_all(action='DESELECT')
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]
        if len(objs) > 1:
            bpy.ops.object.join()
        j = bpy.context.view_layer.objects.active
        j.name = j.data.name = f"{root.name}_{role}"
        j.parent = root
    for o in new:                                        # drop the imported empties
        if o.name in bpy.data.objects and o.type != 'MESH':
            bpy.data.objects.remove(o)
    # stand it on the ground, centred
    pts = [c.matrix_world @ Vector(v) for c in root.children for v in c.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    shift = Vector((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z))
    for c in root.children:
        c.data.transform(__import__("mathutils").Matrix.Translation(shift))
    print("PACK", root.name, {r: sum(len(p.vertices) - 2 for p in sc.objects[f"{root.name}_{r}"].data.polygons) for r in by_role},
          "size", tuple(round(v, 2) for v in (hi - lo)))

bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', use_selection=True, export_yup=True, export_apply=True,
                          export_texcoords=False, export_normals=True, export_materials='EXPORT', export_attributes=False,
                          export_vertex_color='NONE', export_lights=False, export_cameras=False,
                          export_draco_mesh_compression_enable=False, export_meshopt_compression_enable=True)   # needs MeshoptDecoder on the page (world.html)
print("PACKED", out, os.path.getsize(out), "bytes")
