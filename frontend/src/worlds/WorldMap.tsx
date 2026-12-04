/*
 * frontend/src/worlds/WorldMap.tsx - top-down tactical map of one server-side world (REQ-MP-011, REQ-MP-013).
 * In:   the world's buildings (GET /api/worlds/{id}), its defence cover per side, optional overlays: defence ranges,
 *       the last attack's deployments and spells, agent observations (weakest side), a ghost placement, and
 *       alternative tiles from an explanation.
 * Out:  a canvas; onTile(x, y) when a tile is clicked (or Enter / Space on the keyboard cursor), onHover for the ghost.
 * Keyboard: Tab to the map, arrow keys move a tile cursor (Shift = 5 tiles), Enter or Space acts on that tile. The
 * map's content is also given as text by <BuildingList> (WorldsPage), so nothing is available only as pixels.
 */
import { useEffect, useRef, useState } from "react";
import type { Cover, WorldBuilding } from "../api";
import { DEF, GRID } from "../game/catalog";

export interface Overlays { ranges: boolean; attack: boolean; observations: boolean }

export function WorldMap({ buildings, cover, overlays, ghost, alternatives, attack, onTile, onHover, size = 520, label }: {
  buildings: WorldBuilding[]; cover?: Cover; overlays: Overlays; ghost?: { kind: string; x: number; y: number; ok?: boolean } | null;
  alternatives?: { x: number; y: number }[]; attack?: { px?: number; py?: number; troop?: string; spell?: string }[] | null;
  onTile?: (x: number, y: number) => void; onHover?: (x: number, y: number) => void; size?: number; label: string;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [cur, setCur] = useState<{ x: number; y: number } | null>(null);   // keyboard cursor, shown while focused
  const cell = size / GRID;
  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const g = c.getContext("2d")!;
    g.clearRect(0, 0, size, size);
    g.fillStyle = "#13261A"; g.fillRect(0, 0, size, size);
    g.fillStyle = "rgba(255,210,90,0.08)";                         // deployment ring (outer 2 tiles)
    g.fillRect(0, 0, size, 2 * cell); g.fillRect(0, size - 2 * cell, size, 2 * cell);
    g.fillRect(0, 0, 2 * cell, size); g.fillRect(size - 2 * cell, 0, 2 * cell, size);
    g.strokeStyle = "rgba(255,255,255,0.05)";
    for (let i = 0; i <= GRID; i += 2) { g.beginPath(); g.moveTo(i * cell, 0); g.lineTo(i * cell, size); g.moveTo(0, i * cell); g.lineTo(size, i * cell); g.stroke(); }
    if (overlays.observations && cover) {
      const sides: [string, number][] = Object.entries(cover.ground);
      const weakest = sides.sort((a, b) => a[1] - b[1])[0]?.[0];
      const band = (side: string, col: string) => {
        g.fillStyle = col;
        if (side === "north") g.fillRect(0, 0, size, 3 * cell);
        if (side === "south") g.fillRect(0, size - 3 * cell, size, 3 * cell);
        if (side === "west") g.fillRect(0, 0, 3 * cell, size);
        if (side === "east") g.fillRect(size - 3 * cell, 0, 3 * cell, size);
      };
      if (weakest) band(weakest, "rgba(255,77,94,0.25)");
      g.fillStyle = "#E8F4FF"; g.font = `${Math.max(10, cell * 1.1)}px system-ui`; g.textAlign = "center";
      const lab = (s: string) => `G ${cover.ground[s]} · A ${cover.air[s]}`;
      g.fillText(lab("north"), size / 2, cell * 1.4); g.fillText(lab("south"), size / 2, size - cell * 0.5);
      g.save(); g.translate(cell * 1.2, size / 2); g.rotate(-Math.PI / 2); g.fillText(lab("west"), 0, 0); g.restore();
      g.save(); g.translate(size - cell * 0.6, size / 2); g.rotate(-Math.PI / 2); g.fillText(lab("east"), 0, 0); g.restore();
    }
    if (overlays.ranges) {
      for (const b of buildings) {
        const d = DEF[b.kind];
        if (!d?.range || d.cat !== "defense") continue;
        const cx = (b.x + d.size / 2) * cell, cy = (b.y + d.size / 2) * cell;
        g.strokeStyle = d.targets === "air" ? "rgba(155,107,255,0.55)" : d.targets === "ground" ? "rgba(255,140,60,0.55)" : "rgba(63,224,255,0.5)";
        g.beginPath(); g.arc(cx, cy, (d.range + d.size / 2) * cell, 0, Math.PI * 2); g.stroke();
        if (d.minRange) { g.setLineDash([3, 3]); g.beginPath(); g.arc(cx, cy, (d.minRange + d.size / 2) * cell, 0, Math.PI * 2); g.stroke(); g.setLineDash([]); }
      }
    }
    for (const b of buildings) {
      const d = DEF[b.kind];
      if (!d) continue;
      g.fillStyle = d.color; g.globalAlpha = d.hidden ? 0.35 : 0.9;
      g.fillRect(b.x * cell + 0.5, b.y * cell + 0.5, d.size * cell - 1, d.size * cell - 1);
      g.globalAlpha = 1;
      if (d.size >= 2) { g.fillStyle = "#0B1520"; g.font = `bold ${cell * 0.9}px system-ui`; g.textAlign = "center"; g.fillText(d.name[0], (b.x + d.size / 2) * cell, (b.y + d.size / 2) * cell + cell * 0.3); }
    }
    for (const a of alternatives ?? []) {
      const s = ghost ? DEF[ghost.kind]?.size ?? 3 : 3;
      g.setLineDash([4, 3]); g.strokeStyle = "#3EE68A"; g.lineWidth = 2;
      g.strokeRect(a.x * cell, a.y * cell, s * cell, s * cell); g.setLineDash([]); g.lineWidth = 1;
    }
    if (ghost && DEF[ghost.kind]) {
      const s = DEF[ghost.kind].size;
      g.fillStyle = ghost.ok === false ? "rgba(255,77,94,0.5)" : "rgba(63,224,255,0.45)";
      g.fillRect(ghost.x * cell, ghost.y * cell, s * cell, s * cell);
    }
    if (overlays.attack && attack) {
      for (const st of attack) {
        if (st.px == null || st.py == null) continue;
        g.fillStyle = st.spell ? "rgba(255,210,90,0.9)" : "rgba(255,77,94,0.9)";
        g.beginPath(); g.arc(st.px * cell, st.py * cell, st.spell ? cell * 0.9 : cell * 0.45, 0, Math.PI * 2); g.fill();
      }
    }
    if (cur) { g.strokeStyle = "#FFFFFF"; g.lineWidth = 2; g.strokeRect(cur.x * cell + 1, cur.y * cell + 1, cell - 2, cell - 2); g.lineWidth = 1; }
  }, [buildings, cover, overlays, ghost, alternatives, attack, size, cell, cur]);
  const tileOf = (e: React.MouseEvent) => {
    const r = (ref.current ?? (e.currentTarget as HTMLElement)).getBoundingClientRect();
    return [Math.floor(((e.clientX - r.left) / r.width) * GRID), Math.floor(((e.clientY - r.top) / r.height) * GRID)] as const;
  };
  const at = cur ? buildings.find((b) => DEF[b.kind] && cur.x >= b.x && cur.y >= b.y && cur.x < b.x + DEF[b.kind].size && cur.y < b.y + DEF[b.kind].size) : undefined;
  const onKey = (e: React.KeyboardEvent<HTMLButtonElement>) => {
    const step = e.shiftKey ? 5 : 1;
    const d: Record<string, [number, number]> = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
    const c = cur ?? { x: GRID / 2, y: GRID / 2 };
    if (d[e.key]) {
      e.preventDefault();
      const n = { x: Math.max(0, Math.min(GRID - 1, c.x + d[e.key][0])), y: Math.max(0, Math.min(GRID - 1, c.y + d[e.key][1])) };
      setCur(n); onHover?.(n.x, n.y);
    } else if ((e.key === "Enter" || e.key === " ") && onTile) {
      e.preventDefault(); onTile(c.x, c.y);
    }
  };
  return (
    <>
      <button type="button" className="wmap-wrap"
        aria-label={`${label}. ${buildings.length} buildings. Arrow keys move the tile cursor${onTile ? ", Enter acts on the tile" : ""}. The building list below gives the same content as text.`}
        onFocus={() => !cur && setCur({ x: GRID / 2, y: GRID / 2 })} onBlur={() => setCur(null)} onKeyDown={onKey}
        onClick={(e) => { const [x, y] = tileOf(e); onTile?.(x, y); }}
        onMouseMove={(e) => { const [x, y] = tileOf(e); onHover?.(x, y); }}>
        <canvas ref={ref} width={size} height={size} className="wmap" aria-hidden="true" />
      </button>
      <p className="sr-only" aria-live="polite">{cur ? `Tile ${cur.x}, ${cur.y}${at ? `: ${DEF[at.kind].name} level ${at.level}` : ": empty"}` : ""}</p>
    </>
  );
}

