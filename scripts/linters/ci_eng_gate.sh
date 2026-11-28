#!/usr/bin/env bash
set -euo pipefail

TARGET="${1:-.}"
if [ ! -d "$TARGET" ]; then
  echo "FAIL: Target directory not found: $TARGET" >&2
  exit 1
fi

echo "==> Running ci_eng_gate on $TARGET"

# 1. Git merge conflict markers
if grep -rnE '^(<<<<<<<|=======|>>>>>>>)' "$TARGET" \
  --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.venv --exclude-dir=__pycache__ \
  --exclude='ci_eng_gate.sh' --exclude='test_*.py' >/dev/null 2>&1; then
  echo "FAIL: Git merge conflict markers detected in $TARGET" >&2
  grep -rnE '^(<<<<<<<|=======|>>>>>>>)' "$TARGET" \
    --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.venv --exclude-dir=__pycache__ \
    --exclude='ci_eng_gate.sh' --exclude='test_*.py' >&2
  exit 1
fi

# 2. Compile check all Python files
while IFS= read -r -d '' pyfile; do
  python3 -m py_compile "$pyfile"
done < <(find "$TARGET" -type f -name '*.py' -not -path '*/.git/*' -not -path '*/.venv/*' -not -path '*/__pycache__/*' -print0)

# 3. Large binary file check (> 25 MB)
LARGE_FILES=$(find "$TARGET" -type f -size +25M -not -path '*/.git/*' -not -path '*/node_modules/*' 2>/dev/null || true)
if [ -n "$LARGE_FILES" ]; then
  echo "FAIL: Files > 25 MB detected:" >&2
  echo "$LARGE_FILES" >&2
  exit 1
fi

echo "PASS: ci_eng_gate clean."
