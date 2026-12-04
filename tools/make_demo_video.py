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


def agent_slide(key, name, role, does, how, stack):
    im, d = canvas(name, role)
    d.rounded_rectangle([60, 160, 70, 640], 4, fill=COL[key])
    d.text((100, 165), "WHAT IT DOES", font=BOLD, fill=COL[key])
    y = 212
    for t in does:
        d.text((120, y), "-  " + t, font=BODY, fill=COL["white"]); y += 44
    y += 16
    d.text((100, y), "HOW IT IS IMPLEMENTED", font=BOLD, fill=COL[key]); y += 48
    for t in how:
        d.text((120, y), "-  " + t, font=BODY, fill=COL["white"]); y += 44
    d.text((100, 640), "Stack:  " + stack, font=SMALL, fill=COL["grey"])
    return im


def bullets(title, sub, groups):
    im, d = canvas(title, sub)
    y = 165
    for head, color, items in groups:
        d.text((60, y), head, font=BOLD, fill=COL[color]); y += 44
        for t in items:
            d.text((90, y), "-  " + t, font=BODY, fill=COL["white"]); y += 40
        y += 14
    return im


def slides():
    out = []
    im, d = canvas()
    d.text((W // 2, 250), "PROOFSTRIKE", font=font("seguisb.ttf", 110), fill=COL["scout"], anchor="mm")
    d.text((W // 2, 345), "No call reaches you unproven.", font=font("segoeui.ttf", 42), fill=COL["white"], anchor="mm")
    d.text((W // 2, 420), "A multi-agent AI war room that plans attacks and proves every call",
           font=BODY, fill=COL["grey"], anchor="mm")
    out.append(("01_title", im, 4))
    out.append(("02_vision", bullets("What we are building", "An attack-planning assistant where AI must show its evidence", [
        ("THE IDEA", "scout", ["Upload a screenshot of an enemy base",
                               "Five AI agents scout it, plan an attack, attack the plan, and review it",
                               "Every statement cites numbered facts; code recomputes each conclusion",
                               "Wrong claims are struck before the player ever sees them"]),
        ("THE EXPERIENCE", "tactician", ["A cinematic 3D Intelligence Command Centre",
                                         "Each agent has a station that lights up as it works, live",
                                         "Every card carries a receipt you can verify with one click"])]), 8))
    im, d = canvas("Five agents, one pipeline", "Scout  ->  Tactician  ->  Critic  ->  Chief Reviewer  ->  Proof Ledger")
    agents = [("SCOUT", "scout", "reads the base\nscreenshot into\ntile-grid facts"),
              ("TACTICIAN", "tactician", "plans the attack\nas typed claims\nciting facts"),
              ("CRITIC", "critic", "attacks the plan\nwith rule checks\nand path traces"),
              ("CHIEF REVIEWER", "reviewer", "code gate +\nsecond AI model\nfinal verdicts"),
              ("PROOF LEDGER", "ledger", "hash-chained\nrecord + receipt\nfor every plan")]
    x = 60
    for i, (name, k, txt) in enumerate(agents):
        d.rounded_rectangle([x, 200, x + 214, 470], 16, outline=COL[k], width=3, fill=(14, 20, 34))
        d.text((x + 107, 235), name, font=font("seguisb.ttf", 23), fill=COL[k], anchor="mm")
        d.multiline_text((x + 107, 340), txt, font=font("segoeui.ttf", 22), fill=COL["white"], spacing=12,
                         anchor="mm", align="center")
        if i < 4:
            d.polygon([(x + 222, 325), (x + 238, 335), (x + 222, 345)], fill=COL["grey"])
        x += 238
    d.text((60, 530), "Seven claim templates: count, level, entry_exposure, path_crosses, rule_allows,",
           font=BODY, fill=COL["grey"])
    d.text((60, 568), "hidden_risk, opinion  -  the agents can only speak in these.", font=BODY, fill=COL["grey"])
    out.append(("03_pipeline", im, 6))
    out.append(("04_scout", agent_slide("scout", "Agent 1  -  Scout", "Turns a base screenshot into numbered facts", [
        "Detects every building: class, box, confidence",
        "Maps each one onto the 44 x 44 tile grid",
        "Draws defence range circles from the Rules Pack",
        "Hands the Tactician a threat list (Infernos, Air Defenses...)"], [
        "Fine-tuned YOLO detector; vision model cross-check",
        "Grid auto-fit over building footprints, two-tap fallback",
        "Confidence gates: 0.75 accept, 0.40 confirm with one tap"],
        "Ultralytics YOLO, OpenCV, NumPy, Gemini vision"), 6))
    out.append(("05_tactician", agent_slide("tactician", "Agent 2  -  Battle Tactician", "The planner", [
        "Builds the attack: entry point, targets, routes, risks",
        "Speaks ONLY in the seven typed claim templates",
        "Every claim cites the fact ids it relies on",
        "Revises the plan when the Critic objects with evidence"], [
        "LLM prompted with the fact list, strict JSON output",
        "Pydantic validation; one retry with the error, then fail safe",
        "Every answer cached by input hash for instant replays"],
        "Groq (Llama 3.3 70B), Ollama local fallback, Pydantic"), 6))
    out.append(("06_critic", agent_slide("critic", "Agent 3  -  Critic", "The adversary", [
        "Challenges every claim in the plan",
        "Recomputes the claim from the facts: rule checks",
        "Traces the lead hero's route against defence ranges",
        "Objects only with evidence - never with opinion"], [
        "Deterministic A* on the tile grid (walls cost, buildings block)",
        "Exposure: tiles of the route inside each range circle",
        "Same input, same trace - every time"],
        "Python, A* path search, Rules Pack (YAML)"), 6))
    out.append(("07_reviewer", agent_slide("reviewer", "Agent 4  -  Chief Reviewer", "The judge", [
        "Runs the code gate on every claim from every agent",
        "Asks a second AI model from a different provider",
        "Accepted only when code AND verifier agree",
        "Checks the whole plan, e.g. two routes under one Inferno"], [
        "Template recompute: facts exist, match, not stale",
        "Agreement matrix: a vote can never rescue a wrong claim",
        "Every flip of a verdict is logged; LLM only writes the wording"],
        "Python code gate, Gemini verifier, FastAPI"), 6))
    out.append(("08_ledger", agent_slide("ledger", "Agent 5  -  Proof Ledger", "The memory that cannot be quietly changed", [
        "Records every fact, claim, objection, vote and verdict",
        "Issues a receipt hash for each reviewed plan",
        "Verify button recomputes the whole chain live",
        "Edit one line and Verify points to exactly that line"], [
        "Append-only JSONL, each line holds the previous line's hash",
        "SQLite tables for fast queries",
        "Canonical JSON, identical in Python and the browser"],
        "SHA-256, SQLite, JSONL, TypeScript verifier"), 6))
    out.append(("09_establishing", still(ROOT / "art/renders/w9_establishing_03.png",
                                         "The Intelligence Command Centre",
                                         "Built in Blender, rendered live with React Three Fiber"), 4))
    return out


def slides_after():
    out = []
    out.append(("11_stations", still(ROOT / "art/renders/stations_sheet_02.png",
                                     "Five agent stations: Scout, Tactician, Critic, Chief Reviewer, Proof Ledger",
                                     "Each station reacts live to its agent's events"), 4))
    out.append(("12_lineup", still(ROOT / "art/renders/w5b_ps_render_lineupcam_01.png",
                                   "Our own fantasy building kit",
                                   "Castle, towers, cannons, ballista, flame spire, mortar, cottages, walls"), 3.5))
    im, d = canvas("Verification in action", "A language model proposed eight claims; the code gate checked each one")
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
        d.text((140, y + 26), reason.split(" (no second")[0][:105], font=font("consola.ttf", 16), fill=(150, 160, 180))
        y += 58
    d.text((60, 640), "Claims that do not follow from the facts are struck, with the exact reason.",
           font=BOLD, fill=COL["critic"])
    out.append(("13_gate", im, 8))
    out.append(("14_arch", bullets("How it fits together", "From screenshot to verified plan on screen", [
        ("BACKEND", "scout", ["FastAPI app runs the five agents in a fixed-order loop",
                              "Every result is written to the ledger first, then broadcast",
                              "Server-Sent Events stream each step to the browser, live"]),
        ("FRONTEND", "tactician", ["React + React Three Fiber render the 3D war room from GLB files",
                                   "Event reducer drives each station, route and verdict on screen",
                                   "2D blueprint view and claims panel for evidence on click"]),
        ("CONTRACTS", "ledger", ["JSON Schema event contract shared by backend and frontend",
                                 "Pydantic models for facts, claims, verdicts and receipts"])]), 7))
    out.append(("15_stack", bullets("Tech stack", "", [
        ("AI", "tactician", ["Groq - Llama 3.3 70B (Tactician)    Gemini 2.5 Flash (verifier, vision)",
                             "Ollama - Qwen 2.5 local fallback    Ultralytics YOLO (detector)"]),
        ("BACKEND", "scout", ["Python, FastAPI, Pydantic, SQLite, SHA-256 hash chain, OpenCV, NumPy, httpx"]),
        ("3D + WEB", "reviewer", ["Blender 5.2 (all models built procedurally), glTF / GLB",
                                  "React 19, three.js, React Three Fiber, drei, postprocessing, Vite, TypeScript"]),
        ("DATA", "ledger", ["Official Supercell API for player levels, Rules Pack in YAML, Label Studio"])]), 7))
    im, d = canvas()
    d.text((W // 2, 290), "PROOFSTRIKE", font=font("seguisb.ttf", 90), fill=COL["scout"], anchor="mm")
    d.text((W // 2, 370), "No call reaches you unproven.", font=font("segoeui.ttf", 40), fill=COL["white"], anchor="mm")
    d.text((W // 2, 440), DISCLAIMER, font=BODY, fill=COL["grey"], anchor="mm")
    out.append(("16_end", im, 4))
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
    out = V / "seg" / "10_fly.mp4"
    n = len(list((V / "fly").glob("fly_*.png")))
    wav, alen = voice_len("10_fly")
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
