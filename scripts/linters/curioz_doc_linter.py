#!/usr/bin/env python3
"""Schema-driven Curioz document & anti-slop deterministic linter (Python 3.9 stdlib)."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys


BANNED_SLOP_WORDS = [
    "delve", "unleash", "unlock", "elevate", "empower", "revolutionize",
    "supercharge", "reimagine", "streamline", "harness", "spearhead",
    "seamless", "seamlessly", "game-changing", "game changer", "cutting-edge",
    "next-gen", "groundbreaking", "bespoke", "holistic", "robust",
    "frictionless", "unprecedented", "world-class", "effortless",
    "effortlessly", "synergy", "synergistic", "tapestry", "beacon",
    "paradigm", "testament",
]

BANNED_SLOP_PATTERNS = [
    ("trope_not_just_but", r"\b(?:it(?:'s| is)\s+)?not\s+just\s+[^.!?\n]{1,60}(?:—|--|,|;|\bbut\b)\s*(?:it(?:'s| is)\s+)?"),
    ("trope_fast_paced", r"\bin today(?:'s|’s)\s+(?:fast-paced|ever-evolving|digital|modern)\b"),
    ("trope_gone_are_the_days", r"\bgone are the days\b"),
    ("trope_digital_landscape", r"\b(?:digital|competitive|evolving)\s+landscape\b"),
]

PROFILES = {
    "prd": {
        "required_keywords": ["problem", "retention", "viral", "kill"],
        "max_words": 4000,
        "slop_gate": True,
    },
    "weekly_brief": {
        "required_keywords": ["cash", "dissent", "priorit"],
        "max_words": 600,
        "slop_gate": True,
    },
    "memo": {
        "required_keywords": ["decision", "risk"],
        "max_words": 2000,
        "slop_gate": True,
    },
    "podcast_brief": {
        "required_keywords": ["hook", "hearth", "clip"],
        "max_words": 2500,
        "slop_gate": True,
    },
    "legal_triage": {
        "required_keywords": ["risk", "compliant", "counsel"],
        "max_words": 2500,
        "slop_gate": False,
    },
}


def lint_text(text: str, profile_name: str) -> list[str]:
    if profile_name not in PROFILES:
        raise ValueError(f"Unknown profile {profile_name!r}; expected {list(PROFILES)}")
    spec = PROFILES[profile_name]
    errors: list[str] = []

    words = text.split()
    if len(words) > spec["max_words"]:
        errors.append(f"Word count {len(words)} exceeds {profile_name} max of {spec['max_words']}.")

    lower = text.lower()
    for kw in spec["required_keywords"]:
        if kw not in lower:
            errors.append(f"Missing required {profile_name} element containing '{kw}'.")

    if spec["slop_gate"]:
        word_re = re.compile(r"\b(" + "|".join(re.escape(w) for w in BANNED_SLOP_WORDS) + r")\b", re.IGNORECASE)
        for idx, line in enumerate(text.splitlines(), start=1):
            for m in word_re.finditer(line):
                errors.append(f"Line {idx}: banned AI-slop word '{m.group(0)}'")
            for rname, pat in BANNED_SLOP_PATTERNS:
                for m in re.finditer(pat, line, re.IGNORECASE):
                    errors.append(f"Line {idx}: banned trope [{rname}] '{m.group(0).strip()}'")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description="Lint Curioz PRDs, briefs, memos, and legal triage docs.")
    ap.add_argument("--profile", required=True, choices=sorted(PROFILES.keys()))
    ap.add_argument("file")
    args = ap.parse_args()

    path = Path(args.file).expanduser()
    if not path.is_file():
        print(f"FAIL: File not found: {path}", file=sys.stderr)
        return 1
    errs = lint_text(path.read_text(encoding="utf-8"), args.profile)
    if errs:
        print(f"FAIL [{args.profile}] {path.name}:")
        for e in errs:
            print(f"  - {e}")
        return 1
    print(f"PASS [{args.profile}] {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
