#!/bin/sh
# Install the blackbox web-lane playbook skills into OpenCode.
#
# The translated web-lane subset is vendored under skills/; this script
# re-syncs the original upstream text (pinned commit) for comparison/refresh.
#
# NOTE: upstream prose is Chinese. This machine additionally has an English
# translation archived at ~/.local/share/blackbox-oc/ (see SETUP.md); a fresh
# clone here installs upstream text as-is.
set -eu
UPSTREAM=${UPSTREAM:-$HOME/tools/blackbox-upstream}
REF=${REF:-2b5cb9c}
DEST=${DEST:-$HOME/.config/opencode/skills}
LIST=$(dirname "$0")/blackbox-web-skills.txt

[ -f "$LIST" ] || { echo "missing $LIST"; exit 1; }

if [ ! -d "$UPSTREAM/.git" ]; then
  mkdir -p "$(dirname "$UPSTREAM")"
  git clone https://github.com/Kur1sulab/blackbox.git "$UPSTREAM"
fi
git -C "$UPSTREAM" fetch --depth 1 origin "$REF" 2>/dev/null || true
git -C "$UPSTREAM" checkout -q "$REF" 2>/dev/null || echo "WARN: could not pin $REF, using current HEAD"

mkdir -p "$DEST"
n=0
while IFS= read -r name; do
  case "$name" in ''|'#'*) continue;; esac
  src="$UPSTREAM/$name"
  if [ ! -d "$src" ]; then echo "WARN: missing upstream skill $name"; continue; fi
  if [ -e "$DEST/$name" ]; then echo "skip existing $name"; continue; fi
  cp -r "$src" "$DEST/$name"; n=$((n+1))
done < "$LIST"
echo "installed $n blackbox skills into $DEST"
echo "NOTE: upstream has no root license; see NOTICE.md."
