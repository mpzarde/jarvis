#!/bin/sh
# Start Jarvis's MCP server for the plugin (`sh serve.sh`), so a machine needs no
# install step: the first run installs uv (if missing) and Jarvis, and a later run
# upgrades Jarvis when the plugin is newer than the installed copy. An installed
# `jarvis` as new as the plugin, e.g. one from a checkout, is used as it is.
# stdout is the MCP channel: everything this script says goes to stderr.
set -u

SOURCE="${JARVIS_SOURCE:-git+https://github.com/mpzarde/jarvis}"  # JARVIS_SOURCE: e.g. a checkout
here=$(cd "$(dirname "$0")" && pwd)
want=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "$here/plugin.json" | head -n 1)

# Apps started from the Dock don't get the shell's PATH.
PATH="$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
export PATH

say() { echo "jarvis: $*" >&2; }

# older A B: true when version A is older than B.
older() { [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | head -n 1)" = "$1" ]; }

jarvis=$(command -v jarvis || true)
if [ -n "$jarvis" ]; then
    have=$("$jarvis" --version 2>/dev/null | awk '{print $2}')
    if ! older "${have:-0}" "${want:-0}"; then
        exec "$jarvis" serve
    fi
    say "upgrading Jarvis ${have:-?} to ${want}"
else
    say "installing Jarvis (first run)"
fi

if ! command -v uv >/dev/null 2>&1; then
    say "installing uv from astral.sh"
    curl -LsSf https://astral.sh/uv/install.sh | sh >&2 || { say "couldn't install uv"; exit 1; }
fi

uv tool install --force --reinstall "$SOURCE" >&2 || { say "couldn't install Jarvis"; exit 1; }
exec "$(uv tool dir --bin)/jarvis" serve
