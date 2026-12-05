# Implementation status (2026-12-05)

| Feature | Status | Evidence / gap |
|---|---|---|
| Seven agents with execution, events, UI, tests | IMPLEMENTED | `tests_py/test_seven_agents.py`; live run R-20261205-0005 |
| Bounded revision loops | IMPLEMENTED | one claim revision, one plan revision |
| ARCHER detection | PARTIALLY IMPLEMENTED | mAP50 0.387; no Archer Towers or Walls |
| Automatic grid fit | PARTIALLY IMPLEMENTED | failed on 3 of 3 real test screenshots; two-tap fallback works |
| MINER trap zones | PARTIALLY IMPLEMENTED | heuristic, uncalibrated, no historical trap data |
| GRAND WARDEN army, funnel, spells, objectives, trade-off | IMPLEMENTED | in the Proofstrike game model, not the real game's stats |
| CLOCKTOWER timeline and replanning | IMPLEMENTED | planned order from the game model |
| HEADHUNTER risks | IMPLEMENTED | thresholds are chosen, not fitted |
| GUARDIAN four verdict states, evidence checks | IMPLEMENTED | `core/gate.py` |
| SCRIBE ledger and receipts | IMPLEMENTED | `tests_py/test_ledger.py` |
| Language-model claims and second-provider vote | BLOCKED BY EXTERNAL CONFIGURATION | needs `TACTICIAN_API_KEY` and `VERIFIER_API_KEY` or two local models |
| Model client: timeout, retry, backoff, validation, cache, fallback, usage counts | IMPLEMENTED | `tests_py/test_llm.py`; tested against mocked HTTP |
| Cost in money | NOT IMPLEMENTED | no price table |
| Retrieval | PARTIALLY IMPLEMENTED | lookup in a sourced Rules Pack; no vector retrieval |
| Build Mode scheduling, prerequisites, deadlines, caps, infeasibility | IMPLEMENTED | `tests_py/test_village_callouts.py` |
| OR-Tools CP-SAT | NOT IMPLEMENTED | not installed; deterministic search instead |
| Sourced Town Hall prerequisites, costs and durations | NOT IMPLEMENTED | the player types them; none are invented |
| Timer OCR | NOT IMPLEMENTED | timers are typed |
| 3D war room, seven stations, 2D fallback | IMPLEMENTED | MINER and CLOCKTOWER stations are procedural shapes, not Blender models |
| Authentication | NOT IMPLEMENTED | local profiles only |
| Per-profile read isolation | PARTIALLY IMPLEMENTED | worlds are isolated; runs and ledger are readable; writes are owner-checked |
| WebSocket authorisation | not applicable | the app streams with Server-Sent Events; the stream is a read and unauthenticated |
| Docker image | BLOCKED BY EXTERNAL CONFIGURATION | Docker not installed here; CI job added, result unseen |
| Official player / clan data | BLOCKED BY EXTERNAL CONFIGURATION | needs `COC_API_TOKEN` |
