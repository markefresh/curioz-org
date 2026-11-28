#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PLUGINS_DST="$HOME/.gemini/config/plugins"
SIDECARS_DST="$HOME/.gemini/config/sidecars"
MERIDIAN_ROOT="$PLUGINS_DST/brand-marketing-org"
ICLOUD_EXPORT_DIR="/Users/marksmith/Library/Mobile Documents/com~apple~CloudDocs/Curioz Company Org/board-exports"

echo "==> Validating Curioz HQ + Tech Studio repository at $REPO_ROOT"

python3 - "$REPO_ROOT" "$MERIDIAN_ROOT" <<'PYEOF'
import json
import pathlib
import re
import sys

repo_root = pathlib.Path(sys.argv[1])
meridian_root = pathlib.Path(sys.argv[2])

allowed_keys = {
    "name", "displayName", "version", "description", "logo",
    "suggestedPrompts", "author", "homepage", "repository", "disabled",
}

plugins = [
    ("curioz-hq", 3584, True),
    ("curioz-tech-studio", 1536, False),
]

all_curioz_slugs = set()
total_rules_bytes = 0

for pname, max_rule_bytes, expect_hooks in plugins:
    psrc = repo_root / "plugins" / pname
    manifest = json.loads((psrc / "plugin.json").read_text(encoding="utf-8"))
    unknown = set(manifest.keys()) - allowed_keys
    assert not unknown, f"{pname}: unknown plugin.json keys: {unknown}"
    assert manifest.get("name") == pname, f"{pname}: plugin.json name mismatch"

    rules_path = psrc / "rules" / "AGENTS.md"
    rules_bytes = rules_path.read_bytes()
    assert len(rules_bytes) <= max_rule_bytes, f"{pname} rules/AGENTS.md {len(rules_bytes)}B > {max_rule_bytes}B"
    assert not rules_path.read_text(encoding="utf-8").lstrip().startswith("---"), f"{pname} rules must not have YAML frontmatter"
    total_rules_bytes += len(rules_bytes)

    json.loads((psrc / "mcp_config.json").read_text(encoding="utf-8"))
    if expect_hooks:
        json.loads((psrc / "hooks.json").read_text(encoding="utf-8"))
    else:
        assert not (psrc / "hooks.json").exists(), f"{pname} must not ship duplicate hooks.json"

    for ap in sorted((psrc / "agents").glob("*.md")):
        txt = ap.read_text(encoding="utf-8")
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n", txt, flags=re.DOTALL)
        assert m, f"Missing YAML frontmatter in {pname}/{ap.name}"
        fm = m.group(1)
        for req in ("name:", "description:", "subagent: true", "mainAgent: false", "tools:"):
            assert req in fm, f"Missing '{req}' in {pname}/{ap.name}"
        slug = ap.stem
        assert slug.startswith("curioz-"), f"Curioz agent slug must start with curioz-: {slug}"
        assert slug not in all_curioz_slugs, f"Duplicate Curioz slug: {slug}"
        all_curioz_slugs.add(slug)

json.loads((repo_root / "hq" / "finance" / "CAPITAL_ALLOCATION_800K.json").read_text(encoding="utf-8"))
json.loads((repo_root / "hq" / "media" / "podcast_vault.json").read_text(encoding="utf-8"))

for sc in sorted((repo_root / "automations").glob("*.sidecar.json")):
    sd = json.loads(sc.read_text(encoding="utf-8"))
    assert sd.get("builtin") == "schedule" and sd.get("restart_policy") == "always", f"Invalid sidecar: {sc.name}"
    assert "--" in (sd.get("args") or []), f"Missing '--' separator in {sc.name}"

if meridian_root.is_dir():
    m_rules = meridian_root / "rules" / "AGENTS.md"
    if m_rules.is_file():
        total_rules_bytes += len(m_rules.read_bytes())
    assert total_rules_bytes <= 6963, f"Combined always-on rules {total_rules_bytes}B exceed 6963B (6.8 KB)"
    m_agents = meridian_root / "agents"
    if m_agents.is_dir():
        m_slugs = {p.stem for p in m_agents.glob("*.md")}
        overlap = all_curioz_slugs & m_slugs
        assert not overlap, f"Agent slug collision with Meridian: {overlap}"

print(f"Validated 2 Curioz plugins, {len(all_curioz_slugs)} Curioz agents, combined rules = {total_rules_bytes} bytes (<= 6963).")
PYEOF

echo "==> Python syntax check, linters, certification & unit tests"
chmod +x \
  "$REPO_ROOT/scripts/board_approve.py" \
  "$REPO_ROOT/scripts/install-or-sync.sh" \
  "$REPO_ROOT/scripts/linters/curioz_doc_linter.py" \
  "$REPO_ROOT/scripts/linters/financial_model_linter.py" \
  "$REPO_ROOT/scripts/linters/ci_eng_gate.sh" \
  "$REPO_ROOT/scripts/linters/security_gate.sh" \
  "$REPO_ROOT/scripts/certify_employee.py" \
  "$REPO_ROOT/scripts/case_retrieval.py" \
  "$REPO_ROOT/scripts/ccil_attribute.py" \
  "$REPO_ROOT/scripts/init_venture_memory.py"

bash "$REPO_ROOT/scripts/linters/ci_eng_gate.sh" "$REPO_ROOT"
bash "$REPO_ROOT/scripts/linters/security_gate.sh" "$REPO_ROOT"
python3 "$REPO_ROOT/scripts/linters/financial_model_linter.py" "$REPO_ROOT/hq/finance/CAPITAL_ALLOCATION_800K.json"
python3 "$REPO_ROOT/scripts/certify_employee.py" --repo-root "$REPO_ROOT" --hq-dir "$REPO_ROOT/hq"
python3 -m unittest discover -s "$REPO_ROOT/tests" -v

