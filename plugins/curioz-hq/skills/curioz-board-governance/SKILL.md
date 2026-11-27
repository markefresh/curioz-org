---
name: curioz-board-governance
description: >-
  Manage Curioz Tier 3 approval tickets, Board Dissent memos, $800K Barbell
  tranche checks, and pre-registered DECISION_LOG.jsonl forecasts.
---

# Curioz Board Governance (`curioz-board-governance`)

Handle high-impact decisions, constructive dissent against founder premises, and zero-trust Tier 3 spend/tranche approvals safely.

## 1. Staging a Tier 3 Approval Ticket (`> $1,000`, Tranche Unlock, Contract, Prod Release)
1. Never attempt to create or edit `APPROVED-*.json` (hooks and MCP strictly block it).
2. Verify remaining tranche room via `hq_check_budget_status()`.
3. Call `hq_create_approval_ticket(action_type, amount_usd, bucket, summary, requested_by)` to generate `hq/comms/approval-queue/PENDING-*.json`.
4. Give Elizabeth or Mark the exact one-line terminal command to approve from macOS:
   ```bash
   python3 ~/dev/curioz-org/scripts/board_approve.py approve hq/comms/approval-queue/<PENDING_FILE>.json --director elizabeth
   ```
   *(Either `elizabeth` OR `mark` may sign; if `amount_usd > 5000` or tranche unlock, draft a 3-line Partner FYI memo via `hq_write_memo` for the other Director.)*

## 2. Issuing a Board Dissent Memo (Loyal Opposition)
When financial math, security, legal compliance, or user telemetry contradicts a Board premise:
1. Draft a 4-part dissent memo via `hq_write_memo(kind="memo", ...)`:
   - **Steelman Founder Intent**
   - **Evidence Fault Line** (exact numbers, statute, or user telemetry)
   - **Quantified Downside + Load-Bearing Alternative** (or `$500–$5K` cheap test)
   - **Call for Board Ruling**
2. Once a Director rules, log both the ruling and `dissenters` via `hq_log_decision(...)` with explicit `confidence_p`, `eval_date`, `metric`, and `target_threshold`.
