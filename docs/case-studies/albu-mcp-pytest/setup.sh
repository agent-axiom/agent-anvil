#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

# Run in a freshly extracted directory. Toolchain: Git, uv, Python 3.12.
git clone --filter=blob:none --no-checkout https://github.com/dKosarevsky/albu-mcp albu
git -C albu checkout --detach 171e2ca44830a16c363c8e3614825f2a0d2215b8
git -C albu worktree add --detach ../fixed 559003b231a45c6da6fc380b030054a3297bd2d4
git -C albu worktree add --detach ../before 5f9165aa8f05ed6cc23e927a2450ba8d535baca5
git clone --filter=blob:none --no-checkout https://github.com/agent-axiom/agent-anvil anvil
git -C anvil checkout --detach 65025264994f17999f83c830a317cbe88edbdd07
(cd fixed && uv sync --locked --python 3.12)
(cd anvil && uv sync --locked --no-dev --python 3.12)
if [[ "${1:-}" == current ]]; then
  (cd albu && uv sync --locked --no-dev --python 3.12)
fi
