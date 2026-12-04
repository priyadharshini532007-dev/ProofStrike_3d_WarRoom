# Accessibility

Proofstrike is designed so that nothing depends on the 3D view, the mouse, or colour alone.

| Area | Approach | Where |
|---|---|---|
| Non-3D alternative | `?mode=2d` view (also used when WebGL2 is missing), a 2D battlefield map, and a table of every fact with its building, tile, confidence and status | `src/App.tsx`, `src/ui/FactsTable.tsx` |
| Keyboard | Every control reachable by Tab, visible focus ring, skip-to-content links, dialogs trap focus and close on Escape, tabs and the world map take arrow keys | `src/ui/a11y.tsx`, `src/ui/SkipLink.tsx` |
| Screen readers | Labelled controls and landmarks; a live region announces which agent is working and when the run ends; the reasoning feed is a live log | `src/ui/LiveStatus.tsx`, `src/ui/Panels.tsx` |
| Colour | Fact status is a symbol plus words (Accepted, Needs your check, Unknown), not colour alone | `src/ui/FactsTable.tsx` |
| Motion | `prefers-reduced-motion` stops camera flights and shortens CSS animations and transitions | `src/ui/useReducedMotion.ts`, `src/styles.css` |
| Checked in CI | `eslint-plugin-jsx-a11y` rules; component tests for the above | `frontend/eslint.config.js`, `src/ui/a11y.components.test.tsx` |

## Not yet verified
- Contrast has not been measured against WCAG 2.1 AA (4.5:1 for body text).
- Touch targets are not all 44x44 px; the game HUD uses smaller buttons.
- No screen-reader session (NVDA / VoiceOver) or Lighthouse audit has been recorded yet.

## How to check
1. Tab through the whole app without a mouse.
2. Turn on a screen reader (NVDA or VoiceOver) and run an analysis.
3. Enable "reduce motion" in your OS and reload.
4. Run the Lighthouse accessibility audit in Chrome DevTools.
