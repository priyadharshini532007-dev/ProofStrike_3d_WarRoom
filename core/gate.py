"""
core/gate.py - the Chief Reviewer's code gate: claim checks, agreement matrix, whole-plan check, flip log
(REQ-REV-001/003/004/005/007).

In:   claims (core/schemas.Claim), the fact view for the run (ledger facts by id), the Rules Pack, the run's image hash,
      optional verifier votes, `now`.
Out:  Gate.judge(claim, vote) -> Verdict (V-xxx) - also used after EVERY agent as the claim gate;
      Gate.check_plan(claims, verdicts) -> plan issues; flips recorded through the on_flip callback (ledger
      kind "claim_flip").
Used by: agents/reviewer.py, agents/loop.py, eval/hallucination_test.py, eval/ablation.py.

Order of checks for one claim:
  1. template arguments well-formed          else struck
  2. every cited id exists                    else struck ("cites X which does not exist")
  3. no cited fact is stale                   else code_check "stale"     -> disputed
     (account facts older than 7 days; base facts from a different screenshot than this run's)
  4. no cited fact/rule is contested          else code_check "contested" -> disputed, safe side explained
  5. recompute the conclusion (core/templates.py)
Agreement matrix (the vote can never rescue a claim the code rejected - "votes count for nothing" on their own):
  code disagree                               -> struck
  code agree + vote supported                 -> accepted
  code agree + vote not_supported / cant_tell -> disputed
  code agree + no vote (verifier unavailable) -> disputed (accepted only when require_vote=False, ablation V3)
  not_checkable / contested / stale           -> disputed
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from core.canonical import hash_record
from core.ids import RunIds
from core.schemas import Claim, Verdict
from core.templates import Check, buildings, defence_ring, parse_args, recompute
from vision import grid as G

MAX_AGE = {"account.": timedelta(days=7), "war.": timedelta(hours=6), "cwl.": timedelta(hours=6)}


def _parse_ts(s) -> datetime:
    if isinstance(s, datetime):
        return s
    return datetime.fromisoformat(str(s).replace("Z", "+00:00"))


class Gate:
    """The claim gate: recomputes what each claim says from the facts and rules, then decides its verdict."""
    def __init__(self, facts: dict, rules, ids: RunIds, *, image_hash: str | None = None,
                 now: datetime | None = None, require_vote: bool = True,
                 on_flip: Callable[[dict], None] | None = None):
        self.facts, self.rules, self.ids = facts, rules, ids
        self.image_hash = image_hash
        self.now = now or datetime.now(UTC)
        self.require_vote = require_vote
        self.on_flip = on_flip
        self.history: dict[str, str] = {}
        self.flips: list[dict] = []

    # ------------------------------------------------------------ pre-checks

    def _stale(self, fid: str) -> str | None:
        f = self.facts[fid]
        if f["status"] == "stale":
            return f"{fid} is marked stale"
        for prefix, age in MAX_AGE.items():
            if f["kind"].startswith(prefix) and self.now - _parse_ts(f["fetched_at"]) > age:
                return f"{fid} was fetched {_parse_ts(f['fetched_at']):%Y-%m-%d %H:%M} (older than {age})"
        if fid.startswith("B-") and self.image_hash and f"image:{self.image_hash[:12]}" not in f["source"]:
            return f"{fid} comes from a different screenshot"
        return None

    def _contradicted(self, fid: str) -> str | None:
        """Two base facts of different classes on the same tiles cannot both be right."""
        d = self.facts[fid].get("detection")
        if not d or not d.get("tile"):
            return None
        for other in buildings(self.facts):
            o = other["detection"]
            if other["id"] == fid or o["cls"] == d["cls"]:
                continue
            a, b, n, m = d["tile"], o["tile"], d.get("size") or 1, o.get("size") or 1
            if a[0] < b[0] + m and b[0] < a[0] + n and a[1] < b[1] + m and b[1] < a[1] + n:
                return f"{fid} ({d['cls']}) overlaps {other['id']} ({o['cls']})"
        return None

    def precheck(self, claim: Claim) -> Check | None:
        """Checks that settle a claim before recomputing it: bad arguments, missing or uncited facts, unconfirmed facts."""
        try:
            a = parse_args(claim.template, claim.args)
        except Exception as exc:  # pydantic ValidationError
            return Check(f"{claim.template}(?)", None, "disagree", [], f"malformed claim: {exc.__class__.__name__}")
        used = set(claim.cites)
        for key in ("fact", "defense"):
            if hasattr(a, key):
                used.add(getattr(a, key))
        if claim.template == "rule_allows":
            used.discard(a.rule_id)                         # rules are checked against the pack itself
        missing = sorted(i for i in used if i not in self.facts)
        if missing:
            return Check(claim.template, None, "disagree", sorted(used), f"cites {', '.join(missing)} which does not exist")
        if claim.template == "opinion":
            return None
        stale = [r for r in (self._stale(i) for i in sorted(used)) if r]
        if stale:
            return Check(claim.template, None, "stale", sorted(used), "; ".join(stale))
        contested = sorted(i for i in used if self.facts[i]["status"] == "contested")
        if claim.template == "rule_allows":
            e = self.rules.entries.get(a.rule_id)
            if e and e["status"] == "contested":
                contested.append(a.rule_id)
        if contested:
            return Check(claim.template, None, "contested", sorted(used),
                         f"{', '.join(contested)} contested: sources disagree, safe side used")
        clash = [r for r in (self._contradicted(i) for i in sorted(used)) if r]
        if clash:
            return Check(claim.template, None, "contested", sorted(used), "contradictory facts: " + "; ".join(clash))
        return None

    # ------------------------------------------------------------ one claim

    def check(self, claim: Claim) -> Check:
        """Recompute a claim from the facts and rules and say whether the code agrees."""
        pre = self.precheck(claim)
        if pre is not None:
            if pre.template_expr == claim.template:      # fill a readable expression
                pre.template_expr = recompute(claim, self.facts, self.rules).template_expr
            return pre
        return recompute(claim, self.facts, self.rules)

    def decide(self, check: Check, vote: str | None) -> tuple[str, str]:
        """The verdict: struck when the code disagrees; accepted only when the code agrees and the independent vote
        supports it (or no vote is required); disputed otherwise, with the reason."""
        if check.code_check == "disagree":
            return "struck", check.reason
        if check.grey:
            return "disputed", "opinion, not verified"
        if check.code_check != "agree":
            return "disputed", check.reason
        if vote == "supported":
            return "accepted", check.reason
        if vote in ("not_supported", "cant_tell"):
            return "disputed", f"code agrees but the second verifier voted {vote}; held for the player"
        if self.require_vote:
            return "disputed", "code agrees; second verifier unavailable, so not accepted"
        return "accepted", check.reason + " (no second verifier in this variant)"

    def judge(self, claim: Claim, vote: str | None = None, provider: str | None = None,
              cause: str = "review") -> Verdict:
        """Judge one claim into a verdict with its reason, confidence and evidence."""
        chk = self.check(claim)
        result, reason = self.decide(chk, vote)
        if chk.notes:
            reason += " [" + "; ".join(chk.notes) + "]"
        v = Verdict(id=self.ids.next("V"), claim=claim.id, template_expr=chk.template_expr, recomputed=chk.recomputed,
                    code_check=chk.code_check, verifier_vote=vote, verifier_provider=provider, result=result,
                    reason=reason, checked_facts=chk.checked_facts)
        self._track(claim.id, result, cause)
        return v

    def _track(self, claim_id: str, result: str, cause: str) -> None:
        before = self.history.get(claim_id)
        if before is not None and before != result:
            flip = {"claim": claim_id, "from": before, "to": result, "cause": cause}
            self.flips.append(flip)
            if self.on_flip:
                self.on_flip(flip)
        self.history[claim_id] = result

    # ------------------------------------------------------------ whole plan (Layer 4)

    def check_plan(self, claims: list[Claim], verdicts: dict[str, Verdict]) -> list[dict]:
        """Problems only visible across claims. Currently: two routes in the same phase exposed to the same Inferno
        Tower (it would retarget between them), and two accepted claims contradicting each other."""
        issues = []
        infernos = [f for f in buildings(self.facts) if f["detection"]["cls"] == "inferno_tower"
                    and f["status"] in ("accepted", "confirmed")]
        routes = [c for c in claims if c.path_tiles and verdicts.get(c.id) and verdicts[c.id].result == "accepted"]
        by_phase: dict[int, list[Claim]] = {}
        for c in routes:
            by_phase.setdefault(int(c.args.get("phase", 0) or 0), []).append(c)
        for phase, group in sorted(by_phase.items()):
            for inf in infernos:
                ctr, r, mn, rid, _ = defence_ring(inf, self.rules)
                if r is None:
                    continue
                exposed = sorted({c.id for c in group if any(G.in_range(t, ctr, r, mn) for t in c.path_tiles)})
                if len(exposed) >= 2:
                    issues.append({"claims": exposed, "defense": inf["id"], "phase": phase,
                                   "reason": f"{len(exposed)} routes in phase {phase} are exposed to Inferno "
                                             f"{inf['id']} at the same time"})
        counts: dict[tuple, list[Claim]] = {}
        for c in claims:
            if c.template == "count" and verdicts.get(c.id) and verdicts[c.id].result == "accepted":
                counts.setdefault((c.args["cls"], c.args["zone"]), []).append(c)
        for key, group in counts.items():
            if len({c.args["n"] for c in group}) > 1:
                issues.append({"claims": sorted(c.id for c in group), "reason": f"accepted claims disagree on count{key}"})
        return issues

    def apply_plan_issues(self, issues: list[dict], verdicts: dict[str, Verdict]) -> list[Verdict]:
        """Accepted claims named by a plan issue become disputed (a new verdict each, flip logged)."""
        new = []
        for issue in issues:
            for cid in issue["claims"]:
                old = verdicts[cid]
                if old.result != "accepted":
                    continue
                v = old.model_copy(update={"id": self.ids.next("V"), "result": "disputed",
                                           "reason": f"whole-plan check: {issue['reason']}"})
                verdicts[cid] = v
                self._track(cid, "disputed", "whole-plan check")
                new.append(v)
        return new


def status_of(v: Verdict) -> str:
    """The verdict in the four public states: VERIFIED, REJECTED, NEEDS_REVIEW, INSUFFICIENT_EVIDENCE."""
    if v.result == "accepted":
        return "VERIFIED"
    if v.result == "struck":
        return "INSUFFICIENT_EVIDENCE" if "does not exist" in v.reason else "REJECTED"
    if v.code_check != "not_checkable" and not v.checked_facts:
        return "INSUFFICIENT_EVIDENCE"
    return "NEEDS_REVIEW"


def confidence_of(v: Verdict, facts: dict) -> float | None:
    """The weakest detector confidence among the base facts a verdict rests on; None when it rests on none."""
    confs = [facts[i]["detection"]["conf"] for i in v.checked_facts
             if i in facts and (facts[i].get("detection") or {}).get("conf") is not None]
    return round(min(confs), 3) if confs else None


def plan_hash(verdicts: dict[str, Verdict]) -> str:
    """One hash over every claim's verdict, so a receipt pins the exact set of decisions."""
    return hash_record(sorted((cid, v.result, v.id) for cid, v in verdicts.items()))
