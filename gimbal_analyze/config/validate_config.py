#!/usr/bin/env python3
"""
Пакетная утилита для валидации конфигурации GimbalAnalyze.

Использование:
    python -m gimbal_analyze.config.validate_config <yaml_path>
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import jsonschema
import yaml


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _pkg_config_path(relative: str) -> str:
    return str(Path(__file__).resolve().parent / relative)


def validate_yaml_config(yaml_path: str, schema_path: str) -> bool:
    """Валидирует YAML конфигурацию по JSON schema."""
    try:
        with open(yaml_path, 'r', encoding='utf-8') as f:
            config_data = yaml.safe_load(f)

        if config_data is None:
            print(f"Ошибка: YAML файл пуст или содержит только комментарии: {yaml_path}")
            return False

        with open(schema_path, 'r', encoding='utf-8') as f:
            schema = json.load(f)

        jsonschema.validate(instance=config_data, schema=schema)

        print(f"✓ Конфигурация {yaml_path} валидна по схеме {schema_path}")
        print(f"  Версия: {config_data.get('version', 'unknown')}")
        print(f"  Источники данных: {len(config_data.get('sources', {}))}")
        print(f"  Метрики: {len(config_data.get('metrics', {}))}")

        return True

    except yaml.YAMLError as e:
        print(f"✗ Ошибка парсинга YAML в файле {yaml_path}: {e}")
        return False
    except json.JSONDecodeError as e:
        print(f"✗ Ошибка парсинга JSON схемы {schema_path}: {e}")
        return False
    except jsonschema.ValidationError as e:
        print(f"✗ Ошибка валидации конфигурации:")
        print(f"  Сообщение: {e.message}")
        print(f"  Путь: {e.json_path}")
        print(f"  Схема: {e.schema_path}")
        return False
    except Exception as e:
        print(f"✗ Неожиданная ошибка: {e}")
        return False


def main() -> None:
    """Основная функция валидации."""
    if len(sys.argv) != 2:
        print("Использование: python -m gimbal_analyze.config.validate_config <путь_к_yaml_файлу>")
        print("Пример: python -m gimbal_analyze.config.validate_config gimbal_analyze/config/data/gimbal_config.yaml")
        sys.exit(1)

    yaml_path = sys.argv[1]
    schema_path = _pkg_config_path("schema/gimbal_config_schema.json")

    if not os.path.exists(yaml_path):
        print(f"✗ Файл не найден: {yaml_path}")
        sys.exit(1)

    if not os.path.exists(schema_path):
        print(f"✗ Схема не найдена: {schema_path}")
        sys.exit(1)

    print(f"=== Валидация конфигурации ===")
    print(f"Конфигурация: {yaml_path}")
    print(f"Схема: {schema_path}")
    print()

    success = validate_yaml_config(yaml_path, schema_path)

    if success:
        print("\n✓ Конфигурация прошла валидацию успешно!")
        sys.exit(0)
    else:
        print("\n✗ Конфигурация не прошла валидацию")
        sys.exit(1)


if __name__ == '__main__':
    main()
