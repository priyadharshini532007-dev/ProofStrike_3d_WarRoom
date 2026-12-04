# VERSIONS

Exact versions in use. Recorded 2026-12-04. Update whenever anything changes (rule 14).

## Tools

| Tool | Version | How checked |
|---|---|---|
| Blender | 5.2.2 LTS (build 2026-09-15, d13f752e3b9c), Python 3.13.13 inside | `blender/bp_00_probe.py` |
| Blender render engines | `BLENDER_EEVEE` (enum), Cycles add-on present with OptiX/CUDA on RTX 4050 Laptop GPU | probe |
| glTF exporter (io_scene_gltf2) | 5.2.40; has native meshopt + Draco options | probe |
| Blender MCP server | **none connected**; MCP registry has no Blender connector. Using headless `blender -b --factory-startup -P ...` | ToolSearch + registry search |
| Node | 24.20.0 | `node --version` |
| npm | 11.19.0 | `npm --version` |
| Python | 3.13.5 | `python --version` |

## Node packages

| Package | Version | Where |
|---|---|---|
| three | 0.187.0 (released 2026-10-30) | `tools/` (viewer) |

## Python packages

| Package | Version |
|---|---|
| pydantic | 2.12.5 |
| jsonschema | 4.23.0 |
| fastapi | 0.135.1 |
| pyyaml | 6.0.3 |
| numpy | 2.4.3 |
| ultralytics | 8.4.22 |
| pytest | 9.1.1 |

Not yet installed: LLM provider SDKs (blocked by BLK-003), React/R3F stack (W11).
