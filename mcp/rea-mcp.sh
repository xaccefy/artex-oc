#!/bin/sh
set -eu
mkdir -p "$HOME/.cache/rea-tmp" "$HOME/.cache/rea-cache"
export REA_JADX_MCP_JAR="$HOME/.local/share/rea-mcp/jadx-headless-mcp.jar"
export REA_JADX_HEAP_MIB="${REA_JADX_HEAP_MIB:-2048}"
export REA_JADX_ACTIVE_PROCESSOR_COUNT="${REA_JADX_ACTIVE_PROCESSOR_COUNT:-2}"
export TMPDIR="$HOME/.cache/rea-tmp"
export XDG_CACHE_HOME="$HOME/.cache/rea-cache"
export JAVA_HOME="${JAVA_HOME:-/usr/lib/jvm/default}"
exec "$HOME/.local/share/rea-mcp/node_modules/.bin/rea" mcp "$@"
