#!/usr/bin/env python3
"""Curioz Media & Analytics MCP — Podcast Batch Vault & Read-Only PostHog (Python 3.9 stdlib)."""

from __future__ import annotations

from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import sys
from typing import Any
import urllib.request


HQ_ROOT = Path(
    os.environ.get("CURIOZ_HQ_DIR", str(Path.home() / "dev" / "curioz-org" / "hq"))
).expanduser().resolve()
MEDIA_DIR = (HQ_ROOT / "media").resolve()
VAULT_PATH = MEDIA_DIR / "podcast_vault.json"
VALID_STATUSES = ("planned", "recorded", "edited", "mastered", "scheduled", "published")


def _load_vault() -> dict[str, Any]:
    if not VAULT_PATH.is_file():
        return {
            "version": "1.0",
            "show_name": "Curioz Podcast (Title TBD)",
            "target_prelaunch_buffer": 8,
            "batch_cadence": "2-3 episodes per kid-free recording session (~1x/month)",
            "pillars": [],
            "episodes": [],
        }
    return json.loads(VAULT_PATH.read_text(encoding="utf-8"))


def _save_vault(vault: dict[str, Any]) -> None:
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    with open(VAULT_PATH, "w", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            fh.write(json.dumps(vault, indent=2) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def tool_media_get_vault_summary(_: dict[str, Any]) -> dict[str, Any]:
    vault = _load_vault()
    eps = vault.get("episodes") or []
    counts = {s: 0 for s in VALID_STATUSES}
    for ep in eps:
        st = str(ep.get("status") or "planned")
        counts[st] = counts.get(st, 0) + 1
    ready_buffer = counts.get("mastered", 0) + counts.get("scheduled", 0)
    target = int(vault.get("target_prelaunch_buffer", 8))
    return {
        "show_name": vault.get("show_name"),
        "target_prelaunch_buffer": target,
        "ready_buffer_count": ready_buffer,
        "buffer_gap": max(0, target - ready_buffer),
        "total_episodes": len(eps),
        "by_status": counts,
    }


def tool_media_list_episodes(args: dict[str, Any]) -> dict[str, Any]:
    status_filter = str(args.get("status") or "").strip().lower()
    vault = _load_vault()
    eps = vault.get("episodes") or []
    if status_filter:
        eps = [e for e in eps if str(e.get("status") or "").lower() == status_filter]
    return {"count": len(eps), "episodes": eps}


def tool_media_create_episode_brief(args: dict[str, Any]) -> dict[str, Any]:
    ep_num = int(args["episode_num"])
    title = str(args["title"]).strip()
    pillar = str(args["pillar"]).strip()
    guest = str(args.get("guest") or "Elizabeth & Mark (Co-Host Deep Dive)").strip()
    hook_90s = str(args["hook_90s"]).strip()
    hearth_bridge = str(args["hearth_bridge"]).strip()
    batch_session = str(args.get("batch_session") or "kid-free-batch-01").strip()
    if not title or not hook_90s or not hearth_bridge:
        raise ValueError("title, hook_90s, and hearth_bridge are required.")

    vault = _load_vault()
    eps = list(vault.get("episodes") or [])
    if any(int(e.get("episode_num", -1)) == ep_num for e in eps):
        raise ValueError(f"Episode #{ep_num} already exists in vault.")

    record = {
        "episode_num": ep_num,
        "title": title,
        "pillar": pillar,
        "guest": guest,
        "hook_90s": hook_90s,
        "hearth_bridge": hearth_bridge,
        "batch_session": batch_session,
        "status": "planned",
        "clips": [],
        "notes": "",
        "updated_utc": datetime.now(timezone.utc).isoformat(),
    }
    eps.append(record)
    eps.sort(key=lambda x: int(x["episode_num"]))
    vault["episodes"] = eps
    _save_vault(vault)
    return {"created": True, "episode": record}


def tool_media_update_episode_status(args: dict[str, Any]) -> dict[str, Any]:
    ep_num = int(args["episode_num"])
    status = str(args["status"]).strip().lower()
    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid status {status!r}; expected one of {VALID_STATUSES}")
    notes = str(args.get("notes") or "").strip()

    vault = _load_vault()
    for ep in vault.get("episodes") or []:
        if int(ep.get("episode_num", -1)) == ep_num:
            ep["status"] = status
            if notes:
                ep["notes"] = notes
            ep["updated_utc"] = datetime.now(timezone.utc).isoformat()
            _save_vault(vault)
            return {"updated": True, "episode": ep}
    raise FileNotFoundError(f"Episode #{ep_num} not found in vault.")


def tool_media_log_clip_pack(args: dict[str, Any]) -> dict[str, Any]:
    ep_num = int(args["episode_num"])
    clips = args.get("clips") or []
    if not isinstance(clips, list) or not clips:
        raise ValueError("clips must be a non-empty list of clip descriptions.")

    vault = _load_vault()
    for ep in vault.get("episodes") or []:
        if int(ep.get("episode_num", -1)) == ep_num:
            ep["clips"] = [str(c).strip() for c in clips if str(c).strip()]
            ep["updated_utc"] = datetime.now(timezone.utc).isoformat()
            _save_vault(vault)
            return {"episode_num": ep_num, "clip_count": len(ep["clips"]), "clips": ep["clips"]}
    raise FileNotFoundError(f"Episode #{ep_num} not found in vault.")


def tool_media_posthog_query_stub(args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("hogql_query") or "").strip()
    if not query:
        raise ValueError("hogql_query is required.")
    if not re.match(r"^\s*SELECT\b", query, flags=re.IGNORECASE) or re.search(
        r"\b(DROP|DELETE|INSERT|UPDATE|ALTER|TRUNCATE|CREATE)\b", query, flags=re.IGNORECASE
    ):
        raise PermissionError("PostHog telemetry tool is strictly read-only (SELECT HogQL only).")

    api_key = os.environ.get("POSTHOG_API_KEY", "").strip()
    proj_id = os.environ.get("POSTHOG_PROJECT_ID", "").strip()
    host = os.environ.get("POSTHOG_HOST", "https://us.posthog.com").rstrip("/")
    if not api_key or not proj_id:
        return {
            "configured": False,
            "status": "READ_ONLY_STUB",
            "message": "Set POSTHOG_API_KEY and POSTHOG_PROJECT_ID in environment/Keychain to enable live HogQL queries.",
            "validated_query": query,
        }

    req = urllib.request.Request(
        f"{host}/api/projects/{proj_id}/query/",
        data=json.dumps({"query": {"kind": "HogQLQuery", "query": query}}).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return {"configured": True, "result": json.loads(resp.read().decode("utf-8"))}


TOOLS = {
    "media_get_vault_summary": {
        "description": "Summarize Podcast batch-recording buffer vs. 6-8 episode pre-launch target.",
        "inputSchema": {"type": "object", "properties": {}},
        "fn": tool_media_get_vault_summary,
    },
    "media_list_episodes": {
        "description": "List podcast episodes in the batch vault, optionally filtered by status.",
        "inputSchema": {"type": "object", "properties": {"status": {"type": "string"}}},
        "fn": tool_media_list_episodes,
    },
    "media_create_episode_brief": {
        "description": "Create a structured podcast episode brief in a kid-free batch recording session.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "episode_num": {"type": "integer"},
                "title": {"type": "string"},
                "pillar": {"type": "string"},
                "guest": {"type": "string"},
                "hook_90s": {"type": "string"},
                "hearth_bridge": {"type": "string"},
                "batch_session": {"type": "string"},
            },
            "required": ["episode_num", "title", "pillar", "hook_90s", "hearth_bridge"],
        },
        "fn": tool_media_create_episode_brief,
    },
    "media_update_episode_status": {
        "description": "Update an episode status (planned -> recorded -> edited -> mastered -> scheduled -> published).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "episode_num": {"type": "integer"},
                "status": {"type": "string", "enum": list(VALID_STATUSES)},
                "notes": {"type": "string"},
            },
            "required": ["episode_num", "status"],
        },
        "fn": tool_media_update_episode_status,
    },
    "media_log_clip_pack": {
        "description": "Attach 3-5 vertical video/Instagram clip hooks to a podcast episode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "episode_num": {"type": "integer"},
                "clips": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["episode_num", "clips"],
        },
        "fn": tool_media_log_clip_pack,
    },
    "media_posthog_query_stub": {
        "description": "Strictly read-only PostHog HogQL telemetry query (supports Gemini token cost & K-factor checks).",
        "inputSchema": {
            "type": "object",
            "properties": {"hogql_query": {"type": "string"}},
            "required": ["hogql_query"],
        },
        "fn": tool_media_posthog_query_stub,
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
                "serverInfo": {"name": "curioz-media-analytics-mcp", "version": "0.1.0"},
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
