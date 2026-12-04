# Phase 1 — Repository audit against the master development prompt

Audited 2026-12-05 against "MASTER DEVELOPMENT PROMPT — PROOFSTRIKE (Autonomous Multi-Agent AI War Room)".
Every statement below was checked in the code or by running it; test counts are from this audit run.

## 1. What exists

| Layer | Implementation | State (tested on 2026-12-05) |
|---|---|---|
| Backend API | FastAPI `app/main.py`: `/api/health`, `/api/rules`, `/api/account`, `/api/runs` (upload), `/api/runs/{id}`, `/api/facts/{id}` + correction, `/api/ledger/verify`, receipts, baseline, human approval | runs on :8000; `tests_py/test_api.py` passes |
| Event system | `app/events.py`: one broadcaster, JSON-Schema-validated envelopes (`contracts/events.schema.json`, 19 event types), **ledger first, then screen**, SSE `/api/stream`, replay `/api/runs/{id}/events`, gap-free `seq` | `tests_py/test_events.py` passes |
| Proof Ledger | `core/ledger.py`: SQLite (facts, claims, verdicts, receipts, runs, events) + append-only SHA-256 hash chain `store/ledger.jsonl`; `verify_chain`; receipts | 276 lines on disk; verify ok |
| Agents | `agents/scout.py`, `tactician.py`, `critic.py`, `reviewer.py`, `verifier.py`, fixed-order `agents/loop.py` | 4 real runs recorded (3 finished, 1 error) |
| Claim system | `core/templates.py`: closed set of 7 typed claim templates, each recomputed in plain code; `core/gate.py` verdicts accepted / struck / disputed | 46 verdicts in the DB (28 disputed, 18 struck) |
| Rules | `rules/rules_pack.yaml` (every entry has source URL + date read), `rules/load_rules.py` | `test_rules_pack.py` passes |
| Vision | `vision/detect.py` (YOLO11n fine-tuned, `models/detector.pt`), `vision/grid.py` (44×44 iso grid fit, auto or two taps), `vision/video.py` (sharpest frame), `vision/redact.py` (blur names/chat), `vision/crosscheck.py` (LLM cross-check) | detector loads (`yolo@59612dc0c5e7`); eval in `eval/results/detector.json` |
| Simulation (backend) | `sim/pathcheck.py`: A* hero path vs defence rings, labelled approximate | `test_pathing.py` passes |
| LLM routing | `agents/llm.py`: Groq (tactician), Gemini (verifier), Ollama fallback, response cache | **no API keys present** (`/api/health` keys_present all false) |
| Evaluation | `eval/`: baseline chatbot, planted false claims, ablation, hallucination test, detector eval | results files present |
| Governance | `governance/requirements.json` (135 requirements), `tools/req_audit.py` → `TRACEABILITY.md`, `OPEN_ITEMS.md` | 77 verified, 30 implemented, 21 not started, 4 blocked |
| 3D assets | Blender-built originals: `art/glb/proofstrike_{environment,agents,battlefield,showcase}.glb`, build scripts in `blender/` | `tools/glb_check.mjs` evidence in governance |
| Frontend: War Room (Env. A) | `frontend/src/three/WarRoom.tsx` (R3F): room, five seated agent stations, island, orbit camera, fly-to-station camera for the agent the backend says is working, island dive into the game | cover page per the user's mockup; 43 frontend tests pass |
| Frontend: run page (≈ Env. C) | `#/run/<id>`: agent-by-agent tour, `AgentHolo` per-agent panels (Scout boxes, claims, objections, verdicts, ledger blocks), live reasoning feed, in-browser chain verify, approve/reject | driven only by backend events |
| Frontend: game (≈ Env. B) | `frontend/src/game/*` (`#/game`): 50×50 grid, build mode (ghost, move, rotate, upgrade, builders, hall limits), two opponents transcribed from the user's screenshots, rival AI base builder, battle engine (A*, air/ground, splash, hidden coils, traps, spells, heroes, siege), army / research, attack planner that simulates candidate armies | 17 rule tests in `sim.test.ts`; frontend only |
| Upload | `frontend/src/ui/Dock.tsx`: one screenshot **or** one video, type/size validation, Town Hall level, corner taps | one file per run |

