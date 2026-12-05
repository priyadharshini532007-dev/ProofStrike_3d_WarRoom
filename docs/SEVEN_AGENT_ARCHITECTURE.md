# ProofStrike 3D War Room — Seven-Agent Architecture

## 1. Document Control

| Field | Value |
|---|---|
| Title | Seven-Agent Architecture |
| Project | ProofStrike 3D War Room |
| Version | 1.0 |
| Date | 2026-12-05 |
| Status | Source-verified assessment of the working tree |
| Scope | The seven canonical specialist roles, the operational attack pipeline (`agents/loop.py`), agent communication, evidence and claim verification, uncertainty, failure handling, evaluation |
| Audience | Software engineers, AI researchers, security reviewers, hackathon judges, technical architects |
| Source reviewed | Local repository at branch `main`, HEAD `83a39d9`, **plus uncommitted working-tree changes** (see §1.1) |
| Companion document | [`SECURITY_ARCHITECTURE.md`](SECURITY_ARCHITECTURE.md) |

### 1.1 Accuracy and evidence policy

* Every implementation claim names a repository-relative file and symbol. Line numbers are not given because the files are under active, uncommitted change.
* Status labels are used exactly as follows:
  * **IMPLEMENTED** — present in source and connected to the running pipeline.
  * **PARTIALLY IMPLEMENTED** — some of the canonical responsibility exists; named parts are missing.
  * **DESIGNED / PLANNED** — described but not operational.
  * **TESTED** — a test or evaluation artefact exercises it (named).
  * **UNVERIFIED** — the repository does not give enough evidence.
* **Working tree versus commit.** At the committed HEAD (`83a39d9`), `agents/loop.py` defines `AGENT_KEYS = ("scout", "tactician", "critic", "reviewer", "ledger")` — five operational keys. In the working tree reviewed for this document, `agents/loop.py` is modified and defines `AGENT_KEYS = ("scout", "tactician", "critic", "reviewer", "ledger", "trapper", "timing")`, importing two **untracked** files, `agents/trapper.py` and `agents/timing.py`. `contracts/events.schema.json` (`$defs.agent_key`) and `app/agent_stats.py` (`AGENT_KEYS`) carry the same seven keys. This document describes the working tree. If the uncommitted changes are discarded, MINER and CLOCKTOWER revert to **DESIGNED / PLANNED** and every statement about `trapper` / `timing` below no longer holds.
* Test results: test names are cited as evidence that a behaviour is exercised. The test suite was **not** re-run to completion while this document was written (a run was started and then stopped). The latest recorded result is `governance/evidence/backend/pytest.txt` ("93 passed (2 reruns)…"), committed 2026-12-04, which predates the working-tree changes and therefore does not cover `tests_py/test_seven_agents.py` (untracked).

---

## 2. Executive Summary

**What ProofStrike is.** A local, read-only decision-support tool for a base-attack strategy game. A player uploads a screenshot (or video) of an enemy base; the system detects buildings, places them on a 44×44 tile grid, proposes and critiques attack plans, simulates the chosen plan in ProofStrike's own game model (original units and stats, `sim/engine.mjs`), and records every step in a SHA-256 hash-chained ledger. It does not control the game client, send input to it, or ask for game credentials (`app/main.py` `LIMITS`; `tools/forbidden_scan.py`).

**Why multiple agents.** Perception, threat estimation, planning, timing, criticism, rule verification and record-keeping fail in different ways and need different kinds of checks. Separating them lets each output be validated at a hand-off, lets a critic object without being the author of the plan, and lets a deterministic gate overrule a language model.

**Why seven roles.** The product defines seven fixed specialists:

| # | Canonical role | Operational key (working tree) |
|---|---|---|
| 1 | ARCHER — SCOUT | `scout` |
| 2 | MINER — TRAP PREDICTION | `trapper` |
| 3 | GRAND WARDEN — STRATEGY | `tactician` |
| 4 | CLOCKTOWER — TIMING | `timing` |
| 5 | HEADHUNTER — CRITIC | `critic` |
| 6 | GUARDIAN — RULES | `reviewer` (+ `core/gate.py`, `_guard()` in `agents/loop.py`) |
| 7 | SCRIBE — LEDGER | `ledger` (+ `core/ledger.py`, `core/receipt.py`) |

The mapping is the repository's own: `app/strategy_api.py` `NAMES` maps `scout→ARCHER`, `trapper→MINER`, `tactician→GRAND WARDEN`, `timing→CLOCKTOWER`, `critic→HEADHUNTER`, `reviewer→GUARDIAN`, `ledger→SCRIBE`.

**How evidence, critique, verification and audit fit together.** Agents may only assert things as *typed claims* from a closed template set (`core/schemas.py` `CLAIM_TEMPLATES`) that cite numbered facts. The HEADHUNTER objects only with machine-checkable evidence (rule recompute or path trace). The GUARDIAN's code gate (`core/gate.py` `Gate`) recomputes each claim from the cited facts; a model vote can hold a claim back but can never rescue one the code rejected. Every event is written to the ledger *before* it is shown (`app/events.py` `EventBus.emit`).

**Target versus implementation — the essential caveat.** In the working tree, all seven keys exist, emit `agent.started` / `agent.done` events and are exercised end-to-end by `tests_py/test_seven_agents.py::test_all_seven_agents_run_end_to_end`. However, they are **not seven independent agents in the distributed-systems sense**. They are functions called in a fixed order on one thread by `run_pipeline()` in one Python process. Only GRAND WARDEN's claim generation (`agents/tactician.py`) and parts of GUARDIAN (`agents/verifier.py` vote, `agents/reviewer.py` wording) call a language model; ARCHER uses a detector; MINER, CLOCKTOWER, HEADHUNTER and SCRIBE are deterministic code. The architecture is best described as **a fixed-order, single-process pipeline of seven named specialist stages**, two of which (MINER, CLOCKTOWER) exist only as uncommitted work.

---

## 3. Architectural Philosophy

| Principle | Meaning in ProofStrike | Where it is realised |
|---|---|---|
| Specialist separation of concerns | Each role owns one transformation and has its own event types | `agents/*.py`; event types in `contracts/events.schema.json` |
| Evidence-grounded reasoning | Statements are typed claims citing fact IDs (`F-`, `B-`, `R-`) | `core/schemas.py` `Claim`, `Fact`; `agents/tactician.py` `parse_claims()` |
| Independent criticism | The critic objects only with checkable evidence; opinions never force a revision | `agents/critic.py` `objections_for()`; `agents/loop.py` (`evidence = [o for o in objections if o["kind"] in ("rule_check", "path_trace")]`) |
| Deterministic verification where possible | Code recomputes claims; votes cannot override code | `core/gate.py` `Gate.check()`, `Gate.decide()` |
| Explicit uncertainty | Statuses `confirm`, `unknown`, `disputed`, `inferred`; four public verdict states | `agents/scout.py` `status_for()`; `core/gate.py` `status_of()`; `agents/trapper.py` (`"status": "inferred"`) |
| Traceable communication | `agent.message`, `agent.tool`, `pipeline.stage` events, each ledgered | `agents/loop.py` `Trace` |
| Human-supervised decision support | Player taps confirm uncertain detections, corrections re-judge claims, the final call is a human approval | `app/corrections.py`; `POST /api/runs/{id}/approval` in `app/main.py` |
| Auditable outcomes | Ledger-first event emission, hash chain, receipts, browser re-verification | `app/events.py`; `core/ledger.py`; `core/receipt.py`; `frontend/src/ledger/verifyChain.ts` |
| Safe failure | A failed step is reported (`failed_safely`, `skipped`, `failed`, `run.error`) rather than filled in | `agents/loop.py` `_tactician()`, stage handlers, top-level `except` |

**Probabilistic versus deterministic.** Three kinds of output must not be confused:

