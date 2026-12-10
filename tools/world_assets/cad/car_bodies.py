# Curved car bodies for the World page, built in Blender from car_specs.py, joined with the build123d wheels.
#   blender -b -P car_bodies.py -- OUT_DIR WHEEL_DIR      (WHEEL_DIR/<name>.glb from `cad model export`)
# Writes OUT_DIR/<name>.glb per car: objects named by role (body, glass, trim, tyre, rim, lamp, tail), smooth normals
# split only at real creases. Body = quad cage lofted through cross-sections along the car (car_specs.section_half),
# Catmull-Clark subdivided, wheel arches cut round. Glass, lamps, seams, plates, intakes and cladding are thin skins
# grown off the body surface and clipped to their regions, so they follow its curvature.
import bpy, bmesh, sys, os, math
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import car_specs as cs   # noqa: E402

M = 0.001                 # mm -> m
STATIONS = 30             # cross-sections along the length
SUBDIV = 2
DECIMATE = 0.6           # keep this fraction of the subdivided body's faces
CREASE = math.radians(38) # sharper than this stays a hard edge in the normals
SEAM_W = 10


def link(name, me):
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def from_bm(name, bm):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return link(name, me)


def bake(ob):
    """Apply all modifiers."""
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    old = ob.data
    ob.data = me
    bpy.data.meshes.remove(old)
    return ob


def boolean(ob, cutter, op):
    m = ob.modifiers.new("b", 'BOOLEAN')
    m.operation, m.object, m.solver = op, cutter, 'EXACT'
    return bake(ob)


def join(objs, name="cut"):
    bm = bmesh.new()
    for o in objs:
        bm.from_mesh(o.data)
        bpy.data.objects.remove(o)
    return from_bm(name, bm)


def box(c, s, rot_z=0.0, rot_y=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * s[0] * M, v.co.y * s[1] * M, v.co.z * s[2] * M))
    if rot_y:
        bmesh.ops.rotate(bm, verts=bm.verts, matrix=__import__("mathutils").Matrix.Rotation(rot_y, 3, 'Y'))
    if rot_z:
        bmesh.ops.rotate(bm, verts=bm.verts, matrix=__import__("mathutils").Matrix.Rotation(rot_z, 3, 'Z'))
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(c) * M)
    return from_bm("box", bm)


def prism_xz(pts, w, y0=0.0):
    """Side-view polygon (mm) extruded across y0 +- w/2."""
    bm = bmesh.new()
    a = [bm.verts.new(((x * M), (y0 - w / 2) * M, z * M)) for x, z in pts]
    b = [bm.verts.new(((x * M), (y0 + w / 2) * M, z * M)) for x, z in pts]
    bm.faces.new(a)
    bm.faces.new(b[::-1])
    n = len(pts)
    for i in range(n):
        bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    return from_bm("prism", bm)


def cyl_y(x, z, r, w, n=64, y0=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=r * M, radius2=r * M, depth=w * M)
    bmesh.ops.rotate(bm, verts=bm.verts, matrix=__import__("mathutils").Matrix.Rotation(math.pi / 2, 3, 'X'))
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector((x, y0, z)) * M)
    return from_bm("cyl", bm)


def arc_tube(x, z, r_in, r_out, w, a0, a1, n=40):
    """Annular sector solid around the Y axis through (x, z): an arch liner."""
    bm = bmesh.new()
    rings = []
    for k in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * k / n)
        ca, sa = math.cos(a), math.sin(a)
        rings.append([bm.verts.new(((x + r * ca) * M, y * M, (z + r * sa) * M)) for r, y in
                      ((r_in, -w / 2), (r_out, -w / 2), (r_out, w / 2), (r_in, w / 2))])
    for p, q in zip(rings, rings[1:]):
        for i in range(4):
            bm.faces.new((p[i], p[(i + 1) % 4], q[(i + 1) % 4], q[i]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1][::-1])
    return from_bm("liner", bm)


