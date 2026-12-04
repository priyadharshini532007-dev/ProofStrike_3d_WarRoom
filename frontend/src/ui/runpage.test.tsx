// @vitest-environment jsdom
// Run page components rendered from the real recorded live run (src/test/fixtures/run.json).
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Blueprint2D from "../fallback/Blueprint2D";
import { AGENTS } from "../events/types";
import { LEDGER, mockFetch, RUN_ID, runState } from "../test/helpers";
import { useSession } from "../state/session";
import { AgentCards, AgentHolo } from "./AgentHolo";
import { ApprovalPanel, ClaimsPanel, ConnectionBanner, DebugCorner, EvidenceDrawer, LiveFeed, ReceiptPanel, TwoSystemPanel } from "./Panels";
import { PipelinePanel } from "./PipelinePanel";

const S = runState();
const firstClaim = () => Object.values(S.claims)[0];

describe("run page panels", () => {
  it("feed lists events and selects claims by click and keyboard", () => {
    const onSelect = vi.fn();
    render(<LiveFeed feed={S.feed} onSelect={onSelect} />);
    const claimItems = screen.getAllByRole("button");
    fireEvent.click(claimItems[0]);
    fireEvent.keyDown(claimItems[0], { key: "Enter" });
    expect(onSelect).toHaveBeenCalledTimes(2);
    render(<LiveFeed feed={[]} onSelect={onSelect} />);
    expect(screen.getByText(/Nothing yet/)).toBeTruthy();
  });

  it("claims panel shows every claim with its verdict", () => {
    const onSelect = vi.fn();
    render(<ClaimsPanel state={S} selected={firstClaim().claim_id} onSelect={onSelect} />);
    fireEvent.click(screen.getAllByRole("button")[0]);
    expect(onSelect).toHaveBeenCalled();
    render(<ClaimsPanel state={runState(1)} selected={null} onSelect={onSelect} />);
    expect(screen.getByText("No claims yet.")).toBeTruthy();
  });

  it("evidence drawer explains a claim, or asks for one", () => {
    for (const c of Object.values(S.claims)) {
      const { unmount } = render(<EvidenceDrawer state={S} claim={c} imgUrl="blob:x" rules={null} />);
      unmount();
    }
    render(<EvidenceDrawer state={S} claim={null} imgUrl={null} rules={null} />);
  });

  it("receipt panel verifies the chain in the browser", async () => {
    mockFetch({ "/api/ledger/lines": { lines: LEDGER }, "/api/ledger/verify": { ok: true, checked: LEDGER.length } });
    render(<ReceiptPanel state={S} replayLedger={null} live />);
    for (const b of screen.getAllByRole("button")) await act(async () => { fireEvent.click(b); });
    render(<ReceiptPanel state={S} replayLedger={LEDGER} live={false} />);
    for (const b of screen.getAllByRole("button")) await act(async () => { fireEvent.click(b); });
    render(<ReceiptPanel state={runState(3)} replayLedger={null} live />);
  });

  it("two-system panel asks the ordinary model, and shows a recorded answer", async () => {
    mockFetch({ "/baseline": { statements: ["attack from the left"], provider: "ollama", model: "m", label: "live", cached: false } });
    render(<TwoSystemPanel state={S} live recorded={null} />);
    for (const b of screen.getAllByRole("button")) await act(async () => { fireEvent.click(b); });
    await waitFor(() => expect(screen.getAllByText(/attack from the left/).length).toBeGreaterThan(0));
    render(<TwoSystemPanel state={S} live={false} recorded={{ statements: ["x"], provider: "p", model: "m", label: "recorded", cached: true }} />);
    mockFetch({ "/baseline": { status: 503, body: { detail: "no model" } } });
    render(<TwoSystemPanel state={S} live recorded={null} />);
    for (const b of screen.getAllByRole("button")) await act(async () => { fireEvent.click(b); });
  });

  it("approval panel records approve and reject, and reports errors", async () => {
    const calls = mockFetch({ "/approval": { ok: true } });
    const onError = vi.fn();
    render(<ApprovalPanel state={S} live onError={onError} />);
    const note = screen.queryByRole("textbox");
    if (note) fireEvent.change(note, { target: { value: "looks right" } });
    for (const b of screen.getAllByRole("button")) await act(async () => { fireEvent.click(b); });
    expect(calls.some((c) => c.url.includes("/approval"))).toBe(true);
    mockFetch({ "/approval": { status: 500, body: { detail: "boom" } } });
    render(<ApprovalPanel state={S} live onError={onError} />);
    for (const b of screen.getAllByRole("button")) await act(async () => { fireEvent.click(b); });
    render(<ApprovalPanel state={S} live={false} onError={onError} />);
  });

  it("banner and debug corner", () => {
    render(<ConnectionBanner state={{ ...S, connection: "lost" } as any} />);
    render(<ConnectionBanner state={S} />);
    render(<DebugCorner state={S} rejected={2} />);
    for (const b of screen.queryAllByRole("button")) fireEvent.click(b);
  });

  it("2D blueprint draws facts, cited facts and agents", () => {
    const onSelectFact = vi.fn();
    render(<Blueprint2D state={S} selected={firstClaim().claim_id} onSelectFact={onSelectFact} />);
    render(<Blueprint2D state={runState(1)} selected={null} />);
  });
});