* *Probabilistic model output*: detector confidences (`Detection.conf`), LLM-generated claims, LLM verifier votes, LLM-reworded verdict sentences.
* *Deterministic heuristic output*: MINER's zone score, HEADHUNTER's strategy risks, the funnel transformation, the strategy estimator's prediction. These are reproducible but are not measurements of the real game.
* *Deterministic checks*: claim recomputation (`core/templates.py` `recompute()`), army-space verification (`agents/strategy.py` `verify()`), timeline ordering (`agents/timing.py` `check()`), hash-chain verification (`core/ledger.py` `verify_chain()`).

Only the third kind can *reject* something on its own; the first kind can at most *hold* something (`disputed`).

---

## 4. Canonical Seven-Agent Architecture

Each subsection uses the same 17-point structure. "Current status" refers to the working tree.

### 4.1 Agent 1 — ARCHER: SCOUT

1. **Official identity:** ARCHER — SCOUT. Operational key `scout`.
2. **Canonical role:** perception — turn an enemy-base image into placed, typed facts.
3. **Mission:** produce a faithful, provenance-linked base map and mark what it is unsure of.
4. **Responsibilities (as implemented):** confidence thresholds; optional VLM cross-check; grid fit; fact creation; per-class count check against the Rules Pack; defence range rings; threat-count claims.
5. **Inputs:** redacted image bytes, detector output `[{cls, conf, box_px}]`, detector name, Rules Pack, enemy Town Hall level, optional two corner taps, optional cross-check callable (`agents/scout.py` `run_scout()`).
6. **Processing logic** (`agents/scout.py` `run_scout()`):
   1. `status_for()`: `conf ≥ ACCEPT (0.75)` → `accepted`; `CONFIRM (0.40) ≤ conf < 0.75` → `confirm`; `conf < 0.40` → not placed, counted in `hidden_count`; class `unknown` → `unknown`.
   2. Cross-check (if supplied): a disagreeing VLM can only move `accepted → confirm`, never upgrade.
   3. Grid fit via `vision/grid.py` (`G.auto_fit()` or `G.two_tap()`); a fit score below `G.FIT_MIN` without taps raises `NeedTwoTap`.
   4. One `B-` `Fact` per placed detection; `source = "detector:<model>@image:<sha256[:12]>"`.
   5. Count check (`COUNT_CHECKED` classes) against `rules.max_count()`; a shortfall sets `needs_second_screenshot`.
   6. Range rings (`G.range_rings()`).
   7. One `count` claim per class in `THREATS` with accepted detections.
7. **Outputs:** `ScoutResult` (image hash, facts, hidden count, grid fit, count warnings, claims).
8. **Evidence consumed:** image bytes; detector output; Rules Pack footprints and max counts.
9. **Evidence produced:** ledger lines of kind `fact`, `image`, `ranges`, `claim`; events `scout.detection_done`, `grid.ranges_ready`, `tactician.claim` (agent `scout`), `scout.tracks` (video).
10. **Dependencies:** `vision/grid.py`, `core/schemas.py`, `core/ids.py`, Rules Pack (`rules/load_rules.py`), detector (`vision/detect.py`) invoked by `app/main.py`.
11. **Interactions:** facts feed MINER, GRAND WARDEN (`facts_brief()`), GUARDIAN's gate; image hash ties every `B-` fact to one screenshot (checked by `Gate._stale()`).
12. **Failure conditions:** detector unavailable (`503` in `app/main.py`); grid fit too low (`NeedTwoTap` → `run.error`); unreadable image (`422` from `vision/redact.py` `decode()`).
13. **Safety constraints:** cross-check can only downgrade; detections below 0.40 are never placed; redaction runs before detection (`app/main.py` `start_run()`).
14. **Confidence and uncertainty:** thresholds are fixed constants, **not calibrated** against a held-out set. `core/gate.py` `confidence_of()` reports the weakest detector confidence among a verdict's cited facts.
15. **Current status:** **IMPLEMENTED, TESTED** (`tests_py/test_scout.py`, `tests_py/test_grid.py`). The VLM cross-check (`vision/crosscheck.py`) is **PARTIALLY IMPLEMENTED**: `run_pipeline()` accepts `crosscheck=`, but `app/main.py` does not pass one, so through the HTTP API the cross-check never runs (`note = "cross-check not configured"`).
16. **Source references:** `agents/scout.py` — `run_scout()`, `status_for()`, `ACCEPT`, `CONFIRM`, `THREATS`; `vision/grid.py`; `vision/redact.py` — `redact()`; `vision/video.py` — `best_frame()`; `vision/track.py`; `app/corrections.py` — `correct()`.
17. **Future integration:** wire the cross-check into `app/main.py`; calibrate thresholds against labelled data; add classes the detector currently cannot see (see §12).

**Detector limitations (from `eval/results/detector.json`).** 13 images, IoU 0.5, `conf_min` 0.4; recall 0.305 over all 515 ground-truth objects (reported as `per_scenery.unknown`); `air_defense` recall 0.038; `air_sweeper`, `clan_castle`, `eagle_artillery` recall 0.0; the note states the dataset is Town Hall 13 only and `archer_tower` and `wall` are not labelled. Building recognition is therefore far from complete, which is why the `confirm` queue and one-tap corrections (`app/corrections.py` kinds `confirm`, `change_class`, `move`, `add_missing`) matter.

### 4.2 Agent 2 — MINER: TRAP PREDICTION

1. **Official identity:** MINER — TRAP PREDICTION. Operational key `trapper`.
2. **Canonical role:** estimate where unseen traps might be.
3. **Mission:** rank empty pockets of the base by how trap-like their surroundings are, without ever presenting them as observed.
4. **Responsibilities (as implemented):** geometric scoring of empty tiles; spacing and cap on reported zones; evidence (fact IDs) and reasons per zone.
5. **Inputs:** the run's facts (`agents/trapper.py` `predict(facts)`); only `B-` facts with a tile and status ≠ `unknown` are used (`_base()`).
6. **Processing logic:** for each empty tile inside the base's bounding box, `enclosure` = share of 8 directions hitting a building within `REACH = 4` tiles (tiles with `enclosure < MIN_ENCLOSURE = 0.5` are skipped); `score = 0.45·enclosure + 0.30·core_pull + 0.25·guard_pull`; zones are taken best-first with minimum spacing `SPACING = 5`, at most `MAX_ZONES = 6`; level `high` (≥ 0.7), `medium` (≥ 0.55), else `low`. Fewer than `MIN_BUILDINGS = 4` placed buildings → no zones, `evidence_level = "insufficient"`.
7. **Outputs:** `{zones, evidence_level, method, note}`; each zone `{id "Z-nn", tile, score, level, status: "inferred", evidence, reasons}`.
8. **Evidence consumed:** placed `B-` facts only.
9. **Evidence produced:** event `trap.zones`; ledger line kind `strategy` with body `{"traps": …}`; an `agent.message` to `tactician` stating "none of them is observed".
10. **Dependencies:** `vision/grid.py` (`G.TILES`).
11. **Interactions:** zones are consumed by HEADHUNTER (`agents/critic.py` `critique_strategy()` → `trap_overlap` risk) and by the callout script (`app/strategy_api.py` `callouts()` → "Possible trap near tile … (inferred, not seen)"). GRAND WARDEN does not read them directly; the "supply to GRAND WARDEN" link in the canonical design is realised only as a ledgered message.
12. **Failure conditions:** too few buildings → empty result (not an error).
13. **Safety constraints:** every zone carries `status: "inferred"`; `NOTE` states the score "is not a probability, and no historical trap data was used". Zones are **not** `Claim` objects, so they never pass the claim gate and can never become `accepted`.
14. **Confidence and uncertainty:** the score is an ordinal ranking, explicitly not a probability; there is no calibration because there is no labelled trap data.
15. **Current status:** **IMPLEMENTED (working tree, untracked file), TESTED** (`tests_py/test_seven_agents.py::test_trap_zones_are_inferred_ranked_and_evidenced`, `::test_trap_zones_need_evidence`). The fact-status values `guessed` and `revealed` in `core/schemas.py` `FactStatus` are reserved for trap facts but nothing in the pipeline produces them (**DESIGNED / PLANNED**).
16. **Source references:** `agents/trapper.py` — `predict()`, `METHOD`, `NOTE`, constants; `agents/loop.py` (MINER block between stages 3 and 4).
17. **Future integration:** a labelled trap dataset (e.g. from replays) to replace the hand-weighted score; calibrated probabilities; a zone→claim bridge using the existing `hidden_risk` template so zones can be shown as `disputed` claims.

