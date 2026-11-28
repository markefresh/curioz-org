#!/usr/bin/env python3
"""CCIL Loop 2 Outcome Attribution Engine: Brier Scores, Cassandra Dissent & <=280ch Mandates (Python 3.9 stdlib)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


def compute_brier(confidence_p: float, outcome: int) -> float:
    return round((float(confidence_p) - int(outcome)) ** 2, 4)


def run_attribution(hq_dir: Path, outcomes_file: Path | None) -> dict[str, Any]:
    dec_path = hq_dir / "strategy" / "DECISION_LOG.jsonl"
    ledger_path = hq_dir / "hr" / "performance_ledger.jsonl"
    ledger_md_path = hq_dir / "hr" / "PERFORMANCE_LEDGER.md"
    case_path = hq_dir / "knowledge" / "CASE_MEMORY.jsonl"

    decisions = [json.loads(ln) for ln in dec_path.read_text(encoding="utf-8").splitlines() if ln.strip()] if dec_path.is_file() else []
    ledger = [json.loads(ln) for ln in ledger_path.read_text(encoding="utf-8").splitlines() if ln.strip()] if ledger_path.is_file() else []
    by_slug = {row["slug"]: row for row in ledger}

    outcomes_map: dict[str, dict[str, Any]] = {}
    if outcomes_file and outcomes_file.is_file():
        raw_out = json.loads(outcomes_file.read_text(encoding="utf-8"))
        if isinstance(raw_out, list):
            for item in raw_out:
                outcomes_map[str(item["decision_id"])] = item
        elif isinstance(raw_out, dict):
            outcomes_map = raw_out

    graded: list[dict[str, Any]] = []
    new_cases: list[dict[str, Any]] = []
    existing_case_ids = set()
    if case_path.is_file():
        for ln in case_path.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                existing_case_ids.add(json.loads(ln).get("case_id"))

    for dec in decisions:
        did = str(dec.get("decision_id"))
        if did not in outcomes_map:
            continue
        out_entry = outcomes_map[did]
        o_val = int(out_entry["outcome"])
        if o_val not in (0, 1):
            raise ValueError(f"Outcome for {did} must be 0 or 1; got {o_val}")
        p = float(dec.get("confidence_p", 0.5))
        bs = compute_brier(p, o_val)
        owner_slug = str(dec.get("owner") or "")
        graded.append({"decision_id": did, "owner": owner_slug, "confidence_p": p, "outcome": o_val, "brier_score": bs})

        if owner_slug in by_slug:
            if o_val == 1:
                by_slug[owner_slug]["wins"] = int(by_slug[owner_slug].get("wins", 0)) + 1
            else:
                by_slug[owner_slug]["coaching_flags"] = int(by_slug[owner_slug].get("coaching_flags", 0)) + 1
                note = str(out_entry.get("lesson") or f"Missed forecast {did} (p={p}); calibrate kill criteria.").strip()
                by_slug[owner_slug]["coaching_mandate"] = note[:280]

        # Cassandra dissent credit: dissenter flagged failure and outcome failed (o == 0)
        if o_val == 0:
            for d_entry in dec.get("dissenters") or []:
                d_slug = d_entry.get("slug") if isinstance(d_entry, dict) else str(d_entry).split()[0]
                if d_slug in by_slug:
                    by_slug[d_slug]["cassandra_wins"] = int(by_slug[d_slug].get("cassandra_wins", 0)) + 1

        cid = f"CASE-{did}"
        if cid not in existing_case_ids and out_entry.get("lesson"):
            new_cases.append({
                "case_id": cid,
                "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                "venture": str(out_entry.get("venture") or "curioz"),
                "tags": list(out_entry.get("tags") or [did.lower()]),
                "kind": "verified_win" if o_val == 1 else "verified_scar",
                "severity": 1.0 if o_val == 0 else 0.85,
                "lesson": str(out_entry["lesson"]).strip(),
            })

    small_sample_fallback = len(graded) < 8
    # Persist updated ledger (enforcing <= 280 char replace-only mandates)
    if ledger:
        lines = []
        for row in ledger:
            if "coaching_mandate" in row:
                row["coaching_mandate"] = str(row["coaching_mandate"])[:280]
            lines.append(json.dumps(row, ensure_ascii=False))
        ledger_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        md_lines = [
            "# Curioz Employee Performance Ledger (Live CCIL Loop 2)",
            "",
            f"- **Mode**: `{'YEAR_1_SMALL_SAMPLE_FALLBACK (n < 8)' if small_sample_fallback else 'FULL_BRIER_WINDOW (n >= 8)'}`",
            f"- **Resolved Forecasts Graded**: `{len(graded)}`",
            "",
        ]
        for row in ledger:
            md_lines.append(
                f"- **`{row['slug']}` ({row['name']})** — Wins: `{row.get('wins',0)}` | "
                f"Cassandra: `{row.get('cassandra_wins',0)}` | Flags: `{row.get('coaching_flags',0)}` | "
                f"Mandate: {row.get('coaching_mandate','')}"
            )
        ledger_md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    if new_cases:
        with open(case_path, "a", encoding="utf-8") as fh:
            for c in new_cases:
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")

    avg_brier = round(sum(g["brier_score"] for g in graded) / len(graded), 4) if graded else None
    return {
        "graded_count": len(graded),
        "small_sample_fallback_active": small_sample_fallback,
        "mean_brier_score": avg_brier,
        "new_cases_logged": len(new_cases),
        "graded": graded,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Run CCIL Loop 2 Outcome Attribution.")
    ap.add_argument("--hq-dir", default=str(Path.home() / "dev" / "curioz-org" / "hq"))
    ap.add_argument("--outcomes", default=None, help="JSON file mapping decision_id -> {outcome: 0|1, lesson: ...}")
    args = ap.parse_args()

    res = run_attribution(Path(args.hq_dir).expanduser(), Path(args.outcomes).expanduser() if args.outcomes else None)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
