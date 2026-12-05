# Dataset, training, evaluation and performance

## Dataset and provenance
- Public sets under CC BY 4.0: Hugging Face `keremberke/clash-of-clans-object-detection` (see credits in the README),
  converted by `tools/import_coco.py`. Town Hall 13 only. Not committed to the repository.
- Split: train 88 images (3514 boxes), validation 24 (959), test 13 (515). Details: `data/hf_yolo/import_report.json`.
- `archer_tower` and `wall` are not labelled. Licences should be re-checked before redistribution (BLK-002).
- Versioning is by file hash: weights `59612dc0c5e76341`; the dataset itself has no version tag.

## Training
Current weights (2026-12-05): YOLO11n, 80 epochs at 960 px, batch 4, seed 44, deterministic, CPU:
`YOLO("models/yolo11n.pt").train(data="data/hf_yolo/data.yaml", epochs=80, imgsz=960, batch=4, device="cpu", seed=44,
deterministic=True)`. It replaced the earlier 640 px model only after scoring higher on the same test split.

Earlier weights: `python vision/train.py --data data/hf_yolo/data.yaml --base models/yolo11n.pt --epochs 30 --imgsz 640`
(YOLO11n, 30 epochs, batch 8, CPU). The run record `eval/results/train_run.json` was written
after the run because the script crashed at its final step on a path bug, since fixed.

## Test-split evaluation, current 960 px weights (13 images, 515 boxes)
Precision 0.97, recall 0.934, mAP50 0.974, mAP50-95 0.797 (validation split: mAP50 0.99). At the application's
confidence floor of 0.40, recall is 0.849 (`eval/results/detector.json`). Inference about 250 ms per image on CPU.
The 13 test images come from the same few villages as the training images (sequential screenshots; perceptual
hash distance 2-10 of 256 bits to the nearest training image, against a median of 4 within the training set), so
this measures recognition on villages it has seen from other screenshots, not on new bases.

## Test-split evaluation, earlier 640 px weights (measured 2026-12-05T06:22:38, 13 images)
Precision 0.28, recall 0.471, F1 0.351, mAP50 0.387, mAP50-95 0.277.
At the application's confidence floor of 0.40, recall was 0.305 over 515 boxes.

| Class | P | R | F1 | mAP50 | mAP50-95 |
|---|---|---|---|---|---|
| town_hall | 0.663 | 0.923 | 0.772 | 0.944 | 0.641 |
| inferno_tower | 0.271 | 1.0 | 0.427 | 0.755 | 0.537 |
| cannon | 0.393 | 0.846 | 0.537 | 0.705 | 0.522 |
| mortar | 0.295 | 0.894 | 0.444 | 0.592 | 0.472 |
| wizard_tower | 0.442 | 0.598 | 0.509 | 0.526 | 0.415 |
| hero_pad | 0.376 | 0.442 | 0.406 | 0.364 | 0.187 |
| x_bow | 0.247 | 0.327 | 0.281 | 0.265 | 0.192 |
| air_defense | 0.217 | 0.404 | 0.282 | 0.26 | 0.211 |
| eagle_artillery | 0.188 | 0.154 | 0.169 | 0.224 | 0.137 |
| bomb_tower | 0.19 | 0.346 | 0.246 | 0.195 | 0.154 |
| clan_castle | 0.325 | 0.154 | 0.209 | 0.125 | 0.073 |
| scattershot | 0.033 | 0.038 | 0.036 | 0.051 | 0.035 |
| air_sweeper | 0.0 | 0.0 | 0.0 | 0.032 | 0.018 |

Thirteen images are too few for a stable estimate. Latency per image on CPU: inference 164.9 ms,
preprocessing 6.5 ms, postprocessing 44.1 ms.

## Application performance
Windows 11, Intel64 Family 6 Model 186 Stepping 2, GenuineIntel, Python 3.13.5, CPU only. Reproduce with `python tools/benchmark.py`.

| Measurement | median ms | p95 ms | n |
|---|---|---|---|
| `analysis_run` | 6631 | - | 3 |
| `GET /api/health` | 4.71 | 5.91 | 50 |
| `GET /api/runs` | 5.63 | 6.83 | 50 |
| `GET /api/agents` | 125.57 | 145.48 | 20 |
| `ledger_verify` | 102.98 | 117.68 | 10 |
| `build_mode_6_upgrades` | 193.5 | 193.5 | 3 |
| `build_mode_40_upgrades` | 8.05 | 8.05 | 3 |

- Concurrency (real uvicorn, 16 threads, 320 reads): status counts {'200': 320},
  79 requests/s, median 170.5 ms, p95 506.6 ms.
- Process memory after three analysis runs with a scripted detector: 107 MB
  (real detector memory not measured).
- A live run on this machine with the real detector and no language model took 34.4 s (one run, R-20261205-0005).
- Frontend build: the 3D chunk is 1,025 kB (274 kB gzip), loaded only when a 3D view is opened.
- **Not measured:** language-model latency and cost, frame rate, database growth over time.
