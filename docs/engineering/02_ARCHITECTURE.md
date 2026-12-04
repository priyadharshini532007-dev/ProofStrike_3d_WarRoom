# Target system architecture

The master prompt's layers, mapped onto what already runs. The rule throughout is unchanged from the existing
system: **deterministic code owns game rules, numbers and validation; LLMs only interpret, plan and explain, and
everything they say is recomputed or verified before it reaches the screen.**

## 1. Layers

```
┌──────────────────────────── Frontend (React 19 + R3F, Vite) ────────────────────────────┐
│ Env A  War Room (cover)     Env B  Simulation (#/game)      Env C  Intelligence (#/run)  │
│   agent stations, profiles     player / opponent worlds        per-agent workspaces       │
│   upload + history             build / attack, overlays         timeline, decisions       │
│                     shared client store  ←  event bus (SSE, gap repair)                   │
└──────────────────────────────────────────────┬───────────────────────────────────────────┘
                                               │ REST /api/*  +  SSE /api/stream
┌──────────────────────────── Backend (FastAPI, Python 3.13) ─────────────────────────────┐
│ Orchestrator (agents/loop.py → state machine)   Event bus (app/events.py, schema-checked) │
│  ├─ SENTINEL   perception: redact → detect → track → grid → facts                        │
│  ├─ STRATEGOS  strategy: candidate plans as typed claims, ranked                           │
│  ├─ ARCHITECT  base design: placement search + coverage evaluation (new)                   │
│  ├─ ASSAULT    offence: deployment plans run in the simulation engine (new)                │
│  └─ ORACLE     verification: rule recompute, path trace, second model, verdicts            │
│ Rule engine  (rules/ + knowledge base from the manual, sourced, "unknown" when silent)     │
│ Simulation engine (sim/: path check today; battle engine ported from the game, new)        │
│ Proof Ledger (core/ledger.py: SQLite + SHA-256 hash chain; receipts; audit log)           │
│ LLM router (agents/llm.py: Groq / Gemini / local Ollama, cached, never computes rules)     │
└───────────────────────────────────────────────────────────────────────────────────────────┘
```

## 2. The five agents: current code and the prompt's identities

The prompt proposes SENTINEL, STRATEGOS, ARCHITECT, ASSAULT, ORACLE. The running system has Scout, Battle
Tactician, Critic, Chief Reviewer, Proof Ledger, each with its own 3D station, colour, event key and tests.

| Prompt identity | Today's closest code | Gap |
|---|---|---|
| SENTINEL (perception) | Scout: `agents/scout.py`, `vision/*` | multi-frame tracking, multiple screenshots |
| STRATEGOS (strategy) | Battle Tactician: `agents/tactician.py` (LLM, typed claims) | ranking of alternative plans; needs an LLM key |
| ARCHITECT (base design) | none in the backend; the game's `planBase` (frontend) | new backend service + rule engine for placement |
| ASSAULT (offence) | Critic's A* path traces; the game's `planAttack` (frontend) | new backend service + battle engine in `sim/` |
| ORACLE (verification) | Chief Reviewer + Critic: `core/gate.py`, `agents/reviewer.py`, `agents/verifier.py`, `agents/critic.py` | prediction-vs-outcome comparison stored per run |
| (no slot) | Proof Ledger station | in the prompt the ledger is infrastructure, not an agent |

**Decision (project owner, 2026-12-05): rename only.** The five agents keep their code and internal keys; only the
names shown on screen change:

| Key (events, ledger, 3D nodes) | Shown as | Does |
|---|---|---|
| `scout` | ARCHER | detection, grid fit, range rings |
| `tactician` | GRAND WARDEN | strategy claims |
| `critic` | GUARDIAN | rule checks and route / risk traces |
| `reviewer` | SENTINEL | recompute, second-model vote, verdicts |
| `ledger` | MINER | keeps the Proof Ledger (hash chain, receipts) |

The prompt's ARCHITECT and ASSAULT capabilities, if built, are added to these five rather than as new agents. Names
live in one place per side: `frontend/src/ui/roles.ts` + `frontend/src/state/narrate.ts`, and `app/agent_stats.py`.
LLM prompts keep the neutral role words. ARCHER, MINER and GRAND WARDEN are also unit names in the game this tool
analyses; the unofficial / not-endorsed disclaimer stays on every page.

## 3. Shared state and event flow

- **One source of truth per kind of data**: facts, claims, verdicts, plans, decisions and outcomes live in the
  ledger database; the browser only mirrors them through events.
