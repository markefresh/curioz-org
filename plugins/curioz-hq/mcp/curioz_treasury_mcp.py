#!/usr/bin/env python3
"""Curioz Treasury MCP — Strictly Read-Only Barbell, Mercury/Stripe Stubs & S-Corp Waterfall (Python 3.9 stdlib)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from typing import Any
import urllib.request


HQ_ROOT = Path(
    os.environ.get("CURIOZ_HQ_DIR", str(Path.home() / "dev" / "curioz-org" / "hq"))
).expanduser().resolve()


def _load_alloc() -> dict[str, Any]:
    path = (HQ_ROOT / "finance" / "CAPITAL_ALLOCATION_800K.json").resolve()
    return json.loads(path.read_text(encoding="utf-8"))


def tool_treasury_get_barbell_snapshot(_: dict[str, Any]) -> dict[str, Any]:
    alloc = _load_alloc()
    gov = alloc.get("governance") or {}
    buckets = alloc.get("buckets") or {}
    total_allocated = sum(float(b.get("allocated_usd", 0)) for b in buckets.values())
    total_unlocked = sum(float(b.get("unlocked_usd", 0)) for b in buckets.values())
    total_spent = sum(float(b.get("spent_usd", 0)) for b in buckets.values())
    cash_remaining = total_allocated - total_spent

    mercury_live = None
    token = os.environ.get("MERCURY_API_TOKEN", "").strip()
    if token:
        req = urllib.request.Request(
            "https://api.mercury.com/api/v1/accounts",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            mercury_live = json.loads(resp.read().decode("utf-8"))

    fortress_floor = float(gov.get("fortress_mode_cash_floor_usd", 250000))
    return {
        "read_only": True,
        "total_capital_usd": total_allocated,
        "total_unlocked_usd": total_unlocked,
        "total_spent_usd": total_spent,
        "cash_remaining_ledger_usd": cash_remaining,
        "fortress_reserve_locked_usd": float(gov.get("fortress_reserve_usd", 200000)),
        "fortress_mode_triggered": cash_remaining <= fortress_floor,
        "mercury_configured": bool(token),
        "mercury_accounts": mercury_live,
        "buckets": buckets,
    }


def tool_treasury_list_transactions(args: dict[str, Any]) -> dict[str, Any]:
    limit = min(100, max(1, int(args.get("limit") or 25)))
    account = str(args.get("account") or "all").strip()
    token = os.environ.get("MERCURY_API_TOKEN", "").strip()
    if not token:
        return {
            "read_only": True,
            "configured": False,
            "status": "READ_ONLY_STUB",
            "account": account,
            "limit": limit,
            "message": "Set strictly read-only MERCURY_API_TOKEN in macOS Keychain/env to pull live Mercury transactions.",
            "transactions": [],
        }
    req = urllib.request.Request(
        f"https://api.mercury.com/api/v1/transactions?limit={limit}",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return {"read_only": True, "configured": True, "account": account, "data": data}


def tool_treasury_get_stripe_mrr_summary(_: dict[str, Any]) -> dict[str, Any]:
    key = os.environ.get("STRIPE_READONLY_KEY", "").strip()
    if not key:
        return {
            "read_only": True,
            "configured": False,
            "status": "READ_ONLY_STUB",
            "message": "Set strictly read-only STRIPE_READONLY_KEY (rak_*) in macOS Keychain/env to pull live Stripe MRR.",
        }
    req = urllib.request.Request(
        "https://api.stripe.com/v1/subscriptions?status=active&limit=100",
        headers={"Authorization": f"Bearer {key}"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    subs = data.get("data") or []
    return {"read_only": True, "configured": True, "active_subscriptions_sample": len(subs)}


def tool_treasury_check_scorp_waterfall(args: dict[str, Any]) -> dict[str, Any]:
    profit = float(args["monthly_net_profit_usd"])
    reasonable_w2_paid = bool(args.get("reasonable_w2_floor_met", False))
    tax_escrow_pct = 0.28

    if profit <= 0:
        tier = "TIER_1_PRE_PROFIT"
        reinvest_pct, dist_pct, fortress_pct = 0.0, 0.0, 0.0
        note = "Pre-profit: $0 shareholder distributions; optional W-2 only per DEC-003 ($0 Y1 draw)."
    elif profit <= 25000:
        tier = "TIER_2_EARLY_PROFIT"
        reinvest_pct, dist_pct, fortress_pct = 0.80, 0.0, 0.20
        note = "Scale Reasonable W-2 floor first; strictly $0 shareholder distributions; 80% reinvest / 20% fortress."
    elif profit <= 100000:
        tier = "TIER_3_MID_PROFIT"
        reinvest_pct, fortress_pct = 0.60, 0.20
        dist_pct = 0.20 if reasonable_w2_paid else 0.0
        note = (
            "Full Reasonable W-2 met: 60% reinvest / 20% strictly pro-rata distributions / 20% fortress."
            if reasonable_w2_paid
            else "IRS HARD STOP: Hold 20% distribution share until CPA-benchmarked Reasonable W-2 compensation is paid via Gusto."
        )
    else:
        tier = "TIER_4_SCALE_PROFIT"
        reinvest_pct, fortress_pct = 0.50, 0.20
        dist_pct = 0.30 if reasonable_w2_paid else 0.0
        note = (
            "Full Reasonable W-2 met: 50% reinvest / 30% strictly pro-rata distributions / 20% fortress."
            if reasonable_w2_paid
            else "IRS HARD STOP: Hold 30% distribution share until CPA-benchmarked Reasonable W-2 compensation is paid via Gusto."
        )

    escrow = round(max(0.0, profit) * tax_escrow_pct, 2)
    distributable_base = max(0.0, profit - escrow)
    return {
        "read_only": True,
        "monthly_net_profit_usd": profit,
        "tier": tier,
        "tax_escrow_28pct_usd": escrow,
        "after_escrow_usd": round(distributable_base, 2),
        "reinvest_usd": round(distributable_base * reinvest_pct, 2),
        "pro_rata_distribution_usd": round(distributable_base * dist_pct, 2),
        "fortress_sweep_usd": round(distributable_base * fortress_pct, 2),
        "irs_pro_rata_rule": "All S-Corp distributions MUST be strictly pro-rata by share ownership percentage.",
        "note": note,
    }


def tool_treasury_monthly_close_checklist(args: dict[str, Any]) -> dict[str, Any]:
    month = str(args["month_yyyy_mm"]).strip()
    close_file = HQ_ROOT / "finance" / "monthly-closes" / f"{month}.md"
    return {
        "read_only": True,
        "month": month,
        "close_doc_exists": close_file.is_file(),
        "quickbooks_venture_classes": [
            "HQ-Shared",
            "Hearth-App",
            "Podcast-Media",
            "Physical-Commerce",
            "Moonshots",
        ],
        "checklist": [
            "Reconcile Mercury sub-accounts (Fortress $200K, Operating, Tax Escrow)",
            "Categorize all expenses by QuickBooks Venture Class",
            "Pull App Store SBP (15%) + Stripe web MRR & Gemini per-household COGS",
            "Verify burn variance <= 15% and cash > $250K Fortress floor",
            "Run financial_model_linter.py and compile <= 5-page Board Packet",
        ],
    }


TOOLS = {
    "treasury_get_barbell_snapshot": {
        "description": "Read-only snapshot of $800K Barbell allocations, Fortress floor status, and optional Mercury balances.",
        "inputSchema": {"type": "object", "properties": {}},
        "fn": tool_treasury_get_barbell_snapshot,
    },
    "treasury_list_transactions": {
        "description": "Strictly read-only Mercury transaction feed (stubbed cleanly if MERCURY_API_TOKEN is unset).",
        "inputSchema": {
            "type": "object",
            "properties": {"limit": {"type": "integer"}, "account": {"type": "string"}},
        },
        "fn": tool_treasury_list_transactions,
    },
    "treasury_get_stripe_mrr_summary": {
        "description": "Strictly read-only Stripe MRR/subscription summary (stubbed cleanly if STRIPE_READONLY_KEY is unset).",
        "inputSchema": {"type": "object", "properties": {}},
        "fn": tool_treasury_get_stripe_mrr_summary,
    },
    "treasury_check_scorp_waterfall": {
        "description": "Calculate IRS-compliant 4-tier S-Corp profit waterfall enforcing Reasonable W-2 before pro-rata distributions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "monthly_net_profit_usd": {"type": "number"},
                "reasonable_w2_floor_met": {"type": "boolean"},
            },
            "required": ["monthly_net_profit_usd"],
        },
        "fn": tool_treasury_check_scorp_waterfall,
    },
    "treasury_monthly_close_checklist": {
        "description": "Return QuickBooks Venture-Class monthly close checklist and status for YYYY-MM.",
        "inputSchema": {
            "type": "object",
            "properties": {"month_yyyy_mm": {"type": "string"}},
            "required": ["month_yyyy_mm"],
        },
        "fn": tool_treasury_monthly_close_checklist,
    },
}


def handle_request(req: dict[str, Any]) -> dict[str, Any] | None:
    method = req.get("method")
    req_id = req.get("id")
    params = req.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        proto = str(params.get("protocolVersion") or "2024-11-05")
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": proto,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "curioz-treasury-mcp", "version": "0.1.0"},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "tools": [
                    {"name": k, "description": v["description"], "inputSchema": v["inputSchema"]}
                    for k, v in TOOLS.items()
                ]
            },
        }
    if method == "tools/call":
        name = params.get("name")
        t_args = params.get("arguments") or {}
        if name not in TOOLS:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown tool: {name}"}}
        try:
            res = TOOLS[name]["fn"](t_args)
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps(res, indent=2)}], "isError": False}}
        except Exception as exc:  # noqa: BLE001
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True}}
    if req_id is None:
        return None
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> int:
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
        else:
            resp = handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
