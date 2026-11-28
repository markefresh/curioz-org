#!/usr/bin/env python3
"""Scaffold Tier 2 per-venture .curioz/ memory safely alongside Meridian's .brand/ (Python 3.9 stdlib)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path


def scaffold_venture(venture: str, target_dir: Path, tranche: str, pricing: str) -> Path:
    curioz_dir = target_dir.expanduser().resolve() / ".curioz"
    curioz_dir.mkdir(parents=True, exist_ok=True)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    files = {
        "VENTURE_MANIFEST.yaml": (
            f"venture_id: {venture}\n"
            f"initialized_utc: {today}\n"
            f"active_tranche: {tranche}\n"
            "brand_dir: ../.brand\n"
            "single_writer_owner: curioz\n"
        ),
        "PRD_AND_ROADMAP.md": (
            f"# {venture.title()} — PRD & Roadmap\n\n"
            "## Core Problem & Blended-Family / Lifestyle JTBD\n- Define target friction and <3 min Aha moment.\n\n"
            "## Retention & Viral Loop Hypothesis\n- Target D30 retention and Day-1 K-factor invite loop.\n\n"
            "## Kill Criteria\n- Pre-registered thresholds verified via PostHog & Tomasz.\n"
        ),
        "ARCHITECTURE_AND_SECURITY.md": (
            f"# {venture.title()} — Architecture & Security\n\n"
            "- Boring-tech stack, family-data isolation (STRIDE), Hybrid App Store IAP (15% SBP) + Stripe web parity.\n"
            "- Two-Stage Gemini AI: unthrottled Beta quality + quiet per-household token telemetry + runaway-bug circuit breaker.\n"
        ),
        "UNIT_ECONOMICS.md": (
            f"# {venture.title()} — Unit Economics\n\n"
            f"- **Pricing Tier**: {pricing} household subscription\n"
            "- **Checkout Channels**: Hybrid Apple/Google IAP (15% SBP up to $1M/yr) + natural Stripe web funnels (2.9% + $0.30)\n"
            "- **AI COGS**: Quietly instrumented Gemini API cost per household during Beta/V1; post-PMF routing target <= $2.00/mo\n"
            "- **Target Gross Margin & Payback**: >= 72–80% blended GM, LTV:CAC >= 3:1, CAC payback <= 6 months\n"
        ),
        "SPRINT_STATE.md": f"# {venture.title()} — Active Sprint State\n\n- Updated: {today}\n- Status: Initialized\n",
        "DECISION_LOG.jsonl": "",
        "EXPERIMENTS.md": f"# {venture.title()} — Cheap-Test Experiments\n\nSynced with `hq/knowledge/experiments/experiments.jsonl`.\n",
    }

    for fname, body in files.items():
        fpath = curioz_dir / fname
        if not fpath.exists():
            fpath.write_text(body, encoding="utf-8")
    return curioz_dir


def main() -> int:
    ap = argparse.ArgumentParser(description="Initialize .curioz/ venture memory beside .brand/.")
    ap.add_argument("--venture", required=True)
    ap.add_argument("--path", required=True)
    ap.add_argument("--tranche", default="H1")
    ap.add_argument("--pricing", default="$15-$25/mo")
    args = ap.parse_args()

    out = scaffold_venture(args.venture, Path(args.path), args.tranche, args.pricing)
    print(f"Initialized {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
