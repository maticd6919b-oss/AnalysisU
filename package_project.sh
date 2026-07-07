#!/usr/bin/env bash
set -euo pipefail

# Package GimbalAnalyze into a distributable archive.
# Usage: ./package_project.sh [output_dir]

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR"

OUTPUT_DIR="${1:-dist}"
PACKAGE_NAME="gimbal_analyze_release"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
ARCHIVE_NAME="${PACKAGE_NAME}_${TIMESTAMP}.tar.gz"

mkdir -p "$OUTPUT_DIR"

INCLUDE_ITEMS=(
  "gimbal_analyze"
  "klinlog_gui"
  "docs"
  "config"
  "README.md"
  "INSTALL.md"
  "requirements.txt"
  "requirements-minimal.txt"
  "setup.sh"
  "setup_mac.sh"
  "setup.bat"
)

TEMP_STAGE="$(mktemp -d)"
trap 'rm -rf "$TEMP_STAGE"' EXIT

STAGE_DIR="$TEMP_STAGE/$PACKAGE_NAME"
mkdir -p "$STAGE_DIR"

copy_item() {
  local item="$1"
  if [[ -e "$item" ]]; then
    cp -R "$item" "$STAGE_DIR/"
  fi
}

for item in "${INCLUDE_ITEMS[@]}"; do
  copy_item "$item"
done

if [[ -d "docs/_build/html" ]]; then
  mkdir -p "$STAGE_DIR/docs"
  cp -R "docs/_build/html" "$STAGE_DIR/docs/_build_html"
fi

if [[ -d "tests" ]]; then
  mkdir -p "$STAGE_DIR/tests"
  cp -R "tests"/*.py "$STAGE_DIR/tests/" 2>/dev/null || true
fi

# Remove obvious non-release artifacts if they slipped in via broad copies.
rm -rf \
  "$STAGE_DIR/test_results" \
  "$STAGE_DIR/task_docs" \
  "$STAGE_DIR/parser_klin" \
  "$STAGE_DIR/new_var_analize" \
  "$STAGE_DIR/parse_log_matlab" \
  "$STAGE_DIR/scripts" \
  "$STAGE_DIR/main.py" \
  "$STAGE_DIR/main_with_klinlog.py"

ARCHIVE_PATH="$OUTPUT_DIR/$ARCHIVE_NAME"

tar -czf "$ARCHIVE_PATH" -C "$TEMP_STAGE" "$PACKAGE_NAME"

echo "[INFO] Package created: $ARCHIVE_PATH"
