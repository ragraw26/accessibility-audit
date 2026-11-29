#!/usr/bin/env python3
"""
caption_auditor.py

Audits a caption file (SRT or WebVTT) against published caption quality
guidelines, and detects dialogue gaps long enough to insert audio description.

Why this exists: the FCC's caption quality rules (47 CFR 79.1(j)) require
accuracy, synchronicity, completeness, and placement, but give no automated
way to check any of it. Industry style guides (Netflix Timed Text, BBC
Subtitle Guidelines, WCAG 2.1) do publish concrete numeric limits. This tool
turns those into an automated report, so "caption quality" stops being a
vibe and becomes a number.

Checks implemented (thresholds from public style guides, cited inline):
  1. Reading speed: chars/second per cue. Netflix adult limit is 20 cps,
     children's content 17 cps. BBC recommends max ~21 cps.
  2. Line length: max 42 characters per line (Netflix Timed Text Style Guide).
  3. Line count: max 2 lines per cue (Netflix, BBC).
  4. Minimum duration: 5/6 second (0.833s) per cue (Netflix).
  5. Maximum duration: 7 seconds per cue (Netflix).
  6. Timing gaps: cues that overlap the previous cue (synchronicity errors).
  7. AD gap detection: dialogue-free spans >= 2.5 seconds, long enough to
     insert a short audio description phrase. Reports total describable
     seconds, the raw input an AD generation pipeline needs.

Usage:
  python3 caption_auditor.py path/to/captions.srt [--json report.json]
  python3 caption_auditor.py --demo          # runs on a built-in sample

No dependencies beyond the standard library. Public data in, public
methodology out, same as everything else in this project.
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass, field, asdict

# Language threshold profiles. Caption quality limits are language-specific:
# Netflix publishes separate Timed Text Style Guides per language, and the
# Spanish guides set a lower reading-speed ceiling than English (17 vs 20
# cps for adult programs). A cue that passes as English captions can fail
# as Spanish captions, which is exactly why "we support captions" and "we
# support accessible Spanish captions" are different engineering claims.
LANG_PROFILES = {
    "en": {  # Netflix Timed Text Style Guide (English), BBC Subtitle Guidelines
        "max_cps": 20.0,
        "max_line_chars": 42,
        "max_lines": 2,
        "min_cue_s": 5.0 / 6,
        "max_cue_s": 7.0,
    },
    "es": {  # Netflix Castilian & Latin American Spanish Timed Text Style Guides
        "max_cps": 17.0,
        "max_line_chars": 42,
        "max_lines": 2,
        "min_cue_s": 5.0 / 6,
        "max_cue_s": 7.0,
    },
}
AD_GAP_SECONDS = 2.5        # minimum silence usable for a short AD phrase


@dataclass
class Cue:
    index: int
    start: float
    end: float
    text: str

    @property
    def duration(self):
        return max(self.end - self.start, 0.0)

    @property
    def char_count(self):
        # Reading-speed convention: count visible characters including spaces,
        # excluding formatting tags.
        return len(re.sub(r"<[^>]+>", "", self.text.replace("\n", " ")))

    @property
    def cps(self):
        return self.char_count / self.duration if self.duration > 0 else float("inf")


@dataclass
class Report:
    file: str
    cue_count: int = 0
    duration_covered: float = 0.0
    violations: list = field(default_factory=list)
    ad_gaps: list = field(default_factory=list)
    summary: dict = field(default_factory=dict)


def _ts_to_seconds(ts: str) -> float:
    # Supports 00:01:02,345 (SRT) and 00:01:02.345 (VTT)
    ts = ts.replace(",", ".")
    parts = ts.split(":")
    if len(parts) == 3:
        h, m, s = parts
    elif len(parts) == 2:
        h, (m, s) = 0, parts
    else:
        raise ValueError(f"Unparseable timestamp: {ts}")
    return int(h) * 3600 + int(m) * 60 + float(s)


def parse_captions(raw: str):
    """Parse SRT or WebVTT into a list of Cues. Deliberately forgiving:
    real-world caption files are messy, and an auditor that crashes on
    messy input audits nothing."""
    raw = raw.replace("\r\n", "\n").strip()
    if raw.startswith("WEBVTT"):
        raw = "\n".join(raw.split("\n")[1:]).strip()

    cues = []
    blocks = re.split(r"\n\s*\n", raw)
    ts_re = re.compile(r"(\d{1,2}:\d{2}:\d{2}[.,]\d{1,3})\s*-->\s*(\d{1,2}:\d{2}:\d{2}[.,]\d{1,3})")
    for block in blocks:
        lines = [l for l in block.split("\n") if l.strip()]
        if not lines:
            continue
        ts_line_idx = next((i for i, l in enumerate(lines) if ts_re.search(l)), None)
        if ts_line_idx is None:
            continue
        m = ts_re.search(lines[ts_line_idx])
        text = "\n".join(lines[ts_line_idx + 1:]).strip()
        if not text:
            continue
        cues.append(Cue(
            index=len(cues) + 1,
            start=_ts_to_seconds(m.group(1)),
            end=_ts_to_seconds(m.group(2)),
            text=text,
        ))
    return cues


def audit(cues, file_label="captions", lang="en"):
    prof = LANG_PROFILES.get(lang, LANG_PROFILES["en"])
    MAX_CPS_ADULT = prof["max_cps"]
    MAX_LINE_CHARS = prof["max_line_chars"]
    MAX_LINES = prof["max_lines"]
    MIN_CUE_SECONDS = prof["min_cue_s"]
    MAX_CUE_SECONDS = prof["max_cue_s"]
    r = Report(file=f"{file_label} [lang={lang}]", cue_count=len(cues))
    if not cues:
        r.summary = {"error": "no cues parsed"}
        return r

    r.duration_covered = round(cues[-1].end - cues[0].start, 2)

    def flag(cue, rule, detail):
        r.violations.append({
            "cue": cue.index,
            "start": round(cue.start, 3),
            "rule": rule,
            "detail": detail,
            "text_preview": cue.text.replace("\n", " / ")[:60],
        })

    prev_end = None
    for c in cues:
        if c.cps > MAX_CPS_ADULT:
            flag(c, "reading_speed", f"{c.cps:.1f} cps exceeds {MAX_CPS_ADULT} cps limit")
        for line in c.text.split("\n"):
            visible = re.sub(r"<[^>]+>", "", line)
            if len(visible) > MAX_LINE_CHARS:
                flag(c, "line_length", f"{len(visible)} chars exceeds {MAX_LINE_CHARS} char limit")
        if len(c.text.split("\n")) > MAX_LINES:
            flag(c, "line_count", f"{len(c.text.splitlines())} lines exceeds {MAX_LINES} line limit")
        if c.duration < MIN_CUE_SECONDS:
            flag(c, "min_duration", f"{c.duration:.2f}s below {MIN_CUE_SECONDS:.2f}s minimum")
        if c.duration > MAX_CUE_SECONDS:
            flag(c, "max_duration", f"{c.duration:.2f}s above {MAX_CUE_SECONDS:.1f}s maximum")
        if prev_end is not None and c.start < prev_end:
            flag(c, "overlap", f"starts {prev_end - c.start:.2f}s before previous cue ends")
        prev_end = c.end

    # AD gap detection: silence between consecutive cues
    for a, b in zip(cues, cues[1:]):
        gap = b.start - a.end
        if gap >= AD_GAP_SECONDS:
            r.ad_gaps.append({
                "after_cue": a.index,
                "start": round(a.end, 3),
                "end": round(b.start, 3),
                "seconds": round(gap, 2),
            })

    by_rule = {}
    for v in r.violations:
        by_rule[v["rule"]] = by_rule.get(v["rule"], 0) + 1
    describable = round(sum(g["seconds"] for g in r.ad_gaps), 1)
    r.summary = {
        "cues": len(cues),
        "violations_total": len(r.violations),
        "violations_by_rule": by_rule,
        "violation_rate_pct": round(100 * len({v['cue'] for v in r.violations}) / len(cues), 1),
        "ad_insertable_gaps": len(r.ad_gaps),
        "ad_describable_seconds": describable,
        "thresholds": {
            "lang": lang,
            "max_cps": MAX_CPS_ADULT, "max_line_chars": MAX_LINE_CHARS,
            "max_lines": MAX_LINES, "min_cue_s": round(MIN_CUE_SECONDS, 3),
            "max_cue_s": MAX_CUE_SECONDS, "ad_gap_s": AD_GAP_SECONDS,
        },
    }
    return r


DEMO_SRT = """1
00:00:01,000 --> 00:00:02,000
Previously on the show.

