// frontend/e2e/a11y.spec.ts - accessibility in a real browser: every page scanned by axe-core with the WCAG 2.2 A/AA
// rules including colour contrast, and the main tasks done with the keyboard only (no mouse) with a visible focus.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { expect, test, type Page } from "@playwright/test";

// axe is injected through the DevTools protocol, which the page's Content-Security-Policy does not govern, so the
// policy stays fully on and any violation by the app itself still fails the test.
const AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
const PAGES = [["cover", "/"], ["knowledge base", "/#/kb"], ["village planner", "/#/village"], ["simulation worlds", "/#/worlds"]] as const;

async function violations(page: Page): Promise<string[]> {
  await page.evaluate(`${AXE}
;void 0`);
  return page.evaluate(async () => {
    const axe = (window as unknown as { axe: { run: (c: Document, o: object) => Promise<{ violations: { id: string; nodes: { target: string[]; failureSummary?: string }[] }[] }> } }).axe;
    const r = await axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] } });
    return r.violations.flatMap((v) => v.nodes.slice(0, 5).map((n) => `${v.id}: ${n.target.join(" ")} - ${(n.failureSummary ?? "").split("\n")[1] ?? ""}`));
  });
}

/** Press Tab until the focused element's accessible text matches, as a keyboard user would; fails after `max` presses. */
async function tabTo(page: Page, name: RegExp, max = 40) {
  for (let i = 0; i < max; i++) {
    await page.keyboard.press("Tab");
    const label = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      const label = el && "labels" in el ? [...((el as HTMLInputElement).labels ?? [])].map((l) => l.textContent).join(" ") : "";
      return el ? `${el.getAttribute("aria-label") ?? ""} ${label} ${el.textContent ?? ""}`.trim() : "";
    });
    if (name.test(label)) return;
  }
  throw new Error(`${name} not reached with ${max} Tab presses`);
}

/** Open a page and wait until its main landmark is on screen (the live event stream keeps the network busy). */
async function open(page: Page, path: string) {
  await page.goto(path);
  await page.waitForFunction(() => [...document.querySelectorAll("main")].some((m) => m.checkVisibility()), null, { timeout: 45_000 });
  await page.waitForTimeout(800);                     // data requests settle; reduced motion is on, so nothing animates
}

async function focusVisible(page: Page) {
  return page.evaluate(() => {
    const el = document.activeElement as HTMLElement;
    const s = getComputedStyle(el);
    return (s.outlineStyle !== "none" && parseFloat(s.outlineWidth) > 0) || s.boxShadow !== "none";
  });
}

// Every test fails if the page breaks its Content-Security-Policy or throws (a CSP block shows up as both).
const problems = new WeakMap<Page, string[]>();
test.beforeEach(({ page }) => {
  const seen: string[] = [];
  problems.set(page, seen);
  page.on("pageerror", (e) => seen.push(`page error: ${e.message}`));
  page.on("console", (m) => { if (/Content Security Policy/i.test(m.text())) seen.push(`CSP: ${m.text().slice(0, 200)}`); });
});
test.afterEach(({ page }) => { expect(problems.get(page)).toEqual([]); });

test("the built page carries a strict Content-Security-Policy", async ({ page }) => {
  await open(page, "/");
  const csp = await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute("content");
  expect(csp).toMatch(/default-src 'self'/);
  expect(csp).toMatch(/object-src 'none'/);
  expect(csp).not.toMatch(/'unsafe-eval'/);
});

for (const [name, path] of PAGES) {
  test(`${name}: no WCAG A/AA violations, colour contrast included`, async ({ page }) => {
    await open(page, path);
    expect(await violations(page)).toEqual([]);
  });
}

