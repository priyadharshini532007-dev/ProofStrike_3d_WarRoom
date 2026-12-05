"""
sim/engine.py - the Proofstrike game engine for the backend (REQ-MP-008, REQ-MP-012, REQ-MP-019).

In:   one request dict {"op": ..., ...} (ops in frontend/src/game/engine_cli.ts).
Out:  the engine's answer (dict). Raises EngineError with the engine's message when the op fails.
How:  runs sim/engine.mjs - the browser game's own sim.ts + catalog.ts bundled by frontend/scripts/build_engine.mjs -
      with Node, so the backend and the game share ONE implementation of the rules and the battle engine.
      One Node process is kept alive (`--serve`: a JSON line in, a JSON line out) and reused by every call, so a call
      costs the computation only, not a Node start-up. Calls are serialised with a lock; if the process dies or an op
      times out it is killed and the next call starts a fresh one. PROOFSTRIKE_ENGINE_ONESHOT=1 turns this off.
Every result is from the Proofstrike game model (original stats), an approximation of the genre, never presented as
the real game's numbers; callers keep the `note` the engine returns.
"""
from __future__ import annotations

import atexit
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "sim" / "engine.mjs"


class EngineError(RuntimeError):
    """The game engine failed or is not available."""
    pass


_lock = threading.Lock()
_proc: subprocess.Popen | None = None


def available() -> bool:
    """Whether the engine bundle and Node.js are present."""
    return BUNDLE.exists() and shutil.which("node") is not None


def _stop() -> None:
    global _proc
    if _proc is not None:
        try:
            _proc.kill()
        except OSError:
            pass
        _proc = None


atexit.register(_stop)


def _node() -> str:
    if not BUNDLE.exists():
        raise EngineError("sim/engine.mjs missing: run `npm run build:engine` in frontend/")
    node = shutil.which("node")
    if not node:
        raise EngineError("Node.js is not installed; the game engine runs on Node")
    return node


def _parse(op: str, text: str, err: str = "") -> dict:
    try:
        out = json.loads(text)
    except ValueError as exc:
        raise EngineError(f"engine op {op} gave no answer: {(err or text)[-300:]}") from exc
    if not out.get("ok"):
        raise EngineError(out.get("error") or "engine error")
    return out["result"]


def _oneshot(op: str, timeout: float, args: dict) -> dict:
    try:
        p = subprocess.run([_node(), str(BUNDLE)], input=json.dumps({"op": op, **args}), capture_output=True,  # noqa: S603 - fixed node + bundled script, no shell
                           text=True, encoding="utf-8", timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise EngineError(f"engine op {op} took longer than {timeout:.0f} s") from exc
    return _parse(op, p.stdout, p.stderr)


def call(op: str, timeout: float = 120.0, **args) -> dict:
    """Call one engine operation with JSON arguments in the long-lived Node process (or a one-shot process)."""
    if os.environ.get("PROOFSTRIKE_ENGINE_ONESHOT") == "1":
        return _oneshot(op, timeout, args)
    global _proc
    with _lock:
        if _proc is None or _proc.poll() is not None:
            _proc = subprocess.Popen([_node(), str(BUNDLE), "--serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,  # noqa: S603 - fixed node + bundled script, no shell
                                     stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1)
        proc = _proc
        reply: list[str] = []
        try:
            proc.stdin.write(json.dumps({"op": op, **args}) + "\n")
            proc.stdin.flush()
        except OSError as exc:
            _stop()
            raise EngineError(f"engine process stopped: {exc}") from exc
        reader = threading.Thread(target=lambda: reply.append(proc.stdout.readline()), daemon=True)
        reader.start()
        reader.join(timeout)
        if reader.is_alive() or not reply or not reply[0]:
            hung = reader.is_alive()
            _stop()                                    # hung or died: never reuse a process in an unknown state
            raise EngineError(f"engine op {op} took longer than {timeout:.0f} s" if hung
                              else f"engine op {op}: the engine process exited")
        return _parse(op, reply[0])
