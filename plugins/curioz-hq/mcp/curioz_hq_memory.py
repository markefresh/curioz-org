#!/usr/bin/env python3
"""Curioz HQ Memory — Sandbox-safe Stdio MCP Server (Python 3.9 stdlib only)."""

from __future__ import annotations

from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import sys
from typing import Any


HQ_ROOT = Path(
    os.environ.get("CURIOZ_HQ_DIR", str(Path.home() / "dev" / "curioz-org" / "hq"))
).expanduser().resolve()

PROTECTED_EXACT = {
    "charter/COMPANY_CHARTER.md",
    "charter/FOUNDER_CALIBRATION.md",
    "finance/CAPITAL_ALLOCATION_800K.json",
}
PROTECTED_PREFIXES = ("hooks/", "golden_suite/")
ALLOWED_JSONL_APPEND = {
    "telemetry/reflex_events.jsonl",
    "hr/performance_ledger.jsonl",
    "audit/ACTION_AUDIT_LOG.jsonl",
}
MEMO_KIND_DIRS = {
    "memo": "comms/memos",
    "rfc": "comms/rfcs",
    "weekly_brief": "comms/weekly-briefs",
    "board_packet": "comms/board-packets",
}


def _resolve_safe(rel_path: str) -> Path:
    if not rel_path or os.path.isabs(rel_path):
        raise ValueError(f"Path must be a non-empty relative path inside HQ: {rel_path!r}")
    norm = rel_path.replace("\\", "/").lstrip("/")
    if ".." in Path(norm).parts:
        raise ValueError(f"Path traversal rejected: {rel_path!r}")
    candidate = (HQ_ROOT / norm).resolve()
    if candidate != HQ_ROOT and HQ_ROOT not in candidate.parents:
        raise ValueError(f"Resolved path escapes HQ jail: {rel_path!r}")
    return candidate


def _assert_writable(rel_path: str) -> None:
    norm = rel_path.replace("\\", "/").lstrip("/")
    fname = Path(norm).name
    if fname.startswith("APPROVED-") or fname == "EMERGENCY_FREEZE.flag":
        raise PermissionError(f"Protected governance artifact cannot be modified by agents: {norm}")
    if norm in PROTECTED_EXACT or any(norm.startswith(p) for p in PROTECTED_PREFIXES):
        raise PermissionError(f"Protected HQ file cannot be modified via MCP: {norm}")


