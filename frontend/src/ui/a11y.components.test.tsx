// @vitest-environment jsdom
// Skip link, live status region, the text facts table and the reduced-motion hook.
import { act, render, renderHook, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import FactsTable from "./FactsTable";
import LiveStatus from "./LiveStatus";
import SkipLink from "./SkipLink";
import { useReducedMotion } from "./useReducedMotion";

describe("accessibility components", () => {
  it("SkipLink points at the main content", () => {
    render(<SkipLink />);
    expect(screen.getByRole("link", { name: /skip to main content/i }).getAttribute("href")).toBe("#main");
  });

  it("LiveStatus is a polite live region", () => {
    render(<LiveStatus message="ARCHER finished" />);
    const el = screen.getByRole("status");
    expect(el.getAttribute("aria-live")).toBe("polite");
    expect(el.textContent).toBe("ARCHER finished");
  });

  it("FactsTable shows status as text, not colour alone", () => {
    render(
      <FactsTable facts={[
        { fact_id: "B-001", cls: "cannon", level: 9, tile: [3, 4], size: 3, conf: 0.92, status: "confirm" },
        { fact_id: "B-002", cls: "mortar", tile: [8, 8], size: 3, conf: 0.5, status: "accepted" },
        { fact_id: "B-003", cls: "wall", tile: [1, 1], size: 1, conf: 0.1, status: "unknown" },
      ]} />,
    );
    expect(screen.getByRole("table")).toBeTruthy();
    expect(screen.getByText(/Needs your check/)).toBeTruthy();
    expect(screen.getByText(/Accepted/)).toBeTruthy();
    expect(screen.getByText(/Unknown/)).toBeTruthy();
    expect(screen.getByText("cannon (level 9)")).toBeTruthy();
    expect(screen.getByText("92%")).toBeTruthy();
    expect(screen.getAllByRole("columnheader")).toHaveLength(5);
  });

  it("FactsTable says when there are no facts", () => {
    render(<FactsTable facts={[]} />);
    expect(screen.getByText("No facts reported yet.")).toBeTruthy();
  });

  it("useReducedMotion follows the OS setting and its changes", () => {
    let listener: (() => void) | null = null;
    const mq = { matches: false, addEventListener: (_: string, f: () => void) => { listener = f; }, removeEventListener: vi.fn() };
    vi.stubGlobal("matchMedia", () => mq);
    window.matchMedia = (() => mq) as never;
    const { result, unmount } = renderHook(() => useReducedMotion());
    expect(result.current).toBe(false);
    mq.matches = true;
    act(() => listener!());
    expect(result.current).toBe(true);
    unmount();
    expect(mq.removeEventListener).toHaveBeenCalled();
  });
});
