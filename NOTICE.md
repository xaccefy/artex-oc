# Attribution

- The 14 scenario skills under `skills/` (api-recon, api-security, bbot-recon,
  codeaudit, edr-bypass-re, finding-evidence, ghidra, gsc-sast, nuclei-scan,
  patch-diff, playwright-cli, rea, scopesentry, third-party-code-review) are
  extracted from **BaaRai/ARTEX** (https://github.com/BaaRai/ARTEX), licensed
  AGPL-3.0 — see `LICENSE`. They carry small OpenCode adaptations (banner
  notes mapping upstream-platform tools/paths onto the OpenCode stack);
  wording otherwise upstream.
- `skills/artex-oc/` and `agents/artex-oc.md` are original to this repo.
- Ghidra MCP wrapper (`mcp/ghidra-server/`) is original code written for this
  repo, wrapping the host Ghidra headless analyzer.
- External services referenced (not vendored): ARTEX-CC, rea-agents (npm),
  GSC scanner image `ghcr.io/poliakarmai/gsc-scanner:v1`, ScopeSentry
  (`Autumn-27/ScopeSentry`), Playwright, bbot. Their licenses apply to
  themselves.