def body_cage(c):
    """Quad cage: one ring per station from car_specs.section_half, mirrored; ends closed by a shrunken ring and a cap."""
    hl = c.L / 2 - 15
    xs = [-hl * math.cos(math.pi * i / (STATIONS - 1)) for i in range(STATIONS)]
    bm = bmesh.new()
    rings = []
    for x in xs:
        half = cs.section_half(c, x)
        ring = [(y, z) for y, z in half] + [(-y, z) for y, z in reversed(half[1:-1])]
        rings.append([(x, y, z) for y, z in ring])
    for end, sx in ((0, -1), (-1, 1)):                 # rounded nose / tail: one more ring pulled in to the middle
        ring = rings[end]
        cy = sum(p[1] for p in ring) / len(ring)
        cz = sum(p[2] for p in ring) / len(ring)
        ky, kz = ((0.92, 0.95) if sx < 0 else (0.8, 0.88)) if c.van else (0.55 + 0.25 * c.boxy, 0.7 + 0.15 * c.boxy)   # van: flat back, upright nose
        extra = [(p[0] + sx * 12, cy + (p[1] - cy) * ky, cz + (p[2] - cz) * kz) for p in ring]
        if end == 0:
            rings.insert(0, extra)
        else:
            rings.append(extra)
    vr = [[bm.verts.new(Vector(p) * M) for p in ring] for ring in rings]
    n = len(vr[0])
    for p, q in zip(vr, vr[1:]):
        for i in range(n):
            bm.faces.new((p[i], p[(i + 1) % n], q[(i + 1) % n], q[i]))
    bm.faces.new(vr[0])
    bm.faces.new(vr[-1][::-1])
    # subdivision creases on the long edges: floor edge, shoulder line, roof edge (boxier for the van)
    crease = bm.edges.layers.float.new("crease_edge")
    half = n // 2 + 1                                  # ring = half (bottom centre..top centre) + mirrored middle
    weights = {1: 0.9, 5: 0.6, 7: 0.95} if c.van else {1: 0.7 + 0.15 * c.boxy, 5: 0.45 + 0.15 * c.boxy, 7: 0.15 + 0.4 * c.boxy}
    for k, wgt in weights.items():
        for i in (k, n - k):
            for p, q in zip(vr[1:-2], vr[2:-1]):
                e = bm.edges.get((p[i], q[i]))
                if e:
                    e[crease] = wgt
    if c.van:                                          # crisp edge round the flat back, softer round the nose
        for ring, wgt in ((vr[1], 0.85), (vr[-2], 0.35)):
            for i in range(n):
                e = bm.edges.get((ring[i], ring[(i + 1) % n]))
                if e:
                    e[crease] = wgt
    return from_bm("body", bm)


def smooth_normals(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0) > CREASE)
    bm.to_mesh(ob.data)
    bm.free()


def skin(body, off, thick, name):
    """Thin shell off mm above the body surface, thick mm deep, following its curvature."""
    ob = link(name, body.data.copy())
    d = ob.modifiers.new("d", 'DISPLACE')
    d.strength, d.mid_level = off * M, 0.0
    s = ob.modifiers.new("s", 'SOLIDIFY')
    s.thickness, s.offset = thick * M, -1.0
    ob["skin"] = True
    return bake(ob)


def clip(body, off, thick, cutters, name, op='INTERSECT'):
    """Skin clipped by every cutter in turn (all must hold)."""
    sk = skin(body, off, thick, name)
    for cut in cutters:
        boolean(sk, cut, op)
        bpy.data.objects.remove(cut)
    return sk


def clip_each(body, off, thick, cutters, name):
    """Skin clipped by each cutter separately (any may hold); overlapping cutters break one combined boolean."""
    sk = skin(body, off, thick, name)
    pieces = []
    for cut in cutters:
        piece = link(name, sk.data.copy())
        boolean(piece, cut, 'INTERSECT')
        bpy.data.objects.remove(cut)
        pieces.append(piece)
    bpy.data.objects.remove(sk)
    out = join(pieces, name)
    out["skin"] = True
    return out


def surface_y(body, x, z, sy=1):
    hit, loc, _, _ = body.ray_cast(Vector((x * M, sy * 3.0, z * M)), Vector((0, -sy, 0)))
    return abs(loc.y) / M if hit else c_half(x)