- **Event contract**: every message an agent sends is an event validated against `contracts/events.schema.json`
  before it leaves the process, written to the ledger first, then pushed over SSE. New agent-to-agent messages
  (`agent.message` with `from`, `to`, `kind` = observation / proposal / challenge / revision / approval) extend this
  contract instead of adding a second channel.
- **Simulation state**: game rules move from `frontend/src/game/sim.ts` to a shared rule definition. Plan: keep the
  TypeScript engine as the interactive client engine and add a Python port in `sim/` that is checked against the
  same test vectors (as `core/canonical.py` and `frontend/src/ledger/verifyChain.ts` already share vectors), so
  agent decisions computed on the server and actions replayed in the browser give identical results.

## 4. Decision pipeline (prompt §8) mapped to modules

| Stage | Module | Output (recorded in the ledger) |
|---|---|---|
| 1 Perception | `vision/detect.py`, `vision/video.py` (+ tracking) | detections with class, box, confidence, track id, frame |
| 2 State reconstruction | `vision/grid.py`, `agents/scout.py` | facts on the tile grid, status accepted / confirm / unknown |
| 3 Knowledge retrieval | `rules/` + knowledge base | rule ids with source reference, or `unknown` |
| 4 Agent analysis | orchestrator assigns tasks | `agent.started` / `agent.progress` |
| 5 Strategy generation | STRATEGOS, ARCHITECT, ASSAULT | candidate plans (typed claims), each with predicted outcome |
| 6 Debate | challenge / revise messages | `agent.message`, `critic.objection` |
| 7 Verification | ORACLE: recompute + second model | `gate.verdict`, `plan.reviewed` |
| 8 Simulation | `sim/` battle engine | `sim.result` (new) |
| 9 Outcome evaluation | ORACLE | predicted vs actual, stored |
| 10 Improvement | strategy statistics per base archetype | ranking weights read at stage 5 |

**Rationale before execution:** a plan's reasons are written to the ledger (hash-chained) before the simulation
runs, so an explanation shown afterwards can be checked against what was recorded beforehand (prompt §9).

## 5. Technology decisions

| Prompt suggestion | Decision | Reason |
|---|---|---|
| React, TS, Vite, Zustand, R3F, Drei, GLB | keep (in use) | working stack |
| Tailwind + shadcn/ui | not adopted | the cover and HUD have a hand-built style the user approved; adding a second styling system brings no new capability |
| WebSockets | keep SSE | traffic is server → browser; SSE already has gap repair and replay; actions go over REST |
| PostgreSQL, Redis, Docker | not now | single-user local app; SQLite + the hash-chained ledger cover storage and audit. Revisit for multi-user |
| PyTorch + YOLO, OpenCV | keep (in use) | detector trained and evaluated |
| Object tracking | add a lightweight IoU + class tracker first (ByteTrack-style), no new dependency | persistent ids with explicit "uncertain" when the match is ambiguous |
| Vector database | not needed | the knowledge base is small and structured; exact lookup by rule id |
| Physics engine | not needed | movement and combat are deterministic grid rules |
| Authentication | local profile + signed session cookie for the app's own API | no Supercell credentials ever |

## 6. Dependency graph

```mermaid
graph TD
  KB[Knowledge base from manual + Rules Pack] --> RE[Rule engine]
  RE --> SIM[Simulation engine (Python port of battle rules)]
  CV[Perception: detection + tracking] --> ST[State reconstruction]
  ST --> SEN[SENTINEL]
  RE --> STR[STRATEGOS]
  SEN --> STR
  SIM --> ARC[ARCHITECT]
  SIM --> ASL[ASSAULT]
  STR --> ORC[ORACLE]
  ARC --> ORC
  ASL --> ORC
  RE --> ORC
  ORC --> LED[Proof Ledger]
  BUS[Event bus + contract] --> UIA[Env A: War Room]
  BUS --> UIB[Env B: Simulation]
  BUS --> UIC[Env C: Intelligence centre]
  LED --> BUS
  SEN --> BUS
  STR --> BUS
  ARC --> BUS
  ASL --> BUS
  ORC --> BUS
  ORC --> XAI[Decision explanation]
  XAI --> UIB
  XAI --> UIC
  AUTH[App profile + session] --> UIB
```

Critical path: knowledge base → rule engine → simulation engine (Python) → ARCHITECT / ASSAULT → decision
explanation. Perception tracking and the UI work can proceed in parallel with it.
