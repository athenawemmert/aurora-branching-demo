#!/usr/bin/env bash
# Put the demo back to "ready to film" between takes.
#   1. Delete demo branches (default: fix-orders), or the ones you name
#   2. Rebuild the fake shop on main
#   3. Turn masking back on and re-create app_dev
#   4. Show main's starting state
#
# Usage:  setup/reset.sh                 # deletes fix-orders
#         setup/reset.sh fix-orders try2 # deletes these branches
#
# Undo: none needed. Everything here is fake demo data. Run it only on your demo cluster.
set -euo pipefail
cd "$(dirname "$0")/.."

branches=("${@:-fix-orders}")

echo "== 1. Deleting branches: ${branches[*]}"
for b in "${branches[@]}"; do
    uv run --quiet tools/branches.py delete "$b" || echo "   (no branch named $b, skipping)"
done

echo "== 2. Rebuilding fake shop on main"
uv run --quiet tools/demo.py seed

echo "== 3. Masking + app_dev on main"
uv run --quiet tools/demo.py mask

echo "== 4. Main is ready"
uv run --quiet tools/demo.py schema
uv run --quiet tools/branches.py list
