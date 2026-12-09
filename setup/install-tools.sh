#!/bin/sh
# Install host tooling for the artex-oc OpenCode setup (Linux).
# Idempotent-ish: safe to re-run. Secrets are never written by this script
# except generated local passwords (0600) for ScopeSentry.
set -eu
cd "$(dirname "$0")/.."
ROOT=$PWD
echo "== bbot (uv tool, Python 3.12) =="
command -v bbot >/dev/null || { uv python install 3.12; uv tool install --python 3.12 bbot; }
echo "== playwright-cli + chromium =="
command -v playwright-cli >/dev/null || npm i -g @playwright/cli@0.1.25
PW_BIN=$HOME/.npm-global/lib/node_modules/@playwright/cli/node_modules/.bin/playwright
[ -x "$PW_BIN" ] && "$PW_BIN" install chromium || echo "WARN: bundled playwright not found; run: npx playwright install chromium"
echo "== nuclei templates (default path) =="
if [ -d "$HOME/tools/nuclei-templates" ]; then
  ln -sfn "$HOME/tools/nuclei-templates" "$HOME/nuclei-templates"
elif [ ! -e "$HOME/nuclei-templates" ]; then
  nuclei -update-templates -duc || echo "WARN: template download failed; clone nuclei-templates to ~/tools/nuclei-templates"
fi
echo "== rea MCP (npm rea-agents + jadx jar) =="
mkdir -p "$HOME/.local/share/rea-mcp" "$HOME/.cache/rea-tmp" "$HOME/.cache/rea-cache"
cd "$HOME/.local/share/rea-mcp"
printf '{"name":"rea-mcp-host","private":true,"dependencies":{"rea-agents":"6.8.0"}}' > package.json
npm install --ignore-scripts --no-audit --no-fund
if [ ! -f jadx-headless-mcp.jar ]; then
  curl -fsSL --retry 3 -o jadx-headless-mcp.jar https://github.com/1013503897/jadx-headless-mcp/releases/download/v0.7.1/jadx-headless-mcp-0.7.1-all.jar
  echo '6e5eacf500b64292bfb73c49797c1958f6ee44646e43e868039ae7feb573ff75  jadx-headless-mcp.jar' | sha256sum -c -
fi
install -m 0755 "$ROOT/mcp/ghidra-server/rea-mcp.sh" "$HOME/.local/bin/rea-mcp"
cd "$ROOT"
echo "== ghidra MCP (local server wrapping /opt/ghidra headless) =="
mkdir -p "$HOME/.local/share/ghidra-mcp/ghidra-scripts" "$HOME/tools/ghidra-mcp-jobs"
cp mcp/ghidra-server/server.py "$HOME/.local/share/ghidra-mcp/server.py"
cp mcp/ghidra-server/ghidra-scripts/DecompileExport.java "$HOME/.local/share/ghidra-mcp/ghidra-scripts/"
install -m 0755 mcp/ghidra-server/ghidra-mcp.sh "$HOME/.local/bin/ghidra-mcp"
echo "== GSC scanner image =="
docker pull ghcr.io/poliakarmai/gsc-scanner:v1
echo "== ScopeSentry deploy (loopback-bound, generated passwords) =="
SS=$HOME/.local/share/scopesentry
if [ ! -f "$SS/single-host-deployment.yml" ]; then
  mkdir -p "$SS"
  git -c http.version=HTTP/1.1 clone --depth 1 https://github.com/Autumn-27/ScopeSentry.git "$SS/repo" \
    && mv "$SS"/repo/* "$SS"/ 2>/dev/null; mv "$SS"/repo/.[!.]* "$SS"/ 2>/dev/null; rmdir "$SS/repo" 2>/dev/null || true
fi
if [ ! -f "$SS/.env" ]; then
  umask 077
  { echo "MONGO_INITDB_ROOT_USERNAME=admin"
    echo "MONGO_INITDB_ROOT_PASSWORD=$(openssl rand -hex 12)"
    echo "REDIS_PASSWORD=$(openssl rand -hex 12)"; } > "$SS/.env"
  chmod 600 "$SS/.env"
  sed -i 's|"27017:27017"|"127.0.0.1:27017:27017"|; s|"6379:6379"|"127.0.0.1:6379:6379"|; s|"8082:8082"|"127.0.0.1:8082:8082"|' "$SS/single-host-deployment.yml"
fi
docker compose -f "$SS/single-host-deployment.yml" up -d
echo "Done. Next: python3 setup/create-api-key.py, then merge mcp/opencode.servers.example.json (see SETUP.md)."
