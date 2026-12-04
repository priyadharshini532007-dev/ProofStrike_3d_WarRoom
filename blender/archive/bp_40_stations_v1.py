"""
blender/bp_40_stations.py - W6 the five agent stations.

In:   the W3-W5 scene (pads PS_ST_<AGENT>_Pad exist; blockout bodies PS_BLOCK_* are removed here).
Out:  per station (contract names): PS_ST_<AGENT>_Glyph, _Status, _Display, PS_HOOK_<AGENT>_Panel, PS_HOOK_<AGENT>_ToBF,
      plus PS_ST_<AGENT>_Body and identity parts; PS_ST_SCOUT_Head (rotating dish), PS_ST_REVIEWER_EvidenceRing,
      PS_ST_LEDGER_Block_01..12 + PS_ST_LEDGER_HashLinks.
Used by: bp_50_network.py (conduits start at PS_HOOK_<AGENT>_ToBF), bp_80_export.py (agents GLB),
         frontend three/Stations.tsx and three/LedgerBlocks.tsx (recolour by reducer state, never by timers).

Shared parts keep the room coherent (same pad, plinth, status ring); identity comes from silhouette, glyph and colour.
Body meshes face the room centre; Display and Glyph face the main camera so they read in the working view.
Budget: <= 15,000 triangles per station.
"""

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import bp_common as C

MAIN_CAM_XY = (0.0, -25.5)


# ---------------------------------------------------------------- helpers

def station_matrix(agent):
    x, y, _ = C.station_position(agent)
    return Matrix.Translation((x, y, 0)) @ Matrix.Rotation(C.face_centre_rotation(x, y), 4, "Z")


def camera_facing_matrix(world_pos):
    """Matrix at world_pos whose local +Y points at the main camera (in plan)."""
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


def vertical(bm):
    """Rotate a flat (XY) part so it stands up in the XZ plane, facing +Y."""
    return xform(bm, Matrix.Rotation(math.radians(90), 4, "X"))


def ring_v(r_in, r_out, depth, segments=48, start=0.0, sweep=360.0):
    return vertical(C.bm_annulus(r_in, r_out, -depth / 2, depth, segments=segments, start_deg=start, sweep_deg=sweep))


# ---------------------------------------------------------------- shared station parts

def shared_parts(agent, mats):
    h = C.STATION_LAYOUT[agent]["height"]
    M = station_matrix(agent)
    upper = agent.upper()
    agent_mat = mats[f"M_Agent_{upper}"]

    plinth = C.bm_cylinder(0.7, h, 0.5, segments=32)
    body_parts = [plinth]

    # Status: a band around the plinth, tall enough to read from the main camera (>= 12 px).
    status = C.bm_annulus(0.72, 0.8, h + 0.04, 0.42, segments=48)
    mesh_obj(f"PS_ST_{upper}_Status", status, agent, [mats["M_Status_Idle"]], M, "status_light")

    # Display slab and glyph face the main camera.
    x, y, _ = C.station_position(agent)
    disp_pos = Vector((x, y, h + 3.25))
    Md = camera_facing_matrix(disp_pos)
    tilt = Matrix.Rotation(math.radians(-12), 4, "X")
    display = C.bm_box(1.7, 0.05, 0.95)
    mesh_obj(f"PS_ST_{upper}_Display", display, agent, [mats["M_Glass_Panel"]], Md @ tilt, "display")
    frame = merged(C.bm_box(1.78, 0.03, 0.03, centre=(0, 0.02, 0.49)), C.bm_box(1.78, 0.03, 0.03, centre=(0, 0.02, -0.49)),
                   C.bm_box(0.03, 0.03, 1.0, centre=(0.89, 0.02, 0)), C.bm_box(0.03, 0.03, 1.0, centre=(-0.89, 0.02, 0)))
    mesh_obj(f"PS_ST_{upper}_DisplayFrame", frame, agent, [agent_mat], Md @ tilt, "display_frame")

    # HTML panel anchor: above and in front of the display, facing the camera.
    empty(f"PS_HOOK_{upper}_Panel", agent, Md @ Matrix.Translation((0, 0.4, 0.85)), "panel_anchor")
    # Conduit start: front of the plinth (facing the battlefield); the conduit runs down over the pad
    # edge, along the floor and up the platform steps (bp_50_network.py).
    empty(f"PS_HOOK_{upper}_ToBF", agent, M @ Matrix.Translation((0, 0.78, h + 0.3)), "conduit_start")
    return h, M, Md, body_parts, agent_mat


def finish_body(agent, mats, M, body_parts):
    upper = agent.upper()
    mesh_obj(f"PS_ST_{upper}_Body", merged(*body_parts), agent, [mats["M_Metal_Dark"]], M, "body")


# ---------------------------------------------------------------- identities

