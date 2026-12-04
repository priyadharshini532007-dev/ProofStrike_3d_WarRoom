import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import FactsTable from "./FactsTable";
import LiveStatus from "./LiveStatus";
import SkipLink from "./SkipLink";

afterEach(cleanup);

describe("accessibility components", () => {
  it("SkipLink points at the main content", () => {
    render(<SkipLink />);
    expect(screen.getByRole("link", { name: /skip to main content/i }).getAttribute("href")).toBe("#main");
  });

  it("LiveStatus is a polite live region", () => {
    render(<LiveStatus message="Scout finished" />);
    const el = screen.getByRole("status");
    expect(el.getAttribute("aria-live")).toBe("polite");
    expect(el.textContent).toBe("Scout finished");
  });

  it("FactsTable shows status as text, not colour alone", () => {
    render(
      <FactsTable
        facts={[{ id: 1, type: "cannon", tile: [3, 4], confidence: 0.92, label: "predicted" }]}
      />
    );
    expect(screen.getByRole("table")).toBeTruthy();
    expect(screen.getByText(/Predicted/)).toBeTruthy();
    expect(screen.getByText("92%")).toBeTruthy();
    expect(screen.getAllByRole("columnheader").length).toBe(5);
  });
});
