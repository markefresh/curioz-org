#!/usr/bin/env python3
"""Human-only Board Approval & Emergency Freeze CLI for Curioz, Inc. (Python 3.9 stdlib)."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from typing import Any


SERVICE_NAME = "curioz-board-hmac"
VALID_DIRECTORS = ("elizabeth", "mark")


def _default_repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _read_or_write_key(director: str, key_dir: Path | None, create: bool = False) -> bytes:
    if key_dir is not None:
        key_dir.mkdir(parents=True, exist_ok=True)
        kpath = key_dir / f"{director}.key"
        if create:
            token = secrets.token_hex(32)
            kpath.write_text(token + "\n", encoding="utf-8")
            os.chmod(kpath, 0o600)
            return token.encode("utf-8")
        if not kpath.is_file():
            raise FileNotFoundError(f"Key file not found for {director}: {kpath}")
        return kpath.read_text(encoding="utf-8").strip().encode("utf-8")

    if create:
        token = secrets.token_hex(32)
        res = subprocess.run(
            ["security", "add-generic-password", "-U", "-s", SERVICE_NAME, "-a", director, "-w", token],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(f"Failed storing macOS Keychain secret: {res.stderr.strip()}")
        return token.encode("utf-8")

    res = subprocess.run(
        ["security", "find-generic-password", "-s", SERVICE_NAME, "-a", director, "-w"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0 or not res.stdout.strip():
        raise RuntimeError(
            f"No Keychain HMAC key found for director '{director}'. "
            f"Run: python3 scripts/board_approve.py init-key --director {director}"
        )
    return res.stdout.strip().encode("utf-8")


def _canonical_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def cmd_init_key(args: argparse.Namespace) -> int:
    key_dir = Path(args.key_dir).expanduser() if args.key_dir else None
    _read_or_write_key(args.director, key_dir, create=True)
    where = f"directory {key_dir}" if key_dir else f"macOS Keychain ({SERVICE_NAME}/{args.director})"
    print(f"Initialized 256-bit HMAC key for director '{args.director}' in {where}.")
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    pending_path = Path(args.pending_json).expanduser().resolve()
    if not pending_path.is_file():
        print(f"Error: pending ticket not found: {pending_path}", file=sys.stderr)
        return 1
    pending = json.loads(pending_path.read_text(encoding="utf-8"))
    ticket_id = str(pending.get("ticket_id") or pending_path.stem.replace("PENDING-", ""))
    payload = {
        "ticket_id": ticket_id,
        "action_type": pending.get("action_type"),
        "amount_usd": float(pending.get("amount_usd") or 0),
        "bucket": pending.get("bucket"),
        "summary": pending.get("summary"),
        "requested_by": pending.get("requested_by"),
        "partner_fyi_required": bool(pending.get("partner_fyi_required")),
    }
    canonical = _canonical_bytes(payload)
    key_dir = Path(args.key_dir).expanduser() if args.key_dir else None
    key = _read_or_write_key(args.director, key_dir, create=False)
    sig = hmac.new(key, canonical, hashlib.sha256).hexdigest()

    approved_path = pending_path.parent / f"APPROVED-{ticket_id}.json"
    if approved_path.is_file():
        doc = json.loads(approved_path.read_text(encoding="utf-8"))
        approvers = sorted(set([*(doc.get("approvers") or []), args.director]))
        signatures = dict(doc.get("signatures") or {})
        signatures[args.director] = sig
    else:
        approvers = [args.director]
        signatures = {args.director: sig}

    doc = {
        "ticket_id": ticket_id,
        "status": "APPROVED",
        "approved_utc": datetime.now(timezone.utc).isoformat(),
        "expires_utc": (datetime.now(timezone.utc) + timedelta(hours=args.ttl_hours)).isoformat(),
        "approvers": approvers,
        "payload": payload,
        "payload_sha256": hashlib.sha256(canonical).hexdigest(),
        "signatures": signatures,
    }
    tmp = approved_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, approved_path)

    # Mirror into live plugin governance cache if installed
    cache_q = Path.home() / ".gemini" / "config" / "plugins" / "curioz-hq" / ".governance-cache" / "approval-queue"
    if cache_q.parent.is_dir():
        cache_q.mkdir(parents=True, exist_ok=True)
        dest = cache_q / approved_path.name
        dest.write_text(approved_path.read_text(encoding="utf-8"), encoding="utf-8")
        os.chmod(dest, 0o600)

    print(f"APPROVED by {args.director}: {approved_path}")
    if payload["amount_usd"] > 5000 or payload["partner_fyi_required"]:
        other = "mark" if args.director == "elizabeth" else "elizabeth"
        print(f"[PARTNER FYI] Spend > $5,000 or tranche unlock — notify {other.title()} for full transparency.")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    approved_path = Path(args.approved_json).expanduser().resolve()
    if not approved_path.is_file():
        print(f"INVALID: file not found: {approved_path}", file=sys.stderr)
        return 1
    doc = json.loads(approved_path.read_text(encoding="utf-8"))
    if doc.get("status") != "APPROVED":
        print("INVALID: status != APPROVED", file=sys.stderr)
        return 1
    exp = datetime.fromisoformat(str(doc.get("expires_utc") or "").replace("Z", "+00:00"))
    if exp <= datetime.now(timezone.utc):
        print("INVALID: ticket expired", file=sys.stderr)
        return 1
    payload = doc.get("payload") or {}
    canonical = _canonical_bytes(payload)
    if doc.get("payload_sha256") != hashlib.sha256(canonical).hexdigest():
        print("INVALID: payload SHA-256 mismatch", file=sys.stderr)
        return 1

    key_dir = Path(args.key_dir).expanduser() if args.key_dir else None
    sigs = doc.get("signatures") or {}
    verified = []
    for director in doc.get("approvers") or []:
        if director not in VALID_DIRECTORS:
            continue
        key = _read_or_write_key(director, key_dir, create=False)
        expected = hmac.new(key, canonical, hashlib.sha256).hexdigest()
        if hmac.compare_digest(str(sigs.get(director) or ""), expected):
            verified.append(director)
    if not verified:
        print("INVALID: no verified director HMAC signature", file=sys.stderr)
        return 1
    print(f"VALID: {approved_path.name} verified for director(s): {', '.join(verified)}")
    return 0


def cmd_freeze(args: argparse.Namespace) -> int:
    repo_root = Path(args.repo_root).expanduser() if args.repo_root else _default_repo_root()
    flag_paths = [repo_root / "hq" / "comms" / "approval-queue" / "EMERGENCY_FREEZE.flag"]
    cache_dir = Path.home() / ".gemini" / "config" / "plugins" / "curioz-hq" / ".governance-cache"
    if cache_dir.is_dir():
        flag_paths.append(cache_dir / "EMERGENCY_FREEZE.flag")

    if args.action == "freeze":
        body = json.dumps(
            {
                "frozen_by": args.director,
                "reason": args.reason,
                "ts_utc": datetime.now(timezone.utc).isoformat(),
            },
            indent=2,
        )
        for fp in flag_paths:
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(body + "\n", encoding="utf-8")
        print(f"EMERGENCY FREEZE ENABLED by {args.director}.")
    else:
        for fp in flag_paths:
            if fp.exists():
                fp.unlink()
        print(f"EMERGENCY FREEZE CLEARED by {args.director}.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Curioz Board Approval & Emergency Freeze CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init-key", help="Initialize HMAC key in macOS Keychain")
    p_init.add_argument("--director", required=True, choices=VALID_DIRECTORS)
    p_init.add_argument("--key-dir", default=None)
    p_init.set_defaults(fn=cmd_init_key)

    p_app = sub.add_parser("approve", help="Approve a PENDING-*.json ticket")
    p_app.add_argument("pending_json")
    p_app.add_argument("--director", required=True, choices=VALID_DIRECTORS)
    p_app.add_argument("--ttl-hours", type=int, default=24)
    p_app.add_argument("--key-dir", default=None)
    p_app.set_defaults(fn=cmd_approve)

    p_ver = sub.add_parser("verify", help="Verify an APPROVED-*.json ticket")
    p_ver.add_argument("approved_json")
    p_ver.add_argument("--key-dir", default=None)
    p_ver.set_defaults(fn=cmd_verify)

    for act in ("freeze", "unfreeze"):
        p_fr = sub.add_parser(act, help=f"{act.title()} Tier 2/3 execution globally")
        p_fr.add_argument("--director", required=True, choices=VALID_DIRECTORS)
        p_fr.add_argument("--reason", default="Manual Board freeze")
        p_fr.add_argument("--repo-root", default=None)
        p_fr.set_defaults(fn=cmd_freeze, action=act)

    ns = parser.parse_args()
    return ns.fn(ns)


if __name__ == "__main__":
    raise SystemExit(main())
