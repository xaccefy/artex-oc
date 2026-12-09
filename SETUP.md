# Setup — artex-oc on OpenCode

Everything needed to reproduce the full hunting stack on a fresh Linux host:
OpenCode agent + skills, ARTEX-CC (Docker, web UI + recording proxy), browser
and HuntProxy MCPs, rea, a local Ghidra MCP, GSC scanner MCP, and a local
ScopeSentry instance with its MCP.

## 1. Agent + skills

```sh
mkdir -p ~/.config/opencode/agents ~/.config/opencode/skills
cp agents/*.md ~/.config/opencode/agents/   # artex-oc (main+planner) + artex-planner/worker/retester
cp -r skills/* ~/.config/opencode/skills/   # artex-oc + 14 extracted ARTEX skills
```

`artex-oc` is the orchestrator (upstream main+planner merged): it steers via
hints/goals/constraints, generates intents, and dispatches one intent per
`artex-worker` subagent run and one finding per `artex-retester` run. Pick it
with `@artex-oc`, or spawn `@artex-worker` / `@artex-retester` directly for a
single-intent execution or a fix re-verification.

OpenCode discovers both live. Pick the `artex-oc` agent for a dedicated
hunting session, launch it as a subagent, or load skills with `@artex-oc`,
`@api-recon`, `@nuclei-scan`, …

## 2. ARTEX stack (Docker)

```sh
git clone https://github.com/SREsAreHumanToo/ARTEX-CC.git ~/artex-cc
cd ~/artex-cc
cp ~/artex-oc/docker-compose.override.yml.example docker-compose.override.yml
mkdir -p ~/.local/share/artex-cc/plugins   # host plugin dir (mounted ro)
# upstream example probe plugin (optional but recommended):
cp examples/plugins/httpprobe.py ~/.local/share/artex-cc/plugins/httpprobe
chmod +x ~/.local/share/artex-cc/plugins/httpprobe
# credential encryption key for stored test-account passwords (0600):
openssl rand -hex 32 | sed 's/^/ARTEX_CREDENTIAL_KEY=/' > .env && chmod 600 .env
# keep a backup of that key somewhere safe; losing it makes stored
# credentials undecryptable.
docker compose up -d --build
docker compose exec artex artex-cc web-info --data /app/data   # web UI URL + setup token
```

Web UI on `http://localhost:9400` (loopback only), recording proxy `:8788`.
The override mounts the plugin dir, enables credential masking, and mounts
host nuclei templates at `/opt/nuclei-templates` (clone
`projectdiscovery/nuclei-templates` to `~/tools/nuclei-templates` first, or
nuclei inside the container has no templates).

## 3. Host tools + MCP backends

```sh
./setup/install-tools.sh
python3 ./setup/create-api-key.py   # writes ~/.local/share/scopesentry/api-key.env (0600)
```

This installs: bbot (`uv tool`, Python 3.12), `@playwright/cli` + Chromium,
nuclei template symlink (`~/nuclei-templates` → `~/tools/nuclei-templates`),
rea-agents MCP server + verified jadx jar, the local Ghidra MCP server
(wrapping `/opt/ghidra` headless — adjust path in `server.py` if your Ghidra
lives elsewhere; jobs go to `~/tools/ghidra-mcp-jobs` because Ghidra rejects
dot-leading path elements like `.local`), pulls the GSC scanner image, and
deploys ScopeSentry (4 containers, ports bound to 127.0.0.1, generated
Mongo/Redis passwords in the deploy `.env`, 0600).

Prereqs the script assumes: docker (+compose), node/npm, uv, Java ≥ 21
(for rea/Ghidra), and a Ghidra install at `/opt/ghidra` for the ghidra MCP.

## 4. MCP servers in OpenCode

Merge the `mcp.servers` object from `mcp/opencode.servers.example.json`
into `~/.config/opencode/opencode.json` (do not overwrite the whole file —
preserve existing settings). Replace `/home/you` with your home directory.
Export the secrets into the environment OpenCode launches with:

