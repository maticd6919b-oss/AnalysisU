"""
Валидатор качества данных с полной поддержкой KlinLog (Версия 2).

Проверяет данные на наличие проблем: нулевые значения, выбросы, пропуски,
некорректные диапазоны значений, целостность временных рядов.

Особенности для KlinLog:
1. Учитывает структуру 17 сообщений KlinLog
2. Правильные коэффициенты масштабирования для полей SimpleBGC, САУ Клин и MAVLink
3. Увеличенные пороги для пропусков и нулевых значений для KlinLog полей
4. Уменьшенные штрафы для проблем KlinLog
5. Поддержка полей после FieldMapper_v3
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional, Any, Set
import logging
from scipy import stats

logger = logging.getLogger(__name__)


class DataQualityValidatorV2:
    """Валидатор качества данных с полной поддержкой KlinLog."""
    
    # Коэффициенты масштабирования из accurate_variable_mapping_v2.md
    SCALING_FACTORS = {
        # SimpleBGC углы (миллиградусы → градусы)
        'angle_simplebgc': 0.02197265625,  # int16 → градусы
        
        # SimpleBGC гироскоп (int16 → град/с)
        'gyro_simplebgc': 0.061037,  # int16 → град/с
        
        # SimpleBGC акселерометр (int16 → g)
        'acc_simplebgc': 1/512.0,  # 1/512, int16 → g
        
        # Углы БПЛА (радианы → градусы)
        'angle_uav': 57.2957795131,  # радианы → градусы
        
        # Угловые скорости БПЛА (рад/с → град/с)
        'gyro_uav': 57.2957795131,  # радианы → градусы
        
        # PWM (микросекунды → миллисекунды)
        'pwm': 0.001,  # микросекунды → миллисекунды
    }
    
    # Поля KlinLog по типам сообщений (17 сообщений)
    KLINLOG_MESSAGE_FIELDS = {
        1: {  # REALTIME_DATA_4 (SimpleBGC)
            'fields': [
                'ACC_DATA_ROLL', 'GYRO_DATA_ROLL', 'ACC_DATA_PITCH', 'GYRO_DATA_PITCH',
                'ACC_DATA_YAW', 'GYRO_DATA_YAW', 'SERIAL_ERR_CNT', 'SYSTEM_ERROR',
                'SYSTEM_SUB_ERROR', 'RC_ROLL', 'RC_PITCH', 'RC_YAW', 'RC_CMD',
                'EXT_FC_ROLL', 'EXT_FC_PITCH', 'IMU_ANGLE_ROLL', 'IMU_ANGLE_PITCH',
                'IMU_ANGLE_YAW', 'FRAME_IMU_ANGLE_ROLL', 'FRAME_IMU_ANGLE_PITCH',
                'FRAME_IMU_ANGLE_YAW', 'TARGET_ANGLE_ROLL', 'TARGET_ANGLE_PITCH',
                'TARGET_ANGLE_YAW', 'CYCLE_TIME', 'I2C_ERROR_COUNT', 'ERROR_CODE',
                'BAT_LEVEL', 'RT_DATA_FLAGS', 'CUR_IMU', 'CUR_PROFILE',
                'MOTOR_POWER_ROLL', 'MOTOR_POWER_PITCH', 'MOTOR_POWER_YAW',
                'FRAME_CAM_ANGLE_ROLL', 'FRAME_CAM_ANGLE_PITCH', 'FRAME_CAM_ANGLE_YAW',
                'BALANCE_ERROR_ROLL', 'BALANCE_ERROR_PITCH', 'BALANCE_ERROR_YAW',
                'MAG_DATA_ROLL', 'MAG_DATA_PITCH', 'MAG_DATA_YAW',
                'IMU_TEMPERATURE', 'FRAME_TEMPERATURE', 'IMU_G_ERR', 'IMU_H_ERR',
                'MOTOR_OUT_ROLL', 'MOTOR_OUT_PITCH', 'MOTOR_OUT_YAW', 'CALIB_MODE',
                'CAN_IMU_EXT_SENS_ERR', 'ACTUAL_ANGLE_ROLL', 'ACTUAL_ANGLE_PITCH',
                'ACTUAL_ANGLE_YAW'
            ],
            'description': 'Данные подвеса SimpleBGC32',
            'frequency': '100-1000 Гц'
        },
        2: {  # TRACKER_OFFSET_ANGLES
            'fields': ['tracker_offset_x', 'tracker_offset_y'],
            'description': 'Смещение цели в кадре',
            'frequency': '25 Гц'
        },
        3: {  # CLICK
            'fields': ['click_pitch_angle', 'click_yaw_angle'],
            'description': 'Углы кликов (управление)',
            'frequency': '25 Гц'
        },
        4: {  # GIMBAL_CONTROL
            'fields': ['yaw_control_angle', 'pitch_control_angle',
                      'yaw_control_speed', 'pitch_control_speed'],
            'description': 'Управление подвесом',
            'frequency': '25 Гц'
        },
        5: {  # KLIN_FORSING_SUM
            'fields': ['frc_stretcher', 'frc_integral', 'integral_k', 'frc_sum'],
            'description': 'Интегральный форсинг',
            'frequency': '25 Гц'
        },
        6: {  # KLIN_FORSING_PROP
            'fields': ['prop_k', 'frc_prop'],
            'description': 'Пропорциональный форсинг',
            'frequency': '25 Гц'
        },
        7: {  # KLIN_FORSING_DIFF
            'fields': ['diff_k', 'frc_diff'],
            'description': 'Дифференциальный форсинг',
            'frequency': '25 Гц'
        },
        8: {  # KLIN_ROLL_OUTPUT
            'fields': ['roll_pid_angle', 'roll_output_angle'],
            'description': 'Выход по крену',
            'frequency': '25 Гц'
        },
        9: {  # KLIN_PITCH_OUTPUT
            'fields': ['target_angle', 'pitch_output_angle'],
            'description': 'Выход по тангажу',
            'frequency': '25 Гц'
        },
        10: {  # KLIN_YAW_OUTPUT
            'fields': ['yaw_output_angle'],
            'description': 'Выход по рысканью',
            'frequency': '25 Гц'
        },
        11: {  # KLIN_PWM_OUTPUT
            'fields': ['roll_pwm', 'pitch_pwm', 'gas_pwm', 'yaw_pwm'],
            'description': 'PWM команды',
            'frequency': '25 Гц'
        },
        12: {  # UAV_ATTITUDE
            'fields': ['uav_roll', 'uav_pitch', 'uav_yaw',
                      'uav_roll_speed', 'uav_pitch_speed', 'uav_yaw_speed'],
            'description': 'Ориентация БПЛА',
            'frequency': '10-25 Гц'
        },
        13: {  # UAV_VFR
            'fields': ['uav_airspeed', 'uav_alt'],
            'description': 'Скорость и высота БПЛА',
            'frequency': '10 Гц'
        },
        14: {  # KLIN_DISTANCE
            'fields': ['ground_distance_target'],
            'description': 'Расстояние до цели',
            'frequency': '25 Гц'
        },
        15: {  # KLIN_DELTA_ANGLES
            'fields': ['target_angle_yaw', 'target_angle_pitch'],
            'description': 'Угловые ошибки',
            'frequency': '25 Гц'
        },
        16: {  # KLIN_ATTACK_STATE
            'fields': ['att_state'],
            'description': 'Состояние атаки',
            'frequency': '1 Гц'
        },
        17: {  # TRACKER_STATE
            'fields': ['trs_state'],
            'description': 'Состояние трекера',
            'frequency': '25 Гц'
        }
    }
    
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
        
        # Собираем все поля KlinLog
        self._all_klinlog_fields = []
        for msg_id, info in self.KLINLOG_MESSAGE_FIELDS.items():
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
        
        # Стандартные диапазоны для известных полей
        self._default_ranges = self._build_default_ranges()
        
        # Поля, которые могут иметь постоянные значения (не считать проблемой)
        self._allowed_constant_fields = self._build_allowed_constant_fields()
        
        # Критические поля, которые не должны быть нулевыми
        self._critical_fields = self._build_critical_fields()
        
        self.logger = logger
    
    def _build_default_ranges(self) -> Dict[str, Tuple[float, float]]:
        """Построение диапазонов значений для всех полей."""
        ranges = {
            # PWM поля (могут быть в разных единицах)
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
            
            # Углы IMU (градусы)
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
        
        # Диапазоны для сырых полей KlinLog (до масштабирования)
        # Углы SimpleBGC (миллиградусы)
        for field in ['ACTUAL_ANGLE', 'FRAME_IMU_ANGLE', 'TARGET_ANGLE', 
                     'FRAME_CAM_ANGLE', 'BALANCE_ERROR', 'IMU_ANGLE']:
            for axis in ['ROLL', 'PITCH', 'YAW']:
                field_name = f'{field}_{axis}'
                ranges[field_name] = (-32768.0, 32767.0)  # int16 диапазон
        
        # Гиро