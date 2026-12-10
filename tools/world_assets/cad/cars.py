"""Street-car wheels for the World page (tyre and rim roles), modelled in build123d; the curved bodies are built in
Blender by car_bodies.py from the same specs (car_specs.py). mm, +X forward, +Z up, origin on the ground.

Tyres are ruled lofts through 40-gons (rounded shoulder, flat tread); rims are spoked plates with a raised hub.
Rebuild everything (rooms/world_cars.glb, <=1000 KB meshopt-compressed, asserted): bash tools/world_assets/cad/exports_cars.sh
"""
import math
import os
import sys

import build123d as bd
from cad import model

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from car_specs import SUV, SEDAN, HATCH, VAN, xmm   # noqa: E402

TYRE_W = 215
SIDES = 40


def _ngon(r, n, a0=0.0):
    return [(r * math.cos(a0 + 2 * math.pi * k / n), r * math.sin(a0 + 2 * math.pi * k / n)) for k in range(n)]


def _poly(pts):
    return bd.make_face(bd.Polyline(*pts, close=True))


def _wheel_face(r, spokes):
    """Rim face: a polygon disc with one window between each pair of spokes (planar, so few triangles)."""
    face = _poly(_ngon(r * 0.66, SIDES))
    if not spokes:                                    # steel wheel: round vents
        return face - bd.Compound([_poly(_ngon(r * 0.07, 12)).moved(bd.Location((r * 0.42 * math.cos(a), r * 0.42 * math.sin(a))))
                                   for a in (2 * math.pi * k / 8 for k in range(8))])
    rh, ro, sw = r * 0.2, r * 0.58, r * (0.12 if spokes <= 6 else 0.07)
    di, do = math.asin(sw / 2 / rh), math.asin(sw / 2 / ro)
    pol = lambda rad, ang: (rad * math.cos(ang), rad * math.sin(ang))
    for k in range(spokes):
        a, b = 2 * math.pi * k / spokes, 2 * math.pi * (k + 1) / spokes
        arc = [pol(ro, a + do + (b - a - 2 * do) * j / 6) for j in range(7)]
        face = face - _poly([pol(rh, a + di)] + arc + [pol(rh, b - di)])
    return face


def _tyre(xm, r, yo, sy):
    prof = [(0, r - 50), (6, r - 32), (16, r - 16), (30, r - 5), (48, r), (TYRE_W, r - 8)]   # inner shoulder never seen
    secs = [bd.Plane.XZ.offset(-(yo - sy * d)) * _poly(_ngon(rr, SIDES)).moved(bd.Location((xm, r))) for d, rr in prof]
    return bd.loft(secs, ruled=True)


def build(c):
    r = c.wheels[1]
    rim_f = _wheel_face(r, c.spokes)
    hub_f = _poly(_ngon(r * 0.2, 16))
    tyres, rims = [], []
    for x in c.wheels[0]:
        for sy in (-1, 1):
            yo = sy * (c.W / 2 - 30)                  # outer face of the tyre
            at = bd.Location((xmm(c, x), r))
            tyres.append(_tyre(xmm(c, x), r, yo, sy))
            rims.append(bd.extrude(bd.Plane.XZ.offset(-(yo + sy * 3)) * rim_f.moved(at), amount=sy * 40))   # just proud of the tyre wall
            rims.append(bd.extrude(bd.Plane.XZ.offset(-(yo + sy * 18)) * hub_f.moved(at), amount=sy * 60))
    brakes = []
    for x in c.wheels[0]:                             # disc and caliper seen through the spokes
        for sy in (-1, 1):
            yo = sy * (c.W / 2 - 30)
            at = bd.Location((xmm(c, x), r))
            brakes.append(bd.extrude(bd.Plane.XZ.offset(-(yo - sy * 60)) * _poly(_ngon(r * 0.55, 24)).moved(at), amount=sy * 22))
            cal = bd.Rot(0, -35, 0) * bd.Pos(r * 0.47, 0, 0) * bd.Box(r * 0.2, 55, r * 0.42)   # trailing edge, upper rear
            brakes.append(bd.Pos(xmm(c, x), yo - sy * 45, r) * cal)
    tyre, rim, brake = bd.Compound(tyres), bd.Compound(rims), bd.Compound(brakes)
    tyre.label, tyre.color = "tyre", "#1b1d21"
    rim.label, rim.color = "rim", "#c4c8ce"
    brake.label, brake.color = "trim", "#30333a"
    return bd.Compound(children=[tyre, rim, brake], label=c.name)


@model
def suv():
    return build(SUV)


@model
def sedan():
    return build(SEDAN)


@model
def hatchback():
    return build(HATCH)


@model
def van():
    return build(VAN)


if __name__ == "__main__":
    suv(); sedan(); hatchback(); van()
