"""
vision/prelabel.py - Grounding DINO pre-labels for Label Studio (REQ-DATA-001). People correct every box.

In:   data/raw/*.png|jpg (already redacted by vision/redact.py), text prompts per class.
Out:  data/prelabels/<stem>.json in Label Studio "predictions" format, model_version "grounding-dino-tiny".
Used by: the labelling session (import into Label Studio). Pre-labels are never training labels until a person
         has confirmed them in Label Studio.

Needs the 'transformers' package and the IDEA-Research/grounding-dino-tiny weights (downloaded on first use).
If they are not installed, the script stops with a clear message instead of producing fake boxes.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPTS = {"town_hall": "large central castle building", "archer_tower": "wooden archer tower",
           "cannon": "cannon", "air_defense": "anti-air rocket tower", "inferno_tower": "flame tower",
           "wall": "stone wall segment", "mortar": "mortar pit", "other_building": "building"}
MODEL_ID = "IDEA-Research/grounding-dino-tiny"


def load_model():
    """Load the zero-shot detector used to pre-label screenshots for review (offline tool)."""
    try:
        import torch  # noqa: F401
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor
    except ImportError as exc:
        raise SystemExit("prelabel needs 'transformers' (pip install transformers); not installed - "
                         "label by hand in Label Studio instead") from exc
    return AutoProcessor.from_pretrained(MODEL_ID), AutoModelForZeroShotObjectDetection.from_pretrained(MODEL_ID)


def prelabel(image_path: Path, processor, model, box_thr=0.3, text_thr=0.25) -> dict:
    """Pre-label one screenshot: boxes and labels for a person to check, never used as ground truth unreviewed."""
    import torch
    from PIL import Image
    img = Image.open(image_path).convert("RGB")
    text = ". ".join(PROMPTS.values()) + "."
    inputs = processor(images=img, text=text, return_tensors="pt")
    with torch.no_grad():
        out = model(**inputs)
    res = processor.post_process_grounded_object_detection(out, inputs.input_ids, threshold=box_thr,
                                                           text_threshold=text_thr, target_sizes=[img.size[::-1]])[0]
    phrase_to_cls = {v: k for k, v in PROMPTS.items()}
    results = []
    W, H = img.size
    for box, score, label in zip(res["boxes"].tolist(), res["scores"].tolist(), res["labels"]):
        cls = phrase_to_cls.get(label, "unknown")
        x0, y0, x1, y1 = box
        results.append({"from_name": "label", "to_name": "image", "type": "rectanglelabels", "score": score,
                        "value": {"x": 100 * x0 / W, "y": 100 * y0 / H, "width": 100 * (x1 - x0) / W,
                                  "height": 100 * (y1 - y0) / H, "rectanglelabels": [cls]}})
    return {"data": {"image": image_path.name}, "predictions": [{"model_version": "grounding-dino-tiny",
                                                                  "result": results}]}


def main():
    """Pre-label every image in a folder into data/prelabels."""
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "raw"
    out = ROOT / "data" / "prelabels"
    out.mkdir(parents=True, exist_ok=True)
    processor, model = load_model()
    for p in sorted(list(src.glob("*.png")) + list(src.glob("*.jpg"))):
        (out / (p.stem + ".json")).write_text(json.dumps(prelabel(p, processor, model)), encoding="utf-8")
        print("pre-labelled", p.name)


if __name__ == "__main__":
    main()
