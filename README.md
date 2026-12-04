# Proofstrike — No call reaches you unproven

> **This material is unofficial and is not endorsed by Supercell.**

Proofstrike is a read-only attack-planning assistant for a fantasy village attack game, built as a multi-agent AI
war room. Five agents run in a fixed order, and every statement they make is a typed claim that cites numbered facts.
Plain code recomputes each conclusion from those facts, and claims that do not follow are struck before the player
sees them.

| Agent | Role | Implementation |
|---|---|---|
| **Scout** | Screenshot → building facts on a 44×44 tile grid, range circles, threat list | `vision/detect.py` (YOLO), `vision/grid.py`, `vision/crosscheck.py`, `agents/scout.py` |
| **Battle Tactician** | Attack plan, only in 7 claim templates citing fact ids | `agents/tactician.py`, `agents/prompts/tactician.txt` |
| **Critic** | Objects only with evidence: rule recompute + A* hero path vs defence ranges | `agents/critic.py`, `sim/pathcheck.py` |
| **Chief Reviewer** | Code gate + second model from another provider + whole-plan check | `core/gate.py`, `core/templates.py`, `agents/verifier.py`, `agents/reviewer.py` |
| **Proof Ledger** | Append-only SHA-256 hash chain + SQLite, receipts, live Verify | `core/ledger.py`, `core/receipt.py`, `core/canonical.py` |

The 3D **Intelligence Command Centre** (Blender → GLB → React Three Fiber) shows each agent's station reacting live to
backend events, which come from `app/events.py` over Server-Sent Events.

## Run it

```powershell
pip install fastapi uvicorn pydantic jsonschema pyyaml numpy opencv-python httpx python-dotenv ultralytics pytest
copy .env.example .env        # fill in keys; never commit .env
python -m uvicorn app.main:app --port 8000
```

- Tests: `python -m pytest tests_py -q`
- Rules Pack: `python -m rules.load_rules`
- Planted false claims: `python eval/planted_test.py`
- Ablation: `python eval/ablation.py`
- Results slide: `python eval/make_slide.py`
- Read-only and secrets scan: `python tools/forbidden_scan.py`
- Event coverage: `python tools/event_coverage.py`
- Record a replay: `python tools/record_run.py`
- Tamper demo on a copy of the ledger: `python tools/tamper_demo.py`
- 3D build: `blender -b --factory-startup -P blender/run_all.py -- --stage w9`
- GLB checks: `node tools/glb_check.mjs`

## Layout

`core/` schemas, ledger, templates, gate, receipt · `agents/` the five agents, loop, LLM routing, prompts ·
`app/` FastAPI and event bus · `sources/` official API · `rules/` Rules Pack · `vision/` detector, grid, redaction ·
`sim/` path check · `eval/` baseline, hallucination test, planted claims, ablation · `contracts/` event and scene
contracts · `blender/` 3D build scripts · `art/` GLBs and renders · `frontend/` web app · `governance/`
requirements register and traceability.

## Limits

- Read-only: Proofstrike never taps, automates, overlays or reads the game's memory, and never asks for a game login.
- The hash chain proves the record was not changed after it was written. It does not prove the facts were right, or
  that whoever recorded them was honest.
- Path checks are approximate. They use Proofstrike's own A* model, not the game's troop AI.
- Rule values marked `provisional` in `rules/rules_pack.yaml` have not yet been checked against their source.

## Credits

- Public detection datasets (CC BY 4.0): Hugging Face `keremberke/clash-of-clans-object-detection`, and the Roboflow
  Universe "find-this-base" set. Credit to their authors; they are used only for detector training.
- All 3D models are original and built procedurally in Blender for this project. No game assets are used.
- Player data comes from the official Supercell developer API (developer.clashofclans.com), under Supercell's Fan
  Content Policy.

This material is unofficial and is not endorsed by Supercell. For more information see Supercell's Fan Content Policy:
www.supercell.com/fan-content-policy.
