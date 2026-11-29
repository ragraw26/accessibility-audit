#!/usr/bin/env python3
"""
ad_pipeline.py

End-to-end audio description prototype: video + captions in, timed AD
script (and optionally spoken audio) out. This is Component 03 of the
platform as a runnable pipeline rather than a diagram.

Pipeline stages:
  1. GAP DETECTION: parse the caption file and find dialogue-free spans
     long enough to hold a description (same logic as caption_auditor.py).
  2. FRAME EXTRACTION: pull a representative frame from the middle of each
     gap with ffmpeg.
  3. DESCRIPTION: send each frame to a vision-language model (Anthropic
     API) with a length budget derived from the gap duration, plus optional
     genre/content context. The context flag exists because description
     style should differ by content class, which is the content
     classification argument at the heart of this project.
  4. OUTPUT: write the AD script as JSON and as an SRT of description cues.
     Optionally synthesize speech per cue (macOS `say` or Linux `espeak`)
     so you can hear the result.

What this is and is not: a working prototype demonstrating the
architecture on real video, in the spirit of LLM-AD (Chu et al., 2024)
and MMAD (Ye et al., 2024). It is not broadcast-quality AD; professional
description involves editorial judgment this does not replicate. The
point is that the pipeline from gap to timed, length-budgeted, spoken
description runs end to end on public tools.

Setup (your machine):
  brew install ffmpeg              # or apt install ffmpeg
  export ANTHROPIC_API_KEY=sk-...  # for the description stage

Usage:
  python3 ad_pipeline.py video.mp4 captions.srt --context "crime drama"
  python3 ad_pipeline.py video.mp4 captions.srt --dry-run     # no API needed:
        gap detection + frame extraction + a plan of what would be described
  python3 ad_pipeline.py video.mp4 captions.srt --speak       # also synthesize audio

Only stdlib + ffmpeg. The API call uses urllib, no pip installs.
"""

import argparse
import base64
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.request

AD_GAP_SECONDS = 2.5      # minimum usable gap, matches caption_auditor.py
SPEECH_CHARS_PER_SEC = 14 # ~170 wpm narration, the AD length budget
MODEL = "claude-sonnet-4-6"


# ---------- caption parsing (same behavior as caption_auditor.py) ----------

def _ts(ts):
    ts = ts.replace(",", ".")
    h, m, s = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def parse_gaps(caption_path):
    raw = open(caption_path, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
    ts_re = re.compile(r"(\d{1,2}:\d{2}:\d{2}[.,]\d{1,3})\s*-->\s*(\d{1,2}:\d{2}:\d{2}[.,]\d{1,3})")
    cues = []
    for m in ts_re.finditer(raw):
        cues.append((_ts(m.group(1)), _ts(m.group(2))))
    cues.sort()
    gaps = []
    for (s1, e1), (s2, e2) in zip(cues, cues[1:]):
        gap = s2 - e1
        if gap >= AD_GAP_SECONDS:
            gaps.append({"start": round(e1, 2), "end": round(s2, 2), "seconds": round(gap, 2)})
    return cues, gaps


# ---------- frame extraction ----------

def extract_frame(video, t, out_path):
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-ss", str(t), "-i", video,
         "-frames:v", "1", "-q:v", "3", out_path],
        check=True)
    return out_path


# ---------- description via Anthropic API ----------

def describe_frame(image_path, char_budget, context):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set. Use --dry-run to test without it.")
    img_b64 = base64.b64encode(open(image_path, "rb").read()).decode()
    ctx = f" The content is: {context}. Match description style to that content type." if context else ""
    prompt = (
        "You are writing audio description for blind and low-vision viewers."
        f"{ctx} Describe only what is visually essential in this frame in at most "
        f"{char_budget} characters. Present tense, no 'we see', no interpretation "
        "of thoughts, no reading text aloud unless plot-critical. Respond with the "
        "description text only.")
    body = json.dumps({
        "model": MODEL,
        "max_tokens": 200,
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": img_b64}},
            {"type": "text", "text": prompt},
        ]}],
    }).encode()
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=body,
        headers={"Content-Type": "application/json", "x-api-key": key,
                 "anthropic-version": "2023-06-01"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.load(r)
    text = " ".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
    return text[:char_budget]


# ---------- TTS ----------

def speak_to_file(text, out_path):
    sysname = platform.system()
    if sysname == "Darwin" and shutil.which("say"):
        subprocess.run(["say", "-o", out_path, text], check=True)
        return out_path
    if shutil.which("espeak"):
        subprocess.run(["espeak", "-w", out_path, text], check=True)
        return out_path
    return None


def srt_ts(t):
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}".replace(".", ",")


def main():
    p = argparse.ArgumentParser(description="Audio description pipeline: video + captions -> timed AD script.")
    p.add_argument("video")
    p.add_argument("captions", help=".srt or .vtt for the same video")
    p.add_argument("--context", help='Content classification hint, e.g. "crime drama" or "nature documentary"')
    p.add_argument("--out", default="ad_output", help="Output directory (default: ad_output)")
    p.add_argument("--dry-run", action="store_true", help="Gap detection + frames only, no API")
    p.add_argument("--speak", action="store_true", help="Also synthesize each description to audio")
    p.add_argument("--max-gaps", type=int, default=10, help="Describe at most N gaps (cost control)")
    args = p.parse_args()

    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found. Install it first (brew install ffmpeg / apt install ffmpeg).")

    os.makedirs(args.out, exist_ok=True)
    cues, gaps = parse_gaps(args.captions)
    print(f"captions: {len(cues)} cues, {len(gaps)} describable gaps >= {AD_GAP_SECONDS}s "
          f"({sum(g['seconds'] for g in gaps):.1f}s total)")
    if not gaps:
        sys.exit("No describable gaps found. Nothing to do.")

    gaps = gaps[:args.max_gaps]
    results = []
    for i, g in enumerate(gaps, 1):
        mid = (g["start"] + g["end"]) / 2
        frame = os.path.join(args.out, f"gap{i:02d}_frame.jpg")
        extract_frame(args.video, mid, frame)
        budget = int(g["seconds"] * SPEECH_CHARS_PER_SEC)
        entry = {**g, "frame": frame, "char_budget": budget}
        if args.dry_run:
            entry["description"] = f"[dry-run: would describe frame at {mid:.1f}s in <= {budget} chars]"
        else:
            entry["description"] = describe_frame(frame, budget, args.context)
            print(f"  gap {i} ({g['seconds']}s): {entry['description']}")
            if args.speak:
                audio = os.path.join(args.out, f"gap{i:02d}_ad.aiff")
                spoken = speak_to_file(entry["description"], audio)
                entry["audio"] = spoken or "no TTS engine found (need macOS say or espeak)"
        results.append(entry)

    json.dump({"video": args.video, "context": args.context, "gaps": results},
              open(os.path.join(args.out, "ad_script.json"), "w"), indent=2)

    with open(os.path.join(args.out, "ad_script.srt"), "w") as f:
        for i, e in enumerate(results, 1):
            f.write(f"{i}\n{srt_ts(e['start'])} --> {srt_ts(e['end'])}\n[AD] {e['description']}\n\n")

    print(f"\nwrote {args.out}/ad_script.json and {args.out}/ad_script.srt"
          + (f" plus {len(results)} frames" if args.dry_run else ""))
    if args.dry_run:
        print("dry run complete. Set ANTHROPIC_API_KEY and rerun without --dry-run to generate descriptions.")


if __name__ == "__main__":
    main()
