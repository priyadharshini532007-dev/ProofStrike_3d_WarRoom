# Proofstrike 3D War Room

**An Evidence-Driven Multi-Agent AI System for Clash of Clans.** *Seven Specialists. One Verified Strategy.*

> **This material is unofficial and is not endorsed by Supercell.**

[![CI](https://github.com/priyadharshini532007-dev/ProofStrike_3d_WarRoom/actions/workflows/ci.yml/badge.svg)](https://github.com/priyadharshini532007-dev/ProofStrike_3d_WarRoom/actions/workflows/ci.yml)

**At a glance** (every number is from a command in this repository; CI runs them all on every push)

| Area | What is enforced |
|---|---|
| Tests | 221 backend tests (pytest, coverage gate 98 %, last full run 98.58 %), 148 frontend tests (Vitest, gate 98 %), 13 browser tests (Playwright, Chromium, against the production build) |
| Code quality | ruff with bug, security (Bandit rules), complexity (at most 15 per function) and docstring rules; ESLint with React and jsx-a11y rules; TypeScript `strict` |
| Security | strict Content-Security-Policy (no eval, no inline script), Origin check on writes, SameSite=Strict HttpOnly sessions that can be revoked, scrypt passphrases, owner-only reads, rate limits, Host allow-list, magic-byte upload checks; `pip-audit` and `npm audit` clean; no secret in the git history |
| Accessibility | axe-core WCAG 2.2 A/AA scan with colour contrast on every page in a real browser, keyboard-only sign-in, visible focus, a title and `main` landmark per page, reflow at 320 px, forced-colours and more-contrast modes, reduced motion, 2D fallback for the 3D views |
| Honesty | unknown rules stay "unknown", trap zones are always "inferred", no win is promised, no game login is ever asked for |

## 1. What it is
A read-only, local assistant that analyses an enemy base screenshot, plans an attack, challenges and verifies that plan,
and plans your own village upgrades. It never touches the game and never promises a victory.

## 2. The problem
War planning mixes reading a base, guessing hidden traps, choosing an army, timing it and keeping builders busy. A single
chatbot answers all of that confidently with nothing to check it against.

## 3. The solution
Seven specialists run in a fixed order. Statements are typed claims citing numbered facts; plain code recomputes them;
unsupported ones are rejected; every step is written to a hash-chained ledger first.

### How each part of the problem is met
| Need | How Proofstrike meets it | Code | Checked by |
|---|---|---|---|
| Read an enemy base from a screenshot or video | redaction, YOLO detector, automatic 44 x 44 grid fit (two taps as fallback), multi-frame tracks | `vision/`, `agents/scout.py` | `test_scout.py`, `test_grid.py`, `test_redact.py`, `test_video.py`, `test_track.py`, `eval/results/grid_fit.json` |
| Guess hidden traps without pretending | geometric inference, every zone labelled `inferred` with its evidence | `agents/trapper.py` | `test_seven_agents.py`, `strategy.test.tsx` |
| Choose an attack | eight candidates simulated in the game model, ranked by a calibrated estimator, army and spell limits checked | `agents/strategy.py`, `sim/` | `test_engine.py`, `eval/results/estimator_calibration.json` |
| Time the attack | phased timeline with dependencies, checked and replannable | `agents/timing.py` | `test_seven_agents.py`, `strategy.test.tsx` |
| Challenge the plan | objections backed by rule recomputation or path tracing; one bounded revision | `agents/critic.py`, `sim/pathcheck.py` | `test_critic.py`, `test_pathing.py` |
| Only verified statements reach the player | typed claims recomputed by code, independent second-model vote, four verdict states | `core/gate.py`, `core/templates.py`, `agents/reviewer.py`, `agents/verifier.py` | `test_gate.py`, `test_templates.py`, `test_reviewer.py`, `test_verifier.py`, `eval/planted_test.py` (20 of 20 false claims caught) |
| Prove what was decided | append-only SHA-256 ledger, receipts that re-verify, chain check in the browser | `core/ledger.py`, `core/receipt.py`, `frontend/src/ledger/` | `test_ledger.py`, `test_ledger_threads.py`, `verifyChain.test.ts` |
| Plan village upgrades around war days | CP-SAT schedule with prerequisites, deadlines, storage caps, hero war windows; GUARDIAN re-check | `agents/economy.py`, `agents/build_solver.py` | `test_village_callouts.py`, `village.callouts.test.tsx` |
| Stay safe and within the game's terms | read-only, no automation or memory reading, no Supercell login, disclaimer everywhere | `tools/forbidden_scan.py`, `SECURITY.md` | `forbidden_scan` in CI |
| Usable by everyone | keyboard, screen-reader announcements, 2D mode, contrast, reflow | `frontend/src/ui/a11y.tsx`, `ACCESSIBILITY.md` | `a11y.components.test.tsx`, `axe.test.tsx`, `frontend/e2e/a11y.spec.ts` |

The full register is `governance/requirements.json` (163 requirements: 95 verified, 42 implemented, 4 in progress,
4 blocked on external data or keys, 18 not started), checked by `tools/req_audit.py`.

## 4. The seven agents
| # | Agent | Key | Module | Output event | Method |
|---|---|---|---|---|---|
| 1 | ARCHER (Scout) | `scout` | `agents/scout.py` | `scout.detection_done` | detector + grid fit |
| 2 | MINER (Trap Prediction) | `trapper` | `agents/trapper.py` | `trap.zones` | geometric heuristic; always `inferred` |
| 3 | GRAND WARDEN (Strategy) | `tactician` | `agents/tactician.py`, `agents/strategy.py` | `tactician.claim`, `strategy.candidates` | typed claims (model); army, funnel, objectives, trade-off (code) |
| 4 | CLOCKTOWER (Timing) | `timing` | `agents/timing.py` | `timing.plan` | ordered phases with dependencies; replanning |
| 5 | HEADHUNTER (Critic) | `critic` | `agents/critic.py` | `critic.objection`, `strategy.critique` | rule recompute, path trace, five plan risks |
| 6 | GUARDIAN (Rules) | `reviewer` | `agents/reviewer.py`, `core/gate.py` | `gate.verdict`, `strategy.decision` | deterministic gate, second-provider vote, plan check |
| 7 | SCRIBE (Ledger) | `ledger` | `core/ledger.py`, `core/receipt.py` | `receipt.ready`, `ledger.verify` | append-only SHA-256 chain, receipts |

The event keys predate the seven display names and are kept so that old ledgers and recorded runs stay readable.
Contracts: `contracts/events.schema.json`, validated on both sides. A failed model step is reported as
`failed_safely`; the run continues with what it has.

```mermaid
flowchart LR
  A[ARCHER] --> M[MINER] --> W[GRAND WARDEN] --> C[CLOCKTOWER] --> H[HEADHUNTER] --> G[GUARDIAN] --> S[SCRIBE]
  H -. "one bounded revision" .-> W
```

## 5. Attack Mode
Upload a PNG, JPG or video and pick the enemy Town Hall level. Output: detections with confidence, a base map, inferred
trap zones, army and funnel, objectives and trade-off, a deployment timeline you can replan, objections and plan risks,
verdicts, cited evidence and a receipt. If the grid cannot be found, tap its top and right corners.

## 6. Build Mode
`#/village`: builders, Laboratory, heroes, war days, prerequisites, "needed by" hours, resources and storage caps.
`agents/economy.py`: typed or official-API timers, builders, Laboratory, war windows, prerequisites, deadlines, storage
caps. The schedule is solved with OR-Tools CP-SAT (`agents/build_solver.py`): one optional interval per upgrade and
builder, no overlap per builder, prerequisites, heroes home for war days, and lexicographic objectives (missed
deadlines, then priority-weighted finish times, then the last finish), with a fixed seed and one worker so the same
village always gets the same plan. CP-SAT replaces the greedy plan only when it is strictly better; without OR-Tools,
up to 6 upgrades every valid order is tried and longer queues use priority order with gap filling. GUARDIAN re-checks
the hard rules on whatever plan is chosen.

## 7. Technical architecture
```mermaid
flowchart LR
  UI["React + React Three Fiber<br/>3D war room, 2D fallback"] -- "REST /api" --> API["FastAPI (app/)"]
  API -- "SSE /api/stream" --> UI
  API --> LOOP["Fixed-order pipeline (agents/loop.py)"]
  LOOP --> VIS["Redaction, YOLO detector, grid (vision/)"]
  LOOP --> RULES["Sourced Rules Pack (rules/, kb/)"]
  LOOP --> SIM["Game engine in Node (sim/)"]
  LOOP --> LLM["Model router (agents/llm.py)<br/>Groq / Gemini / Ollama"]
  LOOP --> LEDGER[("Proof Ledger<br/>JSONL hash chain + SQLite")]
```

## 8. AI and vision pipeline
Names and chat are blurred, a YOLO11n detector finds buildings, a grid fit places them on 44x44 tiles. The model router
uses Groq, Gemini or a local Ollama, with retries, backoff, reply validation, a cache and usage counts. Without keys the
run still completes from the deterministic parts. The verifier must be a different provider from the proposer.

## 9. Evidence verification
`VERIFIED`, `REJECTED`, `NEEDS_REVIEW`, `INSUFFICIENT_EVIDENCE` (`core/gate.py: status_of`). Evidence that is missing
strikes a claim; stale (account facts older than 7 days, or another screenshot) or contradictory (overlapping buildings
of different classes) evidence downgrades it. `confidence` is the weakest detector confidence the verdict rests on.

## 10. Proof Ledger
Append-only JSONL, each line carrying the SHA-256 of the one before, mirrored in SQLite, re-verifiable in the browser.
That the record was not changed after it was written. Not that the facts were true or the recorder honest.

Earlier design notes: `docs/engineering/`.

## 11. 3D war room
Seven stations that react only to real backend events; a 2D mode (`?mode=2d`) with a map and fact table. The MINER and
CLOCKTOWER stations are simpler procedural shapes.

## 12. Stack
Python 3.13, FastAPI, Pydantic, SQLite, OpenCV, Ultralytics; React 19, TypeScript, Vite, React Three Fiber; Node for the
shared game engine; Blender for the original models.

## 13. Installation
```powershell
pip install -r requirements.txt
```
```powershell
npm --prefix frontend ci
```

## 14. Environment configuration
```powershell
copy .env.example .env
```
All keys are optional: `TACTICIAN_*`, `VERIFIER_*`, `VISION_*`, `COC_API_TOKEN`, `OLLAMA_*`, `LLM_TIMEOUT_S`,
`LLM_MAX_RETRIES`, `PROOFSTRIKE_ALLOWED_HOSTS`. Never commit `.env`. The detector needs `models/detector.pt`
(not committed).

## 15. Running
```powershell
python -m uvicorn app.main:app --port 8000
```
```powershell
npm --prefix frontend run dev
```
Open http://localhost:5173 and create a local profile: a name and a passphrase of at least 8 characters for this app
only. Never use your game password; Proofstrike never asks for a game login.

## 16. API
Interactive reference: http://localhost:8000/docs while the backend runs.

| Route | Purpose |
|---|---|
| `POST /api/session`, `DELETE /api/session` | sign in to (or create) a local profile with its passphrase; sign out everywhere |
| `POST /api/runs` | analyse a screenshot or video (`th_level`, optional `account`, `taps`) |
| `GET /api/stream`, `GET /api/runs`, `GET /api/runs/{id}`, `GET /api/runs/{id}/events` | live events and records |
| `GET /api/runs/{id}/explain`, `/callouts` | reasoning and verified callouts |
| `POST /api/runs/{id}/replan`, `/approval`, `/outcome`, `/baseline` | replan, decide, report, compare |
| `POST /api/facts/{id}/correct` | correct a detection |
| `POST /api/village/plan` | Build Mode |
| `GET/POST /api/worlds...` | simulation worlds |
| `POST /api/ledger/verify`, `GET /api/ledger/lines` | verify the chain |

## 17. Tests and tools
- Tests: `python -m pytest tests_py -q` and `npm --prefix frontend test`
- Lint: `ruff check .` (errors, security rules, complexity at most 15 per function) and `npm --prefix frontend run lint`
  (TypeScript, React hooks, accessibility rules)
- Browser tests: `npm --prefix frontend run e2e` (Playwright, Chromium; first time `npx --prefix frontend playwright
  install chromium`): axe-core with colour contrast on every page and keyboard-only sign-in, against the real backend on
  a throwaway store
- Coverage: `python -m pytest tests_py --cov` and `npm --prefix frontend run coverage`. Both fail below 98 % line
  coverage (`.coveragerc` `fail_under`, `frontend/vite.config.ts` `thresholds`). Left out on purpose, and listed in
  those files: the offline training scripts `vision/train.py` and `vision/prelabel.py`, the two WebGL scenes
  (`src/three/WarRoom.tsx`, `src/game/GameScene.tsx`: a test runner has no GPU, they are checked in the browser), and
  the bootstrap shims `src/main.tsx` and `src/game/planWorker.ts`.
- CI: `.github/workflows/ci.yml` runs lint, type-check, tests with coverage, the browser tests, build, `pip-audit` and `npm audit` on
  every push; Dependabot (`.github/dependabot.yml`) proposes dependency updates weekly
- All checks with timings into `docs/RESULTS.md`: `python tools/run_all_checks.py` (writes only real command output)
- Pre-commit hooks: `pip install pre-commit && pre-commit install` (ruff, YAML, whitespace, private-key check)
- Docker (backend API): see the build and run lines at the top of `Dockerfile`
- Security: see `SECURITY.md`; contributing: `CONTRIBUTING.md`; detector gap: `docs/engineering/DETECTOR_PLAN.md`
- Game engine for the backend: `npm --prefix frontend run build:engine` (bundles `frontend/src/game/sim.ts` to `sim/engine.mjs`; needs Node)
- Rules Pack: `python -m rules.load_rules`
- Planted false claims: `python eval/planted_test.py`
- Ablation: `python eval/ablation.py`
- Results slide: `python eval/make_slide.py`
- Read-only and secrets scan: `python tools/forbidden_scan.py`
- Event coverage: `python tools/event_coverage.py`
- Record a replay: `python tools/record_run.py`
- Tamper demo on a copy of the ledger: `python tools/tamper_demo.py`
- Detector: `python tools/import_coco.py` (public set -> YOLO labels), then
  `python vision/train.py --data data/hf_yolo/data.yaml --base models/yolo11n.pt --epochs 30 --imgsz 640`,
  then `python eval/detector_eval.py --data data/hf_yolo/data.yaml`
- 3D build: `blender -b --factory-startup -P blender/run_all.py -- --stage w9`
- GLB checks: `node tools/glb_check.mjs`

## 18. Security
[SECURITY.md](SECURITY.md) and [docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md). Passphrase sign-in per profile (scrypt,
throttled), sessions that end everywhere on sign-out, owner-only reads with redacted ledger lines for other profiles,
upload and Host checks, an Origin check on every state-changing request, rate limits, security headers (CSP,
COOP/CORP, HSTS over HTTPS), and a strict Content-Security-Policy on the built page: event validation is compiled at
build time, so the page runs without eval. `pip-audit`, `npm audit` and the Bandit rules (ruff `S`) run in CI. Meant
for localhost; not reviewed by a third party.

## 19. Accessibility
[ACCESSIBILITY.md](ACCESSIBILITY.md): 2D mode, keyboard support, live announcements, reduced motion, forced-colours
and more-contrast modes, a title and `main` landmark per page, reflow at 320 px. Checked automatically in a real browser
(axe-core WCAG 2.2 A/AA rules with colour contrast on every page, keyboard-only sign-in, focus visibility). Full WCAG
2.2 AA conformance is not claimed: no screen-reader session has been recorded yet.

## 20. Evaluation results
Detector on 13 test images: precision 0.97, recall 0.934, mAP50 0.974, mAP50-95 0.797 (960 px weights; the test images
show the same villages as the training images, so this is not a measure on new bases). Planted false claims: 20 of 20
caught by the gate. Full tables and timings: [docs/DATASET_AND_PERFORMANCE.md](docs/DATASET_AND_PERFORMANCE.md).
Final scorecard: [docs/FINAL_ENGINEERING_REPORT.md](docs/FINAL_ENGINEERING_REPORT.md).

## 21. Limitations
- Weak detector; no Archer Towers or Walls. The automatic grid fit passes on 36 of 37 held-out screenshots with the
  detector's boxes (`eval/results/grid_fit.json`); the rest need two corner taps. Tile accuracy against hand-placed
  positions is not measured (the dataset has none).
- Trap zones are inferred from geometry, never confirmed.
- Attacks are planned in Proofstrike's own game model. The estimator's held-out error is 5.6 points against that
  model's simulations (`eval/results/estimator_calibration.json`), not against real battles.
- Without a second independent model, model-written claims are never verified.
- Rule values were read from the community wiki on 2026-12-04, not re-checked in game.
- Timers are typed; no sourced upgrade cost or prerequisite data.
- Local passphrases only (no multi-factor sign-in); not production ready.
- Read-only: never taps, automates, overlays or reads game memory.

## 22. Roadmap
Label Archer Towers and Walls and more Town Hall levels; grid positions in the labels to measure tile accuracy;
sourced upgrade data; calibrate trap and strategy estimates on real battle outcomes; a screen-reader audit.

## 23. Screenshots and demo
Renders of the original 3D room are in [art/renders](art/renders/final_overview_01.png). For a demo without a backend
model, choose "watch a recorded run" on the home page (labelled REPLAY; recorded before the seven-agent change).

![War room overview](art/renders/final_overview_01.png)

## Credits

- Public detection datasets (CC BY 4.0): Hugging Face `keremberke/clash-of-clans-object-detection`, and the Roboflow
  Universe "find-this-base" set. Credit to their authors; they are used only for detector training.
- Starting detector weights: Ultralytics YOLO11n (AGPL-3.0), github.com/ultralytics/assets.
- All 3D models are original and built procedurally in Blender for this project. No game assets are used.
- Player data comes from the official Supercell developer API (developer.clashofclans.com), under Supercell's Fan
  Content Policy.

This material is unofficial and is not endorsed by Supercell. For more information see Supercell's Fan Content Policy:
www.supercell.com/fan-content-policy.
