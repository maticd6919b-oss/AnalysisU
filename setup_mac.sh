#!/usr/bin/env bash
set -euo pipefail

# GimbalAnalyze setup for macOS
# Usage: ./setup_mac.sh [--minimal|--full]

MODE="--minimal"
if [[ ${1:-} == "--full" ]]; then
  MODE="--full"
elif [[ ${1:-} == "--minimal" ]]; then
  MODE="--minimal"
fi

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR"

if [[ ! -d ".venv" ]]; then
  echo "[INFO] Creating virtual environment..."
  python3 -m venv .venv
fi

echo "[INFO] Activating virtual environment..."
# shellcheck disable=SC1091
source .venv/bin/activate

python -m pip install --upgrade pip setuptools wheel

if [[ "$MODE" == "--full" ]]; then
  echo "[INFO] Installing full dependency set..."
  if [[ -f requirements.txt ]]; then
    pip install -r requirements.txt
  else
    pip install PyQt5 pyqtgraph numpy scipy pandas pyyaml matplotlib
  fi
else
  echo "[INFO] Installing minimal dependency set..."
  if [[ -f requirements-minimal.txt ]]; then
    pip install -r requirements-minimal.txt
  else
    pip install PyQt5 pyqtgraph numpy scipy
  fi
fi

echo "[INFO] Installation completed successfully."
echo "[INFO] To run the application:"
echo "  python main.py"
echo "[INFO] To package the project, run:"
echo "  ./package_project.sh"
