"""
Метрики качества данных.

Определяет различные метрики для оценки качества данных логов гиростабилизатора,
включая полноту, согласованность, точность и своевременность.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Any, Optional
import logging

logger = logging.getLogger(__name__)


class DataQualityMetrics:
    """Класс для расчета метрик качества данных."""
    
    def __init__(self):
        """Инициализация метрик качества."""
        self.metrics = {}
    
    def calculate_all(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Расчет всех метрик качества данных.
        
        Args:
            df: DataFrame с данными.
        
        Returns:
            Словарь со всеми метриками качества.
        """
        if df is None or df.empty:
            logger.warning("DataFrame пуст или None, невозможно рассчитать метрики")
            return self._empty_metrics()
        
        metrics = {}
        
        # Основные метрики полноты
        metrics['completeness'] = self.calculate_completeness(df)
        
        # Метрики согласованности
        metrics['consistency'] = self.calculate_consistency(df)
        
        # Метрики точности
        metrics['accuracy'] = self.calculate_accuracy(df)
        
        # Метрики своевременности
        metrics['timeliness'] = self.calculate_timeliness(df)
        
        # Метрики уникальности
        metrics['uniqueness'] = self.calculate_uniqueness(df)
        
        # Метрики валидности
        metrics['validity'] = self.calculate_validity(df)
        
        # Общая оценка качества
        metrics['overall_score'] = self.calculate_overall_score(metrics)
        
        self.metrics = metrics
        return metrics
    
    def calculate_completeness(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Расчет метрик полноты данных.
        
        Args:
            df: DataFrame с данными.
        
        Returns:
            Метрики полноты.
        """
        if df is None or df.empty:
            return {
                'record_completeness': 0.0,
                'field_completeness': 0.0,
                'null_count': 0,
                'null_percentage': 100.0,
                'completeness_score': 0.0
            }
        
        total_records = len(df)
        total_fields = len(df.columns)
        
        # Подсчет null значений
        null_counts = df.isnull().sum()
        total_nulls = null_counts.sum()
        
        # Полнота на уровне записей
        complete_records = df.notnull().all(axis=1).sum()
        record_completeness = complete_records / total_records if total_records > 0 else 0.0
        
        # Полнота на уровне полей
        complete_fields = (null_counts == 0).sum()
        field_completeness = complete_fields / total_fields if total_fields > 0 else 0.0
        
        # Общий процент null значений
        total_cells = total_records * total_fields
        null_percentage = (total_nulls / total_cells * 100) if total_cells > 0 else 100.0
        
        # Оценка полноты (0-100)
        completeness_score = 100 - min(null_percentage, 100)
        
        return {
            'record_completeness': round(record_completeness * 100, 2),
            'field_completeness': round(field_completeness * 100, 2),
            'null_count': int(total_nulls),
            'null_percentage': round(null_percentage, 2),
            'completeness_score': round(completeness_score, 1)
        }
    
    def calculate_consistency(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Расчет метрик согласованности данных.
        
        Args:
            df: DataFrame с данными.
        
        Returns:
            Метрики согласованности.
        """
        if df is None or df.empty:
            return {
                'data_type_consistency': 0.0,
                'value_range_consistency': 0.0,
                'logical_consistency': 0.0,
                'consistency_score': 0.0
            }
        
        # Согласованность типов данных
        type_consistencies = []
        for column in df.columns:
            if df[column].notna().any():
                # Проверяем, все ли значения одного типа
                sample_type = type(df[column].dropna().iloc[0])
                same_type_count = df[column].apply(lambda x: type(x) == sample_type if pd.notna(x) else True).sum()
                type_consistency = same_type_count / len(df[column]) if len(df[column]) > 0 else 1.0
                type_consistencies.append(type_consistency)
        
        data_type_consistency = np.mean(type_consistencies) if type_consistencies else 1.0
        
        # Согласованность диапазонов значений (для числовых полей)
        range_consistencies = []
        numeric_columns = df.select_dtypes(include=[np.number]).columns
        
        for column in numeric_columns:
            if df[column].notna().any():
                values = df[column].dropna()
                if len(values) > 1:
                    # Проверяем, находятся ли значения в разумном диапазоне
                    # (отсутствие выбросов, которые могут указывать на ошибку)
                    q1 = values.quantile(0.25)
                    q3 = values.quantile(0.75)
                    iqr = q3 - q1
                    lower_bound = q1 - 1.5 * iqr
                    upper_bound = q3 + 1.5 * iqr
                    
                    in_range = ((values >= lower_bound) & (values <= upper_bound)).sum()
                    range_consistency = in_range / len(values) if len(values) > 0 else 1.0
                    range_consistencies.append(range_consistency)
        
        value_range_consistency = np.mean(range_consistencies) if range_consistencies else 1.0
        
        # Логическая согласованность (проверка зависимостей между полями)
        logical_consistency = self._check_logical_consistency(df)
        
        # Общая оценка согласованности
        consistency_score = (data_type_consistency * 0.4 + 
                           value_range_consistency * 0.4 + 
                           logical_consistency * 0.2) * 100
        
        return {
            'data_type_consistency': round(data_type_consistency * 100, 2),
            'value_range_consistency': round(value_range_consistency * 100, 2),
            'logical_consistency': round(logical_consistency * 100, 2),
            'consistency_score': round(consistency_score, 1)
        }
    
    def _check_logical_consistency(self, df: pd.DataFrame) -> float:
        """Проверка логической согласованности данных."""
        if df is None or df.empty:
            return 1.0
        
        checks = []
        
        # Проверка 1: Углы должны быть в диапазоне [-180, 180]
        angle_columns = [col for col in df.columns if any(angle in col for angle in ['roll', 'pitch', 'yaw'])]
        for col in angle_columns:
            if col in df.columns and pd.api.types.is_numeric_dtype(df[col]):
                valid = df[col].dropna().between(-180, 180)
                if not valid.empty:
                    consistency = valid.sum() / len(valid)
                    checks.append(consistency)
        
        # Проверка 2: Временные метки должны монотонно возрастать
        if 'timestamp' in df.columns and pd.api.types.is_numeric_dtype(df['timestamp']):
            timestamps = df['timestamp'].dropna()
            if len(timestamps) > 1:
                monotonic = (timestamps.diff().dropna() >= 0).all()
                checks.append(1.0 if monotonic else 0.5)
        
        # Проверка 3: Некоторые поля не могут быть одновременно NaN
        # (например, если есть actual_roll, должен быть и target_roll)
        required_pairs = [
            ('actual_roll', 'target_roll'),
            ('actual_pitch', 'target_pitch'),
            ('actual_yaw', 'target_yaw'),
        ]
        
        for field1, field2 in required_pairs:
            if field1 in df.columns and field2 in df.columns:
                both_present = df[field1].notna() & df[field2].notna()
                both_missing = df[field1].isna() & df[field2].isna()
                either_present = df[field1].notna() | df[field2].notna()
                
                if either_present.any():
                    consistency = (both_present.sum() + both_missing.sum()) / len(df)
                    checks.append(consistency)
        
        return np.mean(checks) if checks else 1.0
    
    def calculate_accuracy(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Расчет метрик точности данных.
        
        Args:
            df: DataFrame с данными.
        
        Returns:
            Метрики точности.
        """
        if df is None or df.empty:
            return {
                'value_accuracy': 0.0,
                'format_accuracy': 0.0,
                'precision': 0.0,
                'accuracy_score': 0.0
            }
        
        # Точность значений (проверка на физическую реалистичность)
        value_accuracies = []
        
        # Проверка диапазонов для известных полей
        field_ranges = {
            'actual_roll': (-180, 180),
            'actual_pitch': (-180, 180),
            'actual_yaw': (-180, 180),
            'gyro_x': (-2000, 2000),
            'gyro_y': (-2000, 2000),
            'gyro_z': (-2000, 2000),
            'acc_x': (-20, 20),
            'acc_y': (-20, 20),
            'acc_z': (-20, 20),
            'battery_voltage': (3.0, 16.8),
            'pwm_roll': (1000, 2000),
            'pwm_pitch': (1000, 2000),
            'pwm_yaw': (1000, 2000),
            'pwm_throttle': (1000, 2000),
        }
        
        for field, (min_val, max_val) in field_ranges.items():
            if field in df.columns and pd.api.types.is_numeric_dtype(df[field]):
                values = df[field].dropna()
                if not values.empty:
                    in_range = values.between(min_val, max_val)
                    accuracy = in_range.sum() / len(values)
                    value_accuracies.append(accuracy)
        
        value_accuracy = np.mean(value_accuracies) if value_accuracies else 1.0
        
        # Точность формата (проверка корректности формата данных)
        format_accuracies = []
        
        # Проверка формата временных меток (должны быть числа)
        if 'timestamp' in df.columns:
            if pd.api.types.is_numeric_dtype(df['timestamp']):
                format_accuracies.append(1.0)
            else:
                # Попробуем преобразовать в числа
                try:
                    pd.to_numeric(df['timestamp'], errors='coerce')
                    numeric_count = pd.to_numeric(df['timestamp'], errors='coerce').notna().sum()
                    format_accuracy = numeric_count / len(df['timestamp']) if len(df['timestamp']) > 0 else 0.0
                    format_accuracies.append(format_accuracy)
                except:
                    format_accuracies.append(0.0)
        
        format_accuracy = np.mean(format_accuracies) if format_accuracies else 1.0
        
        # Точность (precision) числовых данных
        precisions = []
        numeric_columns = df.select_dtypes(include=[np.number]).columns
        
        for column in numeric_columns:
            if df[column].notna().any():
                # Для целых чисел precision = 1.0
                if pd.api.types.is_integer_dtype(df[column]):
                    precisions.append(1.0)
                else:
                    # Для дробных чисел оцениваем количество значащих цифр
                    values = df[column].dropna().abs()
                    if not values.empty:
                        # Эвристика: если значения большие, precision ниже
                        avg_value = values.mean()
                        if avg_value > 0:
                            # Чем больше значение, тем ниже precision
                            precision = min(1.0, 10.0 / np.log10(avg_value + 1))
                            precisions.append(precision)
        
        precision = np.mean(precisions) if precisions else 1.0
        
        # Общая оценка точности
        accuracy_score = (value_accuracy * 0.5 + format_accuracy * 0.3 + precision * 0.2) * 100
        
        return {
            'value_accuracy': round(value_accuracy * 100, 2),
            'format_accuracy': round(format_accuracy * 100, 2),
            'precision': round(precision * 100, 2),
            'accuracy_score': round(accuracy_score, 1)
        }
    
    def calculate_timeliness(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Расчет метрик своевременности данных.
        
        Args:
            df: DataFrame с данными.
        
        Returns:
            Метрики своевременности.
        """
        if df is None or df.empty or 'timestamp' not in df.columns:
            return {
                'data_freshness': 0.0,
                'update_frequency': 0.0,
                'latency': 0.0,
                'timeliness_score': 0.0
            }
        
        timestamps = df['timestamp'].dropna()
        if len(timestamps) < 2:
            return {
                'data_freshness': 100.0,
                'update_frequency': 0.0,
                'latency': 0.0,
                'timeliness_score': 50.0
            }
        
        # Свежесть данных (относительно последней временной метки)
        max_timestamp = timestamps.max()
        min_timestamp = timestamps.min()
        time_range = max_timestamp - min_timestamp
        
        # Частота обновления
        time_diffs = timestamps.diff().dropna()
        if len(time_diffs) > 0:
            avg_update_interval = time_diffs.mean()
            update_frequency = 1.0 / avg_update_interval if avg_update_interval > 0 else 0.0
        else:
            update_frequency = 0.0
        
        # Задержка (латентность) - равномерность временных интервалов
        if len(time_diffs) > 1:
            latency_variance = time_diffs.var() / (time_diffs.mean() ** 2) if time_diffs.mean() > 0 else 1.0
            latency = 1.0 / (1.0 + latency_variance)  # Чем меньше дисперсия, тем лучше
        else:
            latency = 1.0
        
        # Оценка своевременности
        # Для логов гиростабилизатора важна высокая частота обновления
        if update_frequency > 10:  # Более 10 Гц
            timeliness_score = 100.0
        elif update_frequency > 1:  # 1-10 Гц
            timeliness_score = 80.0 + (update_frequency - 1) * 2.0
        elif update_frequency > 0.1:  # 0.1-1 Гц
            timeliness_score = 50.0 + (update_frequency - 0.1) * 30.0
        else:
            timeliness_score = update_frequency * 500.0  # Линейная шкала для очень низких частот
        
        timeliness_score = min(100.0, max(0.0, timeliness_score * latency))
        
        return {
            'data_freshness': round(time_range, 2),
            'update_frequency': round(update_frequency, 2),
            'latency': round(latency * 100, 2),
            'timeliness_score': round(timeliness_score, 1)
        }
    
    def calculate_uniqueness(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Расчет метрик уникальности данных.
        
        Args:
            df: DataFrame с данными.
        
        Returns:
            Метрики уникальности.
        """
        if df is None or df.empty:
            return {
                'duplicate_records': 0,
                'duplicate_percentage': 100.0,
                'unique_fields': 0,
                'uniqueness_score': 0.0
            }
        
        # Поиск дубликатов записей
        duplicate_mask = df.duplicated()
        duplicate_count = duplicate_mask.sum()
        duplicate_percentage = (duplicate_count / len(df)) * 100 if len(df) > 0 else 100.0
        
        # Уникальность полей (сколько полей имеют уникальные значения)
        unique_field_counts = []
        for column in df.columns:
            if df[column].notna().any():
                unique_ratio = df[column].nunique() / len(df[column].dropna())
                unique_field_counts.append(unique_ratio)
        
        avg_unique_ratio = np.mean(unique_field_counts) if unique_field_counts else 0.0
        
        # Оценка уникальности
        uniqueness_score = 100.0 * (1.0 - duplicate_percentage / 100.0) * 0.7 + 100.0 * avg_unique_ratio * 0.3
        
        return {
            'duplicate_records': int(duplicate_count),
            'duplicate_percentage': round(duplicate_percentage, 2),
            'unique_fields': len(unique_field_counts),
            'avg_unique_ratio': round(avg_unique_ratio * 100, 2),
            'uniqueness_score': round(uniqueness_score, 1)
        }
    
    def calculate_validity(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Расчет метрик валидности данных.
        
        Args:
            df: DataFrame с данными.
        
        Returns:
            Метрики валидности.
        """
        if df is None or df.empty:
            return {
                'valid_records': 0,
                'valid_percentage': 0.0,
                'invalid_fields': [],
                'validity_score': 0.0
            }
        
        # Проверка валидности для каждого поля
        valid_counts = []
        invalid_fields = []
        
        # Правила валидности для известных полей
        validity_rules = {
            'timestamp': lambda x: pd.notna(x) and float(x) >= 0,
            'actual_roll': lambda x: pd.notna(x) and -180 <= float(x) <= 180,
            'actual_pitch': lambda x: pd.notna(x) and -180 <= float(x) <= 180,
            'actual_yaw': lambda x: pd.notna(x) and -180 <= float(x) <= 180,
            'battery_voltage': lambda x: pd.notna(x) and 3.0 <= float(x) <= 16.8,
        }
        
        for column in df.columns:
            if column in validity_rules:
                rule = validity_rules[column]
                valid_mask = df[column].apply(lambda x: rule(x) if pd.notna(x) else False)
                valid_count = valid_mask.sum()
                total_count = df[column].notna().sum()
                
                if total_count > 0:
                    valid_ratio = valid_count / total_count
                    valid_counts.append(valid_ratio)
                    
                    if valid_ratio < 0.8:  # Менее 80% валидных значений
                        invalid_fields.append({
                            'field': column,
                            'valid_percentage': round(valid_ratio * 100, 2),
                            'total_invalid': int(total_count - valid_count)
                        })
        
        # Для полей без специфичных правил считаем, что все не-NaN значения валидны
        for column in df.columns:
            if column not in validity_rules:
                valid_count = df[column].notna().sum()
                total_count = len(df[column])
                if total_count > 0:
                    valid_ratio = valid_count / total_count
                    valid_counts.append(valid_ratio)
        
        avg_validity = np.mean(valid_counts) if valid_counts else 0.0
        validity_score = avg_validity * 100
        
        return {
            'valid_records': int(sum([c * len(df) for c in valid_counts]) / len(valid_counts)) if valid_counts else 0,
            'valid_percentage': round(avg_validity * 100, 2),
            'invalid_fields': invalid_fields,
            'validity_score': round(validity_score, 1)
        }
    
    def calculate_overall_score(self, metrics: Dict[str, Any]) -> float:
        """
        Расчет общей оценки качества данных.
        
        Args:
            metrics: Словарь со всеми метриками.
        
        Returns:
            Общая оценка качества (0-100).
        """
        weights = {
            'completeness': 0.25,
            'consistency': 0.20,
            'accuracy': 0.20,
            'timeliness': 0.15,
            'uniqueness': 0.10,
            'validity': 0.10
        }
        
        overall_score = 0.0
        for metric_name, weight in weights.items():
            if metric_name in metrics and 'score' in metrics[metric_name]:
                score = metrics[metric_name]['score']
                overall_score += score * weight
        
        return round(overall_score, 1)
    
    def _empty_metrics(self) -> Dict[str, Any]:
        """Возвращает пустые метрики."""
        return {
            'completeness': {
                'record_completeness': 0.0,
                'field_completeness': 0.0,
                'null_count': 0,
                'null_percentage': 100.0,
                'completeness_score': 0.0
            },
            'consistency': {
                'data_type_consistency': 0.0,
                'value_range_consistency': 0.0,
                'logical_consistency': 0.0,
                'consistency_score': 0.0
            },
            'accuracy': {
                'value_accuracy': 0.0,
                'format_accuracy': 0.0,
                'precision': 0.0,
                'accuracy_score': 0.0
            },
            'timeliness': {
                'data_freshness': 0.0,
                'update_frequency': 0.0,
                'latency': 0.0,
                'timeliness_score': 0.0
            },
            'uniqueness': {
                'duplicate_records': 0,
                'duplicate_percentage': 100.0,
                'unique_fields': 0,
                'avg_unique_ratio': 0.0,
                'uniqueness_score': 0.0
            },
            'validity': {
                'valid_records': 0,
                'valid_percentage': 0.0,
                'invalid_fields': [],
                'validity_score': 0.0
            },
            'overall_score': 0.0
        }


# Утилитарные функции
def calculate_data_quality(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Быстрый расчет качества данных.
    
    Args:
        df: DataFrame с данными.
    
    Returns:
        Метрики качества данных.
    """
    metrics_calculator = DataQualityMetrics()
    return metrics_calculator.calculate_all(df)


def get_quality_summary(df: pd.DataFrame) -> str:
    """
    Получение текстового описания качества данных.
    
    Args:
        df: DataFrame с данными.
    
    Returns:
        Текстовое описание.
    """
    metrics = calculate_data_quality(df)
    overall = metrics['overall_score']
    
    if overall >= 90:
        return "Отличное качество данных"
    elif overall >= 75:
        return "Хорошее качество данных"
    elif overall >= 60:
        return "Удовлетворительное качество данных"
    elif overall >= 40:
        return "Низкое качество данных"
    else:
        return "Критически низкое качество данных"