# Curioz $800,000 Barbell Capital Ledger

**Source of Truth JSON**: `hq/finance/CAPITAL_ALLOCATION_800K.json`  
**Updated**: 2026-11-27 (`DEC-003`, `DEC-004`)

| Bucket | Allocated | Unlocked | Spent | Status |
| :--- | ---: | ---: | ---: | :--- |
| **1. Fortress Cash Reserve** | \$200,000 | \$0 | \$0 | **LOCKED** (Emergency Board Resolution only) |
| **2. Fixed Corporate Spine (24 Mo)** | \$80,000 | \$40,000 | \$0 | **ACTIVE (Year 1)** — CPA, Legal/IP, E&O/Media, Fixed HQ AI Spine |
| **3. Hearth App** (`H1 $40K / H2 $80K / H3 $120K`) | \$240,000 | \$0 | \$0 | **Pending H1 Tranche** (Unlocks Phase 1) |
| **4. Podcast Studio** (`P1 $20K / P2 $40K`) | \$60,000 | \$0 | \$0 | **Pending P1 Tranche** (Unlocks Phase 1) |
| **5. Physical Products** (`M1 $15K / M2 $65K`) | \$80,000 | \$0 | \$0 | **LOCKED** until Phase 3 Traction + Pre-Order Gates |
| **6. Asymmetric Moonshot Pool** (`$40K / $100K`) | \$140,000 | \$0 | \$0 | **Pending Phase 2** |
| **TOTAL** | **\$800,000** | **\$40,000** | **\$0** | **\$0 Year 1 Founder Draw** |

## Enforced Financial Rules
- **Tier 2 Bounded External**: `<= $1,000` single spend, `<= $3,000/mo` discretionary, `<= $250/mo` SaaS (`force_ask`).
- **Tier 3A / 3B Single-Director Approval**: Either **Elizabeth OR Mark** approves any spend `> $1,000` or tranche release via `board_approve.py`. Spends `> $5,000` or tranche unlocks trigger an **automatic Partner FYI** to the other Director.
- **Hard Circuit Breakers**: `> 15%` monthly burn variance -> CFO freeze; `$250,000` total cash floor -> automatic Fortress Mode.
