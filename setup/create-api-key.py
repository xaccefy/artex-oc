#!/usr/bin/env python3
"""Create a ScopeSentry MCP API key and save it (0600).

Reads the initial password from the running container
(docker exec scope-sentry cat /opt/ScopeSentry/PASSWORD), logs in at
http://127.0.0.1:8082, creates a key, and writes
~/.local/share/scopesentry/api-key.env. Prints only a masked prefix.
"""

import json, pathlib, subprocess, sys, urllib.request

BASE = "http://127.0.0.1:8082"
NAME = sys.argv[1] if len(sys.argv) > 1 else "opencode-artex-oc"


def call(path, payload, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(
        BASE + path, data=json.dumps(payload).encode(), headers=headers
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


pw = subprocess.run(
    ["docker", "exec", "scope-sentry", "cat", "/opt/ScopeSentry/PASSWORD"],
    capture_output=True,
    text=True,
).stdout.strip()
status, resp = call("/api/user/login", {"username": "ScopeSentry", "password": pw})
token = (resp.get("data") or {}).get("access_token", "")
if not token:
    sys.exit(f"login failed: HTTP {status}")
status, resp = call("/api/apikey/create", {"name": NAME}, token)
key = (resp.get("data") or {}).get("key") or ""
if not key:
    sys.exit(f"key creation failed: HTTP {status} {resp}")
out = pathlib.Path.home() / ".local/share/scopesentry/api-key.env"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(f"SCOPESENTRY_API_KEY={key}\n")
out.chmod(0o600)
print(f"saved {key[:5]}... (len {len(key)}) -> {out}")
