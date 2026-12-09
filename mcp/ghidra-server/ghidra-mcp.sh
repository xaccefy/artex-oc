#!/bin/sh
set -eu
export JAVA_HOME="${JAVA_HOME:-/usr/lib/jvm/default}"
exec python3 "$HOME/.local/share/ghidra-mcp/server.py" "$@"
