# Setup — artex-oc on OpenCode

Everything needed to reproduce the full hunting stack on a fresh Linux host:
OpenCode agent + skills, ARTEX-CC (Docker, web UI + recording proxy), browser
and HuntProxy MCPs, rea, GSC scanner MCP, and a local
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
rea-agents 7.0.0 MCP server + checksum-verified jadx-headless-mcp 0.8.0 jar
(`rea mcp doctor` should report healthy with 274/274 tools), pulls the GSC
scanner image, and
deploys ScopeSentry (4 containers, ports bound to 127.0.0.1, generated
Mongo/Redis passwords in the deploy `.env`, 0600).

Prereqs the script assumes: docker (+compose), node/npm, uv, Java ≥ 21
(for rea).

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
`huntproxy` (replay/fuzz), `rea` (274 RE tools, rea-agents 7.0.0 — the
reverse-engineering server; native binaries use its `"ghidra"` provider;
tools with a `detail` selector return a 32 KiB summary unless you pass
`detail: "complete"`),
`gsc` (SAST Docker MCP; scans paths under `/repo` = your home, read-only),
`scopesentry` (asset/scan platform MCP).

## 4a. Per-task node numbers (local ARTEX-CC patch)

Global node ids are BIGSERIAL PKs, so intents in task #2 started at id 114+.
The local `~/artex-cc` checkout carries commit `7a72fca`: every
intent/fact/finding/goal/hint gets a per-task `seq` (1..N, allocated under a
per-task advisory lock, migration `0015_per_task_seq.sql` backfills existing
rows). The web UI badges and `graph_overview`/MCP payloads show `#seq`; the
global `id` remains the PK/FK for all tool calls. The local `~/artex-cc` checkout has three commits ahead of upstream
(`7a72fca` seq, `886e4cf` artex-oc visual rebrand, `cd8b47e` wrap-up
archive + engagement-switch persistence). Reproducible patch
series: `setup/0001-Per-task-node-seq-*.patch` +
`setup/0002-Rebrand-dashboard-to-artex-oc-*.patch` +
`setup/0003-Wrap-up-archives-the-engagement-*.patch` — apply with
`git -C ~/artex-cc am setup/000*.patch` on a fresh clone, rebuild,
restart. Full test suite passes against Postgres.

The 0003 patch makes a manual wrap-up (`request_wrapup` or the web UI)
archive the engagement (`explorations.status = archived`, activity entry,
"Archived" pill; clearing the wrap-up reopens it), and makes
`create_engagement`/`switch_engagement` switch the server, persist the
current-engagement pointer (`.artex.json`) and re-point the web UI live,
so the dashboard always shows the engagement the tools operate on — no
manual pointer edit or restart after switching.

## 4b. Blackbox web playbook library (vendored)

81 English scenario skills (SQLi, XSS, SSRF, SSTI, CMDI, XXE, traversal/LFI,
IDOR/BOLA, JWT/OAuth/SAML, business logic, race, smuggling, cache deception,
WAF bypass, ghost-bits, recon + `hunt-*` methodology/reporting, plus Java and
Django framework manuals) from **Kur1sulab/blackbox** are vendored under
`skills/` alongside the ARTEX skills and install with the normal
`cp -r skills/* ~/.config/opencode/skills/`. This machine's copy is translated
to English (quoted target data and ghost-bits/fullwidth payload bytes preserved
verbatim). Upstream carries no root license; included at operator direction.
To re-sync from upstream instead of using the vendored copy:

```sh
./setup/install-blackbox.sh        # clones upstream @ 2b5cb9c, copies the list
```

## 5. Verify

```sh
opencode mcp list                 # every server: connected
bbot --version                    # 3.x banner
playwright-cli open https://example.com && playwright-cli snapshot && playwright-cli close
nuclei -validate -duc             # templates OK at default path
# In OpenCode (Code Mode): search "rea open_binary";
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
| ScopeSentry deploy | `~/.local/share/scopesentry/` (`.env` + `api-key.env`, both 0600) |

Never commit real tokens, API keys, or `.env` files — this repo's
`.gitignore` covers them; `mcp/opencode.servers.example.json` uses
`{env:...}` placeholders only.
