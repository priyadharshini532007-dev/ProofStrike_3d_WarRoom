// @vitest-environment jsdom
// Automated accessibility scan (axe-core, WCAG 2.2 A and AA rules) of the main screens and panels. Colour contrast is
// switched off here because jsdom does no layout or styling: it is measured from the stylesheet in ACCESSIBILITY.md.
import { render } from "@testing-library/react";
import axe from "axe-core";
import { describe, expect, it } from "vitest";
import App from "../App";
import Blueprint2D from "../fallback/Blueprint2D";
import { useSession } from "../state/session";
import { mockFetch, runState, tick } from "../test/helpers";
import { AgentCards } from "./AgentHolo";
import FactsTable from "./FactsTable";
import StrategyPanel from "./StrategyPanel";
import VillagePage from "./VillagePage";

async function violations(node: Element) {
  const r = await axe.run(node, {
    runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] },
    rules: { "color-contrast": { enabled: false } },
  });
  return r.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(" | ")}`);
}

describe("axe-core: no WCAG A/AA violations", () => {
  it("village planner", async () => {
    useSession.setState({ profile: { id: "P-1", name: "me", player_tag: null, created_at: "" }, loaded: true });
    const { container } = render(<VillagePage onExit={() => {}} />);
    expect(await violations(container)).toEqual([]);
  });

  it("run panels: agent cards, attack plan detail, 2D blueprint and the facts table", async () => {
    const s = runState();
    const { container } = render(
      <main>
        <AgentCards state={s} active={null} onPick={() => {}} />
        <StrategyPanel state={s} live />
        <Blueprint2D state={s} selected={null} />
        <FactsTable facts={Object.values(s.facts)} />
      </main>,
    );
    expect(await violations(container)).toEqual([]);
  });

  it("cover page in 2D mode", async () => {
    mockFetch({ "/api/session": { status: 401, body: {} }, "/api/runs": { runs: [] } });
    location.hash = "";
    const { container } = render(<App />);
    await tick(20);
    expect(await violations(container)).toEqual([]);
  });
});