2
00:00:02,000 --> 00:00:02,500
This cue flashes by far too fast to actually read comfortably.

3
00:00:06,000 --> 00:00:08,500
[door slams]
He's gone. He took everything with him and he isn't coming back this time.

4
00:00:08,400 --> 00:00:10,000
Wait. This cue overlaps the one before it.

5
00:00:15,000 --> 00:00:16,500
Three lines
is one line
too many here.

6
00:00:16,500 --> 00:00:25,000
This cue stays on screen for eight and a half seconds which is too long.
"""


DEMO_SRT_ES = """1
00:00:01,000 --> 00:00:04,000
No sabia que ibas a volver tan pronto a la casa.

2
00:00:04,000 --> 00:00:06,500
Dijo que el operativo
empieza esta tarde, listo.

3
00:00:10,000 --> 00:00:12,000
¿Quien te lo dijo? ¿Fue Raquel Murillo o fue el Profesor quien hablo?

4
00:00:12,000 --> 00:00:14,000
Nadie lo sabe todavia.
"""


def main():
    p = argparse.ArgumentParser(description="Audit SRT/WebVTT caption quality and find AD-insertable gaps.")
    p.add_argument("file", nargs="?", help="Path to .srt or .vtt file")
    p.add_argument("--json", help="Write full report to this path")
    p.add_argument("--demo", action="store_true", help="Run on the built-in English demo file")
    p.add_argument("--demo-es", action="store_true", help="Run on the built-in Spanish demo with Spanish thresholds")
    p.add_argument("--lang", default="en", choices=sorted(LANG_PROFILES), help="Threshold profile (default: en)")
    args = p.parse_args()

    if args.demo_es:
        raw, label = DEMO_SRT_ES, "built-in Spanish demo"
        args.lang = "es"
    elif args.demo:
        raw, label = DEMO_SRT, "built-in demo"
    elif args.file:
        with open(args.file, encoding="utf-8", errors="replace") as f:
            raw = f.read()
        label = args.file
    else:
        p.print_help()
        sys.exit(1)

    report = audit(parse_captions(raw), label, lang=args.lang)
    s = report.summary

    print(f"\nCaption audit: {report.file}")
    print(f"  cues: {s['cues']}   span: {report.duration_covered}s")
    print(f"  violations: {s['violations_total']} across {s['violation_rate_pct']}% of cues")
    for rule, n in sorted(s.get("violations_by_rule", {}).items()):
        print(f"    {rule:14s} {n}")
    print(f"  AD-insertable gaps (>= {AD_GAP_SECONDS}s): {s['ad_insertable_gaps']}, "
          f"total {s['ad_describable_seconds']}s describable")
    if report.violations:
        print("\n  first violations:")
        for v in report.violations[:5]:
            print(f"    cue {v['cue']:>3} @{v['start']:>8.2f}s  {v['rule']:14s} {v['detail']}")
    if report.ad_gaps:
        print("\n  AD gaps:")
        for g in report.ad_gaps[:5]:
            print(f"    after cue {g['after_cue']:>3}: {g['start']}s to {g['end']}s ({g['seconds']}s)")

    if args.json:
        with open(args.json, "w") as f:
            json.dump(asdict(report), f, indent=2)
        print(f"\n  full report written to {args.json}")


if __name__ == "__main__":
    main()