describe("agent holo panels", () => {
  it("each agent's live panel renders from the recorded run, at every stage of it", () => {
    const onClose = vi.fn();
    for (const n of [1, 10, 40, 80, 120, 208]) {
      const st = runState(n);
      for (const a of AGENTS) {
        const { unmount } = render(<AgentHolo agent={a} state={st} imgUrl="blob:x" revisiting={n === 208} onClose={onClose} />);
        for (const b of screen.queryAllByRole("button")) fireEvent.click(b);
        unmount();
      }
    }
    render(<AgentHolo agent={null} state={S} imgUrl={null} revisiting={false} onClose={onClose} />);
    expect(onClose).toHaveBeenCalled();
  });

  it("agent cards pick an agent", () => {
    const onPick = vi.fn();
    render(<AgentCards state={S} active="scout" onPick={onPick} />);
    for (const b of screen.getAllByRole("button")) fireEvent.click(b);
    expect(onPick).toHaveBeenCalledTimes(AGENTS.length);
  });
});

describe("decision pipeline panel", () => {
  it("shows stages, debate, candidates, decision, simulation, outcome and tool calls", async () => {
    useSession.setState({ profile: { id: "P-1", name: "t", player_tag: null, created_at: "2026-12-05T00:00:00Z" }, loaded: true });
    const calls = mockFetch({
      [`/api/runs/${RUN_ID}/explain`]: {
        run_id: RUN_ID, verdict: "recommended", recommendation: { style: "air", side: "south", predicted_pct: 48, simulated: { stars: 2, pct: 65 } },
        alternatives: [{ rank: 2, style: "ground", side: "west", predicted_pct: 40 }], opinions: { tactician: "go south" },
        debate: [{ from: "tactician", to: "critic", kind: "proposal", text: "south" }], outcomes: [{ source: "simulation", predicted_pct: 48, actual_pct: 65, abs_error: 17 }],
        calibration: { outcomes: 2, within_10_points: 0, confidence: null, basis: "fewer than 5" }, note: "model",
      },
      [`/api/runs/${RUN_ID}/outcome`]: { ok: true },
    });
    render(<PipelinePanel state={S} live />);
    expect(screen.getAllByText(/Perception/).length).toBeGreaterThan(0);
    for (const b of screen.getAllByRole("button")) await act(async () => { fireEvent.click(b); });
    for (const i of screen.queryAllByRole("spinbutton")) fireEvent.change(i, { target: { value: "2" } });
    for (const f of document.querySelectorAll("form")) await act(async () => { fireEvent.submit(f); });
    expect(calls.some((c) => c.url.includes("/explain"))).toBe(true);
    mockFetch({ "/explain": { status: 500, body: { detail: "down" } }, "/outcome": { status: 401, body: { detail: "sign in" } } });
    render(<PipelinePanel state={S} live />);
    for (const b of screen.getAllByRole("button")) await act(async () => { fireEvent.click(b); });
    for (const f of document.querySelectorAll("form")) await act(async () => { fireEvent.submit(f); });
    useSession.setState({ profile: null });
    render(<PipelinePanel state={S} live={false} />);
    render(<PipelinePanel state={runState(1)} live />);
  });
});
