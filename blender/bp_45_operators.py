"""
blender/bp_45_operators.py - W6b one seated operator per agent station (user direction 2026-12-04: "make 5 agents sit
in chair, it feels so incomplete").

In:   the W6 scene (stations from bp_40_stations.py; console arc on each station's outer side, local -Y).
Out:  per station, in its station collection:
        PS_ST_<AGENT>_Chair          plinth level with the dais + swivel chair (dark metal)
        PS_ST_<AGENT>_Operator       a seated figure facing the console and the station machine (neutral suit)
        PS_ST_<AGENT>_OperatorVisor  helmet visor            } recoloured by the web app from reducer state only:
        PS_ST_<AGENT>_OperatorTrim   shoulder + chest lights } dim when idle, agent colour when working/done, red on error
Used by: bp_80_export.py (agents GLB), frontend/src/three/WarRoom.tsx (Stations: lit meshes list).

The figure is an original, generic stylised operator (helmet, visor, suit) built from primitives - not a character
from any game. It sits outside the dais on a plinth, hands on the console's outer edge (console radius 1.48 m).
Budget: <= 3,000 triangles per operator incl. chair.
"""

import math

import bmesh
from mathutils import Vector

import bp_common as C
from bp_40_stations import R, T, box, cyl, merged, mesh_obj, station_materials, station_matrix, xform

CHAIR_Y = -2.2      # chair centre in station-local metres (dais radius 1.6, console outer edge 1.48)


def sphere(r, centre, u=14, v=10):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=r)
    bmesh.ops.translate(bm, verts=bm.verts, vec=centre)
    return bm


def limb(a, b, r, r_b=None, seg=10):
    """Rounded limb from a to b: a tapered cylinder with a ball joint at each end."""
    a, b = Vector(a), Vector(b)
    d = b - a
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=seg, radius1=r, radius2=r if r_b is None else r_b, depth=d.length)
    xform(bm, T(*((a + b) / 2)) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4())
    return merged(bm, sphere(r, a, u=seg, v=6), sphere(r if r_b is None else r_b, b, u=seg, v=6))


def chair(h):
    s = h + 0.48                                     # seat top: dais height + 0.48 (console top is h + 0.8)
    parts = [cyl(0.55, 0.0, h, seg=8), cyl(0.5, h, 0.03, seg=8)]          # plinth level with the dais
    parts.append(cyl(0.05, h + 0.03, s - h - 0.12, seg=10))               # gas column
    for k in range(5):                                                    # five-star base
        a = 2 * math.pi * k / 5
        parts.append(xform(box(0.05, 0.3, 0.04, 0, 0.15, h + 0.03), R(math.degrees(a), "Z")))
    parts.append(box(0.5, 0.48, 0.08, 0, 0.02, s - 0.09))                 # seat
    back = box(0.46, 0.07, 0.62, 0, 0, 0)
    parts.append(xform(back, T(0, -0.25, s - 0.02) @ R(-10, "X")))        # backrest, leaning back
    for sx in (-1, 1):                                                    # armrests
        parts.append(box(0.05, 0.3, 0.04, sx * 0.27, 0.02, s + 0.16))
        parts.append(box(0.04, 0.04, 0.17, sx * 0.27, -0.05, s - 0.01))
    stripe = xform(box(0.06, 0.02, 0.5, 0, -0.04, 0.04), T(0, -0.25, s - 0.02) @ R(-10, "X"))
    return merged(*parts), stripe


def operator(h):
    s = h + 0.48
    body = [
        box(0.34, 0.28, 0.16, 0, 0.0, s),                                  # pelvis on the seat
        cyl(0.19, s + 0.14, 0.46, seg=12, r_top=0.23),                      # torso
        xform(box(0.56, 0.26, 0.12), T(0, -0.01, s + 0.6)),                  # shoulder yoke
        cyl(0.05, s + 0.64, 0.1, seg=10),                                  # neck
        sphere(0.15, (0, 0.01, s + 0.87)),                                # helmet
    ]
    for sx in (-1, 1):
        hip, knee = (sx * 0.1, 0.02, s + 0.08), (sx * 0.12, 0.44, s + 0.1)
        ankle = (sx * 0.12, 0.5, h + 0.1)
        shoulder, elbow, hand = (sx * 0.29, -0.01, s + 0.6), (sx * 0.3, 0.2, s + 0.36), (sx * 0.17, 0.62, s + 0.36)
        body += [
            limb(hip, knee, 0.095, 0.08), limb(knee, ankle, 0.075, 0.062),
            box(0.1, 0.22, 0.08, sx * 0.12, 0.56, h + 0.03),               # boot
            limb(shoulder, elbow, 0.072, 0.064), limb(elbow, hand, 0.062, 0.052),
            sphere(0.058, hand, u=8, v=6),                                 # glove
        ]
    visor = xform(box(0.24, 0.06, 0.08, 0, 0, -0.04), T(0, 0.135, s + 0.88) @ R(8, "X"))
    trim = merged(
        box(0.12, 0.27, 0.025, -0.26, -0.01, s + 0.66), box(0.12, 0.27, 0.025, 0.26, -0.01, s + 0.66),   # shoulder lights
        box(0.14, 0.02, 0.07, 0, 0.24, s + 0.42),                                                      # chest light
    )
    return merged(*body), visor, trim


def build():
    mats = C.material_library()
    suit = C.material("M_Operator_Suit", "#5A6782", metallic=0.3, roughness=0.5)
    for agent in C.AGENTS:
        S = station_materials(agent, mats)
        h = C.STATION_LAYOUT[agent]["height"]
        M = station_matrix(agent) @ T(0, CHAIR_Y, 0)        # local +Y faces the console and the station centre
        up = agent.upper()
        ch, stripe = chair(h)
        mesh_obj(f"PS_ST_{up}_Chair", merged(ch, stripe), agent, [S["dark"]], M, "operator_chair")
        fig, visor, trim = operator(h)
        mesh_obj(f"PS_ST_{up}_Operator", fig, agent, [suit], M, "operator")
        mesh_obj(f"PS_ST_{up}_OperatorVisor", visor, agent, [S["accent"]], M, "operator_visor")
        mesh_obj(f"PS_ST_{up}_OperatorTrim", trim, agent, [S["accent"]], M, "operator_trim")
        total = 0
        for name in ("Chair", "Operator", "OperatorVisor", "OperatorTrim"):
            o = C.coll(C.STATION_COLLECTION[agent]).objects[f"PS_ST_{up}_{name}"]
            o.data.calc_loop_triangles()
            total += len(o.data.loop_triangles)
        print(f"[operator] {agent:10s} tris={total} budget=3000 {'OK' if total <= 3000 else 'OVER'}")
