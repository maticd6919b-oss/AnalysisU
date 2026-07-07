"""
Основной класс валидатора качества данных с поддержкой KlinLog.
Использует модульную архитектуру.
"""

import pandas as pd
from typing import Dict, List, Tuple, Optional, Any
import logging

from .base import BaseValidator
from .field_validator import FieldValidator
from .temporal_validator import TemporalValidator
from .score_calculator import ScoreCalculator
from .recommendation_generator import RecommendationGenerator
from .statistics_collector import StatisticsCollector

logger = logging.getLogger(__name__)


class DataQualityValidatorV2:
    """Валидатор качества данных с полной поддержкой KlinLog (модульная версия)."""
    
    def __init__(
        self,
        zero_threshold: float = 1e-10,
        outlier_zscore: float = 3.0,
        missing_threshold: float = 0.3,
        value_ranges: Optional[Dict[str, Tuple[float, float]]] = None,
        ignore_klinlog_partial: bool = True,
        message_id_field: str = 'message_id',
        enable_klinlog_scaling: bool = True
    ):
        """
        Инициализация валидатора.
        
        Args:
            zero_threshold: Порог для определения нулевых значений (абсолютное значение).
            outlier_zscore: Z-score для определения выбросов.
            missing_threshold: Допустимая доля пропущенных значений (0.0-1.0).
            value_ranges: Словарь с допустимыми диапазонами значений для конкретных полей.
                          Формат: {'field_name': (min_value, max_value)}
            ignore_klinlog_partial: Игнорировать высокий процент NaN для полей KlinLog,
                                    которые могут отсутствовать в определённых типах сообщений.
            message_id_field: Имя поля, содержащего идентификатор типа сообщения.
            enable_klinlog_scaling: Включить учёт масштабирования полей KlinLog.
        """
        # Инициализация базового валидатора
        self.base = BaseValidator(
            ignore_klinlog_partial=ignore_klinlog_partial,
            message_id_field=message_id_field,
            enable_klinlog_scaling=enable_klinlog_scaling
        )
        
        # Инициализация компонентов
        self.field_validator = FieldValidator(
            zero_threshold=zero_threshold,
            outlier_zscore=outlier_zscore,
            missing_threshold=missing_threshold,
            value_ranges=value_ranges or {},
            base_validator=self.base
        )
        
        self.temporal_validator = TemporalValidator()
        self.score_calculator = ScoreCalculator(base_validator=self.base)
        self.recommendation_generator = RecommendationGenerator()
        self.statistics_collector = StatisticsCollector()
        
        self.logger = logger
    
    def validate(self, df: pd.DataFrame, fields: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Комплексная проверка качества данных.
        
        Args:
            df: DataFrame с данными.
            fields: Список полей для проверки. Если None, проверяются все столбцы.
        
        Returns:
            Словарь с результатами валидации.
        """
        if df is None or df.empty:
            return self._empty_result("DataFrame пуст")
        
        if fields is None:
            fields = list(df.columns)
        
        # Проверяем только существующие поля
        fields = [f for f in fields if f in df.columns]
        if not fields:
            return self._empty_result("Нет полей для проверки")
        
        issues = []
        summary = {
            'total_fields': len(fields),
            'checked_fields': 0,
            'fields_with_issues': 0,
            'total_issues': 0,
        }
        
        # Проверка каждого поля
        for field in fields:
            field_issues = self.field_validator.validate_field(df, field)
            if field_issues:
                issues.extend(field_issues)
                summary['fields_with_issues'] += 1
                summary['total_issues'] += len(field_issues)
            summary['checked_fields'] += 1
        
        # Дополнительные проверки
        temporal_issues = self.temporal_validator.validate_temporal_integrity(df)
        if temporal_issues:
            issues.extend(temporal_issues)
            summary['total_issues'] += len(temporal_issues)
        
        # Вычисление общей оценки качества
        quality_score = self.score_calculator.calculate_quality_score(df, issues, summary)
        
        # Определение общего уровня качества
        if quality_score >= 0.8:
            overall_quality = 'good'
        elif quality_score >= 0.5:
            overall_quality = 'warning'
        else:
            overall_quality = 'poor'
        
        # Генерация рекомендаций
        recommendations = self.recommendation_generator.generate_recommendations(issues, quality_score)
        
        # Логирование результатов
        self._log_validation_result(overall_quality, quality_score, summary, issues)
        
        return {
            'overall_quality': overall_quality,
            'score': round(quality_score, 3),
            'issues': issues,
            'summary': summary,
            'recommendations': recommendations,
            'field_details': self.statistics_collector.get_field_statistics(df, fields),
        }
    
    def _log_validation_result(self, overall_quality: str, score: float, summary: Dict, issues: List):
        """Логирование результатов валидации."""
        if overall_quality == 'good':
            self.logger.info(f"Качество данных: хорошее (оценка: {score:.2f})")
        elif overall_quality == 'warning':
            self.logger.warning(f"Качество данных: требует внимания (оценка: {score:.2f})")
        else:
            self.logger.error(f"Качество данных: плохое (оценка: {score:.2f})")
        
        if issues:
            self.logger.warning(f"Обнаружено {len(issues)} проблем с качеством данных")
            for i, issue in enumerate(issues[:3]):  # Логируем только первые 3 проблемы
                self.logger.warning(f"  {i+1}. {issue.get('message', 'Неизвестная проблема')}")
            if len(issues) > 3:
                self.logger.warning(f"  ... и ещё {len(issues) - 3} проблем")
    
    def _empty_result(self, reason: str) -> Dict[str, Any]:
        """Возвращает пустой результат валидации."""
        self.logger.warning(f"Валидация не выполнена: {reason}")
        return {
            'overall_quality': 'poor',
            'score': 0.0,
            'issues': [{
                'type': 'validation_failed',
                'field': 'all',
                'severity': 'high',
                'message': reason,
                'value': None,
            }],
            'summary': {
                'total_fields': 0,
                'checked_fields': 0,
                'fields_with_issues': 0,
                'total_issues': 1,
            },
            'recommendations': ['Проверьте входные данные'],
            'field_details': {},
        }