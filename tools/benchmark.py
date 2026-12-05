"""
tools/benchmark.py - measure what Proofstrike actually does on this machine and write eval/results/benchmark.json.

In:   models/detector.pt and data/hf_yolo (when present); the app itself with a scripted model (no network, no keys).
Out:  detector precision / recall / mAP@50 / mAP@50-95 (all and per class) and inference time per image on the test
      split; API response times; one whole analysis run; Build Mode scheduling time; ledger verification time.
Run:  python tools/benchmark.py
The analysis run uses the test double for the language model, so it measures Proofstrike's own work, not LLM latency.
Only measured numbers are written; a part that cannot run is recorded with the reason.
"""
import json
import os
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "eval" / "results" / "benchmark.json"
os.environ.setdefault("PROOFSTRIKE_ALLOWED_HOSTS", "testserver")     # the in-process test client's host name


def _ms(fn, n: int) -> dict:
    t = []
    for _ in range(n):
        a = time.perf_counter()
        fn()
        t.append((time.perf_counter() - a) * 1000)
    t.sort()
    return {"n": n, "median_ms": round(statistics.median(t), 2), "p95_ms": round(t[max(0, int(n * 0.95) - 1)], 2)}


def detector() -> dict:
    weights, data = ROOT / "models" / "detector.pt", ROOT / "data" / "hf_yolo" / "data.yaml"
    if not weights.exists() or not data.exists():
        return {"measured": False, "reason": "models/detector.pt or data/hf_yolo/data.yaml is missing"}
    from ultralytics import YOLO
    model = YOLO(str(weights))
    size = int(model.overrides.get("imgsz", 640))           # the image size the weights were trained at
    with tempfile.TemporaryDirectory() as tmp:
        r = model.val(data=str(data), split="test", imgsz=size, device="cpu", plots=False, verbose=False,
                      project=tmp, name="val", workers=0)
        names = r.names
        per = {names[c]: {"precision": round(float(p), 3), "recall": round(float(rc), 3),
                          "f1": round(float(2 * p * rc / (p + rc)) if p + rc else 0.0, 3),
                          "mAP50": round(float(a50), 3), "mAP50_95": round(float(a), 3)}
               for c, p, rc, a50, a in zip(r.box.ap_class_index, r.box.p, r.box.r, r.box.ap50, r.box.ap)}
        mp, mr = float(r.box.mp), float(r.box.mr)
        return {"measured": True, "split": "test", "imgsz": size, "images": len(list((ROOT / "data" / "hf_yolo" / "test" / "images").iterdir())),
                "precision": round(mp, 3), "recall": round(mr, 3), "f1": round(2 * mp * mr / (mp + mr) if mp + mr else 0.0, 3),
                "mAP50": round(float(r.box.map50), 3), "mAP50_95": round(float(r.box.map), 3),
                "ms_per_image": {k: round(float(v), 1) for k, v in r.speed.items()}, "per_class": per}


def concurrency(app, workers: int = 16, requests: int = 320) -> dict:
    """The same app behind a real uvicorn server on a free local port, read by `workers` threads at once."""
    import socket
    import threading
    from collections import Counter
    from concurrent.futures import ThreadPoolExecutor

    import httpx
    import uvicorn

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    os.environ["PROOFSTRIKE_ALLOWED_HOSTS"] = "testserver"
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="critical"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    paths = ("/api/runs", "/api/health", "/api/runs/{run}", "/api/runs/{run}/events")
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"Host": "testserver"}, timeout=60) as c:
        c.post("/api/session", json={"name": "bench", "passphrase": "test-passphrase"}).raise_for_status()
        run = c.get("/api/runs").json()["runs"][0]["run_id"]

        def one(i: int):
            a = time.perf_counter()
            try:
                code = str(c.get(paths[i % len(paths)].format(run=run)).status_code)
            except httpx.HTTPError as exc:
                code = exc.__class__.__name__
            return code, (time.perf_counter() - a) * 1000

        started = time.perf_counter()
        with ThreadPoolExecutor(workers) as pool:
            done = list(pool.map(one, range(requests)))
        wall = time.perf_counter() - started
    server.should_exit = True
    thread.join(10)
    t = sorted(ms for _, ms in done)
    return {"workers": workers, "requests": requests, "status_counts": dict(Counter(c for c, _ in done)),
            "requests_per_s": round(requests / wall), "median_ms": round(statistics.median(t), 1),
            "p95_ms": round(t[int(requests * 0.95) - 1], 1), "reads": list(paths)}


def memory() -> dict:
    try:
        import psutil
    except ImportError:
        return {"measured": False, "reason": "psutil is not installed"}
    return {"measured": True, "rss_mb_after_analysis_runs": round(psutil.Process().memory_info().rss / 2**20)}


def application() -> dict:
    from fastapi.testclient import TestClient

    from agents import economy as EC
    from app.main import create_app
    from tests_py.fake_llm import FakeLLM
    from tests_py.test_api import FakeDetector, start

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        app = create_app(Path(tmp), llm=FakeLLM(), detector_factory=FakeDetector)
        with TestClient(app) as c:
            if c.post("/api/session", json={"name": "bench", "passphrase": "test-passphrase"}).status_code != 200:
                raise RuntimeError("could not sign in to the benchmark app")
            runs: list[float] = []
            for _ in range(3):
                a = time.perf_counter()
                _, s = start(c)
                runs.append((time.perf_counter() - a) * 1000)
                if s["run"]["status"] != "finished":
                    raise RuntimeError(f"benchmark run did not finish: {s['run']}")
            out = {"analysis_run": {"n": 3, "median_ms": round(statistics.median(runs)),
                                    "note": "scripted model and detector: Proofstrike's own time, no LLM latency"},
                   "GET /api/health": _ms(lambda: c.get("/api/health"), 50),
                   "GET /api/runs": _ms(lambda: c.get("/api/runs"), 50),
                   "GET /api/agents": _ms(lambda: c.get("/api/agents"), 20),
                   "ledger_verify": {**_ms(app.state.ledger.verify, 10), "lines": app.state.ledger.seq}}
            out["concurrency"] = concurrency(app)
            out["memory"] = memory()
            items = [EC.Item(str(i), f"u{i}", "hero" if i % 3 == 0 else "building", 5 + i, 1 + i % 5) for i in range(40)]
            wars = [{"label": "war", "start_h": 24, "end_h": 48}]
            for n in (EC.EXACT_LIMIT, 40):
                v = EC.Village(builders=[0, 0, 0, 0, 0], wars=wars, items=items[:n])
                out[f"build_mode_{n}_upgrades"] = _ms(lambda v=v: EC.plan_village(v), 3)
            app.state.ledger.close()
        return out


def main() -> None:
    result = {"measured_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "machine": f"{platform.system()} {platform.release()}, "
              f"{platform.processor()}, Python {platform.python_version()}, CPU only"}
    for name, fn in (("application", application), ("detector", detector)):
        try:
            result[name] = fn()
        except Exception as exc:  # noqa: BLE001 - record why a part could not be measured
            result[name] = {"measured": False, "reason": f"{exc.__class__.__name__}: {exc}"[:400]}
    OUT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
