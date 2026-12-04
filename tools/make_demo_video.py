"""
tools/make_demo_video.py - builds the Proofstrike demo video (art/video/proofstrike_demo.mp4, 1280x720, 24 fps).

In:   art/video/fly/fly_####.png (blender/bp_93_flythrough.py), renders in art/renders/, the saved local-model gate run
      governance/evidence/backend/ollama_tactician_smoke.txt, and the latest pytest result (87 passed, 2026-12-04).
Out:  art/video/slides/*.png and art/video/proofstrike_demo.mp4. Uses the ffmpeg bundled with imageio-ffmpeg.
Every number on a slide comes from a file or test run in this repo; blocked items are shown as blocked.
"""
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
V = ROOT / "art" / "video"
S = V / "slides"
S.mkdir(parents=True, exist_ok=True)
FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H = 1280, 720
BG = (8, 12, 22)
COL = {"scout": (25, 230, 255), "tactician": (139, 92, 255), "critic": (255, 59, 78), "reviewer": (16, 217, 138),
       "ledger": (232, 182, 74), "amber": (255, 176, 32), "grey": (140, 150, 170), "white": (235, 240, 250)}
F = "C:/Windows/Fonts/"


def font(name, size):
    for n in (name, "segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(F + n, size)
        except OSError:
            continue
    return ImageFont.load_default()


TITLE, BODY, BOLD, MONO, SMALL = font("seguisb.ttf", 54), font("segoeui.ttf", 28), font("seguisb.ttf", 30), \
    font("consola.ttf", 20), font("segoeui.ttf", 20)
DISCLAIMER = "This material is unofficial and is not endorsed by Supercell."


def canvas(title=None, sub=None):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    for i in range(0, W, 40):
        d.line([(i, 0), (i, H)], fill=(14, 20, 34))
    for j in range(0, H, 40):
        d.line([(0, j), (W, j)], fill=(14, 20, 34))
    if title:
        d.text((60, 40), title, font=TITLE, fill=COL["white"])
        d.line([(60, 112), (W - 60, 112)], fill=COL["scout"], width=2)
    if sub:
        d.text((60, 122), sub, font=SMALL, fill=COL["grey"])
    d.text((60, H - 34), "PROOFSTRIKE  |  " + DISCLAIMER, font=SMALL, fill=(90, 100, 120))
    return im, d


def still(src, caption, label=None):
    im = Image.open(src).convert("RGB").resize((W, H), Image.LANCZOS)
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle([0, H - 86, W, H], fill=(0, 0, 0, 170))
    d.text((40, H - 76), caption, font=BOLD, fill=COL["white"])
    if label:
        d.text((40, H - 38), label, font=SMALL, fill=COL["amber"])
    return im


def slides():
    out = []
    # 1 title
    im, d = canvas()
    d.text((W // 2, 250), "PROOFSTRIKE", font=font("seguisb.ttf", 110), fill=COL["scout"], anchor="mm")
    d.text((W // 2, 345), "No call reaches you unproven.", font=font("segoeui.ttf", 42), fill=COL["white"], anchor="mm")
    d.text((W // 2, 420), "A read-only, evidence-checked attack-planning assistant  -  five agents, one proof ledger",
           font=BODY, fill=COL["grey"], anchor="mm")
    out.append(("01_title", im, 4))
    im, d = canvas("The problem", "Ask a chat AI for an attack plan and it answers confidently - and invents numbers")
    d.text((60, 190), '"Destroy the 3 Air Defenses in the bottom compartment first."', font=font("segoeui.ttf", 34),
           fill=COL["white"])
    d.text((60, 250), "There are none there. Nobody checked. The player loses the attack.", font=BODY, fill=COL["critic"])
    d.text((60, 360), "Proofstrike's answer:", font=BOLD, fill=COL["scout"])
    for i, t in enumerate(["every statement is a typed claim that cites numbered facts",
                           "plain code recomputes each conclusion from those facts - wrong ones are struck",
                           "a second model from another provider must also agree before anything is accepted",
                           "every fact and verdict is written to a tamper-evident hash chain"]):
        d.text((90, 410 + i * 48), "-  " + t, font=BODY, fill=COL["white"])
    out.append(("01b_problem", im, 7))
    # 2 pipeline
    im, d = canvas("Five agents, fixed order", "Every statement is a typed claim citing fact ids; code recomputes it")
    agents = [("SCOUT", "scout", "screenshot -> 44x44 tile facts\nthresholds 0.75 / 0.40\ncount check, threats"),
              ("TACTICIAN", "tactician", "LLM plan, ONLY in\n7 claim templates\nciting fact ids"),
              ("CRITIC", "critic", "objects only with evidence:\nrule recompute +\nA* path trace (approx.)"),
              ("CHIEF REVIEWER", "reviewer", "code gate + 2nd model\nfrom another provider\naccept / strike / dispute"),
              ("PROOF LEDGER", "ledger", "SQLite + SHA-256\nhash chain, receipt,\nVerify recomputes it")]
    x = 60
    for i, (name, k, txt) in enumerate(agents):
        d.rounded_rectangle([x, 200, x + 214, 520], 16, outline=COL[k], width=3, fill=(14, 20, 34))
        d.text((x + 107, 235), name, font=font("seguisb.ttf", 24), fill=COL[k], anchor="mm")
        d.multiline_text((x + 14, 290), txt, font=font("segoeui.ttf", 17), fill=COL["white"], spacing=10)
        if i < 4:
            d.polygon([(x + 222, 350), (x + 238, 360), (x + 222, 370)], fill=COL["grey"])
        x += 238
    d.text((60, 560), "Templates: count, level, entry_exposure, path_crosses, rule_allows, hidden_risk, opinion",
           font=BODY, fill=COL["grey"])
    d.text((60, 600), "Ledger first, then screen: no event reaches the 3D room before its record is hash-chained.",
           font=BODY, fill=COL["amber"])
    out.append(("02_pipeline", im, 6))
    out.append(("03_establishing", still(ROOT / "art/renders/w9_establishing_03.png",
                                         "The Intelligence Command Centre - built in Blender, shown in three.js",
                                         "Original models. Showcase base = illustrative layout, not a detected base."), 4))
    return out


def slides_after():
    out = []
    out.append(("05_stations", still(ROOT / "art/renders/stations_sheet_02.png",
                                     "Five stations: Scout, Tactician, Critic, Chief Reviewer, Proof Ledger",
                                     "Station state changes only on real backend events"), 4))
    out.append(("06_lineup", still(ROOT / "art/renders/w5b_ps_render_lineupcam_01.png",
                                   "Original fantasy building kit (no game assets used)",
                                   "Castle, towers, cannons, ballista, flame spire, mortar, cottages, walls"), 3.5))
    # gate demo
    im, d = canvas("Real model, real gate", "Local model qwen2.5:3b (Ollama) proposed 8 claims on the fixed test base")
    lines = (ROOT / "governance/evidence/backend/ollama_tactician_smoke.txt").read_text(encoding="utf-8").splitlines()[1:9]
    y = 165
    for ln in lines:
        cid, rest = ln.split(" ", 1)
        claim, _, res = rest.partition(" -> ")
        result, _, reason = res.partition(" | ")
        c = {"struck": COL["critic"], "accepted": COL["reviewer"], "disputed": COL["amber"]}[result.strip()]
        d.text((60, y), cid, font=MONO, fill=COL["grey"])
        d.text((140, y), claim[:62], font=MONO, fill=COL["white"])
        d.rounded_rectangle([860, y - 2, 980, y + 24], 6, fill=c)
        d.text((920, y + 11), result.upper(), font=font("consola.ttf", 18), fill=BG, anchor="mm")
        d.text((140, y + 26), reason[:105], font=font("consola.ttf", 16), fill=(150, 160, 180))
        y += 58
    d.text((60, 640), "5 of 8 claims struck: the code recomputed each conclusion from the cited facts.",
           font=BOLD, fill=COL["critic"])
    out.append(("07_gate", im, 8))
    # ledger + tests
    im, d = canvas("Proof Ledger and tests", "What is built and checked today")
    items = [("Hash chain", "every record = SHA-256(line + previous hash); verify_chain finds the edited line", "ledger"),
             ("Tamper demo", "edit one line of a copy -> Verify breaks at exactly that line (tested)", "ledger"),
             ("Browser parity", "canonical JSON matches JavaScript byte-for-byte (shared vectors)", "ledger"),
             ("Event bus", "18 event types, schema-validated, ledger first, SSE stream + replay", "scout"),
             ("Agreement matrix", "code disagrees -> struck; a vote can never rescue it; flips logged", "reviewer"),
             ("Critic", "deterministic A* hero path vs range circles, labelled approximate", "critic"),
             ("API", "runs, one-tap corrections + re-check, receipts, verify", "tactician")]
    y = 160
    for k, v, c in items:
        d.text((60, y), k, font=BOLD, fill=COL[c])
        d.text((330, y + 2), v, font=BODY, fill=COL["white"])
        y += 56
    d.text((60, 575), "Python test suite: 87 passed (2026-12-04)", font=font("seguisb.ttf", 40), fill=COL["reviewer"])
    out.append(("08_ledger", im, 7))
    # honest status
    im, d = canvas("Honest status", "Never marked complete just because it looks good")
    built = ["3D war room: island battlefield, 5 stations, chamber, cameras (GLBs validated)",
             "Backend: ledger, events, rules, account source, Scout, gate, agents, loop, API"]
    blocked = ["BLK-002  detector needs ~300 labelled screenshots + training",
               "BLK-003  Groq / Gemini keys (local Ollama fallback works now)",
               "BLK-006  rule values are provisional until checked at the source",
               "Next: web app (W11) wiring the 3D room to the live event stream; eval numbers"]
    y = 170
    d.text((60, y), "BUILT", font=BOLD, fill=COL["reviewer"]); y += 46
    for b in built:
        d.text((80, y), "+ " + b, font=BODY, fill=COL["white"]); y += 44
    y += 20
    d.text((60, y), "BLOCKED / NOT YET BUILT", font=BOLD, fill=COL["amber"]); y += 46
    for b in blocked:
        d.text((80, y), "- " + b, font=BODY, fill=COL["white"]); y += 44
    out.append(("09_status", im, 7))
    im, d = canvas()
    d.text((W // 2, 300), "PROOFSTRIKE", font=font("seguisb.ttf", 90), fill=COL["scout"], anchor="mm")
    d.text((W // 2, 380), "The hash proves the record was not changed - the checks prove the claims.",
           font=BODY, fill=COL["white"], anchor="mm")
    d.text((W // 2, 430), DISCLAIMER, font=BODY, fill=COL["grey"], anchor="mm")
    out.append(("10_end", im, 4))
    return out


VOICE = V / "voice"


def voice_len(name):
    import wave
    w = VOICE / f"{name}.wav"
    if not w.exists():
        return None, 0.0
    with wave.open(str(w)) as f:
        return w, f.getnframes() / f.getframerate()


AUDIO = ["-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2"]


def seg_still(png, secs, name):
    out = V / "seg" / f"{name}.mp4"
    out.parent.mkdir(exist_ok=True)
    wav, alen = voice_len(name)
    secs = max(secs, alen + 1.0)
    fade = f"fade=in:0:12,fade=out:st={secs - 0.5}:d=0.5"
    audio_in = ["-i", str(wav)] if wav else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    af = ["-af", f"adelay=300|300,apad,atrim=0:{secs}"] if wav else ["-t", str(secs)]
    subprocess.run([FF, "-y", "-loglevel", "error", "-loop", "1", "-t", str(secs), "-i", str(png), *audio_in,
                    "-vf", f"scale={W}:{H},format=yuv420p,{fade}", *af, "-r", "24", "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "20", *AUDIO, "-shortest", str(out)], check=True)
    return out


def seg_fly():
    out = V / "seg" / "04_fly.mp4"
    n = len(list((V / "fly").glob("fly_*.png")))
    wav, alen = voice_len("04_fly")
    secs = max(n / 24, alen + 1.0)
    hold = max(0.0, secs - n / 24)
    subprocess.run([FF, "-y", "-loglevel", "error", "-framerate", "24", "-i", str(V / "fly" / "fly_%04d.png"),
                    "-i", str(wav), "-vf",
                    f"setpts={secs * 24 / n:.4f}*PTS,fps=24,scale={W}:{H}:flags=lanczos,format=yuv420p,"
                    f"fade=in:0:8,"
                    f"drawtext=text='3D war room flythrough':fontfile='C\:/Windows/Fonts/seguisb.ttf':fontsize=30:"
                    f"fontcolor=white:x=40:y=h-60:box=1:boxcolor=black@0.5:boxborderw=10",
                    "-af", f"adelay=300|300,apad,atrim=0:{secs}", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "20", *AUDIO, "-t", f"{secs:.2f}", str(out)], check=True)
    return out, n


def main():
    segs = []
    for name, im, secs in slides():
        p = S / f"{name}.png"
        im.save(p)
        segs.append(seg_still(p, secs, name))
    if (V / "fly").exists():
        fly, n = seg_fly()
        segs.append(fly)
        print("flythrough frames:", n)
    for name, im, secs in slides_after():
        p = S / f"{name}.png"
        im.save(p)
        segs.append(seg_still(p, secs, name))
    lst = V / "seg" / "list.txt"
    lst.write_text("".join(f"file '{s.as_posix()}'\n" for s in segs))
    final = V / "proofstrike_demo.mp4"
    subprocess.run([FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                    str(final)], check=True)
    print(final, round(final.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    if "--slides-only" in sys.argv:
        for name, im, _ in slides() + slides_after():
            im.save(S / f"{name}.png")
        print("slides written")
    else:
        main()
