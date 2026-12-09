# artex-oc

OpenCode-native authorized hunting setup: a custom `artex-oc` agent + skill,
the 14 original ARTEX scenario skills extracted and adapted, and the full
MCP/tooling stack they rely on (ARTEX-CC, HuntProxy, real-browser auth via
the browse MCP, rea, a local Ghidra MCP, GSC, ScopeSentry). No external
client CLIs are involved — the OpenCode `artex-oc` agent drives engagements
through MCP, authenticates in the operator's real browser, transplants
tokens/cookies into HuntProxy sessions, hunts (replay/fuzz) as those
identities, and records findings, coverage and evidence back in ARTEX.

**Full reproduction walkthrough: [SETUP.md](SETUP.md)** — run
`setup/install-tools.sh`, create the ScopeSentry API key with
`setup/create-api-key.py`, and merge `mcp/opencode.servers.example.json`
into your OpenCode config.

## Contents

- `agents/` — the custom agents extracted from upstream ARTEX's default roles
  (`agent/mainagent.go`, `planner.go`, `worker.go`, `retester.go`), adapted to
  OpenCode + ARTEX-CC tool names: `artex-oc` (main+planner orchestrator,
  `mode: all` — human interface, steering via hints/goals/constraints, sole
  intent generator, dispatches workers), `artex-planner` (event-driven
  planning pass), `artex-worker` (executes exactly one intent, writes back
  assets/facts/findings), `artex-retester` (one-finding fix verification:
  reproduced/fixed/inconclusive)
- `setup/systemd/artex-oc-stack.service` — user systemd unit (linger-enabled)
  that starts the ARTEX-CC + ScopeSentry Docker stacks on every boot: copy to
  `~/.config/systemd/user/`, `systemctl --user daemon-reload && systemctl --user enable --now artex-oc-stack.service`
  (needed when `docker.service` is disabled/socket-activated — containers'
  own restart policies only take effect once dockerd starts)
- `skills/artex-oc/` — core workflow skill: browser auth → HuntProxy
  transplant → ARTEX graph/findings (load with `@artex-oc`)
- `skills/` — 14 scenario skills extracted from BaaRai/ARTEX (AGPL-3.0, see
  `LICENSE`/`NOTICE.md`), OpenCode-adapted: `api-recon`, `api-security`,
  `bbot-recon`, `codeaudit`, `edr-bypass-re`, `finding-evidence`, `ghidra`,
  `gsc-sast`, `nuclei-scan`, `patch-diff`, `playwright-cli`, `rea`,
  `scopesentry`, `third-party-code-review`
- `mcp/ghidra-server/` — local Ghidra MCP server (wraps `/opt/ghidra`
  headless; tools: status/analyze/job/functions/decompile/strings/
  attack_surface) + rea/ghidra launcher wrappers
- `mcp/opencode.servers.example.json` — OpenCode MCP server definitions
  (browse, artex, huntproxy, rea, ghidra, gsc, scopesentry) with secrets as
  `{env:...}` placeholders
- `setup/` — `install-tools.sh` (bbot, Playwright, nuclei templates, rea,
  GSC image, ScopeSentry deploy) and `create-api-key.py` (ScopeSentry MCP
  key creation, saved 0600)
- `docker-compose.override.yml.example` — ARTEX-CC Docker override: plugin
  mount, credential masking, nuclei templates mount

## Install (short version)

```sh
mkdir -p ~/.config/opencode/agents ~/.config/opencode/skills
cp agents/*.md ~/.config/opencode/agents/
cp -r skills/* ~/.config/opencode/skills/
./setup/install-tools.sh
python3 ./setup/create-api-key.py
# merge mcp/opencode.servers.example.json into ~/.config/opencode/opencode.json
# (see SETUP.md for ARTEX-CC stack + env vars)
```

## MCP servers

| Server | Transport | Purpose |
|---|---|---|
| `browse` | local | Operator's real browser: login handoff, eval, network capture |
| `artex` | remote HTTP | ARTEX-CC engagement graph/findings/traffic (71 tools + plugins) |
| `huntproxy` | local | Captured exchanges, cookie/session transplant, replay/fuzz |
| `rea` | local | Binary/package reverse engineering (229 tools) |
| `ghidra` | local | Ghidra headless decompile/strings/attack-surface (7 tools) |
| `gsc` | local (Docker) | SAST/SCA/secrets scanner MCP (10 tools) |
| `scopesentry` | remote HTTP | Asset/scan platform MCP (17 tools) |

## Workflow in one line

Scope/orient in ARTEX (`graph_overview`, `add_task_scope`, `check_scope`) →
operator logs in via real-browser handoff → extract storage tokens + network
headers → transplant into HuntProxy cookies/sessions → hunt as those
identities (scenario skills as needed) → record facts/findings/coverage/
evidence in ARTEX → report.

Authorized targets and operator-owned test accounts only. Never commit real
tokens, API keys, or `.env` files.
