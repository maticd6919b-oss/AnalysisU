"""
Модуль конфигурации для проекта GimbalAnalyze.

Предоставляет централизованную систему управления конфигурацией:
- Загрузка и валидация конфигурационных файлов
- Управление источниками данных
- Конфигурация метрик и уровней анализа
- Правила валидации данных
- Параметры анализа и диагностики

Основные компоненты:
- ConfigManager: Центральный менеджер конфигураций
- DataSourcesConfig: Конфигурация источников данных
- MetricConfig: Конфигурация метрик и уровней анализа
- ValidationConfig: Конфигурация правил валидации
"""

from .config_manager import ConfigManager, get_config_manager
from .data_sources_config import DataSourcesConfig, get_data_sources_config
from .hardware_config import HardwareConfig, get_hardware_config
from .metric_config import MetricConfig, get_metric_config
from .validation_config import ValidationConfig, get_validation_config

__all__ = [
    'ConfigManager',
    'get_config_manager',
    'DataSourcesConfig',
    'get_data_sources_config',
    'HardwareConfig',
    'get_hardware_config',
    'MetricConfig',
    'get_metric_config',
    'ValidationConfig',
    'get_validation_config'
]

__version__ = '1.0.0'
__author__ = 'GimbalAnalyze Team'
__description__ = 'Конфигурационная система для 6-уровневого анализа САУ'