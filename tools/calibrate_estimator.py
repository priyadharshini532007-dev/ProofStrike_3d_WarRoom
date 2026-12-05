"""
tools/calibrate_estimator.py - give the strategy estimator (agents/strategy.py) a measured starting point instead of
"knows nothing", and measure it on layouts it was not fitted on.

In:   data/hf_yolo labels (train for fitting; valid + test held out), vision/grid.py to place them on the grid, the
      game engine (sim/engine.py) to build each base at hall levels 1-5 and simulate every candidate attack.
Out:  agents/estimator_prior.json (weights + where they came from) and eval/results/estimator_calibration.json
      (held-out mean absolute error of the old start, of always guessing the mean, and of the fitted prior, and how
      often the top-ranked candidate is the best simulated one).
Run:  python tools/calibrate_estimator.py        (about 7 minutes on a laptop CPU; Node.js needed)
The "actual" numbers are the Proofstrike game model's simulations, not real battles; the estimator keeps learning from
every run and from real results reported through the API.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agents import strategy as ST  # noqa: E402
from agents.scout import asset_of  # noqa: E402
from rules import load_rules  # noqa: E402
from sim import engine as E  # noqa: E402
from tools.calibrate_grid import load  # noqa: E402
from vision import grid as G  # noqa: E402

OUT = ROOT / "eval" / "results" / "estimator_calibration.json"


def outcomes(split: str, names: dict, sizes: dict) -> list[dict]:
    rows = []
    for image, dets in load(split, names):
        fit = G.auto_fit(dets, sizes)
        if fit is None or fit.score < G.FIT_MIN:
            continue
        facts = [{"id": f"B-{i:03d}", "cls": d["cls"], "tile": list(G.place(d["box_px"], sizes[d["cls"]], fit, d["cls"]))}
                 for i, d in enumerate(dets)]
        for th in (13, 14, 15, 16, 17):
            world = E.call("from_facts", facts=facts, th=th)
            cands = E.call("candidate_features", defender=world["base"], hall=world["hall"])["candidates"]
            for c in cands:
                if c["style"] == "air" and not any((c.get("army") or {}).get("troops", {}).get(u) for u in ST.AIR_UNITS):
                    continue
                r = ST.simulate(world["base"], ST.funnel(c))
                rows.append({"group": f"{image.name}@{th}", "x": ST.features(c), "pct": r["pct"]})
    return rows


def mae(w, rows) -> float:
    x, y = np.array([r["x"] for r in rows]), np.array([r["pct"] for r in rows])
    return round(float(np.abs(np.clip(x @ np.asarray(w), 0, 100) - y).mean()), 2)


def ranking(w, rows) -> dict:
    groups = defaultdict(list)
    for r in rows:
        groups[r["group"]].append(r)
    best = regret = 0
    for g in groups.values():
        top = max(g, key=lambda r: float(np.clip(np.array(r["x"]) @ np.asarray(w), 0, 100)))
        most = max(r["pct"] for r in g)
        best += top["pct"] == most
        regret += most - top["pct"]
    return {"bases": len(groups), "top_pick_is_best_simulated": best, "mean_regret_points": round(regret / len(groups), 2)}


def main() -> None:
    names = json.loads((ROOT / "data" / "hf_yolo" / "data.yaml").read_text(encoding="utf-8"))["names"]
    rules = load_rules.load()
    sizes = {c: int(rules.footprint_of(asset_of(c))[0] or 3) for c in names.values()}
    train = outcomes("train", names, sizes)
    held = outcomes("valid", names, sizes) + outcomes("test", names, sizes)
    x, y = np.array([r["x"] for r in train]), np.array([r["pct"] for r in train])
    w = [round(float(v), 4) for v in np.linalg.lstsq(x, y, rcond=None)[0]]
    ST.PRIOR.write_text(json.dumps({"weights": w, "features": ST.FEATURES,
                                    "fitted_on": f"{len(train)} simulated attacks on data/hf_yolo train layouts, halls 1-5",
                                    "tool": "tools/calibrate_estimator.py"}, indent=1) + "\n", encoding="utf-8")
    old = [50.0, 0, 0, 0, 0, 0]
    result = {"train_outcomes": len(train), "held_out_outcomes": len(held),
              "held_out_mae_points": {"old_start_50_percent": mae(old, held), "always_the_training_mean": mae(
                  [float(y.mean()), 0, 0, 0, 0, 0], held), "fitted_prior": mae(w, held)},
              "held_out_ranking": ranking(w, held), "weights": w,
              "limit": "actual = Proofstrike game-model simulations of the labelled layouts, not real battles"}
    OUT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
