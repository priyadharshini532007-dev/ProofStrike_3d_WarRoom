"""
blender/bp_40_stations.py - W6 the five agent stations, v2 (user direction 2026-12-04: "proper 3D structure,
identity, holographic display and visual status indicator"). v1 is kept in blender/archive/bp_40_stations_v1.py.

In:   the W3-W5 scene (pads PS_ST_<AGENT>_Pad exist; blockout bodies PS_BLOCK_* are removed here).
Out:  per station (contract names unchanged): PS_ST_<AGENT>_Glyph, _Status, _Display, PS_HOOK_<AGENT>_Panel,
      PS_HOOK_<AGENT>_ToBF, plus _Body, _Dais, _Console, _Screens, _Accents, _DisplayFrame, _DisplayChrome,
      _Projector and identity parts: PS_ST_SCOUT_Head (radar dish, pivot on the mast axis), PS_ST_SCOUT_ScanRing,
      PS_ST_SCOUT_MapHolo, PS_ST_TACTICIAN_Slab/_Arcs/_Bars/_Markers, PS_ST_CRITIC_ShieldTrim/_Eye/_Chevrons/_Threats,
      PS_ST_REVIEWER_EvidenceRing (gyroscope, pivot at centre)/_Pips/_Halo/_Crystal, PS_ST_LEDGER_Block_01..12,
      PS_ST_LEDGER_HashLinks/_AuditRibbon/_Vault.
Used by: bp_50_network.py (conduits start at PS_HOOK_<AGENT>_ToBF), bp_70 (pivots), bp_80_export.py (agents GLB),
         frontend three/Stations.tsx and three/LedgerBlocks.tsx (recolour by reducer state, never by timers).

Every station shares one architecture (octagonal dais, status ring, operator console arc on the outer side,
holo display on a projector beam) so the room reads as one system; identity comes from the central machine,
silhouette, glyph and colour. Display chrome is frame/header only: no fake numbers or text (real content is the
HTML panel at PS_HOOK_<AGENT>_Panel, fed by backend events). Budget: <= 15,000 triangles per station.
"""

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import bp_common as C

MAIN_CAM_XY = (0.0, -25.5)
DAIS_R = 1.6


# ---------------------------------------------------------------- helpers

def station_matrix(agent):
    x, y, _ = C.station_position(agent)
    return Matrix.Translation((x, y, 0)) @ Matrix.Rotation(C.face_centre_rotation(x, y), 4, "Z")


def camera_facing_matrix(world_pos):
    dx = MAIN_CAM_XY[0] - world_pos[0]
    dy = MAIN_CAM_XY[1] - world_pos[1]
    yaw = math.atan2(dy, dx) - math.pi / 2
    return Matrix.Translation(world_pos) @ Matrix.Rotation(yaw, 4, "Z")


def mesh_obj(name, bm, agent, materials, matrix, role, index=-1):
    obj = C.new_mesh_object(name, bm, C.STATION_COLLECTION[agent], materials)
    obj.matrix_world = matrix
    C.set_props(obj, role, agent, index)
    return obj


def empty(name, agent, matrix, role):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.3
    C.coll(C.STATION_COLLECTION[agent]).objects.link(obj)
    obj.matrix_world = matrix
    C.set_props(obj, role, agent)
    return obj


def merged(*parts):
    bm = bmesh.new()
    for part in parts:
        C.bm_merge(bm, part)
    return bm


def xform(bm, matrix):
    bmesh.ops.transform(bm, matrix=matrix, verts=bm.verts)
    return bm


def T(x=0.0, y=0.0, z=0.0):
    return Matrix.Translation((x, y, z))


def R(deg, axis):
    return Matrix.Rotation(math.radians(deg), 4, axis)


def vertical(bm):
    return xform(bm, R(90, "X"))


def ring_v(r_in, r_out, depth, segments=48, start=0.0, sweep=360.0):
    return vertical(C.bm_annulus(r_in, r_out, -depth / 2, depth, segments=segments, start_deg=start, sweep_deg=sweep))


def box(sx, sy, sz, x=0.0, y=0.0, z0=0.0):
    return C.bm_box(sx, sy, sz, centre=(x, y, z0 + sz / 2))


def cyl(r, z0, h, seg=16, r_top=None, x=0.0, y=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r_top is None else r_top, depth=h)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(x, y, z0 + h / 2))
    return bm


