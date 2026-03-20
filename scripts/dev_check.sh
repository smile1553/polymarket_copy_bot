#!/usr/bin/env bash
set -euo pipefail

PYTHON_BIN="${PYTHON_BIN:-.venv312/bin/python}"

echo "[dev-check] compileall"
"$PYTHON_BIN" -m compileall app tests

echo "[dev-check] pytest"
"$PYTHON_BIN" -m pytest -q
