/*
 * frontend/src/three/grid.ts - tile grid maths for the web app.
 *
 * In:   tile coordinates (x, y in 0..43) from scout facts and claim paths.
 * Out:  three.js world positions (Y-up, metres) and range radii in metres.
 * Used by: three/Battlefield.tsx, three/Routes.tsx, fallback/Blueprint2D.tsx.
 *
 * Must give the same numbers as blender/bp_common.py:tile_to_world after the glTF
 * Z-up -> Y-up conversion (Blender (x, y, z) -> three.js (x, z, -y)).
 * tools/grid_parity.py runs both and compares them.
 * Constants mirror contracts/scene_contract.json "grid".
 */

export const TILES = 44;
export const T = 0.24;
export const GRID_TOP_Y = 1.75;

export function tileToWorld(x: number, y: number): [number, number, number] {
  const wx = (x - 21.5) * T;
  const wy = GRID_TOP_Y;
  const wz = (y - 21.5) * T;
  return [wx, wy, wz];
}

export function tilesToMetres(tiles: number): number {
  return tiles * T;
}
