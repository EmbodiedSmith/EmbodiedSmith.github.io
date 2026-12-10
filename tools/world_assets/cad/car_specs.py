"""Car specifications shared by cars.py (build123d wheels) and car_bodies.py (Blender bodies). Pure Python, mm.

Side silhouette, windows and lamps are pixel points measured off the side elevation in refs/{suv,sedan,hatch,van}.png
(px = x of front tip, x of rear tip, y of ground). +X is the nose, +Z up, origin on the ground at the car's centre.
"""
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Car:
    name: str
    L: float
    W: float
    H: float
    px: tuple
    side: tuple
    wheels: tuple
    windows: tuple
    screens: tuple
    head: tuple
    tail: tuple
    clad_z: float
    belt: float
    roof_w: float
    plan: tuple = (750, 500)      # mm over which the plan rounds in to the nose / the tail
    spokes: int = 5
    rails: bool = False
    mirror_x: float = 0
    lightbar: bool = False
    doors: tuple = ()             # px x of the vertical door shut-lines
    van: bool = False
    grille: tuple = ()            # (z0, z1, half width, bars, chrome) of the front grille, mm
    fogs: tuple = ()              # (y offset, z0, z1, width) of the fog-lamp recesses, mm
    exhaust: bool = False
    boxy: float = 0.0             # 0 car .. 1 slab-sided: harder subdivision creases, flatter nose and tail


def scale(c):
    return c.L / (c.px[1] - c.px[0])


def xmm(c, x):
    return c.L / 2 - (x - c.px[0]) * scale(c)


def side_mm(c, pts):
    s = scale(c)
    return [(xmm(c, x), (c.px[2] - y) * abs(s)) for x, y in pts]


def z_span(c, x):
    """Bottom and top of the side silhouette at x (mm)."""
    pts = side_mm(c, c.side)
    zs = []
    for (x0, z0), (x1, z1) in zip(pts, pts[1:] + pts[:1]):
        if (x0 - x) * (x1 - x) <= 0 and x0 != x1:
            zs.append(z0 + (z1 - z0) * (x - x0) / (x1 - x0))
    return min(zs), max(zs)


def halfwidth(c, x, p=None):
    """Plan half-width: full between the wheels, a superellipse in to the nose and the tail."""
    nf, nr = c.plan
    if x > c.L / 2 - nf:
        t = (x - (c.L / 2 - nf)) / nf
    elif x < -c.L / 2 + nr:
        t = (-c.L / 2 + nr - x) / nr
    else:
        t = 0.0
    t = min(t, 0.999)
    p = p or (5.0 if c.van else 3.0 + 2.0 * c.boxy)    # boxier plan for the SUV and van
    return c.W / 2 * (1 - t ** p) ** (1 / p)


def section_half(c, x):
    """Right half of the cross-section at x, bottom centre to top centre: rocker tuck, full flank, shoulder,
    glasshouse tumblehome to the roof (over the bonnet and boot the glasshouse collapses into a crowned lid)."""
    zb, zt = z_span(c, x)
    hw = halfwidth(c, x)
    rw = c.W * c.roof_w / 2 * hw / (c.W / 2)
    zbelt = max(zb + 0.4 * (zt - zb), min(c.belt, zt - 50))
    gh = zt - zbelt
    k = max(0.0, min(1.0, (gh - 80) / max(c.H - c.belt - 80, 1)))
    lo = zbelt - zb
    if c.van:                                          # slab-sided: little tuck, no shoulder step
        return [(0, zb), (hw * 0.9, zb), (hw * 0.985, zb + 0.12 * lo), (hw, zb + 0.55 * lo), (hw * 0.998, zb + 0.9 * lo),
                (hw * 0.99, zbelt), (hw * 0.975 - k * (hw * 0.975 - rw) * 0.5, zbelt + 0.5 * gh),
                (hw * 0.8 * (1 - k) + rw * 0.95 * k, zt - 0.08 * gh - 10), (0, zt)]
    return [(0, zb), (hw * 0.78, zb), (hw * 0.95, zb + 0.16 * lo), (hw, zb + 0.55 * lo), (hw * 0.985, zb + 0.9 * lo),
            (hw * 0.95, zbelt), (hw * 0.93 - k * (hw * 0.93 - rw) * 0.6, zbelt + 0.5 * gh),
            (hw * 0.7 * (1 - k) + rw * 0.86 * k, zt - 0.14 * gh - 10), (0, zt)]


