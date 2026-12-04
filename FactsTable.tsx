export type Fact = {
  id: string | number;
  type: string;
  tile: [number, number];
  confidence: number;
  label: "visually_confirmed" | "predicted" | "uncertain";
};

const MARK: Record<Fact["label"], string> = {
  visually_confirmed: "● Confirmed",
  predicted: "▲ Predicted",
  uncertain: "◆ Uncertain",
};

/** Accessible, non-3D view of every fact. Status uses a symbol and text, not colour alone. */
export default function FactsTable({ facts }: { facts: Fact[] }) {
  return (
    <table>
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
          <tr key={f.id}>
            <th scope="row">{f.id}</th>
            <td>{f.type}</td>
            <td>{f.tile[0]}, {f.tile[1]}</td>
            <td>{Math.round(f.confidence * 100)}%</td>
            <td>{MARK[f.label]}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
