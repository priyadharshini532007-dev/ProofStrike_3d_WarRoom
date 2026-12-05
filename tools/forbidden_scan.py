"""
tools/forbidden_scan.py - proves Proofstrike is read-only and keeps secrets out of git (REQ-SAFE-001/002/006).

Scans every tracked-or-new source file (py, ts, tsx, js, mjs, json, yaml, txt, md, ps1) outside node_modules for:
  - input-sending / automation / memory-reading libraries (pyautogui, pynput, keyboard, mouse, adb input,
    SendInput, ReadProcessMemory, pymem, frida, uiautomator, appium, ...)
  - secret-looking strings (Groq gsk_, Google AIza, OpenAI sk-, JWT-like Supercell tokens)
  - .env must be git-ignored and .env.example must exist.
Exit 0 = clean. Lines that only NAME a library inside this file's own lists are skipped.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN = [r"\bimport\s+pyautogui", r"\bfrom\s+pyautogui", r"\bimport\s+pynput", r"\bfrom\s+pynput",
             r"\bimport\s+keyboard\b", r"\bimport\s+mouse\b", r"adb\s+shell\s+input", r"\bSendInput\b",
             r"ReadProcessMemory", r"WriteProcessMemory", r"\bimport\s+pymem", r"\bimport\s+frida",
             r"\buiautomator2?\b", r"\bappium\b", r"\bpywinauto\b", r"\bautohotkey\b", r"\bxdotool\b"]
SECRETS = [r"gsk_[A-Za-z0-9]{20,}", r"AIza[0-9A-Za-z_\-]{30,}", r"\bsk-[A-Za-z0-9]{30,}",
           r"eyJ[A-Za-z0-9_\-]{60,}\.[A-Za-z0-9_\-]{20,}"]
EXT = {".py", ".ts", ".tsx", ".js", ".mjs", ".json", ".yaml", ".yml", ".txt", ".md", ".ps1", ".html"}
CODE = {".py", ".ts", ".tsx", ".js", ".mjs", ".ps1", ".html"}     # library checks: code only (docs may name them)
SKIP = {"node_modules", ".git", "store", "__pycache__", "dist"}


def files():
    for p in ROOT.rglob("*"):
        if p.is_file() and p.suffix in EXT and not (set(p.relative_to(ROOT).parts) & SKIP):
            yield p


def scan():
    problems = []
    me = Path(__file__).resolve()
    for p in files():
        if p.resolve() == me:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for pat in (FORBIDDEN if p.suffix in CODE else []):
                if re.search(pat, line, re.I):
                    problems.append(f"{p.relative_to(ROOT)}:{n}: forbidden input/memory library ({pat})")
            for pat in SECRETS:
                if re.search(pat, line):
                    problems.append(f"{p.relative_to(ROOT)}:{n}: looks like a secret")
    git = shutil.which("git")                      # full path: never whatever "git" the working directory provides
    if git is None:
        problems.append("git not found: cannot check that .env is git-ignored")
    elif subprocess.run([git, "check-ignore", "-q", ".env"], cwd=ROOT, check=False).returncode != 0:
        problems.append(".env is not git-ignored")
    if not (ROOT / ".env.example").exists():
        problems.append(".env.example is missing")
    return problems


if __name__ == "__main__":
    p = scan()
    print("\n".join(p) or "forbidden_scan: clean (no input-sending or memory-reading code, no secrets, .env ignored)")
    sys.exit(1 if p else 0)
