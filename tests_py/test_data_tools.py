"""tests_py/test_data_tools.py - REQ-DATA-001/002 tooling on a tiny synthetic label set (no real data needed)."""
from pathlib import Path

from tools import data_report
from tools import split_by_base as S


def write(p: Path, text: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def test_data_report_counts(tmp_path):
    write(tmp_path / "classes.txt", "cannon\nair_defense\n")
    write(tmp_path / "a.txt", "0 0.5 0.5 0.1 0.1\n1 0.2 0.2 0.1 0.1\n")
    write(tmp_path / "b.txt", "0 0.4 0.4 0.1 0.1\n")
    write(tmp_path / "meta.csv", "image,base_id,th,scenery\na.png,b1,14,classic\nb.png,b2,13,winter\n")
    r = data_report.report(tmp_path, min_images=300)
    assert r["images"] == 2 and r["boxes_per_class"] == {"cannon": 2, "air_defense": 1}
    assert r["per_town_hall"] == {"14": 1, "13": 1} and r["meets_target"] is False


def test_split_is_by_base():
    rows = [{"image": f"{b}_{i}.png", "base_id": b} for b in "abcdefghij" for i in range(3)]
    test = S.choose_test_bases(rows, 0.2)
    assert len(test) == 2 and test == S.choose_test_bases(rows, 0.2)      # deterministic
    train = {r["base_id"] for r in rows if r["base_id"] not in test}
    assert not (train & test)


def test_agreement(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    write(a / "x.txt", "0 0.5 0.5 0.2 0.2\n1 0.1 0.1 0.05 0.05\n")
    write(b / "x.txt", "0 0.51 0.5 0.2 0.2\n2 0.1 0.1 0.05 0.05\n")
    r = S.agreement(a, b)
    assert r["boxes_compared"] == 2 and r["matched"] == 1 and r["agreement"] == 0.5
