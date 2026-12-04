# Proofstrike visual style ("holo-medieval command centre")

Source of truth for colours: `blender/bp_common.py COLOURS` (Blender) and `frontend/src/three/palette.ts` (web). Both must match.

## Rules

1. **Brightness hierarchy (squint test):** the battlefield is the brightest region. Next come the active station, then idle stations, then the room.
   The room never outshines data. Tested on `art/renders/final_squint_*` (120×68).
2. **Colour means state, never decoration.** Agent colours appear only on that agent's station, conduit and its own claims.
   - Scout cyan `#19E6FF`
   - Tactician violet `#8B5CFF`
   - Critic red `#FF3B4E`
   - Reviewer green `#10D98A`
   - Ledger gold `#E8B64A`
   - Uncertain amber `#FFB020` (needs a human check, detector confidence 0.40–0.75)
   - Struck / rejected slate `#5B6577` (faded, never deleted)
3. **Idle is quiet.** Idle emission stays at or below 0.6 on conduits, and status bands use idle slate. Brightness rises only from
   reducer state, which comes from backend events. No ambient "busy" animation.
4. **Room palette:** void `#05070D`, navy `#0B1426`, panel `#1C2433`, metal dark/trim. Light comes from cove strips and wall
   washes; the room never fills with flat light.
5. **Holograms:** additive-looking cyan, alpha 0.12–0.4, with a bright edge (emission 4.0) and a dim body (0.25). Grid minor lines are
   thin, and every 11th line is major.
6. **Buildings are original prototypes,** recognisable by function (town hall, archer tower, cannon, air defence,
   inferno tower, wall, generic defence, generic building, unknown). They are stone-blue holo blocks with an edge ring.
   No Supercell art, names on models or silhouettes copied from the game. The unknown marker is amber.
7. **Typography (web):** UI in a clean sans, and hashes, fact ids and numbers in monospace. Every number shown carries its
   source (fact id) or is labelled "approximate".
8. **Mode badge is always visible:** LIVE (green), REPLAY of run <id>, recorded <time> (gold), DEV FIXTURE (amber,
   striped). The disclaimer "This material is unofficial and is not endorsed by Supercell." is always on screen.
9. **Budgets:** env ≤60k tris / 5 MB, battlefield ≤40k / 3 MB, agents ≤75k / 4 MB (current: 23.4k, 15.8k, 13.5k).

## Known open tuning (from QC)

- The floor rings are nearly as bright as the battlefield in the squint test. Lower their emissive level in the web app (W11).
