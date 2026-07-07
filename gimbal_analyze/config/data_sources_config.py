
"""Конфигурация источников данных."""

import os
import warnings
from pathlib import Path
from typing import Dict, Any, Optional

import yaml


class DataSourcesConfig:
    """Конфигурация источников данных из YAML."""

    def __init__(self, config_path: Optional[str] = None):
        self._sources: Dict[str, Any] = {}
        self._load_config(config_path)

    def _load_config(self, config_path: Optional[str] = None) -> None:
        if config_path and os.path.exists(config_path):
            self._config_path = config_path
        else:
            self._config_path = str(
                Path(__file__).resolve().parent / "data" / "data_sources.yaml"
            )
        try:
            if os.path.exists(self._config_path):
                with open(self._config_path, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
                self._sources = data.get("sources", {})
            else:
                warnings.warn(f"Data sources config not found: {self._config_path}")
        except Exception as exc:
            warnings.warn(f"Failed to load data sources config: {exc}")

    def get_sources(self) -> Dict[str, Any]:
        return self._sources

    def get_source_config(self, source_name: str) -> Dict[str, Any]:
        return self._sources.get(source_name, {})

    def list_sources(self):
        return list(self._sources.keys())


def get_data_sources_config(config_path: Optional[str] = None) -> DataSourcesConfig:
    return DataSourcesConfig(config_path)
