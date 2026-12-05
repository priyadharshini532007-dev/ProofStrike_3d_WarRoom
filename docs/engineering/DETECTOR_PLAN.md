# Closing the Detector Gap (Archer Towers and Walls)

Measured results and provenance: [../DATASET_AND_PERFORMANCE.md](../DATASET_AND_PERFORMANCE.md).

Current limit: the detector is trained on 125 Town Hall 13 screenshots (88 train, 24 validation, 13 test) that do not label Archer Towers or Walls.

## Plan
1. **Label** 40 to 60 more screenshots with the two missing classes (tools: Roboflow or Label Studio, export YOLO format).
2. **Merge** the new labels with `data/hf_yolo` and keep a fixed validation split.
3. **Retrain**: `python vision/train.py --data data/hf_yolo/data.yaml --base models/yolo11n.pt --epochs 50 --imgsz 640`
4. **Evaluate**: `python eval/detector_eval.py --data data/hf_yolo/data.yaml`
5. **Record** per-class precision and recall in `docs/RESULTS.md` and update the README Limits section.

Until then, the manual tap or type fallback keeps the product usable.
