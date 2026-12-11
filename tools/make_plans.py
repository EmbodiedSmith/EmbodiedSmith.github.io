# Floor plans for the Envs page's "pipeline" section, one SVG per scene, drawn from the environment files.
#   blender -b -P tools/make_plans.py -- USDZ_DIR OUT_DIR
# Reads <NN>_<name>_v01.usdz (Blender is only used for its bundled pxr) and tools/work_es<NN>/meta.json (the room's
# inner walls, written by convert.py). The scenes group their prims differently, so a piece is any child of a top-level
# group (split further while it covers most of the room); one holding a dynamic rigid body and under 0.45 m (smaller than a chair) is a task
# object. Drawn like the hand-made meeting-room plan in env.html and styled by the same CSS:
# furniture that holds a task object is .support, other furniture .static, task objects are dots, north is up.
import ast, glob, json, math, os, re, sys
from pxr import Usd, UsdGeom, UsdPhysics

USDZ_DIR, OUT = sys.argv[sys.argv.index('--') + 1:][:2]
HERE = os.path.dirname(os.path.abspath(__file__))
# architecture and fittings, matched at the start of a name: 'light_gray_counter', 'window_table' and 'wallside_bar' are furniture
SHELL = re.compile(r"^(wall|floor|ceiling|window|glass|door|skirting|baseboard|trim|rug|carpet|mat)(_|$)|collision|proxy|bbox|bound"
                   r"|^(lights?|lamps?)$|(_light|lighting|lamp|daylight)$", re.I)
VIEW_W, VIEW_H, X0, X1, Y0, Y1 = 640, 480, 82.0, 558.0, 48.8, 443.2      # the hand-made plan's frame


def names():
    """(zh, en) per es id, from build.py's ES_ROOMS: one list of scene names for the whole site."""
    src = open(os.path.join(HERE, '..', 'build.py'), encoding='utf-8').read()
    node = next(n for n in ast.parse(src).body if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'ES_ROOMS')
    return {i: (zh, en) for i, zh, en in ast.literal_eval(node.value)}


SKIP_GROUP = re.compile(r"material|look|light|physic|shell|finish|exterior|camera|weld|anchor|sky|sun", re.I)
CONTAINER = re.compile(r"replacement|randomi|^layout$|^objects$|^fixtures$|^furniture$", re.I)   # groups whose children are the pieces
WALLISH = 0.12           # m: thinner than this and taller than 2 m is part of a wall (panels, trims), not furniture


def axes(st):
    """Stage coordinates to Blender's (metres, Z up), the frame convert.py measured the room in. Every scene's world
    bounds already come out that way, the cm and Y-up stages (17-21) included: their root transforms convert."""
    return lambda p: (p[0], p[1], p[2])


