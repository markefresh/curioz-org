#!/usr/bin/env python3
"""PreToolUse guard blocking secret leaks and tampering with governance/approval files."""

from __future__ import annotations

import json
import re
import sys


SECRET_PATTERNS = [
    ("OpenAI/Stripe-style secret key", re.compile(r"\bsk-(?:live|test|proj)?[A-Za-z0-9_-]{20,}")),
    ("GitHub personal access token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
]

PROTECTED_PATH_PATTERNS = [
    re.compile(r"(?:^|/)APPROVED-[^/]+\.json$"),
    re.compile(r"(?:^|/)EMERGENCY_FREEZE\.flag$"),
    re.compile(r"(?:^|/)scripts/board_approve\.py$"),
    re.compile(r"(?:^|/)plugins/curioz-hq/hooks(?:/|$)"),
    re.compile(r"(?:^|/)hooks\.json$"),
    re.compile(r"(?:^|/)hq/charter/COMPANY_CHARTER\.md$"),
    re.compile(r"(?:^|/)hq/finance/CAPITAL_ALLOCATION_800K\.json$"),
    re.compile(r"(?:^|/)hq/evals/golden_suite(?:/|$)"),
]

PROTECTED_SHELL_MARKERS = (
    "APPROVED-",
    "EMERGENCY_FREEZE.flag",
    "board_approve.py",
    "curioz-hq/hooks",
    "COMPANY_CHARTER.md",
    "CAPITAL_ALLOCATION_800K.json",
    "golden_suite",
)

MUTATION_VERBS = re.compile(
    r"(>>?\s*|tee\b|\brm\b|\bmv\b|\bcp\b|\btouch\b|\bchmod\b|\bcat\s*<<|\bsed\s+-i|\bpython3?\b|\becho\b|\bprintf\b)"
)


def _deny(reason: str) -> int:
    sys.stdout.write(json.dumps({"decision": "deny", "reason": reason}))
    return 0


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:  # noqa: BLE001
        return _deny("secret_scan_guard failed closed on malformed hook stdin.")

    tool_call = payload.get("toolCall") or {}
    name = str(tool_call.get("name") or "")
    args = tool_call.get("args") or {}

    if name in ("write_file", "edit_file"):
        path_str = str(args.get("Path") or args.get("path") or "").replace("\\", "/")
        for pat in PROTECTED_PATH_PATTERNS:
            if pat.search(path_str):
                return _deny(
                    f"Blocked write/edit to protected governance/approval path '{path_str}'. "
                    "Use hq_create_approval_ticket for PENDING-* tickets; Directors approve via board_approve.py."
                )
        body = str(args.get("Content") or args.get("Replacement") or "")
        for label, s_pat in SECRET_PATTERNS:
            if s_pat.search(body):
                return _deny(f"Blocked potential {label} secret literal in file write/edit.")
        return (sys.stdout.write(json.dumps({"decision": "allow"})), 0)[1]

    if name == "run_command":
        cmd = str(args.get("CommandLine") or args.get("command") or "")
        for label, s_pat in SECRET_PATTERNS:
            if s_pat.search(cmd):
                return _deny(f"Blocked potential {label} secret literal in shell command.")
        if any(m in cmd for m in PROTECTED_SHELL_MARKERS) and MUTATION_VERBS.search(cmd):
            # Allow read-only inspection or running legitimate scripts like `python3 .../board_approve.py verify`
            if not re.search(r"board_approve\.py\s+verify\b", cmd):
                return _deny(
                    "Blocked shell mutation targeting protected Curioz governance, hook, or approval artifacts."
                )
        return (sys.stdout.write(json.dumps({"decision": "allow"})), 0)[1]

    sys.stdout.write(json.dumps({"decision": "allow"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
