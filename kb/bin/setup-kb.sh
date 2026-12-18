#!/usr/bin/env bash
# setup-kb.sh — set up a knowledge base vault under ~/Documents/knowhow (Karpathy LLM-wiki pattern).
#
#   setup-kb.sh <name>    new vault ~/Documents/knowhow/<name>, or add missing files to an existing one
#
# The folder name is the domain (personal, acme, family...).
# Vaults reach other devices by Obsidian Sync. Run this once on each new machine
# after Sync has brought a vault in: it puts back the router (a symlink) and the
# pointer in ~/.claude/CLAUDE.md. The kb skills come from the Jarvis plugin.
# If the whole kb folder is one synced vault, Sync brings the router as a plain
# copy (it doesn't keep symlinks); a current copy is fine as it is.
# KB_USER: the name the agent uses for you (default: first word of git user.name, else asked).
# KB_ROOT: the kb folder (default: ~/Documents/knowhow). Refused if iCloud syncs it.
# Safe to re-run: never overwrites existing files.
set -euo pipefail

usage() { sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

NAME=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help) usage ;;
    -*) echo "unknown option: $1" >&2; usage 1 ;;
    *) [[ -z "$NAME" ]] || { echo "one vault name only" >&2; usage 1; }; NAME="$1"; shift ;;
  esac
done
[[ -n "$NAME" ]] || usage 1
[[ "$NAME" =~ ^[a-z0-9][a-z0-9-]*$ ]] || { echo "vault name must be lowercase kebab-case: $NAME" >&2; exit 1; }

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TPL="$REPO/templates"
KB_ROOT="${KB_ROOT:-$HOME/Documents/knowhow}"
VAULT="$KB_ROOT/$NAME"

say()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m  %s\n' "$*"; }

# --- prerequisites -----------------------------------------------------------
# Required: abort if missing. Recommended: warn and suggest installing.
if command -v brew >/dev/null; then PKG="brew install"
elif command -v apt-get >/dev/null; then PKG="sudo apt-get install"
else PKG="install"; fi
pkg() { # pkg <brew-name> <apt-name>
  [[ "$PKG" == "sudo apt-get install" ]] && echo "$2" || echo "$1"; }

MISSING=() RECOMMEND=()
command -v perl      >/dev/null || MISSING+=("perl       $PKG perl")
command -v pandoc    >/dev/null || RECOMMEND+=("pandoc     converts .docx, .epub, .html for ingest: $PKG pandoc")
command -v pdftotext >/dev/null || RECOMMEND+=("pdftotext  reads large or scanned PDFs: $PKG $(pkg poppler poppler-utils)")

# Claude: not needed to set up, but needed to use the kb (CLI or desktop app)
HAS_CLI="" HAS_APP=""
command -v claude >/dev/null && HAS_CLI=1
[[ -d /Applications/Claude.app || -d "$HOME/Applications/Claude.app" ]] && HAS_APP=1
if [[ -z "$HAS_CLI$HAS_APP" ]]; then
  warn "Claude not found: not needed for setup, but needed to use the kb"
  printf '      %s\n' "install Claude Code (https://claude.com/claude-code) or the Claude desktop app"
