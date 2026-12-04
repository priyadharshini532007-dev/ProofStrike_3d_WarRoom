"""Tests for tools/import_coco.py (REQ-DATA-001) and the Scout mapping of the imported classes."""
import json

import pytest

from agents.scout import ASSET_OF
from tools import import_coco as I


def _coco(tmp_path, split, files):
    d = tmp_path / "src" / split
    d.mkdir(parents=True)
    images, anns = [], []
    for i, f in enumerate(files):
        (d / f).write_bytes(b"x")
        images.append({"id": i, "file_name": f, "width": 100, "height": 200})
        anns.append({"image_id": i, "category_id": 1, "bbox": [10, 20, 30, 40]})
    (d / "_annotations.coco.json").write_text(json.dumps(
        {"images": images, "annotations": anns, "categories": [{"id": 0, "name": "x"}, {"id": 1, "name": "ad"}]}))


def test_convert_and_split_kept(tmp_path):
    _coco(tmp_path, "train", ["a_jpg.rf.aa11.jpg"])
    _coco(tmp_path, "valid", ["b_jpg.rf.bb22.jpg"])
    _coco(tmp_path, "test", ["c_jpg.rf.cc33.jpg"])
    rep = I.convert(tmp_path / "src", tmp_path / "out")
    line = (tmp_path / "out" / "train" / "labels" / "a_jpg.rf.aa11.txt").read_text().split()
    assert line == [str(I.CLASSES.index("air_defense")), "0.250000", "0.200000", "0.300000", "0.200000"]
    assert rep["splits"]["test"]["boxes"] == {"air_defense": 1}
    assert rep["not_labelled"] == ["archer_tower", "wall"]


def test_leak_refused(tmp_path):
    _coco(tmp_path, "train", ["a_jpg.rf.aa11.jpg"])
    _coco(tmp_path, "valid", ["a_jpg.rf.ff99.jpg"])          # same screenshot, other augmentation hash
    _coco(tmp_path, "test", ["c_jpg.rf.cc33.jpg"])
    with pytest.raises(SystemExit, match="split leaks"):
        I.convert(tmp_path / "src", tmp_path / "out")


def test_every_imported_class_has_a_scene_asset():
    assert all(c in ASSET_OF for c in I.CLASSES)