### 4.3 Agent 3 — GRAND WARDEN: STRATEGY

1. **Official identity:** GRAND WARDEN — STRATEGY. Operational key `tactician`.
2. **Canonical role:** produce attack strategies.
3. **Mission:** propose cited, typed claims and ranked attack candidates, and revise when evidence-backed objections arrive.
4. **Responsibilities (as implemented):** two distinct mechanisms share this key:
   * **LLM claims** (`agents/tactician.py` `propose()`): typed claims in the templates `count`, `level`, `entry_exposure`, `path_crosses`, `rule_allows`, `hidden_risk`, `opinion`.
   * **Candidate generation** (`agents/strategy.py` `generate()`): 2 army styles × 4 sides from the game engine's `candidate_features`, filtered (an "air" army without an air unit is dropped), ranked by the learned `Estimator`; `debate()` proposal; `funnel()` re-deployment of clearing troops to both flanks; `blueprint()` objectives and trade-off.
5. **Inputs:** fact view (`F-`, `B-`, `R-`), LLM, objections and previous claims (revision); world state from the engine for candidates.
6. **Processing logic:** `propose()` sends `facts_brief()` (accepted/confirmed `B-`, `F-`, non-unknown `R-` facts, max 160 lines) with `agents/prompts/tactician.txt`; `parse_claims()` rejects anything that is not `{"claims": [...]}` with known templates and valid arguments (`core/templates.py` `parse_args()`); one retry with the validation error; second failure raises `TacticianFailed`. Revisions link via `revision_of` to an objected claim of the same template. The `Estimator` predicts destruction % as a linear model over 6 features, learned by normalised LMS (`Estimator.learn()`).
7. **Outputs:** `list[Claim]`; candidate list; `strategy.candidates` event.
8. **Evidence consumed:** facts; game-model features (side cover, mean cover, defences, housing, spell space).
9. **Evidence produced:** `tactician.claim` events (ledger `claim`); `strategy.candidates` (ledger `strategy`); `agent.message` `proposal` / `revision`.
10. **Dependencies:** `agents/llm.py` `LLM` (default route Groq `llama-3.3-70b-versatile`, Ollama fallback); `sim/engine.py`; `core/templates.py`.
11. **Interactions:** challenged by HEADHUNTER twice — on claims (`run_critic`) and on the attack (`debate()`, `_challenge()`); verified by GUARDIAN.
12. **Failure conditions:** no LLM (`llm is None`) or `TacticianFailed` → `agent.progress` `failed_safely`, zero claims, run continues; engine unavailable → stage 5 `skipped` / `failed`, no candidates.
13. **Safety constraints:** the LLM can only speak in templates; free text is confined to `Claim.text` (≤ 300 chars) and is not what gets verified; `Strict` models forbid extra fields.
14. **Confidence and uncertainty:** `predicted_pct` is a game-model estimate; `app/strategy_api.py` `calibration()` reports the share of outcomes within 10 points, null until 5 outcomes exist. Predictions are **not** real-game probabilities.
15. **Current status:** **IMPLEMENTED, TESTED** (`tests_py/test_tactician.py`, `tests_py/test_loop.py`, `tests_py/test_seven_agents.py::test_funnel_moves_clearing_troops_to_both_flanks`, `::test_blueprint_names_objectives_and_the_tradeoff`). Note that LLM claims and engine candidates are **not linked**: the claims do not cite a candidate and the candidate is not derived from the claims.
16. **Source references:** `agents/tactician.py` — `propose()`, `parse_claims()`, `facts_brief()`, `TacticianFailed`; `agents/strategy.py` — `generate()`, `debate()`, `funnel()`, `blueprint()`, `Estimator`; `agents/roles.py` — `ROLES`, `army_roles()`.
17. **Future integration:** bind the selected candidate to claims (e.g. `entry_exposure` claims per candidate) so the gate verifies the plan the player will see, not a parallel claim set.

**AI recommendation vs simulated outcome.** Candidate ranking is a prediction; stage 8 is a simulation in ProofStrike's game model; neither is a real battle. Real outcomes enter only through `POST /api/runs/{id}/outcome` (`source = "reported"`).

### 4.4 Agent 4 — CLOCKTOWER: TIMING

1. **Official identity:** CLOCKTOWER — TIMING. Operational key `timing`.
2. **Canonical role:** turn a strategy into an ordered, timed execution plan.
3. **Mission:** phases, timed deployments and dependencies that GUARDIAN can check.
4. **Responsibilities (as implemented):** `timeline()` phases (`opening`, `main`, `heroes`, `spells`) and events with `depends_on`; `check()` consistency; `replan()` shifting after a delay.
5. **Inputs:** one candidate's `steps` (from the game engine, possibly re-ordered by `funnel()`).
6. **Processing logic:** events sorted by `at`; spells depend on the first non-spell deployment; `main` events depend on the first `opening` event. `check()` flags: no deployments; out-of-order times; negative times; dangling or violated dependencies. `replan(plan, after_s, delay_s)` moves every event at or after `after_s` by `delay_s`, never earlier than `after_s`.
7. **Outputs:** `{phases, events, duration_s, note}`; the `timing.plan` payload adds `revision` and `blueprint`.
8. **Evidence consumed:** game-model step list only ("nothing is estimated beyond it", `agents/timing.py`).
9. **Evidence produced:** `timing.plan` event (ledger `strategy` body `{"timing": …}`); replans as ledger `strategy` lines `{"replan": …}`.
10. **Dependencies:** none beyond the candidate dict.
11. **Interactions:** called by `_clock()` in `agents/loop.py` for the first candidate and again on every revision; its output is input to HEADHUNTER (`critique_strategy(..., timeline)`) and GUARDIAN (`_guard()` calls `TIM.check()`).
12. **Failure conditions:** an empty or inconsistent timeline makes GUARDIAN reject the attack.
13. **Safety constraints:** `NOTE`: "a planned order, not a promise about the real battle". Replans are refused with 422 if `check()` fails (`app/strategy_api.py` `replan()`).
14. **Confidence and uncertainty:** none expressed numerically; timing uncertainty is **not modelled** (no ranges or variances).
15. **Current status:** **IMPLEMENTED (working tree, untracked file), TESTED** (`tests_py/test_seven_agents.py::test_timeline_phases_dependencies_check_and_replan`, `::test_replan_refusals`). Timed callouts (`GET /api/runs/{id}/callouts`) are a precomputed script, not real-time timing coordination.
16. **Source references:** `agents/timing.py` — `timeline()`, `check()`, `replan()`, `PHASES`; `agents/loop.py` — `_clock()`; `app/strategy_api.py` — `replan()`, `callouts()`.
17. **Future integration:** timing uncertainty (per-event windows), hero-ability windows tied to engine state rather than step order, live re-timing from observed battle progress (not built; the product is read-only).

### 4.5 Agent 5 — HEADHUNTER: CRITIC