SUV = Car("suv", 4600, 1850, 1720, (45, 997, 460),
    side=((45, 380), (47, 300), (52, 262), (80, 238), (200, 222), (330, 204), (420, 140), (480, 106), (560, 100),
          (830, 100), (915, 118), (950, 160), (978, 215), (992, 300), (997, 330), (990, 385), (900, 398), (150, 398), (60, 395)),
    wheels=((228, 815), 370),
    windows=(((352, 214), (455, 130), (570, 124), (570, 214)), ((592, 214), (592, 124), (735, 124), (738, 205)),
             ((748, 200), (748, 125), (775, 126), (815, 185))),
    screens=(((325, 196), (412, 128), (478, 96), (500, 112), (360, 222)), ((912, 108), (962, 170), (985, 215), (960, 222), (900, 130))),
    head=((44, 268), (150, 252), (148, 268), (44, 282)), tail=((920, 215), (999, 210), (999, 245), (930, 245)),
    clad_z=420, belt=1130, roof_w=0.78, plan=(580, 420), spokes=10, rails=True, mirror_x=385, lightbar=True, doors=(335, 568, 800), boxy=0.6,
    grille=(290, 507, 520, 3, False), fogs=(800, 530, 770, 140))

SEDAN = Car("sedan", 4700, 1820, 1450, (22, 1025, 425),
    side=((30, 365), (22, 320), (30, 262), (95, 230), (200, 218), (290, 207), (380, 158), (445, 126), (600, 112),
          (745, 122), (840, 160), (912, 188), (935, 194), (1002, 198), (1014, 212), (1020, 260), (1025, 330), (1010, 365), (900, 382), (150, 382), (60, 375)),
    wheels=((210, 795), 330),
    windows=(((400, 212), (470, 142), (546, 136), (546, 212)), ((574, 212), (576, 134), (650, 136), (712, 168), (734, 205)),
             ((744, 202), (744, 168), (800, 190))),
    screens=(((288, 200), (380, 150), (440, 116), (462, 130), (322, 222)), ((740, 112), (850, 152), (912, 184), (900, 200), (735, 138))),
    head=((25, 272), (130, 262), (125, 280), (25, 292)), tail=((920, 228), (1018, 226), (1012, 252), (940, 252)),
    clad_z=0, belt=950, roof_w=0.76, plan=(850, 600), spokes=5, mirror_x=380, doors=(312, 550, 755),
    grille=(490, 750, 550, 4, True), fogs=(750, 300, 380, 170), exhaust=True)

VAN = Car("van", 5100, 2000, 2270, (978, 32, 480),
    side=((975, 380), (978, 330), (960, 300), (940, 268), (870, 240), (800, 190), (720, 110), (650, 66), (600, 58),
          (70, 58), (55, 70), (45, 230), (32, 340), (32, 410), (60, 425), (950, 425)),
    wheels=((812, 203), 350),
    windows=(((625, 135), (705, 138), (790, 230), (625, 250)),),
    screens=(((735, 100), (852, 228), (870, 240), (850, 252), (720, 120)),),
    head=((862, 268), (948, 288), (945, 305), (870, 290)), tail=((38, 228), (60, 228), (62, 330), (40, 330)),
    clad_z=0, belt=1180, roof_w=0.92, plan=(700, 200), spokes=0, mirror_x=772, doors=(315, 600, 795), van=True,
    grille=(674, 890, 500, 4, False), fogs=(780, 330, 420, 150))

HATCH = Car("hatchback", 4100, 1790, 1400, (40, 998, 445),
    side=((42, 395), (40, 330), (48, 310), (70, 292), (150, 265), (300, 222), (478, 134), (560, 120), (800, 124),
          (835, 115), (885, 127), (910, 148), (960, 210), (985, 245), (995, 290), (998, 350), (990, 390), (950, 405), (150, 405), (60, 400)),
    wheels=((238, 826), 300),
    windows=(((395, 230), (500, 142), (588, 138), (588, 228)), ((612, 142), (750, 144), (752, 232), (612, 236)),
             ((780, 150), (835, 170), (848, 215), (805, 225))),
    screens=(((300, 222), (470, 135), (490, 150), (330, 248)), ((878, 148), (905, 145), (965, 220), (945, 235))),
    head=((50, 300), (165, 272), (135, 300), (55, 307)), tail=((900, 232), (980, 240), (978, 262), (935, 258)),
    clad_z=0, belt=900, roof_w=0.78, plan=(720, 480), spokes=5, mirror_x=390, doors=(333, 585, 805),
    grille=(300, 430, 660, 3, False), fogs=(736, 405, 490, 160))

CARS = (SUV, SEDAN, HATCH, VAN)
