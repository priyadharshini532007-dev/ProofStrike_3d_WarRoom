# QC notes

Art-director review after every visual milestone (PART 6). Each round: five weaknesses, fixes, after-render.

## W3 round 1  (render: w3_threequarter_01.png)
Weakness 1: Scout and Ledger pads cut by the bottom frame edge; not all five stations in shot. → Fix: PS_CAM_ThreeQuarter pulled back to r25.5, lens 32 → 22 mm (still at 270°, 11 m high).
Weakness 2: Station bodies unlit and invisible against the dark room; only inlay rings read. → Fix: per-station coloured top light + rim light (PS_LGT_<AGENT>_Top/_Rim); blockout bodies use M_Metal_Trim.
Weakness 3: Walls and ceiling nearly invisible; no sense of chamber or scale. → Fix: eight wall-wash area lights (PS_LGT_WallWash_NN) and a cove light strip at the wall base (in PS_ENV_WallLights).
Weakness 4: PS_NET_FloorRing_Inner (r9.8) hugged the platform's bottom step (r9.1), reading as one muddy double band. → Fix: inner ring moved to r10.4.
Weakness 5: Battlefield stand-in is a flat opaque slab; hierarchy cannot be judged yet. → Not fixed here: replaced by the real holographic battlefield in W4.
Checklist: floating/misplaced objects ☑ none  intersections ☑ none seen  inconsistent scale ☑ ok  unreadable station ☒ fixed (bodies placeholder)
           over-bright emission ☑ ok  poor composition ☒ fixed  clutter ☑ none  missing asset ☐ stations/battlefield pending (W4–W6)
           broken connection ☐ conduits pending (W7)  export risk ☑ all meshes, no curves
Result after fix: w3_threequarter_02.png. All five stations inside frame; chamber walls, ribs and light lines give scale; rings separated.
Still weak: station top lights land as colour pools on the floor beside the pads instead of on the stations (retarget in W8); battlefield stand-in (W4).

## W4 round 1  (renders: w4_battlefield_01.png, w4_threequarter_01.png)
Weakness 1: Dark circular blotch on the grid: terrain relief rose above the grid plane and hid the lines. → Fix: TERRAIN_TOP lowered to grid - 0.05 m (relief max +0.035).
Weakness 2: PS_BF_HoloBase glowed milky and flat, competing with the grid. → Fix: M_Holo_Cyan emission 0.8 → 0.25, alpha 0.18 → 0.12.
Weakness 3: Minor grid lines too heavy; tile grid read as a dense mesh. → Fix: minor width 0.010 → 0.007, M_Grid_Line emission 1.2 → 0.8; major lines (every 11th) 0.024.
Weakness 4: PS_CAM_Battlefield cropped the near grid edge. → Fix: camera r9/z9.2 → r10/z10.
Weakness 5: Hierarchy: battlefield already brightest region in the main shot (pass); terrain relief nearly invisible. → Deferred to W8 lighting pass.
Result after fix: w4_battlefield_02.png, w4_threequarter_02.png. Grid clean, blotch gone, battlefield fills >60% of PS_CAM_Battlefield.
Still weak: pale band around the grid is the metal platform top catching the 6000 W key light (reduce/soften key in W8); terrain relief low-contrast.

## W5 round 1  (render: w5_ps_render_lineupcam_01.png)
Weakness 1: Lineup camera too narrow; town hall, archer tower, generic pieces cut off. → Fix: PS_RENDER_LineupCam lens 40 → 26 mm, spacing 1.05 → 0.84 m.
Weakness 2: Plinth "edge" was a full glowing plate; white squares overpowered every building. → Fix: make_base edge is now a thin outline frame (4 strips, 0.014 m).
Weakness 3: Bodies near-black; silhouettes only read through edge lines. → Fix: M_Stone_Holo #1A2B44 → #34496B.
Weakness 4: Air-defense tubes read as vertical chimneys, not a launcher. → Fix: tilt 55° → 35° from vertical towards +Y.
Weakness 5: Labels small. → Fix: label size 0.11 → 0.13.
Result after fix: w5_ps_render_lineupcam_03.png. All nine prototypes in frame and distinct by silhouette: stepped keep + spire, crenellated tower, low round cannon, angled 2x2 launcher, slim tower + floating crystal cage, wall block, amber hex prism + "?" ring, stubby turret, hut with sloped roof.
Triangles: town_hall 230, archer_tower 352, cannon 348, air_defense 388, inferno_tower 368, wall 36, unknown 384, generic_defense 168, generic_building 104 (all within 1500 / 200).
Still weak: the battlefield showcase layout (bp_35_showcase.py) is NOT built: by rule it must come from a real saved scout.detection_done payload, which needs the trained detector (REQ-SCOUT-001, blocked by BLK-002/BLK-005). No made-up base layout is rendered.

## W6 round 1  (render: w6_threequarter_01.png)
Weakness 1: Render-only asset lineup copies appeared on the battlefield in the main shot, looking like a detected base. → Fix: lineup moved to its own RENDER_LINEUP collection, hidden for every camera except PS_RENDER_LineupCam (bp_90_render.py).
Weakness 2: Critic shield body vanished against the dark wall. → Fix: red edge trim PS_ST_CRITIC_ShieldTrim around the shield outline.
Weakness 3: Scout dish rendered as a large white emissive disc, pulling focus. → Fix: PS_ST_SCOUT_Head uses M_Metal_Trim; cyan stays on scan ring, glyph, display frame.
Weakness 4: Ledger audit ribbon trailed off-frame like a stray dashed line. → Fix: 10 → 4 segments.
Weakness 5: Status bands read clearly from the main camera (pass). Stations distinguishable by silhouette: mast+dish, wedge lectern, shield, arch+ring, block spiral.
Result after fix: w9_threequarter_01.png (with W7-W9 added).

