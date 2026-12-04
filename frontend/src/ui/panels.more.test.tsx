// @vitest-environment jsdom
// Run-page branches the main panel tests do not reach: image drawing once a screenshot loads, rule details in the
// evidence drawer, a failing chain check, and approve / reject / baseline without a run id or with a server error.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { RulesInfo } from "../api";
import { LEDGER, mockFetch, runState } from "../test/helpers";
import { AgentHolo } from "./AgentHolo";
import { ApprovalPanel, EvidenceDrawer, ReceiptPanel, TwoSystemPanel } from "./Panels";

const S = runState();

/** An Image that "loads" as soon as its src is set, so canvas drawing code runs. */
class LoadingImage {
  onload: (() => void) | null = null;
  naturalWidth = 640;
  naturalHeight = 480;
  set src(_v: string) { queueMicrotask(() => this.onload?.()); }
}

beforeEach(() => vi.stubGlobal("Image", LoadingImage));

describe("drawing on loaded screenshots", () => {
  it("ARCHER's boxed screenshot and the evidence crops are drawn", async () => {
    const st = { ...S, facts: Object.fromEntries(Object.entries(S.facts).map(([k, f], i) => [k, { ...f, box_px: i === 0 ? undefined : [10, 10, 60, 50], status: i % 2 ? "confirm" : "ok" }])) };
    await act(async () => { render(<AgentHolo agent="scout" state={st as typeof S} imgUrl="blob:shot" revisiting={false} onClose={() => {}} />); });
    for (const c of Object.values(S.claims)) {
      await act(async () => { render(<EvidenceDrawer state={S} claim={c} imgUrl="blob:shot" rules={null} />); });
    }
  });
});

describe("evidence drawer rule details", () => {
  it("lists the rules a claim cites, with sources, or says they are not loaded", () => {
    const c = Object.values(S.claims)[0];
    const claim = { ...c, args: { ...c.args, rule_id: "R-range-cannon" }, cites: [...c.cites, "R-dps-cannon"], objections: [{ ...(c.objections[0] ?? {}), rule_id: "R-hp-cannon" }] as typeof c.objections };
    const rules = { version: "v", hash: "h", stale_banner: null, provisional: [], contested: [],
      entries: { "R-range-cannon": { rule: "range", subject: "cannon", value: 9, unit: "tiles", status: "sourced", sources: [{ url: "https://x", read: null, says: "9 tiles" }] },
        "R-dps-cannon": { rule: "dps", subject: "cannon", value: 8, status: "provisional", sources: [] } } } as unknown as RulesInfo;
    render(<EvidenceDrawer state={S} claim={claim} imgUrl={null} rules={rules} />);
    expect(screen.getByText(/R-hp-cannon: rule details not loaded/)).toBeTruthy();
    expect(screen.getByText(/read not yet/)).toBeTruthy();
    expect(screen.getByText(/replays do not carry the screenshot/)).toBeTruthy();
  });
});

describe("errors and missing run ids", () => {
  it("chain check failure is shown", async () => {
    mockFetch({ "/api/ledger/lines": { status: 500, body: { detail: "ledger unreadable" } } });
    render(<ReceiptPanel state={S} replayLedger={null} live />);
    for (const b of screen.getAllByRole("button")) await act(async () => { fireEvent.click(b); });
    expect(screen.getByText(/ledger unreadable/)).toBeTruthy();
    void LEDGER;
  });

  it("approval: no run id does nothing, a server error is reported", async () => {
    const onError = vi.fn();
    const open = { ...S, approval: null };
    const calls = mockFetch({ "/approval": { status: 500, body: { detail: "approval failed" } } });
    const { unmount } = render(<ApprovalPanel state={{ ...open, runId: null }} live onError={onError} />);
    for (const b of screen.queryAllByRole("button")) await act(async () => { fireEvent.click(b); });
    expect(calls).toHaveLength(0);
    unmount();
    render(<ApprovalPanel state={open} live onError={onError} />);
    for (const b of screen.queryAllByRole("button")) await act(async () => { fireEvent.click(b); });
    expect(onError).toHaveBeenCalledWith("approval failed");
  });

  it("baseline: no run id does nothing", async () => {
    const calls = mockFetch({});
    render(<TwoSystemPanel state={{ ...S, runId: null }} live recorded={null} />);
    for (const b of screen.queryAllByRole("button")) await act(async () => { fireEvent.click(b); });
    expect(calls).toHaveLength(0);
  });
});