```sh
# ARTEX-CC bearer: docker compose exec artex cat /app/data/mcp-config.json
export ARTEX_MCP_TOKEN=<token-from-mcp-config.json>
# ScopeSentry key (created in step 3):
export SCOPESENTRY_API_KEY=$(sed -n 's/^SCOPESENTRY_API_KEY=//p' ~/.local/share/scopesentry/api-key.env)
```

Servers: `browse` (real operator browser), `artex` (ARTEX-CC HTTP MCP),
`huntproxy` (replay/fuzz), `rea` (229 RE tools), `ghidra` (7 local tools),
`gsc` (SAST Docker MCP; scans paths under `/repo` = your home, read-only),
`scopesentry` (asset/scan platform MCP).

## 5. Verify

```sh
opencode mcp list                 # every server: connected
bbot --version                    # 3.x banner
playwright-cli open https://example.com && playwright-cli snapshot && playwright-cli close
nuclei -validate -duc             # templates OK at default path
# In OpenCode (Code Mode): search "ghidra_status" and call it;
# search "scopesentry list_projects"; search "gsc doctor".
```

**Auto-start on every boot (both stacks):**

```sh
mkdir -p ~/.config/systemd/user
cp setup/systemd/artex-oc-stack.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now artex-oc-stack.service
loginctl show-user "$USER" -p Linger   # must say Linger=yes (user manager at boot, pre-login)
```

Without this, a host with `docker.service` disabled (socket-activated only)
boots with dockerd — and therefore every `restart: always/unless-stopped`
container — never starting until someone runs a docker command. The unit runs
`docker compose up -d` for ARTEX-CC and ScopeSentry at every boot; idempotent
and safe to `systemctl --user restart artex-oc-stack.service` by hand.

Boot MCP race fix (ScopeSentry `ECONNRESET` latched-failed): OpenCode retries
a failed remote MCP connect only briefly, but ScopeSentry needs ~30s to be
ready after boot, so at boot the client can latch `scopesentry failed` even
with the server healthy seconds later. Install the delayed healer:

```sh
install -m 0755 setup/artex-mcp-boot-fix.sh ~/.local/bin/artex-mcp-boot-fix.sh
cp setup/systemd/artex-oc-mcpfix.service setup/systemd/artex-oc-mcpfix.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now artex-oc-mcpfix.timer
```

90s after boot it waits for `http://127.0.0.1:8082/`, and restarts the
OpenCode background service **only if** `opencode mcp list` shows scopesentry
failed (no-op on clean boots). Manual equivalent now: `opencode service restart`.

First ScopeSentry login: user `ScopeSentry`, initial password printed by
`docker logs scope-sentry` (also in the container's `PASSWORD` file) —
change it in the web UI at http://127.0.0.1:8082.

## Layout installed by this setup

| Piece | Location |
|---|---|
| Agent / skills | `~/.config/opencode/agents/`, `~/.config/opencode/skills/` |
| OpenCode MCP config | `~/.config/opencode/opencode.json` (backup before editing) |
| ARTEX-CC checkout + override | `~/artex-cc/` |
| ARTEX credential key | `~/artex-cc/.env` (0600) — back it up! |
| rea MCP | `~/.local/share/rea-mcp/`, wrapper `~/.local/bin/rea-mcp` |
| Ghidra MCP | `~/.local/share/ghidra-mcp/`, wrapper `~/.local/bin/ghidra-mcp`, jobs `~/tools/ghidra-mcp-jobs/` |
| ScopeSentry deploy | `~/.local/share/scopesentry/` (`.env` + `api-key.env`, both 0600) |

Never commit real tokens, API keys, or `.env` files — this repo's
`.gitignore` covers them; `mcp/opencode.servers.example.json` uses
`{env:...}` placeholders only.
