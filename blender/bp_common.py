"""
blender/bp_common.py - shared constants and helpers for every Blender build script.

In:   contracts/scene_contract.json (grid size, names).
Out:  tile_to_world(), colour table, contract name expansion; inside Blender also
      collection tree, mesh builders, the shared material library, custom-property setter,
      look_at() and save_checkpoint().
Used by: blender/bp_*.py and blender/run_all.py
         (headless: blender -b --factory-startup -P blender/run_all.py -- --stage <name>)
         and tools/grid_parity.py (which imports tile_to_world outside Blender).

bpy is imported lazily so the pure functions (tile_to_world, names) also work in plain Python.
"""

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTRACT_PATH = ROOT / "contracts" / "scene_contract.json"

with open(CONTRACT_PATH, encoding="utf-8") as _f:
    CONTRACT = json.load(_f)

TILES = CONTRACT["grid"]["tiles"]            # 44
T = CONTRACT["grid"]["tile_m"]               # 0.24 m per tile
GRID_TOP_Z = CONTRACT["grid"]["grid_top_z"]  # 1.75 m
GRID_SIZE = TILES * T                        # 10.56 m

AGENTS = CONTRACT["agents"]                  # scout, tactician, critic, reviewer, ledger

# Station layout (PART 6): angle in degrees from +X, counter-clockwise; pad height in metres.
STATION_RING_RADIUS = 13.0
STATION_LAYOUT = {
    "scout":     {"angle": 234.0, "height": 0.30},
    "tactician": {"angle": 162.0, "height": 0.45},
    "critic":    {"angle": 90.0,  "height": 0.60},
    "reviewer":  {"angle": 18.0,  "height": 0.45},
    "ledger":    {"angle": 306.0, "height": 0.30},
}
STATION_COLLECTION = {
    "scout": "SCOUT_STATION",
    "tactician": "TACTICIAN_STATION",
    "critic": "CRITIC_STATION",
    "reviewer": "REVIEWER_STATION",
    "ledger": "PROOF_LEDGER_STATION",
}

# Colour language (PART 0). Hex strings; linear values are computed by hex_to_linear().
COLOURS = {
    "background": "#05070D",
    "navy": "#0B1426",
    "metal": "#1C2433",
    "scout": "#19E6FF",
    "tactician": "#8B5CFF",
    "critic": "#FF3B4E",
    "uncertain": "#FFB020",
    "reviewer": "#10D98A",
    "ledger": "#E8B64A",
    "struck": "#5B6577",
}
AGENT_COLOUR = {"scout": "scout", "tactician": "tactician", "critic": "critic",
                "reviewer": "reviewer", "ledger": "ledger"}

# Collection tree (PART 2), parent -> children.
COLLECTION_TREE = {
    "PROOFSTRIKE": ["PROOFSTRIKE_ENVIRONMENT", "CENTRAL_BATTLEFIELD", "SCOUT_STATION", "TACTICIAN_STATION",
                    "CRITIC_STATION", "REVIEWER_STATION", "PROOF_LEDGER_STATION", "HOLOGRAPHIC_EFFECTS",
                    "DATA_INFRASTRUCTURE", "LIGHTING", "CAMERAS", "ANIMATION_ELEMENTS", "RENDER_ONLY", "RENDER_LINEUP"],
    "CENTRAL_BATTLEFIELD": ["BATTLEFIELD_BUILDINGS", "BATTLEFIELD_WALLS", "SHOWCASE_LAYOUT"],
}


def tile_to_world(x, y):
    """Centre of tile (x, y) in Blender coordinates (Z-up, metres). x, y are 0..43."""
    wx = (x - 21.5) * T
    wy = (21.5 - y) * T
    return (wx, wy, GRID_TOP_Z)


def hex_to_linear(hex_colour):
    """'#19E6FF' -> (r, g, b) in linear space, as Blender material colours expect."""
    hex_colour = hex_colour.lstrip("#")
    channels = []
    for i in (0, 2, 4):
        srgb = int(hex_colour[i:i + 2], 16) / 255.0
        if srgb <= 0.04045:
            linear = srgb / 12.92
        else:
            linear = ((srgb + 0.055) / 1.055) ** 2.4
        channels.append(linear)
    return tuple(channels)


def station_position(agent):
    """(x, y, angle_radians) of a station centre on the ring."""
    angle = math.radians(STATION_LAYOUT[agent]["angle"])
    return (STATION_RING_RADIUS * math.cos(angle), STATION_RING_RADIUS * math.sin(angle), angle)


def expanded_contract_names():
    """Every object name the web app depends on, grouped by the GLB that must contain it."""
    req = CONTRACT["required"]
    agents_upper = [a.upper() for a in CONTRACT["agents"]]
    per_agent = []
    for agent in agents_upper:
        for pattern in req["per_agent"]:
            per_agent.append(pattern.replace("{AGENT}", agent))
    blocks = []
    for n in range(1, req["ledger_blocks"]["count"] + 1):
        blocks.append(req["ledger_blocks"]["pattern"].replace("{NN}", f"{n:02d}"))
    return {
        "environment": list(req["environment"]),
        "battlefield": list(req["battlefield"]),
        "assets": list(req["assets"]),
        "per_agent": per_agent,
        "ledger_blocks": blocks,
        "cameras": list(req["cameras"]),
    }