def surface_z(body, x, y):
    hit, loc, _, _ = body.ray_cast(Vector((x * M, y * M, 4.0)), Vector((0, 0, -1)))
    return loc.z / M if hit else None


def c_half(x):
    return 900.0


def offset_poly(pts, d):
    """Grow a simple polygon (mm) outward by d with mitred corners."""
    area = sum(x0 * z1 - x1 * z0 for (x0, z0), (x1, z1) in zip(pts, pts[1:] + pts[:1]))
    sgn = 1 if area > 0 else -1                        # counter-clockwise: outward normal is (dz, -dx)
    out = []
    n = len(pts)
    for i in range(n):
        a, p, b = pts[i - 1], pts[i], pts[(i + 1) % n]
        def nrm(u, v):
            dx, dz = v[0] - u[0], v[1] - u[1]
            ln = math.hypot(dx, dz) or 1
            return (sgn * dz / ln, -sgn * dx / ln)
        n1, n2 = nrm(a, p), nrm(p, b)
        bx, bz = n1[0] + n2[0], n1[1] + n2[1]
        bl = math.hypot(bx, bz) or 1
        cosh = max(0.35, (bx * n1[0] + bz * n1[1]) / bl)
        out.append((p[0] + bx / bl * d / cosh, p[1] + bz / bl * d / cosh))
    return out


def ribbon(path, w):
    """Side-view polyline (mm) as a closed band w mm wide."""
    left, right = [], []
    for i, p in enumerate(path):
        a, b = path[max(i - 1, 0)], path[min(i + 1, len(path) - 1)]
        dx, dz = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dz) or 1
        nx, nz = -dz / ln * w / 2, dx / ln * w / 2
        left.append((p[0] + nx, p[1] + nz))
        right.append((p[0] - nx, p[1] - nz))
    return left + right[::-1]


def door_path(c, xd):
    """Door shut-line: down from the window line, swinging round a wheel arch it would cross, to the sill."""
    r = c.wheels[1]
    R = r + 95
    zb, _ = cs.z_span(c, xd)
    top, sill = c.belt + 20, zb + 70
    for xw in (cs.xmm(c, x) for x in c.wheels[0]):
        if abs(xd - xw) < R:
            t0 = math.acos((xd - xw) / R)              # where the vertical meets the arch circle (upper half)
            side = 1 if xd > xw else -1                # go round on the door's side of the wheel
            t1 = math.asin(max(-1.0, min(1.0, (sill - r) / R)))
            t1 = t1 if side > 0 else math.pi - t1
            pts = [(xd, top)] + [(xw + R * math.cos(t0 + (t1 - t0) * k / 10), r + R * math.sin(t0 + (t1 - t0) * k / 10)) for k in range(11)]
            return pts
    return [(xd, top), (xd, sill)]


def rearward(pts, d):
    """Convex hull of a polygon and its copy moved d mm towards the tail."""
    cloud = sorted(set(pts) | {(x - d, z) for x, z in pts})
    def half(seq):
        h = []
        for p in seq:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h[:-1]
    return half(cloud) + half(cloud[::-1])


def pillar_quads(c):
    """Black B/C pillars: the gap between consecutive side windows."""
    wins = [cs.side_mm(c, w) for w in c.windows]
    out = []
    for a, b in zip(wins, wins[1:]):
        ca = (sum(p[0] for p in a) / len(a), sum(p[1] for p in a) / len(a))
        cb = (sum(p[0] for p in b) / len(b), sum(p[1] for p in b) / len(b))
        pa = sorted(a, key=lambda p: math.dist(p, cb))[:2]
        pb = sorted(b, key=lambda p: math.dist(p, ca))[:2]
        if min(math.dist(p, q) for p in pa for q in pb) > 300:
            continue
        quad = pa + pb
        cx, cz = sum(p[0] for p in quad) / 4, sum(p[1] for p in quad) / 4
        out.append(sorted(quad, key=lambda p: math.atan2(p[1] - cz, p[0] - cx)))
    return out


