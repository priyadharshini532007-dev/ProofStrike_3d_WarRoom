/*
 * frontend/src/ui/FactsTable.tsx - a non-3D, screen-reader friendly table of every fact ARCHER reported.
 * Status is shown with a symbol and words, not colour alone. Statuses are the backend's own (events/types.ts).
 */
import type { FactDetection } from "../events/types";

const MARK: Record<FactDetection["status"], string> = {
  accepted: "● Accepted",
  confirm: "▲ Needs your check",
  unknown: "◆ Unknown",
};

export default function FactsTable({ facts }: { facts: FactDetection[] }) {
  if (!facts.length) return <p className="hint">No facts reported yet.</p>;
  return (
    <table className="factstable">
      <caption>Facts found in the base</caption>
      <thead>
        <tr>
          <th scope="col">ID</th>
          <th scope="col">Building</th>
          <th scope="col">Tile (x, y)</th>
          <th scope="col">Confidence</th>
          <th scope="col">Status</th>
        </tr>
      </thead>
      <tbody>
        {facts.map((f) => (
          <tr key={f.fact_id}>
            <th scope="row">{f.fact_id}</th>
            <td>{f.cls}{f.level ? ` (level ${f.level})` : ""}</td>
            <td>{f.tile[0]}, {f.tile[1]}</td>
            <td>{Math.round(f.conf * 100)}%</td>
            <td>{MARK[f.status]}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
