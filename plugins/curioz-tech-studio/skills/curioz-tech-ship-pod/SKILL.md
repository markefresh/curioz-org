---
name: curioz-tech-ship-pod
description: >-
  Run Workflow A (Tech Ship Pod) for Hearth: CPO PRD + doc lint -> CTO design
  & Gemini telemetry -> Staff Dev build -> Security & QA deterministic gates.
---

# Curioz Tech Ship Pod (`curioz-tech-ship-pod`)

Execute end-to-end feature delivery for **Hearth** using a tight 4–5 agent micro-pod:

1. **Ground**: Inspect `<workspace>/.curioz/` (PRD, architecture, sprint state) and `.brand/` (voice/tokens) + `hq_check_budget_status()`.
2. **Product & Spec (`curioz-cpo`)**: Draft/update PRD with retention hypothesis, Day-1 viral loop hook, and explicit kill criteria; verify via:
   ```bash
   python3 ~/dev/curioz-org/scripts/linters/curioz_doc_linter.py --profile prd <prd_file>
   ```
3. **Architecture & Two-Stage AI Check (`curioz-cto` + `curioz-security`)**: Confirm boring-tech design, IAP/Stripe parity, family-data isolation, and Gemini per-household telemetry + runaway-bug circuit breaker (NO early Beta UX caps).
4. **Build & Deterministic Gates (`curioz-staff-dev` -> `curioz-qa`)**:
   - Implement clean code + tests.
   - Run `bash ~/dev/curioz-org/scripts/linters/security_gate.sh <workspace>` and `bash ~/dev/curioz-org/scripts/linters/ci_eng_gate.sh <workspace>` plus project tests.
5. **Release Gate**: Staging deploys are Tier 1; production deploys require Tier 2/3B verification via `hooks.json`.