/** The same world as text: every building with its tile and level, defences with range and targets. */
export function BuildingList({ buildings, onRemove }: { buildings: WorldBuilding[]; onRemove?: (id: string, name: string) => void }) {
  const rows = [...buildings].filter((b) => DEF[b.kind]).sort((a, b) => DEF[a.kind].name.localeCompare(DEF[b.kind].name) || a.y - b.y || a.x - b.x);
  return (
    <details className="wlist">
      <summary>Building list ({rows.length}) - the map as text</summary>
      <table className="pl-table">
        <caption className="sr-only">Buildings in this world</caption>
        <thead><tr><th scope="col">Building</th><th scope="col">Tile (x, y)</th><th scope="col">Level</th><th scope="col">Range / targets</th>{onRemove && <th scope="col"><span className="sr-only">Actions</span></th>}</tr></thead>
        <tbody>{rows.map((b) => {
          const d = DEF[b.kind];
          return (
            <tr key={b.id}><td>{d.name}</td><td>{b.x}, {b.y}</td><td>{b.level}</td><td>{d.range ? `${d.range} tiles · ${d.targets}` : "-"}</td>
              {onRemove && <td>{b.kind !== "hall" && <button onClick={() => onRemove(b.id, d.name)} aria-label={`Remove ${d.name} at ${b.x}, ${b.y}`}>remove</button>}</td>}</tr>
          );
        })}</tbody>
      </table>
    </details>
  );
}
