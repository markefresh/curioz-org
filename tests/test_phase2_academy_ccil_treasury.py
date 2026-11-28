#!/usr/bin/env python3
"""Phase 2 tests: Treasury MCP, Academy certification, CCIL Loop 2, BM25 retrieval, Sidecars, and .curioz/ init."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parent.parent
TREASURY_MCP = REPO_ROOT / "plugins" / "curioz-hq" / "mcp" / "curioz_treasury_mcp.py"
FIN_LINTER = REPO_ROOT / "scripts" / "linters" / "financial_model_linter.py"
CERTIFIER = REPO_ROOT / "scripts" / "certify_employee.py"
RETRIEVER = REPO_ROOT / "scripts" / "case_retrieval.py"
CCIL_ATTR = REPO_ROOT / "scripts" / "ccil_attribute.py"
INIT_VENTURE = REPO_ROOT / "scripts" / "init_venture_memory.py"


def call_treasury_mcp(hq_dir: Path, requests: list[dict]) -> list[dict]:
    env = os.environ.copy()
    env["CURIOZ_HQ_DIR"] = str(hq_dir)
    stdin_data = "\n".join(json.dumps(r) for r in requests) + "\n"
    res = subprocess.run(
        ["python3", str(TREASURY_MCP)],
        input=stdin_data,
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return [json.loads(line) for line in res.stdout.strip().splitlines() if line.strip()]


class Phase2AcademyCcilTreasuryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="curioz_p2_"))
        self.hq = self.tmp / "hq"
        shutil.copytree(REPO_ROOT / "hq", self.hq)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_1_phase2_roster_and_certifier(self) -> None:
        hq_slugs = {p.stem for p in (REPO_ROOT / "plugins" / "curioz-hq" / "agents").glob("*.md")}
        tech_slugs = {p.stem for p in (REPO_ROOT / "plugins" / "curioz-tech-studio" / "agents").glob("*.md")}
        self.assertEqual(len(hq_slugs), 7)
        self.assertEqual(len(tech_slugs), 7)
        self.assertEqual(len(hq_slugs & tech_slugs), 0)
        res = subprocess.run(["python3", str(CERTIFIER), "--repo-root", str(REPO_ROOT), "--hq-dir", str(self.hq)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_2_treasury_mcp_readonly_and_scorp_waterfall(self) -> None:
        resps = call_treasury_mcp(
            self.hq,
            [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "treasury_get_barbell_snapshot", "arguments": {}}},
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "treasury_check_scorp_waterfall", "arguments": {"monthly_net_profit_usd": 50000, "reasonable_w2_floor_met": False}},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {"name": "treasury_check_scorp_waterfall", "arguments": {"monthly_net_profit_usd": 50000, "reasonable_w2_floor_met": True}},
                },
            ],
        )
        self.assertEqual(len(resps[1]["result"]["tools"]), 5)
        snap = json.loads(resps[2]["result"]["content"][0]["text"])
        self.assertEqual(snap["total_capital_usd"], 800000.0)
        self.assertTrue(snap["read_only"])
        wf_blocked = json.loads(resps[3]["result"]["content"][0]["text"])
        self.assertEqual(wf_blocked["pro_rata_distribution_usd"], 0.0)
        wf_ok = json.loads(resps[4]["result"]["content"][0]["text"])
        self.assertGreater(wf_ok["pro_rata_distribution_usd"], 0.0)

    def test_3_financial_model_linter_json_and_md(self) -> None:
        r_ok = subprocess.run(["python3", str(FIN_LINTER), str(self.hq / "finance" / "CAPITAL_ALLOCATION_800K.json")], capture_output=True, text=True)
        self.assertEqual(r_ok.returncode, 0, r_ok.stdout)

        bad_json = self.tmp / "bad_alloc.json"
        bad_json.write_text(json.dumps({"total_capital_usd": 800000, "buckets": {"fortress_reserve": {"allocated_usd": 100000}}}), encoding="utf-8")
        r_bad = subprocess.run(["python3", str(FIN_LINTER), str(bad_json)], capture_output=True, text=True)
        self.assertEqual(r_bad.returncode, 1)

    def test_4_ccil_attribute_brier_cassandra_and_small_sample_fallback(self) -> None:
        # Add test decision with dissenter + missed prediction
        with open(self.hq / "strategy" / "DECISION_LOG.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "decision_id": "DEC-TEST-1",
                "date": "2026-11-27",
                "title": "Test risky bet",
                "owner": "curioz-cpo",
                "ruling": "Ship widget",
                "confidence_p": 0.9,
                "eval_date": "2026-12-31",
                "metric": "d14_retention",
                "target_threshold": ">= 0.35",
                "dissenters": [{"slug": "curioz-cfo", "p_risk": 0.7}],
            }) + "\n")

        outcomes = self.tmp / "outcomes.json"
        outcomes.write_text(json.dumps({
            "DEC-TEST-1": {"outcome": 0, "venture": "hearth", "tags": ["retention"], "lesson": "Widget lacked onboarding clarity."}
        }), encoding="utf-8")

        res = subprocess.run(["python3", str(CCIL_ATTR), "--hq-dir", str(self.hq), "--outcomes", str(outcomes)], capture_output=True, text=True, check=True)
        data = json.loads(res.stdout)
        self.assertTrue(data["small_sample_fallback_active"])
        self.assertAlmostEqual(data["graded"][0]["brier_score"], 0.81, places=4)

        ledger = {json.loads(ln)["slug"]: json.loads(ln) for ln in (self.hq / "hr" / "performance_ledger.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()}
        self.assertEqual(ledger["curioz-cfo"]["cassandra_wins"], 1)
        self.assertEqual(ledger["curioz-cpo"]["coaching_flags"], 1)
        self.assertLessEqual(len(ledger["curioz-cpo"]["coaching_mandate"]), 280)

    def test_5_case_retrieval_bm25_and_init_venture_memory(self) -> None:
        res = subprocess.run(["python3", str(RETRIEVER), "--hq-dir", str(self.hq), "--query", "trademark hearth name collision", "--top-k", "2"], capture_output=True, text=True, check=True)
        cases = json.loads(res.stdout)
        self.assertEqual(cases[0]["case_id"], "CASE-004")

        venture_dir = self.tmp / "hearth_repo"
        (venture_dir / ".brand").mkdir(parents=True)
        (venture_dir / ".brand" / "BRAND_BIBLE.md").write_text("# Existing Meridian Brand\n", encoding="utf-8")
        subprocess.run(["python3", str(INIT_VENTURE), "--venture", "hearth", "--path", str(venture_dir)], check=True, capture_output=True)
        self.assertTrue((venture_dir / ".curioz" / "UNIT_ECONOMICS.md").is_file())
        self.assertEqual((venture_dir / ".brand" / "BRAND_BIBLE.md").read_text(encoding="utf-8"), "# Existing Meridian Brand\n")
        self.assertEqual(subprocess.run(["python3", str(FIN_LINTER), str(venture_dir / ".curioz" / "UNIT_ECONOMICS.md")], capture_output=True).returncode, 0)

    def test_6_sidecar_automations_strictly_valid_and_no_wildcards(self) -> None:
        sidecars = sorted((REPO_ROOT / "automations").glob("*.sidecar.json"))
        self.assertEqual(len(sidecars), 3)
        for sc in sidecars:
            data = json.loads(sc.read_text(encoding="utf-8"))
            self.assertEqual(data["builtin"], "schedule")
            self.assertEqual(data["restart_policy"], "always")
            self.assertTrue(data["args"][0].startswith("CRON_TZ=America/Chicago "))
            self.assertIn("--", data["args"])
            grants = data["agent_permissions"]["access_grants"]
            self.assertTrue(grants)
            for g in grants:
                self.assertNotIn("*", g)


if __name__ == "__main__":
    unittest.main()