def strip_hidden(ob, body, keep_down=False):
    """Drop the faces of a skin that face into the body (the solidify's inner layer and walls) or the ground."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    dead = []
    for f in bm.faces:
        ok, _, n, _ = body.closest_point_on_mesh(f.calc_center_median())
        if not ok or f.normal.dot(n) < 0.3 or (not keep_down and f.normal.z < -0.6) or (ob.get("no_top") and f.normal.z > 0.8):
            dead.append(f)
    bmesh.ops.delete(bm, geom=dead, context='FACES')
    bm.to_mesh(ob.data)
    bm.free()
    return ob


def seam_slabs(c):
    """Thin slabs whose intersection with a skin are the shut-lines (see v3 cars.py)."""
    r, H, L, W = c.wheels[1], c.H, c.L, c.W
    zs, b, big = r * 0.75, c.belt, c.W + 400
    out = [prism_xz(ribbon(door_path(c, cs.xmm(c, x)), SEAM_W), big) for x in c.doors]
    fx, rx = cs.xmm(c, c.wheels[0][0]), cs.xmm(c, c.wheels[0][1])
    zf = min(z for _, z in cs.side_mm(c, c.head)) - 40
    zr = min(z for _, z in cs.side_mm(c, c.tail)) - 60
    out += [box((L / 2 - 200, 0, zf), (420, big, SEAM_W)), box((fx + r + 120, 0, (r + zf) / 2), (SEAM_W, big, zf - r)),
            box((-L / 2 + 200, 0, zr), (420, big, SEAM_W)), box((rx - r - 120, 0, (r + zr) / 2), (SEAM_W, big, max(zr - r, 40)))]
    cowl = min(cs.side_mm(c, c.screens[0]), key=lambda p: p[1])
    if not c.van:
        ln = L / 2 - cowl[0] - 100                   # stop short of the cowl, or the line climbs the A-pillar
        out += [box((cowl[0] + 150 + ln / 2, sy * W * 0.34, b), (ln, SEAM_W, 800)) for sy in (-1, 1)]
    if c.name == "sedan":
        rear = min(cs.side_mm(c, c.screens[1]), key=lambda p: p[1])
        ln = rear[0] + L / 2 + 50
        out += [box((rear[0] - 60, 0, b + 100), (SEAM_W, W * 0.7, 500))]
        out += [box((rear[0] - ln / 2, sy * W * 0.34, b), (ln, SEAM_W, 900)) for sy in (-1, 1)]
    else:
        ys = (0,) if c.van else (-W * 0.36, W * 0.36)
        out += [box((-L / 2 + 200, y, (zr + H) / 2), (420, SEAM_W, H - zr)) for y in ys]
    if c.van:
        x0, x1 = cs.xmm(c, 315), -L / 2 + 150
        out.append(box(((x0 + x1) / 2, 0, b - 10), (abs(x0 - x1), big, 24)))
    return join(out)


def by_role(objs):
    """Join objects that share a role name (body, body.001 ...) into one mesh object named by the role."""
    groups = {}
    for o in objs:
        groups.setdefault(o.name.split(".")[0].split("/")[-1], []).append(o)
    out = []
    for role, group in groups.items():
        for o in group:
            o.data.transform(o.matrix_world)
            o.matrix_world.identity()
        keep = group[0]
        if len(group) > 1:
            with bpy.context.temp_override(active_object=keep, selected_editable_objects=group):
                bpy.ops.object.join()
        keep.name = keep.data.name = role
        out.append(keep)
    return out


def build_car(c, wheel_glb, out_glb):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=wheel_glb)
    wheels = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    for o in wheels:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
    r = c.wheels[1]
    wx = [cs.xmm(c, x) for x in c.wheels[0]]

    body = body_cage(c)
    sub = body.modifiers.new("s", 'SUBSURF')
    sub.levels = sub.render_levels = SUBDIV
    bake(body)
    for x in wx:
        cy = cyl_y(x, r, r + 55, c.W + 400)
        boolean(body, cy, 'DIFFERENCE')
        bpy.data.objects.remove(cy)
    if DECIMATE < 1:
        d = body.modifiers.new("d", 'DECIMATE')
        d.ratio = DECIMATE
        bake(body)

    parts = []
    screen_w = c.W * (0.8 if c.van else c.roof_w) - 80
    screens = [cs.side_mm(c, w) for w in c.screens]
    screens = screens[:1] + [rearward(p, 450) for p in screens[1:]]   # the tailgate bulges back past the side-view outline
    cut = [prism_xz(cs.side_mm(c, w), c.W + 400) for w in c.windows] + [prism_xz(p, screen_w) for p in screens]
    parts.append(clip_each(body, 4, 6, cut, "glass"))
    frit = [prism_xz(offset_poly(cs.side_mm(c, w), 35), c.W + 400) for w in c.windows]
    frit += [prism_xz(offset_poly(p, 22), screen_w + 50) for p in screens]
    frit += [prism_xz(q, c.W + 400) for q in pillar_quads(c)]
    parts.append(clip_each(body, 2.5, 5, frit, "trim"))           # black frit / rubber round the glass, black pillars
    corners = lambda: join([box((0, sy * c.W * 0.37, c.H / 2), (c.L + 400, c.W * 0.3, c.H * 2)) for sy in (-1, 1)])
    head = lambda grow, wd: [prism_xz(offset_poly(cs.side_mm(c, c.head), grow), wd)] + ([] if c.lightbar else [corners()])
    face_parts = [clip(body, 5, 7, head(28, c.W - 60), "trim"),   # dark lamp housing showing round the lens
                  clip(body, 8, 10, head(0, c.W - 100), "lamp"),
                  clip(body, 5, 7, [prism_xz(offset_poly(cs.side_mm(c, c.tail), 22), c.W - 30), corners()], "trim"),
                  clip(body, 8, 10, [prism_xz(cs.side_mm(c, c.tail), c.W - 60), corners()], "tail")]
    for o in face_parts:
        o["no_top"] = True                             # keep lamps off the bonnet / boot lid
    parts += face_parts
    if c.grille:
        z0, z1, hw, bars, chrome = c.grille
        parts.append(clip(body, 2, 5, [box((c.L / 2 - 150, 0, (z0 + z1) / 2), (360, 2 * hw, z1 - z0))], "trim"))
        pitch = (z1 - z0) / (bars + 1)
        slats = [box((c.L / 2 - 150, 0, z0 + pitch * (k + 1)), (360, 2 * hw - 40, 22)) for k in range(bars)]
        parts.append(clip(body, 7, 6, [join(slats)], "rim" if chrome else "trim"))
        parts.append(clip(body, 9, 6, [box((c.L / 2 - 150, 0, z1 + 45), (360, 90, 55))], "rim"))   # badge spot
    if c.fogs:
        yo, f0, f1, fw = c.fogs
        parts.append(clip(body, 2, 5, [join([box((c.L / 2 - 150, sy * yo, (f0 + f1) / 2), (360, fw, f1 - f0)) for sy in (-1, 1)])], "trim"))
    parts.append(clip(body, 1.5, 4, [seam_slabs(c)], "trim"))
    zr = min(z for _, z in cs.side_mm(c, c.tail)) - 60
    zi = r * 0.45
    intakes = [box((-c.L / 2 + 150, 0, zi + 110), (360, c.W * 0.6, 220))]
    if not c.grille or c.grille[0] > zi + 260:
        intakes.append(box((c.L / 2 - 150, 0, zi + 110), (360, c.W * 0.6, 180)))
    parts.append(clip(body, 3, 6, [join(intakes)], "trim"))
    parts.append(clip(body, 3.5, 6, [join([box((c.L / 2 - 150, 0, zi + 320), (360, 520, 115)),
                                           box((-c.L / 2 + 150, 0, zr + 115), (360, 520, 115))])], "trim"))
    if c.van:                                          # black bumpers front and rear, rub strip along the flanks
        vb = [box((c.L / 2 - 250, 0, 300), (500, c.W + 400, 1000)), box((-c.L / 2 + 150, 0, 250), (300, c.W + 400, 900)),
              box((0, 0, 525), (c.L - 900, c.W + 400, 90))]
        parts.append(clip_each(body, 5, 9, vb, "trim"))
    if c.clad_z:
        parts.append(clip(body, 5, 9, [box((0, 0, c.clad_z / 2 - 100), (c.L + 400, c.W + 400, c.clad_z + 200))], "trim"))
        parts.append(clip(body, 5, 9, [join([cyl_y(x, r, r + 135, c.W + 400) for x in wx])], "trim"))
    for x in wx:                                     # flared lips round each arch, liners inside
        for sy in (-1, 1):
            yf = surface_y(body, x, r + 70, sy) - 18
            bpy.ops.mesh.primitive_torus_add(major_radius=(r + 72) * M, minor_radius=24 * M, major_segments=40,
                                             minor_segments=6, location=(x * M, sy * yf * M, r * M), rotation=(math.pi / 2, 0, 0))
            t = bpy.context.active_object
            bm = bmesh.new()
            bm.from_mesh(t.data)
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if (t.matrix_world @ v.co).z < r * 0.5 * M], context='VERTS')
            bm.to_mesh(t.data)
            bm.free()
            t.data.transform(t.matrix_world)
            t.matrix_world.identity()
            t.name = "trim" if (c.clad_z or c.van) else "body"
            parts.append(t)
        parts.append(arc_tube(x, r, r + 30, r + 50, c.W - 150, -15, 195, n=24))
        parts[-1].name = "trim"
    mx = cs.xmm(c, c.mirror_x)
    for sy in (-1, 1):                               # mirrors on arms, door pulls
        ys = surface_y(body, mx, c.belt + 60, sy)
        arm = box((mx + 10, sy * (ys + 30), c.belt + 60), (110, 90, 40))
        cap = box((mx - 10, sy * (ys + 110), c.belt + 115), (150, 120, 125))
        bv = cap.modifiers.new("bv", 'BEVEL')
        bv.width, bv.segments = 30 * M, 3
        bake(cap)
        arm.name = cap.name = "body"
        parts += [arm, cap]
        for x in c.doors[1:]:
            hx = cs.xmm(c, x) + 170
            h = box((hx, sy * (surface_y(body, hx, c.belt - 110, sy) + 4), c.belt - 110), (150, 26, 30))
            h.name = "trim"
            parts.append(h)
    cowl = min(cs.side_mm(c, c.screens[0]), key=lambda p: p[1])
    zc = surface_z(body, cowl[0] - 40, 0) or cowl[1]
    w = box((cowl[0] - 40, 0, zc + 12), (24, c.W * 0.5, 14), rot_z=math.radians(6))
    w.name = "trim"
    parts.append(w)
    if c.rails:
        rw = c.W * c.roof_w / 2
        for sy in (-1, 1):
            zt = surface_z(body, -c.L * 0.14, sy * rw * 0.8)
            rail = box((-c.L * 0.145, sy * rw * 0.8, zt + 35), (c.L * 0.36, 45, 55))
            bv = rail.modifiers.new("bv", 'BEVEL')
            bv.width, bv.segments = 18 * M, 2
            bake(rail)
            rail.name = "trim"
            parts.append(rail)
    if c.exhaust:
        for sy in (-1, 1):
            hit, loc, _, _ = body.ray_cast(Vector((-4.0, sy * 0.45, (r * 0.45 + 60) * M)), Vector((1, 0, 0)))
            xr = loc.x / M if hit else -c.L / 2
            t = box((xr + 20, sy * 450, r * 0.45 + 60), (120, 180, 70))
            bv = t.modifiers.new("bv", 'BEVEL')
            bv.width, bv.segments = 20 * M, 2
            bake(t)
            t.name = "rim"
            parts.append(t)
    for o in parts:
        if o.get("skin"):
            strip_hidden(o, body)
    for o in [body] + parts:
        smooth_normals(o)
    final = by_role([body] + parts + wheels)       # pack_glb wants exactly one object per role
    bpy.ops.object.select_all(action='DESELECT')
    for o in final:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', use_selection=True, export_yup=True, export_apply=True,
                              export_texcoords=False, export_normals=True, export_materials='NONE', export_attributes=False)
    print("BODY", c.name, {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in final})


if __name__ == "__main__":
    out_dir, wheel_dir = sys.argv[sys.argv.index("--") + 1:][:2]
    only = sys.argv[sys.argv.index("--") + 3:]
    for c in cs.CARS:
        if not only or c.name in only:
            build_car(c, os.path.join(wheel_dir, c.name + ".glb"), os.path.join(out_dir, c.name + ".glb"))