def scout_identity(mats):
    agent = "scout"
    h, M, Md, body, mat = shared_parts(agent, mats)
    body.append(C.bm_cylinder(0.16, h + 0.5, 1.9, segments=16))                 # radar mast
    body.append(C.bm_cylinder(0.3, h + 0.5, 0.12, segments=16))
    finish_body(agent, mats, M, body)
    # Rotating scanner head: dish + arc array; origin on the mast axis (pivot for the web app).
    dish = merged(xform(C.bm_cone(0.05, 0.6, -0.15, 0.25, segments=24), Matrix.Rotation(math.radians(70), 4, "X")),
                  C.bm_box(0.08, 0.5, 0.08, centre=(0, 0.2, 0)))
    for k, r in enumerate((0.45, 0.6, 0.75)):
        dish = C.bm_merge(dish, xform(ring_v(r - 0.02, r, 0.02, segments=24, start=30, sweep=120),
                                      Matrix.Translation((0, 0.35 + 0.05 * k, 0.05))))
    mesh_obj("PS_ST_SCOUT_Head", dish, agent, [mats["M_Metal_Trim"], mat], M @ Matrix.Translation((0, 0, h + 2.5)), "scanner_head")
    # Circular scanning ring around the pad.
    mesh_obj("PS_ST_SCOUT_ScanRing", C.bm_annulus(1.55, 1.6, h + 0.6, 0.03, segments=64), agent, [mat],
             M, "scan_ring")
    # Small grid-map hologram plate beside the mast.
    plate = merged(C.bm_box(0.9, 0.9, 0.02, centre=(0, 0, 0)))
    for k in range(5):
        off = -0.4 + 0.2 * k
        plate = C.bm_merge(plate, C.bm_box(0.008, 0.9, 0.03, centre=(off, 0, 0.01)))
        plate = C.bm_merge(plate, C.bm_box(0.9, 0.008, 0.03, centre=(0, off, 0.01)))
    mesh_obj("PS_ST_SCOUT_MapHolo", plate, agent, [mats["M_Grid_Line"]], M @ Matrix.Translation((0.95, 0.6, h + 1.3)),
             "map_holo")
    # Glyph: target reticle (two rings and a crosshair).
    glyph = merged(ring_v(0.26, 0.3, 0.04), ring_v(0.12, 0.15, 0.04),
                   C.bm_box(0.7, 0.04, 0.03), C.bm_box(0.03, 0.04, 0.7))
    mesh_obj("PS_ST_SCOUT_Glyph", glyph, agent, [mat], Md @ Matrix.Translation((0, 0, 0.95)), "glyph")


def tactician_identity(mats):
    agent = "tactician"
    h, M, Md, body, mat = shared_parts(agent, mats)
    # Angular command lectern: a wedge with a slanted top.
    lect = bmesh.new()
    pts = [(-0.75, -0.45, 0), (0.75, -0.45, 0), (0.75, 0.45, 0), (-0.75, 0.45, 0),
           (-0.85, -0.55, 1.3), (0.85, -0.55, 1.3), (0.85, 0.55, 0.95), (-0.85, 0.55, 0.95)]
    v = [lect.verts.new((p[0], p[1], p[2] + h + 0.5)) for p in pts]
    for f in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
        lect.faces.new([v[i] for i in f])
    bmesh.ops.recalc_face_normals(lect, faces=lect.faces)
    body.append(lect)
    finish_body(agent, mats, M, body)
    # Tilted tactical slab on the lectern top.
    slab = C.bm_box(1.5, 0.95, 0.03)
    mesh_obj("PS_ST_TACTICIAN_Slab", slab, agent, [mats["M_Glass_Panel"]],
             M @ Matrix.Translation((0, 0, h + 1.65)) @ Matrix.Rotation(math.radians(-18), 4, "X"), "tactical_slab")
    # Three thin route-projection arcs above it.
    arcs = bmesh.new()
    for k, r in enumerate((0.5, 0.75, 1.0)):
        arcs = C.bm_merge(arcs, xform(ring_v(r - 0.015, r, 0.015, segments=32, start=15, sweep=150),
                                      Matrix.Translation((0, 0.1 * k, 0))))
    mesh_obj("PS_ST_TACTICIAN_Arcs", arcs, agent, [mats["M_Route_Violet"]],
             M @ Matrix.Translation((0, 0, h + 1.75)), "route_arcs")
    # Army-composition bar stack.
    bars = bmesh.new()
    for k, height in enumerate((0.35, 0.6, 0.45, 0.8)):
        bars = C.bm_merge(bars, C.bm_box(0.1, 0.1, height, centre=(-1.1 + 0.15 * k, 0.2, height / 2)))
    mesh_obj("PS_ST_TACTICIAN_Bars", bars, agent, [mat], M @ Matrix.Translation((0, 0, h)), "army_bars")
    # Glyph: abstract crown-knight: a crown band with three spikes over a diamond (our own symbol).
    glyph = merged(C.bm_box(0.5, 0.04, 0.08, centre=(0, 0, 0.1)),
                   vertical(C.bm_cone(0.0, 0.0, 0, 0.01)),
                   xform(C.bm_box(0.25, 0.04, 0.25), Matrix.Rotation(math.radians(45), 4, "Y")))
    for dx in (-0.2, 0.0, 0.2):
        glyph = C.bm_merge(glyph, xform(vertical(C.bm_cone(0.05, 0.0, 0, 0.22, segments=3)),
                                        Matrix.Translation((dx, 0, 0.15))))
    mesh_obj("PS_ST_TACTICIAN_Glyph", glyph, agent, [mat], Md @ Matrix.Translation((0, 0, 0.95)), "glyph")


