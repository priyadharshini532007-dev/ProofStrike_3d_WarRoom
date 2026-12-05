# Accessibility

Proofstrike is designed so that nothing depends on the 3D view, the mouse, or colour alone.

| Area | Approach | Where |
|---|---|---|
| Non-3D alternative | `?mode=2d` view (also used when WebGL2 is missing), a 2D battlefield map, and a table of every fact with its building, tile, confidence and status | `src/App.tsx`, `src/ui/FactsTable.tsx` |
| Keyboard | Every control reachable by Tab, visible focus ring, skip-to-content links, dialogs trap focus and close on Escape, tabs and the world map take arrow keys | `src/ui/a11y.tsx`, `src/ui/SkipLink.tsx` |
| Screen readers | Labelled controls and landmarks; a live region announces which agent is working and when the run ends; the reasoning feed is a live log | `src/ui/LiveStatus.tsx`, `src/ui/Panels.tsx` |
| Colour | Fact status is a symbol plus words (Accepted, Needs your check, Unknown), not colour alone | `src/ui/FactsTable.tsx` |
| Live callouts | Spoken callouts are also shown as text in an assertive live region; tournament mode turns them off | `src/ui/LiveCallouts.tsx` |
| Motion | `prefers-reduced-motion` stops camera flights and shortens CSS animations and transitions | `src/ui/useReducedMotion.ts`, `src/styles.css` |
| Page titles | Each view sets its own document title (WCAG 2.4.2) | `src/App.tsx` |
| Reflow | Every page works at 320 CSS px without sideways scrolling (WCAG 1.4.10) | `src/styles.css` |
| High contrast | Forced-colours mode keeps borders and a system-highlight focus ring; `prefers-contrast: more` raises dimmed text to full strength | `src/styles.css` |
| 3D views | Both WebGL canvases are `role="img"` with a description; everything they show is also available as buttons, text or the 2D map | `src/three/WarRoom.tsx`, `src/game/GameScene.tsx` |
| Landmarks | Every page has one `<main>` and a skip link to it (cover, run page, knowledge base, village planner, worlds) | `src/App.tsx`, `src/ui/KnowledgePage.tsx`, `src/ui/VillagePage.tsx`, `src/worlds/WorldsPage.tsx` |
| Checked in CI | `eslint-plugin-jsx-a11y` rules; component tests for the above; Playwright browser tests in Chromium (axe-core with colour contrast, keyboard-only tasks) | `frontend/eslint.config.js`, `src/ui/a11y.components.test.tsx`, `frontend/e2e/a11y.spec.ts` |

## Contrast and touch targets (measured 2026-12-05)
Ratios computed with the WCAG 2.1 relative-luminance formula on the two backgrounds (page #05070D, panels #0B1426):

| Text colour | On page | On panel | AA (4.5:1) |
|---|---|---|---|
| `--text` #C9D4E5 | 13.46 | 12.28 | pass |
| `--dim` #7C8AA3 (hints, labels, idle states) | 5.77 | 5.27 | pass |
| #6F86A6 | 5.41 | 4.93 | pass |

Idle agents, locked army rows, dimmed cards and table captions used to be shown with `opacity: .5`-`.7`, which dropped
`--dim` text to 2.2-3.3:1. They now use the `--dim` colour and a dashed border instead of opacity. Only disabled buttons
stay faded (WCAG exempts inactive controls). The faded upload dock in focus mode returns to full opacity on keyboard focus.

Buttons, inputs and selects on the village planner, the callouts panel, the upload dock and the page headers have a
44 px minimum height (WCAG 2.5.8 asks 24 px; 2.5.5 AAA asks 44 px).

## Automated scan
**In a real browser** (`npm --prefix frontend run e2e`, Playwright 1.65.2, Chromium, 1366 x 820, reduced motion): axe-core
with the WCAG 2.0/2.1/2.2 A and AA rules, **colour contrast included**, on the cover, knowledge base, village planner,
simulation worlds (signed out and signed in), the strategy game page and the analysis page of a recorded run, on the
production build with its Content-Security-Policy. 13 tests, all passing on 2026-12-05; they also check page titles,
reflow at 320 px, forced-colours focus and the more-contrast mode. The first run found and these changes fixed: no `<main>` landmark or skip link on the knowledge base,
village and worlds pages; no label on the recorded-run picker; no labels on the stars, percent and note fields of
"Report the real result".

Keyboard-only tests in the same browser: Tab reaches the skip link first and it is visibly focused; the profile dialog
opens with Enter, takes focus, closes on Escape and returns focus to its button; a new profile is created and signed in
using only Tab, typing and Enter; 25 Tab presses on the village planner never get stuck and every focused control shows
a focus ring or outline; a recorded run is opened from its picker with the arrow keys.

**In jsdom** `frontend/src/ui/axe.test.tsx` runs axe-core (WCAG 2.0, 2.1 and 2.2 A and AA rules) on the village planner, the run
panels with all seven agent cards, and the 2D cover page: no violations on 2026-12-05. Colour contrast is switched off
in that test (jsdom has no layout), and a browser check found one contrast failure it could not see: default blue links
on the dark ground (about 2:1), now #9FDDF0 (13.5:1 on the page).

Trap zone ranks, risk severities and verdict states are written as a symbol and a word, never colour alone.

## Manual testing recorded
2026-12-05, built-in Chromium browser: run page and village planner opened and read as text at about 800 to 1024 px;
horizontal overflow of the pipeline strip found and fixed. This was not a keyboard-only or screen-reader session.

## Not yet verified
- Some 3D game HUD buttons are smaller than 44 px (they pass the 24 px WCAG 2.2 AA target-size rule in the scan).
- Text drawn over the 3D canvas: axe reports it as "needs review" (it cannot read a WebGL background), not as passed.
- No screen-reader session (NVDA / VoiceOver) or Lighthouse audit has been recorded yet.

## How to check
1. Tab through the whole app without a mouse.
2. Turn on a screen reader (NVDA or VoiceOver) and run an analysis.
3. Enable "reduce motion" in your OS and reload.
4. Run the Lighthouse accessibility audit in Chrome DevTools.