def bar(a, b, thickness):
    """Square bar from point a to point b."""
    a, b = Vector(a), Vector(b)
    d = b - a
    bm = C.bm_box(thickness, thickness, d.length)
    return xform(bm, T(*((a + b) / 2)) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4())


def octo(r, z0, h, r_top=None):
    return cyl(r, z0, h, seg=8, r_top=r_top)


def dish(radius, depth, rings=6, seg=28):
    """Parabolic dish opening along +Z, vertex at the origin."""
    bm = bmesh.new()
    centre = bm.verts.new((0, 0, 0))
    prev = None
    for k in range(1, rings + 1):
        r = radius * k / rings
        z = depth * (k / rings) ** 2
        ring = [bm.verts.new((r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), z))
                for i in range(seg)]
        for i in range(seg):
            j = (i + 1) % seg
            if prev is None:
                bm.faces.new((centre, ring[i], ring[j]))
            else:
                bm.faces.new((prev[i], ring[i], ring[j], prev[j]))
        prev = ring
    return bm


def octahedron(r, h):
    return merged(cyl(r, 0.0, h, seg=4, r_top=0.0), cyl(0.0, -h, h, seg=4, r_top=r))


# ---------------------------------------------------------------- materials

def station_materials(agent, mats):
    upper = agent.upper()
    hexc = C.COLOURS[C.AGENT_COLOUR[agent]]
    return {
        "panel": C.material("M_Metal_Panel", "#283244", metallic=0.7, roughness=0.35),
        "trim": mats["M_Metal_Trim"],
        "dark": mats["M_Metal_Dark"],
        "agent": mats[f"M_Agent_{upper}"],
        "accent": C.material(f"M_Accent_{upper}", hexc, emission_hex=hexc, emission_strength=1.6),
        "screen": C.material(f"M_Screen_{upper}", "#0B1A26", roughness=0.1, emission_hex=hexc,
                             emission_strength=1.2, alpha=0.75),
        "beam": C.material(f"M_HoloBeam_{upper}", hexc, emission_hex=hexc, emission_strength=0.12, alpha=0.025),
        "body": C.material("M_Station_Body", "#4A5873", metallic=0.6, roughness=0.38),   # QC: was near-black
        "glass": mats["M_Glass_Panel"],
        "status": mats["M_Status_Idle"],
        "line": mats["M_Grid_Line"],
    }


# ---------------------------------------------------------------- shared architecture

