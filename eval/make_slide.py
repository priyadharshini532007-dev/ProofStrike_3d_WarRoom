"""
eval/make_slide.py - the one results slide (REQ-EVAL-007). Every number is read from eval/results/*.json and shown
with its n; a missing result is printed as "not measured yet", never estimated.
Out: eval/results/slide.md and eval/results/slide.png
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
R = ROOT / "eval" / "results"


def load(name):
    p = R / name
    return json.loads(p.read_text()) if p.exists() else None


def lines():
    out = ["# Proofstrike - results"]
    h = load("hallucination.json")
    if h:
        a, b = h["A_baseline"], h["B_proofstrike"]
        out.append(f"- False claims per 100 shown: ordinary AI {a['false_per_100']:.1f} (n={a['N_shown']}) vs "
                   f"Proofstrike {b['false_per_100']:.1f} (n={b['N_shown']})")
    else:
        out.append("- False claims per 100 shown: not measured yet")
    p = load("planted.json")
    out.append(f"- Planted false claims caught: {p['caught']}/{p['n']}" if p else "- Planted false claims: not measured yet")
    ab = load("ablation.json")
    if ab:
        out.append("- Ablation (planted caught): " + ", ".join(f"{k} {v['planted']['caught']}/{v['planted']['n']}"
                                                            for k, v in ab.items()))
    d = load("detector.json")
    if d and d.get("weakest_class"):
        w = d["per_class"][d["weakest_class"]]
        out.append(f"- Weakest detector class: {d['weakest_class']} recall {w['recall']:.2f} (n={w['n_ground_truth']})")
    else:
        out.append("- Detector recall: not measured yet")
    return out


if __name__ == "__main__":
    txt = "\n".join(lines())
    (R / "slide.md").write_text(txt + "\n", encoding="utf-8")
    try:
        from PIL import Image, ImageDraw, ImageFont
        im = Image.new("RGB", (1280, 720), (8, 12, 22))
        d = ImageDraw.Draw(im)
        f = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 30)
        for i, l in enumerate(txt.splitlines()):
            d.text((60, 60 + i * 60), l.lstrip("# "), font=f, fill=(235, 240, 250))
        im.save(R / "slide.png")
    except OSError:
        pass
    print(txt)
