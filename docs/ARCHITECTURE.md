# Architecture: Seven Specialists. One Verified Strategy.

Deterministic code owns game rules, numbers and validation. A language model, when configured, only proposes typed
claims and votes on them; every conclusion is recomputed before it reaches the screen as verified.

## System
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

## The seven agents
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

## Attack Mode sequence
```mermaid
sequenceDiagram
  participant P as Player
  participant A as ARCHER
  participant M as MINER
  participant W as GRAND WARDEN
  participant C as CLOCKTOWER
  participant H as HEADHUNTER
  participant G as GUARDIAN
  participant S as SCRIBE
  P->>A: screenshot (names and chat blurred first)
  A->>M: base facts with confidence
  M->>W: inferred trap zones
  W->>C: attack candidate with funnel
  C->>H: timeline
  H-->>W: objections and plan risks
  Note over W,H: one bounded revision, kept only if it has strictly fewer high risks
  H->>G: claims, candidate, risks
  G->>G: recompute claims, check limits, timeline, support
  G->>S: verdicts and decision
  S-->>P: receipt and verifiable chain
```

## Verdicts
`VERIFIED`, `REJECTED`, `NEEDS_REVIEW`, `INSUFFICIENT_EVIDENCE` (`core/gate.py: status_of`). Evidence that is missing
strikes a claim; stale (account facts older than 7 days, or another screenshot) or contradictory (overlapping buildings
of different classes) evidence downgrades it. `confidence` is the weakest detector confidence the verdict rests on.

## Build Mode
`agents/economy.py`: typed or official-API timers, builders, Laboratory, war windows, prerequisites, deadlines, storage
caps. The schedule is solved with OR-Tools CP-SAT (`agents/build_solver.py`): one optional interval per upgrade and
builder, no overlap per builder, prerequisites, heroes home for war days, and lexicographic objectives (missed
deadlines, then priority-weighted finish times, then the last finish), with a fixed seed and one worker so the same
village always gets the same plan. CP-SAT replaces the greedy plan only when it is strictly better; without OR-Tools,
up to 6 upgrades every valid order is tried and longer queues use priority order with gap filling. GUARDIAN re-checks
the hard rules on whatever plan is chosen.

## What the hash chain proves
That the record was not changed after it was written. Not that the facts were true or the recorder honest.

Earlier design notes: `docs/engineering/`.
