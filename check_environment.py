#!/usr/bin/env python3
"""Проверка базового окружения для GimbalAnalyze.

Скрипт используется перед запуском GUI и перед упаковкой релиза.
Он проверяет:
- версию Python;
- наличие ключевых зависимостей;
- наличие основных runtime-файлов и каталогов;
- возможность импортировать критичные модули проекта.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
MIN_PYTHON = (3, 8)

REQUIRED_PACKAGES = [
    "numpy",
    "scipy",
    "PyQt5",
    "pyqtgraph",
    "pandas",
    "yaml",
]

REQUIRED_PATHS = [
    "gimbal_analyze",
    "klinlog_gui",
    "docs",
    "README.md",
    "gimbal_analyze/config/runtime_config.py",
    "gimbal_analyze/config/runtime_config.yaml",
    "gimbal_analyze/analysis/integrator.py",
    "gimbal_analyze/data/parsers/klin_log_parser_v4.py",
    "klinlog_gui/main_window.py",
]

CRITICAL_IMPORTS = [
    "gimbal_analyze.analysis.integrator",
    "gimbal_analyze.analysis.level2",
    "gimbal_analyze.analysis.level4",
    "gimbal_analyze.config.runtime_config",
    "gimbal_analyze.data.parsers.klin_log_parser_v4",
    "klinlog_gui.main_window",
]


def check_python_version() -> bool:
    version_ok = sys.version_info >= MIN_PYTHON
    print(f"[PYTHON] {sys.version.split()[0]} -> {'OK' if version_ok else 'FAIL'}")
    if not version_ok:
        print(f"  Требуется Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} или выше")
    return version_ok


def check_packages() -> bool:
    ok = True
    for package in REQUIRED_PACKAGES:
        try:
            importlib.import_module(package)
            print(f"[PKG] {package} -> OK")
        except Exception as exc:  # pragma: no cover - runtime diagnostics
            ok = False
            print(f"[PKG] {package} -> FAIL ({exc})")
    return ok


def check_paths() -> bool:
    ok = True
    for rel in REQUIRED_PATHS:
        path = PROJECT_ROOT / rel
        exists = path.exists()
        print(f"[PATH] {rel} -> {'OK' if exists else 'FAIL'}")
        if not exists:
            ok = False
    return ok


def check_imports() -> bool:
    ok = True
    for module_name in CRITICAL_IMPORTS:
        try:
            importlib.import_module(module_name)
            print(f"[IMPORT] {module_name} -> OK")
        except Exception as exc:  # pragma: no cover - runtime diagnostics
            ok = False
            print(f"[IMPORT] {module_name} -> FAIL ({exc})")
    return ok


def main() -> int:
    print("GimbalAnalyze environment check")
    print(f"Project root: {PROJECT_ROOT}")
    print("-")

    checks = [
        check_python_version(),
        check_paths(),
        check_packages(),
        check_imports(),
    ]

    print("-")
    if all(checks):
        print("[RESULT] Environment is ready")
        return 0

    print("[RESULT] Environment is NOT ready")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
