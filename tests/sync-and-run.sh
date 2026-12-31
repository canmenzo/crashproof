#!/bin/bash
# Copies the project to the Mac named in crashproof.toml and runs a command there, in the project folder.
#   bash tests/sync-and-run.sh uv run pytest -q
set -e
cd "$(dirname "$0")/.."
setting() { sed -n "s/^$1 *= *\"\([^\"]*\)\".*/\1/p" crashproof.toml; }
HOST=$(setting ssh_host)
FOLDER=$(setting remote_folder)
[ -n "$HOST" ] || { echo "set ssh_host in crashproof.toml first" >&2; exit 1; }
COPYFILE_DISABLE=1 tar czf - --exclude=.git --exclude=.venv --exclude=results --exclude=runs --exclude=.scratch \
    --exclude=__pycache__ --exclude=.mypy_cache --exclude=.ruff_cache --exclude=.pytest_cache . |
    ssh "$HOST" "mkdir -p $FOLDER && tar xzf - -C $FOLDER"
ssh "$HOST" "cd $FOLDER && export PATH=/opt/homebrew/bin:\$PATH UV_CACHE_DIR=\$PWD/.uv/cache && $*"
