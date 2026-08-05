#!/usr/bin/env bash
# Ravin M3 — one-time repository setup (macOS / Linux)
set -euo pipefail
cd "$(dirname "$0")"

command -v git >/dev/null || { echo "git is not installed."; exit 1; }
[ -d .git ] && { echo "Already a git repository — nothing to do."; exit 0; }

git init -b main >/dev/null
git add -A
git commit -q -F - <<'MSG'
Initial commit — harness, PDM32 config and schematic builder

M150 pinout transcribed from RMod harness REV 01 (18 Jan 2026).
PDM32 outputs, ratings and trigger logic decoded from M3 PDM32 .zconf2.
Two confirmed faults recorded in README: inverted MoTeC feed on PDM
Grey 24/25, and the headlights output stuck at constant zero.
M150 calibration not yet documented — ecu_resources.json is a template.
MSG

echo "Repository initialised."
git --no-pager log --oneline --stat -1
echo
echo "Next:  cd schematic && python3 build.py"
echo "       see CONVENTIONS.md for commit conventions"
