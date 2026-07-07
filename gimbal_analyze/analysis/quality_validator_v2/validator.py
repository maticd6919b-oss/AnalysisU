"""
Основной класс валидатора качества данных с поддержкой KlinLog.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional, Any, Set
import logging
from scipy import stats

from .config_loader import (
    load_klinlog_messages,
    load_scaling_factors,
    load_field_scaling_mapping
)

logger = logging.getLogger(__name__)


class DataQualityValidatorV2:
    """Валидатор качества данных с полной поддержкой KlinLog."""
    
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
        self.zero_threshold = zero_threshold
        self.outlier_zscore = outlier_zscore
        self.missing_threshold = missing_threshold
        self.value_ranges = value_ranges or {}
        self.ignore_klinlog_partial = ignore_klinlog_partial
        self.message_id_field = message_id_field
        self.enable_klinlog_scaling = enable_klinlog_scaling
        
        # Загрузка данных из JSON файлов
        self._klinlog_messages = load_klinlog_messages()
        self._scaling_factors = load_scaling_factors()
        self._field_scaling_mapping = load_field_scaling_mapping()
        
        # Инициализация внутренних структур
        self._initialize_fields()
        self._initialize_ranges()
        self._initialize_constant_fields()
        self._initialize_critical_fields()
        
        self.logger = logger
    
    def _initialize_fields(self):
        """Инициализация списков полей KlinLog."""
        # Собираем все поля KlinLog из сообщений
        self._all_klinlog_fields = []
        for msg_id, info in self._klinlog_messages.items():
            self._all_klinlog_fields.extend(info['fields'])
        self._all_klinlog_fields = list(set(self._all_klinlog_fields))
        
        # Поля после FieldMapper_v3 (нижний регистр)
        self._fieldmapper_v3_fields = [
            'gyro_x', 'gyro_y', 'gyro_z',
            'acc_x', 'acc_y', 'acc_z',
            'mag_x', 'mag_y', 'mag_z',
            'sbgc_actual_roll', 'sbgc_actual_pitch', 'sbgc_actual_yaw',
            'target_roll', 'target_pitch', 'target_yaw',
            'frame_roll', 'frame_pitch', 'frame_yaw',
            'sbgc_actual_roll_alt', 'sbgc_actual_pitch_alt', 'sbgc_actual_yaw_alt',
            'error_yaw_raw', 'error_pitch_raw',
            'tracker_offset_x_deg', 'tracker_offset_y_deg',
            'trs_status',
            'distance_filtered',
            'pid_output_yaw', 'pid_output_pitch', 'pid_output_roll',
            'pid_roll_angle',
            'forcing_feedforward', 'forcing_integral', 'forcing_sum',
            'forcing_proportional', 'forcing_derivative',
            'forcing_ki', 'forcing_kp', 'forcing_kd',
            'pwm_roll', 'pwm_pitch', 'pwm_yaw', 'pwm_throttle',
            'uav_roll', 'uav_pitch', 'uav_yaw',
            'uav_roll_speed', 'uav_pitch_speed', 'uav_yaw_speed',
            'uav_airspeed', 'uav_altitude',
            'cycle_time', 'battery_level', 'frame_temperature',
            'imu_temp',
        ]
        
        # Все поля KlinLog (оригинальные + после FieldMapper_v3)
        self._klinlog_partial_fields = self._all_klinlog_fields + self._fieldmapper_v3_fields
    
    def _initialize_ranges(self):
        """Инициализация диапазонов значений с учётом масштабирования."""
        # Базовые диапазоны
        self._default_ranges = {
            # PWM поля
            'pwm_yaw': (-1.0, 1.0),
            'pwm_aileron': (-1.0, 1.0),
            'pwm_elevator': (-1.0, 1.0),
            'roll_pwm': (0.0, 3000.0),
            'pitch_pwm': (0.0, 3000.0),
            'yaw_pwm': (0.0, 3000.0),
            'gas_pwm': (0.0, 3000.0),
            
            # RC сигналы (сырые значения)
            'RC_ROLL': (-32768.0, 32767.0),
            'RC_PITCH': (-32768.0, 32767.0),
            'RC_YAW': (-32768.0, 32767.0),
            'RC_CMD': (-32768.0, 32767.0),
            'EXT_FC_ROLL': (-32768.0, 32767.0),
            'EXT_FC_PITCH': (-32768.0, 32767.0),
            
            # Углы IMU (градусы после масштабирования)
            'sbgc_actual_yaw': (-180.0, 180.0),
            'sbgc_actual_pitch': (-180.0, 180.0),
            'sbgc_actual_roll': (-180.0, 180.0),
            'IMU_ANGLE_YAW': (-180.0, 180.0),
            'IMU_ANGLE_PITCH': (-180.0, 180.0),
            'IMU_ANGLE_ROLL': (-180.0, 180.0),
            
            # Ошибки слежения
            'epsilon_raw': (-180.0, 180.0),
            'epsilon_filtered': (-180.0, 180.0),
            'los_error_deg': (-90.0, 90.0),
            'target_angle_yaw': (-180.0, 180.0),
            'target_angle_pitch': (-90.0, 90.0),
            
            # Координаты трекера
            'target_x': (0.0, 1920.0),
            'target_y': (0.0, 1080.0),
            'tracker_offset_x': (-100.0, 100.0),
            'tracker_offset_y': (-100.0, 100.0),
            
            # Системные поля KlinLog
            'CYCLE_TIME': (0.0, 65535.0),
            'I2C_ERROR_COUNT': (0.0, 65535.0),
            'ERROR_CODE': (0.0, 65535.0),
            'BAT_LEVEL': (0.0, 65535.0),
            'RT_DATA_FLAGS': (0.0, 65535.0),
            'CUR_IMU': (0.0, 255.0),
            'CUR_PROFILE': (0.0, 255.0),
            'MOTOR_POWER_ROLL': (0.0, 255.0),
            'MOTOR_POWER_PITCH': (0.0, 255.0),
            'MOTOR_POWER_YAW': (0.0, 255.0),
            'CALIB_MODE': (0.0, 255.0),
            'CAN_IMU_EXT_SENS_ERR': (0.0, 255.0),
            'IMU_TEMPERATURE': (-100.0, 200.0),
            'FRAME_TEMPERATURE': (-100.0, 200.0),
            'SERIAL_ERR_CNT': (0.0, 65535.0),
            'SYSTEM_ERROR': (0.0, 65535.0),
            'SYSTEM_SUB_ERROR': (0.0, 65535.0),
            'IMU_G_ERR': (0.0, 255.0),
            'IMU_H_ERR': (0.0, 255.0),
        }
        
        # Добавляем диапазоны для сырых полей KlinLog (до масштабирования)
        for field in ['ACTUAL_ANGLE', 'FRAME_IMU_ANGLE', 'TARGET_ANGLE', 
                     'FRAME_CAM_ANGLE', 'BALANCE_ERROR', 'IMU_ANGLE']:
            for axis in ['ROLL', 'PITCH', 'YAW']:
                field_name = f'{field}_{axis}'
                self._default_ranges[field_name] = (-32768.0, 32767.0)
        
        # Добавляем диапазоны для масштабированных полей
        if self.enable_klinlog_scaling:
            self._add_scaled_ranges()
    
    def _add_scaled_ranges(self):
        """Добавить диапазоны для масштабированных полей KlinLog."""
        # Для каждого поля с масштабированием вычисляем диапазон после масштабирования
        for field, scaling_type in self._field_scaling_mapping.items():
            if scaling_type in self._scaling_factors:
                factor = self._scaling_factors[scaling_type]
                # Исходный диапазон для int16
                raw_min, raw_max = -32768.0, 32767.0
                scaled_min = raw_min * factor
                scaled_max = raw_max * factor
                
                # Создаем имя для масштабированного поля (добавляем суффикс)
                scaled_field = f"{field}_scaled"
                self._default_ranges[scaled_field] = (scaled_min, scaled_max)
                
                # Также добавляем диапазон для поля в нижнем регистре (после FieldMapper)
                field_lower = field.lower()
                self._default_ranges[field_lower] = (scaled_min, scaled_max)
    
    def _initialize_constant_fields(self):
        """Инициализация полей, которые могут иметь постоянные значения."""
        self._allowed_constant_fields = [
            # Системные поля KlinLog
            'SERIAL_ERR_CNT', 'I2C_ERROR_COUNT', 'ERROR_CODE',
            'trs_state', 'att_state', 'CALIB_MODE',
            'RC_ROLL', 'RC_PITCH', 'RC_YAW', 'RC_CMD',
            'EXT_FC_ROLL', 'EXT_FC_PITCH',
            'IMU_ANGLE_ROLL', 'IMU_ANGLE_PITCH', 'IMU_ANGLE_YAW',
            'FRAME_IMU_ANGLE_YAW', 'TARGET_ANGLE_ROLL', 'BALANCE_ERROR_YAW',
            'MAG_DATA_YAW', 'IMU_TEMPERATURE', 'FRAME_TEMPERATURE',
            'IMU_G_ERR', 'IMU_H_ERR', 'MOTOR_OUT_YAW',
            'SYSTEM_ERROR', 'SYSTEM_SUB_ERROR',
            'BAT_LEVEL', 'RT_DATA_FLAGS',
            
            # Поля после FieldMapper_v3
            'trs_status', 'att_state', 'trs_state',
            'forcing_ki', 'forcing_kp', 'forcing_kd',
        ]
    
    def _initialize_critical_fields(self):
        """Инициализация критических полей."""
        self._critical_fields = [
            'timestamp',
            'sbgc_actual_yaw', 'sbgc_actual_pitch', 'sbgc_actual_roll',
            'pwm_yaw', 'pwm_aileron', 'pwm_elevator',
            'epsilon_raw', 'epsilon_filtered',
            'IMU_ANGLE_YAW', 'IMU_ANGLE_PITCH', 'IMU_ANGLE_ROLL',
        ]
    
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
            field_issues = self._validate_field(df, field)
            if field_issues:
                issues.extend(field_issues)
                summary['fields_with_issues'] += 1
                summary['total_issues'] += len(field_issues)
            summary['checked_fields'] += 1
        
        # Дополнительные проверки
        temporal_issues = self._validate_temporal_integrity(df)
        if temporal_issues:
            issues.extend(temporal_issues)
            summary['total_issues'] += len(temporal_issues)
        
        # Вычисление общей оценки качества
        quality_score = self._calculate_quality_score(df, issues, summary)
        
        # Определение общего уровня качества
        if quality_score >= 0.8:
            overall_quality = 'good'
        elif quality_score >= 0.5:
            overall_quality = 'warning'
        else:
            overall_quality = 'poor'
        
        # Генерация рекомендаций
        recommendations = self._generate_recommendations(issues, quality_score)
        
        # Логирование результатов
        self._log_validation_result(overall_quality, quality_score, summary, issues)
        
        return {
            'overall_quality': overall_quality,
            'score': round(quality_score, 3),
            'issues': issues,
            'summary': summary,
            'recommendations': recommendations,
            'field_details': self._get_field_statistics(df, fields),
        }
    
    def _get_missing_ratio_with_message_id(self, df: pd.DataFrame, field: str) -> float:
        """
        Вычисление доли пропущенных значений с учётом message_id.
        
        Если включена опция ignore_klinlog_partial и поле принадлежит к _klinlog_partial_fields,
        то проверяем пропуски только в тех типах сообщений, где поле должно присутствовать.
        """
        if not self.ignore_klinlog_partial or field not in self._klinlog_partial_fields:
            # Стандартный расчёт
            return df[field].isnull().mean()
        
        # Если есть поле message_id, анализируем пропуски по типам сообщений
        if self.message_id_field in df.columns:
            # Определяем типы сообщений, где поле присутствует (не NaN)
            present_mask = df[field].notna()
            if present_mask.any():
                # Находим message_id, где поле присутствует
                present_ids = df.loc[present_mask, self.message_id_field].unique()
                # Фильтруем только эти типы сообщений
                filtered_df = df[df[self.message_id_field].isin(present_ids)]
                if len(filtered_df) > 0:
                    return filtered_df[field].isnull().mean()
        
        # Если не удалось определить, возвращаем общий ratio
        return df[field].isnull().mean()
    
    def _validate_field(self, df: pd.DataFrame, field: str) -> List[Dict[str, Any]]:
        """Проверка отдельного поля на различные проблемы."""
        issues = []
        
        # Проверка на пропущенные значения
        missing_ratio = self._get_missing_ratio_with_message_id(df, field)
        
        # Для полей KlinLog используем увеличенный порог
        if field in self._klinlog_partial_fields:
            klinlog_threshold = 0.98
            if missing_ratio > klinlog_threshold:
                issues.append({
                    'type': 'high_missing_klinlog',
                    'field': field,
                    'severity': 'low',
                    'message': f"Высокая доля пропущенных значений для поля KlinLog: {missing_ratio*100:.1f}%",
                    'value': missing_ratio,
                    'threshold': klinlog_threshold,
                })
        elif missing_ratio > self.missing_threshold:
            issues.append({
                'type': 'high_missing',
                'field': field,
                'severity': 'medium',
                'message': f"Высокая доля пропущенных значений: {missing_ratio*100:.1f}%",
                'value': missing_ratio,
                'threshold': self.missing_threshold,
            })