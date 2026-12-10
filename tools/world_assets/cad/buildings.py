"""Town buildings beyond the World page's ring road (millimetres, +Z up, origin at the footprint's centre on the ground).

Architectural-model detail after refs/building.png: windows set back in a reveal with frames, mullions, transoms and
sills; loggias with projecting balcony slabs and baluster railings; office glazing bands with fins, spandrel bands and
a recessed top floor behind a glass-railed roof terrace; entrances with door, canopy and step on every building; a
dark cladded base; parapet copings, rooftop plant and lift overruns; pitched roofs with gutters, downpipes and
chimneys; a cottage porch and shutters. Every facade has windows (the page sees the town from all sides, from above).

Parts are labelled by role, exactly (the page tints each role with tinted(light, dark), hairlines on wall and roof):
    wall   light render, sills, slabs, steps, chimney stacks, lift overruns
    roof   flat roofs, parapet copings, rooftop plant (light)
    slate  pitched roofs and chimney caps (dark grey)
    clad   dark ground-floor cladding (apt_loggia) and the office's dark plinth
    glass  panes and the office's glass balustrade
    frame  dark details: window frames, mullions, railings, doors, canopies, fins, gutters, downpipes, shutters
Budget: rooms/world_buildings.glb <= 380 KB as packed (pack_glb.py writes EXT_meshopt_compression), <= ~10k triangles
a building.

Rebuild (from the site root, cad server running; each model's id is fixed by this path and its function name):
    cad run tools/world_assets/cad/buildings.py | tee /tmp/bld_run.txt
    mkdir -p /tmp/bld
    paste -d' ' <(sed -n 's/^[a-z]* .*::\\([a-z_]*\\) .*/\\1/p' /tmp/bld_run.txt) <(sed -n 's/^  id: //p' /tmp/bld_run.txt) |
        while read n id; do cad model export "$id" /tmp/bld/$n.glb --tolerance 30 --angle 28.5; done
    blender -b -P tools/world_assets/pack_glb.py -- rooms/world_buildings.glb bld_ \\
        /tmp/bld/apt_white.glb /tmp/bld/office.glb /tmp/bld/house.glb /tmp/bld/apt_loggia.glb \\
        /tmp/bld/cottage.glb /tmp/bld/terrace.glb /tmp/bld/l_block.glb
    python3 -c "import os; s = os.path.getsize('rooms/world_buildings.glb'); assert s <= 380_000, s; print(s)"
Review: VIEW=high|side GAP=2 blender -b -P /mnt/data/EmbodiedSmith/scripts/lineup.py -- out.png /tmp/bld/*.glb
"""
import functools
import math

import build123d as bd
from cad import model

FLOOR = 3000          # storey height
R = 120               # window reveal: glass set back this far from the wall face
MUL = 70              # mullion width
FRAME = 60            # window frame width
BALUSTER = 150        # railing baluster spacing
OUT = 100             # cutters start this far outside the face, so they also cut proud cladding
BACK = 60             # ...and end this far behind the glass, so the glass never shares a plane with the wall
COLORS = {"wall": "#eceef2", "roof": "#d9dce2", "slate": "#4a4f58", "clad": "#3a3d44", "glass": "#3a4252",
          "frame": "#2b2f36"}


def _box(x, y, z, dx, dy, dz):
    """A box centred on x, y, standing on z."""
    return bd.Pos(x, y, z + dz / 2) * bd.Box(dx, dy, dz)


def _quad(x, y, z, dx, dz):
    """A vertical rectangle facing the street (local -y), centred on x at depth y, standing on z. Glass, mullions,
    balusters and doors are flat: seen from 20-80 m a box would only add triangles (the page draws both sides)."""
    return bd.Pos(x, y, z + dz / 2) * bd.Face.make_rect(dx, dz, bd.Plane.XZ)


def _ring(x, y, z, dx, dz, f):
    """A flat window frame: rectangle dx x dz with a border f wide."""
    return _quad(x, y, z, dx, dz) - _quad(x, y, z + f, dx - 2 * f, dz - 2 * f)


def _union(shapes):
    return functools.reduce(lambda a, b: a + b, shapes)


