"""
Анализатор недостающих полей данных.

Определяет, каких полей данных в файле лога нет, вычисляет долю пропущенных значений,
выявляет поля с подозрительными значениями и выводит информацию в лог.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Any, Optional
import logging

logger = logging.getLogger(__name__)


class MissingFieldsAnalyzer:
    """Анализатор недостающих полей данных."""
    
    # Стандартные поля, которые должны присутствовать в логах гиростабилизатора
    EXPECTED_FIELDS = [
        # Основные поля ориентации
        'actual_roll', 'actual_pitch', 'actual_yaw',
        'target_roll', 'target_pitch', 'target_yaw',
        'tracking_error_roll', 'tracking_error_pitch', 'tracking_error_yaw',
        
        # Поля управления
        'pwm_roll', 'pwm_pitch', 'pwm_yaw', 'pwm_throttle',
        
        # Поля датчиков
        'gyro_x', 'gyro_y', 'gyro_z',
        'acc_x', 'acc_y', 'acc_z',
        
        # Поля трекера
        'tracker_offset_x_deg', 'tracker_offset_y_deg',
        'tracking_status', 'error_yaw_raw', 'error_pitch_raw',
        
        # Поля управления (форсинги)
        'forcing_feedforward', 'forcing_integral', 'forcing_sum',
        'forcing_proportional', 'forcing_derivative',
        'forcing_total', 'forcing_ratio_yaw', 'forcing_ratio_pitch',
        
        # Поля состояния
        'attack_state', 'flight_mode', 'battery_voltage',
        
        # Временные метки
        'timestamp'
    ]
    
    # Пороги для определения проблем с данными
    CRITICAL_MISSING_THRESHOLD = 0.7  # 70% пропущенных значений - критично
    HIGH_MISSING_THRESHOLD = 0.5      # 50% пропущенных значений - высоко
    MEDIUM_MISSING_THRESHOLD = 0.3    # 30% пропущенных значений - средне
    LOW_MISSING_THRESHOLD = 0.1       # 10% пропущенных значений - низко
    
    # Пороги для подозрительных значений
    SUSPICIOUS_VALUE_THRESHOLDS = {
        'actual_roll': (-180, 180),      # Углы в градусах
        'actual_pitch': (-180, 180),
        'actual_yaw': (-180, 180),
        'gyro_x': (-2000, 2000),         # Угловая скорость в градусах/с
        'gyro_y': (-2000, 2000),
        'gyro_z': (-2000, 2000),
        'acc_x': (-20, 20),              # Ускорение в g
        'acc_y': (-20, 20),
        'acc_z': (-20, 20),
        'battery_voltage': (3.0, 16.8),  # Напряжение батареи
        'pwm_roll': (1000, 2000),        # ШИМ сигналы
        'pwm_pitch': (1000, 2000),
        'pwm_yaw': (1000, 2000),
        'pwm_throttle': (1000, 2000),
    }
    
    def __init__(self, logger_instance: Optional[logging.Logger] = None):
        """
        Инициализация анализатора.
        
        Args:
            logger_instance: Экземпляр логгера для вывода информации.
                             Если None, используется стандартный логгер модуля.
        """
        self.logger = logger_instance or logger
    
    def analyze(self, df: pd.DataFrame, log_level: str = "info") -> Dict[str, Any]:
        """
        Анализ недостающих полей и проблем с данными.
        
        Args:
            df: DataFrame с данными для анализа.
            log_level: Уровень логирования для вывода результатов ('info', 'warning', 'error').
        
        Returns:
            Словарь с результатами анализа.
        """
        if df is None or df.empty:
            self._log("DataFrame пуст или None", "warning")
            return self._empty_result()
        
        results = {
            'total_fields': len(df.columns),
            'expected_fields': len(self.EXPECTED_FIELDS),
            'missing_fields': [],
            'present_fields': [],
            'field_statistics': {},
            'quality_summary': {},
            'suspicious_fields': [],
            'critical_issues': []
        }
        
        # Анализ отсутствующих полей
        present_fields = []
        missing_fields = []
        
        for field in self.EXPECTED_FIELDS:
            if field in df.columns:
                present_fields.append(field)
            else:
                missing_fields.append(field)
        
        results['present_fields'] = present_fields
        results['missing_fields'] = missing_fields
        
        # Анализ качества данных для присутствующих полей
        field_stats = {}
        for field in present_fields:
            stats = self._analyze_field_quality(df, field)
            field_stats[field] = stats
        
        results['field_statistics'] = field_stats
        
        # Выявление подозрительных полей
        suspicious_fields = self._detect_suspicious_fields(df, field_stats)
        results['suspicious_fields'] = suspicious_fields
        
        # Определение критических проблем
        critical_issues = self._identify_critical_issues(missing_fields, field_stats)
        results['critical_issues'] = critical_issues
        
        # Сводная статистика
        quality_summary = self._calculate_quality_summary(missing_fields, field_stats, df)
        results['quality_summary'] = quality_summary
        
        # Вывод результатов в лог
        self._log_results(results, log_level)
        
        return results
    
    def _analyze_field_quality(self, df: pd.DataFrame, field: str) -> Dict[str, Any]:
        """Анализ качества данных для конкретного поля."""
        if field not in df.columns:
            return {
                'present': False,
                'total_count': 0,
                'non_null_count': 0,
                'null_count': 0,
                'missing_percentage': 100.0,
                'unique_values': 0,
                'data_type': 'missing'
            }
        
        series = df[field]
        total_count = len(series)
        non_null_count = series.notna().sum()
        null_count = series.isna().sum()
        missing_percentage = (null_count / total_count * 100) if total_count > 0 else 100.0
        
        # Анализ уникальных значений (только для не-NaN)
        non_null_series = series.dropna()
        unique_values = len(non_null_series.unique()) if not non_null_series.empty else 0
        
        # Определение типа данных
        if non_null_series.empty:
            data_type = 'unknown'
        else:
            sample_value = non_null_series.iloc[0]
            if isinstance(sample_value, (int, np.integer)):
                data_type = 'integer'
            elif isinstance(sample_value, (float, np.floating)):
                data_type = 'float'
            elif isinstance(sample_value, str):
                data_type = 'string'
            elif isinstance(sample_value, bool):
                data_type = 'boolean'
            else:
                data_type = str(type(sample_value))
        
        # Проверка на подозрительные значения
        suspicious_count = 0
        if field in self.SUSPICIOUS_VALUE_THRESHOLDS and not non_null_series.empty:
            min_val, max_val = self.SUSPICIOUS_VALUE_THRESHOLDS[field]
            if pd.api.types.is_numeric_dtype(non_null_series):
                out_of_range = ((non_null_series < min_val) | (non_null_series > max_val)).sum()
                suspicious_count = int(out_of_range)
        
        return {
            'present': True,
            'total_count': total_count,
            'non_null_count': int(non_null_count),
            'null_count': int(null_count),
            'missing_percentage': round(missing_percentage, 2),
            'unique_values': unique_values,
            'data_type': data_type,
            'suspicious_count': suspicious_count,
            'suspicious_percentage': round(suspicious_count / total_count * 100, 2) if total_count > 0 else 0.0
        }
    
    def _detect_suspicious_fields(self, df: pd.DataFrame, field_stats: Dict[str, Dict]) -> List[Dict[str, Any]]:
        """Выявление полей с подозрительными значениями."""
        suspicious_fields = []
        
        for field, stats in field_stats.items():
            if not stats['present']:
                continue
            
            # Проверка на высокий процент пропущенных значений
            if stats['missing_percentage'] >= self.CRITICAL_MISSING_THRESHOLD * 100:
                suspicious_fields.append({
                    'field': field,
                    'issue': 'critical_missing',
                    'percentage': stats['missing_percentage'],
                    'description': f'Критически высокий процент пропущенных значений: {stats["missing_percentage"]:.1f}%'
                })
            elif stats['missing_percentage'] >= self.HIGH_MISSING_THRESHOLD * 100:
                suspicious_fields.append({
                    'field': field,
                    'issue': 'high_missing',
                    'percentage': stats['missing_percentage'],
                    'description': f'Высокий процент пропущенных значений: {stats["missing_percentage"]:.1f}%'
                })
            
            # Проверка на подозрительные значения
            if stats['suspicious_count'] > 0:
                suspicious_percentage = stats['suspicious_percentage']
                if suspicious_percentage > 10:  # Более 10% подозрительных значений
                    suspicious_fields.append({
                        'field': field,
                        'issue': 'suspicious_values',
                        'percentage': suspicious_percentage,
                        'description': f'Подозрительные значения: {suspicious_percentage:.1f}% записей вне допустимого диапазона'
                    })
            
            # Проверка на недостаточное количество уникальных значений
            if stats['unique_values'] < 2 and stats['non_null_count'] > 10:
                suspicious_fields.append({
                    'field': field,
                    'issue': 'low_diversity',
                    'unique_values': stats['unique_values'],
                    'description': f'Низкое разнообразие значений: только {stats["unique_values"]} уникальных значений'
                })
        
        return suspicious_fields
    
    def _identify_critical_issues(self, missing_fields: List[str], field_stats: Dict[str, Dict]) -> List[Dict[str, Any]]:
        """Определение критических проблем с данными."""
        critical_issues = []
        
        # Критически важные поля, которые должны присутствовать
        critical_fields = [
            'timestamp', 'actual_roll', 'actual_pitch', 'actual_yaw',
            'target_roll', 'target_pitch', 'target_yaw'
        ]
        
        for field in critical_fields:
            if field in missing_fields:
                critical_issues.append({
                    'field': field,
                    'issue': 'missing_critical_field',
                    'description': f'Отсутствует критически важное поле: {field}'
                })
            elif field in field_stats:
                stats = field_stats[field]
                if stats['missing_percentage'] >= self.CRITICAL_MISSING_THRESHOLD * 100:
                    critical_issues.append({
                        'field': field,
                        'issue': 'critical_field_low_quality',
                        'percentage': stats['missing_percentage'],
                        'description': f'Критически важное поле {field} имеет низкое качество: {stats["missing_percentage"]:.1f}% пропущенных значений'
                    })
        
        return critical_issues
    
    def _calculate_quality_summary(self, missing_fields: List[str], field_stats: Dict[str, Dict], df: pd.DataFrame) -> Dict[str, Any]:
        """Расчет сводной статистики качества данных."""
        total_expected = len(self.EXPECTED_FIELDS)
        total_present = total_expected - len(missing_fields)
        
        # Средний процент пропущенных значений
        missing_percentages = []
        for stats in field_stats.values():
            missing_percentages.append(stats['missing_percentage'])
        
        avg_missing_percentage = sum(missing_percentages) / len(missing_percentages) if missing_percentages else 0.0
        
        # Общее количество записей
        total_records = len(df) if df is not None else 0
        
        # Количество полей с проблемами
        problematic_fields = 0
        for stats in field_stats.values():
            if stats['missing_percentage'] >= self.MEDIUM_MISSING_THRESHOLD * 100:
                problematic_fields += 1
        
        return {
            'total_expected_fields': total_expected,
            'total_present_fields': total_present,
            'coverage_percentage': round(total_present / total_expected * 100, 2) if total_expected > 0 else 0.0,
            'average_missing_percentage': round(avg_missing_percentage, 2),
            'total_records': total_records,
            'problematic_fields': problematic_fields,
            'data_quality_score': self._calculate_quality_score(missing_fields, field_stats)
        }
    
    def _calculate_quality_score(self, missing_fields: List[str], field_stats: Dict[str, Dict]) -> float:
        """Расчет общего показателя качества данных (0-100)."""
        # Штраф за отсутствующие поля
        missing_penalty = len(missing_fields) * 5  # 5 баллов за каждое отсутствующее поле
        
        # Штраф за пропущенные значения
        missing_value_penalty = 0
        for stats in field_stats.values():
            missing_percentage = stats['missing_percentage']
            if missing_percentage >= 70:
                missing_value_penalty += 10
            elif missing_percentage >= 50:
                missing_value_penalty += 7
            elif missing_percentage >= 30:
                missing_value_penalty += 5
            elif missing_percentage >= 10:
                missing_value_penalty += 2
        
        # Максимальный штраф
        max_penalty = len(self.EXPECTED_FIELDS) * 10
        
        # Расчет итогового балла
        total_penalty = missing_penalty + missing_value_penalty
        quality_score = max(0, 100 - (total_penalty / max_penalty * 100)) if max_penalty > 0 else 100
        
        return round(quality_score, 1)
    
    def _log_results(self, results: Dict[str, Any], log_level: str = "info") -> None:
        """Вывод результатов анализа в лог."""
        log_func = getattr(self.logger, log_level, self.logger.info)
        
        summary = results['quality_summary']
        log_func("=" * 80)
        log_func("АНАЛИЗ НЕДОСТАЮЩИХ ПОЛЕЙ ДАННЫХ")
        log_func("=" * 80)
        
        log_func(f"Всего записей: {summary['total_records']}")
        log_func(f"Ожидаемых полей: {summary['total_expected_fields']}")
        log_func(f"Присутствующих полей: {summary['total_present_fields']} ({summary['coverage_percentage']}%)")
        log_func(f"Средний процент пропущенных значений: {summary['average_missing_percentage']}%")
        log_func(f"Оценка качества данных: {summary['data_quality_score']}/100")
        
        # Отсутствующие поля
        missing_fields = results['missing_fields']
        if missing_fields:
            log_func("")
            log_func("ОТСУТСТВУЮЩИЕ ПОЛЯ:")
            for i, field in enumerate(missing_fields[:20], 1):  # Показываем первые 20
                log_func(f"  {i}. {field}")
            if len(missing_fields) > 20:
                log_func(f"  ... и еще {len(missing_fields) - 20} полей")
        
        # Критические проблемы
        critical_issues = results['critical_issues']
        if critical_issues:
            log_func("")
            log_func("КРИТИЧЕСКИЕ ПРОБЛЕМЫ:")
            for issue in critical_issues:
                log_func(f"  ⚠️  {issue['description']}")
        
        # Подозрительные поля
        suspicious_fields = results['suspicious_fields']
        if suspicious_fields:
            log_func("")
            log_func("ПОДОЗРИТЕЛЬНЫЕ ПОЛЯ:")
            for field_info in suspicious_fields[:10]:  # Показываем первые 10
                log_func(f"  ⚠️  {field_info['field']}: {field_info['description']}")
            if len(suspicious_fields) > 10:
                log_func(f"  ... и еще {len(suspicious_fields) - 10} подозрительных полей")
        
        # Детальная статистика по полям с наибольшим процентом пропущенных значений
        field_stats = results['field_statistics']
        if field_stats:
            log_func("")
            log_func("ПОЛЯ С НАИБОЛЬШИМ ПРОЦЕНТОМ ПРОПУЩЕННЫХ ЗНАЧЕНИЙ:")
            
            # Сортируем поля по проценту пропущенных значений
            sorted_fields = sorted(
                field_stats.items(),
                key=lambda x: x[1]['missing_percentage'],
                reverse=True
            )
            
            for field, stats in sorted_fields[:10]:  # Показываем топ-10
                if stats['missing_percentage'] > 0:
                    log_func(f"  {field}: {stats['missing_percentage']}% пропущено "
                            f"({stats['non_null_count']}/{stats['total_count']} записей)")
        
        log_func("=" * 80)
        log_func("АНАЛИЗ ЗАВЕРШЕН")
        log_func("=" * 80)
    
    def _log(self, message: str, level: str = "info") -> None:
        """Вспомогательный метод для логирования."""
        log_func = getattr(self.logger, level, self.logger.info)
        log_func(message)
    
    def _empty_result(self) -> Dict[str, Any]:
        """Возвращает пустой результат анализа."""
        return {
            'total_fields': 0,
            'expected_fields': len(self.EXPECTED_FIELDS),
            'missing_fields': self.EXPECTED_FIELDS.copy(),
            'present_fields': [],
            'field_statistics': {},
            'quality_summary': {
                'total_expected_fields': len(self.EXPECTED_FIELDS),
                'total_present_fields': 0,
                'coverage_percentage': 0.0,
                'average_missing_percentage': 100.0,
                'total_records': 0,
                'problematic_fields': 0,
                'data_quality_score': 0.0
            },
            'suspicious_fields': [],
            'critical_issues': []
        }


# Утилитарная функция для быстрого использования
def analyze_missing_fields(df: pd.DataFrame, logger_instance: Optional[logging.Logger] = None) -> Dict[str, Any]:
    """
    Быстрый анализ недостающих полей.
    
    Args:
        df: DataFrame с данными для анализа.
        logger_instance: Экземпляр логгера.
    
    Returns:
        Результаты анализа.
    """
    analyzer = MissingFieldsAnalyzer(logger_instance)
    return analyzer.analyze(df)


def log_data_quality_report(df: pd.DataFrame, logger_instance: Optional[logging.Logger] = None) -> None:
    """
    Создание и вывод отчета о качестве данных.
    
    Args:
        df: DataFrame с данными.
        logger_instance: Экземпляр логгера.
    """
    analyzer = MissingFieldsAnalyzer(logger_instance)
    analyzer.analyze(df, log_level="info")
