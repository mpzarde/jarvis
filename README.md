# Jarvis

Personal agent workflows that run on my own machines, prefer my local model
(Qwen3.8-27B on Splash), and deliver results where I already look.

## Pieces
| Piece | Status | Design |
|---|---|---|
| Jarvis MCP server | step 1 built: core, `imap`, `folder`, `command`, agent-driven setup | [tools/jarvis](tools/jarvis/README.md), [docs/providers.md](docs/providers.md) |
| Morning brief | skill drafted | [docs/morning-brief.md](docs/morning-brief.md) |

## Getting started
Give an agent the setup skill and ask it to set up Jarvis:
```sh
uvx --from "git+ssh://git@github.com/mpzarde/jarvis.git#subdirectory=tools/jarvis" jarvis --skill
```
See [tools/jarvis/README.md](tools/jarvis/README.md).

## Layout
```
AGENTS.md              instructions for every agent (CLAUDE.md just imports it)
docs/<piece>.md        design notes, one per piece
.agents/skills/<name>/ skills; links into tools/jarvis/src/jarvis/agent_skills/
tools/jarvis/          the Jarvis MCP server: tools that do the I/O
docs/extending.md      how to add providers, categories, tools
```

## Principles
Tools read and write, skills judge. Local model first. Nothing is ever
hard-deleted, and new actions start in suggest-only mode. Secrets live in the OS
keyring (Keychain on macOS, Secret Service on Linux) or a gitignored `.env`. See [AGENTS.md](AGENTS.md).
