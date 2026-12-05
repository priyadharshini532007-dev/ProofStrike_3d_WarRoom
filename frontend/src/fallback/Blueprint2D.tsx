/*
 * frontend/src/fallback/Blueprint2D.tsx - the 2D screen (REQ-APP-002, REQ-WEB-016): same state, no WebGL.
 * Chosen when WebGL2 is missing, ?mode=2d, the GLBs fail to load, or the player accepts the low-FPS prompt.
 * Draws the 44x44 grid in a top-down isometric view: buildings, confirm markers, range rings, routes and Critic traces,
 * plus the seven agents' status chips and MINER's inferred trap zones (dashed, labelled inferred).
 */
import { AGENTS } from "../events/types";
import { claimShown, visibleClaims, type WarRoomState } from "../state/warroom";
import { AGENT_COLOR, CONFIRM_COLOR, OBJECTION_COLOR, VERDICT_COLOR } from "../three/colors";
import { agentName } from "../state/narrate";

const S = 14; // px per tile (before the iso transform)
const iso = (x: number, y: number) => [(x - y) * S * 0.5 + 44 * S * 0.5, (x + y) * S * 0.25 + 8] as const;
const pts = (tiles: [number, number][]) => tiles.map(([x, y]) => iso(x + 0.5, y + 0.5).join(",")).join(" ");

export default function Blueprint2D({ state, selected, onSelectFact }: { state: WarRoomState; selected: string | null; onSelectFact?: (id: string) => void }) {
  const cited = new Set(selected ? state.claims[selected]?.cites ?? [] : []);
  const W = 44 * S, H = 44 * S * 0.5 + 16;
  return (
    <div className="bp2d">
      <div className="bp2d-agents">
        {AGENTS.map((a) => (
          <span key={a} className={`chip st-${state.agents[a].status}`} style={{ borderColor: AGENT_COLOR[a] }}>
            {agentName(a)}: {state.agents[a].status}
            {state.agents[a].stage ? ` (${state.agents[a].stage})` : ""}
          </span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="bp2d-svg" role="img" aria-label="Base blueprint">
        <polygon points={[iso(0, 0), iso(44, 0), iso(44, 44), iso(0, 44)].map((p) => p.join(",")).join(" ")} fill="#0E1A12" stroke="#3EE6B0" strokeOpacity={0.4} />
        {Array.from({ length: 45 }, (_, i) => (
          <g key={i} stroke="#1E3A2A" strokeWidth={0.5}>
            <line x1={iso(i, 0)[0]} y1={iso(i, 0)[1]} x2={iso(i, 44)[0]} y2={iso(i, 44)[1]} />
            <line x1={iso(0, i)[0]} y1={iso(0, i)[1]} x2={iso(44, i)[0]} y2={iso(44, i)[1]} />
          </g>
        ))}
        {state.rings.map((r) => {
          const f = state.facts[r.fact_id];
          if (!f) return null;
          const [cx, cy] = iso(f.tile[0] + f.size / 2, f.tile[1] + f.size / 2);
          return <ellipse key={r.fact_id} cx={cx} cy={cy} rx={r.radius_tiles * S * 0.707} ry={r.radius_tiles * S * 0.354} fill="none" stroke="#FF6B6B" strokeOpacity={0.45} />;
        })}
        {state.factOrder.map((id) => {
          const f = state.facts[id];
          const [x, y] = f.tile, n = f.size;
          const poly = [iso(x, y), iso(x + n, y), iso(x + n, y + n), iso(x, y + n)].map((p) => p.join(",")).join(" ");
          const fill = f.status === "unknown" ? "#4B5563" : f.status === "confirm" ? CONFIRM_COLOR : "#7DD3FC";
          return (
            <polygon key={id} points={poly} fill={fill} fillOpacity={0.75} stroke={cited.has(id) ? "#fff" : "#0B1220"} strokeWidth={cited.has(id) ? 2 : 0.7} onClick={() => onSelectFact?.(id)}>
              <title>{`${id} ${f.cls} (${f.status}, conf ${f.conf})`}</title>
            </polygon>
          );
        })}
        {(state.traps?.zones ?? []).map((z) => {
          const [cx, cy] = iso(z.tile[0] + 0.5, z.tile[1] + 0.5);
          return (
            <g key={z.id}>
              <ellipse cx={cx} cy={cy} rx={S * 1.1} ry={S * 0.55} fill="#FF8A3D" fillOpacity={0.25} stroke="#FF8A3D" strokeDasharray="3 2">
                <title>{`${z.id} possible trap (inferred, ${z.level})`}</title>
              </ellipse>
              <text x={cx} y={cy + 3} textAnchor="middle" fontSize={9} fill="#FFD7BF">?{z.id.slice(2)}</text>
            </g>
          );
        })}
        {visibleClaims(state).map((c) => {
          const trace = c.objections.find((o) => o.trace_tiles && o.trace_tiles.length > 1);
          return (
            <g key={c.claim_id}>
              {c.path_tiles && c.path_tiles.length > 1 && (
                <polyline points={pts(c.path_tiles)} fill="none" stroke={VERDICT_COLOR[claimShown(c)]} strokeWidth={c.claim_id === selected ? 4 : 2.5} strokeOpacity={claimShown(c) === "struck" ? 0.3 : 1} />
              )}
              {trace && <polyline points={pts(trace.trace_tiles!)} fill="none" stroke={OBJECTION_COLOR} strokeDasharray="4 3" strokeWidth={1.6} />}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
