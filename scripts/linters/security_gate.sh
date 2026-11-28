#!/usr/bin/env bash
set -euo pipefail

TARGET="${1:-.}"
if [ ! -d "$TARGET" ]; then
  echo "FAIL: Target directory not found: $TARGET" >&2
  exit 1
fi

echo "==> Running security_gate on $TARGET"

# 1. Hardcoded .env files
ENV_FILES=$(find "$TARGET" -maxdepth 4 -type f -name '.env*' ! -name '*.example' ! -name '*.template' -not -path '*/.git/*' 2>/dev/null || true)
if [ -n "$ENV_FILES" ]; then
  echo "FAIL: Committed/unignored .env file(s) detected:" >&2
  echo "$ENV_FILES" >&2
  exit 1
fi

# 2. Hardcoded secret literals (excluding tests & linter definitions)
SECRET_REGEX='(\bsk-(live|test|proj)?[A-Za-z0-9_-]{20,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bAIza[0-9A-Za-z_-]{30,}|\bxox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN (RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----)'
if grep -rnE "$SECRET_REGEX" "$TARGET" \
  --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.venv --exclude-dir=__pycache__ \
  --exclude='test_*.py' --exclude='secret_scan_guard.py' --exclude='security_gate.sh' >/dev/null 2>&1; then
  echo "FAIL: Potential hardcoded secret literal detected!" >&2
  exit 1
fi

# 3. Dangerous shell=True / eval( in Python source
if grep -rnE '(subprocess\.[a-zA-Z_]+\([^)]*shell\s*=\s*True|\beval\()' "$TARGET" \
  --include='*.py' --exclude='test_*.py' --exclude='secret_scan_guard.py' >/dev/null 2>&1; then
  echo "FAIL: Unsafe subprocess(shell=True) or eval() detected in Python source!" >&2
  exit 1
fi

echo "PASS: security_gate clean."