def _railing(w, h=1000):
    """Railing along X from its middle, standing on z=0: a top rail bar, a bottom bar and flat balusters."""
    n = max(2, round(w / BALUSTER))
    bars = [_quad(-w / 2 + 20 + i * (w - 40) / n, 0, 0, 30, h - 50) for i in range(n + 1)]
    return [_box(0, 0, h - 50, w, 60, 50), _quad(0, 0, 80, w, 40)] + bars


def _kit():
    return {role: [] for role in ("cut", "wall", "roof", "slate", "clad", "clad_mass", "glass", "frame")}


class Facade:
    """One straight wall face, from a to b with the building on the left (outline counter-clockwise from above).
    Local frame: x along the face from its middle, y into the building (outward is -y), z up."""

    def __init__(self, kit, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        self.kit, self.length = kit, math.hypot(dx, dy)
        self.loc = bd.Pos((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0) * bd.Rot(0, 0, math.degrees(math.atan2(dy, dx)))

    def add(self, role, *shapes):
        self.kit[role].extend(self.loc * s for s in shapes)

    def _mullions(self, u, z, w, h, n, y):
        self.add("frame", *[_quad(u - w / 2 + i * w / (n + 1), y, z, MUL, h) for i in range(1, n + 1)])

    def rail(self, u, y, z, w, h=1000, turn=0):
        place = bd.Pos(u, y, z) * bd.Rot(0, 0, turn)
        self.add("frame", *[place * s for s in _railing(w, h)])

    def window(self, u, z, w, h, n=1, rail=0, transom=False, sill="wall", surround=False, shutters=False):
        """Window set back R in its reveal: glass in a dark frame, n mullions, a transom, a sill (role `sill`, or
        none) or a full surround proud of the wall, a railing `rail` mm high across the opening, shutters."""
        self.add("cut", _box(u, (R + BACK - OUT) / 2, z, w, R + BACK + OUT, h))
        self.add("glass", _quad(u, R, z, w, h))
        self.add("frame", _ring(u, R - 10, z, w, h, FRAME))
        self._mullions(u, z, w, h, n, R - 15)
        if transom:
            self.add("frame", _quad(u, R - 15, z + h * 0.74, w, MUL))
        if surround:
            self.add("wall", _box(u, -20, z - 160, w + 320, 80, h + 320) - _box(u, -20, z, w, 100, h))
        if sill:
            self.add(sill, _box(u, -10, z - 70, w + 200, 180, 70))
        if rail:
            self.rail(u, 40, z, w, rail)
        if shutters:
            for s in (-1, 1):
                self.add("frame", _box(u + s * (w / 2 + w / 4 + 40), -30, z, w / 2, 40, h))

    def band(self, u, z, w, h, pitch=1500, transom=False):
        """Horizontal glazing band with mullions every `pitch`."""
        self.window(u, z, w, h, n=max(0, round(w / pitch) - 1), transom=transom, sill=None)

    def recess(self, u, z, w, h, depth=1400, n=2, rail=1050, slab=0):
        """Loggia or entrance: a deep recess glazed at the back (French doors). With slab > 0 a balcony slab projects
        that far, railed on its front and sides; else a railing across the face when rail > 0."""
        self.add("cut", _box(u, (depth + BACK - OUT) / 2, z, w, depth + BACK + OUT, h))
        self.add("glass", _quad(u, depth, z, w, h))
        self.add("frame", _ring(u, depth - 10, z, w, h, FRAME))
        self._mullions(u, z, w, h, n, depth - 15)
        self.add("frame", _quad(u, depth - 15, z + 2150, w, MUL))
        if slab:
            sw = w + 300
            self.add("wall", _box(u, -slab / 2 + 50, z - 200, sw, slab + 100, 200))
            self.rail(u, -slab + 40, z, sw - 40, rail)
            for s in (-1, 1):
                self.rail(u + s * (sw / 2 - 30), -slab / 2 + 20, z, slab - 60, rail, turn=90)
        elif rail:
            self.rail(u, 50, z, w, rail)

    def door(self, u, w=1100, h=2300, surround=True, glazed=False):
        """A door in a reveal (dark with a vision panel, or glazed), with a proud surround."""
        self.add("cut", _box(u, (R + BACK - OUT) / 2, -10, w, R + BACK + OUT, h + 10))
        if glazed:
            self.add("glass", _quad(u, R, 0, w, h))
            self.add("frame", _ring(u, R - 10, 0, w, h, 80))
            self._mullions(u, 0, w, h, 1, R - 15)
        else:
            self.add("frame", _quad(u, R, 0, w, h))
            self.add("glass", _quad(u, R - 10, h * 0.45, w * 0.4, h * 0.42))
        if surround:
            self.add("wall", _box(u, -20, 0, w + 400, 80, h + 200) - _box(u, -20, -10, w, 100, h + 10))

    def canopy(self, u, w, depth, z, t=200):
        self.add("frame", _box(u, -depth / 2, z, w, depth, t), _box(u, -depth + 30, z + t, w, 60, 100))

    def step(self, u, w, depth=600, h=150):
        self.add("wall", _box(u, -depth / 2, 0, w, depth, h))

    def entrance(self, u, w, h, canopy_w, canopy_d, glazed=False):
        """Door, canopy over it and a step in front."""
        self.door(u, w, h, glazed=glazed)
        self.canopy(u, canopy_w, canopy_d, h + 250)
        self.step(u, w + 600)

    def downpipe(self, u, top):
        self.add("frame", _box(u, -60, 0, 100, 100, top))


def _facades(kit, outline):
    return [Facade(kit, outline[i], outline[(i + 1) % len(outline)]) for i in range(len(outline))]


def _rect(w, d, cx=0, cy=0):
    return [(cx - w / 2, cy - d / 2), (cx + w / 2, cy - d / 2), (cx + w / 2, cy + d / 2), (cx - w / 2, cy + d / 2)]


def _spread(length, n, margin):
    """n positions spread evenly along a face, `margin` clear of each end."""
    if n == 1:
        return [0.0]
    step = (length - 2 * margin) / (n - 1)
    return [-length / 2 + margin + i * step for i in range(n)]


def _flat_mass(kit, rects, H, parapet=500, t=250, coping=60):
    """Walls rising to a parapet over a footprint of overlapping rectangles (cx, cy, w, d); the roof slab inside and
    a coping on the parapet go to the kit's roof role. Returns the walls."""
    wall = _union([_box(cx, cy, 0, w, d, H + parapet) for cx, cy, w, d in rects])
    inner = [(cx, cy, w - 2 * t, d - 2 * t) for cx, cy, w, d in rects]
    wall = wall - _union([_box(cx, cy, H, w, d, parapet + 10) for cx, cy, w, d in inner])
    cap = _union([_box(cx, cy, H + parapet, w + 2 * coping, d + 2 * coping, 120) for cx, cy, w, d in rects]) \
        - _union([_box(cx, cy, H + parapet - 5, w, d, 140) for cx, cy, w, d in inner])
    kit["roof"].append(_union([_box(cx, cy, H, w, d, 60) for cx, cy, w, d in inner]) + cap)
    return wall


def _prism_x(pts_yz, length, x0=0):
    """A closed (y, z) profile extruded along X, centred on x0."""
    plane = bd.Plane(origin=(x0 - length / 2, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
    return bd.extrude(plane * bd.make_face(bd.Polyline(*pts_yz, close=True)), amount=length)


def _gable_mass(L, D, H, pitch, eave=450, verge=300, t=220):
    """Walls L x D x H with the gable triangles above, ridge along X, the roof (one bent slab resting on the gables)
    and the two eaves gutters."""
    rh = D / 2 * pitch
    wall = _box(0, 0, 0, L, D, H) + _prism_x([(-D / 2, H), (D / 2, H), (0, H + rh)], L)
    e, ze, tv = D / 2 + eave, H - eave * pitch, t * math.hypot(1, pitch)
    roof = _prism_x([(-e, ze), (0, H + rh), (e, ze), (e, ze + tv), (0, H + rh + tv), (-e, ze + tv)], L + 2 * verge)
    gutters = [_box(0, s * (e + 50), ze - 60, L + 2 * verge, 120, 140) for s in (-1, 1)]
    return wall, roof, rh, gutters


def _chimney(kit, x, y, z0, top, w=700, d=700):
    kit["wall"].append(_box(x, y, z0, w, d, top - z0))
    kit["slate"].append(_box(x, y, top, w + 120, d + 120, 120))


def _plant(kit, x, y, z, w, d, h, louvres=True):
    """Rooftop plant: a box with a dark louvre band round its long faces."""
    kit["roof"].append(_box(x, y, z, w, d, h))
    if louvres:
        for s in (-1, 1):
            kit["frame"].append(bd.Pos(x, y + s * (d / 2 + 5), 0) * _quad(0, 0, z + h * 0.3, w - 300, h * 0.45))


def _overrun(kit, x, y, z, w, d, h):
    """Lift / stair overrun: a rendered box with its own coping and a dark door on its -y face."""
    kit["wall"].append(_box(x, y, z, w, d, h))
    kit["roof"].append(_box(x, y, z + h, w + 100, d + 100, 100))
    kit["frame"].append(_quad(x - w / 4, y - d / 2 - 5, z, 900, min(2000, h - 300)))


def _finish(name, wall, kit):
    cut = bd.Compound(kit["cut"])
    roles = {"wall": [wall - cut] + kit["wall"], "roof": kit["roof"], "slate": kit["slate"],
             "clad": [c - cut for c in kit["clad_mass"]] + kit["clad"], "glass": kit["glass"], "frame": kit["frame"]}
    kids = []
    for role, shapes in roles.items():
        if shapes:
            c = bd.Compound(shapes) if len(shapes) > 1 else shapes[0]     # one part per role
            c.label, c.color = role, COLORS[role]
            kids.append(c)
    return bd.Compound(children=kids, label=name)


# ---------------------------------------------------------------- the four buildings of the reference

def apt_white_body(w=19000, d=11000, floors=4):
    """White 4-storey apartments: tall French windows with railings, two stacks of balconies front and back,
    an entrance with door, canopy and step, a lift overrun and plant on the roof."""
    H = floors * FLOOR
    kit = _kit()
    wall = _flat_mass(kit, [(0, 0, w, d)], H)
    front, east, back, west = _facades(kit, _rect(w, d))
    for f in range(floors):
        z = f * FLOOR + 350
        for fa in (front, back):
            for u in (-7800, -5600, 5600, 7800):
                fa.window(u, z, 1100, 2200, rail=700)
            if f == 0 and fa is front:
                for u in (-2700, 2700):
                    fa.window(u, z, 1400, 2200, rail=700)
            elif f == 0:
                for u in (-1750, 1750):
                    fa.window(u, z, 2400, 2200, n=2)
            else:
                for u in (-1750, 1750):
                    fa.recess(u, z - 250, 3100, 2650, n=2, slab=600)
        for fa in (east, west):
            for u in _spread(d, 4, 1600):
                fa.window(u, z, 1100, 2200, rail=700)
    front.entrance(0, 1400, 2500, 2600, 1100, glazed=True)
    _overrun(kit, -2000, 1800, H, 2600, 2400, 2400)
    _plant(kit, 3500, 1500, H, 3500, 2500, 1300)
    _plant(kit, -5500, -1500, H, 2400, 1600, 900)
    for x in (-7500, 6500, 7400):
        _plant(kit, x, 2800, H, 600, 600, 700, louvres=False)
    return _finish("apt_white", wall, kit)


def office_body(w=18000, d=12000):
    """3-storey office: two floors of glazing bands with mullions, fins and spandrel bands on a dark plinth, a recessed
    glazed top floor behind a roof terrace with a glass balustrade, a recessed entrance under a canopy."""
    g, up, top = 4000, 3600, 3600
    Hl = g + up
    sb = 1500                                            # top-floor setback
    kit = _kit()
    lower = _flat_mass(kit, [(0, 0, w, d)], Hl, parapet=300)
    upper = _flat_mass(kit, [(0, 0, w - 2 * sb, d - 2 * sb)], Hl + top, parapet=600)
    wall = lower + upper
    faces = _facades(kit, _rect(w, d))
    for fa in faces:
        L = fa.length - 1600
        fa.band(0, g + 600, L, 2400, transom=True)
        if fa is faces[0]:
            side = (L - 6000) / 2 - 400
            for s in (-1, 1):
                fa.band(s * (3000 + 400 + side / 2), 400, side, 3000, transom=True)
            fa.recess(0, 0, 5600, 3300, depth=1800, n=3, rail=0)
            fa.canopy(0, 7000, 2200, 3550, t=260)
            fa.step(0, 6400, 800)
        else:
            fa.band(0, 400, L, 3000, transom=True)
        n = round(L / 3000)
        for k in range(n + 1):                           # fins proud of the glazing on both floors
            u = -L / 2 + k * L / n
            for z0, h in ((g + 600, 2400), (400, 3000)):
                if fa is faces[0] and z0 == 400 and abs(u) < 3700:
                    continue
                fa.add("frame", _box(u, -150, z0, 90, 300, h))
        for z0 in (g - 200, Hl - 50):                     # spandrel bands: a proud string course at each slab
            fa.add("wall", _box(0, -40, z0, fa.length + 160, 80, 350))
        fa.add("glass", _quad(0, 125, Hl + 420, fa.length - 100, 700))   # terrace balustrade on the low parapet
        fa.add("frame", _box(0, 125, Hl + 1120, fa.length - 100, 60, 50))
    for fa in _facades(kit, _rect(w - 2 * sb, d - 2 * sb)):
        fa.band(0, Hl + 300, fa.length - 1000, 2700, pitch=1500, transom=True)
    kit["clad_mass"].append(_box(0, 0, 0, w + 60, d + 60, 400) - _box(0, 0, -10, w - 200, d - 200, 500))
    H = Hl + top
    _plant(kit, -2500, 1000, H, 4500, 3000, 1400)
    _plant(kit, 4000, -1000, H, 2400, 1600, 1000)
    _overrun(kit, 4200, 1800, H, 2200, 1800, 1300)
    for x in (-6000, -5200):
        _plant(kit, x, -2200, H, 600, 600, 600, louvres=False)
    return _finish("office", wall, kit)


def house_body():
    """2-storey gabled house with a steep front-gabled wing, chimney, gutters and downpipes."""
    L, D, H = 10000, 7000, 2 * 2800
    wall, roof, rh, gutters = _gable_mass(L, D, H, 0.75)
    ww, proj, inset = 4400, 1600, 500                    # wing: width, how far it stands proud, inset from the gable
    wx = -L / 2 + inset + ww / 2
    wing_wall, wing_roof, _, wing_gutters = _gable_mass(D / 2 + proj, ww, H, rh / (ww / 2), eave=350)
    turn = bd.Pos(wx, -(D / 2 + proj) / 2 - 1, 0) * bd.Rot(0, 0, 90)   # ridge along Y, from its front to the main ridge
    wall = wall + turn * wing_wall
    keep = _box(0, -10000, -1, 30000, 20000, 30000)                     # its back verge would poke through the far slope
    kit = _kit()
    kit["slate"].append(roof + ((turn * wing_roof) & keep))
    kit["frame"].extend(gutters + [(turn * g) & _box(0, -D / 2 - 600 - 5000, -1, 30000, 10000, 30000)
                                   for g in wing_gutters])
    _chimney(kit, -L / 2 + 500, 1200, H, H + rh + 1100, w=900, d=700)
    x0, x1, yf = -L / 2 + inset, -L / 2 + inset + ww, -D / 2 - proj
    outline = [(-L / 2, -D / 2), (x0, -D / 2), (x0, yf), (x1, yf), (x1, -D / 2), (L / 2, -D / 2), (L / 2, D / 2),
               (-L / 2, D / 2)]
    nook, wing_w, wing, wing_e, front, east, back, west = _facades(kit, outline)
    wing.window(0, 700, 1900, 1600, n=2, surround=True)
    wing.window(0, 3500, 1400, 1500, n=1, surround=True)
    rest = front.length
    front.entrance(-rest / 2 + 1100, 1000, 2200, 1600, 700)
    front.window(rest / 2 - 1500, 700, 1700, 1600, n=2, surround=True)
    front.window(-rest / 2 + 1100, 3500, 1000, 1400, n=1)
    front.window(rest / 2 - 1500, 3500, 1200, 1400, n=1)
    front.downpipe(rest / 2 - 150, H)
    for u in (-2600, 0, 2600):
        back.window(u, 700, 1300, 1600, n=1)
        back.window(u, 3500, 1100, 1400, n=1)
    for u in (-L / 2 + 150, L / 2 - 150):
        back.downpipe(u, H)
    for u in (-1300, 1300):
        east.window(u, 700, 1100, 1600, n=1)
        east.window(u, 3500, 1000, 1400, n=1)
    for u in (-2200, 1600):
        west.window(u, 700, 1100, 1600, n=1)
        west.window(u, 3500, 1000, 1400, n=1)
    wing_w.downpipe(-wing_w.length / 2 + 150, H)
    return _finish("house", wall, kit)


def apt_loggia_body(w=21000, d=12000, floors=5):
    """5-storey apartments on a dark cladded ground floor, three stacks of balconies front and back."""
    H = floors * FLOOR
    kit = _kit()
    wall = _flat_mass(kit, [(0, 0, w, d)], H)
    kit["clad_mass"].append(_box(0, 0, 0, w + 80, d + 80, FLOOR + 100) - _box(0, 0, -10, w - 400, d - 400, FLOOR + 200))
    front, east, back, west = _facades(kit, _rect(w, d))
    for fa in (front, back):
        for u in (-8800, -3400, 3400, 8800):
            fa.window(u, 400, 1500, 2100, n=1, sill="clad")
        if fa is front:
            fa.recess(0, 0, 2600, 2700, depth=900, n=1, rail=0)
            fa.canopy(0, 3600, 1000, 2900)
            fa.step(0, 3200, 700)
        else:
            fa.window(0, 400, 1500, 2100, n=1, sill="clad")
        for u in (-6100, 6100):
            fa.window(u, 400, 1000, 2100, n=0, sill="clad")
        for f in range(1, floors):
            z = f * FLOOR + 350
            for u in (-9000, -3200, 3200, 9000):
                fa.window(u, z, 1000, 2200, rail=700, n=1)
            for u in (-6100, 0, 6100):
                fa.recess(u, z - 250, 2900, 2650, n=2, slab=600)
    for fa in (east, west):
        for f in range(floors):
            for u in _spread(d, 4, 1700):
                fa.window(u, f * FLOOR + 400, 1000, 2100, rail=700 if f else 0, n=1, sill="wall" if f else "clad")
    _plant(kit, -3000, 2000, H, 4000, 3000, 700)
    _plant(kit, 5000, -1500, H, 2600, 1800, 600)
    for x in (7000, 8000):
        _plant(kit, x, 3000, H, 600, 600, 450, louvres=False)
    return _finish("apt_loggia", wall, kit)


# ---------------------------------------------------------------- footprint and height variations

def cottage_body():
    """One-storey cottage, steep gable, chimney, a gabled porch on posts and shuttered windows."""
    L, D, H = 7600, 6000, 2900
    wall, roof, rh, gutters = _gable_mass(L, D, H, 0.95, eave=400)
    kit = _kit()
    kit["frame"].extend(gutters)
    _chimney(kit, L / 2 - 700, 600, H, H + rh + 700, w=650, d=650)
    # porch: a small gable on two posts over the door, ridge along Y, reaching back into the main roof
    px, pw, pd = -1700, 2000, 1000
    pwall, proof, _, _ = _gable_mass(pd + 1000, pw, 2400, 0.95, eave=150, verge=0, t=140)
    turn = bd.Pos(px, -D / 2 - pd / 2 + 500, 0) * bd.Rot(0, 0, 90)
    kit["slate"].append(roof + (turn * proof))
    for s in (-1, 1):
        kit["frame"].append(_box(px + s * (pw / 2 - 100), -D / 2 - pd + 100, 0, 140, 140, 2400))
    kit["wall"].append(_box(px, -D / 2 - pd / 2, 0, pw + 200, pd, 150))
    pgable = (turn * pwall) - _box(px, -D / 2 - pd / 2, -1, pw + 10, pd * 3, 2401)     # keep only its gable triangle
    front, east, back, west = _facades(kit, _rect(L, D))
    front.door(-1700, 1000, 2150)
    front.window(1500, 800, 1600, 1400, n=2, shutters=True)
    back.window(-1800, 800, 1200, 1400, n=1, shutters=True)
    back.window(1800, 800, 1200, 1400, n=1, shutters=True)
    for fa in (east, west):
        fa.window(0, 800, 1100, 1400, n=1, shutters=True)
        fa.window(0, H + 500, 700, 1000, n=0, sill=None)          # attic window in the gable
    for fa in (front, back):
        for u in (-L / 2 + 120, L / 2 - 120):
            fa.downpipe(u, H)
    return _finish("cottage", wall + pgable, kit)


def terrace_body(units=4, unit=5200, D=8000):
    """A terrace of two-storey gabled houses: an entrance and windows per unit, chimneys on the party walls,
    downpipes between the units."""
    L, H = units * unit, 2 * 2900
    wall, roof, rh, gutters = _gable_mass(L, D, H, 0.7)
    kit = _kit()
    kit["slate"].append(roof)
    kit["frame"].extend(gutters)
    for i in range(1, units):
        _chimney(kit, -L / 2 + i * unit, 0, H, H + rh + 900, w=1100, d=600)
    front, east, back, west = _facades(kit, _rect(L, D))
    for i in range(units):
        cu = -L / 2 + (i + 0.5) * unit
        front.entrance(cu - 1400, 1000, 2200, 1500, 700)
        front.window(cu + 1000, 650, 1800, 1600, n=2)
        for u in (cu - 1300, cu + 1000):
            front.window(u, 3500, 1200, 1400)
        for u in (cu - 1200, cu + 1200):
            back.window(u, 650, 1300, 1600)
            back.window(u, 3500, 1100, 1400)
    for fa in (front, back):
        for i in range(units + 1):
            fa.downpipe(max(-L / 2 + 120, min(L / 2 - 120, -L / 2 + i * unit + 120)), H)
    for fa in (east, west):
        for u in (-1700, 1700):
            fa.window(u, 650, 1000, 1600)
            fa.window(u, 3500, 1000, 1400)
    return _finish("terrace", wall, kit)


def l_block_body():
    """3-storey L-shaped flats: punched windows on every face, entrance in the inner corner, overrun and plant."""
    floors, H = 3, 3 * FLOOR
    rects = [(0, -4000, 18000, 8000), (5000, 0, 8000, 16000)]
    kit = _kit()
    wall = _flat_mass(kit, rects, H)
    outline = [(-9000, -8000), (9000, -8000), (9000, 8000), (1000, 8000), (1000, 0), (-9000, 0)]
    faces = _facades(kit, outline)
    inner_x = faces[4]                                   # the inner corner's face along X
    for fa in faces:
        n = max(1, round((fa.length - 1600) / 2600))
        for f in range(floors):
            for k, u in enumerate(_spread(fa.length, n, 1500)):
                if f == 0 and fa is inner_x and k == n - 1:
                    continue                          # that bay holds the entrance
                fa.window(u, f * FLOOR + 400, 1400, 2100, n=1, rail=600 if f else 0)
    u_door = _spread(inner_x.length, max(1, round((inner_x.length - 1600) / 2600)), 1500)[-1]
    inner_x.entrance(u_door, 1500, 2500, 2400, 1200, glazed=True)
    _overrun(kit, 6000, 4500, H, 2400, 2200, 2400)
    _plant(kit, 4500, -4000, H, 3000, 2000, 1000)
    _plant(kit, -5000, -4000, H, 2000, 1500, 800)
    return _finish("l_block", wall, kit)


@model
def apt_white():
    return apt_white_body()


@model
def office():
    return office_body()


@model
def house():
    return house_body()


@model
def apt_loggia():
    return apt_loggia_body()


@model
def cottage():
    return cottage_body()


@model
def terrace():
    return terrace_body()


@model
def l_block():
    return l_block_body()


if __name__ == "__main__":
    for m in (apt_white, office, house, apt_loggia, cottage, terrace, l_block):
        m()