def critic_identity(mats):
    agent = "critic"
    h, M, Md, body, mat = shared_parts(agent, mats)
    # Shield-shaped wall segment: pentagon (pointed bottom) extruded.
    shield = bmesh.new()
    outline = [(-0.95, 2.6), (0.95, 2.6), (0.95, 1.0), (0.0, 0.0), (-0.95, 1.0)]
    front = [shield.verts.new((x, -0.12, z + h + 0.5)) for x, z in outline]
    back = [shield.verts.new((x, 0.12, z + h + 0.5)) for x, z in outline]
    shield.faces.new(front)
    shield.faces.new(list(reversed(back)))
    for i in range(5):
        j = (i + 1) % 5
        shield.faces.new((front[i], front[j], back[j], back[i]))
    bmesh.ops.recalc_face_normals(shield, faces=shield.faces)
    body.append(shield)
    finish_body(agent, mats, M, body)
    # QC W6: red edge trim around the shield outline so it reads against the dark wall.
    trim = bmesh.new()
    for i in range(5):
        (x0, z0), (x1, z1) = outline[i], outline[(i + 1) % 5]
        a, b = Vector((x0, -0.14, z0 + h + 0.5)), Vector((x1, -0.14, z1 + h + 0.5))
        d = b - a
        bar = C.bm_box(0.06, 0.03, d.length)
        trim = C.bm_merge(trim, xform(bar, Matrix.Translation((a + b) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()))
    mesh_obj("PS_ST_CRITIC_ShieldTrim", trim, agent, [mat], M, "shield_trim")
    # Warning chevrons on the pad edge (amber, the Critic's secondary colour).
    chev = bmesh.new()
    for i in range(8):
        a = 2 * math.pi * i / 8
        for side in (-1, 1):
            piece = C.bm_box(0.28, 0.06, 0.03, centre=(0.12 * side, 0.0, 0))
            xform(piece, Matrix.Rotation(math.radians(35 * side), 4, "Z"))
            xform(piece, Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((0, 2.0, h + 0.02)))
            chev = C.bm_merge(chev, piece)
    mesh_obj("PS_ST_CRITIC_Chevrons", chev, agent, [mats["M_Uncertain_Amber"]], M, "warning_chevrons")
    # Threat triangles floating around the shield.
    tri = bmesh.new()
    for k, (dx, dz) in enumerate(((-1.25, 2.2), (1.25, 2.4), (1.15, 1.4))):
        tri = C.bm_merge(tri, xform(vertical(C.bm_cone(0.18, 0.0, 0, 0.03, segments=3)),
                                    Matrix.Translation((dx, 0, dz + h))))
    mesh_obj("PS_ST_CRITIC_Threats", tri, agent, [mat], M, "threat_marks")
    # Glyph: hexagonal shield outline with the "contradiction" mark (two crossed lines).
    glyph = merged(ring_v(0.27, 0.31, 0.04, segments=6),
                   xform(C.bm_box(0.42, 0.04, 0.05), Matrix.Rotation(math.radians(45), 4, "Y")),
                   xform(C.bm_box(0.42, 0.04, 0.05), Matrix.Rotation(math.radians(-45), 4, "Y")))
    mesh_obj("PS_ST_CRITIC_Glyph", glyph, agent, [mat], Md @ Matrix.Translation((0, 0, 0.95)), "glyph")


def reviewer_identity(mats):
    agent = "reviewer"
    h, M, Md, body, mat = shared_parts(agent, mats)
    # Tall arch frame: two pillars and a half-ring top.
    body.append(C.bm_box(0.3, 0.4, 2.3, centre=(-1.0, 0, h + 0.5 + 1.15)))
    body.append(C.bm_box(0.3, 0.4, 2.3, centre=(1.0, 0, h + 0.5 + 1.15)))
    body.append(xform(ring_v(0.85, 1.15, 0.4, segments=32, start=0, sweep=180), Matrix.Translation((0, 0, h + 2.8))))
    finish_body(agent, mats, M, body)
    # Evidence scanning ring: vertical, inside the arch, origin at its centre (web app spins it).
    mesh_obj("PS_ST_REVIEWER_EvidenceRing", ring_v(0.62, 0.68, 0.05, segments=48), agent, [mat],
             M @ Matrix.Translation((0, 0, h + 2.1)), "evidence_ring")
    # Validation pips in a row under the ring.
    pips = bmesh.new()
    for k in range(5):
        pips = C.bm_merge(pips, C.bm_box(0.1, 0.1, 0.1, centre=(-0.4 + 0.2 * k, 0, 0)))
    mesh_obj("PS_ST_REVIEWER_Pips", pips, agent, [mat], M @ Matrix.Translation((0, 0.05, h + 1.15)), "validation_pips")
    # Verified-claim halo above the arch.
    mesh_obj("PS_ST_REVIEWER_Halo", C.bm_annulus(0.5, 0.56, 0, 0.03, segments=48), agent, [mat],
             M @ Matrix.Translation((0, 0, h + 4.15)), "halo")
    # Glyph: geometric check mark.
    glyph = merged(xform(C.bm_box(0.2, 0.05, 0.06, centre=(0, 0, 0)), Matrix.Translation((-0.13, 0, -0.05)) @
                         Matrix.Rotation(math.radians(-45), 4, "Y")),
                   xform(C.bm_box(0.48, 0.05, 0.06, centre=(0, 0, 0)), Matrix.Translation((0.1, 0, 0.06)) @
                         Matrix.Rotation(math.radians(50), 4, "Y")))
    mesh_obj("PS_ST_REVIEWER_Glyph", glyph, agent, [mat], Md @ Matrix.Translation((0, 0, 0.95)), "glyph")


def ledger_identity(mats):
    agent = "ledger"
    h, M, Md, body, mat = shared_parts(agent, mats)
    body.append(C.bm_cylinder(0.18, h + 0.5, 3.0, segments=16))                 # central core
    finish_body(agent, mats, M, body)
    # 12 data blocks in a spiral column, each its own object (lit one by one by ledger.appended).
    centres = []
    for n in range(1, 13):
        a = math.radians(30 * (n - 1))
        r = 0.55
        local = Vector((r * math.cos(a), r * math.sin(a), h + 0.75 + 0.22 * (n - 1)))
        centres.append(local)
        block = C.bm_box(0.42, 0.26, 0.16)
        Mb = M @ Matrix.Translation(local) @ Matrix.Rotation(a, 4, "Z")
        mesh_obj(f"PS_ST_LEDGER_Block_{n:02d}", block, agent, [mats["M_Ledger_Gold"]], Mb, "ledger_block", n)
    # Thin hash-link bars between consecutive blocks.
    links = bmesh.new()
    for a_pt, b_pt in zip(centres[:-1], centres[1:]):
        mid = (a_pt + b_pt) / 2
        d = b_pt - a_pt
        bar = C.bm_box(0.025, 0.025, d.length)
        rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
        links = C.bm_merge(links, xform(bar, Matrix.Translation(mid) @ rot))
    mesh_obj("PS_ST_LEDGER_HashLinks", links, agent, [mats["M_Ledger_Gold"]], M, "hash_links")
    # Audit-trail ribbon on the floor, leaving the pad towards the viewer.
    ribbon = bmesh.new()
    for k in range(4):
        ribbon = C.bm_merge(ribbon, C.bm_box(0.18, 0.12, 0.01, centre=(0, -2.6 - 0.22 * k, 0.005)))
    mesh_obj("PS_ST_LEDGER_AuditRibbon", ribbon, agent, [mats["M_Ledger_Gold"]], M, "audit_ribbon")
    # Glyph: stacked chain links (three linked rings).
    glyph = merged(*(xform(ring_v(0.09, 0.12, 0.04, segments=16), Matrix.Translation((0, 0, -0.18 + 0.18 * k)))
                     for k in range(3)))
    mesh_obj("PS_ST_LEDGER_Glyph", glyph, agent, [mat], Md @ Matrix.Translation((0, 0, 0.95)), "glyph")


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
    # Triangle report per station.
    for agent in C.AGENTS:
        total = 0
        for obj in C.coll(C.STATION_COLLECTION[agent]).objects:
            if obj.type == "MESH":
                obj.data.calc_loop_triangles()
                total += len(obj.data.loop_triangles)
        print(f"[station] {agent:10s} tris={total} budget=15000 {'OK' if total <= 15000 else 'OVER'}")
    # Contract check for station names.
    names = C.expanded_contract_names()
    wanted = [n for n in names["per_agent"] + names["ledger_blocks"] if "_Conduit" not in n]
    missing = [n for n in wanted if n not in bpy.data.objects]
    print(f"[contract] stations missing (conduits come in W7): {missing}")
