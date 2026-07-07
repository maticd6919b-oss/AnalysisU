"""
Проверка порогов для данных.

Определяет, какие значения выходят за допустимые пороги, выявляет аномалии
и подозрительные значения в данных логов гиростабилизатора.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Any, Optional, Callable
import logging

logger = logging.getLogger(__name__)


class ThresholdChecker:
    """Класс для проверки порогов значений данных."""
    
    # Стандартные пороги для полей гиростабилизатора
    DEFAULT_THRESHOLDS = {
        # Углы ориентации (градусы)
        'actual_roll': {'min': -180, 'max': 180, 'unit': 'deg', 'severity': 'high'},
        'actual_pitch': {'min': -180, 'max': 180, 'unit': 'deg', 'severity': 'high'},
        'actual_yaw': {'min': -180, 'max': 180, 'unit': 'deg', 'severity': 'high'},
        'target_roll': {'min': -180, 'max': 180, 'unit': 'deg', 'severity': 'high'},
        'target_pitch': {'min': -180, 'max': 180, 'unit': 'deg', 'severity': 'high'},
        'target_yaw': {'min': -180, 'max': 180, 'unit': 'deg', 'severity': 'high'},
        'tracking_error_roll': {'min': -90, 'max': 90, 'unit': 'deg', 'severity': 'medium'},
        'tracking_error_pitch': {'min': -90, 'max': 90, 'unit': 'deg', 'severity': 'medium'},
        'tracking_error_yaw': {'min': -90, 'max': 90, 'unit': 'deg', 'severity': 'medium'},
        
        # Угловые скорости (градусы/секунду)
        'gyro_x': {'min': -2000, 'max': 2000, 'unit': 'deg/s', 'severity': 'high'},
        'gyro_y': {'min': -2000, 'max': 2000, 'unit': 'deg/s', 'severity': 'high'},
        'gyro_z': {'min': -2000, 'max': 2000, 'unit': 'deg/s', 'severity': 'high'},
        
        # Ускорения (g)
        'acc_x': {'min': -20, 'max': 20, 'unit': 'g', 'severity': 'medium'},
        'acc_y': {'min': -20, 'max': 20, 'unit': 'g', 'severity': 'medium'},
        'acc_z': {'min': -20, 'max': 20, 'unit': 'g', 'severity': 'medium'},
        
        # ШИМ сигналы (микросекунды)
        'pwm_roll': {'min': 1000, 'max': 2000, 'unit': 'us', 'severity': 'high'},
        'pwm_pitch': {'min': 1000, 'max': 2000, 'unit': 'us', 'severity': 'high'},
        'pwm_yaw': {'min': 1000, 'max': 2000, 'unit': 'us', 'severity': 'high'},
        'pwm_throttle': {'min': 1000, 'max': 2000, 'unit': 'us', 'severity': 'high'},
        
        # Напряжение батареи
        'battery_voltage': {'min': 3.0, 'max': 16.8, 'unit': 'V', 'severity': 'critical'},
        
        # Смещения трекера
        'tracker_offset_x_deg': {'min': -45, 'max': 45, 'unit': 'deg', 'severity': 'medium'},
        'tracker_offset_y_deg': {'min': -45, 'max': 45, 'unit': 'deg', 'severity': 'medium'},
        
        # Форсинги
        'forcing_feedforward': {'min': -1000, 'max': 1000, 'unit': 'unit', 'severity': 'low'},
        'forcing_integral': {'min': -1000, 'max': 1000, 'unit': 'unit', 'severity': 'low'},
        'forcing_sum': {'min': -2000, 'max': 2000, 'unit': 'unit', 'severity': 'medium'},
        'forcing_proportional': {'min': -1000, 'max': 1000, 'unit': 'unit', 'severity': 'low'},
        'forcing_derivative': {'min': -1000, 'max': 1000, 'unit': 'unit', 'severity': 'low'},
        'forcing_total': {'min': -3000, 'max': 3000, 'unit': 'unit', 'severity': 'medium'},
        
        # Временные метки
        'timestamp': {'min': 0, 'max': 1e9, 'unit': 's', 'severity': 'critical'},
    }
    
    # Пороги для статистических аномалий (в стандартных отклонениях)
    STATISTICAL_THRESHOLDS = {
        'z_score_threshold': 3.0,      # Значения за пределами 3 стандартных отклонений
        'iqr_multiplier': 1.5,         # Множитель для межквартильного размаха
        'percentile_low': 0.01,        # Нижний 1% процентиль
        'percentile_high': 0.99,       # Верхний 99% процентиль
    }
    
    def __init__(self, custom_thresholds: Optional[Dict] = None):
        """
        Инициализация проверки порогов.
        
        Args:
            custom_thresholds: Пользовательские пороги для полей.
        """
        self.thresholds = self.DEFAULT_THRESHOLDS.copy()
        if custom_thresholds:
            self.thresholds.update(custom_thresholds)
    
    def check_all(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Проверка всех полей на соответствие порогам.
        
        Args:
            df: DataFrame с данными.
        
        Returns:
            Результаты проверки порогов.
        """
        if df is None or df.empty:
            logger.warning("DataFrame пуст или None, проверка порогов невозможна")
            return self._empty_result()
        
        results = {
            'threshold_violations': [],
            'statistical_anomalies': [],
            'field_summary': {},
            'overall_summary': {
                'total_checks': 0,
                'passed_checks': 0,
                'failed_checks': 0,
                'violation_percentage': 0.0
            }
        }
        
        total_checks = 0
        passed_checks = 0
        
        # Проверка порогов для каждого поля
        for field in df.columns:
            if field in self.thresholds:
                threshold_info = self.thresholds[field]
                violations = self._check_field_thresholds(df, field, threshold_info)
                
                if violations:
                    results['threshold_violations'].extend(violations)
                    failed_count = len(violations)
                    passed_count = len(df[field].dropna()) - failed_count
                else:
                    failed_count = 0
                    passed_count = len(df[field].dropna())
                
                total_checks += len(df[field].dropna())
                passed_checks += passed_count
                
                # Сводка по полю
                results['field_summary'][field] = {
                    'total_values': len(df[field].dropna()),
                    'passed_values': passed_count,
                    'failed_values': failed_count,
                    'pass_percentage': (passed_count / len(df[field].dropna()) * 100) if len(df[field].dropna()) > 0 else 100.0,
                    'threshold_info': threshold_info
                }
        
        # Поиск статистических аномалий
        statistical_anomalies = self._detect_statistical_anomalies(df)
        results['statistical_anomalies'] = statistical_anomalies
        
        # Общая сводка
        failed_checks = total_checks - passed_checks
        violation_percentage = (failed_checks / total_checks * 100) if total_checks > 0 else 0.0
        
        results['overall_summary'] = {
            'total_checks': total_checks,
            'passed_checks': passed_checks,
            'failed_checks': failed_checks,
            'violation_percentage': round(violation_percentage, 2)
        }
        
        # Логирование результатов
        self._log_results(results)
        
        return results
    
    def _check_field_thresholds(self, df: pd.DataFrame, field: str, 
                               threshold_info: Dict) -> List[Dict[str, Any]]:
        """Проверка порогов для конкретного поля."""
        if field not in df.columns:
            return []
        
        series = df[field].dropna()
        if series.empty:
            return []
        
        min_val = threshold_info.get('min')
        max_val = threshold_info.get('max')
        unit = threshold_info.get('unit', '')
        severity = threshold_info.get('severity', 'medium')
        
        violations = []
        
        # Проверка минимального порога
        if min_val is not None:
            below_min = series[series < min_val]
            for idx, value in below_min.items():
                violations.append({
                    'field': field,
                    'value': float(value),
                    'threshold_type': 'min',
                    'threshold_value': min_val,
                    'deviation': float(value - min_val),
                    'unit': unit,
                    'severity': severity,
                    'index': idx,
                    'description': f'Значение {value:.2f}{unit} ниже минимального порога {min_val}{unit}'
                })
        
        # Проверка максимального порога
        if max_val is not None:
            above_max = series[series > max_val]
            for idx, value in above_max.items():
                violations.append({
                    'field': field,
                    'value': float(value),
                    'threshold_type': 'max',
                    'threshold_value': max_val,
                    'deviation': float(value - max_val),
                    'unit': unit,
                    'severity': severity,
                    'index': idx,
                    'description': f'Значение {value:.2f}{unit} выше максимального порога {max_val}{unit}'
                })
        
        return violations
    
    def _detect_statistical_anomalies(self, df: pd.DataFrame) -> List[Dict[str, Any]]:
        """Обнаружение статистических аномалий в данных."""
        anomalies = []
        
        numeric_columns = df.select_dtypes(include=[np.number]).columns
        
        for field in numeric_columns:
            if field not in df.columns or df[field].dropna().empty:
                continue
            
            series = df[field].dropna()
            
            # Метод Z-оценки
            z_score_anomalies = self._detect_z_score_anomalies(series, field)
            anomalies.extend(z_score_anomalies)
            
            # Метод межквартильного размаха (IQR)
            iqr_anomalies = self._detect_iqr_anomalies(series, field)
            anomalies.extend(iqr_anomalies)
            
            # Метод процентилей
            percentile_anomalies = self._detect_percentile_anomalies(series, field)
            anomalies.extend(percentile_anomalies)
        
        return anomalies
    
    def _detect_z_score_anomalies(self, series: pd.Series, field: str) -> List[Dict[str, Any]]:
        """Обнаружение аномалий с помощью Z-оценки."""
        if len(series) < 10:  # Недостаточно данных для статистического анализа
            return []
        
        mean = series.mean()
        std = series.std()
        
        if std == 0:  # Все значения одинаковые
            return []
        
        z_scores = (series - mean) / std
        threshold = self.STATISTICAL_THRESHOLDS['z_score_threshold']
        
        anomalies = []
        for idx, z_score in z_scores.items():
            if abs(z_score) > threshold:
                value = series[idx]
                anomalies.append({
                    'field': field,
                    'value': float(value),
                    'method': 'z_score',
                    'z_score': float(z_score),
                    'threshold': threshold,
                    'mean': float(mean),
                    'std': float(std),
                    'index': idx,
                    'description': f'Z-оценка {z_score:.2f} превышает порог ±{threshold} (значение: {value:.2f})'
                })
        
        return anomalies
    
    def _detect_iqr_anomalies(self, series: pd.Series, field: str) -> List[Dict[str, Any]]:
        """Обнаружение аномалий с помощью межквартильного размаха."""
        if len(series) < 10:
            return []
        
        q1 = series.quantile(0.25)
        q3 = series.quantile(0.75)
        iqr = q3 - q1
        
        if iqr == 0:
            return []
        
        multiplier = self.STATISTICAL_THRESHOLDS['iqr_multiplier']
        lower_bound = q1 - multiplier * iqr
        upper_bound = q3 + multiplier * iqr
        
        anomalies = []
        for idx, value in series.items():
            if value < lower_bound or value > upper_bound:
                anomalies.append({
                    'field': field,
                    'value': float(value),
                    'method': 'iqr',
                    'lower_bound': float(lower_bound),
                    'upper_bound': float(upper_bound),
                    'q1': float(q1),
                    'q3': float(q3),
                    'iqr': float(iqr),
                    'index': idx,
                    'description': f'Значение {value:.2f} выходит за границы IQR [{lower_bound:.2f}, {upper_bound:.2f}]'
                })
        
        return anomalies
    
    def _detect_percentile_anomalies(self, series: pd.Series, field: str) -> List[Dict[str, Any]]:
        """Обнаружение аномалий с помощью процентилей."""
        if len(series) < 100:  # Нужно достаточно данных для процентилей
            return []
        
        low_percentile = self.STATISTICAL_THRESHOLDS['percentile_low']
        high_percentile = self.STATISTICAL_THRESHOLDS['percentile_high']
        
        lower_bound = series.quantile(low_percentile)
        upper_bound = series.quantile(high_percentile)
        
        anomalies = []
        for idx, value in series.items():
            if value < lower_bound or value > upper_bound:
                anomalies.append({
                    'field': field,
                    'value': float(value),
                    'method': 'percentile',
                    'lower_bound': float(lower_bound),
                    'upper_bound': float(upper_bound),
                    'percentile_low': low_percentile,
                    'percentile_high': high_percentile,
                    'index': idx,
                    'description': f'Значение {value:.2f} выходит за {low_percentile*100:.0f}-{high_percentile*100:.0f} процентили'
                })
        
        return anomalies
    
    def _log_results(self, results: Dict[str, Any]) -> None:
        """Логирование результатов проверки порогов."""
        summary = results['overall_summary']
        violations = results['threshold_violations']
        anomalies = results['statistical_anomalies']
        
        logger.info("=" * 80)
        logger.info("ПРОВЕРКА ПОРОГОВ ЗНАЧЕНИЙ ДАННЫХ")
        logger.info("=" * 80)
        
        logger.info(f"Всего проверок: {summary['total_checks']}")
        logger.info(f"Успешных проверок: {summary['passed_checks']} ({100 - summary['violation_percentage']:.1f}%)")
        logger.info(f"Нарушений порогов: {summary['failed_checks']} ({summary['violation_percentage']:.1f}%)")
        
        # Группировка нарушений по серьезности
        severity_counts = {'critical': 0, 'high': 0, 'medium': 0, 'low': 0}
        for violation in violations:
            severity = violation.get('severity', 'medium')
            if severity in severity_counts:
                severity_counts[severity] += 1
        
        logger.info("")
        logger.info("НАРУШЕНИЯ ПО СЕРЬЕЗНОСТИ:")
        for severity, count in severity_counts.items():
            if count > 0:
                logger.info(f"  {severity.upper()}: {count} нарушений")
        
        # Топ-5 полей с наибольшим количеством нарушений
        if violations:
            logger.info("")
            logger.info("ТОП-5 ПОЛЕЙ С НАИБОЛЬШИМ КОЛИЧЕСТВОМ НАРУШЕНИЙ:")
            
            field_violations = {}
            for violation in violations:
                field = violation['field']
                field_violations[field] = field_violations.get(field, 0) + 1
            
            sorted_fields = sorted(field_violations.items(), key=lambda x: x[1], reverse=True)
            for field, count in sorted_fields[:5]:
                logger.info(f"  {field}: {count} нарушений")
        
        # Статистические аномалии
        if anomalies:
            logger.info("")
            logger.info(f"СТАТИСТИЧЕСКИЕ АНОМАЛИИ: {len(anomalies)} обнаружено")
            
            # Группировка по методу обнаружения
            method_counts = {}
            for anomaly in anomalies:
                method = anomaly['method']
                method_counts[method] = method_counts.get(method, 0) + 1
            
            for method, count in method_counts.items():
                logger.info(f"  {method}: {count} аномалий")
        
        logger.info("=" * 80)
        logger.info("ПРОВЕРКА ПОРОГОВ ЗАВЕРШЕНА")
        logger.info("=" * 80)
    
    def _empty_result(self) -> Dict[str, Any]:
        """Возвращает пустой результат проверки."""
        return {
            'threshold_violations': [],
            'statistical_anomalies': [],
            'field_summary': {},
            'overall_summary': {
                'total_checks': 0,
                'passed_checks': 0,
                'failed_checks': 0,
                'violation_percentage': 0.0
            }
        }


# Утилитарные функции
def check_thresholds(df: pd.DataFrame, custom_thresholds: Optional[Dict] = None) -> Dict[str, Any]:
    """
    Быстрая проверка порогов значений.
    
    Args:
        df: DataFrame с данными.
        custom_thresholds: Пользовательские пороги.
    
    Returns:
        Результаты проверки.
    """
    checker = ThresholdChecker(custom_thresholds)
    return checker.check_all(df)


def get_critical_violations(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """
    Получение критических нарушений порогов.
    
    Args:
        df: DataFrame с данными.
    
    Returns:
        Список критических нарушений.
    """
    results = check_thresholds(df)
    critical_violations = []
    
    for violation in results['threshold_violations']:
        if violation.get('severity') == 'critical':
            critical_violations.append(violation)
    
    return critical_violations


def log_threshold_report(df: pd.DataFrame) -> None:
    """
    Создание и вывод отчета о проверке порогов.
    
    Args:
        df: DataFrame с данными.
    """
    checker = ThresholdChecker()
    checker.check_all(df)