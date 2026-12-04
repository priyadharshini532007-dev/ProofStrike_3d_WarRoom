# Phased roadmap and progress tracker

Status words: **done** (implemented and tested), **partial**, **todo**, **blocked** (needs something from the user).
Requirement ids `REQ-MP-*` are in `governance/requirements.json`; `python tools/req_audit.py` regenerates
`governance/TRACEABILITY.md` so no requested feature drops out.

| Phase | Scope | Depends on | Status |
|---|---|---|---|
| 1 Audit + architecture | `01_AUDIT.md`, `02_ARCHITECTURE.md`, this roadmap, register entries | — | done |
| 2 War Room | agent focus (camera, highlight, dim), live profile from backend data, multi-file upload with progress and history | 1 | done in code; browser-checked for GUARDIAN and MINER, the other three not clicked in a wide window |
| 3 Simulation environments | profile selection, player / opponent world state on the server, split screen, overlays, actions as state transitions through the API | 2, 4 | done (`#/worlds`) |
| 4 Knowledge engine | manual → structured KB with section refs and `unknown`; rule engine validation used by agents and game | 1 | done (14 topics sourced, 382 unknown) |
| 5 Computer vision | multiple screenshots, frame sampling, IoU tracker with persistent ids and uncertainty, spatial reconstruction | 1 | done in code; not yet run on a real recording; detector accuracy blocked on data |
| 6 Agent services | ARCHITECT, ASSAULT services; agent messages contract; orchestrator state machine | 4, 5 | done (ARCHITECT / ASSAULT as abilities of the five agents, per rename-only) |
| 7 Strategy engine | candidates, debate, verification, simulation, outcome storage, ranking updates | 6, Python sim port | done (shared engine via node; online estimator) |
| 8 Explainable decisions | user-action analysis (good / bad / alternatives / agent opinions / verdict / confidence), rationale stored before execution | 4, 7 | done (calibrated confidence needs 5 outcomes) |
| 9 Live intelligence UI | per-agent workspaces, timeline, messages, tool calls, latency, errors | 6 | done |
| 10 Integration | upload → agents → simulation → outcome, end to end, with tests | all | done for one live run (R-20261204-0009); LLM steps still on the local fallback |

## Blockers that need the user
- **LLM keys** (BLK-003): STRATEGOS / second verifier / baseline need `TACTICIAN_API_KEY` and `VERIFIER_API_KEY`
  in `.env`, or a local Ollama model. Without them those steps stop with a clear error; they are never faked.
- **Detector data** (BLK-002, BLK-005): own labelled screenshots for more Town Hall levels and for walls / archer towers.
- ~~Agent identities~~: decided 2026-12-05, rename only: ARCHER, GRAND WARDEN, GUARDIAN, SENTINEL, MINER
  (`02_ARCHITECTURE.md` §2).

## Progress log

### Phase 1 — 2026-12-05
- Implemented: repository audit, target architecture, dependency graph, this roadmap; master-prompt requirements
  added to the register as `REQ-MP-*`.
- Files: `docs/engineering/01_AUDIT.md`, `02_ARCHITECTURE.md`, `03_ROADMAP.md`, `governance/requirements.json`,
  regenerated `governance/TRACEABILITY.md`, `governance/OPEN_ITEMS.md`.
- Tests at audit time: backend 96 passed (`python -m pytest tests_py -q`), frontend 43 passed (`npx vitest run`).
- Also fixed: the game's log was titled "AGENT LOG"; it is now "GAME PLANNER LOG" with a note that it is the
  browser game's own planner, not the backend agents (REQ-MP-022).

### Phase 2 — 2026-12-05 (in progress)
- Implemented:
  - Agent focus on the cover: clicking a station flies the camera to it, keeps it lit in its colour, dims the
    other stations and the room (`frontend/src/three/WarRoom.tsx` `spotlight`, `frontend/src/App.tsx`).
  - Live agent profile (`GET /api/agents`, `GET /api/agents/{key}` in `app/agent_stats.py`; panel
    `frontend/src/ui/AgentProfile.tsx`): identity, capabilities, live intelligence, communication, performance.
    Every number is computed from recorded live runs at request time; missing data shows "not measured yet".
  - Upload dock (`frontend/src/ui/Dock.tsx`, `frontend/src/api.ts`): up to 10 screenshots and videos at once,
    per-file validation, real upload progress (XHR), files sent one after another, per-file status from
    `GET /api/runs/{id}`, retry of a failed file with corner taps, analysis history from `GET /api/runs`.
