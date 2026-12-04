# Web app end-to-end check - 2026-12-04

Checked in the Claude desktop browser pane against the real backend (`python -m uvicorn app.main:app --port 8000`)
and the Vite dev server (`npm --prefix frontend run dev`). Detector: `models/detector.pt` (YOLO11n fine-tuned on the
public CC BY Find This Base set). Tactician / baseline model: local Ollama qwen2.5:3b (no Groq/Gemini keys: BLK-003).

| Step | What was seen | Run |
|---|---|---|
| Upload | Held-out screenshot (test split image 7) chosen through the file input, top + right grid corners tapped (2/2 dots), "Run the five agents" | R-20261204-0003 |
| Live feed | Lines arrived while the run worked: Scout counts per class with confirm / hidden numbers and count warnings, ranges, each Tactician claim with template + cites, Critic objections with reasons, Reviewer verdicts with recomputed values | R-20261204-0003 |
| 3D room | Buildings cloned at Scout's tiles, red range rings, routes coloured by verdict; stations lit from agent events | R-20261204-0003 |
| GPU loss | Once during the run the WebGL context was lost (local model on the same GPU); 3D came back; app now switches to 2D with a reason on `webglcontextlost` | R-20261204-0003 |
| Evidence | Clicking claim C-022 showed template, verdict, code check, Critic path objection, cited facts with detector crops | R-20261204-0003 |
| Verify | "Verify in this browser" recomputed 203 ledger lines: chain intact | R-20261204-0003 |
| Two systems | "Ask the ordinary AI" returned 5 statements from qwen2.5:3b that treat rule ids (R-032, R-010) as units, beside the checked claims (0 accepted, 6 struck, 12 disputed) | R-20261204-0003 |
| Decision | Note typed, "Reject plan" pressed: panel shows "You rejected this plan. Recorded in the Proof Ledger (event 194 ...)" | R-20261204-0003 |
| Replay | "REPLAY of run R-20261204-0001, recorded 2026-12-04 14:24 UTC" badge, events played in order, 2D view (?mode=2d) | replay file |
| Phone | 375x812 emulation: no horizontal overflow (scrollWidth 375), panels stacked | replay file |

Pipeline check without the UI (same backend): R-20261204-0001 without taps stopped with
`NeedTwoTap: grid fit score 0.32 is below 0.6` (dataset images are stretched to 1920x1920 squares); the UI now asks for
the two corner taps when that happens. R-20261204-0002 with taps finished in 40.0 s: 0 accepted, 8 struck, 9 disputed.

Not checked: a real phone, performance budgets, the connection-lost banner (stream not cut on purpose), the network
unplugged, Playwright smoke (not installed).
