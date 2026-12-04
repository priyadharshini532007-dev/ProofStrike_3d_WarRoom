"""tools/register_update_20261204.py - one-off: records the 2026-12-04 backend build in governance/requirements.json
with evidence (87/87 tests, planted 20/20, forbidden scan clean, 18/18 events, recorded replay)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
p = ROOT / "governance" / "requirements.json"
r = json.loads(p.read_text(encoding="utf-8"))
E = "governance/evidence/backend/"
V = {
 "REQ-CORE-001": ["core/schemas.py", E + "pytest.txt"],
 "REQ-LED-001": ["tests_py/test_ledger.py::test_sqlite_stores_every_record_kind"],
 "REQ-LED-002": ["tests_py/test_ledger.py::test_chain_links"],
 "REQ-LED-003": ["tests_py/test_ledger.py::test_verify_ok_and_tamper", "tests_py/test_api.py::test_run_and_verify"],
 "REQ-LED-005": ["tools/tamper_demo.py", "tests_py/test_ledger.py::test_tamper_copy"],
 "REQ-LED-006": ["core/receipt.py", "tests_py/test_ledger.py::test_receipt_roundtrip_and_tamper"],
 "REQ-SRC-001": ["sources/account.py", "tests_py/test_player_source.py (mocked API)"],
 "REQ-SRC-002": ["tests_py/test_account.py::test_verify_player_token (mocked API)"],
 "REQ-SRC-003": ["tests_py/test_account.py::test_war_and_cwl_facts", "tests_py/test_account.py::test_private_warlog"],
 "REQ-RULE-002": ["tests_py/test_rules_pack.py::test_contested"],
 "REQ-RULE-003": ["tests_py/test_rules_pack.py::test_hash_and_staleness"],
 "REQ-SCOUT-002": ["vision/grid.py", "tests_py/test_grid.py::test_place_with_known_fit"],
 "REQ-SCOUT-003": ["tests_py/test_scout.py::test_thresholds"],
 "REQ-SCOUT-004": ["app/corrections.py", "tests_py/test_api.py::test_correction"],
 "REQ-SCOUT-005": ["tests_py/test_grid.py::test_ranges"],
 "REQ-SCOUT-008": ["tests_py/test_scout.py::test_count_check"],
 "REQ-SCOUT-009": ["tests_py/test_grid.py::test_fit_and_fallback"],
 "REQ-SCOUT-010": ["tests_py/test_api.py::test_correction_kinds"],
 "REQ-SCOUT-011": ["tests_py/test_scout.py::test_threat_claims"],
 "REQ-SCOUT-012": ["tests_py/test_scout.py::test_image_hash"],
 "REQ-DATA-003": ["vision/redact.py", "tests_py/test_redact.py"],
 "REQ-TPL-001": ["core/templates.py", "tests_py/test_templates.py::test_closed_set"],
 "REQ-TPL-002": ["tests_py/test_templates.py::test_recompute_each"],
 "REQ-TPL-003": ["tests_py/test_templates.py::test_opinion_and_hidden_risk"],
 "REQ-TPL-004": ["tests_py/test_templates.py::test_planted_wrong_conclusion", E + "planted.json (20/20 struck)"],
 "REQ-TAC-002": ["agents/tactician.py (path_tiles)", "tests_py/test_critic.py"],
 "REQ-TAC-003": ["agents/prompts/tactician.txt", "tests_py/test_tactician.py::test_prompt_file_loaded"],
 "REQ-TAC-004": ["tests_py/test_loop.py::test_revision"],
 "REQ-CRIT-001": ["agents/critic.py", "tests_py/test_critic.py"],
 "REQ-CRIT-002": ["sim/pathcheck.py", "tests_py/test_pathing.py"],
 "REQ-CRIT-003": ["tests_py/test_pathing.py::test_deterministic"],
 "REQ-REV-001": ["core/gate.py", "tests_py/test_gate.py"],
 "REQ-REV-003": ["tests_py/test_gate.py::test_agreement_matrix"],
 "REQ-REV-004": ["tests_py/test_gate.py::test_stale_and_contested", "tests_py/test_gate.py::test_missing_fact_struck"],
 "REQ-REV-005": ["tests_py/test_gate.py::test_whole_plan"],
 "REQ-REV-006": ["tests_py/test_reviewer.py::test_wording_cannot_flip"],
 "REQ-REV-007": ["tests_py/test_gate.py::test_flip_logged"],
 "REQ-LOOP-001": ["agents/loop.py", "tests_py/test_loop.py::test_loop"],
 "REQ-LOOP-002": ["tests_py/test_loop.py::test_error"],
 "REQ-LOOP-003": ["tests_py/test_loop.py::test_bad_json_retry_then_fail_safe"],
 "REQ-LLM-001": ["agents/llm.py", "tests_py/test_llm.py", E + "ollama_tactician_smoke.txt (live local model)"],
 "REQ-EVT-002": ["app/events.py", "tests_py/test_events.py::test_ledger_before_emit", E + "event_coverage.txt"],
 "REQ-EVT-003": ["tests_py/test_events.py::test_sse_format", "tests_py/test_events.py::test_sse_stream_live_catchup_and_heartbeat"],
 "REQ-EVT-004": ["tests_py/test_events.py::test_seq_gap_free_and_after"],
 "REQ-EVT-006": ["tools/event_coverage.py", E + "event_coverage.txt (18/18)"],
 "REQ-EVT-007": ["tools/record_run.py", "fixtures/replay/R-20261204-0001.json (216 events, contract-valid, chain ok)"],
 "REQ-EVAL-003": ["eval/planted_claims.json", "eval/planted_test.py", E + "planted.json (20/20)"],
 "REQ-SAFE-001": ["tools/forbidden_scan.py", E + "forbidden_scan.txt"],
 "REQ-SAFE-006": ["tools/forbidden_scan.py", E + "forbidden_scan.txt"],
}
I = {
 "REQ-SRC-004": "cache fallback with age verified (test_cache_fallback); automatic renewal of the IP-bound developer key NOT BUILT",
 "REQ-RULE-001": "loader + checks verified; 17 game values provisional until a person checks them at the source (BLK-006)",
 "REQ-DATA-001": "tools/data_report.py + vision/prelabel.py done; the ~300 labelled screenshots do not exist yet (BLK-002)",
 "REQ-DATA-002": "tools/split_by_base.py done and tested; no data to freeze yet (BLK-002)",
 "REQ-SCOUT-006": "vision/crosscheck.py done, downgrade-only verified in test_scout; needs a vision model key (BLK-003)",
 "REQ-SCOUT-007": "thresholds verified; tuning 0.75/0.40 on a validation split needs data (BLK-002)",
 "REQ-EVAL-002": "eval/hallucination_test.py collect/score done; needs the frozen test set + two labellers",
 "REQ-EVAL-004": "eval/ablation.py done: planted caught V0 0/20, V1 0/20, V2-V4 20/20; false-per-100 column needs labels",
 "REQ-EVAL-005": "eval/detector_eval.py done and tested on synthetic labels; needs frozen split + weights (BLK-002)",
 "REQ-EVAL-006": "agreement computed by split_by_base --agreement and hallucination_test --score; no labels yet",
 "REQ-EVAL-007": "eval/make_slide.py done; prints 'not measured yet' for missing numbers",
 "REQ-APP-001": "app/main.py all routes + tests_py/test_api.py; /village and /live are stretch and return 501 NOT BUILT",
 "REQ-SAFE-005": "README.md has the disclaimer and CC BY credits; web-app smoke test not written yet",
 "REQ-SAFE-004": "limits in README.md and GET /api/about; web-app About panel not written yet",
}
B = {"REQ-SCOUT-001": "BLK-002: detector code (vision/detect.py, vision/train.py) ready; no labelled data or weights",
     "REQ-TAC-001": "typed-claims-only verified (test_tactician) and live with local Ollama; Groq key missing (BLK-003)",
     "REQ-REV-002": "verifier + independence rule verified with mocks; needs a second-provider key (BLK-003)",
     "REQ-EVAL-001": "eval/baseline_chatbot.py done; fair baseline needs the Tactician's Groq model (BLK-003)"}
for q in r["requirements"]:
    i = q["id"]
    if i in V:
        q["status"], q["evidence"] = "verified", sorted(set((q.get("evidence") or []) + V[i]))
    elif i in I:
        q["status"], q["note"] = "implemented", I[i]
    elif i in B:
        q["status"], q["note"] = "blocked", B[i]
if not any(b["id"] == "BLK-006" for b in r["blockers"]):
    r["blockers"].append({"id": "BLK-006", "title": "Rules Pack game values not checked at their source",
                          "affects": ["REQ-RULE-001", "REQ-CRIT-002", "REQ-SCOUT-005"],
                          "detail": "2026-12-04: clashofclans.fandom.com returned HTTP 402 on every page. 17 values are "
                                    "provisional (read: null); every verdict that uses one is labelled.",
                          "needs": "A person checks each value in game or on the wiki, fills in 'read', sets confirmed",
                          "status": "open"})
p.write_text(json.dumps(r, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
from collections import Counter  # noqa: E402 - one-off script, path set up above

print(Counter(x["status"] for x in r["requirements"]))