def footprint(cache, T, prim):
    """The prim's oriented box seen from above: 4 (x, y) corners, its bottom and top z."""
    b = cache.ComputeWorldBound(prim)
    r, m = b.GetRange(), b.GetMatrix()
    if r.IsEmpty():
        return None
    lo, hi = r.GetMin(), r.GetMax()
    pts = [T(m.Transform((x, y, z))) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    zs = [p[2] for p in pts]
    z0 = min(zs)
    flat = [(p[0], p[1]) for p in pts if abs(p[2] - z0) < 1e-6 * max(1, abs(z0)) + 1e-9]
    if len(flat) != 4:                                     # tilted: fall back to the axis-aligned outline
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        flat = [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))]
    else:                                                  # order the corners around their centre
        cx, cy = sum(p[0] for p in flat) / 4, sum(p[1] for p in flat) / 4
        flat.sort(key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
    return flat, z0, max(zs)


def inside(pt, quad):
    x, y = pt
    sign = None
    for (ax, ay), (bx, by) in zip(quad, quad[1:] + quad[:1]):
        c = (bx - ax) * (y - ay) - (by - ay) * (x - ax)
        if abs(c) < 1e-9:
            continue
        if sign is None:
            sign = c > 0
        elif sign != (c > 0):
            return False
    return True


def moves(prim):
    """A dynamic rigid body in this subtree: something a robot can pick up or open."""
    for p in Usd.PrimRange(prim):
        if p.HasAPI(UsdPhysics.RigidBodyAPI):
            rb = UsdPhysics.RigidBodyAPI(p)
            if not rb.GetKinematicEnabledAttr().Get() and rb.GetRigidBodyEnabledAttr().Get() is not False:
                return True
    return False


def units(cache, T, prim, room, depth=0):
    """(name, quad, z0, z1, moves) for each piece under prim. A piece covering most of the room is a group: look inside."""
    (ix0, ix1), (iy0, iy1), floor = room
    out = []
    for c in prim.GetChildren():
        if SHELL.search(c.GetName()) or not (c.IsA(UsdGeom.Imageable) or not c.GetTypeName()):   # typeless prims can be groups too
            continue
        f = footprint(cache, T, c)
        if not f:
            continue
        quad, z0, z1 = f
        xs, ys = [p[0] for p in quad], [p[1] for p in quad]
        w, d = max(xs) - min(xs), max(ys) - min(ys)
        cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        big = w * d > 0.5 * (ix1 - ix0) * (iy1 - iy0) or w > 0.9 * (ix1 - ix0) or d > 0.9 * (iy1 - iy0) or (w * d > 4 and len(c.GetChildren()) > 1)   # es04's restock groups
        if (CONTAINER.search(c.GetName()) or big) and depth < 4:
            out += units(cache, T, c, room, depth + 1)
            continue
        if not (ix0 - 0.2 < cx < ix1 + 0.2 and iy0 - 0.2 < cy < iy1 + 0.2):
            continue                                       # outside the room (the street, the garden)
        if min(w, d) < WALLISH and z1 - z0 > 2.0:
            continue
        mv = moves(c)
        if mv and z0 - floor < 2.2 or z1 - floor > 0.05 and z0 - floor < 1.3 and w * d > 0.003:   # task objects up to the top shelf; furniture: not a rug, not on the wall or ceiling, not a speck
            out.append((c.GetName(), quad, z0, z1, mv))
    return out


def svg(nid, zh, en, meta, furn, tasks):
    # Drawn in the web model's frame (convert.py turned the room by meta's M so its open side faces the viewer), so the
    # plan and the 3D room beside it agree; north is wherever M took it.
    M = meta['M']
    (ax0, ax1), (ay0, ay1) = meta['real_interior_m']['x'], meta['real_interior_m']['y']
    side, crop = meta.get('open_side', 'none'), meta.get('crop')
    if crop is not None and side in ('east', 'west', 'south', 'north'):   # convert.py cut the room off there: so does the plan
        i, sgn = (0, 1) if side == 'east' else (0, -1) if side == 'west' else (1, -1) if side == 'south' else (1, 1)
        kept = lambda c: (c[i] - crop) * sgn <= 0
        furn = [u for u in furn if kept((sum(p[0] for p in u[1]) / 4, sum(p[1] for p in u[1]) / 4))]
        tasks = [t for t in tasks if kept(t)]
        if side == 'east': ax1 = min(ax1, crop)
        elif side == 'west': ax0 = max(ax0, crop)
        elif side == 'south': ay0 = max(ay0, crop)
        else: ay1 = min(ay1, crop)
    tf = lambda x, y: (M[0][0] * x + M[0][1] * y + M[0][3], M[1][0] * x + M[1][1] * y + M[1][3])
    furn = [(n, [tf(*p) for p in q], z0, z1, mv) for n, q, z0, z1, mv in furn]
    tasks = [tf(t[0], t[1]) + (t[2],) for t in tasks]
    cs = [tf(x, y) for x in (ax0, ax1) for y in (ay0, ay1)]
    ix0, ix1, iy0, iy1 = min(c[0] for c in cs), max(c[0] for c in cs), min(c[1] for c in cs), max(c[1] for c in cs)
    nx, ny = M[0][1], M[1][1]                                                  # where north (+y) points now
    w, d = ix1 - ix0, iy1 - iy0
    s = min((X1 - X0) / w, (Y1 - Y0) / d)
    ox, oy = (X0 + X1) / 2 - s * (ix0 + ix1) / 2, (Y0 + Y1) / 2 + s * (iy0 + iy1) / 2
    P = lambda x, y: (round(ox + s * x, 1), round(oy - s * y, 1))          # the model's +y (its back wall) up
    rx0, ry0 = P(ix0, iy1)
    rw, rh = round(s * w, 1), round(s * d, 1)
    poly = lambda q: 'M' + 'L'.join(f'{a} {b}' for a, b in (P(*p) for p in q)) + 'Z'
    sup, sta = [], []
    for name, quad, z0, z1, _ in furn:
        holds = any(inside(t[:2], quad) and z0 - 0.05 <= t[2] <= z1 + 0.15 for t in tasks)
        (sup if holds else sta).append(f'<path d="{poly(quad)}"/>')
    dots = ''.join(f'<circle cx="{a}" cy="{b}" r="2.7"/>' for a, b in (P(t[0], t[1]) for t in tasks))
    g = round(s * 0.5, 1)
    # no count when the scene file marks nothing as movable (retail store, classroom): "0 task objects" reads as a claim
    count = (f' · {len(tasks)} 件任务物体', f' · {len(tasks)} task object' + 's' * (len(tasks) != 1)) if tasks else ('', '')
    title = (f'Floor plan of dataset environment {nid}, {en}, {w:.1f} by {d:.1f} metres, drawn from the environment file: '
             f'{len(furn)} pieces of furniture' + (f' and {len(tasks)} task objects.' if tasks else '.'))
    return (
        f'<svg class="plan" viewBox="0 0 {VIEW_W} {VIEW_H}" role="img" aria-labelledby="plan-t"><title id="plan-t">{title}</title>'
        f'<defs><pattern id="plan-hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><path d="M0 0V5" stroke="var(--mute)" stroke-width="1"/></pattern>'
        f'<pattern id="plan-grid" x="{rx0}" y="{ry0}" width="{g}" height="{g}" patternUnits="userSpaceOnUse">'
        f'<path d="M{g} 0H0V{g}" fill="none" stroke="var(--line)" stroke-width="1"/></pattern></defs>'
        f'<rect class="floor" x="{rx0}" y="{ry0}" width="{rw}" height="{rh}"/><rect class="grid" x="{rx0}" y="{ry0}" width="{rw}" height="{rh}"/>'
        f'<g class="support">{"".join(sup)}</g><g class="static">{"".join(sta)}</g>'
        f'<path class="wall" d="M{rx0} {round(ry0 + rh, 1)}V{ry0}h{rw}v{rh}"/><g class="task sm">{dots}</g>'
        f'<text class="lbl sub zh" x="{X0}" y="30" text-anchor="start">{zh} · 数据集环境 {nid} 的平面布局</text>'
        f'<text class="lbl sub en" x="{X0}" y="30" text-anchor="start">{en} · floor plan of dataset environment {nid}</text>'
        f'<text class="lbl sub zh" x="{X1}" y="30" text-anchor="end">{w:.1f} × {d:.1f} 米{count[0]}</text>'
        f'<text class="lbl sub en" x="{X1}" y="30" text-anchor="end">{w:.1f} × {d:.1f} m{count[1]}</text>'
        f'<g class="north"><path transform="rotate({round(-math.degrees(math.atan2(-nx, ny)))} 610 462)" d="M610 472V452M605.5 457.5L610 452l4.5 5.5"/>'
        f'<text class="lbl sub zh" x="{round(610 + 18 * nx)}" y="{round(462 - 18 * ny + 4)}" text-anchor="middle">北</text>'
        f'<text class="lbl sub en" x="{round(610 + 18 * nx)}" y="{round(462 - 18 * ny + 4)}" text-anchor="middle">N</text></g></svg>')


def main():
    os.makedirs(OUT, exist_ok=True)
    label = names()
    for f in sorted(glob.glob(os.path.join(USDZ_DIR, '*_v01.usdz'))):
        nid = os.path.basename(f)[:2]
        if f'es{nid}' not in label:
            continue                                       # not on the site (es11 was taken off)
        meta_path = os.path.join(HERE, f'work_es{nid}', 'meta.json')
        if not os.path.exists(meta_path):
            print('PLAN skip', nid, '(no meta.json: convert the room first)')
            continue
        meta = json.load(open(meta_path))
        st = Usd.Stage.Open(f)
        T = axes(st)
        cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ['default', 'render'])
        room = (meta['real_interior_m']['x'], meta['real_interior_m']['y'], meta.get('floor_z', 0.0))
        world = st.GetDefaultPrim() or st.GetPrimAtPath('/World')
        found = []
        for g in world.GetChildren():
            if not SKIP_GROUP.search(g.GetName()):
                us = units(cache, T, g, room)
                found += [u[:4] + (True,) for u in us] if g.GetName() == 'Objects' else us   # the dataset's task objects
        # a small piece that moves is a task object (a dot); a big one (a cabinet with doors) stays furniture
        small = lambda q: max(math.dist(q[0], q[1]), math.dist(q[1], q[2])) < 0.45
        tasks = [(sum(p[0] for p in q) / 4, sum(p[1] for p in q) / 4, z0) for _, q, z0, _, mv in found if mv and small(q)]
        furn = [u for u in found if not (u[4] and small(u[1]))]
        zh, en = label[f'es{nid}']
        out = os.path.join(OUT, f'es{nid}.svg')
        open(out, 'w', encoding='utf-8').write(svg(nid, zh, en, meta, furn, tasks))
        print('PLAN', nid, en, 'furniture', len(furn), 'tasks', len(tasks), '->', out)


main()
