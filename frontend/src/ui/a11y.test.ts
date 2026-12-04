import { describe, expect, it, vi } from "vitest";
import { pressable } from "./a11y";

const key = (k: string) => ({ key: k, preventDefault: vi.fn() }) as unknown as Parameters<ReturnType<typeof pressable>["onKeyDown"]>[0];

describe("pressable", () => {
  it("is a focusable button for assistive technology", () => {
    const p = pressable(() => {}, "Dismiss");
    expect(p.role).toBe("button");
    expect(p.tabIndex).toBe(0);
    expect(p["aria-label"]).toBe("Dismiss");
  });
  it("runs on Enter and Space, not on other keys", () => {
    const fn = vi.fn();
    const p = pressable(fn);
    p.onKeyDown(key("Enter"));
    p.onKeyDown(key(" "));
    p.onKeyDown(key("a"));
    expect(fn).toHaveBeenCalledTimes(2);
  });
});
