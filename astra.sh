#!/usr/bin/env bash
# Atalho no Linux: ./astra.sh chat / ./astra.sh aprender / ...
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR" && exec "$DIR/.venv/bin/python" -m astra "$@"
