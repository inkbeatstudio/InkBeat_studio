#!/bin/bash
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VER="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$REPO/app/engine/project.py" | head -n 1)"
OUT="${OUT:-$REPO/dist}"
ITEMS=(app run.py requirements.txt update.json fl_scripts THIRD_PARTY_NOTICES.txt LICENSE.txt PRIVACY.txt)

payload() {
  local dst="$1"
  mkdir -p "$dst"
  for it in "${ITEMS[@]}"; do
    [ -e "$REPO/$it" ] && cp -R "$REPO/$it" "$dst/"
  done
  find "$dst" -name "__pycache__" -type d -prune -exec rm -rf {} +
  find "$dst" -name "*.pyc" -delete
  "$(command -v python3 || command -v python)" -c "import sys; sys.path.insert(0, sys.argv[1]); from app.engine import integrity; from pathlib import Path; integrity.write(Path(sys.argv[2]), sys.argv[3])" "$REPO" "$dst" "$VER" || true
}
