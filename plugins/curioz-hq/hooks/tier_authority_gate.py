#!/usr/bin/env python3
"""PreToolUse zero-trust 4-Tier authority gate (fail-closed, HMAC-verified)."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any


SAFE_HQ_MEMORY_PREFIX = "mcp_curioz-hq-memory_"

TIER3_SHELL_PATTERNS = [
    re.compile(r"\bgit\s+push\b.*(?:--force|-f\b)"),
    re.compile(r"\bvercel\b.*--prod\b"),
    re.compile(r"\bwrangler\s+deploy\b"),
    re.compile(r"\bgh\s+pr\s+merge\b"),
    re.compile(r"\bgmail\s+send\b"),
    re.compile(r"\bstripe\s+(?:transfers|payouts|refunds|charges|subscriptions\s+create)\b"),
    re.compile(r"\bcurl\b.*(?:-X\s*POST|--data|-d\s).*(?:api\.stripe\.com|api\.mercury\.com|quickbooks|shopify)"),
    re.compile(r"\bCURIOZ_TIER3\b"),
]

TIER2_SHELL_PATTERNS = [
    re.compile(r"\bgh\s+pr\s+create\b"),
    re.compile(r"\bnpm\s+publish\b"),
    re.compile(r"\bgit\s+push\b"),
    re.compile(r"\bCURIOZ_TIER2\b"),
]

TIER3_MCP_VERBS = re.compile(r"(?:^|_)(?:send|charge|transfer|payout|refund|publish|deploy|merge|delete|wire|create_order)(?:_|$)", re.IGNORECASE)
TIER2_MCP_VERBS = re.compile(r"(?:^|_)(?:create_payment_link|update_|post_|invite|trigger)(?:_|$)", re.IGNORECASE)


def _out(decision: str, reason: str = "") -> int:
    obj: dict[str, Any] = {"decision": decision}
    if reason:
        obj["reason"] = reason
    sys.stdout.write(json.dumps(obj))
    return 0


def _locate_cache_dir() -> Path | None:
    candidates = []
    if os.environ.get("CURIOZ_GOVERNANCE_CACHE"):
        candidates.append(Path(os.environ["CURIOZ_GOVERNANCE_CACHE"]).expanduser())
    if os.environ.get("PLUGIN_DATA"):
        candidates.append(Path(os.environ["PLUGIN_DATA"]).expanduser() / "governance-cache")
    if os.environ.get("PLUGIN_ROOT"):
        candidates.append(Path(os.environ["PLUGIN_ROOT"]).expanduser() / ".governance-cache")
    candidates.append(Path(__file__).resolve().parent.parent / ".governance-cache")
    for cand in candidates:
        if cand.is_dir():
            return cand
    return None


def _get_director_key(director: str) -> bytes | None:
    test_key = os.environ.get("CURIOZ_TEST_HMAC_KEY")
    if test_key:
        return test_key.encode("utf-8")
    test_dir = os.environ.get("CURIOZ_TEST_KEY_DIR")
    if test_dir:
        kpath = Path(test_dir) / f"{director}.key"
        if kpath.is_file():
            return kpath.read_text(encoding="utf-8").strip().encode("utf-8")
    try:
        res = subprocess.run(
            ["security", "find-generic-password", "-s", "curioz-board-hmac", "-a", director, "-w"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip().encode("utf-8")
    except Exception:  # noqa: BLE001
        return None
    return None


def _verify_ticket(ticket_path: Path, valid_directors: set[str], required_approvers: int) -> tuple[bool, dict[str, Any], str]:
    try:
        data = json.loads(ticket_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return False, {}, f"Invalid JSON in {ticket_path.name}: {exc}"

    if data.get("status") != "APPROVED":
        return False, data, "Status is not APPROVED."

    expires = str(data.get("expires_utc") or "")
    try:
        exp_dt = datetime.fromisoformat(expires.replace("Z", "+00:00"))
    except ValueError:
        return False, data, "Missing or invalid expires_utc."
    if exp_dt <= datetime.now(timezone.utc):
        return False, data, "Approval ticket expired."

    approvers = [str(a).lower() for a in (data.get("approvers") or []) if str(a).lower() in valid_directors]
    if len(set(approvers)) < required_approvers:
        return False, data, f"Needs >= {required_approvers} valid director approver(s)."

    sigs = data.get("signatures") or {}
    payload_obj = data.get("payload")
    if not isinstance(payload_obj, dict):
        return False, data, "Missing canonical payload."
    canonical = json.dumps(payload_obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    expected_sha = hashlib.sha256(canonical).hexdigest()
    if data.get("payload_sha256") != expected_sha:
        return False, data, "Payload SHA-256 mismatch (tampered ticket)."

    verified_count = 0
    for director in set(approvers):
        key = _get_director_key(director)
        sig = str(sigs.get(director) or "")
        if not key or not sig:
            continue
        expected_hmac = hmac.new(key, canonical, hashlib.sha256).hexdigest()
        if hmac.compare_digest(sig, expected_hmac):
            verified_count += 1
    if verified_count < required_approvers:
        return False, data, "HMAC signature verification failed."
    return True, data, "OK"


def _classify(name: str, args: dict[str, Any]) -> str:
    if name.startswith(SAFE_HQ_MEMORY_PREFIX) or name in (
        "hq_list_docs",
        "hq_read_doc",
        "hq_check_budget_status",
        "hq_write_memo",
        "hq_create_approval_ticket",
        "hq_log_decision",
        "hq_append_jsonl",
    ):
        return "TIER_0_1"
    if name == "run_command":
        cmd = str(args.get("CommandLine") or args.get("command") or "")
        for pat in TIER3_SHELL_PATTERNS:
            if pat.search(cmd):
                return "TIER_3"
        for pat in TIER2_SHELL_PATTERNS:
            if pat.search(cmd):
                return "TIER_2"
        return "TIER_0_1"
    if name.startswith("mcp_"):
        if TIER3_MCP_VERBS.search(name):
            return "TIER_3"
        if TIER2_MCP_VERBS.search(name):
            return "TIER_2"
    return "TIER_0_1"


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:  # noqa: BLE001
        return _out("deny", "tier_authority_gate failed closed on malformed hook stdin.")

    tool_call = payload.get("toolCall") or {}
    name = str(tool_call.get("name") or "")
    args = tool_call.get("args") or {}

    tier = _classify(name, args)
    if tier == "TIER_0_1":
        return _out("allow")

    cache_dir = _locate_cache_dir()
    if cache_dir is None:
        return _out("deny", "Fail-closed: Curioz governance cache not found. Run install-or-sync.sh.")

    if (cache_dir / "EMERGENCY_FREEZE.flag").exists():
        return _out("deny", "EMERGENCY_FREEZE.flag is active. All Tier 2/3 actions are halted by the Board.")

    alloc_file = cache_dir / "CAPITAL_ALLOCATION_800K.json"
    if not alloc_file.is_file():
        return _out("deny", "Fail-closed: CAPITAL_ALLOCATION_800K.json missing from governance cache.")
    try:
        alloc = json.loads(alloc_file.read_text(encoding="utf-8"))
        gov = alloc["governance"]
    except Exception as exc:  # noqa: BLE001
        return _out("deny", f"Fail-closed: Corrupt governance config ({exc}).")

    if tier == "TIER_2":
        return _out(
            "force_ask",
            f"Tier 2 Bounded External Action (cap <= ${gov.get('tier2_single_max_usd', 1000)} single / "
            f"${gov.get('tier2_monthly_discretionary_max_usd', 3000)}/mo). Confirm to proceed.",
        )

    # TIER_3 requires valid HMAC-SHA256 APPROVED-*.json
    approval_dir = Path(os.environ["CURIOZ_APPROVAL_DIR"]) if os.environ.get("CURIOZ_APPROVAL_DIR") else (cache_dir / "approval-queue")
    if (approval_dir / "EMERGENCY_FREEZE.flag").exists():
        return _out("deny", "EMERGENCY_FREEZE.flag is active in approval queue.")

    valid_directors = {str(d).lower() for d in gov.get("valid_directors", ["elizabeth", "mark"])}
    required_approvers = int(gov.get("tier3_approvers_required", 1))
    fyi_thresh = float(gov.get("partner_fyi_threshold_usd", 5000))

    if approval_dir.is_dir():
        for cand in sorted(approval_dir.glob("APPROVED-*.json"), reverse=True):
            ok, data, _ = _verify_ticket(cand, valid_directors, required_approvers)
            if ok:
                p = data.get("payload") or {}
                amt = float(p.get("amount_usd") or 0)
                fyi_note = " [PARTNER FYI REQUIRED >$5K]" if amt > fyi_thresh or p.get("partner_fyi_required") else ""
                return _out(
                    "force_ask",
                    f"Tier 3 Action backed by verified ticket {cand.name} (approved by {', '.join(data.get('approvers', []))}{fyi_note}). Confirm execution.",
                )

    return _out(
        "deny",
        "Tier 3 Action BLOCKED: No valid HMAC-SHA256 Board approval ticket (APPROVED-*.json). "
        "Stage PENDING-* via hq_create_approval_ticket and have Elizabeth or Mark sign via scripts/board_approve.py.",
    )


if __name__ == "__main__":
    raise SystemExit(main())
