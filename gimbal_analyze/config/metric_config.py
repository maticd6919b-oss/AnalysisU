"""
Конфигурация метрик и уровней анализа.

Предоставляет интерфейс для работы с конфигурацией метрик:
- Уровни анализа L1-L6
- Требования к данным
- Пороги и веса метрик
- Режимы анализа
"""

import logging
from typing import Dict, List, Any, Optional, Set
from enum import Enum

from .config_manager import get_config_manager

logger = logging.getLogger(__name__)


class AnalysisMode(Enum):
    """Режимы анализа."""
    QUICK = "quick"
    COMPREHENSIVE = "comprehensive"
    DIAGNOSTIC = "diagnostic"
    CUSTOM = "custom"


class MetricConfig:
    """Конфигурация метрик и уровней анализа."""
    
    # Стандартные уровни анализа
    STANDARD_LEVELS = ['L1', 'L2', 'L3', 'L4', 'L5', 'L6']
    
    def __init__(self, config_path: Optional[str] = None):
        """
        Инициализация конфигурации метрик.
        
        Args:
            config_path: Путь к файлу конфигурации (если None, используется путь по умолчанию)
        """
        self.config_path = config_path
        self.manager = get_config_manager()
        self._config: Optional[Dict[str, Any]] = None
        self._level_cache: Dict[str, Dict[str, Any]] = {}
        self._metric_dependencies_cache: Dict[str, Dict[str, Any]] = {}
        self._analysis_modes_cache: Dict[str, Dict[str, Any]] = {}
        
        self._load_config()
    
    def _load_config(self) -> None:
        """Загрузка конфигурации из файла."""
        self._config = self.manager.load_config('metric_config', self.config_path)
        
        if self._config is None:
            logger.warning("Конфигурация метрик не загружена, используются значения по умолчанию")
            self._config = self._get_default_config()
        
        # Инициализация кэшей
        self._build_caches()
        logger.info(f"Конфигурация метрик загружена (метрик: {len(self._metrics_cache)})")
    
    def _get_default_config(self) -> Dict[str, Any]:
        """Получение конфигурации по умолчанию."""
        return {
            'version': '1.0',
            'levels': {},
            'analysis_modes': {
                'quick': {
                    'enabled_levels': ['L1', 'L2', 'L4'],
                    'description': 'Быстрый анализ основных метрик'
                },
                'comprehensive': {
                    'enabled_levels': self.STANDARD_LEVELS,
                    'description': 'Полный анализ всех уровней'
                }
            }
        }
    
    def _build_caches(self) -> None:
        """Построение кэшей для быстрого доступа."""
        if self._config is None:
            return
        
        # Кэш метрик
        self._metrics_cache = self._config.get('metrics', {})
        
        # Кэш конфигурации уровней
        self._level_config_cache = self._config.get('level_configuration', {})
        
        # Кэш настроек расчёта
        self._calculation_settings_cache = self._config.get('calculation_settings', {})
    
    def get_metrics(self) -> Dict[str, Dict[str, Any]]:
        """
        Получение конфигурации метрик.
        
        Returns:
            Словарь с конфигурацией метрик
        """
        return self._metrics_cache.copy()
    
    def get_metrics_by_level(self, level: int) -> Dict[str, Dict[str, Any]]:
        """
        Получение метрик для конкретного уровня.
        
        Args:
            level: Номер уровня (1-6)
            
        Returns:
            Словарь метрик уровня
        """
        metrics = {}
        for metric_name, metric_config in self._metrics_cache.items():
            if metric_config.get('level') == level:
                metrics[metric_name] = metric_config
        return metrics
    
    def get_levels(self, enabled_only: bool = True) -> Dict[str, Dict[str, Any]]:
        """
        Получение конфигурации всех уровней.
        
        Args:
            enabled_only: Если True, возвращает только включённые уровни
            
        Returns:
            Словарь с конфигурацией уровней
        """
        levels = {}
        for level_key, level_config in self._level_config_cache.items():
            # Преобразуем level1 -> L1, level2 -> L2 и т.д.
            level_name = level_key.replace('level', 'L')
            if enabled_only and not level_config.get('enabled', True):
                continue
            levels[level_name] = level_config
        
        return levels
    
    def get_metric_config(self, metric_name: str) -> Optional[Dict[str, Any]]:
        """
        Получение конфигурации конкретной метрики.
        
        Args:
            metric_name: Имя метрики
            
        Returns:
            Конфигурация метрики или None
        """
        return self._metrics_cache.get(metric_name)
    
    def get_metric_thresholds(self, metric_name: str, level_name: Optional[str] = None) -> Dict[str, Any]:
        """
        Получение порогов для метрики.

        Args:
            metric_name: Имя метрики
            level_name: Имя уровня (опционально, для обратной совместимости)

        Returns:
            Словарь с порогами метрики
        """
        metric_config = self.get_metric_config(metric_name)
        if metric_config is None:
            return {}

        return metric_config.get('thresholds', {})

    def get_level_configuration(self, level: int) -> Optional[Dict[str, Any]]:
        """
        Получение конфигурации уровня.

        Args:
            level: Номер уровня (1-6)

        Returns:
            Конфигурация уровня или None
        """
        level_key = f'level{level}'
        return self._level_config_cache.get(level_key)

    def get_level(self, level_name: str) -> Optional[Dict[str, Any]]:
        """
        Получение конфигурации конкретного уровня.

        Args:
            level_name: Имя уровня (L1-L6)

        Returns:
            Конфигурация уровня или None если уровень не найден
        """
        levels = self.get_levels(enabled_only=False)
        return levels.get(level_name)

    def is_level_enabled(self, level_name: str) -> bool:
        """
        Проверка, включён ли уровень анализа.

        Args:
            level_name: Имя уровня

        Returns:
            True если уровень включён
        """
        level_config = self.get_level(level_name)
        if level_config is None:
            return False

        return level_config.get('enabled', True)

    def get_level_requirements(self, level_name: str) -> Dict[str, Any]:
        """
        Получение требований к данным для уровня.

        Args:
            level_name: Имя уровня

        Returns:
            Требования к данным
        """
        level_config = self.get_level(level_name)
        if level_config is None:
            return {}

        return level_config.get('data_requirements', {})

    def get_required_fields(self, level_name: str) -> List[str]:
        """
        Получение обязательных полей для уровня.

        Args:
            level_name: Имя уровня

        Returns:
            Список обязательных полей
        """
        requirements = self.get_level_requirements(level_name)
        return requirements.get('required_fields', [])

    def get_min_coverage(self, level_name: str) -> float:
        """
        Получение минимального покрытия данных для уровня.

        Args:
            level_name: Имя уровня

        Returns:
            Минимальное покрытие (0.0-1.0)
        """
        requirements = self.get_level_requirements(level_name)
        return requirements.get('min_coverage', 0.7)

    def get_required_metrics(self, level_name: str) -> List[str]:
        """
        Получение обязательных метрик для уровня.

        Args:
            level_name: Имя уровня

        Returns:
            Список обязательных метрик
        """
        level_config = self.get_level(level_name)
        if level_config is None:
            return []

        # В текущей структуре все метрики уровня считаются обязательными
        return level_config.get('metrics', [])

    def get_optional_metrics(self, level_name: str) -> List[str]:
        """
        Получение опциональных метрик для уровня.

        Args:
            level_name: Имя уровня

        Returns:
            Список опциональных метрик
        """
        # В текущей структуре нет опциональных метрик
        return []

    def get_all_metrics(self, level_name: str) -> List[str]:
        """
        Получение всех метрик для уровня (обязательные + опциональные).

        Args:
            level_name: Имя уровня

        Returns:
            Список всех метрик уровня
        """
        # В текущей структуре все метрики уровня считаются обязательными
        return self.get_required_metrics(level_name)
    
    def get_metric_dependency(self, metric_name: str) -> Optional[Dict[str, Any]]:
        """
        Получение информации о зависимостях метрики.
        
        Args:
            metric_name: Имя метрики
            
        Returns:
            Информация о зависимостях или None
        """
        return self._metric_dependencies_cache.get(metric_name)
    
    def get_metric_calculation(self, metric_name: str) -> Optional[str]:
        """
        Получение формулы расчёта метрики.
        
        Args:
            metric_name: Имя метрики
            
        Returns:
            Формула расчёта или None
        """
        dependency = self.get_metric_dependency(metric_name)
        if dependency is None:
            return None
        
        return dependency.get('calculation')
    
    def get_metric_required_fields(self, metric_name: str) -> List[str]:
        """
        Получение требуемых полей для расчёта метрики.
        
        Args:
            metric_name: Имя метрики
            
        Returns:
            Список требуемых полей
        """
        dependency = self.get_metric_dependency(metric_name)
        if dependency is None:
            return []
        
        return dependency.get('required_fields', [])
    
    def get_analysis_modes(self) -> Dict[str, Dict[str, Any]]:
        """
        Получение конфигурации режимов анализа.
        
        Returns:
            Словарь с конфигурацией режимов
        """
        return self._analysis_modes_cache.copy()
    
    def get_analysis_mode(self, mode_name: str) -> Optional[Dict[str, Any]]:
        """
        Получение конфигурации конкретного режима анализа.
        
        Args:
            mode_name: Имя режима
            
        Returns:
            Конфигурация режима или None
        """
        return self._analysis_modes_cache.get(mode_name)
    
    def get_enabled_levels_for_mode(self, mode_name: str) -> List[str]:
        """
        Получение включённых уровней для режима анализа.
        
        Args:
            mode_name: Имя режима
            
        Returns:
            Список включённых уровней
        """
        mode_config = self.get_analysis_mode(mode_name)
        if mode_config is None:
            return []
        
        return mode_config.get('enabled_levels', [])
    
    def can_analyze_level(self, level_name: str, available_fields: Set[str]) -> bool:
        """
        Проверка возможности анализа уровня на основе доступных полей.
        
        Args:
            level_name: Имя уровня
            available_fields: Множество доступных полей
            
        Returns:
            True если уровень можно анализировать
        """
        required_fields = set(self.get_required_fields(level_name))
        if not required_fields:
            return True  # Нет требований к полям
        
        available_required = required_fields.intersection(available_fields)
        coverage = len(available_required) / len(required_fields) if required_fields else 1.0
        
        return coverage >= self.get_min_coverage(level_name)
    
    def get_available_levels(self, available_fields: Set[str], 
                           mode: str = 'comprehensive') -> List[str]:
        """
        Получение списка доступных для анализа уровней.
        
        Args:
            available_fields: Множество доступных полей
            mode: Режим анализа
            
        Returns:
            Список доступных уровней
        """
        enabled_levels = self.get_enabled_levels_for_mode(mode)
        if not enabled_levels:
            enabled_levels = self.STANDARD_LEVELS
        
        available_levels = []
        for level_name in enabled_levels:
            if self.can_analyze_level(level_name, available_fields):
                available_levels.append(level_name)
        
        return available_levels
    
    def get_level_coverage(self, level_name: str, available_fields: Set[str]) -> float:
        """
        Получение покрытия данных для уровня.
        
        Args:
            level_name: Имя уровня
            available_fields: Множество доступных полей
            
        Returns:
            Покрытие данных (0.0-1.0)
        """
        required_fields = set(self.get_required_fields(level_name))
        if not required_fields:
            return 1.0
        
        available_required = required_fields.intersection(available_fields)
        return len(available_required) / len(required_fields)
    
    def get_available_metrics(self, level_name: str, available_fields: Set[str]) -> List[str]:
        """
        Получение списка доступных для расчёта метрик уровня.
        
        Args:
            level_name: Имя уровня
            available_fields: Множество доступных полей
            
        Returns:
            Список доступных метрик
        """
        all_metrics = self.get_all_metrics(level_name)
        available_metrics = []
        
        for metric_name in all_metrics:
            metric_fields = set(self.get_metric_required_fields(metric_name))
            if not metric_fields or metric_fields.issubset(available_fields):
                available_metrics.append(metric_name)
        
        return available_metrics
    
    def reload(self) -> None:
        """Перезагрузка конфигурации из файла."""
        self._config = self.manager.load_config('metric_config', self.config_path, use_cache=False)
        self._build_caches()
        logger.info("Конфигурация метрик перезагружена")
    
    def save(self, config_path: Optional[str] = None) -> bool:
        """
        Сохранение конфигурации в файл.
        
        Args:
            config_path: Путь для сохранения
            
        Returns:
            True если сохранение успешно
        """
        if self._config is None:
            logger.error("Нет конфигурации для сохранения")
            return False
        
        return self.manager.save_config('metric_config', self._config, config_path)
    
    def update_level(self, level_name: str, level_config: Dict[str, Any]) -> bool:
        """
        Обновление конфигурации уровня.
        
        Args:
            level_name: Имя уровня
            level_config: Новая конфигурация уровня
            
        Returns:
            True если обновление успешно
        """
        if self._config is None:
            self._config = self._get_default_config()
        
        if 'levels' not in self._config:
            self._config['levels'] = {}
        
        self._config['levels'][level_name] = level_config
        self._build_caches()
        
        logger.info(f"Конфигурация уровня {level_name} обновлена")
        return True
    
    def get_config_summary(self) -> Dict[str, Any]:
        """
        Получение сводной информации о конфигурации.
        
        Returns:
            Словарь со сводной информацией
        """
        if self._config is None:
            return {'available': False}
        
        metrics_by_level = {}
        for level in range(1, 7):
            metrics_by_level[level] = len(self.get_metrics_by_level(level))
        
        return {
            'available': True,
            'version': self._config.get('version', 'unknown'),
            'total_metrics': len(self._metrics_cache),
            'metrics_by_level': metrics_by_level,
            'levels_configured': list(self._level_config_cache.keys()),
            'calculation_settings': self._calculation_settings_cache,
            'has_visualization': any('visualization' in metric
                                   for metric in self._metrics_cache.values())
        }


# Утилитарная функция для быстрого использования
def get_metric_config(config_path: Optional[str] = None) -> MetricConfig:
    """
    Получение экземпляра MetricConfig.
    
    Args:
        config_path: Путь к файлу конфигурации
        
    Returns:
        Экземпляр MetricConfig
    """
    return MetricConfig(config_path)