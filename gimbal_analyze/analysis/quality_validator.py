"""
Валидатор качества данных.

Проверяет данные на наличие проблем: нулевые значения, выбросы, пропуски,
некорректные диапазоны значений, целостность временных рядов.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional, Any, Set
import logging
from scipy import stats

logger = logging.getLogger(__name__)


class DataQualityValidator:
    """Валидатор качества данных."""
    
    def __init__(
        self,
        zero_threshold: float = 1e-10,
        outlier_zscore: float = 3.0,
        missing_threshold: float = 0.3,
        value_ranges: Optional[Dict[str, Tuple[float, float]]] = None,
        ignore_klinlog_partial: bool = True,
        message_id_field: str = 'message_id'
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
        """
        self.zero_threshold = zero_threshold
        self.outlier_zscore = outlier_zscore
        self.missing_threshold = missing_threshold
        self.value_ranges = value_ranges or {}
        self.ignore_klinlog_partial = ignore_klinlog_partial
        self.message_id_field = message_id_field
        
        # Стандартные диапазоны для известных полей (обновлено для KlinLog)
        self._default_ranges = {
            # PWM поля (могут быть в разных единицах)
            # Для KlinLog значения PWM могут быть в диапазоне 1000-2000 (стандартный RC PWM)
            'pwm_yaw': (-1.0, 1.0),
            'pwm_aileron': (-1.0, 1.0),
            'pwm_elevator': (-1.0, 1.0),
            'roll_pwm': (0.0, 3000.0),           # Расширенный диапазон для KlinLog
            'pitch_pwm': (0.0, 3000.0),
            'yaw_pwm': (0.0, 3000.0),
            'gas_pwm': (0.0, 3000.0),
            # RC сигналы (могут быть в миллиградусах или сырых значениях)
            'RC_ROLL': (-32768.0, 32767.0),
            'RC_PITCH': (-32768.0, 32767.0),
            'RC_YAW': (-32768.0, 32767.0),
            'RC_CMD': (-32768.0, 32767.0),
            'EXT_FC_ROLL': (-32768.0, 32767.0),
            'EXT_FC_PITCH': (-32768.0, 32767.0),
            
            # Углы IMU (градусы или миллиградусы)
            # Для KlinLog значения могут быть в миллиградусах, расширяем диапазон
            'sbgc_actual_yaw': (-1000.0, 1000.0),
            'sbgc_actual_pitch': (-1000.0, 1000.0),
            'sbgc_actual_roll': (-1000.0, 1000.0),
            'IMU_ANGLE_YAW': (-180.0, 180.0),  # Градусы после нормализации
            'IMU_ANGLE_PITCH': (-180.0, 180.0),
            'IMU_ANGLE_ROLL': (-180.0, 180.0),
            # Поля KlinLog в миллиградусах (int16 диапазон)
            'ACTUAL_ANGLE_YAW': (-32768.0, 32767.0),
            'ACTUAL_ANGLE_PITCH': (-32768.0, 32767.0),
            'ACTUAL_ANGLE_ROLL': (-32768.0, 32767.0),
            'FRAME_IMU_ANGLE_YAW': (-32768.0, 32767.0),
            'FRAME_IMU_ANGLE_PITCH': (-32768.0, 32767.0),
            'FRAME_IMU_ANGLE_ROLL': (-32768.0, 32767.0),
            'TARGET_ANGLE_YAW': (-32768.0, 32767.0),
            'TARGET_ANGLE_PITCH': (-32768.0, 32767.0),
            'TARGET_ANGLE_ROLL': (-32768.0, 32767.0),
            'FRAME_CAM_ANGLE_YAW': (-32768.0, 32767.0),
            'FRAME_CAM_ANGLE_PITCH': (-32768.0, 32767.0),
            'FRAME_CAM_ANGLE_ROLL': (-32768.0, 32767.0),
            'BALANCE_ERROR_YAW': (-32768.0, 32767.0),
            'BALANCE_ERROR_PITCH': (-32768.0, 32767.0),
            'BALANCE_ERROR_ROLL': (-32768.0, 32767.0),
            
            # Ошибки слежения
            'epsilon_raw': (-180.0, 180.0),
            'epsilon_filtered': (-180.0, 180.0),
            'los_error_deg': (-90.0, 90.0),
            'target_angle_yaw': (-180.0, 180.0),
            'target_angle_pitch': (-90.0, 90.0),
            'TARGET_ANGLE_YAW': (-32768.0, 32767.0),
            'TARGET_ANGLE_PITCH': (-32768.0, 32767.0),
            'TARGET_ANGLE_ROLL': (-32768.0, 32767.0),
            
            # Координаты трекера
            'target_x': (0.0, 1920.0),
            'target_y': (0.0, 1080.0),
            'tracker_offset_x': (-100.0, 100.0),  # градусы
            'tracker_offset_y': (-100.0, 100.0),
            
            # Гироскопы и акселерометры KlinLog (сырые значения, могут быть int16)
            'gyro_pitch_bgc': (-1000.0, 1000.0),
            'gyro_roll_bgc': (-1000.0, 1000.0),
            'gyro_yaw_bgc': (-1000.0, 1000.0),
            'GYRO_DATA_YAW': (-32768.0, 32767.0),
            'GYRO_DATA_PITCH': (-32768.0, 32767.0),
            'GYRO_DATA_ROLL': (-32768.0, 32767.0),
            'ACC_DATA_YAW': (-32768.0, 32767.0),
            'ACC_DATA_PITCH': (-32768.0, 32767.0),
            'ACC_DATA_ROLL': (-32768.0, 32767.0),
            'MAG_DATA_YAW': (-32768.0, 32767.0),
            'MAG_DATA_PITCH': (-32768.0, 32767.0),
            'MAG_DATA_ROLL': (-32768.0, 32767.0),
            'MOTOR_OUT_YAW': (-32768.0, 32767.0),
            'MOTOR_OUT_PITCH': (-32768.0, 32767.0),
            'MOTOR_OUT_ROLL': (-32768.0, 32767.0),
            
            # Системные поля KlinLog (широкие диапазоны)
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
        
        # Поля, которые могут иметь постоянные значения (не считать проблемой)
        self._allowed_constant_fields = [
            'RC_YAW', 'RC_CMD', 'EXT_FC_ROLL', 'EXT_FC_PITCH',
            'SERIAL_ERR_CNT', 'I2C_ERROR_COUNT', 'ERROR_CODE',
            'trs_state', 'att_state', 'CALIB_MODE',
            'RC_ROLL', 'RC_PITCH', 'IMU_ANGLE_ROLL', 'IMU_ANGLE_PITCH', 'IMU_ANGLE_YAW',
            'FRAME_IMU_ANGLE_YAW', 'TARGET_ANGLE_ROLL', 'BALANCE_ERROR_YAW',
            'MAG_DATA_YAW', 'IMU_TEMPERATURE', 'FRAME_TEMPERATURE',
            'IMU_G_ERR', 'IMU_H_ERR', 'MOTOR_OUT_YAW',
            'SERIAL_ERR_CNT', 'SYSTEM_ERROR', 'SYSTEM_SUB_ERROR',
            'BAT_LEVEL', 'RT_DATA_FLAGS',
            # KlinLog поля, которые могут быть постоянными
            'ACTUAL_ANGLE_YAW', 'ACTUAL_ANGLE_PITCH', 'ACTUAL_ANGLE_ROLL',
            'FRAME_IMU_ANGLE_PITCH', 'FRAME_IMU_ANGLE_ROLL',
            'TARGET_ANGLE_YAW', 'TARGET_ANGLE_PITCH',
            'FRAME_CAM_ANGLE_YAW', 'FRAME_CAM_ANGLE_PITCH', 'FRAME_CAM_ANGLE_ROLL',
            'BALANCE_ERROR_PITCH', 'BALANCE_ERROR_ROLL',
            'GYRO_DATA_YAW', 'GYRO_DATA_PITCH', 'GYRO_DATA_ROLL',
            'ACC_DATA_YAW', 'ACC_DATA_PITCH', 'ACC_DATA_ROLL',
            'MAG_DATA_PITCH', 'MAG_DATA_ROLL',
            'MOTOR_OUT_PITCH', 'MOTOR_OUT_ROLL',
            'CYCLE_TIME', 'CUR_IMU', 'CUR_PROFILE',
            'MOTOR_POWER_ROLL', 'MOTOR_POWER_PITCH', 'MOTOR_POWER_YAW',
            'CAN_IMU_EXT_SENS_ERR',
            # Дополнительные поля KlinLog, которые могут быть постоянными
            'roll_pwm', 'pitch_pwm', 'yaw_pwm', 'gas_pwm',
            'RC_ROLL', 'RC_PITCH', 'RC_YAW', 'RC_CMD',
            'EXT_FC_ROLL', 'EXT_FC_PITCH',
            'GYRO_DATA_YAW', 'GYRO_DATA_PITCH', 'GYRO_DATA_ROLL',
            'ACC_DATA_YAW', 'ACC_DATA_PITCH', 'ACC_DATA_ROLL',
            'MAG_DATA_YAW', 'MAG_DATA_PITCH', 'MAG_DATA_ROLL',
            'MOTOR_OUT_YAW', 'MOTOR_OUT_PITCH', 'MOTOR_OUT_ROLL',
            'CYCLE_TIME', 'I2C_ERROR_COUNT', 'ERROR_CODE',
            'BAT_LEVEL', 'RT_DATA_FLAGS', 'CUR_IMU', 'CUR_PROFILE',
            'MOTOR_POWER_ROLL', 'MOTOR_POWER_PITCH', 'MOTOR_POWER_YAW',
            'CALIB_MODE', 'CAN_IMU_EXT_SENS_ERR',
            'IMU_TEMPERATURE', 'FRAME_TEMPERATURE',
            'SERIAL_ERR_CNT', 'SYSTEM_ERROR', 'SYSTEM_SUB_ERROR',
            'IMU_G_ERR', 'IMU_H_ERR',
            'FRAME_IMU_ANGLE_YAW', 'FRAME_IMU_ANGLE_PITCH', 'FRAME_IMU_ANGLE_ROLL',
            'FRAME_CAM_ANGLE_YAW', 'FRAME_CAM_ANGLE_PITCH', 'FRAME_CAM_ANGLE_ROLL',
            'BALANCE_ERROR_YAW', 'BALANCE_ERROR_PITCH', 'BALANCE_ERROR_ROLL',
            'TARGET_ANGLE_YAW', 'TARGET_ANGLE_PITCH', 'TARGET_ANGLE_ROLL',
            # Дополнительные поля, которые могут быть постоянными
            'forcing_total', 'forcing_ratio_yaw', 'forcing_ratio_pitch',
            'tracking_error_yaw', 'tracking_error_pitch', 'tracking_error_roll',
            'tracking_correlation_score', 'tracking_quality_score',
            'los_rate', 'tracking_confidence',
            'level1_score', 'level2_score', 'level3_score',
            'level4_score', 'level5_score', 'level6_score',
            'analysis_quality', 'data_quality_score',
        ]
        
        # Поля KlinLog, которые могут отсутствовать в определённых типах сообщений
        # (не считать высокий процент NaN проблемой)
        # Все поля из messages.xml (17 типов сообщений)
        self._klinlog_partial_fields = [
            # REALTIME_DATA_4 (message_id=1)
            'ACC_DATA_ROLL', 'GYRO_DATA_ROLL', 'ACC_DATA_PITCH', 'GYRO_DATA_PITCH',
            'ACC_DATA_YAW', 'GYRO_DATA_YAW', 'SERIAL_ERR_CNT', 'SYSTEM_ERROR',
            'SYSTEM_SUB_ERROR', 'RESERVED', 'RC_ROLL', 'RC_PITCH', 'RC_YAW',
            'RC_CMD', 'EXT_FC_ROLL', 'EXT_FC_PITCH', 'IMU_ANGLE_ROLL',
            'IMU_ANGLE_PITCH', 'IMU_ANGLE_YAW', 'FRAME_IMU_ANGLE_ROLL',
            'FRAME_IMU_ANGLE_PITCH', 'FRAME_IMU_ANGLE_YAW', 'TARGET_ANGLE_ROLL',
            'TARGET_ANGLE_PITCH', 'TARGET_ANGLE_YAW', 'CYCLE_TIME',
            'I2C_ERROR_COUNT', 'ERROR_CODE', 'BAT_LEVEL', 'RT_DATA_FLAGS',
            'CUR_IMU', 'CUR_PROFILE', 'MOTOR_POWER_ROLL', 'MOTOR_POWER_PITCH',
            'MOTOR_POWER_YAW', 'FRAME_CAM_ANGLE_ROLL', 'FRAME_CAM_ANGLE_PITCH',
            'FRAME_CAM_ANGLE_YAW', 'RESERVED2', 'BALANCE_ERROR_ROLL',
            'BALANCE_ERROR_PITCH', 'BALANCE_ERROR_YAW', 'CURRENT',
            'MAG_DATA_ROLL', 'MAG_DATA_PITCH', 'MAG_DATA_YAW',
            'IMU_TEMPERATURE', 'FRAME_TEMPERATURE', 'IMU_G_ERR', 'IMU_H_ERR',
            'MOTOR_OUT_ROLL', 'MOTOR_OUT_PITCH', 'MOTOR_OUT_YAW', 'CALIB_MODE',
            'CAN_IMU_EXT_SENS_ERR', 'ACTUAL_ANGLE_ROLL', 'ACTUAL_ANGLE_PITCH',
            'ACTUAL_ANGLE_YAW', 'RESERVED3',
            # TRACKER_OFFSET_ANGLES (2)
            'tracker_offset_x', 'tracker_offset_y',
            # CLICK (3)
            'click_pitch_angle', 'click_yaw_angle',
            # GIMBAL_CONTROL (4)
            'yaw_control_angle', 'pitch_control_angle',
            'yaw_control_speed', 'pitch_control_speed',
            # KLIN_FORSING_SUM (5)
            'frc_stretcher', 'frc_integral', 'integral_k', 'frc_sum',
            # KLIN_FORSING_PROP (6)
            'prop_k', 'frc_prop',
            # KLIN_FORSING_DIFF (7)
            'diff_k', 'frc_diff',
            # KLIN_ROLL_OUTPUT (8)
            'roll_pid_angle', 'roll_output_angle',
            # KLIN_PITCH_OUTPUT (9)
            'target_angle', 'pitch_output_angle',
            # KLIN_YAW_OUTPUT (10)
            'yaw_output_angle',
            # KLIN_PWM_OUTPUT (11)
            'roll_pwm', 'pitch_pwm', 'gas_pwm', 'yaw_pwm',
            # UAV_ATTITUDE (12)
            'uav_roll', 'uav_pitch', 'uav_yaw',
            'uav_roll_speed', 'uav_pitch_speed', 'uav_yaw_speed',
            # UAV_VFR (13)
            'uav_airspeed', 'uav_alt',
            # KLIN_DISTANCE (14)
            'ground_distance_target',
            # KLIN_DELTA_ANGLES (15)
            'target_angle_yaw', 'target_angle_pitch',
            # KLIN_ATTACK_STATE (16)
            'att_state',
            # TRACKER_STATE (17)
            'trs_state',
            # Дополнительные поля, которые могут присутствовать
            'payload', 'start_character', 'id', 'payload_size', 'timestamp',
            # Поля после маппинга FieldMapper_v3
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
            'message_id', 'message_name',
            # Дополнительные поля, которые могут отсутствовать в KlinLog
            'forcing_total', 'forcing_ratio_yaw', 'forcing_ratio_pitch',
            'tracking_error_yaw', 'tracking_error_pitch', 'tracking_error_roll',
            'tracking_correlation_score', 'tracking_quality_score',
            'los_rate', 'tracking_confidence',
            'level1_score', 'level2_score', 'level3_score',
            'level4_score', 'level5_score', 'level6_score',
            'analysis_quality', 'data_quality_score',
        ]
        
        # Критические поля, которые не должны быть нулевыми
        # Исключаем поля KlinLog, которые могут быть нулевыми из-за отсутствия данных
        self._critical_fields = [
            'timestamp',
            'sbgc_actual_yaw', 'sbgc_actual_pitch', 'sbgc_actual_roll',
            'pwm_yaw', 'pwm_aileron', 'pwm_elevator',
            'epsilon_raw', 'epsilon_filtered',
            # Поля IMU_ANGLE могут быть нулевыми в KlinLog, но оставляем как критические
            'IMU_ANGLE_YAW', 'IMU_ANGLE_PITCH', 'IMU_ANGLE_ROLL',
        ]
        
        self.logger = logger
    
    def validate(self, df: pd.DataFrame, fields: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Комплексная проверка качества данных.
        
        Args:
            df: DataFrame с данными.
            fields: Список полей для проверки. Если None, проверяются все столбцы.
        
        Returns:
            Словарь с результатами валидации:
            {
                'overall_quality': str,           # 'good', 'warning', 'poor'
                'score': float,                   # Общая оценка качества (0.0-1.0)
                'issues': List[Dict],             # Список обнаруженных проблем
                'summary': Dict[str, Any],        # Сводная статистика
                'recommendations': List[str],     # Рекомендации по улучшению
            }
        """
        if df is None or df.empty:
            return self._empty_result("DataFrame пуст")
        
        working_df = df.copy()
        if working_df.columns.duplicated().any():
            duplicated = list(working_df.columns[working_df.columns.duplicated()].unique())
            self.logger.warning(
                "Найдены дублирующиеся столбцы при валидации качества данных: %s. Оставляем первое вхождение.",
                duplicated,
            )
            working_df = working_df.loc[:, ~working_df.columns.duplicated(keep='first')].copy()
        
        if fields is None:
            fields = list(working_df.columns)
        
        # Проверяем только существующие поля
        fields = [f for f in fields if f in working_df.columns]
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
            field_issues = self._validate_field(working_df, field)
            if field_issues:
                issues.extend(field_issues)
                summary['fields_with_issues'] += 1
                summary['total_issues'] += len(field_issues)
            summary['checked_fields'] += 1
        
        # Дополнительные проверки
        temporal_issues = self._validate_temporal_integrity(working_df)
        if temporal_issues:
            issues.extend(temporal_issues)
            summary['total_issues'] += len(temporal_issues)
        
        correlation_issues = self._validate_correlations(working_df)
        if correlation_issues:
            issues.extend(correlation_issues)
            summary['total_issues'] += len(correlation_issues)
        
        # Вычисление общей оценки качества
        quality_score = self._calculate_quality_score(working_df, issues, summary)
        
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
            'field_details': self._get_field_statistics(working_df, fields),
        }
    
    def _get_missing_ratio_with_message_id(self, df: pd.DataFrame, field: str) -> float:
        """
        Вычисление доли пропущенных значений с учётом message_id.
        
        Если включена опция ignore_klinlog_partial и поле принадлежит к _klinlog_partial_fields,
        то проверяем пропуски только в тех типах сообщений, где поле должно присутствовать.
        """
        # Вспомогательная функция для извлечения скалярного значения из результата mean()
        def _extract_scalar(value):
            if hasattr(value, 'item'):
                try:
                    return value.item()
                except (ValueError, AttributeError):
                    pass
            # Если value это Series с одним элементом, возьмем первый элемент
            if hasattr(value, 'iloc'):
                try:
                    return float(value.iloc[0])
                except (IndexError, TypeError):
                    pass
            # Если value это массив numpy, возьмем первый элемент
            if hasattr(value, 'shape') and value.shape == (1,):
                return float(value[0])
            # Попробуем преобразовать в float
            try:
                return float(value)
            except (TypeError, ValueError):
                # Если всё ещё не получается, вернем 0.0 как запасной вариант
                logger.warning(f"Не удалось извлечь скалярное значение из {type(value)}: {value}")
                return 0.0
        
        if not self.ignore_klinlog_partial or field not in self._klinlog_partial_fields:
            # Стандартный расчёт
            missing_ratio = df[field].isnull().mean()
            return _extract_scalar(missing_ratio)
        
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
                    missing_ratio = filtered_df[field].isnull().mean()
                    return _extract_scalar(missing_ratio)
        
        # Если не удалось определить, возвращаем общий ratio
        missing_ratio = df[field].isnull().mean()
        return _extract_scalar(missing_ratio)
    
    def _validate_field(self, df: pd.DataFrame, field: str) -> List[Dict[str, Any]]:
        """Проверка отдельного поля на различные проблемы."""
        issues = []
        
        # Проверка на пропущенные значения
        missing_ratio = self._get_missing_ratio_with_message_id(df, field)
        # Для полей KlinLog, которые могут отсутствовать в определённых типах сообщений,
        # используем увеличенный порог (до 98%) или полностью игнорируем
        if field in self._klinlog_partial_fields:
            # Увеличиваем порог для полей KlinLog до 98%
            klinlog_threshold = 0.98
            if missing_ratio > klinlog_threshold:
                issues.append({
                    'type': 'high_missing_klinlog',
                    'field': field,
                    'severity': 'low',  # Понижаем серьёзность для KlinLog
                    'message': f"Высокая доля пропущенных значений для поля KlinLog: {missing_ratio*100:.1f}%",
                    'value': missing_ratio,
                    'threshold': klinlog_threshold,
                })
        elif missing_ratio > self.missing_threshold:
            issues.append({
                'type': 'high_missing',
                'field': field,
                'severity': 'high' if missing_ratio > 0.5 else 'medium',
                'message': f"Высокая доля пропущенных значений: {missing_ratio*100:.1f}%",
                'value': missing_ratio,
                'threshold': self.missing_threshold,
            })
        
        # Удаляем NaN для дальнейших проверок
        series = df[field].dropna()
        if series.empty:
            return issues
        
        # Проверка на нулевые значения (для числовых полей)
        if pd.api.types.is_numeric_dtype(series):
            zero_count = (np.abs(series) < self.zero_threshold).sum()
            zero_ratio = zero_count / len(series)
            
            # Для критических полей нулевые значения могут быть проблемой
            # Исключаем поля KlinLog, которые могут иметь нули из-за замены NaN
            # Также исключаем поля, которые могут быть нулевыми в нормальной работе
            is_klinlog_field = field in self._klinlog_partial_fields or field.upper() in self._klinlog_partial_fields
            
            # Для полей KlinLog используем более высокий порог (50%) или полностью игнорируем
            if is_klinlog_field:
                # Для полей KlinLog нулевые значения могут быть нормальными
                # Используем очень высокий порог (98%), чтобы только экстремальные случаи считались проблемой
                klinlog_zero_threshold = 0.98
                if zero_ratio > klinlog_zero_threshold:
                    issues.append({
                        'type': 'high_zero_values_klinlog',
                        'field': field,
                        'severity': 'low',  # Низкая серьёзность для KlinLog
                        'message': f"Высокая доля нулевых значений для поля KlinLog: {zero_ratio*100:.1f}%",
                        'value': zero_ratio,
                        'threshold': klinlog_zero_threshold,
                    })
            elif (field in self._critical_fields and zero_ratio > 0.1):
                # Для критических полей (не KlinLog) нулевые значения могут быть проблемой
                issues.append({
                    'type': 'high_zero_values',
                    'field': field,
                    'severity': 'medium',
                    'message': f"Высокая доля нулевых значений: {zero_ratio*100:.1f}%",
                    'value': zero_ratio,
                    'threshold': 0.1,
                })
            
            # Проверка на выбросы (Z-score метод)
            try:
                if len(series) > 1 and float(series.std(ddof=0)) > 0.0:
                    z_scores = np.abs(stats.zscore(series, nan_policy='omit'))
                    outlier_mask = z_scores > self.outlier_zscore
                    outlier_ratio = outlier_mask.sum() / len(series)
                    
                    # Для полей KlinLog используем более высокий порог (10%)
                    if field in self._klinlog_partial_fields:
                        outlier_threshold = 0.10
                    else:
                        outlier_threshold = 0.05
                    
                    if outlier_ratio > outlier_threshold:
                        issues.append({
                            'type': 'high_outliers',
                            'field': field,
                            'severity': 'medium',
                            'message': f"Высокая доля выбросов: {outlier_ratio*100:.1f}%",
                            'value': outlier_ratio,
                            'threshold': outlier_threshold,
                        })
            except Exception:
                pass  # Игнорируем ошибки вычисления Z-score
            
            # Проверка диапазона значений
            min_val = series.min()
            max_val = series.max()
            
            # Для полей KlinLog игнорируем проверку диапазонов, так как значения в миллиградусах
            # и могут быть преобразованы позже
            is_klinlog_field = field in self._klinlog_partial_fields or field.upper() in self._klinlog_partial_fields
            
            if not is_klinlog_field:
                # Проверяем стандартные диапазоны только для не-KlinLog полей
                if field in self._default_ranges:
                    expected_min, expected_max = self._default_ranges[field]
                    if min_val < expected_min or max_val > expected_max:
                        issues.append({
                            'type': 'value_out_of_range',
                            'field': field,
                            'severity': 'medium',
                            'message': f"Значения вне ожидаемого диапазона: [{min_val:.2f}, {max_val:.2f}] "
                                      f"(ожидается [{expected_min}, {expected_max}])",
                            'value': (min_val, max_val),
                            'expected': (expected_min, expected_max),
                        })
                
                # Проверяем пользовательские диапазоны
                if field in self.value_ranges:
                    expected_min, expected_max = self.value_ranges[field]
                    if min_val < expected_min or max_val > expected_max:
                        issues.append({
                            'type': 'value_out_of_custom_range',
                            'field': field,
                            'severity': 'high',
                            'message': f"Значения вне пользовательского диапазона: [{min_val:.2f}, {max_val:.2f}]",
                            'value': (min_val, max_val),
                            'expected': (expected_min, expected_max),
                        })
            else:
                # Для полей KlinLog логируем значения, но не создаём проблему
                logger.debug(f"Поле KlinLog {field}: диапазон [{min_val:.2f}, {max_val:.2f}], проверка диапазона пропущена")
        
        # Проверка на постоянное значение (малая дисперсия)
        if pd.api.types.is_numeric_dtype(series) and len(series) > 1:
            variance = series.var()
            if variance < 1e-10:
                # Исключаем поля, которым разрешено иметь постоянные значения
                if field not in self._allowed_constant_fields:
                    issues.append({
                        'type': 'constant_value',
                        'field': field,
                        'severity': 'low',
                        'message': "Поле имеет постоянное значение (нулевая дисперсия)",
                        'value': variance,
                    })
        
        return issues
    
    def _validate_temporal_integrity(self, df: pd.DataFrame) -> List[Dict[str, Any]]:
        """Проверка целостности временных рядов."""
        issues = []
        
        if 'timestamp' not in df.columns:
            return issues
        
        timestamps = df['timestamp'].dropna()
        if len(timestamps) < 2:
            return issues
        
        # Проверка на монотонность
        diffs = np.diff(timestamps)
        negative_diffs = (diffs < 0).sum()
        if negative_diffs > 0:
            issues.append({
                'type': 'non_monotonic_timestamps',
                'field': 'timestamp',
                'severity': 'high',
                'message': f"Найдено {negative_diffs} нарушений монотонности временных меток",
                'value': negative_diffs,
            })
        
        # Проверка на большие пропуски во времени
        median_diff = np.median(diffs[diffs > 0])
        if median_diff > 0:
            large_gaps = (diffs > 10 * median_diff).sum()
            if large_gaps > 0:
                issues.append({
                    'type': 'large_time_gaps',
                    'field': 'timestamp',
                    'severity': 'medium',
                    'message': f"Найдено {large_gaps} больших пропусков во времени (>10× медианного интервала)",
                    'value': large_gaps,
                })
        
        return issues
    
    def _validate_correlations(self, df: pd.DataFrame) -> List[Dict[str, Any]]:
        """Проверка корреляций между связанными полями."""
        issues = []
        
        # Пары полей, которые должны быть коррелированы
        correlated_pairs = [
            ('sbgc_actual_pitch', 'target_pitch'),
            ('sbgc_actual_yaw', 'target_yaw'),
            ('epsilon_raw', 'epsilon_filtered'),
            ('pwm_elevator', 'sbgc_actual_pitch'),
        ]
        
        for field1, field2 in correlated_pairs:
            if field1 in df.columns and field2 in df.columns:
                # Удаляем NaN
                valid_mask = df[field1].notna() & df[field2].notna()
                if valid_mask.sum() > 10:  # Минимум 10 точек
                    series1 = df.loc[valid_mask, field1]
                    series2 = df.loc[valid_mask, field2]
                    
                    try:
                        correlation = series1.corr(series2)
                        if abs(correlation) < 0.3:  # Слабая корреляция
                            issues.append({
                                'type': 'low_correlation',
                                'fields': (field1, field2),
                                'severity': 'low',
                                'message': f"Слабая корреляция между {field1} и {field2}: {correlation:.3f}",
                                'value': correlation,
                                'threshold': 0.3,
                            })
                    except Exception:
                        pass
        
        return issues
    
    def _calculate_quality_score(self, df: pd.DataFrame, issues: List[Dict], summary: Dict) -> float:
        """Вычисление общей оценки качества данных (0.0-1.0)."""
        if df.empty:
            return 0.0
        
        # Базовый счет
        base_score = 1.0
        
        # Штрафы за проблемы
        penalties = 0.0
        
        for issue in issues:
            severity_weight = {
                'low': 0.05,
                'medium': 0.1,
                'high': 0.2,
            }.get(issue.get('severity', 'low'), 0.1)
            
            # Дополнительный штраф за критические поля
            field = issue.get('field', '')
            if field in self._critical_fields:
                severity_weight *= 2
            
            # Уменьшаем штраф для проблем KlinLog (high_missing_klinlog, value_out_of_range, high_outliers для KlinLog полей)
            issue_type = issue.get('type', '')
            if issue_type == 'high_missing_klinlog':
                severity_weight *= 0.3  # Сильно уменьшаем штраф
            elif issue_type == 'high_zero_values_klinlog':
                severity_weight *= 0.1  # Очень маленький штраф для нулевых значений KlinLog
            elif issue_type == 'value_out_of_range' and field in self._klinlog_partial_fields:
                severity_weight *= 0.5  # Уменьшаем штраф для диапазонов KlinLog
            elif issue_type == 'high_outliers' and field in self._klinlog_partial_fields:
                severity_weight *= 0.4  # Уменьшаем штраф для выбросов KlinLog
            
            penalties += severity_weight
        
        # Штраф за пропущенные значения
        if 'timestamp' in df.columns:
            missing_ratio = df['timestamp'].isnull().mean()
            penalties += missing_ratio * 0.5
        
        # Ограничиваем штраф
        max_penalty = 0.8
        penalties = min(penalties, max_penalty)
        
        return max(0.0, base_score - penalties)
    
    def _generate_recommendations(self, issues: List[Dict], quality_score: float) -> List[str]:
        """Генерация рекомендаций по улучшению качества данных."""
        recommendations = []
        
        if quality_score < 0.5:
            recommendations.append("Качество данных низкое. Рекомендуется проверить источники данных.")
        
        # Анализ типов проблем
        issue_types = [issue['type'] for issue in issues]
        
        if 'high_missing' in issue_types:
            recommendations.append("Обнаружены поля с высокой долей пропущенных значений. "
                                  "Рассмотрите интерполяцию или исключение этих полей из анализа.")
        
        if 'high_zero_values' in issue_types:
            recommendations.append("Обнаружены поля с высокой долей нулевых значений. "
                                  "Проверьте корректность работы датчиков.")
        
        if 'high_outliers' in issue_types:
            recommendations.append("Обнаружены выбросы в данных. "
                                  "Рассмотрите применение фильтрации или методов обработки выбросов.")
        
        if 'non_monotonic_timestamps' in issue_types:
            recommendations.append("Нарушена монотонность временных меток. "
                                  "Рассмотрите сортировку данных по времени.")
        
        if not recommendations:
            if quality_score > 0.8:
                recommendations.append("Качество данных хорошее. Анализ может быть выполнен с высокой достоверностью.")
            else:
                recommendations.append("Качество данных удовлетворительное. Анализ возможен, но с ограничениями.")
        
        return recommendations
    
    def _get_field_statistics(self, df: pd.DataFrame, fields: List[str]) -> Dict[str, Dict]:
        """Возвращает статистику по каждому полю."""
        stats = {}
        for field in fields:
            if field in df.columns:
                series = df[field]
                # Если series это DataFrame (например, из-за мультииндекса), берем первый столбец
                if isinstance(series, pd.DataFrame):
                    if series.shape[1] > 0:
                        series = series.iloc[:, 0]
                    else:
                        # Пустой DataFrame, пропускаем
                        continue
                
                # Убедимся, что series это Series
                if isinstance(series, pd.Series):
                    stats[field] = {
                        'dtype': str(series.dtype),
                        'count': int(series.count()),
                        'missing': int(series.isnull().sum()),
                        'missing_ratio': float(series.isnull().mean()),
                    }
                    
                    if pd.api.types.is_numeric_dtype(series):
                        stats[field].update({
                            'min': float(series.min()),
                            'max': float(series.max()),
                            'mean': float(series.mean()),
                            'std': float(series.std()),
                            'median': float(series.median()),
                        })
                else:
                    # Если не Series, пропускаем
                    self.logger.warning(f"Поле {field} не является Series (тип: {type(series)}), статистика не собрана")
        return stats
    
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


# Утилитарная функция для быстрого использования
def validate_data_quality(
    df: pd.DataFrame,
    fields: Optional[List[str]] = None,
    zero_threshold: float = 1e-10,
    outlier_zscore: float = 3.0,
    missing_threshold: float = 0.3,
    value_ranges: Optional[Dict[str, Tuple[float, float]]] = None,
    ignore_klinlog_partial: bool = True,
    message_id_field: str = 'message_id'
) -> Dict[str, Any]:
    """
    Быстрая проверка качества данных.
    
    Args:
        df: DataFrame с данными.
        fields: Список полей для проверки.
        zero_threshold: Порог для нулевых значений.
        outlier_zscore: Z-score для выбросов.
        missing_threshold: Допустимая доля пропущенных значений.
        value_ranges: Пользовательские диапазоны значений.
        ignore_klinlog_partial: Игнорировать высокий процент NaN для полей KlinLog.
        message_id_field: Имя поля с идентификатором типа сообщения.
    
    Returns:
        Результаты валидации.
    """
    validator = DataQualityValidator(
        zero_threshold=zero_threshold,
        outlier_zscore=outlier_zscore,
        missing_threshold=missing_threshold,
        value_ranges=value_ranges,
        ignore_klinlog_partial=ignore_klinlog_partial,
        message_id_field=message_id_field
    )
    return validator.validate(df, fields)