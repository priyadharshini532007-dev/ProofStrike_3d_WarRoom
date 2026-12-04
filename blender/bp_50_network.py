"""
blender/bp_50_network.py - W7 data infrastructure.

In:   the W6 scene (PS_HOOK_<AGENT>_ToBF empties exist).
Out:  PS_NET_<AGENT>_Conduit (mesh tube; glTF has no curves), PS_NET_<AGENT>_Path_00..15 (ordered, evenly spaced
      empties with ps_role=path_point and ps_index), PS_NET_<AGENT>_Joint (ring where the conduit meets the platform),
      PS_FX_<AGENT>_Beam (vertical hand-off beam above the display, hidden by default).
Used by: bp_80_export.py (conduits + paths -> environment GLB, beams -> agents GLB),
         frontend three/Network.tsx (moves pulses along the Path empties only during real hand-off events).

Route per station: plinth front -> over the pad edge -> along the floor towards the centre -> up the platform
steps -> into the holo base edge. Every conduit goes from a station to the battlefield, nowhere else.
"""

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import bp_common as C

PATH_POINTS = 16
TUBE_R = 0.08


def catmull_rom(points, samples_per_segment=12):
    """Smooth polyline through the control points (centripetal-free uniform Catmull-Rom)."""
    pts = [points[0]] + points + [points[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for k in range(samples_per_segment):
            t = k / samples_per_segment
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 +
                              (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(points[-1])
    return out


def resample(polyline, count):
    """count points evenly spaced by arc length along the polyline."""
    lengths = [0.0]
    for a, b in zip(polyline[:-1], polyline[1:]):
        lengths.append(lengths[-1] + (b - a).length)
    total = lengths[-1]
    result = []
    j = 0
    for n in range(count):
        target = total * n / (count - 1)
        while j < len(lengths) - 2 and lengths[j + 1] < target:
            j += 1
        seg = lengths[j + 1] - lengths[j]
        t = 0.0 if seg == 0 else (target - lengths[j]) / seg
        result.append(polyline[j].lerp(polyline[j + 1], t))
    return result, total


def tube_along(points, radius, sides=10):
    bm = bmesh.new()
    rings = []
    for i, p in enumerate(points):
        if i == 0:
            tangent = points[1] - points[0]
        elif i == len(points) - 1:
            tangent = points[-1] - points[-2]
        else:
            tangent = points[i + 1] - points[i - 1]
        tangent.normalize()
        rot = tangent.to_track_quat("Z", "Y").to_matrix()
        ring = []
        for s in range(sides):
            a = 2 * math.pi * s / sides
            ring.append(bm.verts.new(p + rot @ Vector((radius * math.cos(a), radius * math.sin(a), 0))))
        rings.append(ring)
    for r0, r1 in zip(rings[:-1], rings[1:]):
        for s in range(sides):
            t = (s + 1) % sides
            bm.faces.new((r0[s], r0[t], r1[t], r1[s]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def control_points(agent):
    x, y, ang = C.station_position(agent)
    hook = bpy.data.objects[f"PS_HOOK_{agent.upper()}_ToBF"].matrix_world.translation.copy()
    inward = Vector((-math.cos(ang), -math.sin(ang), 0))       # unit vector towards the room centre
    radial = lambda r, z: Vector((r * math.cos(ang), r * math.sin(ang), z))
    h = C.STATION_LAYOUT[agent]["height"]
    return [
        hook,
        hook + inward * 0.6 + Vector((0, 0, -0.1)),
        radial(C.STATION_RING_RADIUS - 2.35, h + 0.04),           # pad edge
        radial(C.STATION_RING_RADIUS - 2.9, 0.04),                # down onto the floor
        radial(9.7, 0.04),                                        # floor run to the platform foot
        radial(9.0, 0.12),                                        # up the low steps (v2 platform, top 0.30)
        radial(8.2, 0.22),
        radial(7.55, 0.32),
        radial(7.0, 0.34),                                        # into the projector ring under the island
    ]


def build():
    mats = C.material_library()
    for agent in C.AGENTS:
        upper = agent.upper()
        colour = C.COLOURS[C.AGENT_COLOUR[agent]]
        idle = C.material(f"M_Conduit_{upper}", C.COLOURS["metal"], metallic=0.5, roughness=0.35,
                          emission_hex=colour, emission_strength=0.6)
        smooth = catmull_rom(control_points(agent))
        conduit = C.new_mesh_object(f"PS_NET_{upper}_Conduit", tube_along(smooth, TUBE_R), "DATA_INFRASTRUCTURE", [idle])
        C.set_props(conduit, "conduit", agent)

        points, length = resample(smooth, PATH_POINTS)
        gaps = [(b - a).length for a, b in zip(points[:-1], points[1:])]
        for n, p in enumerate(points):
            e = bpy.data.objects.new(f"PS_NET_{upper}_Path_{n:02d}", None)
            e.empty_display_type = "SPHERE"
            e.empty_display_size = 0.05
            e.location = p
            C.coll("DATA_INFRASTRUCTURE").objects.link(e)
            C.set_props(e, "path_point", agent, n)
        print(f"[path] {agent:10s} points={len(points)} length={length:.2f} m max_gap={max(gaps):.3f} min_gap={min(gaps):.3f}")

        # Connection ring where the conduit enters the platform.
        end, before = smooth[-1], smooth[-4]
        rot = (end - before).to_track_quat("Z", "Y").to_matrix().to_4x4()
        joint = C.bm_annulus(0.08, 0.13, -0.04, 0.08, segments=16)
        bmesh.ops.transform(joint, matrix=Matrix.Translation(smooth[-3]) @ rot, verts=joint.verts)
        C.set_props(C.new_mesh_object(f"PS_NET_{upper}_Joint", joint, "DATA_INFRASTRUCTURE",
                                      [mats[f"M_Agent_{upper}"]]), "conduit_joint", agent)

        # Hand-off beam above the display (hidden; shown by the web app while that agent works).
        disp = bpy.data.objects[f"PS_ST_{upper}_Display"].matrix_world.translation
        beam_mat = C.material(f"M_Beam_{upper}", colour, emission_hex=colour, emission_strength=3.0, alpha=0.35)
        beam = C.new_mesh_object(f"PS_FX_{upper}_Beam", C.bm_cylinder(0.05, 0.0, 6.0, segments=12),
                                 C.STATION_COLLECTION[agent], [beam_mat])
        beam.location = (disp.x, disp.y, disp.z + 0.6)
        beam.hide_render = True
        C.set_props(beam, "handoff_beam", agent)
