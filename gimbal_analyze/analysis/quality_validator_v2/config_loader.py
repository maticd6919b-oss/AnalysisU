"""
Загрузчик конфигурационных данных из JSON файлов.
"""

import json
import os
from typing import Dict, Any

def load_json_file(filename: str) -> Dict[str, Any]:
    """Загрузить JSON файл из папки модуля."""
    module_dir = os.path.dirname(__file__)
    filepath = os.path.join(module_dir, filename)
    
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Файл конфигурации не найден: {filepath}")
    
    with open(filepath, 'r', encoding='utf-8') as f:
        return json.load(f)

def load_klinlog_messages() -> Dict[str, Any]:
    """Загрузить данные о сообщениях KlinLog."""
    return load_json_file('klinlog_messages.json')

def load_scaling_factors() -> Dict[str, float]:
    """Загрузить коэффициенты масштабирования."""
    return load_json_file('scaling_factors.json')

def load_field_scaling_mapping() -> Dict[str, str]:
    """Загрузить соответствие полей типам масштабирования."""
    return load_json_file('field_scaling_mapping.json')

def load_default_ranges() -> Dict[str, tuple]:
    """Загрузить стандартные диапазоны значений."""
    # Пока возвращаем пустой словарь, можно добавить JSON файл позже
    return {}

def load_allowed_constant_fields() -> list:
    """Загрузить поля, которые могут иметь постоянные значения."""
    # Пока возвращаем пустой список, можно добавить JSON файл позже
    return []

def load_critical_fields() -> list:
    """Загрузить критические поля."""
    # Пока возвращаем пустой список, можно добавить JSON файл позже
    return []