- Tests: backend 98 passed; frontend 45 passed (new `frontend/src/ui/dock.test.ts`); `npm run build` passes.
- Checked in the browser: Critic station click -> camera, highlight, profile with live numbers; two screenshots
  and a GIF -> GIF rejected, two runs in sequence (both stopped with the backend's NeedTwoTap), retry with taps
  -> run R-20261204-0007 finished; history listed the runs.
- Not yet checked: the other four agents and other camera angles; a video inside a batch; a wide (desktop) window.
- Limitation: corner taps can be given only when one screenshot is queued.
- Agent names (REQ-MP-006): display names changed to ARCHER (scout), GRAND WARDEN (tactician), GUARDIAN (critic),
  SENTINEL (reviewer, was Chief Reviewer), MINER (ledger); keys, events and recorded runs unchanged.

### Phases 3-10 — 2026-12-05
- Implemented:
  - Shared game engine: `frontend/src/game/sim.ts` bundled to `sim/engine.mjs` (`npm run build:engine`), called by
    `sim/engine.py`; same answers in browser and backend (`contracts/engine_vectors.json`).
  - Knowledge base from the manual: `tools/build_kb.py` → `kb/manual_index.json` (34 chapters, 396 topics),
    `kb/knowledge.py`, `GET /api/kb`, `GET /api/kb/lookup`; page `#/kb`.
  - 10-stage decision pipeline in `agents/loop.py` with `pipeline.stage`, `agent.message`, `agent.tool` and strategy
    events (contract + ledger kinds); strategy engine `agents/strategy.py` with an online estimator learning from
    outcomes (`POST /api/runs/{id}/outcome`, `GET /api/strategy/model`, `GET /api/runs/{id}/explain`).
  - Video tracking: `vision/track.py` (persistent ids, camera-pan compensation, visible / inferred / uncertain /
    unidentified), sampled frames from `vision/video.py`.
  - Local profiles and signed sessions (`app/profiles.py`), server-side worlds with explained actions and attacks;
    page `#/worlds` (split screen, overlays, build palette with explanation before placement, attack report).
  - Run page decision-pipeline panel (`frontend/src/ui/PipelinePanel.tsx`); agent Workspace tab with tool latency,
    messages and stages (`app/agent_stats.py`, `frontend/src/ui/AgentProfile.tsx`).
- Tests: backend 115 passed; frontend 47 passed; `npm run build` passes.
- Checked live: run R-20261204-0009 (sample screenshot + corner taps) completed all 10 stages; worlds page: profile,
  starter + planned worlds, Cannon explained then placed (rationale ledgered first), attack simulated; KB lookup; MINER
  station click opened its profile with the Workspace tab.
- Not yet checked: ARCHER / GRAND WARDEN / SENTINEL station clicks in a wide window; tracking on a real recording.
- Limits: LLM claims stay disputed without an independent verifier (BLK-003); detector accuracy needs labelled data.

### Quality pass — 2026-12-05 (code quality, security, efficiency, testing, accessibility)
- Accessibility: keyboard use everywhere (focus styles, dialogs with focus trap and Escape, ARIA tabs, keyboard map
  cursor with a text building list, agent buttons on the cover), live regions, reduced-motion support;
  `eslint-plugin-jsx-a11y` clean (`frontend/src/ui/a11y.tsx`).
- Code quality: ESLint (TypeScript, React hooks, a11y) and ruff configured and clean; CI workflow
  `.github/workflows/ci.yml` (lint, type-check, tests with coverage, build, npm audit, read-only scan).
- Efficiency: persistent game-engine process (`sim/engine.py`): ~370 ms -> ~2 ms per call; entry chunk 607 kB -> 100 kB,
  three.js (1 MB) loaded only with the 3D room or the game; the 3D room is not mounted on `#/worlds` / `#/kb`.
- Security: `app/security.py` (headers, rate limits, bounded uploads, magic-byte image check), strict CORS, `Secure`
  cookie behind HTTPS, form validation (422 not 500), pinned `requirements.txt`, `SECURITY.md`.
- Tests: backend 167 passed, 98.3 % line coverage; frontend 121 passed, 98.7 % line coverage (97.6 % statements),
  with DOM tests for every page and panel (jsdom + Testing Library) and edge-case tests for the engine bridge, event
  bus, game store and battle engine. Both suites fail below 98 % (`.coveragerc`, `frontend/vite.config.ts`); the
  exclusions are the two WebGL scenes, two bootstrap shims and two offline training scripts, each named in those files.
  Testing found and fixed two bugs: `/api/account/typed` and the upload's typed-account branch answered 500 instead
  of 422 on bad input. `npm run build` passes; `npm audit`: 0 vulnerabilities.
- Not yet: browser end-to-end tests (Playwright needs a browser download), Lighthouse/axe audit in a browser, a
  browser re-check of the worlds page after the keyboard-map change.