def shared_parts(agent, mats):
    """Dais, status ring + pylons, operator console arc, holo display with projector beam, hooks."""
    S = station_materials(agent, mats)
    h = C.STATION_LAYOUT[agent]["height"]
    M = station_matrix(agent)
    upper = agent.upper()

    # Octagonal two-step dais with trim and panel seams.
    dais = merged(octo(DAIS_R, h, 0.1), octo(DAIS_R - 0.25, h + 0.1, 0.08))
    for i in range(8):
        a = 2 * math.pi * (i + 0.5) / 8
        dais = C.bm_merge(dais, bar((0.3 * math.cos(a), 0.3 * math.sin(a), h + 0.181),
                                    ((DAIS_R - 0.3) * math.cos(a), (DAIS_R - 0.3) * math.sin(a), h + 0.181), 0.012))
    mesh_obj(f"PS_ST_{upper}_Dais", dais, agent, [S["body"]], M, "dais")
    trim = merged(C.bm_annulus(DAIS_R - 0.06, DAIS_R + 0.01, h + 0.1, 0.02, segments=8),
                  C.bm_annulus(DAIS_R - 0.31, DAIS_R - 0.24, h + 0.18, 0.02, segments=8))
    mesh_obj(f"PS_ST_{upper}_DaisTrim", trim, agent, [S["trim"]], M, "dais_trim")

    # STATUS: a ring round the dais plus two tall light pylons at the console ends - readable from any side.
    status = C.bm_annulus(DAIS_R + 0.03, DAIS_R + 0.13, h + 0.02, 0.09, segments=64)
    for side in (-1, 1):
        a = math.radians(-90 + side * 75)
        px, py = 1.45 * math.cos(a), 1.45 * math.sin(a)
        status = C.bm_merge(status, box(0.11, 0.11, 1.55, px, py, h + 0.1))
        status = C.bm_merge(status, cyl(0.12, h + 1.65, 0.07, seg=12, x=px, y=py))
    mesh_obj(f"PS_ST_{upper}_Status", status, agent, [S["status"]], M, "status_light")

    # Operator console: curved desk on the outer side (local -Y), sloped top with screens and key strips.
    console = merged(C.bm_annulus(1.05, 1.42, h + 0.18, 0.62, segments=24, start_deg=-155, sweep_deg=130),
                     C.bm_annulus(1.0, 1.48, h + 0.8, 0.05, segments=24, start_deg=-158, sweep_deg=136))
    mesh_obj(f"PS_ST_{upper}_Console", console, agent, [S["panel"]], M, "console")
    screens = bmesh.new()
    keys = bmesh.new()
    for k in range(4):
        a = math.radians(-138 + 32 * k)
        cx, cy = 1.22 * math.cos(a), 1.22 * math.sin(a)
        yaw = R(math.degrees(a) + 90, "Z")
        screens = C.bm_merge(screens, xform(box(0.34, 0.02, 0.22), T(cx * 1.04, cy * 1.04, h + 0.88) @ yaw @ R(-20, "X")))
        keys = C.bm_merge(keys, xform(box(0.3, 0.06, 0.012), T(cx * 0.9, cy * 0.9, h + 0.85) @ yaw))
    mesh_obj(f"PS_ST_{upper}_Screens", screens, agent, [S["screen"]], M, "console_screens")
    mesh_obj(f"PS_ST_{upper}_Accents", keys, agent, [S["accent"]], M, "console_accents")

    # Holographic display facing the main camera, on a projector beam rising from the console.
    x, y, _ = C.station_position(agent)
    disp_pos = Vector((x, y, h + 4.5))          # v2: above the tallest machine (ledger crown h+3.93)
    Md = camera_facing_matrix(disp_pos)
    tilt = R(-12, "X")
    mesh_obj(f"PS_ST_{upper}_Display", box(1.7, 0.04, 0.95, z0=-0.475), agent, [S["glass"]], Md @ tilt, "display")
    frame = merged(box(1.8, 0.04, 0.035, 0, 0.02, 0.475), box(1.8, 0.04, 0.035, 0, 0.02, -0.51),
                   box(0.035, 0.04, 1.02, 0.9, 0.02, -0.51), box(0.035, 0.04, 1.02, -0.9, 0.02, -0.51))
    mesh_obj(f"PS_ST_{upper}_DisplayFrame", frame, agent, [S["agent"]], Md @ tilt, "display_frame")
    # Chrome only (header bar, corner brackets, faint scan lines). No numbers/text: real content is the HTML panel.
    chrome = box(1.6, 0.01, 0.05, 0, -0.03, 0.38)
    for sx in (-1, 1):
        for sz in (-1, 1):
            chrome = C.bm_merge(chrome, box(0.16, 0.01, 0.02, sx * 0.74, -0.03, sz * 0.42 - 0.01))
            chrome = C.bm_merge(chrome, box(0.02, 0.01, 0.14, sx * 0.81, -0.03, sz * 0.36 - 0.07))
    for k in range(5):
        chrome = C.bm_merge(chrome, box(1.5, 0.008, 0.006, 0, -0.028, 0.2 - 0.12 * k))
    mesh_obj(f"PS_ST_{upper}_DisplayChrome", chrome, agent, [S["accent"]], Md @ tilt, "display_chrome")
    # Projector: emitter on the floor in front of the console, translucent beam up to the display's bottom edge.
    disp_world = (Md @ tilt).translation
    local_disp = M.inverted() @ disp_world
    em_local = Vector((0.0, -1.24, h + 0.85))                     # on the console top, middle of the arc
    emitter = merged(cyl(0.12, em_local.z, 0.05, x=em_local.x, y=em_local.y),
                     xform(C.bm_annulus(0.13, 0.16, 0, 0.07, segments=24), T(em_local.x, em_local.y, em_local.z)))
    mesh_obj(f"PS_ST_{upper}_Projector", emitter, agent, [S["trim"]], M, "projector")
    beam = bmesh.new()
    base = [Vector((em_local.x + 0.12 * math.cos(a), em_local.y + 0.12 * math.sin(a), em_local.z + 0.08))
            for a in (0, math.pi / 2, math.pi, 1.5 * math.pi)]
    top_world = [(Md @ tilt) @ Vector(p) for p in ((-0.85, 0, -0.5), (0.85, 0, -0.5), (0.85, 0, -0.42), (-0.85, 0, -0.42))]
    top = [M.inverted() @ p for p in top_world]
    vb = [beam.verts.new(p) for p in base]
    vt = [beam.verts.new(p) for p in top]
    for i in range(4):
        j = (i + 1) % 4
        beam.faces.new((vb[i], vb[j], vt[j], vt[i]))
    mesh_obj(f"PS_ST_{upper}_ProjBeam", beam, agent, [S["beam"]], M, "projector_beam")

    empty(f"PS_HOOK_{upper}_Panel", agent, Md @ T(0, 0.4, 0.85), "panel_anchor")
    # Conduit start: the dais edge facing the battlefield (bp_50_network.py routes from here).
    empty(f"PS_HOOK_{upper}_ToBF", agent, M @ T(0, DAIS_R + 0.05, h + 0.1), "conduit_start")
    return h, M, Md, S


