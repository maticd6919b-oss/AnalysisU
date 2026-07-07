"""
Прослойка для обработки данных KlinLog с учётом типов сообщений.

Предоставляет методы для фильтрации данных по message_id, очистки и интерполяции,
а также для получения расширенного отчёта о качестве данных.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Any, Union
import logging
from gimbal_analyze.analysis.quality_validator import DataQualityValidator, validate_data_quality
from gimbal_analyze.analysis.calculations import filter_by_message_id, calculate_missing_fields

logger = logging.getLogger(__name__)


class KlinLogDataProcessor:
    """
    Обработчик данных KlinLog, который оборачивает адаптер и предоставляет улучшенные методы.
    
    Основные возможности:
    1. Фильтрация данных по message_id.
    2. Предоставление очищенных данных с интерполяцией пропущенных значений.
    3. Расширенный отчёт о качестве данных с разбивкой по типам сообщений.
    4. Интеграция с вычисляемыми полями с учётом фильтрации.
    """
    
    def __init__(self, adapter_or_df: Union[pd.DataFrame, Any], message_id_field: str = 'message_id'):
        """
        Инициализация процессора.
        
        Args:
            adapter_or_df: Либо DataFrame с данными KlinLog, либо адаптер, у которого есть метод get_dataframe().
            message_id_field: Имя поля, содержащего идентификатор типа сообщения.
        """
        if isinstance(adapter_or_df, pd.DataFrame):
            self.df = adapter_or_df.copy()
        elif hasattr(adapter_or_df, 'get_dataframe'):
            self.df = adapter_or_df.get_dataframe().copy()
        else:
            raise ValueError("Переданный объект должен быть DataFrame или иметь метод get_dataframe()")
        
        self.message_id_field = message_id_field
        self._message_id_stats = None
        self._quality_report = None
        
        logger.info(f"Инициализирован KlinLogDataProcessor с {len(self.df)} строками")
    
    def get_messages_by_id(self, message_id: int) -> pd.DataFrame:
        """
        Возвращает DataFrame только с указанным типом сообщений.
        
        Args:
            message_id: Идентификатор типа сообщения (например, 2 для TRACKER_OFFSET_ANGLES).
            
        Returns:
            Отфильтрованный DataFrame.
        """
        if self.message_id_field not in self.df.columns:
            logger.warning(f"Поле {self.message_id_field} отсутствует, фильтрация невозможна")
            return self.df
        
        filtered = self.df[self.df[self.message_id_field] == message_id].copy()
        logger.debug(f"Фильтрация по message_id={message_id}: {len(filtered)} строк из {len(self.df)}")
        return filtered
    
    def get_combined_clean(self, interpolate: bool = True, critical_fields: Optional[List[str]] = None, fillna_zero: bool = False) -> pd.DataFrame:
        """
        Возвращает объединённый DataFrame с очищенными данными.
        
        Args:
            interpolate: Выполнять ли интерполяцию пропущенных значений для критических полей.
            critical_fields: Список критических полей для интерполяции. Если None, используется стандартный список.
            fillna_zero: Заменять ли оставшиеся NaN на 0.0 для числовых полей (старая архитектура). По умолчанию False.
            
        Returns:
            Очищенный DataFrame.
        """
        df = self.df.copy()
        
        if critical_fields is None:
            critical_fields = [
                'timestamp',
                'sbgc_actual_yaw', 'sbgc_actual_pitch', 'sbgc_actual_roll',
                'IMU_ANGLE_YAW', 'IMU_ANGLE_PITCH', 'IMU_ANGLE_ROLL',
                'tracker_offset_x', 'tracker_offset_y',
                'target_angle_yaw', 'target_angle_pitch',
                'roll_pwm', 'pitch_pwm', 'yaw_pwm',
            ]
        
        # Оставляем только существующие поля
        critical_fields = [f for f in critical_fields if f in df.columns]
        
        if interpolate and critical_fields:
            # Интерполяция пропущенных значений для критических полей
            for field in critical_fields:
                if df[field].isnull().any():
                    # Линейная интерполяция по времени
                    if 'timestamp' in df.columns:
                        df[field] = df[field].interpolate(method='linear', limit_direction='both')
                    else:
                        df[field] = df[field].interpolate(method='linear', limit_direction='both')
                    logger.debug(f"Интерполировано поле {field}: {df[field].isnull().sum()} пропусков осталось")
        
        # Замена оставшихся NaN на 0.0 для числовых полей (совместимость с существующим кодом)
        # Только если явно указано fillna_zero=True
        if fillna_zero:
            numeric_cols = df.select_dtypes(include=[np.number]).columns
            df[numeric_cols] = df[numeric_cols].fillna(0.0)
            logger.debug(f"Замена NaN на 0.0 для числовых полей (старая архитектура)")
        else:
            logger.debug(f"NaN значения сохранены (новая архитектура)")
        
        logger.info(f"Создан очищенный DataFrame с {len(df)} строками")
        return df
    
    def get_quality_report(self, per_message_type: bool = True) -> Dict[str, Any]:
        """
        Возвращает расширенный отчёт о качестве данных.
        
        Args:
            per_message_type: Включать ли статистику по каждому типу сообщений.
            
        Returns:
            Словарь с отчётом о качестве данных.
        """
        if self._quality_report is not None and not per_message_type:
            return self._quality_report
        
        report = {}
        
        # Общая статистика
        report['total_rows'] = len(self.df)
        report['total_columns'] = len(self.df.columns)
        report['message_id_field_present'] = self.message_id_field in self.df.columns
        
        # Статистика по message_id
        if self.message_id_field in self.df.columns:
            message_counts = self.df[self.message_id_field].value_counts().to_dict()
            report['message_type_counts'] = message_counts
            report['unique_message_types'] = len(message_counts)
            
            if per_message_type:
                per_type_stats = {}
                for msg_id, count in message_counts.items():
                    msg_df = self.df[self.df[self.message_id_field] == msg_id]
                    per_type_stats[msg_id] = {
                        'count': count,
                        'columns': len(msg_df.columns),
                        'missing_ratio': msg_df.isnull().mean().mean(),
                        'numeric_columns': len(msg_df.select_dtypes(include=[np.number]).columns),
                    }
                report['per_message_type_stats'] = per_type_stats
        
        # Проверка качества данных с учётом message_id
        validator = DataQualityValidator(
            ignore_klinlog_partial=True,
            message_id_field=self.message_id_field
        )
        quality_result = validator.validate(self.df)
        report['quality_validation'] = quality_result
        
        # Статистика по критическим полям
        critical_fields = [
            'timestamp', 'tracker_offset_x', 'tracker_offset_y',
            'target_angle_yaw', 'target_angle_pitch',
            'IMU_ANGLE_YAW', 'IMU_ANGLE_PITCH', 'IMU_ANGLE_ROLL',
        ]
        critical_stats = {}
        for field in critical_fields:
            if field in self.df.columns:
                series = self.df[field]
                critical_stats[field] = {
                    'present': True,
                    'missing': series.isnull().sum(),
                    'missing_ratio': series.isnull().mean(),
                    'min': float(series.min()) if series.notna().any() else None,
                    'max': float(series.max()) if series.notna().any() else None,
                    'mean': float(series.mean()) if series.notna().any() else None,
                }
            else:
                critical_stats[field] = {'present': False}
        report['critical_fields_stats'] = critical_stats
        
        self._quality_report = report
        logger.info("Сгенерирован отчёт о качестве данных")
        return report
    
    def calculate_fields_with_filter(self, 
                                     calculate_correlation: bool = True,
                                     calculate_los_rate: bool = True,
                                     calculate_tracking: bool = True,
                                     fill_ballistic: bool = False) -> pd.DataFrame:
        """
        Вычисление недостающих полей с учётом фильтрации по message_id.
        
        Args:
            calculate_correlation: Вычислять tracking_correlation_score.
            calculate_los_rate: Вычислять los_rate.
            calculate_tracking: Вычислять tracking_detected.
            fill_ballistic: Заполнять поля баллистической коррекции.
            
        Returns:
            DataFrame с вычисленными полями.
        """
        df = self.df.copy()
        
        # Используем улучшенные функции из calculations.py
        from gimbal_analyze.analysis.calculations import (
            calculate_tracking_correlation_score,
            compute_los_rate,
            calculate_tracking_detected,
            fill_missing_ballistic_fields,
            normalize_pwm_field_names
        )
        
        # Нормализация имён полей PWM
        df = normalize_pwm_field_names(df)
        
        # Вычисление tracking_correlation_score с фильтрацией по message_id
        if calculate_correlation and 'tracking_correlation_score' not in df.columns:
            df['tracking_correlation_score'] = calculate_tracking_correlation_score(
                df, use_message_filter=True
            )
        
        # Вычисление los_rate с фильтрацией по message_id (по умолчанию message_id=2)
        if calculate_los_rate and 'los_rate' not in df.columns:
            df['los_rate'] = compute_los_rate(df, message_id_filter=2)
        
        # Вычисление tracking_detected
        if calculate_tracking and 'tracking_detected' not in df.columns:
            df['tracking_detected'] = calculate_tracking_detected(df)
        
        # Заполнение полей баллистической коррекции
        if fill_ballistic:
            df = fill_missing_ballistic_fields(df)
        
        logger.info(f"Вычислены поля с учётом фильтрации по message_id")
        return df
    
    def get_message_id_stats(self) -> Dict[int, Dict[str, Any]]:
        """
        Возвращает детальную статистику по каждому типу сообщений.
        
        Returns:
            Словарь, где ключ - message_id, значение - статистика.
        """
        if self._message_id_stats is not None:
            return self._message_id_stats
        
        if self.message_id_field not in self.df.columns:
            logger.warning("Поле message_id отсутствует, статистика недоступна")
            return {}
        
        stats = {}
        unique_ids = self.df[self.message_id_field].unique()
        
        for msg_id in unique_ids:
            msg_df = self.df[self.df[self.message_id_field] == msg_id]
            numeric_cols = msg_df.select_dtypes(include=[np.number]).columns
            
            stats[msg_id] = {
                'count': len(msg_df),
                'columns': len(msg_df.columns),
                'numeric_columns': len(numeric_cols),
                'missing_ratio_overall': msg_df.isnull().mean().mean(),
                'timestamp_range': (
                    float(msg_df['timestamp'].min()) if 'timestamp' in msg_df.columns else None,
                    float(msg_df['timestamp'].max()) if 'timestamp' in msg_df.columns else None
                ),
                'sample_fields': list(msg_df.columns[:5]) if len(msg_df.columns) > 0 else [],
            }
        
        self._message_id_stats = stats
        return stats
    
    def get_recommended_message_ids(self) -> Dict[str, List[int]]:
        """
        Возвращает рекомендуемые message_id для различных типов анализа.
        
        Returns:
            Словарь с категориями анализа и соответствующими message_id.
        """
        if self.message_id_field not in self.df.columns:
            return {}
        
        stats = self.get_message_id_stats()
        recommendations = {
            'tracking_analysis': [],  # Анализ слежения
            'imu_analysis': [],       # Анализ IMU
            'pwm_analysis': [],       # Анализ PWM
            'system_analysis': [],    # Системный анализ
        }
        
        # Эвристическое определение типов сообщений на основе присутствующих полей
        for msg_id, stat in stats.items():
            msg_df = self.df[self.df[self.message_id_field] == msg_id]
            columns_set = set(msg_df.columns)
            
            # Проверка на поля трекера
            if any(f in columns_set for f in ['tracker_offset_x', 'tracker_offset_y', 'target_angle_yaw', 'target_angle_pitch']):
                recommendations['tracking_analysis'].append(msg_id)
            
            # Проверка на поля IMU
            if any(f in columns_set for f in ['IMU_ANGLE_YAW', 'IMU_ANGLE_PITCH', 'IMU_ANGLE_ROLL', 
                                              'gyro_yaw_bgc', 'gyro_pitch_bgc', 'gyro_roll_bgc']):
                recommendations['imu_analysis'].append(msg_id)
            
            # Проверка на поля PWM
            if any(f in columns_set for f in ['roll_pwm', 'pitch_pwm', 'yaw_pwm', 'gas_pwm', 
                                              'RC_ROLL', 'RC_PITCH', 'RC_YAW']):
                recommendations['pwm_analysis'].append(msg_id)
            
            # Проверка на системные поля
            if any(f in columns_set for f in ['CYCLE_TIME', 'I2C_ERROR_COUNT', 'ERROR_CODE', 
                                              'BAT_LEVEL', 'RT_DATA_FLAGS', 'CUR_IMU']):
                recommendations['system_analysis'].append(msg_id)
        
        return recommendations


# Утилитарная функция для быстрого использования
def create_klinlog_processor(data_source: Union[pd.DataFrame, Any], 
                             message_id_field: str = 'message_id') -> KlinLogDataProcessor:
    """
    Создаёт экземпляр KlinLogDataProcessor.
    
    Args:
        data_source: DataFrame или адаптер с данными KlinLog.
        message_id_field: Имя поля с идентификатором типа сообщения.
        
    Returns:
        Экземпляр KlinLogDataProcessor.
    """
    return KlinLogDataProcessor(data_source, message_id_field)