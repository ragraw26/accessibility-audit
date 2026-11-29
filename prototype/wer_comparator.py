#!/usr/bin/env python3
"""
wer_comparator.py

Compares a caption file (or any hypothesis text) against a reference
transcript and reports word error rate, broken down in the way that
actually matters for accessibility: overall WER, then named-entity error
rate scored separately.

Why the separate entity metric: a caption track can score a respectable
overall WER while still garbling every character name in the show, and
names are what dialogue is about. Standard WER treats "Ehrmantraut" and
"the" as equally weighted words. This tool scores them separately, which
is the measurement bridge between tokenizer fragmentation predictions and
real caption files.

Metrics:
  WER = (substitutions + deletions + insertions) / reference word count,
  computed via word-level Levenshtein alignment with backtrace.
  Entity error rate = share of entity occurrences in the reference whose
  aligned hypothesis words are not an exact match. Multi-word entities
  count as wrong if any of their words is wrong.

Usage:
  python3 wer_comparator.py reference.txt hypothesis.srt --entities "Ehrmantraut,Gi-hun"
  python3 wer_comparator.py reference.txt hypothesis.txt --entities-file names.txt --json report.json
  python3 wer_comparator.py --demo

Accepts .srt/.vtt (cue text extracted, timestamps ignored) or plain text
on either side. Standard library only.

Intended real-world workflow (runs on your own machine, not covered here):
pull a YouTube Creative Commons clip's auto-captions plus a human
transcript, or run Whisper locally as the hypothesis side, then score
before and after entity-grounded correction. Two invocations of this tool
produce the before/after table.
"""

import argparse
import json
import re
import sys

# ---------- text handling ----------

def extract_text(raw: str) -> str:
    """If input looks like SRT/WebVTT, keep only cue text lines."""
    raw = raw.replace("\r\n", "\n")
    if "-->" not in raw:
        return raw
    lines = []
    for line in raw.split("\n"):
        s = line.strip()
        if not s or s == "WEBVTT" or "-->" in s or re.fullmatch(r"\d+", s):
            continue
        lines.append(re.sub(r"<[^>]+>", "", s))
    return " ".join(lines)


def tokenize(text: str):
    """Lowercase, strip punctuation except intra-word apostrophes and
    hyphens (Gi-hun stays one token), split on whitespace."""
    text = text.lower()
    text = re.sub(r"[^\w\s'\-]", " ", text)
    return [t.strip("'-") for t in text.split() if t.strip("'-")]


# ---------- alignment ----------

def align(ref, hyp):
    """Word-level Levenshtein with backtrace.
    Returns list of ops: (op, ref_idx, hyp_idx) where op in
    match|sub|del|ins; ref_idx/hyp_idx are None where not applicable."""
    R, H = len(ref), len(hyp)
    # dp[i][j] = cost of aligning ref[:i] with hyp[:j]
    dp = [[0] * (H + 1) for _ in range(R + 1)]
    for i in range(1, R + 1):
        dp[i][0] = i
    for j in range(1, H + 1):
        dp[0][j] = j
    for i in range(1, R + 1):
        for j in range(1, H + 1):
            if ref[i - 1] == hyp[j - 1]:
                dp[i][j] = dp[i - 1][j - 1]
            else:
                dp[i][j] = 1 + min(dp[i - 1][j - 1],   # sub
                                   dp[i - 1][j],       # del
                                   dp[i][j - 1])       # ins
    ops = []
    i, j = R, H
    while i > 0 or j > 0:
        if i > 0 and j > 0 and ref[i - 1] == hyp[j - 1] and dp[i][j] == dp[i - 1][j - 1]:
            ops.append(("match", i - 1, j - 1)); i -= 1; j -= 1
        elif i > 0 and j > 0 and dp[i][j] == dp[i - 1][j - 1] + 1:
            ops.append(("sub", i - 1, j - 1)); i -= 1; j -= 1
        elif i > 0 and dp[i][j] == dp[i - 1][j] + 1:
            ops.append(("del", i - 1, None)); i -= 1
        else:
            ops.append(("ins", None, j - 1)); j -= 1
    ops.reverse()
    return ops


# ---------- scoring ----------

