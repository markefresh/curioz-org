---
name: curioz-academy-and-retro
description: >-
  Run Curioz Academy employee certification, CCIL Loop 2 outcome attribution
  (Brier score + Cassandra dissent credit), BM25 Case Memory retrieval, and
  Board retrospectives (curioz-hr + curioz-research-ai).
---

# Curioz Academy & Recursive Retro (`curioz-academy-and-retro`)

Keep every Curioz employee calibrated against empirical outcomes, founder taste, and anti-sycophancy standards.

## Workflows
1. **Certify Active Roster (`curioz-hr`)**:
   ```bash
   python3 ~/dev/curioz-org/scripts/certify_employee.py --hq-dir ~/dev/curioz-org/hq
   ```
   Verifies token caps (`<= 1,500` tokens/role), Asymmetric KPIs, Constructive Conflict directives, Known Blind Spots, and zero AI slop across all active roles.
2. **Retrieve Top-3 Relevant Case Lessons**:
   ```bash
   python3 ~/dev/curioz-org/scripts/case_retrieval.py --hq-dir ~/dev/curioz-org/hq --query "<topic>" --top-k 3
   ```
3. **Run CCIL Loop 2 Outcome Attribution (`curioz-hr` + `curioz-research-ai`)**:
   ```bash
   python3 ~/dev/curioz-org/scripts/ccil_attribute.py --hq-dir ~/dev/curioz-org/hq --outcomes <outcomes.json>
   ```
   Computes Brier Score `(p - o)^2`, awards `cassandra_win` for vindicated dissenters, applies Year-1 Small-Sample Fallback when `n < 8`, updates `<= 280`-char replace-only Coaching Mandates, and logs verified wins/scars into `CASE_MEMORY.jsonl`.
