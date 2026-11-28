#!/usr/bin/env python3
"""BM25 + time-decay (0.95^months) Top-K retriever for Curioz CASE_MEMORY.jsonl (Python 3.9 stdlib)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
from typing import Any


TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def _months_since(date_str: str) -> float:
    try:
        dt = datetime.strptime(date_str[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        days = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 86400.0)
        return days / 30.4375
    except Exception:  # noqa: BLE001
        return 0.0


def retrieve_top_k(case_file: Path, query: str, top_k: int = 3) -> list[dict[str, Any]]:
    if not case_file.is_file():
        return []
    records = [json.loads(ln) for ln in case_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not records:
        return []

    q_tokens = _tokenize(query)
    if not q_tokens:
        return records[:top_k]

    docs_tokens = [
        _tokenize(f"{r.get('venture','')} {' '.join(r.get('tags') or [])} {r.get('lesson','')}")
        for r in records
    ]
    avgdl = sum(len(d) for d in docs_tokens) / max(1, len(docs_tokens))
    N = len(docs_tokens)
    df = {qt: sum(1 for d in docs_tokens if qt in d) for qt in set(q_tokens)}

    k1, b = 1.2, 0.75
    scored: list[tuple[float, dict[str, Any]]] = []
    for rec, d_toks in zip(records, docs_tokens):
        dl = len(d_toks) or 1
        bm25 = 0.0
        for qt in q_tokens:
            tf = d_toks.count(qt)
            if tf == 0:
                continue
            idf = math.log((N - df[qt] + 0.5) / (df[qt] + 0.5) + 1.0)
            bm25 += idf * ((tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dl / avgdl)))

        is_axiom = rec.get("kind") == "verified_axiom"
        decay = 1.0 if is_axiom else (0.95 ** _months_since(str(rec.get("date") or "")))
        severity = float(rec.get("severity") or 1.0)
        score = bm25 * severity * decay
        if score > 0:
            scored.append((score, {**rec, "_score": round(score, 4)}))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item[1] for item in scored[:top_k]]


def main() -> int:
    ap = argparse.ArgumentParser(description="Retrieve Top-K relevant Curioz case memories.")
    ap.add_argument("--hq-dir", default=str(Path.home() / "dev" / "curioz-org" / "hq"))
    ap.add_argument("--query", required=True)
    ap.add_argument("--top-k", type=int, default=3)
    args = ap.parse_args()

    cases = retrieve_top_k(Path(args.hq_dir) / "knowledge" / "CASE_MEMORY.jsonl", args.query, args.top_k)
    print(json.dumps(cases, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