def score(ref_text: str, hyp_text: str, entities=None):
    ref = tokenize(ref_text)
    hyp = tokenize(hyp_text)
    ops = align(ref, hyp)

    counts = {"match": 0, "sub": 0, "del": 0, "ins": 0}
    for op, _, _ in ops:
        counts[op] += 1
    errors = counts["sub"] + counts["del"] + counts["ins"]
    wer = errors / len(ref) if ref else 0.0

    # map: ref index -> op (for entity scoring)
    ref_op = {}
    ref_hyp_word = {}
    for op, ri, hi in ops:
        if ri is not None:
            ref_op[ri] = op
            ref_hyp_word[ri] = hyp[hi] if hi is not None else None

    entity_report = None
    if entities:
        ent_tokens = [tokenize(e) for e in entities if e.strip()]
        occurrences = []
        for ent in ent_tokens:
            n = len(ent)
            if n == 0:
                continue
            for i in range(len(ref) - n + 1):
                if ref[i:i + n] == ent:
                    ok = all(ref_op.get(i + k) == "match" for k in range(n))
                    occurrences.append({
                        "entity": " ".join(ent),
                        "ref_position": i,
                        "correct": ok,
                        "hypothesis_rendering": " ".join(
                            (ref_hyp_word.get(i + k) or "[missing]") for k in range(n)),
                    })
        wrong = [o for o in occurrences if not o["correct"]]
        entity_report = {
            "entity_occurrences": len(occurrences),
            "entity_errors": len(wrong),
            "entity_error_rate": round(len(wrong) / len(occurrences), 4) if occurrences else None,
            "errors": wrong,
        }

    return {
        "reference_words": len(ref),
        "hypothesis_words": len(hyp),
        "wer": round(wer, 4),
        "substitutions": counts["sub"],
        "deletions": counts["del"],
        "insertions": counts["ins"],
        "entity_analysis": entity_report,
    }


# ---------- demo ----------

DEMO_REFERENCE = (
    "Mike Ehrmantraut warned Jesse Pinkman that Heisenberg was meeting "
    "Gus Fring tonight. Meanwhile Kang Sae-byeok watched from the stairs "
    "and said nothing at all."
)
DEMO_ASR = (
    "Mike Ear man trout warned Jesse Pink man that Heis en berg was meeting "
    "Gus Fring tonight. Meanwhile Kang Say Byeok watched from the stairs "
    "and said nothing at all."
)
DEMO_CORRECTED = DEMO_REFERENCE  # what entity-grounded correction restores
DEMO_ENTITIES = ["Ehrmantraut", "Jesse Pinkman", "Heisenberg", "Gus Fring", "Sae-byeok"]


def print_result(label, res):
    print(f"\n{label}")
    print(f"  WER: {res['wer']*100:.1f}%  "
          f"(sub {res['substitutions']}, del {res['deletions']}, ins {res['insertions']} "
          f"over {res['reference_words']} reference words)")
    ea = res["entity_analysis"]
    if ea:
        rate = ea["entity_error_rate"]
        print(f"  entity error rate: {rate*100:.1f}%  "
              f"({ea['entity_errors']} of {ea['entity_occurrences']} entity occurrences wrong)")
        for e in ea["errors"][:6]:
            print(f"    '{e['entity']}' rendered as '{e['hypothesis_rendering']}'")


def main():
    p = argparse.ArgumentParser(description="WER and named-entity error rate between reference and captions.")
    p.add_argument("reference", nargs="?", help="Reference transcript (.txt/.srt/.vtt)")
    p.add_argument("hypothesis", nargs="?", help="Captions to score (.txt/.srt/.vtt)")
    p.add_argument("--entities", help="Comma-separated entity names")
    p.add_argument("--entities-file", help="File with one entity per line")
    p.add_argument("--json", help="Write full report to this path")
    p.add_argument("--demo", action="store_true", help="Run the built-in before/after demo")
    args = p.parse_args()

    if args.demo:
        before = score(DEMO_REFERENCE, DEMO_ASR, DEMO_ENTITIES)
        after = score(DEMO_REFERENCE, DEMO_CORRECTED, DEMO_ENTITIES)
        print("Demo: raw ASR vs entity-grounded correction, scored against the same reference.")
        print_result("BEFORE (raw ASR output)", before)
        print_result("AFTER (entity-grounded correction)", after)
        if args.json:
            json.dump({"before": before, "after": after}, open(args.json, "w"), indent=2)
            print(f"\nreport written to {args.json}")
        return

    if not (args.reference and args.hypothesis):
        p.print_help(); sys.exit(1)

    entities = []
    if args.entities:
        entities += [e.strip() for e in args.entities.split(",")]
    if args.entities_file:
        entities += [l.strip() for l in open(args.entities_file) if l.strip()]

    ref = extract_text(open(args.reference, encoding="utf-8", errors="replace").read())
    hyp = extract_text(open(args.hypothesis, encoding="utf-8", errors="replace").read())
    res = score(ref, hyp, entities or None)
    print_result(f"{args.hypothesis} vs {args.reference}", res)
    if args.json:
        json.dump(res, open(args.json, "w"), indent=2)
        print(f"\nreport written to {args.json}")


if __name__ == "__main__":
    main()