1. **Official identity:** HEADHUNTER — CRITIC. Operational key `critic`.
2. **Canonical role:** independently challenge claims and the proposed attack.
3. **Mission:** object only when there is evidence, and force at most one bounded revision.
4. **Responsibilities (as implemented):**
   * **Claim objections** (`objections_for()`): `rule_check` when the gate's recompute disagrees; `path_trace` when a `path_crosses` claim's tiles go through buildings, or when `sim/pathcheck.py` `trace()` shows the route entering a defence range the claim says it avoids. `opinion` and `hidden_risk` claims receive no objection ("nothing checkable").
   * **Attack critique** (`critique_strategy()`): risk kinds `weak_entry` (side cover > 1.15 × mean), `funnel_failure`, `concentration` (≥ 80 % one troop type), `trap_overlap` (non-low MINER zones on the approach half), `unsupported` (no placed buildings, or no timed deployments).
   * **Debate challenge** (`agents/strategy.py` `debate()`): switch side if the same style has a side with < 85 % of the proposed side's cover.
   * **Simulation** (stage 8) is also executed under the `critic` key (`STAGE_AGENT[8] = "critic"`).
5. **Inputs:** claims, `Gate`, facts, Rules Pack; pick, trap zones, fact rows, timeline.
6. **Processing logic:** see 4; revision rules in `agents/loop.py`: only objections of kind `rule_check` / `path_trace` send claims back to the Tactician, once; for the attack, `_challenge()` replaces the pick only with a candidate having **strictly fewer** high-severity risks, once.
7. **Outputs:** objection dicts (`critic.objection`), risk dicts (`strategy.critique` with `action` `keep` / `revised`), `simulation.result`.
8. **Evidence consumed:** gate recompute, path trace, cover numbers, trap zones, timeline.
9. **Evidence produced:** ledger `objection`, `strategy` (`critique`), `simulation` lines; `agent.message` `challenge`.
10. **Dependencies:** `core/gate.py`, `sim/pathcheck.py` (labelled approximate: `P.LABEL`), MINER, CLOCKTOWER.
11. **Interactions:** sends challenges to GRAND WARDEN; feeds `unsupported` risks to GUARDIAN's `_guard()`.
12. **Failure conditions:** with `use_critic=False` (ablation) or no claims, no claim objections are raised.
13. **Safety constraints:** "objects ONLY with evidence" (`agents/critic.py` docstring); path traces are flagged `approximate: True`.
14. **Confidence and uncertainty:** severity is categorical (`high`/`medium`); thresholds (1.15, 0.8, 0.85) are fixed heuristics, **not calibrated**.
15. **Current status:** **IMPLEMENTED, TESTED** (`tests_py/test_critic.py`, `tests_py/test_seven_agents.py::test_critique_finds_each_risk_kind`, `::test_one_bounded_revision`).
16. **Source references:** `agents/critic.py` — `objections_for()`, `critique_strategy()`, `high_risks()`, `run_critic()`; `agents/loop.py` — `_challenge()`; `agents/strategy.py` — `debate()`; `sim/pathcheck.py`.
17. **Future integration:** independence is limited — the critic runs in the same process on the same facts and is deterministic; an independent LLM critic is not implemented. Running the simulation under the critic key mixes roles (see Stage B, §14).

**Naming note.** Comments in `agents/loop.py` say "HEADHUNTER challenges the proposed attack" and "GUARDIAN checks the attack fits". The canonical HEADHUNTER is the `critic` key; GUARDIAN is the `reviewer` key. There is no conflict in code, but the critic and reviewer share the gate object (`Gate`), so their "independence" is organisational, not computational.

### 4.6 Agent 6 — GUARDIAN: RULES

1. **Official identity:** GUARDIAN — RULES. Operational key `reviewer`; logic spread across `agents/reviewer.py`, `agents/verifier.py`, `core/gate.py`, and `_guard()` in `agents/loop.py`.
2. **Canonical role:** deterministic validation of claims and of the attack plan.
3. **Mission:** decide `accepted` / `struck` / `disputed` for every claim; `approved` / `rejected` for the attack.
4. **Responsibilities (as implemented):**
   * **Claim gate** (`Gate.precheck()` then `recompute()`): (1) template arguments well-formed, else struck; (2) every cited ID exists, else struck; (3) no stale cited fact — account facts older than 7 days, war/CWL facts older than 6 hours (`MAX_AGE`), `B-` facts from a different screenshot — else `stale` → disputed; (4) no contested fact or rule, and no two different-class facts overlapping on the grid (`_contradicted()`) — else `contested` → disputed; (5) recompute.
   * **Agreement matrix** (`Gate.decide()`): code `disagree` → struck; code agree + vote `supported` → accepted; vote `not_supported`/`cant_tell` → disputed; no vote → disputed (accepted only with `require_vote=False`, ablation variant).
   * **Second verifier** (`agents/verifier.py` `vote()`): an LLM that sees only the cited facts and the claim, routed to a provider different from the Tactician's (`independent_of=`; `NotIndependent` otherwise).
   * **Whole-plan check** (`Gate.check_plan()`): two accepted routes in the same phase exposed to the same Inferno Tower; accepted `count` claims that disagree. Affected claims are downgraded to disputed (`apply_plan_issues()`), and the flip is logged (`claim_flip`).
   * **Attack verification** (`_guard()`): `agents/strategy.py` `verify()` (housing and spell space within limits, at least one step) + `TIM.check(timeline)` + any HEADHUNTER risk of kind `unsupported`. On rejection the loop tries other candidates in order until one passes.
   * **Wording** (`word()`): an LLM may rephrase a decided verdict; `safe_wording()` discards a sentence that names a different decision.
5. **Inputs:** all claims (Scout + Tactician + revisions), fact view, Rules Pack, image hash, LLM.
6. **Processing logic:** above.
7. **Outputs:** `Verdict` per claim; `strategy.decision` with `result`, `reason`, `checks`.
8. **Evidence consumed:** facts, Rules Pack entries (with `status` `confirmed`/`provisional`/`contested`/`unknown`, `rules/load_rules.py` `STATUSES`), votes.
9. **Evidence produced:** `verifier.vote` (ledger `vote`), `gate.verdict` (ledger `verdict`), `plan.reviewed` (ledger `plan`), `strategy.decision` (ledger `strategy`), `claim_flip`.
10. **Dependencies:** `core/templates.py`, `vision/grid.py`, `agents/llm.py`.
11. **Interactions:** final authority before simulation; its verdicts drive the callout script (only accepted warnings are spoken) and the receipt.
12. **Failure conditions:** verifier unavailable → claims stay disputed (never silently accepted).
13. **Safety constraints:** a vote can never rescue a struck claim; wording can never change the decision; an attack on a base with nothing placed is never approved (`tests_py/test_seven_agents.py::test_guardian_never_approves_an_attack_on_an_unseen_base`).
14. **Confidence and uncertainty:** public states `VERIFIED`, `REJECTED`, `NEEDS_REVIEW`, `INSUFFICIENT_EVIDENCE` (`status_of()`); `confidence_of()` = weakest cited detector confidence (a lower bound on input quality, not a probability the claim is true).
15. **Current status:** **IMPLEMENTED, TESTED** (`tests_py/test_gate.py`, `tests_py/test_reviewer.py`, `tests_py/test_verifier.py`, `tests_py/test_seven_agents.py::test_four_verdict_states_and_confidence`, `::test_overlapping_facts_of_different_classes_are_contradictory`; `eval/results/planted.json`). It is **not** a separate GUARDIAN process; it is the reviewer function plus shared gate code.
16. **Source references:** `core/gate.py` — `Gate`, `MAX_AGE`, `status_of()`, `confidence_of()`, `plan_hash()`; `agents/reviewer.py` — `run_reviewer()`, `safe_wording()`; `agents/verifier.py` — `vote()`; `agents/loop.py` — `_guard()`; `rules/load_rules.py`; `rules/rules_pack.yaml`.
17. **Future integration:** the Rules Pack contains provisional values (`rules.provisional`, exposed by `GET /api/rules`); rule provenance is recorded (`record_rules()`), but rules are not signed.