echo "==> Syncing curioz-hq & curioz-tech-studio as real files to $PLUGINS_DST"
for pname in curioz-hq curioz-tech-studio; do
  psrc="$REPO_ROOT/plugins/$pname"
  pdst="$PLUGINS_DST/$pname"
  mkdir -p "$pdst"
  rsync -a --delete \
    --exclude '.governance-cache' \
    --exclude '.runtime-data' \
    --exclude '__pycache__' \
    "$psrc/" "$pdst/"
done

chmod +x \
  "$PLUGINS_DST/curioz-hq/mcp/curioz_hq_memory.py" \
  "$PLUGINS_DST/curioz-hq/mcp/curioz_treasury_mcp.py" \
  "$PLUGINS_DST/curioz-hq/hooks/secret_scan_guard.py" \
  "$PLUGINS_DST/curioz-hq/hooks/tier_authority_gate.py" \
  "$PLUGINS_DST/curioz-hq/hooks/audit_and_reflex_logger.py" \
  "$PLUGINS_DST/curioz-tech-studio/mcp/curioz_media_analytics_mcp.py"

# Patch installed mcp_config.json files with exact resolved machine paths
python3 - "$PLUGINS_DST" "$REPO_ROOT/hq" <<'PYEOF'
import json
import pathlib
import sys

plugins_dst = pathlib.Path(sys.argv[1])
hq_dir = sys.argv[2]

hq_cfg = {
    "mcpServers": {
        "curioz-hq-memory": {
            "command": "python3",
            "args": [str(plugins_dst / "curioz-hq" / "mcp" / "curioz_hq_memory.py")],
            "env": {"CURIOZ_HQ_DIR": hq_dir},
        },
        "curioz-treasury-mcp": {
            "command": "python3",
            "args": [str(plugins_dst / "curioz-hq" / "mcp" / "curioz_treasury_mcp.py")],
            "env": {"CURIOZ_HQ_DIR": hq_dir},
        },
    }
}
(plugins_dst / "curioz-hq" / "mcp_config.json").write_text(json.dumps(hq_cfg, indent=2) + "\n", encoding="utf-8")

tech_cfg = {
    "mcpServers": {
        "curioz-media-analytics-mcp": {
            "command": "python3",
            "args": [str(plugins_dst / "curioz-tech-studio" / "mcp" / "curioz_media_analytics_mcp.py")],
            "env": {"CURIOZ_HQ_DIR": hq_dir},
        }
    }
}
(plugins_dst / "curioz-tech-studio" / "mcp_config.json").write_text(json.dumps(tech_cfg, indent=2) + "\n", encoding="utf-8")
PYEOF

# Install scheduled cron sidecars (never auto-enable or touch user_config.json)
for sc in "$REPO_ROOT/automations"/*.sidecar.json; do
  sc_id="$(basename "$sc" .sidecar.json)"
  mkdir -p "$SIDECARS_DST/$sc_id"
  cp "$sc" "$SIDECARS_DST/$sc_id/sidecar.json"
done

# Populate fail-closed governance cache inside curioz-hq
CACHE_DIR="$PLUGINS_DST/curioz-hq/.governance-cache"
mkdir -p "$CACHE_DIR/approval-queue"
cp "$REPO_ROOT/hq/finance/CAPITAL_ALLOCATION_800K.json" "$CACHE_DIR/CAPITAL_ALLOCATION_800K.json"
if compgen -G "$REPO_ROOT/hq/comms/approval-queue/APPROVED-*.json" > /dev/null; then
  cp "$REPO_ROOT/hq/comms/approval-queue/APPROVED-"*.json "$CACHE_DIR/approval-queue/"
fi
if [ -f "$REPO_ROOT/hq/comms/approval-queue/EMERGENCY_FREEZE.flag" ]; then
  cp "$REPO_ROOT/hq/comms/approval-queue/EMERGENCY_FREEZE.flag" "$CACHE_DIR/EMERGENCY_FREEZE.flag"
else
  rm -f "$CACHE_DIR/EMERGENCY_FREEZE.flag"
fi

# One-way readable iCloud export mirror (strictly zero .git/)
if [ -d "$(dirname "$ICLOUD_EXPORT_DIR")" ] && [ -w "$(dirname "$ICLOUD_EXPORT_DIR")" ]; then
  mkdir -p "$ICLOUD_EXPORT_DIR/board-packets" "$ICLOUD_EXPORT_DIR/weekly-briefs"
  cp "$REPO_ROOT/hq/charter/COMPANY_CHARTER.md" "$ICLOUD_EXPORT_DIR/"
  cp "$REPO_ROOT/hq/finance/CAPITAL_LEDGER.md" "$ICLOUD_EXPORT_DIR/"
  cp "$REPO_ROOT/hq/strategy/DECISION_LOG.md" "$ICLOUD_EXPORT_DIR/"
  cp "$REPO_ROOT/hq/hr/PERFORMANCE_LEDGER.md" "$ICLOUD_EXPORT_DIR/"
  rsync -a --delete "$REPO_ROOT/hq/comms/board-packets/" "$ICLOUD_EXPORT_DIR/board-packets/"
  rsync -a --delete "$REPO_ROOT/hq/comms/weekly-briefs/" "$ICLOUD_EXPORT_DIR/weekly-briefs/"
  echo "==> Mirrored human-readable exports to $ICLOUD_EXPORT_DIR"
else
  echo "==> Skipped iCloud mirror (directory not writable in current sandbox)"
fi

echo "==> Curioz Phase 0 + 1 + 2 sync complete!"
