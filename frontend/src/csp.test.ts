// The built page's Content-Security-Policy: same origin only, no eval, no plugins, no remote hosts.
import { describe, expect, it } from "vitest";
import { CSP, CSP_DIRECTIVES } from "./csp";

describe("Content-Security-Policy", () => {
  it("allows only this origin and never plain eval", () => {
    expect(CSP).toMatch(/default-src 'self'/);
    expect(CSP).toMatch(/object-src 'none'/);
    expect(CSP).not.toMatch(/'unsafe-eval'/);
    expect(CSP_DIRECTIVES["script-src"]).not.toContain("'unsafe-inline'");
    for (const values of Object.values(CSP_DIRECTIVES)) for (const v of values) expect(v).not.toMatch(/^https?:|\*/);
  });
});
