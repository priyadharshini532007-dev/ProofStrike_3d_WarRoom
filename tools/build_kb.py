"""
tools/build_kb.py - the project manual (DOCX) -> kb/manual_index.json, the structured index the knowledge base
serves (REQ-MP-014).

In:   the manual .docx (a writing brief: parts, chapters, the topics each chapter must explain and the aspects asked
      for every topic). Usage: python tools/build_kb.py "<path to manual.docx>" [--out kb/manual_index.json]
Out:  {source: {file, sha256, built_at, paragraphs}, preamble: [...], chapters: [{id, part, part_title, chapter, title,
      topics, aspects, notes}]}. Section ids look like M-C06 (chapter 6); topics keep their order.
The manual states WHAT must be explained, not the game's values; values come from the sourced Rules Pack
(rules/rules_pack.yaml) through kb/knowledge.py, and anything without a sourced value is reported as unknown.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PART_RE = re.compile(r"^PART\s+(\d+)\s*[—-]\s*(.+)$")
CHAP_RE = re.compile(r"^Chapter\s+(\d+):\s*(.+)$")
TOPIC_INTRO = re.compile(r"^(Explain( individually)?|Include|Show [^:]*of|Explain the relationship[^:]*):$", re.I)
ASPECT_INTRO = re.compile(r"^For (each|every)\b[^:]*(explain|include|provide)?[^:]*:$", re.I)


def paragraphs(docx: Path) -> list[str]:
    xml = zipfile.ZipFile(docx).read("word/document.xml").decode("utf-8")
    out = []
    for p in re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S):
        t = "".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, flags=re.S))
        t = re.sub(r"\s+", " ", t.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")).strip()
        if t:
            out.append(t)
    return out


def clean(item: str) -> str:
    return item.rstrip(".").strip()


def build(lines: list[str]) -> dict:
    preamble, chapters = [], []
    part, part_title, cur, mode = None, None, None, None
    for line in lines:
        m = PART_RE.match(line)
        if m:
            part, part_title, cur, mode = int(m.group(1)), m.group(2).strip(), None, None
            continue
        m = CHAP_RE.match(line)
        if m:
            cur = {"id": f"M-C{int(m.group(1)):02d}", "part": part, "part_title": part_title, "chapter": int(m.group(1)),
                   "title": m.group(2).strip(), "topics": [], "aspects": [], "notes": []}
            chapters.append(cur)
            mode = None
            continue
        if cur is None:
            preamble.append(line)
            continue
        if ASPECT_INTRO.match(line):
            mode = "aspects"
        elif TOPIC_INTRO.match(line):
            mode = "topics"
        elif line.endswith(":"):              # any other list ("Cover:", "Teach:", ...) lists topics too
            mode = "topics"
            cur["notes"].append(line)
        elif mode in ("topics", "aspects") and len(line) <= 120:
            cur[mode].append(clean(line))
        else:
            cur["notes"].append(line)
            mode = None if len(line) > 120 else mode
    return {"preamble": preamble, "chapters": chapters}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("docx", type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "kb" / "manual_index.json")
    a = ap.parse_args(argv)
    lines = paragraphs(a.docx)
    idx = build(lines)
    idx = {"source": {"file": a.docx.name, "sha256": hashlib.sha256(a.docx.read_bytes()).hexdigest(),
                      "built_at": datetime.now(UTC).isoformat(timespec="seconds"), "paragraphs": len(lines)},
           **idx}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(idx, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(idx['chapters'])} chapters, {sum(len(c['topics']) for c in idx['chapters'])} topics -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
