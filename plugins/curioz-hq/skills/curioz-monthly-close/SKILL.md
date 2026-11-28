---
name: curioz-monthly-close
description: >-
  Execute Workflow D (Monthly Financial Close & <=5-page Board Packet): inspect
  read-only Treasury & Stripe snapshots, verify S-Corp waterfall & unit
  economics with financial_model_linter.py, and compile Board Packet.
---

# Curioz Monthly Close & Board Packet (`curioz-monthly-close`)

Run on the 1st–5th business day of each month (`curioz-cfo` + `curioz-data-analytics` + `curioz-cos`):

1. **Pull Read-Only Financial Snapshots**:
   - Call `treasury_get_barbell_snapshot()`, `treasury_get_stripe_mrr_summary()`, and `treasury_monthly_close_checklist(month_yyyy_mm)` via `curioz-treasury-mcp`.
   - Call `media_posthog_query_stub()` (`curioz-media-analytics-mcp`) for Hearth D30 retention, K-factor, and per-household Gemini COGS.
2. **Audit S-Corp Waterfall & Models**:
   - Run `treasury_check_scorp_waterfall(monthly_net_profit_usd, reasonable_w2_floor_met)`.
   - Validate ledger & venture unit economics:
     ```bash
     python3 ~/dev/curioz-org/scripts/linters/financial_model_linter.py ~/dev/curioz-org/hq/finance/CAPITAL_ALLOCATION_800K.json
     ```
3. **Compile `<= 5`-Page Board Packet (`curioz-cos`)**:
   - Summarize Venture P&L, `$800K` Barbell tracker, Hybrid Checkout + Gemini COGS, CCIL Loop 2 scorecard, and verbatim unresolved dissents via `hq_write_memo(kind="board_packet", ...)`.