## 2. Works vs visual-only vs missing (against the master prompt)

### Works end to end (input → processing → output → backend → test)
- Screenshot / video → redaction → YOLO detection → grid → facts → ledger → events → 3D room and run page.
- Typed claims → plain-code recompute → Critic objections (rule + A* path) → gate verdicts → receipt → hash chain → browser verify.
- Fact correction and human approval recorded in the ledger.
- Agent selection in the 3D room by world-space raycast on station node names (`agentOf` walks the hit object's parents to `PS_ST_<AGENT>_*`), so it works from any camera angle.
- Game rules (frontend): placement validation, construction, battle state transitions, loot, trophies — all deterministic and unit-tested.

### Visual-only (decorative, and labelled as such in code)
- `Ambient` particles and the `IslandHalo` hover ring in the War Room.
- The cover page `Showcase` island layout ("illustrative layout" note on screen).

### Present but NOT what the master prompt asks (must be disclosed, then fixed)
- **Game agent log is not the backend agents.** In `#/game` the lines tagged Scout / Tactician / Critic / Reviewer / Ledger come from the game's own deterministic planner (`planBase`, `planAttack` in `frontend/src/game/sim.ts`). They are real computations (the Critic line reports actual battle-engine simulations), but they are not the backend agent services and not on the event bus or the ledger. Prompt §2 requires one shared state and event system.
- **Clicking an agent on the cover shows a static role card**, not a live profile with observations, history and performance (§3.3). The camera does not move to the agent on the cover.
- **Video = one frame.** `vision/video.py` picks the sharpest frame; there is no frame-by-frame tracking (§7).
- **Manual knowledge base.** The DOCX manual (extracted on 2026-12-04) is a writing brief that lists the game's systems; it contains almost no numeric values. Rules values today come from `rules/rules_pack.yaml` (community wiki, sourced and dated). The game's catalog numbers are original Proofstrike values. A knowledge base with per-rule section references, and "unknown" where the manual is silent, does not exist yet (§6).

### Missing
| Prompt section | Missing piece |
|---|---|
| §3.3 | Agent focus on the cover (camera move, highlight, dim), full profile (identity, capabilities, live intelligence, communication, performance) from backend data |
| §3.5 | Multiple screenshots per session, upload progress, analysis history on the cover |
| §4 | ARCHITECT (base-building intelligence) and ASSAULT (offensive simulation) as backend agent services; structured agent-to-agent messages with challenge / revise beyond Critic → Tactician one revision |
| §5.1 | Simulation profile selection screen (local profile; non-sensitive player tag) |
| §5.2–5.3 | Server-side world state for player and opponent worlds; split-screen and combined overview; attack-path and agent observation overlays in the game |
| §6 | Manual → machine-readable knowledge base with section references and validation logic; agents reading game mechanics from it |
| §7 | Multi-frame object tracking with persistent IDs and explicit uncertainty |
| §8 | Stage 9–10: outcome evaluation stored and fed back into strategy ranking (the game shows predicted vs actual, but nothing is stored server-side or learned from) |
| §9 | Decision analysis for **user** actions (placement good / bad / alternatives / agent opinions / verdict / confidence), rationale stored before execution |
| §10 | Per-agent live workspace with messages sent / received, tool calls, processing time, errors (partly in `AgentHolo`) |
| §13 | App authentication, sessions, access control (today: single local user, no login); audit log exists as the ledger |

## 3. Constraints found during the audit
- **No LLM keys configured** (`TACTICIAN_API_KEY`, `VERIFIER_API_KEY`, `VISION_API_KEY` all absent). LLM-backed steps (Tactician, second verifier, vision cross-check, baseline) are blocked (BLK-003) unless keys are added or the local Ollama model is used.
- **Detector coverage** (BLK-002): trained on 125 public Town Hall 13 screenshots; Archer Towers and Walls are not labelled, so they cannot be detected yet.
- **GPU is shared** with a local model; the 3D scenes were tuned for this (no real-time shadows, dpr 1, instancing).
- **Asset policy**: original Blender models only; no Supercell assets, names or UI in generated content; every page carries "This material is unofficial and is not endorsed by Supercell."
- **Read-only towards the real game**: no automation, input injection, memory reading or login; the user's player tag may be used as a reference ID only.