### 4.7 Agent 7 — SCRIBE: LEDGER

1. **Official identity:** SCRIBE — LEDGER. Operational key `ledger`.
2. **Canonical role:** the decision record.
3. **Mission:** make every message, tool call, claim, verdict and outcome replayable and integrity-checkable.
4. **Responsibilities (as implemented):** two layers:
   * **Ledger service** (`core/ledger.py` `Ledger`), shared by all agents through `app/events.py` `EventBus` — this is where records are written.
   * **The `ledger` agent stage** in `run_pipeline()`: stages 9–10 (outcome evaluation, estimator update), the final-decision record, the receipt, a live `ledger.verify`, `agent.done`.
5. **Inputs:** records from every agent via `EventBus.emit(..., record=(kind, body, ref))` or `EventBus.record()`.
6. **Processing logic:** `Ledger.append()` under a process-wide `threading.RLock`: build `{seq, ts, run_id, kind, ref, body, prev_hash}`, `hash = sha256(canonical_json(line without hash))`, write one line to `store/ledger.jsonl`, `flush()` + `os.fsync()`, then index into SQLite (`store/proofstrike.db`) and commit. `prev_hash` of line 1 is 64 zeros (`GENESIS_HASH`). Canonical JSON: sorted keys, no spaces, JavaScript number formatting (`core/canonical.py` `js_number()`), so `frontend/src/ledger/verifyChain.ts` reproduces hashes byte-for-byte (shared vectors `contracts/ledger_vectors.json`).
   * **Recovery** (`Ledger._recover()`): `verify_chain()` on open; a broken chain raises `LedgerError` (the app refuses to start); SQLite having more rows than the file raises `LedgerError`; missing SQLite rows (crash between the two writes) are re-indexed from the file.
   * **Verification** (`Ledger.verify()`): `verify_chain()` plus a per-line SQLite hash cross-check.
   * **Receipt** (`core/receipt.py` `make_receipt()`): `receipt_hash = sha256(canonical_json({run_id, fact_hashes, verdict_hashes, rules_hash, image_hash}))`; `verify_receipt()` re-finds and re-hashes each referenced line.
