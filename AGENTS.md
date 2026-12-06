# Jarvis

Martin's personal assistant system: a set of agent workflows that run on his own
machines, prefer the local model, and hand him results where he already looks.
The first piece is the **morning brief** (see `docs/morning-brief.md`).

## Principles
- **Tools do the reading and writing, skills do the judging.** Deterministic I/O
  lives in the Jarvis MCP server; rules and judgment live in `SKILL.md` files.
  Safety rules (suggest mode, no deletes, named destinations) are enforced by the
  server, not left to the prompt.
- **Cross-agent.** Skills live in `.agents/skills/` (read by pi, Codex, OpenCode).
  `.claude/skills` is a symlink to it for Claude Code. Write skills in plain
  instructions ("call the Jarvis `gather` tool"), with no agent-specific frontmatter.
  The MCP server also offers each skill as an MCP prompt.
- **Local first.** Personal mail and calendar content goes to the local model.
  Only short digests may go to a cloud model, and only when Martin opts in.
- **Nothing is destroyed.** "Delete" means archive, "spam" means move to the
  provider's junk folder. Never hard-delete. New actions start in suggest-only mode.
- **Few, coarse tools.** A 27B local model calls tools more reliably when there are
  few of them and each does a whole job.
- **Platform-independent.** Tools reach sources over web protocols (IMAP, CalDAV,
  HTTPS + OAuth) and run on macOS and Linux. Mac-only sources are optional extras.
- **Supported APIs only.** No private or reverse-engineered APIs, no scraping, and no
  storing main account passwords. If a source has no supported API off a platform,
  it is read only on that platform.
- **No manual setup.** The only manual step is installing the `jarvis` skill into
  an agent (`jarvis --skill`). Everything else goes through `jarvis setup`, driven
  by provider setup contracts. Secrets are typed by Martin into a prompt or local
  form, never into a chat or a command line.
- **Secrets** come from the OS keyring (macOS Keychain, Linux Secret Service) or `.env`
  (gitignored), never committed.

## Environment
- Local model: Qwen3.8-27B (`unsloth/Qwen3.8-27B-GGUF:UD-Q4_K_M`) served by Splash on
  the M5 Pro Mac mini, OpenAI-compatible at `http://m5minimac.local:8000/v1`
  (api key `local`, 262K context, reasoning model, text + image input).
- Agent harness for scheduled runs: pi (the provider config above is pi's), using
  Jarvis over MCP. Claude Code, Codex and Claude Desktop connect to the same server.
- Jarvis server: runs on the Mac mini (stdio locally, HTTP with a token on the
  LAN/Tailscale for other machines).
- Scheduling: launchd on the Mac mini.
- Related tools by Martin: `mpzarde/handoff` (open work notes between machines and
  agents), `mpzarde/knowhow` (LLM-maintained knowledge base), herdr + herdr-hg
  (running agents in parallel).

## Layout
- `docs/` holds the design notes, one per piece.
- Skills live in `tools/jarvis/src/jarvis/agent_skills/<name>/SKILL.md` so they ship
  with the package; `.agents/skills/<name>` links there.
- `tools/jarvis/` holds the Jarvis MCP server (Python, uv), its providers and a small
  admin CLI. See `tools/jarvis/README.md`.
  Integrations are categories (mail, calendar, todo, notes, messenger, store), each
  with configured providers. See `docs/providers.md`. Config lives in
  `~/.config/jarvis/config.toml`; `tools/jarvis/src/jarvis/config.example.toml` is the committed template.

## Working on the code
- Extending (new provider, category or tool): follow `docs/extending.md`.
- Before a change is done: `cd tools/jarvis && uv run pytest && uv run ruff check src tests`.
- Tests never need network or real accounts. Keep parsing in pure functions.
- Logic and safety rules go in `core.py`; `server.py` and `cli.py` stay thin.
- Keep `docs/` in step with the code: a new provider type gets a row in
  `docs/providers.md` and an example in `config.example.toml`.