# ================================================================ Blender-only helpers

def build_collections():
    """Create the PART 2 collection tree under the scene root. Returns {name: collection}."""
    import bpy
    scene = bpy.context.scene
    made = {}

    def get(name, parent):
        coll = bpy.data.collections.get(name)
        if coll is None:
            coll = bpy.data.collections.new(name)
        if coll.name not in [c.name for c in parent.children]:
            parent.children.link(coll)
        made[name] = coll
        return coll

    root = get("PROOFSTRIKE", scene.collection)
    for child in COLLECTION_TREE["PROOFSTRIKE"]:
        get(child, root)
    for child in COLLECTION_TREE["CENTRAL_BATTLEFIELD"]:
        get(child, made["CENTRAL_BATTLEFIELD"])
    return made


def coll(name):
    import bpy
    return bpy.data.collections[name]


def link_to(obj, collection_name):
    """Move obj so it lives only in the named collection."""
    target = coll(collection_name)
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    target.objects.link(obj)
    return obj


def set_props(obj, role, agent="none", index=-1):
    """Custom properties exported as glTF extras -> three.js userData."""
    obj["ps_role"] = role
    obj["ps_agent"] = agent
    obj["ps_index"] = index
    return obj


def new_mesh_object(name, bm, collection_name, material_list=None):
    """Turn a bmesh into a named object in a collection."""
    import bpy
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    coll(collection_name).objects.link(obj)
    for m in material_list or []:
        mesh.materials.append(m)
    return obj


def bm_annulus(r_in, r_out, z_bottom, height, segments=96, start_deg=0.0, sweep_deg=360.0):
    """A flat ring (or arc segment) with thickness. Returns a bmesh."""
    import bmesh
    bm = bmesh.new()
    full = abs(sweep_deg - 360.0) < 1e-6
    count = segments if full else segments + 1
    rings = []
    for z in (z_bottom, z_bottom + height):
        inner, outer = [], []
        for i in range(count):
            a = math.radians(start_deg + sweep_deg * i / segments)
            inner.append(bm.verts.new((r_in * math.cos(a), r_in * math.sin(a), z)))
            outer.append(bm.verts.new((r_out * math.cos(a), r_out * math.sin(a), z)))
        rings.append((inner, outer))
    (bi, bo), (ti, to) = rings
    n = count if full else count - 1
    for i in range(n):
        j = (i + 1) % count
        bm.faces.new((to[i], to[j], ti[j], ti[i]))        # top
        bm.faces.new((bi[i], bi[j], bo[j], bo[i]))        # bottom
        bm.faces.new((bo[i], bo[j], to[j], to[i]))        # outer wall
        bm.faces.new((ti[i], ti[j], bi[j], bi[i]))        # inner wall
    if not full:
        for k in (0, count - 1):
            bm.faces.new((bi[k], bo[k], to[k], ti[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def bm_cylinder(radius, z_bottom, height, segments=64):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius, radius2=radius, depth=height)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, z_bottom + height / 2))
    return bm


def bm_cone(r_bottom, r_top, z_bottom, height, segments=32):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=r_bottom, radius2=r_top, depth=height)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, z_bottom + height / 2))
    return bm


def bm_box(sx, sy, sz, centre=(0, 0, 0)):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    bmesh.ops.translate(bm, verts=bm.verts, vec=centre)
    return bm


def bm_merge(target, source):
    """Append source bmesh geometry into target (both bmesh). Frees source."""
    import bpy
    mesh = bpy.data.meshes.new("_tmp_merge")
    source.to_mesh(mesh)
    source.free()
    target.from_mesh(mesh)
    bpy.data.meshes.remove(mesh)
    return target


def look_at(obj, target):
    """Point a camera or light's -Z axis at target (x, y, z)."""
    from mathutils import Vector
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def face_centre_rotation(x, y):
    """Z rotation that turns an object's local +Y towards the room centre from (x, y)."""
    return math.atan2(-y, -x) - math.pi / 2


