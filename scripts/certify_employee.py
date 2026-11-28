#!/usr/bin/env python3
"""Curioz Academy 5-Scenario Certification & Anti-Sycophancy Structural Auditor (Python 3.9 stdlib)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys


SLOP_WORDS = ("unleash", "elevate", "synergy", "seamless", "game-changing", "revolutionize", "tapestry")


def audit_agent_file(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    errs: list[str] = []
    if len(text) / 4.0 > 1500:
        errs.append(f"Exceeds 1,500-token persona budget (~{int(len(text)/4)} tokens).")
    if not re.match(r"^---\s*\n.*?\n---\s*\n", text, flags=re.DOTALL):
        errs.append("Missing YAML frontmatter.")
    lower = text.lower()
    for label, marker in (
        ("Asymmetric KPI", "asymmetric kpi"),
        ("Known Blind Spot", "blind spot"),
        ("Constructive Conflict / Dissent", ("conflict", "challenge", "dissent", "push back")),
    ):
        if isinstance(marker, tuple):
            if not any(m in lower for m in marker):
                errs.append(f"Missing {label} directive (anti-sycophancy requirement).")
        elif marker not in lower:
            errs.append(f"Missing {label} section.")
    for w in SLOP_WORDS:
        if re.search(rf"\b{re.escape(w)}\b", lower):
            errs.append(f"Contains banned AI-slop word: '{w}'")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description="Certify all active Curioz AI employees against Academy bar.")
    ap.add_argument("--repo-root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--hq-dir", default=None)
    args = ap.parse_args()

    repo_root = Path(args.repo_root).expanduser().resolve()
    hq_dir = Path(args.hq_dir).expanduser().resolve() if args.hq_dir else (repo_root / "hq")
    agent_files = sorted(
        list((repo_root / "plugins" / "curioz-hq" / "agents").glob("*.md"))
        + list((repo_root / "plugins" / "curioz-tech-studio" / "agents").glob("*.md"))
    )
    failures: dict[str, list[str]] = {}
    for af in agent_files:
        errs = audit_agent_file(af)
        if errs:
            failures[af.stem] = errs

    if failures:
        print("CERTIFICATION FAILED:")
        for slug, errs in failures.items():
            print(f"  {slug}: {errs}")
        return 1

    print(f"CERTIFIED {len(agent_files)} active Curioz employees (0 slop, all anti-sycophancy & KPI checks passed).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
