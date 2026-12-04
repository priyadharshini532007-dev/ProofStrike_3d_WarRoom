"""tests_py/test_kb.py - REQ-MP-014/015: the manual index + sourced rules; unknown is reported, never invented."""
import json
import zipfile

from kb.knowledge import KnowledgeBase, slug
from rules import load_rules
from tests_py.test_api import client  # noqa: F401  (fixture)
from tools.build_kb import build, paragraphs

RULES = load_rules.load()


def _docx(tmp_path, lines):
    body = "".join(f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>" for t in lines)
    p = tmp_path / "m.docx"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="w"><w:body>{body}</w:body></w:document>')
    return p


def test_builder_finds_parts_chapters_topics_and_aspects(tmp_path):
    lines = paragraphs(_docx(tmp_path, ["Intro line", "PART 2 — BUILDINGS", "Chapter 6: Defensive Buildings", "Include:",
                                        "Cannon.", "Archer Tower.", "For every defense explain:", "Its range.", "What it attacks."]))
    idx = build(lines)
    c = idx["chapters"][0]
    assert idx["preamble"] == ["Intro line"]
    assert (c["id"], c["part"], c["title"]) == ("M-C06", 2, "Defensive Buildings")
    assert c["topics"] == ["Cannon", "Archer Tower"] and c["aspects"] == ["Its range", "What it attacks"]


def test_lookup_returns_the_sourced_rule_with_its_manual_section(tmp_path):
    idx = tmp_path / "i.json"
    idx.write_text(json.dumps({"source": {}, "preamble": [], "chapters": [
        {"id": "M-C06", "title": "Defensive Buildings", "topics": ["Cannon", "Monolith"], "aspects": ["Its range"]}]}))
    kb = KnowledgeBase(RULES, idx)
    r = kb.lookup("Cannon", "Its range")
    assert (r["status"], r["value"], r["rule_id"]) == ("confirmed", 9, "R-010") and r["sources"]
    assert r["manual_refs"][0]["id"] == "M-C06"
    t = kb.lookup("Archer Tower", "Whether it attacks ground, air, or both")
    assert t["value"] == "both" and t["rule_id"] == "R-011"
    m = kb.lookup("Air Defense", "max count", th=13)
    assert m["value"] == 4
    cov = kb.coverage()
    assert cov["sourced"] == 1 and cov["unknown"] == 1


def test_unknown_is_unknown():
    kb = KnowledgeBase(RULES, index_path=__import__("pathlib").Path("does-not-exist.json"))
    for subject, aspect in (("Monolith", "Its range"), ("Cannon", "Appearance"), ("Town Hall", "Its range")):
        r = kb.lookup(subject, aspect)
        assert r["status"] == "unknown" and r["value"] is None and r["reason"], (subject, aspect)
    assert slug("Air Defense.") == "air_defense"


def test_api(client):
    r = client.get("/api/kb")
    assert r.status_code == 200
    body = r.json()
    assert body["coverage"]["built"] and body["coverage"]["sourced"] > 0 and body["coverage"]["unknown"] > 0
    assert len(body["coverage"]["chapters"]) == 34
    look = client.get("/api/kb/lookup", params={"subject": "Inferno Tower", "aspect": "Its range"}).json()
    assert look["value"] == 9 and look["rule_id"] == "R-013"
    assert look["model"] is None or "not the real game's value" in look["model"]["note"]
