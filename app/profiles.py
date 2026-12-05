"""
app/profiles.py - local profiles, signed sessions, access control and the server-side simulation worlds
(REQ-MP-010, REQ-MP-011, REQ-MP-012, REQ-MP-019, REQ-MP-021).

Profiles: a display name, a local passphrase (at least MIN_PASSPHRASE characters, stored only as a salted scrypt
hash) and, optionally, a player tag used ONLY as a non-sensitive reference id. No game passwords, no e-mail, no
one-time codes, no game login: Proofstrike never asks for or stores any game account credential. Wrong passphrases
are throttled per profile (MAX_FAILURES a minute). A profile made before passphrases existed cannot be signed in to
over the web: its owner sets the passphrase on the computer that runs Proofstrike (tools/set_passphrase.py).
Sessions: an HttpOnly, SameSite=Strict cookie "ps_session" = "<profile id>.<generation>.<issued unix time>.<HMAC-SHA256>"
signed with PROOFSTRIKE_SECRET from .env, or a random key generated once into store/session.key (git-ignored). Sessions
expire after SESSION_DAYS; signing out bumps the profile's generation, which ends every session it had on every
device. require_profile() is the access-control dependency for every endpoint that reads or changes private data.

Worlds: a profile's player world and opponent worlds, each the game engine's Base (sim/engine.py), stored here.
Every action is a state transition through the game engine: placements are explained FIRST (validity, effect,
alternatives, agent opinions, verdict, confidence) and that rationale is written to the Proof Ledger (kind
"decision") before the action runs; the action and its result follow (kind "world") citing the rationale's hash.
Endpoints (all under /api):
  GET  /profiles                      local profiles (id, name)               POST /session {name, passphrase, player_tag?} | {profile_id, passphrase}
  GET  /session                       the signed-in profile (401 if none)    DELETE /session (signs out everywhere)
  GET  /worlds                        my worlds                               POST /worlds {name, role, source, hall?, style?, run_id?}
  GET  /worlds/{id}                   state + cover + army limits             POST /worlds/{id}/explain {kind, x, y}
  POST /worlds/{id}/actions           {type: place|move|upgrade|remove, ...}  POST /worlds/{a}/attack/{d}
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from agents import strategy as ST
from app.ownership import require_owner
from sim import engine as E

SESSION_DAYS = 14
COOKIE = "ps_session"
TAG_RE = re.compile(r"^#[0289PYLQGRJCUV]{3,12}$")
SQL = """
CREATE TABLE IF NOT EXISTS profiles (id TEXT PRIMARY KEY, name TEXT NOT NULL, player_tag TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS worlds (id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL,
    source TEXT NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL, created_unix REAL NOT NULL, updated_at TEXT NOT NULL);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def load_secret(store_dir: Path) -> bytes:
    """The HMAC key for session cookies: PROOFSTRIKE_SECRET when set, else a random key kept in store/session.key."""
    env = os.environ.get("PROOFSTRIKE_SECRET")
    if env:
        return env.encode()
    p = Path(store_dir) / "session.key"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(secrets.token_hex(32), encoding="utf-8")
    return p.read_text(encoding="utf-8").strip().encode()


MIN_PASSPHRASE = 8
MAX_FAILURES = 5                       # wrong passphrases per profile in one minute before sign-in is paused


def hash_passphrase(passphrase: str, salt: bytes | None = None) -> str:
    """scrypt with a random salt: the passphrase itself is never stored, logged or written to the ledger."""
    salt = salt or secrets.token_bytes(16)
    return f"{salt.hex()}${hashlib.scrypt(passphrase.encode(), salt=salt, n=2**14, r=8, p=1).hex()}"


def check_passphrase(passphrase: str, stored: str) -> bool:
    """Constant-time check of a passphrase against its stored scrypt hash."""
    return hmac.compare_digest(hash_passphrase(passphrase, bytes.fromhex(stored.split("$", 1)[0])), stored)


def set_passphrase(db, pid: str, passphrase: str) -> bool:
    """Store a new passphrase hash for a profile and sign out all of its sessions; False when there is no such profile.

    Only tools/set_passphrase.py calls this, on the computer that runs Proofstrike: the web sign-in never sets the
    passphrase of an existing profile, so a profile made before passphrases existed cannot be claimed over the network
    (docs/SECURITY_AUDIT.md, finding 12).
    """
    if len(passphrase) < MIN_PASSPHRASE:
        raise ValueError(f"a passphrase needs at least {MIN_PASSPHRASE} characters")
    cur = db.execute("UPDATE profiles SET pass_hash=?, session_gen = session_gen + 1 WHERE id=?",
                     (hash_passphrase(passphrase), pid))
    db.commit()
    return cur.rowcount == 1


def sign(secret: bytes, profile_id: str, issued: int | None = None, generation: int = 0) -> str:
    """A session token "<profile>.<generation>.<issued>.<HMAC>"; bumping the generation revokes every older token."""
    issued = int(issued if issued is not None else time.time())
    msg = f"{profile_id}.{generation}.{issued}"
    return f"{msg}.{hmac.new(secret, msg.encode(), hashlib.sha256).hexdigest()}"


def unsign(secret: bytes, token: str) -> tuple[str, int] | None:
    """(profile id, session generation) of a genuine, unexpired token, else None."""
    try:
        pid, generation, issued, mac = token.rsplit(".", 3)
    except (ValueError, AttributeError):
        return None
    good = hmac.new(secret, f"{pid}.{generation}.{issued}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(good, mac):
        return None
    if not issued.isdigit() or not generation.isdigit() or time.time() - int(issued) > SESSION_DAYS * 86400:
        return None
    return pid, int(generation)


class SessionReq(BaseModel):
    """Sign in to a profile by id, or create one with a name (a passphrase for this app only, never a game login)."""
    name: str | None = Field(None, min_length=1, max_length=40)
    player_tag: str | None = None
    profile_id: str | None = None
    passphrase: str = Field("", max_length=128)


class WorldReq(BaseModel):
    """A new simulation world: a starter base, a saved plan or a finished run's base."""
    name: str = Field(..., min_length=1, max_length=40)
    role: str = Field(..., pattern="^(player|opponent)$")
    source: str = Field("starter", pattern="^(starter|plan|run)$")
    hall: int = Field(2, ge=1, le=5)
    style: str = Field("balanced", pattern="^(balanced|anti-air|anti-ground)$")
    run_id: str | None = None
    th: int = Field(13, ge=9, le=17)          # Town Hall level of the analysed base (source run)


class PlaceReq(BaseModel):
    """Where to place a building in a world, for the explanation shown before it is placed."""
    kind: str
    x: int
    y: int


class ActionReq(BaseModel):
    """One action in a world (place, move, upgrade or remove a building)."""
    type: str = Field(..., pattern="^(place|move|upgrade|remove)$")
    kind: str | None = None
    x: int | None = None
    y: int | None = None
    rot: int = 0
    id: str | None = None


def judge_place(exp: dict, est: ST.Estimator | None = None) -> dict:
    """Turn the engine's explain_place numbers into a verdict, the agents' opinions and a confidence."""
    if not exp.get("valid"):
        return {"verdict": "invalid", "confidence": 1.0, "reason": exp.get("reason"),
                "opinions": {"reviewer": f"Not allowed: {exp.get('reason')}."}}
    b, a = exp["before"], exp["after"]
    bb, ab = b["attack"]["best"], a["attack"]["best"]
    delta = (ab["pct"] - bb["pct"]) if bb and ab else 0
    dstars = (ab["stars"] - bb["stars"]) if bb and ab else 0
    pairs = {(x["style"], x["side"]): x["pct"] for x in b["attack"]["spread"]}
    moved = [y["pct"] - pairs.get((y["style"], y["side"]), y["pct"]) for y in a["attack"]["spread"]]
    if dstars < 0 or delta <= -2:
        verdict = "good"
    elif dstars > 0 or delta >= 2:
        verdict = "bad"
    else:
        verdict = "neutral"
    agree = [m for m in moved if (m < 0 if verdict == "good" else m > 0 if verdict == "bad" else abs(m) < 2)]
    conf = round(len(agree) / len(moved), 2) if moved else None
    best_alt = min(exp["alternatives"], key=lambda x: (x["attack"]["stars"], x["attack"]["pct"]) if x["attack"] else (9, 999),
                   default=None)
    opinions = {
        "scout": f"Weakest ground side cover {b['cover']['weakest_ground']} -> {a['cover']['weakest_ground']} dps; "
                 f"air {b['cover']['weakest_air']} -> {a['cover']['weakest_air']} dps.",
        "tactician": (f"Best reference attack before: {bb['style']} from the {bb['side']}, {bb['stars']} stars {bb['pct']}%; "
                      f"after: {ab['style']} from the {ab['side']}, {ab['stars']} stars {ab['pct']}%.") if bb and ab else "No attack possible.",
        "critic": f"{sum(1 for m in moved if m < 0)} of {len(moved)} reference attacks do less damage, "
                  f"{sum(1 for m in moved if m > 0)} do more.",
        "reviewer": f"Valid placement. Verdict {verdict}: best attack {'+' if delta >= 0 else ''}{delta} points, "
                    f"{'+' if dstars >= 0 else ''}{dstars} stars.",
        "ledger": "This rationale is written to the Proof Ledger before the building is placed.",
    }
    if best_alt and best_alt["attack"] and ab and (best_alt["attack"]["stars"], best_alt["attack"]["pct"]) < (ab["stars"], ab["pct"]):
        opinions["tactician"] += f" ({best_alt['x']},{best_alt['y']}) would hold the best attack to {best_alt['attack']['stars']} stars {best_alt['attack']['pct']}%."
    return {"verdict": verdict, "confidence": conf, "delta_pct": delta, "delta_stars": dstars, "opinions": opinions,
            "confidence_basis": "share of the 8 reference attacks (2 armies x 4 sides) that moved the same way as the verdict"}


WORLD_COLS = ("id", "profile_id", "name", "role", "source", "state", "created_at", "created_unix", "updated_at")
PROFILE_COLS = ("id", "name", "player_tag", "created_at")


class ProfileStore:
    """Profiles, passphrases, sessions and worlds in the ledger's database. The routes in make_router only call these."""

    def __init__(self, ledger, store_dir: Path):
        self.ledger, self.db = ledger, ledger.db
        self.db.executescript(SQL)
        columns = {r["name"] for r in self.db.execute("PRAGMA table_info(profiles)")}
        if "pass_hash" not in columns:
            self.db.execute("ALTER TABLE profiles ADD COLUMN pass_hash TEXT")           # profiles made before passphrases
        if "session_gen" not in columns:
            self.db.execute("ALTER TABLE profiles ADD COLUMN session_gen INTEGER NOT NULL DEFAULT 0")
        self.db.commit()
        self.failures: dict[str, deque] = defaultdict(deque)
        self.secret = load_secret(store_dir)
        self.est = ST.Estimator(self.db)

    # ---------------------------------------------------------------- sessions
    def current(self, request: Request) -> dict | None:
        """The signed-in profile for a request, or None (missing, forged, expired or revoked cookie)."""
        token = unsign(self.secret, request.cookies.get(COOKIE, ""))
        if not token:
            return None
        r = self.db.execute("SELECT id, name, player_tag, created_at FROM profiles WHERE id=? AND session_gen=?", token).fetchone()
        return dict(zip(PROFILE_COLS, r)) if r else None              # signed out since: refused

    def require_profile(self, request: Request) -> dict:
        """The signed-in profile, or 401: used as a FastAPI dependency on every route that reads or changes data."""
        p = self.current(request)
        if not p:
            raise HTTPException(401, "sign in with a local profile first (POST /api/session)")
        return p

    def by_id(self, pid: str) -> dict:
        """A profile by id, or 404."""
        return dict(zip(PROFILE_COLS, self.db.execute("SELECT id, name, player_tag, created_at FROM profiles WHERE id=?",
                                                      (pid,)).fetchone()))

    def listing(self) -> list[dict]:
        """Profiles for the sign-in list: names only, never player tags or passphrase data."""
        rows = self.db.execute("SELECT id, name, created_at, pass_hash FROM profiles ORDER BY created_at").fetchall()
        return [{"id": r[0], "name": r[1], "created_at": r[2], "has_passphrase": bool(r[3])} for r in rows]

    @staticmethod
    def long_enough(passphrase: str) -> str:
        """Hash a new passphrase after checking its length (422 when too short)."""
        if len(passphrase) < MIN_PASSPHRASE:
            raise HTTPException(422, f"choose a passphrase of at least {MIN_PASSPHRASE} characters "
                                     "(for this app only: never your game password)")
        return hash_passphrase(passphrase)

    def authenticate(self, pid: str, passphrase: str) -> None:
        """Check a profile's passphrase, throttling repeated failures.

        A profile made before passphrases existed is refused rather than handed to whoever signs in first: its owner
        sets the passphrase on the computer that runs Proofstrike (tools/set_passphrase.py).
        """
        r = self.db.execute("SELECT pass_hash FROM profiles WHERE id=?", (pid,)).fetchone()
        if not r:
            raise HTTPException(404, "unknown profile")
        if not r[0]:
            raise HTTPException(403, "this profile was made before passphrases existed: set its passphrase on the "
                                     f"computer that runs Proofstrike with: python -m tools.set_passphrase {pid}")
        recent, now = self.failures[pid], time.monotonic()
        while recent and now - recent[0] > 60:
            recent.popleft()
        if len(recent) >= MAX_FAILURES:
            raise HTTPException(429, "too many wrong passphrases: wait a minute", headers={"Retry-After": "60"})
        if not check_passphrase(passphrase, r[0]):
            recent.append(now)
            raise HTTPException(401, "wrong passphrase")
        recent.clear()

    def create(self, req: SessionReq) -> str:
        """Create a profile with a hashed passphrase and return its id."""
        if not req.name or not req.name.strip():
            raise HTTPException(422, "a profile needs a name")
        tag = (req.player_tag or "").strip().upper() or None
        if tag and not TAG_RE.match(tag):
            raise HTTPException(422, "player tag must look like #2PP (letters 0289PYLQGRJCUV); it is only a reference")
        stored = self.long_enough(req.passphrase)
        pid = f"P-{uuid.uuid4().hex[:10]}"
        body = {"id": pid, "name": req.name.strip(), "player_tag": tag, "created_at": _now()}
        self.db.execute("INSERT INTO profiles(id, name, player_tag, created_at, pass_hash) VALUES (?,?,?,?,?)",
                        (pid, body["name"], tag, body["created_at"], stored))
        self.db.commit()
        self.ledger.append("profile", body, ref=pid)
        return pid

    def sign_in(self, req: SessionReq, request: Request, response: Response) -> dict:
        """Sign in (or create a profile) and set the HttpOnly, SameSite=Strict session cookie."""
        if req.profile_id:
            self.authenticate(req.profile_id, req.passphrase)
            pid = req.profile_id
        else:
            pid = self.create(req)
        secure = request.url.scheme == "https" or os.environ.get("PROOFSTRIKE_SECURE_COOKIES") == "1"   # Secure behind HTTPS
        gen = self.db.execute("SELECT session_gen FROM profiles WHERE id=?", (pid,)).fetchone()[0]
        response.set_cookie(COOKIE, sign(self.secret, pid, generation=gen), httponly=True, samesite="strict", secure=secure,
                            max_age=SESSION_DAYS * 86400)
        return {"profile": self.by_id(pid)}

    def sign_out(self, request: Request, response: Response) -> dict:
        """Sign out on every device: a copied or stolen cookie stops working too."""
        p = self.current(request)
        if p:
            self.db.execute("UPDATE profiles SET session_gen = session_gen + 1 WHERE id=?", (p["id"],))
            self.db.commit()
        response.delete_cookie(COOKIE)
        return {"ok": True}

    # ---------------------------------------------------------------- worlds
    def load_world(self, wid: str, prof: dict) -> dict:
        """A world the profile owns, or 404 (other profiles' worlds are not revealed)."""
        r = self.db.execute(f"SELECT {', '.join(WORLD_COLS)} FROM worlds WHERE id=?", (wid,)).fetchone()  # noqa: S608 - fixed column names
        if not r:
            raise HTTPException(404, "unknown world")
        w = dict(zip(WORLD_COLS, r))
        if w["profile_id"] != prof["id"]:
            raise HTTPException(403, "this world belongs to another profile")
        w["state"] = json.loads(w["state"])
        w["now"] = round(time.time() - w["created_unix"], 1)          # game clock: seconds since the world was made
        return w

    def save(self, w: dict) -> None:
        """Store a world's new state."""
        self.db.execute("UPDATE worlds SET state=?, updated_at=? WHERE id=?", (json.dumps(w["state"]), _now(), w["id"]))
        self.db.commit()

    @staticmethod
    def summary(w: dict) -> dict:
        """The short form of a world shown in lists: name, role, source, hall level and building count."""
        b = w["state"]
        return {"id": w["id"], "name": w["name"], "role": w["role"], "source": w["source"], "updated_at": w["updated_at"],
                "buildings": len(b["buildings"]), "hall": next((x["level"] for x in b["buildings"] if x["kind"] == "hall"), None)}

    def worlds(self, prof: dict) -> dict:
        """The profile's worlds, oldest first."""
        rows = self.db.execute("SELECT id FROM worlds WHERE profile_id=? ORDER BY created_at", (prof["id"],)).fetchall()
        return {"worlds": [self.summary(self.load_world(r[0], prof)) for r in rows]}

    def _base(self, req: WorldReq, prof: dict) -> tuple[dict, str | None]:
        if req.source == "starter":
            return E.call("starter")["base"], None
        if req.source == "plan":
            r = E.call("plan_base", hall=req.hall, style=req.style)
            return r["base"], r["note"]
        if not req.run_id:
            raise HTTPException(422, "source run needs run_id")
        require_owner(self.ledger, req.run_id, prof)
        facts = self.ledger.facts(req.run_id, prefix="B-")
        if not facts:
            raise HTTPException(404, "that run has no base facts")
        r = ST.base_from_facts(facts, req.th)
        return r["base"], r["note"]

    def create_world(self, req: WorldReq, prof: dict) -> dict:
        """Create a world from a starter base, a plan or a finished run's base."""
        base, note = self._base(req, prof)
        base["owner"] = "player" if req.role == "player" else "rival"
        if req.role == "player" and req.source != "starter":
            base["gold"], base["mana"] = max(base.get("gold", 0), 3000), max(base.get("mana", 0), 3000)
        wid, now = f"W-{uuid.uuid4().hex[:10]}", _now()
        self.db.execute("INSERT INTO worlds(id, profile_id, name, role, source, state, created_at, created_unix, updated_at) "
                        "VALUES (?,?,?,?,?,?,?,?,?)", (wid, prof["id"], req.name, req.role, req.source, json.dumps(base), now,
                                                       time.time(), now))
        self.db.commit()
        line = self.ledger.append("world", {"world": wid, "profile": prof["id"],
                                            "created": {"role": req.role, "source": req.source, "hall": req.hall, "run_id": req.run_id},
                                            "buildings": len(base["buildings"])}, ref=wid)
        return {"world": self.summary(self.load_world(wid, prof)), "note": note, "ledger_hash": line["hash"]}

    def world(self, wid: str, prof: dict) -> dict:
        """One world with its full state."""
        w = self.load_world(wid, prof)
        return {**self.summary(w), "now": w["now"], "base": w["state"], "cover": E.call("cover", base=w["state"]),
                "limits": E.call("limits", base=w["state"], now=w["now"])["limits"],
                "note": "Proofstrike game model (original rules and stats)."}

    def explain(self, wid: str, req: PlaceReq, prof: dict) -> dict:
        """Explain a placement before it happens: what it covers and what the game model says about it."""
        w = self.load_world(wid, prof)
        exp = E.call("explain_place", base=w["state"], kind=req.kind, x=req.x, y=req.y, now=w["now"])
        return {"explanation": exp, **judge_place(exp, self.est)}

    def act(self, wid: str, req: ActionReq, prof: dict) -> dict:
        """Apply one action to a world; a placement is explained first and its decision recorded in the ledger."""
        w = self.load_world(wid, prof)
        rationale, decision_hash = None, None
        if req.type == "place":
            if req.kind is None or req.x is None or req.y is None:
                raise HTTPException(422, "place needs kind, x, y")
            rationale = self.explain(wid, PlaceReq(kind=req.kind, x=req.x, y=req.y), prof)
            line = self.ledger.append("decision", {"world": wid, "profile": prof["id"], "action": req.model_dump(),
                                                   "verdict": rationale["verdict"], "confidence": rationale["confidence"],
                                                   "opinions": rationale["opinions"]}, ref=wid)       # rationale FIRST
            decision_hash = line["hash"]
        r = E.call("apply", base=w["state"], action=req.model_dump(), now=w["now"])
        line = self.ledger.append("world", {"world": wid, "action": req.model_dump(), "ok": r["ok"], "reason": r.get("reason"),
                                            "decision_hash": decision_hash}, ref=wid)
        if r["ok"]:
            w["state"] = r["base"]
            self.save(w)
        return {"ok": r["ok"], "reason": r.get("reason"), "rationale": rationale, "decision_hash": decision_hash,
                "ledger_hash": line["hash"], "world": self.summary(w)}

    def attack(self, aid: str, did: str, prof: dict) -> dict:
        """Simulate an attack from one of the profile's worlds on another in the game model."""
        a, d = self.load_world(aid, prof), self.load_world(did, prof)
        limits = E.call("limits", base=a["state"], now=a["now"])["limits"]
        feats = E.call("candidate_features", defender=d["state"], limits=limits)
        cands = sorted(({**c, "predicted_pct": self.est.predict(c)} for c in feats["candidates"]),
                       key=lambda c: (-c["predicted_pct"], c["side_cover"]))
        if not cands:
            raise HTTPException(422, "the attacking world cannot field an army")
        for i, c in enumerate(cands, 1):
            c["rank"] = i
        pick, msgs = ST.debate(cands)
        ver = ST.verify(pick, limits)
        line = self.ledger.append("decision", {"attack": {"from": aid, "to": did}, "profile": prof["id"],
                                               "pick": {k: pick[k] for k in ("style", "side", "predicted_pct")},
                                               "debate": msgs, "verification": ver}, ref=did)      # rationale FIRST
        if ver["result"] != "approved":
            return {"ok": False, "reason": ver["reason"], "debate": msgs, "decision_hash": line["hash"]}
        sim = ST.simulate(d["state"], pick)
        o = self.est.learn(pick, sim["pct"], sim["stars"], run_id=None, source="simulation")
        res = self.ledger.append("world", {"attack": {"from": aid, "to": did}, "result": {k: sim[k] for k in ("stars", "pct", "time_s")},
                                           "predicted_pct": o["predicted_pct"], "decision_hash": line["hash"]}, ref=did)
        return {"ok": True, "pick": {k: pick[k] for k in ("style", "side", "predicted_pct", "side_cover", "housing", "spell_space")},
                "candidates": [{k: c[k] for k in ("rank", "style", "side", "predicted_pct", "side_cover")} for c in cands],
                "debate": msgs, "verification": ver, "simulation": sim, "outcome": o, "steps": pick["steps"][:400],
                "army": pick["army"], "decision_hash": line["hash"], "ledger_hash": res["hash"]}


def make_router(ledger, store_dir: Path) -> tuple[APIRouter, callable]:
    """The /api routes for profiles, sessions and worlds, and the sign-in check every other router uses."""
    store = ProfileStore(ledger, store_dir)
    router = APIRouter()
    signed_in = Depends(store.require_profile)

    @router.get("/profiles")
    def profiles():
        return {"profiles": store.listing()}

    @router.post("/session")
    def login(req: SessionReq, request: Request, response: Response):
        return store.sign_in(req, request, response)

    @router.get("/session")
    def session(request: Request):
        p = store.current(request)
        if not p:
            raise HTTPException(401, "not signed in")
        return {"profile": p}

    @router.delete("/session")
    def logout(request: Request, response: Response):
        return store.sign_out(request, response)

    @router.get("/worlds")
    def worlds(prof: dict = signed_in):
        return store.worlds(prof)

    @router.post("/worlds")
    def create_world(req: WorldReq, prof: dict = signed_in):
        return store.create_world(req, prof)

    @router.get("/worlds/{wid}")
    def get_world(wid: str, prof: dict = signed_in):
        return store.world(wid, prof)

    @router.post("/worlds/{wid}/explain")
    def explain(wid: str, req: PlaceReq, prof: dict = signed_in):
        return store.explain(wid, req, prof)

    @router.post("/worlds/{wid}/actions")
    def act(wid: str, req: ActionReq, prof: dict = signed_in):
        return store.act(wid, req, prof)

    @router.post("/worlds/{aid}/attack/{did}")
    def attack(aid: str, did: str, prof: dict = signed_in):
        return store.attack(aid, did, prof)

    return router, store.require_profile