fi
if [[ ${#RECOMMEND[@]} -gt 0 ]]; then
  warn "recommended, not installed:"; printf '      %s\n' "${RECOMMEND[@]}"
fi
if [[ ${#MISSING[@]} -gt 0 ]]; then
  warn "required, missing (nothing was changed):"; printf '      %s\n' "${MISSING[@]}"; exit 1
fi

GIT_NAME="$(git config user.name 2>/dev/null || true)"
KB_USER="${KB_USER:-${GIT_NAME%% *}}"
if [[ -z "$KB_USER" && -t 0 ]]; then read -rp "Your first name (the agent uses it in vault rules): " KB_USER; fi
[[ -n "$KB_USER" ]] || { echo "set KB_USER" >&2; exit 1; }
DOMAIN="$(tr '[:lower:]' '[:upper:]' <<< "${NAME:0:1}")${NAME:1}"
TITLE="$DOMAIN knowledge base" OWNER="$KB_USER's $DOMAIN knowledge base"
TODAY="$(date +%Y-%m-%d)"
KNOWHOW="$REPO"
export NAME KB_USER KB_ROOT DOMAIN TITLE OWNER VAULT TODAY KNOWHOW

# fill: replace {{VAR}} with $VAR from the environment
fill() { perl -pe 's/\{\{(\w+)\}\}/exists $ENV{$1} ? $ENV{$1} : "{{$1}}"/ge' "$1"; }

# render <template> <dest>  (skips if dest exists)
render() {
  if [[ -e "$2" ]]; then return; fi
  mkdir -p "$(dirname "$2")"
  fill "$1" > "$2"
  say "created: ${2#$HOME/}"
}

# iCloud fights Obsidian Sync over the same files: refuse a synced kb folder.
icloud_on() { # icloud_on Desktop|Documents: is macOS "Desktop & Documents" sync on?
  [[ "$(defaults read com.apple.finder "FXICloudDrive$1" 2>/dev/null)" == 1 ]]; }
case "$KB_ROOT" in
  "$HOME/Library/Mobile Documents"*|"$HOME/Library/CloudStorage"*)
    warn "$KB_ROOT is in a cloud-synced folder; pick another KB_ROOT"; exit 1 ;;
  "$HOME/Documents"|"$HOME/Documents/"*|"$HOME/Desktop"|"$HOME/Desktop/"*)
    top="${KB_ROOT#$HOME/}"; top="${top%%/*}"
    if icloud_on "$top"; then
      warn "iCloud syncs ~/$top on this Mac; turn that off or set KB_ROOT elsewhere"; exit 1
    fi ;;
esac

# --- kb root -----------------------------------------------------------------
mkdir -p "$KB_ROOT/inbox"
ROOT_MD="$KB_ROOT/CLAUDE.md"
if [[ -L "$ROOT_MD" ]] && [[ "$(readlink "$ROOT_MD")" == */templates/root/CLAUDE.md ]]; then
  # Our router link. Re-point it only if it's broken (the tooling it named moved away).
  if [[ ! -e "$ROOT_MD" ]]; then
    ln -sfn "$TPL/root/CLAUDE.md" "$ROOT_MD"
    say "re-linked: ${ROOT_MD#$HOME/} -> ${TPL#$HOME/}/root/CLAUDE.md"
  fi
elif [[ ! -L "$ROOT_MD" && -f "$ROOT_MD" ]] && cmp -s "$ROOT_MD" "$TPL/root/CLAUDE.md"; then
  : # a current copy of the router, as Obsidian Sync brings it
elif [[ ! -L "$ROOT_MD" && -f "$ROOT_MD" ]]; then
  warn "${ROOT_MD#$HOME/} is a copy of an older kb router; left as is"
  printf '      %s\n' "jarvis setup doctor --fix updates it (after a backup)"
elif [[ -L "$ROOT_MD" || -e "$ROOT_MD" ]]; then
  warn "${ROOT_MD#$HOME/} exists and isn't a link to the kb router; left as is"
else
  ln -s "$TPL/root/CLAUDE.md" "$ROOT_MD"
  say "linked: ${ROOT_MD#$HOME/} -> ${TPL#$HOME/}/root/CLAUDE.md"
fi

# --- vault -------------------------------------------------------------------
if [[ -d "$VAULT/.git" ]]; then
  warn "$NAME has a .git folder from knowhow's old git mode. Vaults now use Obsidian Sync only;"
  printf '      %s\n' "the agent no longer commits. Remove .git yourself once Sync carries the vault."
fi
mkdir -p "$VAULT/raw"
# templates/vault/** -> vault, with "dot-" path parts becoming "."
# On an existing vault this only adds missing files (e.g. new templates).
while IFS= read -r -d '' src; do
  rel="${src#$TPL/vault/}"
  dest="$VAULT/$(perl -pe 's{(^|/)dot-}{$1.}g' <<< "$rel")"
  render "$src" "$dest"
done < <(find "$TPL/vault" -type f -print0)

for s in ingest ask lint import; do
  if [[ -f "$VAULT/.claude/skills/$s/SKILL.md" ]]; then
    warn "$NAME/.claude/skills/ holds old copies of the kb skills; the Jarvis plugin has them now"
    printf '      %s\n' "(kb-ingest, kb-ask, ...). Remove that folder yourself once the plugin is installed."
    break
  fi
done

# --- global CLAUDE.md pointer ------------------------------------------------
GLOBAL="$HOME/.claude/CLAUDE.md"
MARKER="<!-- kb-pointer:root -->"
mkdir -p "$HOME/.claude"
if grep -qF "$MARKER" "$GLOBAL" 2>/dev/null; then
  # The pointer names the kb folder; if the kb moved, point it at the new one.
  OLD_ROOT="$(perl -ne 'if (/^My knowledge base is at (.+?): /) { print $1; exit }' "$GLOBAL")"
  # -ef: the same folder, whatever the case (~/Documents/knowhow is .../KnowHow on a Mac).
  if [[ -n "$OLD_ROOT" && "$OLD_ROOT" != "$KB_ROOT" && ! "$OLD_ROOT" -ef "$KB_ROOT" ]]; then
    BACKUP="$GLOBAL.bak-$(date +%Y%m%d%H%M%S)"
    cp "$GLOBAL" "$BACKUP"
    # Only inside the pointer block: from the marker to the next blank line.
    OLD_ROOT="$OLD_ROOT" perl -pi -e '
      $in = 1 if index($_, "<!-- kb-pointer:root -->") == 0;
      s/\Q$ENV{OLD_ROOT}\E/$ENV{KB_ROOT}/g if $in;
      $in = 0 if $in && /^\s*$/ && $. > 1 && !/kb-pointer/;
    ' "$GLOBAL"
    say "kb pointer in ~/.claude/CLAUDE.md: $OLD_ROOT -> $KB_ROOT (backup: ${BACKUP#$HOME/})"
  fi
else
  { printf '\n%s\n' "$MARKER"; fill "$TPL/global.md"; } >> "$GLOBAL"
  say "added kb pointer to ~/.claude/CLAUDE.md"
fi
if grep -qE '<!-- kb-pointer(:[a-z0-9-]+)? -->' "$GLOBAL" 2>/dev/null && grep -vF "$MARKER" "$GLOBAL" | grep -qE '<!-- kb-pointer'; then
  warn "~/.claude/CLAUDE.md has older per-vault kb pointers; remove those blocks"
fi

printf '\nDone. Next:\n'
if [[ -n "$HAS_CLI" || -z "$HAS_APP" ]]; then
  echo "  1. Drop files in $KB_ROOT/inbox/, then: cd \"$KB_ROOT\" && claude, \"ingest the inbox\""
else
  echo "  1. Drop files in $KB_ROOT/inbox/, then open $KB_ROOT in the Claude app (Code), \"ingest the inbox\""
fi
if [[ -d "$KB_ROOT/.obsidian" ]]; then
  # The kb folder is itself the Obsidian vault; this vault is a folder in it.
  echo "  2. Obsidian (vault $KB_ROOT): Templates folder $NAME/templates; Daily notes folder"
  echo "     $NAME/journal, format YYYY-MM-DD, template $NAME/templates/journal"
else
  echo "  2. Obsidian → Open folder as vault → $VAULT, and add it to Obsidian Sync for your other devices"
  echo "     (Templates folder: templates; Daily notes folder: journal, template templates/journal)"
fi
echo "  3. The kb skills come with the Jarvis plugin; in Claude Code: /plugin install jarvis@jarvis"
