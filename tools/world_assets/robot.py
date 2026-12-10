"""The plaza robot: PAL Robotics TIAGo (mobile manipulator) for the World page.

    blender -b -P robot.py -- SRC_DIR OUT.glb

SRC_DIR is a checkout of mujoco_menagerie's pal_tiago (tiago.xml + assets/):
    https://github.com/google-deepmind/mujoco_menagerie/tree/main/pal_tiago   (commit 526cc497, Dec 2026)
    License: Apache-2.0  https://github.com/google-deepmind/mujoco_menagerie/blob/main/pal_tiago/LICENSE
    (Menagerie's MJCF is derived from PAL's tiago_description, also Apache-2.0: https://github.com/pal-robotics/tiago_robot)

Assembles the robot from the MJCF body/geom frames at the "home" keyframe (tiago_position.xml: torso up 0.15 m, arm
tucked), in metres, standing on the ground, centred on base_link (the wheel axle), its front (MJCF +x) turned to glTF
+z, which is the heading scenery.js's tick gives a rover. Groups the geoms by colour into roles (body, dark, metal,
accent), welds, decimates to the triangle budget, and exports root "robot" with children robot_<role>, meshopt.
"""
import bpy, bmesh, sys, os, math
import xml.etree.ElementTree as ET
from mathutils import Vector, Matrix, Quaternion

ROLE = {'white': 'body', 'mercury': 'metal', 'gray70': 'metal', 'gray10': 'dark', 'black': 'dark', 'orange': 'accent'}
COLOUR = {'body': (0.92, 0.93, 0.95, 1), 'metal': (0.7, 0.72, 0.75, 1), 'dark': (0.05, 0.05, 0.06, 1), 'accent': (0.12, 0.27, 1, 1)}
HOME = {'torso_lift_joint': 0.15, 'arm_1_joint': 0.20, 'arm_2_joint': -1.34, 'arm_3_joint': -0.20, 'arm_4_joint': 1.94,
        'arm_5_joint': -1.57, 'arm_6_joint': 1.37}          # the "home" keyframe; every other joint at 0
TRIS = 24000                                                 # triangle budget for the whole robot
FLOOR = 600                                                  # parts this small are not decimated
SHARP = 35                                                   # degrees; creases sharper than this keep a hard edge
MAX_BYTES = 600_000

src, out = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
root_xml = ET.parse(os.path.join(src, 'tiago.xml')).getroot()
meshes = {m.get('name') or os.path.splitext(os.path.basename(m.get('file')))[0]: m for m in root_xml.iter('mesh')}
_cache = {}


def vec(s, d='0 0 0'):
    return Vector([float(x) for x in (s or d).split()])


def frame(el):
    q = Quaternion(vec(el.get('quat'), '1 0 0 0')); q.normalize()   # MJCF quats are w x y z and may be unnormalised
    return Matrix.Translation(vec(el.get('pos'))) @ q.to_matrix().to_4x4()


def mesh_data(name):
    if name not in _cache:
        m = meshes[name]
        bpy.ops.wm.stl_import(filepath=os.path.join(src, 'assets', m.get('file')))
        o = bpy.context.object
        o.data.transform(Matrix.Diagonal(vec(m.get('scale'), '1 1 1').to_4d()))
        if m.get('scale') and math.prod(vec(m.get('scale'))) < 0:
            o.data.flip_normals()                                    # a mirrored mesh turns inside out
        _cache[name] = o.data
        bpy.data.objects.remove(o)
    return _cache[name].copy()


def geom(g, M, placed):
    t = g.get('type', 'mesh')
    if t == 'mesh':
        data = mesh_data(g.get('mesh'))
    else:                                                        # the few primitives: a torso column, wrist flanges
        s = vec(g.get('size'))
        bm = bmesh.new()
        if t == 'box':
            bmesh.ops.create_cube(bm, size=2, matrix=Matrix.Diagonal(s.to_4d()))
        elif t == 'cylinder':
            bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=s[0], radius2=s[0], depth=2 * s[1])
        else:
            raise ValueError('unhandled geom type ' + t)
        data = bpy.data.meshes.new(t); bm.to_mesh(data); bm.free()
    data.transform(M @ frame(g))
    placed.setdefault(ROLE[g.get('material')], []).append(data)


