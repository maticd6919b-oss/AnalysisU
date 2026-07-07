"""
Runtime-настройки приложения для препрода и запуска анализатора.

Этот слой хранит параметры, которые не относятся ни к hardware, ни к metric
config: например, канонический режим анализа, режимы GUI и другие runtime-флаги.
"""

from __future__ import annotations

import logging
from copy import deepcopy
from typing import Any, Dict, Optional

from .config_manager import get_config_manager

logger = logging.getLogger(__name__)


class RuntimeConfig:
    """Runtime-конфигурация для приложения."""

    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path
        self.manager = get_config_manager()
        self._config: Optional[Dict[str, Any]] = None
        self._load_config()

    def _default_config(self) -> Dict[str, Any]:
        return {
            "version": "1.0",
            "analysis": {
                "mode": "metric_engine",
                "description": "Режим анализа: metric_engine, legacy или shadow_compare",
            },
            "gui": {
                "analysis_mode_lock": False,
                "show_analysis_mode_selector": True,
            },
            "metadata": {
                "author": "RuntimeConfig",
                "description": "Runtime-настройки приложения",
            },
        }

    def _load_config(self) -> None:
        """Загрузить runtime config из YAML/JSON."""
        self._config = self.manager.load_config("runtime_config", self.config_path)
        if self._config is None:
            logger.warning("Runtime config не загружен, используются значения по умолчанию")
            self._config = self._default_config()

    def get_config(self) -> Dict[str, Any]:
        if self._config is None:
            self._load_config()
        return deepcopy(self._config or self._default_config())

    def get_analysis_mode(self) -> str:
        config = self.get_config()
        mode = config.get("analysis", {}).get("mode", "metric_engine")
        return str(mode).strip().lower() if mode else "metric_engine"

    def set_analysis_mode(self, mode: str) -> None:
        normalized = str(mode).strip().lower()
        if normalized not in {"metric_engine", "legacy", "shadow_compare"}:
            raise ValueError("analysis.mode должен быть metric_engine, legacy или shadow_compare")
        config = self.get_config()
        config.setdefault("analysis", {})["mode"] = normalized
        self._config = config

    def is_analysis_mode_locked(self) -> bool:
        config = self.get_config()
        return bool(config.get("gui", {}).get("analysis_mode_lock", True))

    def should_show_analysis_mode_selector(self) -> bool:
        config = self.get_config()
        return bool(config.get("gui", {}).get("show_analysis_mode_selector", True))

    def save(self) -> bool:
        """Сохранить runtime config через ConfigManager."""
        return self.manager.save_config(
            "runtime_config",
            self.get_config(),
            self.config_path,
            format="yaml",
        )


_runtime_config_instance: Optional[RuntimeConfig] = None


def get_runtime_config(config_path: Optional[str] = None, force_new: bool = False) -> RuntimeConfig:
    """Получить singleton runtime config."""
    global _runtime_config_instance

    if force_new or _runtime_config_instance is None:
        _runtime_config_instance = RuntimeConfig(config_path)
    return _runtime_config_instance
