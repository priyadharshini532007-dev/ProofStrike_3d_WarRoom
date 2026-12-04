# Proofstrike — No call reaches you unproven

> **This material is unofficial and is not endorsed by Supercell.**

Proofstrike is a read-only attack-planning assistant for a fantasy village attack game, built as a multi-agent AI
war room. Five agents run in a fixed order, and every statement they make is a typed claim that cites numbered facts.
Plain code recomputes each conclusion from those facts, and claims that do not follow are struck before the player
sees them.

| Agent | Role | Implementation |
|---|---|---|
| **ARCHER** (scout) | Screenshot or video → building facts on a 44×44 tile grid, range circles, threat list | `vision/detect.py` (YOLO), `vision/grid.py`, `vision/track.py`, `vision/crosscheck.py`, `agents/scout.py` |
| **GRAND WARDEN** (tactician) | Attack plan, only in 7 claim templates citing fact ids; attack candidates ranked by a learning estimator | `agents/tactician.py`, `agents/strategy.py`, `agents/prompts/tactician.txt` |
| **GUARDIAN** (critic) | Objects only with evidence: rule recompute + A* hero path vs defence ranges; simulates the chosen attack | `agents/critic.py`, `sim/pathcheck.py` |
| **SENTINEL** (reviewer) | Code gate + second model from another provider + whole-plan check | `core/gate.py`, `core/templates.py`, `agents/verifier.py`, `agents/reviewer.py` |
| **MINER** (ledger) | Append-only SHA-256 hash chain + SQLite, receipts, live Verify | `core/ledger.py`, `core/receipt.py`, `core/canonical.py` |

The 3D **Intelligence Command Centre** (Blender → GLB → React Three Fiber) shows each agent's station reacting live to
backend events, which come from `app/events.py` over Server-Sent Events.

## Run it

```powershell
pip install -r requirements.txt
copy .env.example .env        # fill in keys; never commit .env
python -m uvicorn app.main:app --port 8000
```

Then the web app (second terminal):

```powershell
npm --prefix frontend run dev        # http://localhost:5173 (proxies /api to :8000)
```

Upload a base screenshot and pick the Town Hall level. If ARCHER cannot find the grid, click the grid's top corner and
right corner on the preview and run again. The five agents then work live: the 3D room lights each station from real
backend events, and the "Live reasoning" feed says what each agent saw, claimed, objected to and decided. When the
review is sealed, open a claim's evidence, press "Verify in this browser" (the browser recomputes the whole hash chain
itself), compare with the ordinary AI, and approve or reject the plan. Your decision is written to the Proof Ledger.
Choose a local profile first (a name on this machine; no password, e-mail or game login). Each run goes through
10 stages (perception, state reconstruction, knowledge retrieval, agent analysis, strategy generation, debate,
verification, simulation, outcome evaluation, improvement), shown in the run page's decision-pipeline panel with
the agents' messages and tool calls; "Why this recommendation?" explains the pick, and you can report the real result
so the estimator learns. Other pages:

