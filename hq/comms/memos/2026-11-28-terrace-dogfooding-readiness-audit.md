---
kind: memo
title: "Terrace (Home App) — Founder Dogfooding Readiness Audit"
author: "curioz-ceo + curioz-cto + curioz-qa + curioz-gc + curioz-cfo"
created_utc: "2026-11-28T20:41:00Z"
tags: ["terrace", "hearth", "dogfooding", "audit"]
---

# Terrace (Home App) — Founder Dogfooding Readiness Audit

**Workspace Linked**: `/Users/marksmith/Downloads/Home App` (Project ID `e2d5c358-e87f-49bc-8a15-838a874a30cb`, branch `feat/multi-household-cloud`)  
**Verdict**: **READY FOR 14-DAY FOUNDER DOGFOODING** once 2 clean deployment steps run; **HOLD** Friends Beta & public App Store launch until 4 exit gates + `T3B` trademark clearance pass.

## 1. Verified Passing Baseline (Observed 2026-11-28)
- **Typecheck & Unit Tests**: `npm run typecheck` passed (`0` errors); `npm test` passed **6/6** (`icsParser` RRULE/TZID, household timezone rollover, `Allergy Shield`, unsafe AI meal refusal, sandboxed demo + AI ledger/brain-dump routing, tenant upload isolation/SVG XSS/RBAC).
- **Two-Stage Gemini Policy (`DEC-002`)**: Unthrottled Beta quality preserved; `HEARTH_AI_MAX_PER_HOUR` runaway circuit breaker verified in `server/aiService.ts` & `server/tenantStore.ts`.
- **Memory & Brand Architecture**: `.curioz/` (`VENTURE_MANIFEST.yaml`, `PRD.md`, `ARCHITECTURE.md`, `UNIT_ECONOMICS.md`, `SPRINT_STATE.md`, `LEGAL_TRIAGE_TERRACE.md`) and `.brand/` (`Terrace by Curioz` + mark-agnostic `BrandConfig`) are active inside the workspace.

## 2. Exact Gaps to Close Before Testing on Your Phones Today
1. **Uncommitted Local Build (~50 files)**: `TerraceBroadsheet.tsx`, `server/brandConfig.ts`, `ios/`, `tests/`, `.curioz/`, and `.brand/` sit uncommitted on `feat/multi-household-cloud`, ahead of live Cloud Run revision `hearth-family-os-00011-5hl`. **Action**: Commit cleanly inside `Home App` and redeploy Cloud Run (`T2`), then install the PWA on both iPhones (or build `ios/Hearth/` via Xcode).
2. **HQ Tranche Ledger Sync**: `.curioz/VENTURE_MANIFEST.yaml` records Elizabeth's `H1` `$40K` approval (`20261127T222207Z-hearth-h1-tranche-release`), while HQ `CAPITAL_ALLOCATION_800K.json` still shows `unlocked_usd: 0`. Reconcile via human/Board ledger update (`Partner FYI` to Mark).
3. **Trademark Gate (`curioz-gc`)**: `Threefold Terrace` (`threefoldterrace.com`, iOS household mental-load app) creates Moderate-to-Elevated § 2(d) risk. Private Founder/Friends testing behind `BrandConfig` is safe; keep App Store Connect & `@terracehome` public launch frozen until `T3B` outside counsel clears `TERRACE` / `TERRACE HOME` vs. `GABLE`.

## 3. 14-Day Founder Dogfooding Exit Gates (To Unlock Friends Beta)
1. **Habit Proof**: Elizabeth & Mark use Terrace daily (`>= 10 / 14 days`) with zero manual workarounds.
2. **Zero P0s**: Clean auth, sync, Allergy Shield, and per-household isolation (`Hannah` + `Darius` sign-off).
3. **AI Telemetry Verified**: Review 14-day `ai_usage_ledger` per-household Gemini cost distribution.
4. **60-Second Daily Friction Log**: Drop daily bugs/annoyances in `Home App` chat for same-day `Owen`/`Rachel` triage.
