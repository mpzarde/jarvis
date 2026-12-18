#!/usr/bin/env bash
# kb-import.sh — copy folders from an existing notes vault (e.g. Obsidian) into a kb vault's raw/.
#
#   kb-import.sh scan <src>                        list what can be imported
#   kb-import.sh copy <src> <vault> <folder>...    copy folders into <vault>/raw/<src-name>/
#
# <folder> is a top-level folder of <src>, or "." for the files at the top of <src>
# (not its subfolders), which go to raw/<src-name>/_root/.
# Non-destructive: never changes <src>, never overwrites a file already in the vault.
# Skips dot-files and dot-folders (.obsidian, .trash, .git). Refuses anything inside the kb.
# KB_ROOT: the kb folder (default: ~/Documents/knowhow).
set -euo pipefail

usage() { sed -n '2,11p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }
die()   { echo "$*" >&2; exit 1; }

# The real path of a folder, in its on-disk case: bash's own pwd keeps the case it
# was given (~/Documents/knowhow), the external one doesn't (~/Documents/KnowHow).
realdir() { (cd "$1" && env pwd -P); }

KB_ROOT="${KB_ROOT:-$HOME/Documents/knowhow}"
[[ -d "$KB_ROOT" ]] && KB_ROOT="$(realdir "$KB_ROOT")"

# resolve <src>, refuse the kb or anything inside it
src_dir() {
  [[ -d "$1" ]] || die "not a folder: $1"
  local s; s="$(realdir "$1")"
  case "$s/" in "$KB_ROOT/"*) die "$s is inside the kb ($KB_ROOT); nothing to import" ;; esac
  echo "$s"
}

# list files to copy for one entry, NUL-separated, relative to the entry's folder
entry_files() { # entry_files <src> <folder|.>
  if [[ "$2" == . ]]; then
    (cd "$1" && find . -mindepth 1 -maxdepth 1 -type f ! -name '.*' -print0)
  else
    (cd "$1/$2" && find . -mindepth 1 \( -name '.*' -prune \) -o -type f -print0)
  fi
}

cmd="${1:-}"; [[ $# -gt 0 ]] && shift
case "$cmd" in
  scan)
    [[ $# -eq 1 ]] || usage 1
    SRC="$(src_dir "$1")"; NAME="$(basename "$SRC")"
    echo "Source: $SRC"
    printf '%-32s %6s %6s %6s %6s %9s  %-10s  %s\n' FOLDER NOTES DOCS MEDIA OTHER SIZE NEWEST IMPORTED
    entries=(.)
    while IFS= read -r -d '' d; do entries+=("${d#./}"); done \
      < <(cd "$SRC" && find . -mindepth 1 -maxdepth 1 -type d ! -name '.*' -print0 | sort -z)
    for e in "${entries[@]}"; do
      if [[ "$e" != . && "$KB_ROOT/" == "$SRC/$e/"* ]]; then
        printf '%-32s (contains the kb, skipped)\n' "$e/"; continue
      fi
      label="$e/"; [[ "$e" == . ]] && label="(root, top-level files only)"
      dest="_root"; [[ "$e" == . ]] || dest="$e"
      imported="$(cd "$KB_ROOT" 2>/dev/null && for v in */; do
        [[ -d "$v/raw/$NAME/$dest" ]] && printf '%s ' "${v%/}"; done || true)"
      entry_files "$SRC" "$e" | (cd "$SRC/$e" && perl -0ne '
        BEGIN { %k = map { $_ => "docs" } qw(pdf doc docx odt rtf epub html htm txt csv xlsx xls pptx key pages numbers);
                $k{$_} = "media" for qw(png jpg jpeg gif svg webp heic tif tiff bmp mp3 m4a wav mp4 mov webm);
                $k{$_} = "notes" for qw(md markdown canvas); }
        chomp; my @s = stat $_ or next; $sz += $s[7]; $new = $s[9] if $s[9] > $new;
        my ($x) = /\.([^.\/]+)$/; $c{ $k{lc($x // "")} // "other" }++;
        END { my @u = qw(B K M G T); my $i = 0; $sz += 0; while ($sz >= 1024 && $i < 4) { $sz /= 1024; $i++ }
              my @t = localtime($new || 0);
              printf "%6d %6d %6d %6d %8.*f%s  %-10s\n", $c{notes}, $c{docs}, $c{media}, $c{other},
                ($i ? 1 : 0), $sz, $u[$i], $new ? sprintf("%04d-%02d-%02d", $t[5]+1900, $t[4]+1, $t[3]) : "-"; }' \
        | { read -r line; printf '%-32s %s  %s\n' "$label" "$line" "${imported:--}"; })
    done
    ;;
  copy)
    [[ $# -ge 3 ]] || usage 1
    SRC="$(src_dir "$1")"; VAULT_NAME="$2"; shift 2
    VAULT="$KB_ROOT/$VAULT_NAME"
    [[ -f "$VAULT/CLAUDE.md" ]] || die "no kb vault at $VAULT (create it with setup-kb.sh $VAULT_NAME)"
    NAME="$(basename "$SRC")"
    for e in "$@"; do
      e="${e%/}"
      [[ "$e" == . || ( "$e" != */* && "$e" != .* && -d "$SRC/$e" ) ]] \
        || die "not a top-level folder of $SRC: $e"
      [[ "$e" == . || "$KB_ROOT/" != "$SRC/$e/"* ]] || die "$e contains the kb; skipped"
      dest="$VAULT/raw/$NAME/_root"; [[ "$e" == . ]] || dest="$VAULT/raw/$NAME/$e"
      copied=0 skipped=0
      while IFS= read -r -d '' f; do
        f="${f#./}"; out="$dest/$f"
        if [[ -e "$out" ]]; then skipped=$((skipped + 1)); continue; fi
        mkdir -p "$(dirname "$out")"
        cp -p "$SRC/$e/$f" "$out"; copied=$((copied + 1))
      done < <(entry_files "$SRC" "$e")
      label="$e"; [[ "$e" == . ]] && label="(root)"
      echo "$label -> ${dest#$VAULT/}: $copied copied, $skipped already there"
    done
    ;;
  -h|--help|"") usage ;;
  *) echo "unknown command: $cmd" >&2; usage 1 ;;
esac
