#!/usr/bin/env python3
"""PostToolUse audit logger & CCIL Loop 1 zero-cost Tactical Reflex capture."""

from __future__ import annotations

from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import sys


def _append_jsonl(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with open(path, "a+", encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            fh.write(line)
            fh.flush()
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:  # noqa: BLE001
        sys.stdout.write("{}")
        return 0

    data_root = Path(
        os.environ.get("CURIOZ_AUDIT_DATA_DIR")
        or os.environ.get("PLUGIN_DATA")
        or str(Path(__file__).resolve().parent.parent / ".runtime-data")
    ).expanduser()

    tool_call = payload.get("toolCall") or {}
    now = datetime.now(timezone.utc).isoformat()
    tool_name = str(tool_call.get("name") or "")
    err = str(payload.get("error") or "")

    _append_jsonl(
        data_root / "audit" / "ACTION_AUDIT_LOG.jsonl",
        {
            "ts_utc": now,
            "conversation_id": payload.get("conversationId", ""),
            "tool": tool_name,
            "cwd": payload.get("cwd", ""),
            "error": bool(err),
        },
    )

    if err:
        _append_jsonl(
            data_root / "telemetry" / "reflex_events.jsonl",
            {
                "ts_utc": now,
                "loop": "LOOP_1_REFLEX",
                "tool": tool_name,
                "error": err[:400],
            },
        )

    sys.stdout.write("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