## W7-W9 round 1  (renders: w9_*_01.png)
Weakness 1: PS_CAM_Establishing at 300° sat behind the Ledger tower, which blocked the battlefield. → Fix: moved into the 270° gap, z 1.9, 15 mm.
Weakness 2: PS_CAM_Station too close, on the Scout's dark back side. → Fix: moved to the lit front side, further back, 28 mm.
Weakness 3: PS_CAM_Overview was above the ceiling (z 25 > 14) and only saw through the oculus. → Fix: z 12.8 under the ceiling, 14 mm.
Weakness 4: Conduits read as hairlines (Critic's especially). → Fix: tube radius 0.055 → 0.08.
Weakness 5: Hierarchy check on main camera: brightest region = battlefield grid + holo disc (pass); second = station glyphs/frames/status bands (pass).
Result after fix: w9_establishing_02.png, w9_station_02.png, w9_overview_02.png; w9_threequarter_01.png and w9_battlefield_01.png unchanged.
Still weak: no bloom in Blender renders (EEVEE 5.x has no built-in bloom; the web app adds selective bloom); station displays are blank glass by design (text comes from the web app); dish still reads small from the main camera.
Pivot test: bbox centre vs origin in plan: ScannerRing 0.000 m, ScanBeam 0.000 m, EvidenceRing 0.000 m, ScoutHead 0.080 m (dish leans forward of the mast axis by design; origin is on the axis).
Paths: 16 points per conduit, gaps 0.363-0.387 m (even).

## W10 closing checks (final_*_02, rot90_*_02)

1. EEVEE "Shadow buffer full" (~2400/2048 pages) in every earlier render -> some shadows silently missing.
   Fix: `shadow_pool_size = 1024` in bp_90_render.setup_render. Re-rendered: warning gone.
2. Pivot test first version FAILED the Scout head (0.11 m bbox drift). Cause: the test measured bbox drift, but the
   dish is tilted forward on purpose and must swing around the mast. Test corrected to "pivot within 0.01 m of the
   intended axis" (mast / battlefield centre / own centre): all three 0.0000 m -> PASS. Drift still reported.
3. Squint test (120x68): battlefield is the brightest region and each station reads by colour.
   Weakness kept open: the cyan floor rings are nearly as bright as the battlefield; tune in the web app's
   emissive levels (W11) rather than re-exporting.
4. Viewer (three.js) is darker than EEVEE because it has only two test lights; light parity is a W11 check.
5. Hidden-by-default objects were visible in glTF (no visibility flag). Fixed with `ps_hidden_default` extras.

## W4/W5/W5b v2: fantasy battlefield (user direction 2026-12-04), renders w4_battlefield_03, w5b_*, w9_battlefield_02, w9_threequarter_02

Built: floating island (irregular coast, grass/dry patches, hills, soil+rock cliff strata, rocky underside, hanging
rocks), checker lawn = the 44x44 grid, pond + stream + waterfall, 151 nature props, detailed castle / archer tower /
cannon / ballista battery / flame spire / mortar / cottage / wall kit, windmills, illustrative walled base with 4
compartments (occupancy check: 0 overlaps).
Fixed this round: grid too loud (field alpha 0.09, major 0.2), hills too flat (north amp 0.95), buildings too low (x1.35
height), battlefield camera too high (now shows the island edge).
Open weaknesses (next polish pass):
1. Cliff band reads as a thin dark strip; needs taller, lighter, more broken cliffs and visible strata.
2. Waterfall is hidden from both cameras (on the west rim, facing away).
3. Main camera: the island fills only ~40% of the width; needs a lower, closer cinematic framing (PRIORITY 4).
4. Stations are still simple geometric forms (PRIORITY 2).
5. Base uses tiles 8..35; the outer lawn ring is sparse.

## W6 v2 stations (stations_sheet_01/02, w9_threequarter_03/04)

Built: shared architecture (octagonal dais, status ring + two status pylons, console arc with screens and key strips,
projector + faint beam, holo display with chrome only) and five identities (radar observatory, war table, shield
bastion with sentinel eye, arched evidence gate with gyroscope, vault tower with 12-block hash spiral). 4.5k-5.5k
tris each (budget 15k). Contract names unchanged; contract missing: [].
Fixed: displays collided with taller machines (raised to h+4.5); status pylons were buried in console posts;
bodies near-black (now #4A5873 metal); projector beams too solid (alpha 0.025); screens too dim.
Open: Scout dish reads thin from the front; consoles still dark from the camera side; main camera still frames the
island at ~40% width (PRIORITY 4); chamber improvements (PRIORITY 3).

## W3 v2 chamber + PRIORITY 4 camera (w9_threequarter_05/06, w9_establishing_03, w9_battlefield_03)

Built: gallery balcony with fascia light and railing, column plinths/capitals with light strips, recessed wall insets,
three panoramic wall screens (chrome only), stepped ceiling tier with radial light strips, glowing oculus + soft
light shaft, floor inlays + floor lights, ceiling holo rings, dust motes, 10 wall uplights + oculus spot.
Camera: tools/solve_main_camera.py -> PS_CAM_ThreeQuarter (0,-25.5,12.5) -> (0,-1,0), 30 mm: island 57% of frame
width (was ~40%), every station pad, display and glyph inside the frame, 27 deg elevation, inside the wall.
Fixed: floating holo rings crossed the main view (moved under the ceiling); motes read as noise (220 -> 90, dimmer).
GLB: all PASS, 0 validator errors. Budgets nearly full: environment 57.8k/60k, battlefield 39.6k/40k.
Open: island cliffs still thin; waterfall hidden; web app (W11) not built; light parity in three.js unchecked.