def material(name, base_hex, metallic=0.0, roughness=0.5, emission_hex=None, emission_strength=0.0, alpha=1.0):
    """Create (or update) a glTF-safe Principled BSDF material."""
    import bpy
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    r, g, b = hex_to_linear(base_hex)
    bsdf.inputs["Base Color"].default_value = (r, g, b, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission_hex:
        er, eg, eb = hex_to_linear(emission_hex)
        bsdf.inputs["Emission Color"].default_value = (er, eg, eb, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    else:
        bsdf.inputs["Emission Strength"].default_value = 0.0
    bsdf.inputs["Alpha"].default_value = alpha
    if alpha < 1.0:
        mat.surface_render_method = "BLENDED"
        mat.use_backface_culling = False
    return mat


def material_library():
    """The shared materials (PART 5). Emission tiers: battlefield <= 6, stations <= 4,
    conduits idle 0.6, chamber light lines 1.5. Bodies stay dark; only edges glow."""
    c = COLOURS
    lib = {
        "M_Navy_Wall": material("M_Navy_Wall", c["navy"], metallic=0.3, roughness=0.55),
        "M_Metal_Dark": material("M_Metal_Dark", c["metal"], metallic=0.75, roughness=0.38),
        "M_Metal_Trim": material("M_Metal_Trim", "#3A4558", metallic=0.9, roughness=0.25),
        "M_Floor_Panel": material("M_Floor_Panel", "#0A1120", metallic=0.5, roughness=0.32),
        "M_Light_Line": material("M_Light_Line", "#9FDFFF", emission_hex="#7FD8FF", emission_strength=1.5),
        "M_Holo_Cyan": material("M_Holo_Cyan", c["scout"], emission_hex=c["scout"], emission_strength=0.25, alpha=0.12),
        "M_Holo_Cyan_Edge": material("M_Holo_Cyan_Edge", c["scout"], emission_hex=c["scout"], emission_strength=4.0),
        "M_Grid_Line": material("M_Grid_Line", c["scout"], emission_hex=c["scout"], emission_strength=0.8, alpha=0.4),
        "M_Terrain_Holo": material("M_Terrain_Holo", "#0B2A3A", metallic=0.1, roughness=0.6,
                                   emission_hex="#0E5F7A", emission_strength=0.35),
        "M_Stone_Holo": material("M_Stone_Holo", "#34496B", metallic=0.15, roughness=0.5),
        "M_Glass_Panel": material("M_Glass_Panel", "#102235", metallic=0.0, roughness=0.08,
                                  emission_hex="#19E6FF", emission_strength=0.15, alpha=0.35),
        "M_Status_Idle": material("M_Status_Idle", c["struck"], emission_hex=c["struck"], emission_strength=1.0),
        "M_Route_Violet": material("M_Route_Violet", c["tactician"], emission_hex=c["tactician"], emission_strength=3.0),
        "M_Risk_Red": material("M_Risk_Red", c["critic"], emission_hex=c["critic"], emission_strength=1.5, alpha=0.35),
        "M_Uncertain_Amber": material("M_Uncertain_Amber", c["uncertain"], emission_hex=c["uncertain"],
                                      emission_strength=2.5, alpha=0.45),
        "M_Verified_Green": material("M_Verified_Green", c["reviewer"], emission_hex=c["reviewer"], emission_strength=3.0),
        "M_Ledger_Gold": material("M_Ledger_Gold", c["ledger"], metallic=0.6, roughness=0.3,
                                  emission_hex=c["ledger"], emission_strength=1.2),
        "M_Struck_Grey": material("M_Struck_Grey", c["struck"], emission_hex=c["struck"], emission_strength=0.5),
    }
    for agent in AGENTS:
        hexc = COLOURS[AGENT_COLOUR[agent]]
        name = f"M_Agent_{agent.upper()}"
        lib[name] = material(name, hexc, emission_hex=hexc, emission_strength=3.0)
    return lib


def save_checkpoint(stage):
    """Save art/blend/checkpoints/proofstrike_<stage>_<NN>.blend with the next free number.
    Never overwrites an earlier checkpoint (rule 11)."""
    import bpy
    folder = ROOT / "art" / "blend" / "checkpoints"
    folder.mkdir(parents=True, exist_ok=True)
    number = 1
    while (folder / f"proofstrike_{stage}_{number:02d}.blend").exists():
        number += 1
    path = folder / f"proofstrike_{stage}_{number:02d}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)
    print(f"[checkpoint] {path}")
    return path


def next_render_path(stage, camera_tag):
    """art/renders/<stage>_<camera>_<NN>.png with the next free number."""
    folder = ROOT / "art" / "renders"
    folder.mkdir(parents=True, exist_ok=True)
    number = 1
    while (folder / f"{stage}_{camera_tag}_{number:02d}.png").exists():
        number += 1
    return folder / f"{stage}_{camera_tag}_{number:02d}.png"


def material_vcol(name, roughness=0.8, metallic=0.0, attribute="Col"):
    """glTF-safe material whose base colour comes only from the mesh colour attribute (exports as COLOR_0).
    Used for terrain, lawn and stone so colour variation is real geometry data, not a procedural texture."""
    import bpy
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (1, 1, 1, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Emission Strength"].default_value = 0.0
    attr = nodes.get("PS_VCol") or nodes.new("ShaderNodeVertexColor")
    attr.name = "PS_VCol"
    attr.layer_name = attribute
    links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def lerp3(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def smoothstep(e0, e1, x):
    if e1 == e0:
        return 0.0 if x < e0 else 1.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)