def body(agent, M, S, parts, extra_mats=None):
    mesh_obj(f"PS_ST_{agent.upper()}_Body", merged(*parts), agent, [S["body"]] + (extra_mats or []), M, "body")


def glyph(agent, bm, S, Md):
    mesh_obj(f"PS_ST_{agent.upper()}_Glyph", bm, agent, [S["agent"]], Md @ T(0, 0, 0.95), "glyph")


# ---------------------------------------------------------------- identities

def scout_identity(mats):
    """Observatory: tripod-braced mast, parabolic radar dish with feed horn, side telescope, map hologram."""
    agent = "scout"
    h, M, Md, S = shared_parts(agent, mats)
    z = h + 0.18
    parts = [cyl(0.14, z, 2.25, seg=16), cyl(0.42, z, 0.12, seg=16, r_top=0.36)]
    for k, zz in enumerate((0.9, 1.5, 2.05)):
        parts.append(cyl(0.2 - 0.02 * k, z + zz, 0.07, seg=16))
    for i in range(3):
        a = 2 * math.pi * i / 3 + math.pi / 6
        foot = (0.95 * math.cos(a), 0.95 * math.sin(a), z)
        parts.append(bar(foot, (0.12 * math.cos(a), 0.12 * math.sin(a), z + 1.1), 0.07))
        parts.append(cyl(0.09, z, 0.05, seg=8, x=foot[0], y=foot[1]))
        b = 2 * math.pi * (i + 1) / 3 + math.pi / 6
        parts.append(bar((0.55 * math.cos(a), 0.55 * math.sin(a), z + 0.45),
                         (0.55 * math.cos(b), 0.55 * math.sin(b), z + 0.45), 0.035))
    # Side telescope on a bracket.
    parts.append(box(0.3, 0.06, 0.06, 0.22, 0, z + 1.55))
    parts.append(xform(cyl(0.07, -0.35, 0.7, seg=12, r_top=0.09), T(0.4, 0.05, z + 1.62) @ R(-70, "X")))
    body(agent, M, S, parts)

    # Head: yoke + dish + feed horn on struts + counterweight; origin on the mast axis (web app pivot).
    head = merged(box(0.5, 0.12, 0.06, z0=-0.05), box(0.06, 0.12, 0.32, -0.22, 0, -0.02),
                  box(0.06, 0.12, 0.32, 0.22, 0, -0.02))
    d = xform(dish(0.72, 0.3), T(0, 0.05, 0.22) @ R(-65, "X"))
    rim = xform(C.bm_annulus(0.7, 0.76, 0.29, 0.03, segments=28), T(0, 0.05, 0.22) @ R(-65, "X"))
    feed_pts = [R(-65, "X") @ Vector(p) for p in ((0.5, 0, 0.18), (-0.25, 0.43, 0.18), (-0.25, -0.43, 0.18))]
    focus = R(-65, "X") @ Vector((0, 0, 0.62))
    struts = bmesh.new()
    for p in feed_pts:
        struts = C.bm_merge(struts, bar(Vector((0, 0.05, 0.22)) + p, Vector((0, 0.05, 0.22)) + focus, 0.02))
    horn = xform(cyl(0.06, -0.06, 0.12, seg=12, r_top=0.03), T(*(Vector((0, 0.05, 0.22)) + focus)) @ R(-65, "X"))
    cw = box(0.22, 0.16, 0.2, 0, -0.28, 0.05)
    head = merged(head, d, struts, horn, cw)
    # Material slot 1 (agent accent) for the rim.
    rim_mesh_start = len(head.faces)
    C.bm_merge(head, rim)
    for f in list(head.faces)[rim_mesh_start:]:
        f.material_index = 1
    mesh_obj("PS_ST_SCOUT_Head", head, agent, [S["trim"], S["accent"]], M @ T(0, 0, h + 2.55), "scanner_head")
    mesh_obj("PS_ST_SCOUT_ScanRing", C.bm_annulus(1.86, 1.9, h + 0.55, 0.025, segments=64), agent, [S["agent"]],
             M, "scan_ring")
    plate = box(0.8, 0.8, 0.012)
    for k in range(5):
        off = -0.36 + 0.18 * k
        plate = C.bm_merge(plate, box(0.006, 0.8, 0.02, off, 0, 0))
        plate = C.bm_merge(plate, box(0.8, 0.006, 0.02, 0, off, 0))
    mesh_obj("PS_ST_SCOUT_MapHolo", plate, agent, [S["line"]], M @ T(0, -1.0, h + 1.25) @ R(-25, "X"), "map_holo")
    glyph(agent, merged(ring_v(0.26, 0.3, 0.04), ring_v(0.12, 0.15, 0.04), C.bm_box(0.7, 0.04, 0.03),
                        C.bm_box(0.03, 0.04, 0.7)), S, Md)


