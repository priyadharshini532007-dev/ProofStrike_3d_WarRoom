"""
agents/strategy.py - strategy generation, debate, verification, simulation, outcome evaluation and improvement for
one run (master prompt stages 5-10; REQ-MP-008, REQ-MP-018).

In:   the run's base facts (Scout), the Town Hall level, the game engine (sim/engine.py), the ledger's database.
Out:  plain dicts the loop turns into events: candidates, debate messages, decision, simulation result, outcome.
Who does what (display names in brackets):
  tactician [GRAND WARDEN]  generates the candidates (8 = 2 army styles x 4 sides) and proposes the best-predicted one
  critic    [GUARDIAN]      challenges the proposal with evidence (defence cover numbers) and runs the simulation
  reviewer  [SENTINEL]      verifies the chosen army fits army space and spell space before it is simulated
  ledger    [MINER]         stores the outcome and the estimator update
The estimator: predicted destruction % = w . [1, is_air, side_cover/100, mean_cover/100, defences/10, housing/100],
clamped 0-100. It starts knowing nothing (w = [50, 0, 0, 0, 0, 0]) and learns by online least squares (normalised LMS) from every
simulated outcome and every real outcome reported through the API. Its mean absolute error is kept so you can see
whether it improves. All battle numbers are from the Proofstrike game model (original stats), not the real game.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime

from sim import engine as E

LR = 0.5
W0 = [50.0, 0.0, 0.0, 0.0, 0.0, 0.0]

SQL = """
CREATE TABLE IF NOT EXISTS strategy_model (id INTEGER PRIMARY KEY CHECK (id = 1), weights TEXT NOT NULL, n INTEGER NOT NULL,
    abs_error_sum REAL NOT NULL, updated_at TEXT);
CREATE TABLE IF NOT EXISTS outcomes (seq INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, run_id TEXT, source TEXT NOT NULL,
    style TEXT, side TEXT, features TEXT NOT NULL, predicted_pct REAL NOT NULL, actual_pct REAL NOT NULL, actual_stars INTEGER,
    abs_error REAL NOT NULL);