test("keyboard only: skip link, then create a profile and sign in through the dialog", async ({ page }) => {
  await open(page, "/#/kb");
  await page.keyboard.press("Tab");
  await expect(page.locator(":focus")).toHaveText(/Skip to main content/);
  expect(await focusVisible(page)).toBe(true);

  await tabTo(page, /Choose a profile/);
  expect(await focusVisible(page)).toBe(true);
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  expect(await page.evaluate(() => !!document.activeElement?.closest("[role=dialog]"))).toBe(true);   // focus moved in

  await page.keyboard.press("Escape");                                                                // Escape closes
  await expect(dialog).toBeHidden();
  await expect(page.locator(":focus")).toHaveText(/Choose a profile/);                                // focus returns

  await page.keyboard.press("Enter");
  await expect(dialog).toBeVisible();
  await tabTo(page, /New profile name/);
  await page.keyboard.type("keyboard user");
  await page.keyboard.press("Tab");
  await page.keyboard.type("e2e-passphrase-123");
  await page.keyboard.press("Enter");
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("group", { name: "Signed-in profile" }).first()).toContainText("keyboard user");
  expect(await violations(page)).toEqual([]);
});

test("keyboard only: Tab never gets stuck and every focused control shows where focus is", async ({ page }) => {
  await open(page, "/#/village");
  const seen = new Set<string>();
  for (let i = 0; i < 25; i++) {
    await page.keyboard.press("Tab");
    const id = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      return el && el !== document.body ? `${el.tagName}:${el.textContent?.slice(0, 30)}:${el.getAttribute("aria-label") ?? ""}` : "";
    });
    if (!id) continue;
    seen.add(id);
    expect(await focusVisible(page), `no visible focus on ${id}`).toBe(true);
  }
  expect(seen.size).toBeGreaterThan(5);
});

test("signed in: the worlds and village pages with their content pass the same scan", async ({ page }) => {
  await open(page, "/#/kb");
  const r = await page.evaluate(() => fetch("/api/session", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: "scan user", passphrase: "e2e-passphrase-456" }) }).then((x) => x.status));
  expect(r).toBe(200);
  await open(page, "/#/worlds");
  await page.reload();
  await page.getByRole("toolbar", { name: "View and overlays" }).waitFor();
  expect(await violations(page)).toEqual([]);
  await open(page, "/#/village");
  expect(await violations(page)).toEqual([]);
});

test("analysis page: a recorded run, opened with the keyboard, passes the scan", async ({ page }) => {
  await open(page, "/");
  const picker = page.getByRole("combobox", { name: "Watch a recorded run" });
  test.skip(await picker.count() === 0, "no recorded runs in public/replay");
  await picker.focus();
  await page.keyboard.press("ArrowDown");                         // a keyboard user picks the first recorded run
  await page.locator(".runpage").waitFor({ timeout: 30_000 });
  await page.waitForTimeout(1500);
  expect(await violations(page)).toEqual([]);
});

test("every view has its own page title (WCAG 2.4.2)", async ({ page }) => {
  const titles = new Set<string>();
  for (const path of ["/", "/#/kb", "/#/village", "/#/worlds"]) {
    await open(page, path);
    const t = await page.title();
    expect(t).toMatch(/Proofstrike/);
    titles.add(t);
  }
  expect(titles.size).toBe(4);
});

test("content reflows at 320 CSS pixels without sideways scrolling (WCAG 1.4.10)", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  for (const path of ["/", "/#/kb", "/#/village", "/#/worlds"]) {
    await open(page, path);
    const over = await page.evaluate(() => {
      const w = document.documentElement.clientWidth;
      return [...document.querySelectorAll<HTMLElement>("body *")]
        .filter((el) => el.checkVisibility() && el.getBoundingClientRect().right > w + 1 && !el.closest("canvas, pre, table, [data-scroll-x]"))
        .slice(0, 5).map((el) => `${el.tagName.toLowerCase()}.${el.className}`.slice(0, 80));
    });
    expect(over, path).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1), path).toBe(true);
  }
});

test("the strategy game page passes the scan", async ({ page }) => {
  await open(page, "/#/game");
  await page.waitForTimeout(3000);
  expect(await violations(page)).toEqual([]);
});

test("high contrast: forced colours keep visible focus, and 'more contrast' brightens dimmed text", async ({ page }) => {
  await page.emulateMedia({ forcedColors: "active" });
  await open(page, "/#/kb");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  expect(await focusVisible(page)).toBe(true);
  await page.emulateMedia({ forcedColors: "none", contrast: "more" });
  const dim = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--dim").trim().toUpperCase());
  expect(dim).toBe("#C9D4E5");
});
