# Accessibility

Proofstrike is designed so that nothing depends on the 3D view, mouse, or colour alone.

| Area | Approach |
|---|---|
| Non-3D alternative | `?mode=2d` view, plus a table of every fact with its type, tile and confidence |
| Keyboard | All controls reachable by Tab, visible focus ring, skip-to-content link |
| Screen readers | Semantic landmarks, labelled controls, live region announcing each agent's progress |
| Colour | Confirmed, predicted and uncertain items differ by shape and text label, not only colour |
| Motion | `prefers-reduced-motion` disables 3D camera moves and station animations |
| Contrast | Text and controls target WCAG 2.1 AA (4.5:1 for body text) |
| Touch | Targets at least 44x44 px |

## How to check
1. Tab through the whole app without a mouse.
2. Turn on a screen reader (NVDA or VoiceOver) and run an analysis.
3. Enable "reduce motion" in your OS and reload.
4. Run Lighthouse accessibility audit in Chrome DevTools.