"""


def features(c: dict) -> list[float]:
    return [1.0, 1.0 if c["style"] == "air" else 0.0, c["side_cover"] / 100, c["mean_cover"] / 100, c["defences"] / 10,
            c["housing"] / 100]


class Estimator:
    def __init__(self, db):
        self.db = db
        db.executescript(SQL)
        db.commit()

    def state(self) -> dict:
        r = self.db.execute("SELECT weights, n, abs_error_sum FROM strategy_model WHERE id=1").fetchone()
        if not r:
            return {"weights": list(W0), "n": 0, "mae": None}
        return {"weights": json.loads(r[0]), "n": r[1], "mae": round(r[2] / r[1], 2) if r[1] else None}

    def predict(self, c: dict, w: list | None = None) -> float:
        w = w or self.state()["weights"]
        return round(max(0.0, min(100.0, sum(a * b for a, b in zip(w, features(c))))), 1)

    def learn(self, c: dict, actual_pct: float, actual_stars: int | None, *, run_id: str | None, source: str) -> dict:
        st = self.state()
        x = features(c)
        pred = self.predict(c, st["weights"])
        err = actual_pct - pred
        norm = 1.0 + sum(v * v for v in x)
        w = [wi + LR * err * xi / norm for wi, xi in zip(st["weights"], x)]
        n = st["n"] + 1
        abs_sum = (st["mae"] or 0) * st["n"] + abs(err)
        now = datetime.now(UTC).isoformat()
        self.db.execute("INSERT INTO strategy_model(id, weights, n, abs_error_sum, updated_at) VALUES (1,?,?,?,?) "
                        "ON CONFLICT(id) DO UPDATE SET weights=excluded.weights, n=excluded.n, "
                        "abs_error_sum=excluded.abs_error_sum, updated_at=excluded.updated_at",
                        (json.dumps(w), n, abs_sum, now))
        self.db.execute("INSERT INTO outcomes(ts, run_id, source, style, side, features, predicted_pct, actual_pct, actual_stars, abs_error)"
                        " VALUES (?,?,?,?,?,?,?,?,?,?)", (now, run_id, source, c.get("style"), c.get("side"), json.dumps(x),
                                                           pred, actual_pct, actual_stars, abs(err)))
        self.db.commit()
        after = self.state()
        return {"predicted_pct": pred, "actual_pct": actual_pct, "abs_error": round(abs(err), 1),
                "model_before": {"n": st["n"], "mae": st["mae"], "weights": [round(v, 3) for v in st["weights"]]},
                "model_after": {"n": after["n"], "mae": after["mae"], "weights": [round(v, 3) for v in after["weights"]]},
                "prediction_now": self.predict(c, after["weights"])}

    def recent(self, limit: int = 50) -> list[dict]:
        rows = self.db.execute("SELECT ts, run_id, source, style, side, predicted_pct, actual_pct, actual_stars, abs_error "
                               "FROM outcomes ORDER BY seq DESC LIMIT ?", (limit,)).fetchall()
        keys = ("ts", "run_id", "source", "style", "side", "predicted_pct", "actual_pct", "actual_stars", "abs_error")
        return [dict(zip(keys, r)) for r in rows]


def base_from_facts(facts: list[dict], th: int) -> dict:
    """Scout's B- facts -> the game model's base (sim/engine.py from_facts)."""
    rows = []
    for f in facts:
        det = f.get("detection") or {}
        if isinstance(det, str):
            det = json.loads(det)
        if f.get("status") == "unknown":
            continue
        rows.append({"id": f["id"], "cls": det.get("cls") or f.get("subject"), "tile": det.get("tile"), "conf": det.get("conf")})
    return E.call("from_facts", facts=rows, th=th)


AIR_UNITS = ("glider", "wyrm")          # flying attackers in the Proofstrike game model (agents/roles.py)


def generate(base: dict, hall: int, est: Estimator) -> tuple[list[dict], dict]:
    feats = E.call("candidate_features", defender=base, hall=hall)
    # an "air" army with no air unit unlocked (low hall levels) is really a ranged ground army: never offer it as air
    cands = [c for c in feats["candidates"]
             if c["style"] != "air" or any((c.get("army") or {}).get("troops", {}).get(u) for u in AIR_UNITS)]
    out = [{**c, "predicted_pct": est.predict(c)} for c in cands]
    out.sort(key=lambda c: (-c["predicted_pct"], c["side_cover"]))
    for i, c in enumerate(out, 1):
        c["rank"] = i
    return out, feats["limits"]


def debate(cands: list[dict]) -> tuple[dict, list[dict]]:
    """GRAND WARDEN proposes the top candidate; GUARDIAN challenges it if the same army style has a weaker side
    (less defence cover) - evidence is the cover number; GRAND WARDEN revises once to that side."""
    msgs = []
    pick = cands[0]
    msgs.append({"from": "tactician", "to": "critic", "kind": "proposal",
                 "text": f"{pick['style']} army from the {pick['side']}: predicted {pick['predicted_pct']}% "
                         f"(defence cover there {pick['side_cover']} dps)."})
    same = [c for c in cands if c["style"] == pick["style"]]
    weakest = min(same, key=lambda c: c["side_cover"])
    if weakest["side"] != pick["side"] and weakest["side_cover"] < pick["side_cover"] * 0.85:
        msgs.append({"from": "critic", "to": "tactician", "kind": "challenge",
                     "text": f"The {weakest['side']} side has {weakest['side_cover']} dps of {pick['style']} cover against "
                             f"{pick['side_cover']} on the {pick['side']}; attack the weaker side."})
        pick = weakest
        msgs.append({"from": "tactician", "to": "critic", "kind": "revision",
                     "text": f"Revised: {pick['style']} army from the {pick['side']} (predicted {pick['predicted_pct']}%)."})
    else:
        msgs.append({"from": "critic", "to": "tactician", "kind": "approval",
                     "text": f"No weaker {pick['style']} side: the {pick['side']} has the lowest cover "
                             f"({pick['side_cover']} dps) within 15%."})
    return pick, msgs


def verify(pick: dict, limits: dict) -> dict:
    checks = {"housing": pick["housing"], "housing_limit": limits["housing"],
              "spell_space": pick["spell_space"], "spell_limit": limits["spellSpace"], "steps": len(pick["steps"])}
    problems = []
    if pick["housing"] > limits["housing"]:
        problems.append(f"army needs {pick['housing']} space, only {limits['housing']} available")
    if pick["spell_space"] > limits["spellSpace"]:
        problems.append(f"spells need {pick['spell_space']} space, only {limits['spellSpace']} available")
    if not pick["steps"]:
        problems.append("the plan deploys nothing")
    return {"result": "rejected" if problems else "approved", "checks": checks,
            "reason": "; ".join(problems) if problems else "army and spells fit the available space; the plan deploys units"}


def simulate(base: dict, pick: dict) -> dict:
    return E.call("simulate", defender=base, army=pick["army"], steps=pick["steps"])
