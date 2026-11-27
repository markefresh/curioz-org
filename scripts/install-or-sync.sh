#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PLUGIN_SRC="$REPO_ROOT/plugins/curioz-hq"
PLUGIN_DST="$HOME/.gemini/config/plugins/curioz-hq"
MERIDIAN_AGENTS="$HOME/.gemini/config/plugins/brand-marketing-org/agents"
ICLOUD_EXPORT_DIR="/Users/marksmith/Library/Mobile Documents/com~apple~CloudDocs/Curioz Company Org/board-exports"

echo "==> Validating Curioz HQ repository at $REPO_ROOT"

python3 - "$REPO_ROOT" "$MERIDIAN_AGENTS" <<'PYEOF'
import json
import pathlib
import re
import sys

repo_root = pathlib.Path(sys.argv[1])
meridian_agents = pathlib.Path(sys.argv[2])
plugin_src = repo_root / "plugins" / "curioz-hq"

# 1. Validate plugin.json strict keys
allowed_keys = {
    "name", "displayName", "version", "description", "logo",
    "suggestedPrompts", "author", "homepage", "repository", "disabled",
}
manifest = json.loads((plugin_src / "plugin.json").read_text(encoding="utf-8"))
unknown = set(manifest.keys()) - allowed_keys
assert not unknown, f"Unknown plugin.json keys: {unknown}"
assert manifest.get("name") == "curioz-hq", "plugin.json name must be curioz-hq"

# 2. Validate rules/AGENTS.md size <= 3584 bytes and no YAML frontmatter
rules_path = plugin_src / "rules" / "AGENTS.md"
rules_bytes = rules_path.read_bytes()
assert len(rules_bytes) <= 3584, f"rules/AGENTS.md too large: {len(rules_bytes)} bytes > 3584"
assert not rules_path.read_text(encoding="utf-8").lstrip().startswith("---"), "rules/AGENTS.md must not have YAML frontmatter"

# 3. Validate JSON configs
for jp in [
    plugin_src / "hooks.json",
    plugin_src / "mcp_config.json",
    repo_root / "hq" / "finance" / "CAPITAL_ALLOCATION_800K.json",
]:
    json.loads(jp.read_text(encoding="utf-8"))

# 4. Validate agent frontmatter and zero slug collision with Meridian
curioz_slugs = set()
for ap in sorted((plugin_src / "agents").glob("*.md")):
    txt = ap.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", txt, flags=re.DOTALL)
    assert m, f"Missing YAML frontmatter in {ap.name}"
    fm = m.group(1)
    for req in ("name:", "description:", "subagent: true", "mainAgent: false", "tools:"):
        assert req in fm, f"Missing '{req}' in {ap.name}"
    slug = ap.stem
    assert slug.startswith("curioz-"), f"Curioz agent slug must start with curioz-: {slug}"
    curioz_slugs.add(slug)

if meridian_agents.is_dir():
    meridian_slugs = {p.stem for p in meridian_agents.glob("*.md")}
    overlap = curioz_slugs & meridian_slugs
    assert not overlap, f"Agent slug collision with Meridian: {overlap}"

print(f"Validated plugin manifest, rules ({len(rules_bytes)} bytes), configs, and {len(curioz_slugs)} agents.")
PYEOF

echo "==> Python syntax check & unit tests"
python3 -m py_compile \
  "$PLUGIN_SRC/mcp/curioz_hq_memory.py" \
  "$PLUGIN_SRC/hooks/secret_scan_guard.py" \
  "$PLUGIN_SRC/hooks/tier_authority_gate.py" \
  "$PLUGIN_SRC/hooks/audit_and_reflex_logger.py" \
  "$REPO_ROOT/scripts/board_approve.py" \
  "$REPO_ROOT/tests/test_phase0_security_and_mcp.py"

python3 -m unittest discover -s "$REPO_ROOT/tests" -v

echo "==> Syncing plugin as real files to $PLUGIN_DST"
mkdir -p "$PLUGIN_DST"
rsync -a --delete \
  --exclude '.governance-cache' \
  --exclude '.runtime-data' \
  --exclude '__pycache__' \
  "$PLUGIN_SRC/" "$PLUGIN_DST/"

chmod +x \
  "$PLUGIN_DST/mcp/curioz_hq_memory.py" \
  "$PLUGIN_DST/hooks/secret_scan_guard.py" \
  "$PLUGIN_DST/hooks/tier_authority_gate.py" \
  "$PLUGIN_DST/hooks/audit_and_reflex_logger.py" \
  "$REPO_ROOT/scripts/board_approve.py" \
  "$REPO_ROOT/scripts/install-or-sync.sh"

# Patch installed mcp_config.json with exact machine paths
python3 - "$PLUGIN_DST/mcp_config.json" "$PLUGIN_DST/mcp/curioz_hq_memory.py" "$REPO_ROOT/hq" <<'PYEOF'
import json
import pathlib
import sys

cfg_path = pathlib.Path(sys.argv[1])
mcp_script = sys.argv[2]
hq_dir = sys.argv[3]
cfg = {
    "mcpServers": {
        "curioz-hq-memory": {
            "command": "python3",
            "args": [mcp_script],
            "env": {"CURIOZ_HQ_DIR": hq_dir},
        }
    }
}
cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
PYEOF

# Populate fail-closed governance cache inside plugin dir
CACHE_DIR="$PLUGIN_DST/.governance-cache"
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
  rsync -a --delete "$REPO_ROOT/hq/comms/board-packets/" "$ICLOUD_EXPORT_DIR/board-packets/"
  rsync -a --delete "$REPO_ROOT/hq/comms/weekly-briefs/" "$ICLOUD_EXPORT_DIR/weekly-briefs/"
  echo "==> Mirrored human-readable exports to $ICLOUD_EXPORT_DIR"
else
  echo "==> Skipped iCloud mirror (directory not writable in current sandbox)"
fi

echo "==> Curioz Phase 0 sync complete!"
