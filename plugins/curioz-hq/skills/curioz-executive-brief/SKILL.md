---
name: curioz-executive-brief
description: >-
  Generate Curioz Daily Pulses, <=600-word Weekly Executive Briefs, <=5-page
  Monthly Board Packets, and structured Internal Comms memos/RFCs grounded in
  curioz-hq-memory without exceeding Elizabeth & Mark's <=3 hrs/week time budget.
---

# Curioz Executive Brief (`curioz-executive-brief`)

Produce crisp, decision-ready executive communications for **Elizabeth** (Real-World CEO) and **Mark** (Board Co-Chair) while protecting their `<= 2.5–3 hrs/week` oversight cap.

## Steps

1. **Pull Live HQ Context**:
   - Call `hq_check_budget_status()` to check `$800K` Barbell buckets, freeze status, and queued approval tickets.
   - Call `hq_list_docs("strategy")` and `hq_list_docs("comms/weekly-briefs")` and read the latest `DECISION_LOG.jsonl`, `PORTFOLIO_OKRS.md`, and recent memos.
2. **Enforce Format & Length Limits**:
   - **Daily Pulse**: Exception-only (`<= 150 words`) covering cash/burn anomalies, P0 alerts, and pending Tier 3 approvals.
   - **Weekly Executive Brief**: Strictly **`<= 600 words`** structured as:
     1. *Top-Line Scorecard* (Cash, Burn vs. Plan, Active Tranches)
     2. *Venture Pulse* (Hearth + Podcast progress vs. OKRs)
     3. *Decisions Needed from Elizabeth or Mark* (link `PENDING-*` tickets)
     4. *Unresolved Dissents* (verbatim, never sanitized)
     5. *Next Week Top 3 Priorities*
   - **Monthly Board Packet**: Strictly **`<= 5 pages`** covering Venture P&L, `$800K` Barbell Tracker, Unit Economics (Hybrid IAP/Stripe + Gemini COGS), Tranche Gates, and CCIL outcomes.
3. **Persist via MCP**:
   - Write the artifact with `hq_write_memo(kind=..., slug=..., title=..., author="curioz-cos", body=...)`.
   - Remind the user that human-readable copies mirror to `board-exports/` on next `install-or-sync.sh` run.