def walk(body, M, placed):
    M = M @ frame(body)
    for j in body.findall('joint'):
        v, t = HOME.get(j.get('name'), 0.0), j.get('type', 'hinge')
        axis = vec(j.get('axis'), '0 0 1')
        if t == 'hinge':
            M = M @ Matrix.Rotation(v, 4, axis)
        elif t == 'slide':
            M = M @ Matrix.Translation(axis * v)
    for g in body.findall('geom'):
        geom(g, M, placed)
    for c in body.findall('body'):
        walk(c, M, placed)


placed = {}
walk(root_xml.find('worldbody/body'), Matrix.Rotation(-math.pi / 2, 4, 'Z'), placed)   # MJCF +x -> Blender -y -> glTF +z
total = sum(len(d.polygons) for ds in placed.values() for d in ds)
keep = lambda n, r: max(min(n, FLOOR), r * n)                 # small parts keep their first FLOOR triangles
lo_r, hi_r = 0.0, 1.0
for _ in range(30):                                          # bisect the ratio that lands on the budget
    r = (lo_r + hi_r) / 2
    lo_r, hi_r = (r, hi_r) if sum(keep(len(d.polygons), r) for ds in placed.values() for d in ds) < TRIS else (lo_r, r)
root = bpy.data.objects.new('robot', None); sc.collection.objects.link(root)
for role, ds in placed.items():
    bm = bmesh.new()
    for d in ds:                                             # decimate each part alone, so collapses never bridge parts
        tmp = bpy.data.objects.new('tmp', d); sc.collection.objects.link(tmp)
        bmesh_tmp = bmesh.new(); bmesh_tmp.from_mesh(d)
        bmesh.ops.remove_doubles(bmesh_tmp, verts=bmesh_tmp.verts, dist=0.0002)
        bmesh.ops.recalc_face_normals(bmesh_tmp, faces=bmesh_tmp.faces); bmesh_tmp.to_mesh(d); bmesh_tmp.free()
        n = len(d.polygons)
        if n > FLOOR:
            tmp.modifiers.new('dec', 'DECIMATE').ratio = keep(n, r) / n
            bpy.context.view_layer.objects.active = tmp
            bpy.ops.object.modifier_apply(modifier='dec')
        bm.from_mesh(d); bpy.data.objects.remove(tmp)
    me = bpy.data.meshes.new('robot_' + role); bm.to_mesh(me); bm.free(); me.validate()
    o = bpy.data.objects.new('robot_' + role, me); sc.collection.objects.link(o); o.parent = root
    mat = bpy.data.materials.new(role); mat.diffuse_color = COLOUR[role]; me.materials.append(mat)
    me.shade_smooth(); me.set_sharp_from_angle(angle=math.radians(SHARP))

pts = [Vector(v.co) for c in root.children for v in c.data.vertices]
lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
for c in root.children:                                          # base_link stays centred; just stand it on the ground
    c.data.transform(Matrix.Translation((0, 0, -lo.z)))
print('ROBOT tris', {c.name: len(c.data.polygons) for c in root.children}, 'of', total,
      'bbox', tuple(round(v, 3) for v in lo), tuple(round(v, 3) for v in hi))

bpy.ops.object.select_all(action='DESELECT')
for o in [root, *root.children]:
    o.select_set(True)
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', use_selection=True, export_yup=True, export_apply=True,
                          export_texcoords=False, export_normals=True, export_materials='EXPORT', export_attributes=False,
                          export_vertex_color='NONE', export_lights=False, export_cameras=False,
                          export_meshopt_compression_enable=True)   # needs MeshoptDecoder on the page (world.html)
size = os.path.getsize(out)
print('ROBOT packed', out, size, 'bytes')
assert size <= MAX_BYTES, f'{out} is {size} bytes, over the {MAX_BYTES} budget'