def _atomic_append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with open(path, "a+", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def tool_hq_list_docs(args: dict[str, Any]) -> dict[str, Any]:
    subdir = str(args.get("subdir") or "").strip()
    base = _resolve_safe(subdir) if subdir else HQ_ROOT
    if not base.exists():
        return {"hq_root": str(HQ_ROOT), "files": []}
    files = []
    for p in sorted(base.rglob("*")):
        if p.is_file() and p.name != ".gitkeep":
            files.append(str(p.relative_to(HQ_ROOT)))
    return {"hq_root": str(HQ_ROOT), "count": len(files), "files": files}


def tool_hq_read_doc(args: dict[str, Any]) -> dict[str, Any]:
    rel_path = str(args.get("rel_path") or "").strip()
    target = _resolve_safe(rel_path)
    if not target.is_file():
        raise FileNotFoundError(f"HQ document not found: {rel_path}")
    return {"rel_path": rel_path, "content": target.read_text(encoding="utf-8")}


def tool_hq_check_budget_status(_: dict[str, Any]) -> dict[str, Any]:
    alloc_path = _resolve_safe("finance/CAPITAL_ALLOCATION_800K.json")
    data = json.loads(alloc_path.read_text(encoding="utf-8"))
    queue_dir = _resolve_safe("comms/approval-queue")
    freeze = (queue_dir / "EMERGENCY_FREEZE.flag").exists()
    pending = sorted(p.name for p in queue_dir.glob("PENDING-*.json")) if queue_dir.is_dir() else []
    approved = sorted(p.name for p in queue_dir.glob("APPROVED-*.json")) if queue_dir.is_dir() else []
    return {
        "emergency_freeze": freeze,
        "governance": data.get("governance", {}),
        "buckets": data.get("buckets", {}),
        "pending_tickets": pending,
        "approved_tickets": approved,
    }


def tool_hq_write_memo(args: dict[str, Any]) -> dict[str, Any]:
    kind = str(args.get("kind") or "memo").strip().lower()
    if kind not in MEMO_KIND_DIRS:
        raise ValueError(f"Invalid kind {kind!r}; expected one of {list(MEMO_KIND_DIRS)}")
    slug = re.sub(r"[^a-z0-9-]+", "-", str(args.get("slug") or "note").lower()).strip("-") or "note"
    title = str(args.get("title") or slug).strip()
    author = str(args.get("author") or "curioz-agent").strip()
    body = str(args.get("body") or "").strip()
    tags = [str(t) for t in (args.get("tags") or [])]

    if kind == "weekly_brief" and len(body.split()) > 600:
        raise ValueError(f"Weekly Brief exceeds 600-word hard cap ({len(body.split())} words).")

    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rel_path = f"{MEMO_KIND_DIRS[kind]}/{date_str}-{slug}.md"
    _assert_writable(rel_path)
    target = _resolve_safe(rel_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    frontmatter = (
        "---\n"
        f"kind: {kind}\n"
        f"title: {json.dumps(title)}\n"
        f"author: {author}\n"
        f"created_utc: {datetime.now(timezone.utc).isoformat()}\n"
        f"tags: {json.dumps(tags)}\n"
        "---\n\n"
    )
    target.write_text(frontmatter + f"# {title}\n\n{body}\n", encoding="utf-8")
    return {"written": rel_path, "word_count": len(body.split())}


def tool_hq_create_approval_ticket(args: dict[str, Any]) -> dict[str, Any]:
    action_type = str(args.get("action_type") or "").strip()
    amount_usd = float(args.get("amount_usd") or 0)
    bucket = str(args.get("bucket") or "").strip()
    summary = str(args.get("summary") or "").strip()
    requested_by = str(args.get("requested_by") or "curioz-agent").strip()
    if not action_type or not bucket or not summary:
        raise ValueError("action_type, bucket, and summary are required.")

    alloc = json.loads(_resolve_safe("finance/CAPITAL_ALLOCATION_800K.json").read_text(encoding="utf-8"))
    gov = alloc.get("governance", {})
    fyi_thresh = float(gov.get("partner_fyi_threshold_usd", 5000))
    partner_fyi = bool(args.get("partner_fyi_required")) or amount_usd > fyi_thresh or "tranche" in action_type.lower()

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    slug = re.sub(r"[^a-z0-9-]+", "-", action_type.lower()).strip("-")[:32] or "action"
    ticket_id = f"{ts}-{slug}"
    rel_path = f"comms/approval-queue/PENDING-{ticket_id}.json"
    _assert_writable(rel_path)
    target = _resolve_safe(rel_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "ticket_id": ticket_id,
        "status": "PENDING",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "action_type": action_type,
        "amount_usd": amount_usd,
        "bucket": bucket,
        "summary": summary,
        "requested_by": requested_by,
        "approvers_required": int(gov.get("tier3_approvers_required", 1)),
        "partner_fyi_required": partner_fyi,
    }
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return {"ticket_path": rel_path, "ticket": payload}


def tool_hq_log_decision(args: dict[str, Any]) -> dict[str, Any]:
    required = ("decision_id", "title", "owner", "ruling", "confidence_p", "eval_date", "metric", "target_threshold")
    for k in required:
        if args.get(k) in (None, ""):
            raise ValueError(f"Missing required decision forecast field: {k}")
    conf = float(args["confidence_p"])
    if not (0.0 <= conf <= 1.0):
        raise ValueError("confidence_p must be between 0.0 and 1.0")
    record = {
        "decision_id": str(args["decision_id"]),
        "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "title": str(args["title"]),
        "owner": str(args["owner"]),
        "ruling": str(args["ruling"]),
        "confidence_p": conf,
        "eval_date": str(args["eval_date"]),
        "metric": str(args["metric"]),
        "target_threshold": str(args["target_threshold"]),
        "dissenters": [str(d) for d in (args.get("dissenters") or [])],
    }
    _atomic_append_jsonl(_resolve_safe("strategy/DECISION_LOG.jsonl"), record)
    return {"logged": True, "record": record}


def tool_hq_append_jsonl(args: dict[str, Any]) -> dict[str, Any]:
    rel_path = str(args.get("rel_path") or "").strip().replace("\\", "/").lstrip("/")
    if rel_path not in ALLOWED_JSONL_APPEND:
        raise PermissionError(f"hq_append_jsonl restricted to {sorted(ALLOWED_JSONL_APPEND)}; got {rel_path!r}")
    record = args.get("record")
    if not isinstance(record, dict):
        raise ValueError("record must be a JSON object")
    _atomic_append_jsonl(_resolve_safe(rel_path), record)
    return {"appended": rel_path}


TOOLS = {
    "hq_list_docs": {
        "description": "List files inside Curioz Global HQ memory (hq/).",
        "inputSchema": {
            "type": "object",
            "properties": {"subdir": {"type": "string"}},
        },
        "fn": tool_hq_list_docs,
    },
    "hq_read_doc": {
        "description": "Read a specific file from Curioz Global HQ memory by relative path.",
        "inputSchema": {
            "type": "object",
            "properties": {"rel_path": {"type": "string"}},
            "required": ["rel_path"],
        },
        "fn": tool_hq_read_doc,
    },
    "hq_check_budget_status": {
        "description": "Inspect $800K Barbell bucket allocations, governance thresholds, freeze status, and queued tickets.",
        "inputSchema": {"type": "object", "properties": {}},
        "fn": tool_hq_check_budget_status,
    },
    "hq_write_memo": {
        "description": "Write an async memo, RFC, <=600w weekly_brief, or board_packet to hq/comms/.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": list(MEMO_KIND_DIRS.keys())},
                "slug": {"type": "string"},
                "title": {"type": "string"},
                "author": {"type": "string"},
                "body": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["kind", "slug", "title", "author", "body"],
        },
        "fn": tool_hq_write_memo,
    },
    "hq_create_approval_ticket": {
        "description": "Stage a PENDING-* Tier 3 Board approval ticket (agents can never create APPROVED-* files).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action_type": {"type": "string"},
                "amount_usd": {"type": "number"},
                "bucket": {"type": "string"},
                "summary": {"type": "string"},
                "requested_by": {"type": "string"},
                "partner_fyi_required": {"type": "boolean"},
            },
            "required": ["action_type", "amount_usd", "bucket", "summary", "requested_by"],
        },
        "fn": tool_hq_create_approval_ticket,
    },
    "hq_log_decision": {
        "description": "Atomically append a pre-registered decision forecast to hq/strategy/DECISION_LOG.jsonl.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "decision_id": {"type": "string"},
                "title": {"type": "string"},
                "owner": {"type": "string"},
                "ruling": {"type": "string"},
                "confidence_p": {"type": "number"},
                "eval_date": {"type": "string"},
                "metric": {"type": "string"},
                "target_threshold": {"type": "string"},
                "dissenters": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["decision_id", "title", "owner", "ruling", "confidence_p", "eval_date", "metric", "target_threshold"],
        },
        "fn": tool_hq_log_decision,
    },
    "hq_append_jsonl": {
        "description": "Atomically append a telemetry, HR ledger, or audit record to an allowlisted HQ JSONL log.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rel_path": {"type": "string"},
                "record": {"type": "object"},
            },
            "required": ["rel_path", "record"],
        },
        "fn": tool_hq_append_jsonl,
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
                "serverInfo": {"name": "curioz-hq-memory", "version": "0.1.0"},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        tool_defs = [
            {"name": name, "description": spec["description"], "inputSchema": spec["inputSchema"]}
            for name, spec in TOOLS.items()
        ]
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": tool_defs}}
    if method == "tools/call":
        name = params.get("name")
        t_args = params.get("arguments") or {}
        if name not in TOOLS:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Unknown tool: {name}"},
            }
        try:
            res = TOOLS[name]["fn"](t_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(res, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }
    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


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
