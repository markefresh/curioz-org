#!/usr/bin/env python3
"""Deterministic financial model & capital allocation linter for Curioz (Python 3.9 stdlib)."""

from __future__ import annotations

import json
from pathlib import Path
import sys


def lint_capital_json(path: Path) -> list[str]:
    errs: list[str] = []
    data = json.loads(path.read_text(encoding="utf-8"))
    total_declared = float(data.get("total_capital_usd") or 0)
    buckets = data.get("buckets") or {}
    bucket_sum = sum(float(b.get("allocated_usd") or 0) for b in buckets.values())
    if abs(bucket_sum - total_declared) > 0.01:
        errs.append(f"Bucket sum ${bucket_sum:,.2f} != total_capital_usd ${total_declared:,.2f}.")

    gov = data.get("governance") or {}
    fortress = float((buckets.get("fortress_reserve") or {}).get("allocated_usd") or 0)
    if fortress < float(gov.get("fortress_reserve_usd") or 200000):
        errs.append("Fortress reserve bucket below governance fortress_reserve_usd.")
    if (buckets.get("fortress_reserve") or {}).get("status") != "LOCKED":
        errs.append("Fortress reserve bucket status must be LOCKED.")
    if float(gov.get("tier3_approvers_required") or 0) < 1:
        errs.append("tier3_approvers_required must be >= 1.")
    return errs


def lint_unit_economics_md(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8").lower()
    errs: list[str] = []
    for label, tokens in (
        ("pricing tier", ("$", "pricing", "month")),
        ("checkout fee / IAP or Stripe", ("stripe", "iap", "app store")),
        ("Gemini / AI COGS", ("gemini", "cogs")),
        ("LTV/CAC or payback target", ("ltv", "cac", "payback")),
        ("gross margin", ("margin", "gm")),
    ):
        if not any(t in text for t in tokens):
            errs.append(f"Missing required unit-economics element: {label}.")
    return errs


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: financial_model_linter.py <CAPITAL_ALLOCATION_800K.json | UNIT_ECONOMICS.md>", file=sys.stderr)
        return 1
    target = Path(sys.argv[1]).expanduser()
    if not target.is_file():
        print(f"FAIL: File not found: {target}", file=sys.stderr)
        return 1

    errs = lint_capital_json(target) if target.suffix == ".json" else lint_unit_economics_md(target)
    if errs:
        print(f"FAIL {target.name}:")
        for e in errs:
            print(f"  - {e}")
        return 1
    print(f"PASS {target.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
