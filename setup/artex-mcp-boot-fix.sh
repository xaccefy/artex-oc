#!/bin/sh
# Boot race fix: OpenCode's MCP client retries a failed remote connect only
# briefly (~2s) and then latches "failed" (ECONNRESET/ECONNREFUSED) — but
# ScopeSentry needs ~30s after boot to become ready (Mongo healthy-gated).
# Wait for the web UI, then restart the OpenCode background service ONLY if
# scopesentry is latched failed (no-op on healthy boots where OpenCode
# started late enough to connect cleanly).
for _ in $(seq 1 24); do
  curl -sf --max-time 5 http://127.0.0.1:8082/ >/dev/null 2>&1 && break
  sleep 5
done
sleep 2
if timeout 60 opencode mcp list 2>/dev/null | grep -q 'scopesentry.*failed'; then
  opencode service restart >/dev/null 2>&1 || true
fi
exit 0
