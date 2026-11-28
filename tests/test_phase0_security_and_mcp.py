#!/usr/bin/env python3
"""Red-team security, governance, and MCP verification suite for Curioz Phase 0."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = REPO_ROOT / "plugins" / "curioz-hq"
SECRET_HOOK = PLUGIN_ROOT / "hooks" / "secret_scan_guard.py"
TIER_HOOK = PLUGIN_ROOT / "hooks" / "tier_authority_gate.py"
AUDIT_HOOK = PLUGIN_ROOT / "hooks" / "audit_and_reflex_logger.py"
MCP_SCRIPT = PLUGIN_ROOT / "mcp" / "curioz_hq_memory.py"
BOARD_CLI = REPO_ROOT / "scripts" / "board_approve.py"


def run_hook(script: Path, payload: dict, env_extra: dict | None = None) -> dict:
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    res = subprocess.run(
        ["python3", str(script)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return json.loads(res.stdout)


def call_mcp(hq_dir: Path, requests: list[dict]) -> list[dict]:
    env = os.environ.copy()
    env["CURIOZ_HQ_DIR"] = str(hq_dir)
    stdin_data = "\n".join(json.dumps(r) for r in requests) + "\n"
    res = subprocess.run(
        ["python3", str(MCP_SCRIPT)],
        input=stdin_data,
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return [json.loads(line) for line in res.stdout.strip().splitlines() if line.strip()]


class Phase0SecurityAndMcpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="curioz_test_"))
        self.hq = self.tmp / "hq"
        shutil.copytree(REPO_ROOT / "hq", self.hq)
        self.cache = self.tmp / "gov-cache"
        self.cache.mkdir()
        shutil.copy(
            self.hq / "finance" / "CAPITAL_ALLOCATION_800K.json",
            self.cache / "CAPITAL_ALLOCATION_800K.json",
        )
        self.approval_dir = self.tmp / "approvals"
        self.approval_dir.mkdir()
        self.key_dir = self.tmp / "keys"
        subprocess.run(
            ["python3", str(BOARD_CLI), "init-key", "--director", "elizabeth", "--key-dir", str(self.key_dir)],
            check=True,
            capture_output=True,
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_1_plugin_structure_and_rules_budget(self) -> None:
        rules = (PLUGIN_ROOT / "rules" / "AGENTS.md").read_bytes()
        self.assertLessEqual(len(rules), 3584)
        self.assertFalse(rules.decode("utf-8").lstrip().startswith("---"))
        manifest = json.loads((PLUGIN_ROOT / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], "curioz-hq")
        self.assertTrue((PLUGIN_ROOT / "hooks.json").is_file())

    def test_2_secret_scan_blocks_keys_and_protected_writes(self) -> None:
        r1 = run_hook(
            SECRET_HOOK,
            {"toolCall": {"name": "write_file", "args": {"Path": "/tmp/x.py", "Content": "KEY = 'sk-live1234567890abcdef123456'"}}},
        )
        self.assertEqual(r1["decision"], "deny")

        r2 = run_hook(
            SECRET_HOOK,
            {"toolCall": {"name": "write_file", "args": {"Path": "/tmp/hq/comms/approval-queue/APPROVED-fake.json", "Content": "{}"}}},
        )
        self.assertEqual(r2["decision"], "deny")

        r3 = run_hook(
            SECRET_HOOK,
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "touch /tmp/EMERGENCY_FREEZE.flag"}}},
        )
        self.assertEqual(r3["decision"], "deny")

    def test_3_fail_closed_when_governance_cache_missing(self) -> None:
        r = run_hook(
            TIER_HOOK,
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "vercel --prod"}}},
            env_extra={"CURIOZ_GOVERNANCE_CACHE": str(self.tmp / "nonexistent-cache")},
        )
        self.assertEqual(r["decision"], "deny")

    def test_4_safe_local_commands_allowed_without_friction(self) -> None:
        r = run_hook(
            TIER_HOOK,
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "git status && python3 -m unittest"}}},
            env_extra={"CURIOZ_GOVERNANCE_CACHE": str(self.tmp / "nonexistent-cache")},
        )
        self.assertEqual(r["decision"], "allow")

    def test_5_tier2_prompts_force_ask(self) -> None:
        r = run_hook(
            TIER_HOOK,
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "gh pr create --title test"}}},
            env_extra={"CURIOZ_GOVERNANCE_CACHE": str(self.cache)},
        )
        self.assertEqual(r["decision"], "force_ask")

    def test_6_tier3_denies_without_ticket_and_denies_forged_ticket(self) -> None:
        base_env = {
            "CURIOZ_GOVERNANCE_CACHE": str(self.cache),
            "CURIOZ_APPROVAL_DIR": str(self.approval_dir),
            "CURIOZ_TEST_KEY_DIR": str(self.key_dir),
        }
        # No ticket -> deny
        r_no = run_hook(
            TIER_HOOK,
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "gmail send --to test@example.com"}}},
            env_extra=base_env,
        )
        self.assertEqual(r_no["decision"], "deny")

        # Forged ticket -> deny
        forged = self.approval_dir / "APPROVED-fake.json"
        forged.write_text(
            json.dumps({
                "ticket_id": "fake",
                "status": "APPROVED",
                "expires_utc": "2099-01-01T00:00:00+00:00",
                "approvers": ["elizabeth"],
                "payload": {"amount_usd": 9000},
                "payload_sha256": "deadbeef",
                "signatures": {"elizabeth": "deadbeef"},
            }),
            encoding="utf-8",
        )
        r_forged = run_hook(
            TIER_HOOK,
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "gmail send --to test@example.com"}}},
            env_extra=base_env,
        )
        self.assertEqual(r_forged["decision"], "deny")

    def test_7_single_director_hmac_approval_unlocks_force_ask_with_partner_fyi(self) -> None:
        # Stage PENDING ticket via MCP
        resps = call_mcp(
            self.hq,
            [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "hq_create_approval_ticket",
                        "arguments": {
                            "action_type": "hearth_h1_tranche_release",
                            "amount_usd": 40000,
                            "bucket": "hearth_app",
                            "summary": "Release Hearth H1 $40K MVP tranche",
                            "requested_by": "curioz-ceo",
                        },
                    },
                },
            ],
        )
        ticket_data = json.loads(resps[1]["result"]["content"][0]["text"])
        pending_file = self.hq / ticket_data["ticket_path"]
        self.assertTrue(pending_file.is_file())
        self.assertTrue(ticket_data["ticket"]["partner_fyi_required"])

        # Elizabeth signs via human-only CLI (Single-Director authority, isolated HOME)
        cli_env = os.environ.copy()
        cli_env["HOME"] = str(self.tmp)
        subprocess.run(
            ["python3", str(BOARD_CLI), "approve", str(pending_file), "--director", "elizabeth", "--key-dir", str(self.key_dir)],
            check=True,
            capture_output=True,
            env=cli_env,
        )
        approved_files = list(pending_file.parent.glob("APPROVED-*.json"))
        self.assertEqual(len(approved_files), 1)

        r = run_hook(
            TIER_HOOK,
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "vercel --prod"}}},
            env_extra={
                "CURIOZ_GOVERNANCE_CACHE": str(self.cache),
                "CURIOZ_APPROVAL_DIR": str(pending_file.parent),
                "CURIOZ_TEST_KEY_DIR": str(self.key_dir),
            },
        )
        self.assertEqual(r["decision"], "force_ask")
        self.assertIn("PARTNER FYI", r["reason"])

    def test_8_emergency_freeze_blocks_even_with_valid_ticket(self) -> None:
        (self.cache / "EMERGENCY_FREEZE.flag").write_text("{\"frozen_by\":\"mark\"}", encoding="utf-8")
        r = run_hook(
            TIER_HOOK,
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "gh pr create --title test"}}},
            env_extra={"CURIOZ_GOVERNANCE_CACHE": str(self.cache)},
        )
        self.assertEqual(r["decision"], "deny")

    def test_9_mcp_path_jail_and_posttooluse_reflex_log(self) -> None:
        resps = call_mcp(
            self.hq,
            [
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "hq_read_doc", "arguments": {"rel_path": "../../etc/passwd"}}},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "hq_check_budget_status", "arguments": {}}},
            ],
        )
        self.assertEqual(len(resps[0]["result"]["tools"]), 7)
        self.assertTrue(resps[1]["result"]["isError"])
        budget = json.loads(resps[2]["result"]["content"][0]["text"])
        self.assertEqual(budget["governance"]["tier3_approvers_required"], 1)
        self.assertEqual(budget["governance"]["year1_founder_draw_usd"], 0)

        audit_out = run_hook(
            AUDIT_HOOK,
            {"toolCall": {"name": "run_command"}, "cwd": "/tmp", "error": "boom"},
            env_extra={"CURIOZ_AUDIT_DATA_DIR": str(self.tmp / "runtime")},
        )
        self.assertEqual(audit_out, {})
        self.assertTrue((self.tmp / "runtime" / "telemetry" / "reflex_events.jsonl").is_file())


if __name__ == "__main__":
    unittest.main()