- `#/worlds`: your world and an opponent world on the server, side by side. Every building you place is explained
  first (verdict, each agent's opinion, cost, before/after cover, alternatives) and the rationale is ledgered before
  the action runs; attacks are planned, debated, checked and simulated. Numbers are the Proofstrike game model
  (original rules and stats), not the real game's.
- `#/kb`: the knowledge base built from the manual (`python tools/build_kb.py <manual.docx>`): each topic is backed
  by a sourced Rules Pack entry or marked unknown.
- Click an agent station in the 3D room for its profile, including a Workspace tab (its recorded tool calls with
  latency, messages and stages).

`?mode=2d` gives the 2D view; "Play a recorded run" replays a recorded run, clearly labelled REPLAY.

- Tests: `python -m pytest tests_py -q` and `npm --prefix frontend test`
- Lint: `ruff check .` and `npm --prefix frontend run lint` (TypeScript, React hooks, accessibility rules)
- Coverage: `python -m pytest tests_py --cov` and `npm --prefix frontend run coverage`. Both fail below 98 % line
  coverage (`.coveragerc` `fail_under`, `frontend/vite.config.ts` `thresholds`). Left out on purpose, and listed in
  those files: the offline training scripts `vision/train.py` and `vision/prelabel.py`, the two WebGL scenes
  (`src/three/WarRoom.tsx`, `src/game/GameScene.tsx`: a test runner has no GPU, they are checked in the browser), and
  the bootstrap shims `src/main.tsx` and `src/game/planWorker.ts`.
- CI: `.github/workflows/ci.yml` runs lint, type-check, tests with coverage, build, `pip-audit` and `npm audit` on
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

## Village time, raid callouts and live input

- **Village planner** (`#/village`): the Upgrade & Economy agent (BUILDER) schedules builders, the Laboratory and hero
  upgrades from the timers you type (as the game shows them). It flags an idle Laboratory and builders finishing within
  3 h, and keeps every hero home for the clan's war days. With a clan tag it reads them from the official API: the
  current war, or every Clan War League round. SENTINEL re-checks every hard rule on its own, and the plan is
  sealed in the Proof Ledger. It is shown next to a naive plan that ignores wars. The scheduler is a deterministic greedy
  list scheduler, not a constraint solver. Hero levels can be loaded from the official API.
- **Live raid callouts** (run report): a script precomputed from the *verified* plan. Accepted risk warnings come
  first, then every timed step with the real Clash of Clans units that fill the same role and your own levels. It is
  spoken with Web Speech after you tap Go, with +5 s / Skip / Stop. Tournament mode turns it off. It is not real-time coaching.
- **Live screen input** (upload dock): share your game window through the browser's own prompt, then grab frames as
  PNG screenshots that are analysed like uploads. Read-only: nothing is sent to the game.

## Quality at a glance

| Area | Where to look |
|---|---|
| Code quality | Layered layout, typed claims, claim templates, event and scene contracts, ruff + ESLint, requirements traceability in `governance/` |
| Security | [SECURITY.md](SECURITY.md): headers, rate limits, bounded uploads, signed sessions, secrets and read-only scan in CI, dependency audits, hash-chained ledger, cross-provider review |
| Efficiency | Small YOLO11n detector, Server-Sent Events for the live run, persistent game-engine process, lazily loaded 3D |
| Testing | `tests_py/` and `frontend` tests, 98 % line-coverage gate on both, planted false claims, ablation, detector evaluation, CI on every push |
| Accessibility | [ACCESSIBILITY.md](ACCESSIBILITY.md): 2D mode, keyboard use, skip links, screen-reader announcements, reduced motion |
| Problem alignment | Every statement is a typed claim citing facts; code strikes claims that do not follow |

## Layout

`core/` schemas, ledger, templates, gate, receipt · `agents/` the five agents, loop, LLM routing, prompts ·
`app/` FastAPI and event bus · `sources/` official API · `rules/` Rules Pack · `vision/` detector, grid, redaction ·
`sim/` path check and the shared game engine · `kb/` knowledge base · `eval/` baseline, hallucination test, planted claims, ablation · `contracts/` event and scene
contracts · `blender/` 3D build scripts · `art/` GLBs and renders · `frontend/` web app · `governance/`
requirements register and traceability.

## Accessibility

Every page works with the keyboard: visible focus, labelled controls, dialogs that trap focus and close on Escape,
tabs with arrow keys, skip links to the main content. The report has a text table of every fact. The agents can be opened from buttons as well as the 3D stations. The world maps take arrow
keys and Enter and have a text building list; live updates are announced to screen readers. Animations and camera
flights respect the system "reduce motion" setting. `eslint-plugin-jsx-a11y` runs in CI.

## Limits

- Read-only: Proofstrike never taps, automates, overlays or reads the game's memory, and never asks for a game login.
- The hash chain proves the record was not changed after it was written. It does not prove the facts were right, or
  that whoever recorded them was honest.
- Path checks are approximate. They use Proofstrike's own A* model, not the game's troop AI.
- Rule values were read from the community wiki on 2026-12-04, not re-checked in game. Contested values (Clan Castle
  trigger radius, heroes in CWL while upgrading) use the cautious side and are labelled.
- Without an independent second model (`VERIFIER_API_KEY`, or a second local model) model-written claims stay
  disputed; they are never accepted on one model's word.
- The attack is planned in Proofstrike's own game model. Real units are named by role (`agents/roles.py`), with no claim
  of equal stats.
- Builder and Laboratory timers are typed in. Reading them from screenshots (OCR) is not built.
- The village planner does not model storage caps, and does not relax soft rules when a plan is infeasible.
- The detector is trained on 125 public screenshots of Town Hall 13 bases. That set does not label Archer Towers or
  Walls, so the detector cannot find them yet; they must be added by tapping or typed in.

## Credits

- Public detection datasets (CC BY 4.0): Hugging Face `keremberke/clash-of-clans-object-detection`, and the Roboflow
  Universe "find-this-base" set. Credit to their authors; they are used only for detector training.
- Starting detector weights: Ultralytics YOLO11n (AGPL-3.0), github.com/ultralytics/assets.
- All 3D models are original and built procedurally in Blender for this project. No game assets are used.
- Player data comes from the official Supercell developer API (developer.clashofclans.com), under Supercell's Fan
  Content Policy.

This material is unofficial and is not endorsed by Supercell. For more information see Supercell's Fan Content Policy:
www.supercell.com/fan-content-policy.
