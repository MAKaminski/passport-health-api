#!/usr/bin/env bash
# One-command setup for phmcp: venv + install + dedicated browser + first check.
#   ./scripts/setup.sh                full setup, then wait for you to sign in
#   ./scripts/setup.sh --no-browser   install + offline self-test only (CI, clean-room tests)
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
NO_BROWSER=0
for a in "$@"; do [ "$a" = "--no-browser" ] && NO_BROWSER=1; done

say() { printf '\n==> %s\n' "$*"; }

say "1/4 Python environment"
if command -v uv >/dev/null 2>&1; then
  uv venv .venv --python ">=3.11" --allow-existing -q
  uv pip install --python .venv/bin/python -q -e ".[dev]"
else
  PY=""
  for c in python3.13 python3.12 python3.11 python3; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then PY="$c"; break; fi
  done
  if [ -z "$PY" ]; then
    echo "error: need Python 3.11+ or uv. Install uv:  curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
    exit 1
  fi
  "$PY" -m venv .venv
  .venv/bin/python -m pip install -q -U pip
  .venv/bin/python -m pip install -q -e ".[dev]"
fi
PHMCP="$ROOT/.venv/bin/phmcp"
"$PHMCP" --help >/dev/null && echo "installed: $PHMCP"

say "2/4 Offline self-test (synthetic invoices, no browser, no network)"
.venv/bin/python -m pytest -q 2>&1 | tail -1
.venv/bin/python scripts/make_sample.py >/dev/null
"$PHMCP" invoices parse examples/sample_invoice.pdf

if [ "$NO_BROWSER" = "1" ]; then
  say "Done (browser step skipped). Next: ./scripts/launch-browser.sh"
else
  say "3/4 Dedicated browser profile"
  "$ROOT/scripts/launch-browser.sh"

  say "4/4 Sign in once"
  echo "In the browser window, sign in at https://mypassporthealth.com yourself."
  echo "phmcp never sees your password. Waiting up to 5 minutes..."
  ok=0
  for _ in $(seq 1 100); do
    if "$PHMCP" session check >/dev/null 2>&1; then ok=1; break; fi
    sleep 3
  done
  if [ "$ok" = "1" ]; then
    echo "session: signed in"
    "$PHMCP" invoices list || true
  else
    echo "Not signed in yet. Sign in, then run:  $PHMCP session check"
  fi
fi

cat <<EOF

Next steps
  List invoices:     $PHMCP invoices list
  Get one invoice:   $PHMCP invoices get <id>
  Add to Claude Code:
    claude mcp add phmcp -- "$PHMCP" serve
EOF
