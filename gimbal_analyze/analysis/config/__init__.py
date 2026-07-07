"""
Конфигурация анализаторов.
"""
import json
import os
from typing import Dict, Any, Optional

CONFIG_DIR = os.path.dirname(os.path.abspath(__file__))
THRESHOLDS_FILE = os.path.join(CONFIG_DIR, "thresholds.json")

# Кэш конфигурации
_config_cache: Optional[Dict[str, Any]] = None


def load_thresholds() -> Dict[str, Any]:
    """Загрузка порогов из JSON файла."""
    global _config_cache
    
    if _config_cache is not None:
        return _config_cache
    
    if not os.path.exists(THRESHOLDS_FILE):
        raise FileNotFoundError(f"Конфигурационный файл не найден: {THRESHOLDS_FILE}")
    
    with open(THRESHOLDS_FILE, 'r', encoding='utf-8') as f:
        _config_cache = json.load(f)
    
    return _config_cache


def get_thresholds_for_paradigm(paradigm: str = "attack") -> Dict[str, Any]:
    """
    Получение порогов для указанной парадигмы.
    
    Args:
        paradigm: "tracking" (сопровождение) или "attack" (атака)
        
    Returns:
        Словарь с порогами для всех уровней
    """
    config = load_thresholds()
    
    if paradigm not in config["paradigms"]:
        raise ValueError(f"Неизвестная парадигма: {paradigm}. Доступные: {list(config['paradigms'].keys())}")
    
    return config["paradigms"][paradigm]


def get_level_thresholds(level: int, paradigm: str = "attack") -> Dict[str, float]:
    """
    Получение порогов для конкретного уровня.
    
    Args:
        level: Номер уровня (1-6)
        paradigm: Парадигма анализа
        
    Returns:
        Словарь с порогами для уровня
    """
    paradigm_config = get_thresholds_for_paradigm(paradigm)
    level_key = f"level{level}"
    
    if level_key not in paradigm_config:
        raise ValueError(f"Пороги для уровня {level} не найдены в парадигме {paradigm}")
    
    return paradigm_config[level_key]


def get_all_thresholds() -> Dict[str, Any]:
    """Получение всей конфигурации."""
    return load_thresholds()


def reload_thresholds() -> None:
    """Перезагрузка конфигурации из файла."""
    global _config_cache
    _config_cache = None
    load_thresholds()


def validate_paradigm(paradigm: str) -> bool:
    """Проверка существования парадигмы."""
    try:
        config = load_thresholds()
        return paradigm in config["paradigms"]
    except:
        return False


def get_available_paradigms() -> list:
    """Получение списка доступных парадигм."""
    config = load_thresholds()
    return list(config["paradigms"].keys())


__all__ = [
    'load_thresholds',
    'get_thresholds_for_paradigm',
    'get_level_thresholds',
    'get_all_thresholds',
    'reload_thresholds',
    'validate_paradigm',
    'get_available_paradigms',
]