def tactician_identity(mats):
    """War table: hexagonal strategy table with a holographic map surface, markers, route arcs, banner pylons."""
    agent = "tactician"
    h, M, Md, S = shared_parts(agent, mats)
    z = h + 0.18
    parts = [cyl(0.28, z, 0.65, seg=6, r_top=0.2), cyl(0.5, z, 0.08, seg=6),
             cyl(1.0, z + 0.65, 0.1, seg=6, r_top=1.05)]
    for i in range(6):
        a = 2 * math.pi * i / 6
        parts.append(bar((0.85 * math.cos(a), 0.85 * math.sin(a), z + 0.66), (0.35 * math.cos(a), 0.35 * math.sin(a), z), 0.06))
    for side in (-1, 1):                                                     # banner pylons
        px = side * 1.25
        parts.append(box(0.12, 0.12, 2.4, px, 0.35, z))
        parts.append(box(0.22, 0.22, 0.08, px, 0.35, z + 2.4))
        parts.append(cyl(0.05, z + 2.48, 0.25, seg=6, r_top=0.0, x=px, y=0.35))
    body(agent, M, S, parts)
    rim = C.bm_annulus(0.97, 1.08, z + 0.75, 0.05, segments=6)
    mesh_obj("PS_ST_TACTICIAN_TableRim", rim, agent, [S["trim"]], M, "table_rim")
    slab = cyl(0.97, z + 0.75, 0.02, seg=6)
    for k in range(-3, 4):
        slab = C.bm_merge(slab, box(0.006, 1.3, 0.012, 0.2 * k, 0, z + 0.77))
        slab = C.bm_merge(slab, box(1.3, 0.006, 0.012, 0, 0.2 * k, z + 0.77))
    mesh_obj("PS_ST_TACTICIAN_Slab", slab, agent, [S["screen"]], M, "tactical_slab")
    markers = bmesh.new()
    for i, (mx, my) in enumerate(((-0.5, 0.2), (-0.2, -0.4), (0.3, 0.35), (0.55, -0.1), (0.0, 0.55), (-0.6, -0.3))):
        markers = C.bm_merge(markers, cyl(0.05, z + 0.79, 0.05, seg=8, x=mx, y=my))
        markers = C.bm_merge(markers, xform(octahedron(0.05, 0.1), T(mx, my, z + 0.97)))
    mesh_obj("PS_ST_TACTICIAN_Markers", markers, agent, [S["accent"]], M, "strategy_markers")
    arcs = bmesh.new()
    for k, r in enumerate((0.45, 0.7, 0.95)):
        arcs = C.bm_merge(arcs, xform(ring_v(r - 0.015, r, 0.015, segments=32, start=15, sweep=150), T(0, 0.12 * k, 0)))
    mesh_obj("PS_ST_TACTICIAN_Arcs", arcs, agent, [mats["M_Route_Violet"]], M @ T(0, 0, z + 0.85), "route_arcs")
    # Equal-height capacity slots on the pylons (no data implied; lit only by the web app from real events).
    bars = bmesh.new()
    for side in (-1, 1):
        for k in range(5):
            bars = C.bm_merge(bars, box(0.14, 0.02, 0.16, side * 1.25, 0.28, z + 0.6 + 0.3 * k))
    mesh_obj("PS_ST_TACTICIAN_Bars", bars, agent, [S["accent"]], M, "army_bars")
    banners = bmesh.new()
    for side in (-1, 1):
        banners = C.bm_merge(banners, box(0.42, 0.01, 0.9, side * 1.25, 0.42, z + 1.35))
    mesh_obj("PS_ST_TACTICIAN_Banners", banners, agent, [S["beam"]], M, "banners")
    g = merged(C.bm_box(0.5, 0.04, 0.08, centre=(0, 0, 0.1)),
               xform(C.bm_box(0.25, 0.04, 0.25), R(45, "Y")))
    for dx in (-0.2, 0.0, 0.2):
        g = C.bm_merge(g, xform(vertical(C.bm_cone(0.05, 0.0, 0, 0.22, segments=3)), T(dx, 0, 0.15)))
    glyph(agent, g, S, Md)


