"""tests_py/test_detector_eval.py - REQ-EVAL-005 maths on a hand-made label/prediction pair."""
from pathlib import Path

from eval.detector_eval import evaluate


def test_precision_recall(tmp_path):
    lab, pred = tmp_path / "l", tmp_path / "p"
    lab.mkdir(); pred.mkdir()
    (lab / "a.txt").write_text("0 0.5 0.5 0.2 0.2\n1 0.2 0.2 0.1 0.1\n1 0.8 0.8 0.1 0.1\n")
    (pred / "a.txt").write_text("0 0.5 0.5 0.2 0.2 0.9\n1 0.2 0.2 0.1 0.1 0.8\n1 0.5 0.1 0.1 0.1 0.7\n"
                                "1 0.8 0.8 0.1 0.1 0.2\n")       # last one is below 0.40: ignored
    r = evaluate(lab, pred, ["cannon", "air_defense"], {"a": "winter"})
    assert r["per_class"]["cannon"] == {"precision": 1.0, "recall": 1.0, "n_ground_truth": 1, "n_predicted": 1}
    ad = r["per_class"]["air_defense"]
    assert ad["precision"] == 0.5 and ad["recall"] == 0.5 and r["weakest_class"] == "air_defense"
    assert r["per_scenery"]["winter"] == {"recall": 2 / 3, "n": 3}
