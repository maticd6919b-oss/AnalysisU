"""
Конфигурация правил валидации данных.

Предоставляет интерфейс для работы с конфигурацией правил валидации:
- Проверка качества данных
- Валидация временных рядов
- Проверка корреляций между полями
- Правила обработки выбросов
"""

import logging
from typing import Dict, List, Any, Optional, Tuple, Callable
import re

from .config_manager import get_config_manager

logger = logging.getLogger(__name__)


class ValidationConfig:
    """Конфигурация правил валидации данных."""
    
    def __init__(self, config_path: Optional[str] = None):
        """
        Инициализация конфигурации правил валидации.
        
        Args:
            config_path: Путь к файлу конфигурации (если None, используется путь по умолчанию)
        """
        self.config_path = config_path
        self.manager = get_config_manager()
        self._config: Optional[Dict[str, Any]] = None
        self._field_validation_cache: Dict[str, Dict[str, Any]] = {}
        self._cross_validation_rules: List[Dict[str, Any]] = []
        self._correlation_rules_cache: Dict[str, Dict[str, Any]] = {}
        
        self._load_config()
    
    def _load_config(self) -> None:
        """Загрузка конфигурации из файла."""
        self._config = self.manager.load_config('validation_rules', self.config_path)
        
        if self._config is None:
            logger.warning("Конфигурация правил валидации не загружена, используются значения по умолчанию")
            self._config = self._get_default_config()
        
        # Инициализация кэшей
        self._build_caches()
        logger.info("Конфигурация правил валидации загружена")
    
    def _get_default_config(self) -> Dict[str, Any]:
        """Получение конфигурации по умолчанию."""
        return {
            'version': '1.0',
            'data_quality': {
                'min_coverage': 0.5,
                'max_gap_duration': 2.0,
                'allowed_jitter': 0.1,
                'zero_threshold': 1e-10,
                'outlier_zscore': 3.0,
                'missing_threshold': 0.3
            },
            'field_validation': {},
            'cross_validation': {'rules': []},
            'temporal_validation': {},
            'correlation_rules': {}
        }
    
    def _build_caches(self) -> None:
        """Построение кэшей для быстрого доступа."""
        if self._config is None:
            return
        
        # Кэш правил валидации полей
        self._field_validation_cache.clear()
        field_validation = self._config.get('field_validation', {})
        for field_name, field_rules in field_validation.items():
            self._field_validation_cache[field_name] = field_rules
        
        # Кэш правил кросс-валидации
        self._cross_validation_rules.clear()
        cross_validation = self._config.get('cross_validation', {})
        self._cross_validation_rules = cross_validation.get('rules', [])
        
        # Кэш правил корреляции
        self._correlation_rules_cache.clear()
        correlation_rules = self._config.get('correlation_rules', {})
        for rule_name, rule_config in correlation_rules.items():
            self._correlation_rules_cache[rule_name] = rule_config
    
    def get_data_quality_config(self) -> Dict[str, Any]:
        """
        Получение конфигурации качества данных.
        
        Returns:
            Словарь с параметрами качества данных
        """
        if self._config is None:
            return self._get_default_config()['data_quality']
        
        return self._config.get('data_quality', {})
    
    def get_min_coverage(self) -> float:
        """Получение минимального покрытия данных."""
        quality_config = self.get_data_quality_config()
        return quality_config.get('min_coverage', 0.5)
    
    def get_max_gap_duration(self) -> float:
        """Получение максимальной длительности пропуска во времени."""
        quality_config = self.get_data_quality_config()
        return quality_config.get('max_gap_duration', 2.0)
    
    def get_allowed_jitter(self) -> float:
        """Получение допустимого джиттера временных меток."""
        quality_config = self.get_data_quality_config()
        return quality_config.get('allowed_jitter', 0.1)
    
    def get_zero_threshold(self) -> float:
        """Получение порога для определения нулевых значений."""
        quality_config = self.get_data_quality_config()
        return quality_config.get('zero_threshold', 1e-10)
    
    def get_outlier_zscore(self) -> float:
        """Получение Z-score для определения выбросов."""
        quality_config = self.get_data_quality_config()
        return quality_config.get('outlier_zscore', 3.0)
    
    def get_missing_threshold(self) -> float:
        """Получение допустимой доли пропущенных значений."""
        quality_config = self.get_data_quality_config()
        return quality_config.get('missing_threshold', 0.3)
    
    def get_field_validation_rules(self) -> Dict[str, Dict[str, Any]]:
        """
        Получение правил валидации для полей.
        
        Returns:
            Словарь правил валидации полей
        """
        return self._field_validation_cache.copy()
    
    def get_field_rules(self, field_name: str) -> Optional[Dict[str, Any]]:
        """
        Получение правил валидации для конкретного поля.
        
        Args:
            field_name: Имя поля
            
        Returns:
            Правила валидации поля или None
        """
        return self._field_validation_cache.get(field_name)
    
    def is_field_required(self, field_name: str) -> bool:
        """
        Проверка, является ли поле обязательным.
        
        Args:
            field_name: Имя поля
            
        Returns:
            True если поле обязательное
        """
        field_rules = self.get_field_rules(field_name)
        if field_rules is None:
            return False
        
        return field_rules.get('required', False)
    
    def get_field_value_range(self, field_name: str) -> Optional[Tuple[float, float]]:
        """
        Получение допустимого диапазона значений для поля.
        
        Args:
            field_name: Имя поля
            
        Returns:
            Кортеж (min_value, max_value) или None
        """
        field_rules = self.get_field_rules(field_name)
        if field_rules is None:
            return None
        
        min_value = field_rules.get('min_value')
        max_value = field_rules.get('max_value')
        
        if min_value is not None and max_value is not None:
            return (min_value, max_value)
        
        return None
    
    def get_allowed_values(self, field_name: str) -> Optional[List[Any]]:
        """
        Получение разрешённых значений для поля.
        
        Args:
            field_name: Имя поля
            
        Returns:
            Список разрешённых значений или None
        """
        field_rules = self.get_field_rules(field_name)
        if field_rules is None:
            return None
        
        return field_rules.get('allowed_values')
    
    def get_cross_validation_rules(self) -> List[Dict[str, Any]]:
        """
        Получение правил кросс-валидации.
        
        Returns:
            Список правил кросс-валидации
        """
        return self._cross_validation_rules.copy()
    
    def get_temporal_validation_config(self) -> Dict[str, Any]:
        """
        Получение конфигурации валидации временных рядов.
        
        Returns:
            Словарь с параметрами валидации временных рядов
        """
        if self._config is None:
            return {}
        
        return self._config.get('temporal_validation', {})
    
    def require_monotonic_timestamps(self) -> bool:
        """Требовать ли монотонность временных меток."""
        temporal_config = self.get_temporal_validation_config()
        return temporal_config.get('require_monotonic', True)
    
    def get_max_time_gap(self) -> float:
        """Получение максимального допустимого разрыва во времени."""
        temporal_config = self.get_temporal_validation_config()
        return temporal_config.get('max_time_gap_seconds', 10.0)
    
    def get_sample_rate_limits(self) -> Tuple[float, float]:
        """
        Получение ограничений частоты дискретизации.
        
        Returns:
            Кортеж (min_sample_rate_hz, max_sample_rate_hz)
        """
        temporal_config = self.get_temporal_validation_config()
        min_rate = temporal_config.get('min_sample_rate_hz', 1.0)
        max_rate = temporal_config.get('max_sample_rate_hz', 1000.0)
        return (min_rate, max_rate)
    
    def get_correlation_rules(self) -> Dict[str, Dict[str, Any]]:
        """
        Получение правил корреляции между полями.
        
        Returns:
            Словарь правил корреляции
        """
        return self._correlation_rules_cache.copy()
    
    def validate_field_value(self, field_name: str, value: Any) -> Tuple[bool, Optional[str]]:
        """
        Валидация значения поля.
        
        Args:
            field_name: Имя поля
            value: Значение для проверки
            
        Returns:
            Кортеж (is_valid, error_message)
        """
        field_rules = self.get_field_rules(field_name)
        if field_rules is None:
            return True, None  # Нет правил для поля
        
        # Проверка на обязательность
        if field_rules.get('required', False) and value is None:
            return False, f"Поле {field_name} обязательно, но значение None"
        
        # Проверка типа данных
        data_type = field_rules.get('data_type')
        if data_type:
            if data_type == 'numeric' and not isinstance(value, (int, float)):
                return False, f"Поле {field_name} должно быть числовым"
            elif data_type == 'integer' and not isinstance(value, int):
                return False, f"Поле {field_name} должно быть целым числом"
            elif data_type == 'string' and not isinstance(value, str):
                return False, f"Поле {field_name} должно быть строкой"
            elif data_type == 'boolean' and not isinstance(value, bool):
                return False, f"Поле {field_name} должно быть булевым значением"
        
        # Проверка диапазона значений
        value_range = self.get_field_value_range(field_name)
        if value_range is not None and isinstance(value, (int, float)):
            min_val, max_val = value_range
            if value < min_val or value > max_val:
                return False, f"Значение поля {field_name} вне диапазона [{min_val}, {max_val}]"
        
        # Проверка разрешённых значений
        allowed_values = self.get_allowed_values(field_name)
        if allowed_values is not None and value not in allowed_values:
            return False, f"Значение поля {field_name} не входит в разрешённый список"
        
        return True, None
    
    def validate_cross_rule(self, rule: Dict[str, Any], field_values: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """
        Проверка правила кросс-валидации.
        
        Args:
            rule: Правило кросс-валидации
            field_values: Значения полей
            
        Returns:
            Кортеж (is_valid, error_message)
        """
        condition = rule.get('condition', '')
        if not condition:
            return True, None
        
        try:
            # Простая проверка условия (в реальной реализации нужен парсер выражений)
            # Здесь упрощённая реализация для демонстрации
            for field_name in rule.get('fields', []):
                if field_name not in field_values:
                    return False, f"Поле {field_name} отсутствует для проверки правила"
            
            # В реальной реализации здесь должен быть парсер выражений
            # Например: eval(condition, {}, field_values)
            # Но eval опасен, лучше использовать безопасный парсер
            
            # Временная заглушка
            return True, None
            
        except Exception as e:
            return False, f"Ошибка проверки правила: {e}"
    
    def get_validation_summary(self, field_values: Dict[str, Any]) -> Dict[str, Any]:
        """
        Получение сводки валидации для набора полей.
        
        Args:
            field_values: Словарь {имя_поля: значение}
            
        Returns:
            Словарь со сводкой валидации
        """
        validation_results = {
            'field_validation': {},
            'cross_validation': {},
            'overall_valid': True,
            'errors': [],
            'warnings': []
        }
        
        # Валидация отдельных полей
        for field_name, value in field_values.items():
            is_valid, error_msg = self.validate_field_value(field_name, value)
            validation_results['field_validation'][field_name] = {
                'valid': is_valid,
                'error': error_msg
            }
            
            if not is_valid and error_msg:
                validation_results['errors'].append(error_msg)
                validation_results['overall_valid'] = False
        
        # Кросс-валидация
        for rule in self.get_cross_validation_rules():
            is_valid, error_msg = self.validate_cross_rule(rule, field_values)
            rule_name = rule.get('condition', 'unknown')
            validation_results['cross_validation'][rule_name] = {
                'valid': is_valid,
                'error': error_msg
            }
            
            if not is_valid and error_msg:
                action = rule.get('action', 'warn')
                if action == 'error':
                    validation_results['errors'].append(error_msg)
                    validation_results['overall_valid'] = False
                else:
                    validation_results['warnings'].append(error_msg)
        
        return validation_results
    
    def reload(self) -> None:
        """Перезагрузка конфигурации из файла."""
        self._config = self.manager.load_config('validation_rules', self.config_path, use_cache=False)
        self._build_caches()
        logger.info("Конфигурация правил валидации перезагружена")
    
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
        
        return self.manager.save_config('validation_rules', self._config, config_path)
    
    def update_field_rules(self, field_name: str, field_rules: Dict[str, Any]) -> bool:
        """
        Обновление правил валидации для поля.
        
        Args:
            field_name: Имя поля
            field_rules: Новые правила валидации
            
        Returns:
            True если обновление успешно
        """
        if self._config is None:
            self._config = self._get_default_config()
        
        if 'field_validation' not in self._config:
            self._config['field_validation'] = {}
        
        self._config['field_validation'][field_name] = field_rules
        self._build_caches()
        
        logger.info(f"Правила валидации для поля {field_name} обновлены")
        return True
    
    def add_cross_validation_rule(self, rule: Dict[str, Any]) -> bool:
        """
        Добавление правила кросс-валидации.
        
        Args:
            rule: Правило кросс-валидации
            
        Returns:
            True если добавление успешно
        """
        if self._config is None:
            self._config = self._get_default_config()
        
        if 'cross_validation' not in self._config:
            self._config['cross_validation'] = {'rules': []}
        
        self._config['cross_validation']['rules'].append(rule)
        self._build_caches()
        
        logger.info(f"Добавлено правило кросс-валидации: {rule.get('condition', 'unknown')}")
        return True
    
    def get_config_summary(self) -> Dict[str, Any]:
        """
        Получение сводной информации о конфигурации.
        
        Returns:
            Словарь со сводной информацией
        """
        if self._config is None:
            return {'available': False}
        
        return {
            'available': True,
            'version': self._config.get('version', 'unknown'),
            'data_quality_params': len(self.get_data_quality_config()),
            'field_validation_rules': len(self.get_field_validation_rules()),
            'cross_validation_rules': len(self.get_cross_validation_rules()),
            'correlation_rules': len(self.get_correlation_rules()),
            'has_temporal_validation': bool(self.get_temporal_validation_config())
        }


# Утилитарная функция для быстрого использования
def get_validation_config(config_path: Optional[str] = None) -> ValidationConfig:
    """
    Получение экземпляра ValidationConfig.
    
    Args:
        config_path: Путь к файлу конфигурации
        
    Returns:
        Экземпляр ValidationConfig
    """
    return ValidationConfig(config_path)