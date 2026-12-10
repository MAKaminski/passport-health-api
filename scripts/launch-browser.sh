#!/usr/bin/env bash
# Start (or reuse) a dedicated, debuggable browser profile for phmcp.
# Brave first, then Chrome, then Chromium. Override with PHMCP_BROWSER=/path/to/browser-binary.
# Your everyday profile is never touched: phmcp uses its own profile under ~/.phmcp/.
set -euo pipefail

PORT="${PHMCP_CDP_PORT:-9222}"
PORTAL="https://mypassporthealth.com"
HOME_DIR="${PHMCP_HOME:-$HOME/.phmcp}"
DRY="${PHMCP_DRY_RUN:-0}"

if curl -fs "http://127.0.0.1:${PORT}/json/version" >/dev/null 2>&1; then
  echo "browser: already listening on port ${PORT} - reusing it"
  exit 0
fi

find_browser() {
  if [ -n "${PHMCP_BROWSER:-}" ]; then echo "$PHMCP_BROWSER"; return; fi
  local c
  for c in \
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser" \
    "$HOME/Applications/Brave Browser.app/Contents/MacOS/Brave Browser" \
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
    "/Applications/Chromium.app/Contents/MacOS/Chromium" \
    "$(command -v brave-browser 2>/dev/null || true)" \
    "$(command -v brave 2>/dev/null || true)" \
    "$(command -v google-chrome 2>/dev/null || true)" \
    "$(command -v chromium 2>/dev/null || true)" \
    "$(command -v chromium-browser 2>/dev/null || true)"; do
    if [ -n "$c" ] && [ -x "$c" ]; then echo "$c"; return; fi
  done
}

BIN="$(find_browser)"
if [ -z "$BIN" ] || [ ! -x "$BIN" ]; then
  echo "error: no usable Brave, Chrome or Chromium found. Install one, or set PHMCP_BROWSER=/path/to/binary" >&2
  exit 1
fi

case "$BIN" in
  *Brave*|*brave*) PROFILE="$HOME_DIR/brave-profile" ;;
  *) PROFILE="$HOME_DIR/chrome-profile" ;;
esac
mkdir -p "$PROFILE"

echo "browser: $(basename "$BIN")"
echo "profile: $PROFILE  (dedicated to phmcp; your normal profile is untouched)"
if [ "$DRY" = "1" ]; then
  echo "dry run: would launch with --remote-debugging-port=${PORT}"
  exit 0
fi

nohup "$BIN" --remote-debugging-port="$PORT" --user-data-dir="$PROFILE" \
  --no-first-run --no-default-browser-check "$PORTAL" >/dev/null 2>&1 &

for _ in $(seq 1 30); do
  if curl -fs "http://127.0.0.1:${PORT}/json/version" >/dev/null 2>&1; then
    echo "browser: ready on port ${PORT}"
    exit 0
  fi
  sleep 1
done
echo "error: browser started but port ${PORT} never opened. Quit every window that uses this profile and retry." >&2
exit 1
