/*
 * frontend/src/test/setup.ts - browser stand-ins for component tests (jsdom has no canvas, layout or media queries).
 * The canvas 2D context is a recording stub: drawing code really runs, nothing is painted. Runs before every test file;
 * does nothing in node-environment files.
 */
import { afterEach, vi } from "vitest";

if (typeof window !== "undefined") {
  const { cleanup } = await import("@testing-library/react");
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

  const ctx: any = new Proxy({}, {
    get: (t: any, k) => (k in t ? t[k] : k === "measureText" ? () => ({ width: 10 }) : k === "canvas" ? document.createElement("canvas")
      : (k === "createLinearGradient" || k === "createRadialGradient") ? () => ({ addColorStop: () => {} }) : () => ctx),
    set: (t: any, k, v) => { t[k] = v; return true; },
  });
  HTMLCanvasElement.prototype.getContext = (() => ctx) as any;
  HTMLCanvasElement.prototype.toDataURL = () => "data:image/png;base64,";
  window.matchMedia = ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as any;
  (globalThis as any).ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
  (globalThis as any).IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} takeRecords() { return []; } };
  Element.prototype.scrollIntoView = () => {};
  window.scrollTo = (() => {}) as any;
  URL.createObjectURL = (() => "blob:test") as any;
  URL.revokeObjectURL = () => {};
}
