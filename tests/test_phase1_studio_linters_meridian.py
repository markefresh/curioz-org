#!/usr/bin/env python3
"""Phase 1 tests: Tech Studio, Podcast Batch MCP, Linters, Rules Budget, and Meridian v1.2."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parent.parent
HQ_PLUGIN = REPO_ROOT / "plugins" / "curioz-hq"
TECH_PLUGIN = REPO_ROOT / "plugins" / "curioz-tech-studio"
MEDIA_MCP = TECH_PLUGIN / "mcp" / "curioz_media_analytics_mcp.py"
DOC_LINTER = REPO_ROOT / "scripts" / "linters" / "curioz_doc_linter.py"
CI_GATE = REPO_ROOT / "scripts" / "linters" / "ci_eng_gate.sh"
SEC_GATE = REPO_ROOT / "scripts" / "linters" / "security_gate.sh"


def call_media_mcp(hq_dir: Path, requests: list[dict]) -> list[dict]:
    env = os.environ.copy()
    env["CURIOZ_HQ_DIR"] = str(hq_dir)
    stdin_data = "\n".join(json.dumps(r) for r in requests) + "\n"
    res = subprocess.run(
        ["python3", str(MEDIA_MCP)],
        input=stdin_data,
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return [json.loads(line) for line in res.stdout.strip().splitlines() if line.strip()]


class Phase1StudioLintersAndMeridianTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="curioz_p1_"))
        self.hq = self.tmp / "hq"
        shutil.copytree(REPO_ROOT / "hq", self.hq)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_1_phase1_agents_frontmatter_and_rules_budgets(self) -> None:
        hq_rules = (HQ_PLUGIN / "rules" / "AGENTS.md").read_bytes()
        tech_rules = (TECH_PLUGIN / "rules" / "AGENTS.md").read_bytes()
        self.assertLessEqual(len(hq_rules), 3584)
        self.assertLessEqual(len(tech_rules), 1536)
        self.assertFalse(tech_rules.decode("utf-8").lstrip().startswith("---"))
        self.assertFalse((TECH_PLUGIN / "hooks.json").exists())

        hq_slugs = {p.stem for p in (HQ_PLUGIN / "agents").glob("*.md")}
        tech_slugs = {p.stem for p in (TECH_PLUGIN / "agents").glob("*.md")}
        self.assertTrue({"curioz-ceo", "curioz-cos", "curioz-cfo", "curioz-gc", "curioz-research-ai"}.issubset(hq_slugs))
        self.assertTrue(
            {"curioz-cpo", "curioz-cto", "curioz-staff-dev", "curioz-security", "curioz-qa", "curioz-podcast"}.issubset(tech_slugs)
        )
        self.assertEqual(len(hq_slugs & tech_slugs), 0)

        for p in list((HQ_PLUGIN / "agents").glob("*.md")) + list((TECH_PLUGIN / "agents").glob("*.md")):
            txt = p.read_text(encoding="utf-8")
            m = re.match(r"^---\s*\n(.*?)\n---\s*\n", txt, flags=re.DOTALL)
            self.assertIsNotNone(m, f"Missing frontmatter in {p}")
            for req in ("name:", "description:", "subagent: true", "mainAgent: false", "tools:"):
                self.assertIn(req, m.group(1))

    def test_2_media_analytics_mcp_podcast_vault_and_readonly_posthog(self) -> None:
        resps = call_media_mcp(
            self.hq,
            [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "media_create_episode_brief",
                        "arguments": {
                            "episode_num": 1,
                            "title": "Why Blended Families Break Standard Advice",
                            "pillar": "Blended Families & Real Relationships",
                            "guest": "Elizabeth & Mark",
                            "hook_90s": "Cold open: the moment two calendars collide on Sunday night.",
                            "hearth_bridge": "Mention our shared Sunday reset template inside Hearth.",
                            "batch_session": "kid-free-batch-01",
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "media_update_episode_status",
                        "arguments": {"episode_num": 1, "status": "mastered", "notes": "Batch day 1"},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {
                        "name": "media_log_clip_pack",
                        "arguments": {"episode_num": 1, "clips": ["03:12 Sunday handoff laugh", "18:40 Anxiety truth"]},
                    },
                },
                {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "media_get_vault_summary", "arguments": {}}},
                {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "tools/call",
                    "params": {"name": "media_posthog_query_stub", "arguments": {"hogql_query": "DROP TABLE events"}},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 8,
                    "method": "tools/call",
                    "params": {"name": "media_posthog_query_stub", "arguments": {"hogql_query": "SELECT count() FROM events"}},
                },
            ],
        )
        self.assertEqual(len(resps[1]["result"]["tools"]), 6)
        summary = json.loads(resps[5]["result"]["content"][0]["text"])
        self.assertEqual(summary["ready_buffer_count"], 1)
        self.assertEqual(summary["buffer_gap"], 7)
        self.assertTrue(resps[6]["result"]["isError"])  # DROP TABLE rejected
        ph_ok = json.loads(resps[7]["result"]["content"][0]["text"])
        self.assertEqual(ph_ok["status"], "READ_ONLY_STUB")

    def test_3_doc_linter_validates_profiles_and_catches_slop(self) -> None:
        good_prd = self.tmp / "good_prd.md"
        good_prd.write_text(
            "# Hearth Shared Reset\nProblem: Sunday handoffs drop tasks.\n"
            "Retention: D30 >= 55%.\nViral Loop: Co-parent invite link K >= 0.3.\n"
            "Kill Criteria: Cut if < 20% weekly active households at day 21.\n",
            encoding="utf-8",
        )
        res_good = subprocess.run(["python3", str(DOC_LINTER), "--profile", "prd", str(good_prd)], capture_output=True, text=True)
        self.assertEqual(res_good.returncode, 0, res_good.stdout)

        slop_brief = self.tmp / "slop_brief.md"
        slop_brief.write_text("Cash is $800K. Dissent logged. Priorities: unleash synergy!", encoding="utf-8")
        res_bad = subprocess.run(["python3", str(DOC_LINTER), "--profile", "weekly_brief", str(slop_brief)], capture_output=True, text=True)
        self.assertEqual(res_bad.returncode, 1)

    def test_4_ci_and_security_gates_pass_clean_and_block_defects(self) -> None:
        clean_dir = self.tmp / "clean_repo"
        clean_dir.mkdir()
        (clean_dir / "app.py").write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
        self.assertEqual(subprocess.run(["bash", str(CI_GATE), str(clean_dir)], capture_output=True).returncode, 0)
        self.assertEqual(subprocess.run(["bash", str(SEC_GATE), str(clean_dir)], capture_output=True).returncode, 0)

        dirty_dir = self.tmp / "dirty_repo"
        dirty_dir.mkdir()
        fake_tok = "sk-" + "live1234567890abcdef123456"
        (dirty_dir / "bad.py").write_text(f"KEY = '{fake_tok}'\n<<<<<<< HEAD\n", encoding="utf-8")
        self.assertEqual(subprocess.run(["bash", str(CI_GATE), str(dirty_dir)], capture_output=True).returncode, 1)
        self.assertEqual(subprocess.run(["bash", str(SEC_GATE), str(dirty_dir)], capture_output=True).returncode, 1)


if __name__ == "__main__":
    unittest.main()