7. **Outputs:** ledger lines; `ledger.appended` events; `receipt.ready`; `ledger.verify`; `outcome.recorded`.
8. **Evidence consumed:** everything written by other stages.
9. **Evidence produced:** the chain head, receipts, verification results.
10. **Dependencies:** SQLite, local filesystem.
11. **Interactions:** every other agent writes through it; ledger-first ordering means the UI only shows what has already been recorded.
12. **Failure conditions:** unknown `kind` → `LedgerError`; broken chain → app does not start; failed append → exception → `run.error`.
13. **Safety constraints:** fixed `KINDS` list; `PROOF_WORDING`: "The hash chain proves the record was not changed after it was written. It does not prove the facts were right or that the recorder was honest."
14. **Confidence and uncertainty:** not applicable; integrity is binary per check.
15. **Current status:** **IMPLEMENTED, TESTED** (`tests_py/test_ledger.py`, `tests_py/test_ledger_threads.py`, `tests_py/test_events.py`, `frontend/src/ledger/verifyChain.test.ts`). The SCRIBE identity is a stage name; the ledger service has no agent identity of its own and is used directly by non-agent endpoints too (`app/profiles.py`, `app/strategy_api.py`, `app/ownership.py`).
16. **Source references:** `core/ledger.py` — `Ledger`, `append()`, `_recover()`, `verify()`, `verify_chain()`, `KINDS`, `PROOF_WORDING`; `core/canonical.py` — `canonical_json()`, `hash_record()`, `GENESIS_HASH`; `core/receipt.py`; `app/events.py` — `EventBus`.
17. **Future integration:** external anchoring or signed checkpoints; see [`SECURITY_ARCHITECTURE.md` §13](SECURITY_ARCHITECTURE.md#13-ledger-integrity-and-audit-security) for the threat model.

**What the ledger cannot prove:** that detections were correct, that an LLM claim was sound, or that the whole file was not rewritten with recomputed hashes by someone controlling the machine.

---

## 5. Seven-Agent Interaction Model

### 5.1 Target collaboration (canonical design)

```mermaid
flowchart LR
    H1[Player uploads screenshot or video] --> A[ARCHER - SCOUT]
    A -->|base facts| M[MINER - TRAP PREDICTION]
    A -->|base facts| W[GRAND WARDEN - STRATEGY]
    M -->|inferred zones| W
    W -->|candidate plan| C[CLOCKTOWER - TIMING]
    C -->|timeline| HH[HEADHUNTER - CRITIC]
    M -->|inferred zones| HH
    HH -->|evidence-backed objections| W
    HH -->|risks| G[GUARDIAN - RULES]
    W -->|claims| G
    G -->|verdicts and decision| S[SCRIBE - LEDGER]
    S --> H2[Player approves or rejects]
```

### 5.2 Target versus current boundary

The diagram below separates what runs today (solid) from what is designed but not built (dashed).

```mermaid
flowchart TB
    subgraph Human["Human inputs"]
        U1[Upload]
        U2[Corner taps]
        U3[One-tap corrections]
        U4[Final approval]
        U5[Reported real outcome]
    end
    subgraph Proc["One Python process - run_pipeline on one thread"]
        K1[scout]
        K2[trapper]
        K3[tactician]
        K4[timing]
        K5[critic]
        K6[reviewer]
        K7[ledger stage]
    end
    subgraph Shared["Shared deterministic services"]
        GT[core/gate.py Gate]
        EB[app/events.py EventBus]
        LG[core/ledger.py Ledger]
        EN[sim/engine.py Node engine]
    end
    subgraph Ext["External or optional"]
        LLM1[Tactician LLM]
        LLM2[Verifier LLM]
        VLM[Vision cross-check]
    end
    subgraph Planned["Designed or planned - not operational"]
        P1[Independent agent processes]
        P2[Calibrated trap probabilities]
        P3[Timing uncertainty windows]
        P4[Signed or anchored ledger checkpoints]
    end
    U1 --> K1
    U2 --> K1
    K1 --> K2 --> K3 --> K4 --> K5 --> K6 --> K7
    K3 --> LLM1
    K6 --> LLM2
    K5 --> GT
    K6 --> GT
    K3 --> EN
    K5 --> EN
    K1 --> EB
    K7 --> EB
    EB --> LG
    U3 --> GT
    U4 --> LG
    U5 --> LG
    VLM -.->|not wired by the HTTP API| K1
    K2 -.-> P2
    K4 -.-> P3
    LG -.-> P4
    Proc -.-> P1
```

Note: the linear arrow `K1 → … → K7` is a simplification. The actual order is in §6; CLOCKTOWER and HEADHUNTER are invoked more than once.

---

## 6. Current Operational Pipeline

`agents/loop.py` `run_pipeline()` is the fixed-order state machine. It is started on a daemon thread by `POST /api/runs` (`app/main.py` `start_run()`). Stage names and owners come from `STAGE_NAMES` and `STAGE_AGENT`.

```mermaid
flowchart TD
    S0[run.started, rules recorded, account facts recorded] --> S1
    S1[1 perception - scout] --> S2[2 state reconstruction - scout]
    S2 --> S3[3 knowledge retrieval - scout]
    S3 --> MI[MINER - trapper - trap.zones]
    MI --> S4[4 agent analysis - tactician claims]
    S4 --> S5[5 strategy generation - tactician candidates]
    S5 --> CT[CLOCKTOWER - timing - timing.plan]
    CT --> S6[6 agent debate - critic objections, one claim revision, attack debate and challenge]
    S6 --> S7[7 decision verification - reviewer verdicts and _guard]
    S7 --> S8[8 simulation - critic key]
    S8 --> S9[9 outcome evaluation - ledger key]
    S9 --> S10[10 improvement - ledger key]
    S10 --> R[final decision, receipt.ready, ledger.verify, agent.done]
    R --> F[run.finished]
```

| Stage | `STAGE_NAMES` | `STAGE_AGENT` | What actually happens | Skip / fail behaviour |
|---|---|---|---|---|
| 1 | perception | scout | `SC.run_scout()`; optional video `scout.tracks` | `NeedTwoTap` or other exception → `run.error` |
| 2 | state_reconstruction | scout | `ST.base_from_facts()` → engine `from_facts` | engine missing → `skipped`; `EngineError` → `failed` |
| 3 | knowledge_retrieval | scout | `kb/knowledge.py` lookup of range, targets, max count per class; unknown values listed, not guessed | — |
| (between 3 and 4) | — | trapper | `TRAP.predict()` | insufficient buildings → empty zones |
| 4 | agent_analysis | tactician | `_tactician()` → typed claims | no LLM / two invalid answers → `failed_safely`, stage `skipped` |
| 5 | strategy_generation | tactician | `ST.generate()` | no world → `skipped`; `EngineError` → `failed` |
| (between 5 and 6) | — | timing | `_clock()` on `ST.funnel(cands[0])` | only if candidates exist |
| 6 | agent_debate | critic | `run_critic()`; one revision if evidence objections; `ST.debate()`; `_challenge()` (may re-run `_clock()`) | no claims → no objections |
| 7 | decision_verification | reviewer | `run_reviewer()`; `_guard()`; fallback search over candidates | no candidate → "not verified" |
| 8 | simulation | critic | `ST.simulate()` on the approved pick | no approved attack → `skipped`; `EngineError` → `failed` |
| 9 | outcome_evaluation | ledger | `est.learn()` predicted vs simulated | nothing simulated → `skipped` |
| 10 | improvement | ledger | estimator state before/after recorded | nothing simulated → `skipped` |

**Important accuracy points.**

* `STAGE_AGENT` does **not** assign any of the ten stages to `trapper` or `timing`; they run as named agent blocks between stages.
* Stage 8 (simulation) is executed under the `critic` key and stages 9–10 under `ledger`. These are pipeline-ownership conventions, not separate specialists.
* Hand-off validation is Pydantic (`Claim`, `Fact`, `Verdict`, `Receipt`) plus JSON-Schema validation of every event envelope (`app/events.py` `validation_errors()`).
* Retry: only the Tactician retries (once, with the validation error). LLM transport retries (429/502/503/504, `RETRY_STATUS`) are inside `agents/llm.py`.
* Evidence-backed revision: one for claims, one bounded revision for the attack (`_challenge()`), plus GUARDIAN's fallback search if the pick is rejected.
* Any unhandled exception: `run.error {agent, message}` is emitted and recorded with the last 1500 characters of the traceback, run status `error`, then `run.finished` with `receipt_hash: null`.

---

## 7. Agent Communication Architecture

All communication is in-process function calls; *observability* of that communication goes through `EventBus`.

* **Envelope:** `{v, seq, run_id, ts, type, agent, payload, ledger_seq, ledger_hash}` (`EventBus._envelope()`); `agent` must be one of `$defs.agent_key` or `system`.
* **Agent messages:** `agent.message` `{from, to, kind, text ≤ 600, refs}`; kinds used include `task`, `observation`, `proposal`, `challenge`, `revision`, `approval`, `rejection` (`Trace.msg()`).
* **Tool events:** `agent.tool` `{agent, tool, ok, ms, summary}`; failures are recorded before the exception propagates (`Trace.tool()`).
* **Stage events:** `pipeline.stage` `{stage, name, status, detail, agent, data?}`.
* **Domain events:** `scout.detection_done`, `scout.tracks`, `scout.correction`, `grid.ranges_ready`, `facts.recorded`, `tactician.claim`, `critic.objection`, `verifier.vote`, `gate.verdict`, `plan.reviewed`, `trap.zones`, `timing.plan`, `strategy.candidates`, `strategy.critique`, `strategy.decision`, `simulation.result`, `outcome.recorded`, `receipt.ready`, `ledger.verify`, `ledger.appended`, `human.approval`, `run.started`, `run.error`, `run.finished`, `agent.started`, `agent.progress`, `agent.done` (all defined in `contracts/events.schema.json`).
* **Ordering and ledger-first:** inside one lock, `EventBus.emit()` validates the envelope, appends the ledger line, stores the envelope in SQLite `events`, publishes to SSE subscribers, then emits `ledger.appended`. `seq` is gap-free per run. Only `agent.started` and `agent.progress` carry no ledger record; every other type must (`NO_LEDGER_TYPES`). An event that fails the contract raises `EventError` before anything is written (`tests_py/test_events.py::test_contract_rejects_bad_payload_before_ledger_write`).
* **Frontend consumption:** `GET /api/stream` (SSE, `event: ps`, 15 s heartbeat, replay with `after`), `GET /api/runs/{id}/events?after=N` for gap repair (`frontend/src/events/bus.ts`).

```mermaid
sequenceDiagram
    participant AG as Agent function
    participant EB as EventBus.emit
    participant SC as JSON Schema
    participant LG as Ledger.append
    participant DB as SQLite events
    participant UI as SSE subscriber
    AG->>EB: type, agent, payload, record
    EB->>SC: validate envelope
    alt invalid
        SC-->>EB: errors
        EB-->>AG: EventError, nothing written
    else valid
        EB->>LG: append jsonl line, fsync, index
        LG-->>EB: seq and hash
        EB->>DB: store envelope
        EB->>UI: publish event
        EB->>UI: publish ledger.appended
    end
```

---

## 8. Evidence and Claim Verification

| Category | Example | Produced by | Can be `accepted`? |
|---|---|---|---|
| Observation | `B-012` inferno_tower at tile (20, 21), conf 0.83 | ARCHER (detector) | It is a fact with status, not a claim |
| User-confirmed observation | correction `confirm` / `move` | player via `app/corrections.py` | Fact status becomes `accepted`, source `player-corrected:<kind>` |
| Inference | `Z-01` trap zone, score 0.72 | MINER | No — never a claim |
| Hypothesis | `hidden_risk` claim | GRAND WARDEN | No — not checkable; `disputed` |
| Recommendation | candidate "ground from the west" | GRAND WARDEN | Approved/rejected by `_guard()`, not via claim gate |
| Deterministic validation | `count(air_defense, all) = 3` recomputed | GUARDIAN gate | Yes, with code agree + `supported` vote |
| Simulation result | 2 stars, 74 % in ProofStrike's game model | engine (critic key) | Not a claim; labelled game-model |
| User-reported outcome | `POST /api/runs/{id}/outcome` | player | Recorded with `source: "reported"`; trains the estimator |

```mermaid
flowchart LR
    I[Image bytes] -->|sha256| IH[image hash]
    I --> D[Detector output]
    D --> F[B- facts with source and status]
    AF[Account F- facts] --> FV[Fact view]
    RP[Rules Pack R- facts] --> FV
    F --> FV
    FV --> CL[Typed claims citing fact ids]
    CL --> OB[HEADHUNTER objections]
    OB -->|rule_check or path_trace| RV[One revision]
    RV --> CL
    CL --> PC[Gate precheck: args, cites exist, stale, contested]
    PC --> RC[Recompute from cited facts]
    RC --> VT[Second verifier vote]
    VT --> DE{Agreement matrix}
    DE -->|code disagree| ST[struck]
    DE -->|agree and supported| AC[accepted]
    DE -->|other| DI[disputed]
    AC --> PL[Whole-plan check]
    PL --> RE[Receipt over fact and verdict hashes]
    ST --> RE
    DI --> RE
    RE --> LD[Ledger]
```

**Why a confident LLM is not a verified claim.** The Tactician's answer is only parsed; its correctness is recomputed by `core/templates.py` `recompute()` from cited facts. A `supported` vote is necessary but not sufficient (`Gate.decide()`), and a vote from the same provider as the Tactician is refused (`NotIndependent`). The receipt covers only facts and verdicts — not the LLM's free text.

---

## 9. Uncertainty and Confidence Model

| Quantity | Representation | Calibrated? |
|---|---|---|
| Detection confidence | `Detection.conf` ∈ [0, 1], thresholds 0.40 / 0.75 | No evidence of calibration |
| Human confirmation | status `confirm` → player tap → `accepted` (`player-corrected`) | n/a |
| Hidden threats | MINER `score`, `level`, `status: "inferred"` | Explicitly not a probability |
| Claim truth | `accepted` / `struck` / `disputed`; public `VERIFIED` / `REJECTED` / `NEEDS_REVIEW` / `INSUFFICIENT_EVIDENCE` | n/a (deterministic) |
| Verdict confidence | `confidence_of()` = weakest cited detector confidence | No |
| Strategy prediction | `predicted_pct` from linear estimator; `calibration()` = share of outcomes within 10 points | Empirical once ≥ 5 outcomes; mostly simulated outcomes |
| Simulation | game-model result with `note` | Game model is not the real game |
| Missing values | Rules unknown → listed in stage 3 `unknown`, not guessed; detections < 0.40 → `hidden_count` | n/a |

---

## 10. Failure Handling and Resilience

```mermaid
flowchart TD
    E1{No LLM or provider error} -->|tactician| FS[failed_safely, zero claims, run continues]
    E1 -->|verifier| ND[No vote, claims disputed]
    E1 -->|wording| TW[Template wording used]
    E2{Invalid agent output} -->|first time| RT[One retry with the error]
    RT -->|second time| FS
    E3{Engine missing or EngineError} --> SK[Stage skipped or failed, later stages skip]
    E4{Grid fit too low without taps} --> RE[run.error, run.finished with null receipt]
    E5{Attack rejected by GUARDIAN} --> AL[Try other candidates in order]
    AL -->|none pass| NR[No simulation, no recommendation]
    E6{Ledger chain broken at startup} --> NS[LedgerError, app does not start]
    E7{Unexpected exception} --> RE
    E8{Stale or contested cited fact} --> DI[Claim disputed with reason]
```

| Failure | Behaviour | Source | Evidence |
|---|---|---|---|
| Missing model / provider | `LLMUnavailable` → `failed_safely`; Ollama fallback first if allowed | `agents/llm.py` `LLM.complete()`; `agents/loop.py` `_tactician()` | `tests_py/test_llm.py`, `tests_py/test_loop.py` |
| Invalid output | one retry, then `TacticianFailed` | `agents/tactician.py` `propose()` | `tests_py/test_tactician.py` |
| Failed hand-off (schema) | `ValidationError` / `EventError`; event never emitted | `core/schemas.py`; `app/events.py` | `tests_py/test_events.py` (note: `core/schemas.py` names `tests_py/test_schemas.py`, which does not exist in the repository) |
| Critic objections | ≤ 1 revision; opinions ignored | `agents/loop.py` | `tests_py/test_seven_agents.py::test_one_bounded_revision` |
| Verification failure | struck / disputed; attack rejected → alternatives | `core/gate.py`; `_guard()` | `tests_py/test_gate.py` |
| Simulation failure | stage `failed`; no outcome | `sim/engine.py` `call()` kills hung process | `tests_py/test_engine.py::test_persistent_engine_is_reused_and_recovers` |
| Ledger integrity failure | refuses to open; `POST /api/ledger/verify` reports but does not append when broken | `core/ledger.py` `_recover()`; `app/main.py` `verify()` | `tests_py/test_ledger.py::test_refuses_to_open_broken_chain_and_sqlite_mismatch` |
| Missing / stale evidence | `cites X which does not exist` → struck; stale → disputed | `core/gate.py` `precheck()` | `tests_py/test_gate.py` |

---

## 11. Security and Governance Dependencies

The agent architecture relies on controls described in detail in [`SECURITY_ARCHITECTURE.md`](SECURITY_ARCHITECTURE.md):

* **Sessions and profiles** — only a signed-in profile can start a run, and only the run's starting profile can correct, approve, replan or report an outcome (`app/ownership.py` `require_owner()`). Profiles have no password, so this prevents mistakes between profiles, not attacks by someone who can reach the API.
* **Input validation** — Pydantic models and form shape checks before the pipeline starts (`app/main.py` `start_run()`).
* **Upload restrictions** — size limits, PNG/JPEG magic bytes, redaction before detection.
* **Rules Pack provenance** — every rule has sources and a status; `record_rules()` writes the pack and its hash to the ledger; the receipt includes `rules_hash`.
* **Ledger integrity** — tamper-evidence of the record, not truth of the content.
* **Human correction and approval** — corrections re-judge affected claims (`app/corrections.py`); approval is single-shot per run and requires a finished, receipted run.

---

## 12. Evaluation and Validation

| Artefact | What it measures | Size and nature | Result | Limitation |
|---|---|---|---|---|
| `eval/results/planted.json` (`eval/planted_test.py`, `eval/planted_claims.json`) | Whether planted false claims are caught by the gate | 20 planted claims against one fixture base (`eval/fixtures/showcase_base.json`); synthetic | 20/20 struck, 0 shown as true | Planted claims are of checkable types; says nothing about uncheckable opinions or real-world advice quality |
| `eval/results/ablation.json` (`eval/ablation.py`) | Contribution of templates + gate + verifier | Same 20 planted claims, 5 variants V0–V4 | V0/V1 catch 0; V2/V3/V4 catch 20; `false_per_100` null in all variants | Shows the gate, not the verifier, catches these; false-positive rate not measured |
| `eval/results/detector.json` (`eval/detector_eval.py`) | Detector precision/recall | 13 images, TH13 only, public CC BY set | Recall 0.305 over 515 objects (`per_scenery.unknown`) | Small, single Town Hall level; several classes at 0 recall; `archer_tower`, `wall` unlabelled |
| `eval/results/benchmark.json` (`tools/benchmark.py`, untracked) | Latency on one machine | Windows 11, CPU only, measured 2026-12-05T06:22:38 | Analysis run median 6631 ms with scripted model and detector (n = 3) | Excludes LLM latency; n is small; single machine |
| `tests_py/test_seven_agents.py` (untracked) | All seven keys emit `agent.done`; explain/agents endpoints list seven; ledger verifies | Integration test with `FakeLLM`, `FakeDetector` | Not re-run for this document | Fake model and detector |
| `governance/evidence/backend/pytest.txt` | Backend suite | Recorded 2026-12-04 | "93 passed (2 reruns)" with one earlier unidentified failure | Predates the seven-agent working-tree changes |

No real-world evaluation of recommendation quality (actual battle outcomes vs advice) exists in the repository.

---

## 13. Current Implementation Matrix

| Canonical Agent | Current Operational Equivalent | Actual Source Evidence | Status | Missing Work |
|---|---|---|---|---|
| ARCHER — SCOUT | `scout` | `agents/scout.py` `run_scout()`; `vision/*`; stages 1–3 | IMPLEMENTED, TESTED; cross-check PARTIALLY IMPLEMENTED | Wire `vision/crosscheck.py` into the API; calibrate thresholds; broaden detector data |
| MINER — TRAP PREDICTION | `trapper` | `agents/trapper.py` `predict()` (untracked); `trap.zones` | IMPLEMENTED (working tree only), TESTED | Commit; labelled trap data; calibrated probabilities; no stage number in `STAGE_AGENT` |
| GRAND WARDEN — STRATEGY | `tactician` | `agents/tactician.py`; `agents/strategy.py` `generate()`, `debate()`, `funnel()`, `blueprint()` | IMPLEMENTED, TESTED | Link LLM claims to the chosen candidate |
| CLOCKTOWER — TIMING | `timing` | `agents/timing.py` (untracked); `_clock()`; `timing.plan`; `POST /api/runs/{id}/replan` | IMPLEMENTED (working tree only), TESTED | Commit; timing uncertainty; no stage number |
| HEADHUNTER — CRITIC | `critic` | `agents/critic.py`; `_challenge()`; stage 6, also stage 8 | IMPLEMENTED, TESTED | Separate simulation from critique; non-deterministic independent critic not built |
| GUARDIAN — RULES | `reviewer` + `core/gate.py` + `_guard()` | `agents/reviewer.py`, `agents/verifier.py`, `core/gate.py`; stage 7 | IMPLEMENTED, TESTED | Logic is split across four files; Rules Pack still has provisional values |
| SCRIBE — LEDGER | `ledger` stage + `core/ledger.py` service | `core/ledger.py`, `core/receipt.py`, `app/events.py`; stages 9–10 | IMPLEMENTED, TESTED | External anchoring; formal SCRIBE interface separate from the shared service |

Overall: **seven named, observable, in-process specialist stages (working tree); not seven independent or concurrently executing agents.**

---

## 14. Target Integration Roadmap

| Stage | Work | Concrete repository change | Done when |
|---|---|---|---|
| A — Formalise role contracts | Commit `agents/trapper.py`, `agents/timing.py`, loop and schema changes; one input/output contract per role | Typed dataclasses or Pydantic models per agent result (today MINER/CLOCKTOWER return plain dicts) | Contracts validated at each hand-off like `Claim` |
| B — Separate combined responsibilities | Move simulation (stage 8) out of `critic`; give stages 9–10 an explicit owner; assign MINER/CLOCKTOWER stage numbers | Update `STAGE_AGENT`, `STAGE_NAMES`, schema | Each stage has exactly one canonical owner |
| C — Trap prediction with uncertainty | Labelled data; calibrated output; bridge to `hidden_risk` claims | Dataset + eval script like `eval/detector_eval.py` | Reliability diagram published in `eval/results/` |
| D — Independent timing | Per-event time windows; dependencies on engine state | `agents/timing.py` | `check()` covers windows; tests |
| E — Independent critic and rules identities | Consolidate GUARDIAN logic behind one interface; optional LLM critic on a different provider | `agents/reviewer.py`, `core/gate.py` | Ablation shows each identity's marginal effect |
| F — Canonical SCRIBE interface | Agent-facing recording API distinct from `Ledger`; signed checkpoints | `core/ledger.py`, new module | Checkpoints verifiable off-machine |
| G — Integration and regression tests | Re-record `governance/evidence/backend/pytest.txt` after commit; contract tests per role | `tests_py/` | Evidence file covers seven-agent tests |
| H — Measure quality, latency, cost | Real-outcome study; LLM latency; token usage (counted in `LLM.stats()`; no price table exists) | `tools/benchmark.py`, `eval/` | Published metrics with n and method |

---

## 15. Architecture Diagrams

The six required diagrams appear in context:

1. Seven-agent target architecture — §5.1.
2. Current operational agent pipeline — §6.
3. Target versus current implementation boundary — §5.2.
4. Agent communication and event flow — §7.
5. Evidence-to-claim verification lifecycle — §8.
6. Failure and safe-degradation flow — §10.

Rendering status is reported in the completion notes of this review, not claimed here.

---

## 16. Source Reference Index

| File | Responsibility |
|---|---|
| `agents/loop.py` | Fixed-order pipeline; `run_pipeline()`, `Trace`, `_clock()`, `_challenge()`, `_guard()`, `_tactician()`, `AGENT_KEYS`, `STAGE_NAMES`, `STAGE_AGENT` |
| `agents/scout.py` | ARCHER |
| `agents/trapper.py` | MINER (untracked) |
| `agents/tactician.py` | GRAND WARDEN LLM claims |
| `agents/strategy.py` | Candidates, estimator, debate, funnel, blueprint, verify, simulate |
| `agents/timing.py` | CLOCKTOWER (untracked) |
| `agents/critic.py` | HEADHUNTER |
| `agents/reviewer.py`, `agents/verifier.py` | GUARDIAN reviewer and second verifier |
| `agents/llm.py` | Model routing, cache, retries |
| `agents/roles.py` | Model unit → real-game role table |
| `agents/economy.py` | Village upgrade scheduler (not part of the attack pipeline) |
| `core/gate.py` | Claim gate, agreement matrix, plan check |
| `core/schemas.py` | `Fact`, `Claim`, `Verdict`, `Receipt` |
| `core/templates.py` | Claim argument parsing and recompute |
| `core/ledger.py`, `core/canonical.py`, `core/receipt.py` | SCRIBE |
| `app/events.py` | Event bus, SSE |
| `app/main.py` | `POST /api/runs`, approvals, verify |
| `app/strategy_api.py` | Explain, callouts, replan, outcomes, `NAMES` |
| `app/agent_stats.py` | Agent profiles from recorded data |
| `app/corrections.py` | Human corrections and re-judging |
| `contracts/events.schema.json` | Event contract, `agent_key` enum |
| `sim/engine.py`, `sim/pathcheck.py` | Game engine bridge, approximate A* |
| `rules/load_rules.py`, `rules/rules_pack.yaml` | Rules Pack |
| `kb/knowledge.py` | Stage 3 lookup |
| `vision/redact.py`, `vision/video.py`, `vision/grid.py`, `vision/crosscheck.py` | Perception support |
| `eval/*`, `eval/results/*` | Evaluation |
| `tests_py/test_seven_agents.py` (untracked) | Seven-agent integration tests |

---

## 17. Final Architecture Assessment

**Strengths**

* Claims are constrained to a closed template set and recomputed by code; the agreement matrix prevents a model vote from rescuing a code-rejected claim.
* Ledger-first event emission with schema validation makes the UI a view of the record rather than a separate truth.
* Uncertainty is surfaced, not hidden: `confirm` queue, `disputed`, `inferred` zones, `failed_safely`, `skipped`.
* Revision loops are bounded (one claim revision, one attack revision), so debate cannot loop.

**Gaps**

* MINER and CLOCKTOWER exist only as uncommitted work; the committed system has five keys.
* Agents are sequential functions in one process; there is no isolation, concurrency or independent failure domain between them.
* The critic both critiques and simulates; GUARDIAN logic spans four files.
* LLM claims and the engine-generated attack plan are not linked, so the gate verifies a claim set that is separate from the recommended attack (the attack is checked by `_guard()` instead).
* Detector recall (0.305 on 13 images) limits everything downstream.

**Maturity:** an evidence-disciplined prototype with strong auditability for a local tool; not a distributed multi-agent system.

**Highest-priority risks**

1. Uncommitted seven-agent work could be lost or diverge from documentation.
2. Weak perception produces confidently structured but incomplete base maps.
3. Heuristic thresholds (MINER weights, HEADHUNTER ratios) are uncalibrated.

**Next steps:** commit and re-record test evidence (Stage A/G); separate simulation from critique (Stage B); link claims to the chosen candidate; expand detector evaluation.

**Precise conclusion.** *Operational today (working tree):* a single-process, fixed-order pipeline in `agents/loop.py` with seven named agent keys — `scout`, `trapper`, `tactician`, `timing`, `critic`, `reviewer`, `ledger` — mapped by `app/strategy_api.py` `NAMES` to ARCHER, MINER, GRAND WARDEN, CLOCKTOWER, HEADHUNTER, GUARDIAN and SCRIBE, each emitting ledgered events. *Operational at the last commit:* the same pipeline with five keys (no MINER, no CLOCKTOWER). *Still the intended architecture:* independently executing specialists, calibrated trap and timing uncertainty, a separate rules identity, and an externally anchored SCRIBE.
