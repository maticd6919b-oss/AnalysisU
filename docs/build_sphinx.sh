#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

cd "$SCRIPT_DIR"

# Очистка предыдущей сборки, чтобы не оставлять устаревшие артефакты.
rm -rf "$SCRIPT_DIR/_build"

# Генерация актуального API-дерева из исходников проекта.
sphinx-apidoc \
  -o "$SCRIPT_DIR/api" \
  "$REPO_ROOT/gimbal_analyze"

# Сборка HTML-документации.
make html
