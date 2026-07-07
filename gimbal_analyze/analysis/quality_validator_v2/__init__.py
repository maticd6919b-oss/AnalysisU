"""
Валидатор качества данных с полной поддержкой KlinLog (Версия 2).

Модульная структура с вынесением данных в JSON файлы.
"""

from .main_validator import DataQualityValidatorV2
from .config_loader import load_klinlog_messages, load_scaling_factors, load_field_scaling_mapping

__all__ = [
    'DataQualityValidatorV2',
    'load_klinlog_messages',
    'load_scaling_factors',
    'load_field_scaling_mapping',
]

__version__ = '2.0.0'