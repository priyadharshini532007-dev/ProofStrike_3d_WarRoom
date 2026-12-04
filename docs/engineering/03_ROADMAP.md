# Phased roadmap and progress tracker

Status words: **done** (implemented and tested), **partial**, **todo**, **blocked** (needs something from the user).
Requirement ids `REQ-MP-*` are in `governance/requirements.json`; `python tools/req_audit.py` regenerates
`governance/TRACEABILITY.md` so no requested feature drops out.

| Phase | Scope | Depends on | Status |
|---|---|---|---|
| 1 Audit + architecture | `01_AUDIT.md`, `02_ARCHITECTURE.md`, this roadmap, register entries | — | done |
| 2 War Room | agent focus (camera, highlight, dim), live profile from backend data, multi-file upload with progress and history | 1 | in progress: built and tested, a few browser checks left |
| 3 Simulation environments | profile selection, player / opponent world state on the server, split screen, overlays, actions as state transitions through the API | 2, 4 | partial (client-only game exists) |
| 4 Knowledge engine | manual → structured KB with section refs and `unknown`; rule engine validation used by agents and game | 1 | partial (Rules Pack exists; manual not structured) |
| 5 Computer vision | multiple screenshots, frame sampling, IoU tracker with persistent ids and uncertainty, spatial reconstruction | 1 | partial (single-frame detection) |
| 6 Agent services | ARCHITECT, ASSAULT services; agent messages contract; orchestrator state machine | 4, 5 | partial (5 current agents) |
| 7 Strategy engine | candidates, debate, verification, simulation, outcome storage, ranking updates | 6, Python sim port | todo |
| 8 Explainable decisions | user-action analysis (good / bad / alternatives / agent opinions / verdict / confidence), rationale stored before execution | 4, 7 | todo |
| 9 Live intelligence UI | per-agent workspaces, timeline, messages, tool calls, latency, errors | 6 | partial (run page) |
| 10 Integration | upload → agents → simulation → outcome, end to end, with tests | all | todo |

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