def critic_identity(mats):
    """Bastion: layered shield wall with buttresses, a sentinel eye, barrier posts, warning chevrons."""
    agent = "critic"
    h, M, Md, S = shared_parts(agent, mats)
    z = h + 0.18
    outline = [(-0.95, 2.6), (0.95, 2.6), (0.95, 1.0), (0.0, 0.0), (-0.95, 1.0)]

    def plate(scale, thick, y0):
        bm = bmesh.new()
        f = [bm.verts.new((x * scale, y0 - thick / 2, (zz - 1.3) * scale + 1.3 + z)) for x, zz in outline]
        b = [bm.verts.new((x * scale, y0 + thick / 2, (zz - 1.3) * scale + 1.3 + z)) for x, zz in outline]
        bm.faces.new(f)
        bm.faces.new(list(reversed(b)))
        for i in range(5):
            j = (i + 1) % 5
            bm.faces.new((f[i], f[j], b[j], b[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        return bm

    parts = [plate(1.0, 0.24, 0.0), plate(0.82, 0.08, -0.16), plate(0.82, 0.08, 0.16)]
    for side in (-1, 1):
        parts.append(bar((side * 0.8, -0.1, z + 2.2), (side * 1.15, -0.35, z), 0.16))
        parts.append(bar((side * 0.8, 0.1, z + 2.2), (side * 1.15, 0.45, z), 0.16))
    for i in range(3):                                   # barrier posts on the open (battlefield) side only
        a = math.radians(30 + 60 * i)
        parts.append(box(0.12, 0.12, 0.55, 1.35 * math.cos(a), 1.35 * math.sin(a), z))
    for x, zz in ((-0.7, 2.4), (0.7, 2.4), (-0.7, 1.2), (0.7, 1.2), (0, 0.4)):     # rivets, both faces
        for yy in (0.21, -0.21):
            parts.append(xform(cyl(0.035, -0.02, 0.04, seg=8), T(x, yy, zz + z) @ R(90, "X")))
    body(agent, M, S, parts)
    trim = bmesh.new()
    for y0 in (-0.13, 0.13):
        for i in range(5):
            (x0, z0), (x1, z1) = outline[i], outline[(i + 1) % 5]
            trim = C.bm_merge(trim, bar((x0, y0, z0 + z), (x1, y0, z1 + z), 0.06))
    mesh_obj("PS_ST_CRITIC_ShieldTrim", trim, agent, [S["agent"]], M, "shield_trim")
    caps = bmesh.new()
    for i in range(3):
        a = math.radians(30 + 60 * i)
        caps = C.bm_merge(caps, box(0.14, 0.14, 0.05, 1.35 * math.cos(a), 1.35 * math.sin(a), z + 0.55))
    mesh_obj("PS_ST_CRITIC_PostCaps", caps, agent, [S["accent"]], M, "barrier_caps")
    eye = merged(ring_v(0.24, 0.32, 0.06, segments=32), xform(ring_v(0.0, 0.16, 0.04, segments=24), T(0, 0, 0)))
    eye_both = merged(xform(eye.copy(), T(0, -0.2, z + 1.9)), xform(eye, T(0, 0.2, z + 1.9)))
    mesh_obj("PS_ST_CRITIC_Eye", eye_both, agent, [C.material("M_Lens_Red", C.COLOURS["critic"],
             emission_hex=C.COLOURS["critic"], emission_strength=4.0)], M, "sentinel_eye")
    chev = bmesh.new()
    for i in range(8):
        a = 2 * math.pi * i / 8
        for side in (-1, 1):
            piece = C.bm_box(0.28, 0.06, 0.03, centre=(0.12 * side, 0.0, 0))
            xform(piece, R(35 * side, "Z"))
            xform(piece, Matrix.Rotation(a, 4, "Z") @ T(0, 2.05, h + 0.02))
            chev = C.bm_merge(chev, piece)
    mesh_obj("PS_ST_CRITIC_Chevrons", chev, agent, [mats["M_Uncertain_Amber"]], M, "warning_chevrons")
    tri = bmesh.new()
    for dx, dz in ((-1.25, 2.4), (1.25, 2.6), (1.2, 1.6)):
        tri = C.bm_merge(tri, xform(vertical(C.bm_cone(0.18, 0.0, 0, 0.03, segments=3)), T(dx, 0, dz + h)))
    mesh_obj("PS_ST_CRITIC_Threats", tri, agent, [S["agent"]], M, "threat_marks")
    glyph(agent, merged(ring_v(0.27, 0.31, 0.04, segments=6), xform(C.bm_box(0.42, 0.04, 0.05), R(45, "Y")),
                        xform(C.bm_box(0.42, 0.04, 0.05), R(-45, "Y"))), S, Md)


def reviewer_identity(mats):
    """Gate of judgement: fluted pillars, segmented arch with keystone gem, gyroscope evidence ring, crystal."""
    agent = "reviewer"
    h, M, Md, S = shared_parts(agent, mats)
    z = h + 0.18
    parts = []
    for side in (-1, 1):
        px = side * 1.0
        parts += [box(0.42, 0.42, 0.16, px, 0, z), cyl(0.15, z + 0.16, 2.05, seg=12, x=px)]
        for k in range(4):
            parts.append(cyl(0.18, z + 0.4 + 0.5 * k, 0.05, seg=12, x=px))
        parts.append(box(0.38, 0.38, 0.12, px, 0, z + 2.2))
    for k in range(9):                                                       # arch voussoirs
        a = math.radians(180 * (k + 0.5) / 9)
        cx, cz = 1.0 * math.cos(a), 1.0 * math.sin(a) + z + 2.32
        parts.append(xform(C.bm_box(0.3, 0.34, 0.3), T(cx, 0, cz) @ R(-math.degrees(a) + 90, "Y")))
    parts.append(cyl(0.3, z, 0.12, seg=12))
    parts.append(cyl(0.18, z + 0.12, 0.9, seg=12, r_top=0.12))
    parts.append(cyl(0.22, z + 1.02, 0.06, seg=12))
    body(agent, M, S, parts)
    gem = xform(octahedron(0.1, 0.14), T(0, 0, z + 3.36))
    crystal = xform(octahedron(0.12, 0.22), T(0, 0, z + 1.4))
    mesh_obj("PS_ST_REVIEWER_Crystal", merged(gem, crystal), agent,
             [C.material("M_Crystal_Green", C.COLOURS["reviewer"], emission_hex=C.COLOURS["reviewer"],
                         emission_strength=3.0, alpha=0.8)], M, "evidence_crystal")
    gyro = merged(ring_v(0.62, 0.67, 0.05, segments=48), C.bm_annulus(0.5, 0.55, -0.025, 0.05, segments=48),
                  xform(ring_v(0.5, 0.55, 0.05, segments=48), R(90, "Z")))
    mesh_obj("PS_ST_REVIEWER_EvidenceRing", gyro, agent, [S["agent"]], M @ T(0, 0, z + 1.4), "evidence_ring")
    pips = bmesh.new()
    for side in (-1, 1):
        for k in range(5):
            pips = C.bm_merge(pips, box(0.06, 0.06, 0.1, side * 1.0, -0.17, z + 0.55 + 0.32 * k))
    mesh_obj("PS_ST_REVIEWER_Pips", pips, agent, [S["accent"]], M, "validation_pips")
    mesh_obj("PS_ST_REVIEWER_Halo", C.bm_annulus(0.5, 0.56, 0, 0.03, segments=48), agent, [S["agent"]],
             M @ T(0, 0, z + 3.62), "halo")
    g = merged(xform(C.bm_box(0.2, 0.05, 0.06), T(-0.13, 0, -0.05) @ R(-45, "Y")),
               xform(C.bm_box(0.48, 0.05, 0.06), T(0.1, 0, 0.06) @ R(50, "Y")))
    glyph(agent, g, S, Md)


def ledger_identity(mats):
    """Vault tower: banded octagonal vault with a round door, core column, 12-block hash spiral, crown."""
    agent = "ledger"
    h, M, Md, S = shared_parts(agent, mats)
    z = h + 0.18
    gold = mats["M_Ledger_Gold"]
    parts = [cyl(0.62, z, 0.85, seg=8), cyl(0.68, z, 0.1, seg=8), cyl(0.18, z + 0.85, 2.55, seg=16),
             cyl(0.5, z + 0.85, 0.08, seg=8, r_top=0.3)]
    body(agent, M, S, parts)
    vault = merged(C.bm_annulus(0.6, 0.66, z + 0.25, 0.05, segments=8), C.bm_annulus(0.6, 0.66, z + 0.65, 0.05, segments=8))
    door = xform(ring_v(0.18, 0.24, 0.04, segments=24), T(0, -0.6, z + 0.45))
    for i in range(6):
        a = math.pi * i / 3
        door = C.bm_merge(door, xform(C.bm_box(0.36, 0.03, 0.03), T(0, -0.61, z + 0.45) @ Matrix.Rotation(a, 4, "Y")))
    vault = merged(vault, door)
    for k in range(5):
        vault = C.bm_merge(vault, cyl(0.21, z + 1.2 + 0.5 * k, 0.04, seg=16))
    vault = C.bm_merge(vault, cyl(0.34, z + 3.4, 0.1, seg=8))
    vault = C.bm_merge(vault, cyl(0.26, z + 3.5, 0.25, seg=8, r_top=0.0))
    mesh_obj("PS_ST_LEDGER_Vault", vault, agent, [gold], M, "vault")
    centres = []
    for n in range(1, 13):
        a = math.radians(30 * (n - 1))
        local = Vector((0.6 * math.cos(a), 0.6 * math.sin(a), z + 1.05 + 0.19 * (n - 1)))
        centres.append(local)
        mesh_obj(f"PS_ST_LEDGER_Block_{n:02d}", C.bm_box(0.4, 0.24, 0.14), agent, [gold],
                 M @ T(*local) @ Matrix.Rotation(a, 4, "Z"), "ledger_block", n)
    links = bmesh.new()
    for a_pt, b_pt in zip(centres[:-1], centres[1:]):
        links = C.bm_merge(links, bar(a_pt, b_pt, 0.025))
    for c in centres:
        links = C.bm_merge(links, bar(c * Vector((0.55, 0.55, 1.0)), Vector((0, 0, c.z)), 0.02))
    mesh_obj("PS_ST_LEDGER_HashLinks", links, agent, [gold], M, "hash_links")
    ribbon = bmesh.new()
    for k in range(4):
        ribbon = C.bm_merge(ribbon, box(0.18, 0.12, 0.01, 0, -2.6 - 0.22 * k, 0.0))
    mesh_obj("PS_ST_LEDGER_AuditRibbon", ribbon, agent, [gold], M, "audit_ribbon")
    glyph(agent, merged(*(xform(ring_v(0.09, 0.12, 0.04, segments=16), T(0, 0, -0.18 + 0.18 * k)) for k in range(3))),
          S, Md)


IDENTITIES = {
    "scout": scout_identity,
    "tactician": tactician_identity,
    "critic": critic_identity,
    "reviewer": reviewer_identity,
    "ledger": ledger_identity,
}


def build():
    mats = C.material_library()
    for obj in [o for o in bpy.data.objects if o.name.startswith("PS_BLOCK_")]:
        bpy.data.objects.remove(obj, do_unlink=True)
    for agent in C.AGENTS:
        IDENTITIES[agent](mats)
    for agent in C.AGENTS:
        total = 0
        for obj in C.coll(C.STATION_COLLECTION[agent]).objects:
            if obj.type == "MESH":
                obj.data.calc_loop_triangles()
                total += len(obj.data.loop_triangles)
        print(f"[station] {agent:10s} tris={total} budget=15000 {'OK' if total <= 15000 else 'OVER'}")
    names = C.expanded_contract_names()
    wanted = [n for n in names["per_agent"] + names["ledger_blocks"] if "_Conduit" not in n]
    missing = [n for n in wanted if n not in bpy.data.objects]
    print(f"[contract] stations missing (conduits come in W7): {missing}")
