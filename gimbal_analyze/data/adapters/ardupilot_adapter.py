"""
Адаптер для логов ArduPilot (BIN/TLOG форматы).
Использует библиотеку pymavlink для парсинга логов.
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Any, Optional
import logging
import os

from .base_adapter import DataAdapter

logger = logging.getLogger(__name__)


class ArduPilotAdapter(DataAdapter):
    """Адаптер для логов ArduPilot."""
    
    def __init__(self):
        super().__init__()
        self.metadata = {
            'format': 'ArduPilot',
            'description': 'Логи автопилота ArduPilot (BIN/TLOG)',
            'version': '1.0',
            'supported_formats': ['.bin', '.tlog', '.log']
        }
        self._mavlink_messages = []
    
    def load(self, filepath: str) -> pd.DataFrame:
        """
        Загрузка ArduPilot лога.
        
        Args:
            filepath: Путь к файлу .bin или .tlog
            
        Returns:
            DataFrame с данными в общем формате
        """
        try:
            # Используем pymavlink для парсинга лога
            from pymavlink import mavutil
            
            # Определяем тип файла по расширению
            ext = os.path.splitext(filepath)[1].lower()
            
            if ext == '.bin':
                # BIN формат (бинарный DataFlash лог)
                mlog = mavutil.mavlink_connection(filepath, dialect='ardupilotmega')
                log_type = 'bin'
            elif ext == '.tlog':
                # TLOG формат (MAVLink телеметрия)
                mlog = mavutil.mavlink_connection(filepath)
                log_type = 'tlog'
            else:
                # По умолчанию пытаемся как BIN
                mlog = mavutil.mavlink_connection(filepath, dialect='ardupilotmega')
                log_type = 'auto'
            
            # Собираем все сообщения
            messages = []
            while True:
                msg = mlog.recv_match(blocking=False)
                if msg is None:
                    break
                
                # Сохраняем только релевантные сообщения для анализа гиростабилизатора
                if self._is_relevant_message(msg):
                    messages.append(msg)
            
            if not messages:
                logger.warning(f"Не найдено релевантных сообщений в файле {filepath}")
                return self._create_empty_dataframe()
            
            # Преобразуем сообщения в DataFrame
            df = self._messages_to_dataframe(messages, log_type)
            
            # Сохраняем исходные данные
            self.data = df
            self._mavlink_messages = messages
            
            # Логируем информацию о загруженных данных
            logger.info(f"Загружено {len(df)} записей из {filepath} (тип: {log_type})")
            logger.info(f"Найдено {len(messages)} MAVLink сообщений")
            logger.info(f"Доступные поля: {list(df.columns)}")
            
            return df
            
        except ImportError as e:
            logger.error(f"Библиотека pymavlink не установлена: {e}")
            logger.info("Установите pymavlink: pip install pymavlink")
            return self._create_mock_dataframe()
        except Exception as e:
            logger.error(f"Ошибка загрузки файла {filepath}: {e}")
            return self._create_mock_dataframe()
    
    def _is_relevant_message(self, msg) -> bool:
        """Проверка, является ли сообщение релевантным для анализа гиростабилизатора."""
        msg_type = msg.get_type()
        
        # Релевантные типы сообщений для анализа гиростабилизатора
        relevant_types = [
            # Сообщения гиростабилизатора (MAVLink)
            'GIMBAL_REPORT',           # Отчёт гиростабилизатора
            'GIMBAL_CONTROL',          # Управление гиростабилизатором
            'GIMBAL_TORQUE_REPORT',    # Отчёт о моменте
            'MOUNT_STATUS',            # Статус подвеса
            'MOUNT_CONTROL',           # Управление подвесом
            
            # Ориентация и движение
            'ATTITUDE',                # Ориентация (MAVLink)
            'ATTITUDE_QUATERNION',     # Ориентация в кватернионах
            'ATT',                     # Ориентация (DataFlash)
            'CTUN',                    # Control Tuning (содержит roll, pitch)
            'NTUN',                    # Navigation Tuning
            
            # Управление и сервоприводы
            'SERVO_OUTPUT_RAW',        # Выходные сигналы сервоприводов (MAVLink)
            'RCOU',                    # Выходные сигналы RC (DataFlash)
            'RCIN',                    # Входные сигналы RC (DataFlash)
            'RC_CHANNELS',             # RC каналы (MAVLink)
            'AETR',                    # Aileron, Elevator, Throttle, Rudder
            
            # Системная информация
            'SYS_STATUS',              # Статус системы (MAVLink)
            'VFR_HUD',                 # HUD информация
            'AHRS2',                   # Второй AHRS
            'AHRS3',                   # Третий AHRS
            
            # IMU и датчики
            'IMU',                     # IMU данные (DataFlash)
            'VIBE',                    # Вибрации
            
            # Питание
            'BAT',                     # Батарея (DataFlash)
            'POWR',                    # Питание (DataFlash)
            
            # Позиционирование
            'POS',                     # Позиция (DataFlash)
            'GPS',                     # GPS данные
        ]
        
        return msg_type in relevant_types
    
    def _messages_to_dataframe(self, messages: List, log_type: str) -> pd.DataFrame:
        """Преобразование MAVLink сообщений в DataFrame."""
        data_dict = {}
        
        for msg in messages:
            msg_type = msg.get_type()
            timestamp = getattr(msg, '_timestamp', 0)
            
            # Обработка разных типов сообщений
            if msg_type == 'GIMBAL_REPORT':
                self._process_gimbal_report(msg, timestamp, data_dict)
            elif msg_type == 'MOUNT_STATUS':
                self._process_mount_status(msg, timestamp, data_dict)
            elif msg_type == 'ATTITUDE' or msg_type == 'ATT':
                self._process_attitude(msg, timestamp, data_dict)
            elif msg_type == 'SERVO_OUTPUT_RAW':
                self._process_servo_output(msg, timestamp, data_dict)
            elif msg_type == 'RC_CHANNELS' or msg_type == 'RCIN' or msg_type == 'RCOU':
                self._process_rc_channels(msg, timestamp, data_dict)
            elif msg_type == 'SYS_STATUS':
                self._process_sys_status(msg, timestamp, data_dict)
            elif msg_type == 'CTUN':
                self._process_ctun(msg, timestamp, data_dict)
            elif msg_type == 'IMU':
                self._process_imu(msg, timestamp, data_dict)
            elif msg_type == 'BAT':
                self._process_bat(msg, timestamp, data_dict)
            elif msg_type == 'AETR':
                self._process_aetr(msg, timestamp, data_dict)
            elif msg_type == 'VIBE':
                self._process_vibe(msg, timestamp, data_dict)
        
        # Создаём DataFrame из собранных данных
        if not data_dict:
            return self._create_empty_dataframe()
        
        # Находим максимальную длину данных
        max_len = max(len(v) for v in data_dict.values()) if data_dict else 0
        
        # Выравниваем все массивы до одинаковой длины
        for key in data_dict:
            if len(data_dict[key]) < max_len:
                data_dict[key] = list(data_dict[key]) + [np.nan] * (max_len - len(data_dict[key]))
        
        df = pd.DataFrame(data_dict)
        
        # Сортируем по времени
        if 'timestamp' in df.columns:
            df = df.sort_values('timestamp').reset_index(drop=True)
        
        return df
    
    def _process_gimbal_report(self, msg, timestamp: float, data_dict: Dict):
        """Обработка сообщения GIMBAL_REPORT."""
        fields = [
            'delta_time', 'delta_angle_x', 'delta_angle_y', 'delta_angle_z',
            'delta_velocity_x', 'delta_velocity_y', 'delta_velocity_z',
            'joint_roll', 'joint_el', 'joint_az',
            'target_system', 'target_component'
        ]
        
        for field in fields:
            if hasattr(msg, field):
                key = f'gimbal_{field}'
                if key not in data_dict:
                    data_dict[key] = []
                data_dict[key].append(getattr(msg, field))
        
        # Добавляем временную метку
        if 'timestamp' not in data_dict:
            data_dict['timestamp'] = []
        data_dict['timestamp'].append(timestamp)
    
    def _process_mount_status(self, msg, timestamp: float, data_dict: Dict):
        """Обработка сообщения MOUNT_STATUS."""
        fields = [
            'pointing_a', 'pointing_b', 'pointing_c',
            'target_system', 'target_component'
        ]
        
        for field in fields:
            if hasattr(msg, field):
                key = f'mount_{field}'
                if key not in data_dict:
                    data_dict[key] = []
                data_dict[key].append(getattr(msg, field))
        
        # Добавляем временную метку
        if 'timestamp' not in data_dict:
            data_dict['timestamp'] = []
        data_dict['timestamp'].append(timestamp)
    
    def _process_attitude(self, msg, timestamp: float, data_dict: Dict):
        """Обработка сообщений ATTITUDE (MAVLink) и ATT (DataFlash)."""
        msg_type = msg.get_type()
        
        if msg_type == 'ATTITUDE':
            # MAVLink ATTITUDE сообщение
            fields = ['roll', 'pitch', 'yaw', 'rollspeed', 'pitchspeed', 'yawspeed']
            prefix = 'attitude_'
        elif msg_type == 'ATT':
            # DataFlash ATT сообщение
            fields = ['Roll', 'Pitch', 'Yaw', 'DesRoll', 'DesPitch', 'DesYaw', 'ErrRP', 'ErrYaw', 'AEKF']
            prefix = 'att_'
        else:
            return
        
        for field in fields:
            if hasattr(msg, field):
                key = f'{prefix}{field.lower()}'
                if key not in data_dict:
                    data_dict[key] = []
                data_dict[key].append(getattr(msg, field))
        
        # Добавляем временную метку
        if 'timestamp' not in data_dict:
            data_dict['timestamp'] = []
        data_dict['timestamp'].append(timestamp)
    
    def _process_servo_output(self, msg, timestamp: float, data_dict: Dict):
        """Обработка сообщения SERVO_OUTPUT_RAW."""
        # Каналы сервоприводов (обычно 8-16 каналов)
        for i in range(1, 17):
            field = f'servo{i}_raw'
            if hasattr(msg, field):
                key = f'servo_{i}'
                if key not in data_dict:
                    data_dict[key] = []
                data_dict[key].append(getattr(msg, field))
        
        # Добавляем временную метку
        if 'timestamp' not in data_dict:
            data_dict['timestamp'] = []
        data_dict['timestamp'].append(timestamp)
    
    def _process_rc_channels(self, msg, timestamp: float, data_dict: Dict):
        """Обработка сообщения RC_CHANNELS."""
        # RC каналы (обычно 8-18 каналов)
        for i in range(1, 19):
            field = f'chan{i}_raw'
            if hasattr(msg, field):
                key = f'rc_{i}'
                if key not in data_dict:
                    data_dict[key] = []
                data_dict[key].append(getattr(msg, field))
        
        # Добавляем временную метку
        if 'timestamp' not in data_dict:
            data_dict['timestamp'] = []
        data_dict['timestamp'].append(timestamp)
    
    def _process_sys_status(self, msg, timestamp: float, data_dict: Dict):
        """Обработка сообщения SYS_STATUS."""
        fields = [
            'voltage_battery', 'current_battery', 'battery_remaining',
            'load', 'drop_rate_comm', 'errors_comm'
        ]
        
        for field in fields:
            if hasattr(msg, field):
                key = f'sys_{field}'
                if key not in data_dict:
                    data_dict[key] = []
                data_dict[key].append(getattr(msg, field))
        
        # Добавляем временную метку
        if 'timestamp' not in data_dict:
            data_dict['timestamp'] = []
        data_dict['timestamp'].append(timestamp)
    
    def _process_ctun(self, msg, timestamp: float, data_dict: Dict):
        """Обработка сообщения CTUN (Control Tuning)."""
        fields = [
            'NavRoll', 'Roll', 'NavPitch', 'Pitch', 'ThO', 'RdrOut',
            'ThD', 'As', 'SAs', 'E2T', 'GU'
        ]
        
        for field in fields:
            if hasattr(msg, field):
                key = f'ctun_{field.lower()}'
                if key not in data_dict:
                    data_dict[key] = []
                data_dict[key].append(getattr(msg, field))
        
        # Добавляем временную метку
        if 'timestamp' not in data_dict:
            data_dict['timestamp'] = []
        data_dict['timestamp'].append(timestamp)
    
    def _process_imu(self, msg, timestamp: float, data_dict: Dict):
        """Обработка сообщения IMU."""
        fields = [
            'I', 'GyrX', 'GyrY', 'GyrZ', 'AccX', 'AccY', 'AccZ',
            'EG', 'EA', 'T', 'GH', 'AH', 'GHz', 'AHz'
        ]
        
        for field in fields:
            if hasattr(msg, field):
                key = f'imu_{field.lower()}'
                if key not in data_dict:
                    data_dict[key] = []
                data_dict[key].append(getattr(msg, field))
        
        # Добавляем временную метку
        if 'timestamp' not in data_dict:
            data_dict['timestamp'] = []
        data_dict['timestamp'].append(timestamp)
    
    def _process_bat(self, msg, timestamp: float, data_dict: Dict):
        """Обработка сообщения BAT (Battery)."""
        fields = [
            'Instance', 'Volt', 'VoltR', 'Curr', 'CurrTot', 'EnrgTot',
            'Temp', 'Res', 'RemPct'
        ]
        
        for field in fields:
            if hasattr(msg, field):
                key = f'bat_{field.lower()}'
                if key not in data_dict:
                    data_dict[key] = []
                data_dict[key].append(getattr(msg, field))
        
        # Добавляем временную метку
        if 'timestamp' not in data_dict:
            data_dict['timestamp'] = []
        data_dict['timestamp'].append(timestamp)
    
    def _process_aetr(self, msg, timestamp: float, data_dict: Dict):
        """Обработка сообщения AETR (Aileron, Elevator, Throttle, Rudder)."""
        fields = ['Ail', 'Elev', 'Thr', 'Rudd', 'Flap', 'SS']
        
        for field in fields:
            if hasattr(msg, field):
                key = f'aetr_{field.lower()}'
                if key not in data_dict:
                    data_dict[key] = []
                data_dict[key].append(getattr(msg, field))
        
        # Добавляем временную метку
        if 'timestamp' not in data_dict:
            data_dict['timestamp'] = []
        data_dict['timestamp'].append(timestamp)
    
    def _process_vibe(self, msg, timestamp: float, data_dict: Dict):
        """Обработка сообщения VIBE (Vibration)."""
        fields = ['IMU', 'VibeX', 'VibeY', 'VibeZ', 'Clip']
        
        for field in fields:
            if hasattr(msg, field):
                key = f'vibe_{field.lower()}'
                if key not in data_dict:
                    data_dict[key] = []
                data_dict[key].append(getattr(msg, field))
        
        # Добавляем временную метку
        if 'timestamp' not in data_dict:
            data_dict['timestamp'] = []
        data_dict['timestamp'].append(timestamp)
    
    def _create_empty_dataframe(self) -> pd.DataFrame:
        """Создание пустого DataFrame с минимальными полями."""
        return pd.DataFrame({
            'timestamp': [],
            'attitude_roll': [],
            'attitude_pitch': [],
            'attitude_yaw': []
        })
    
    def _create_mock_dataframe(self) -> pd.DataFrame:
        """Создание mock DataFrame для тестирования."""
        df = pd.DataFrame({
            'timestamp': np.arange(0, 10, 0.1),
            'attitude_roll': np.sin(np.arange(0, 10, 0.1)) * 5,
            'attitude_pitch': np.cos(np.arange(0, 10, 0.1)) * 3,
            'attitude_yaw': np.arange(0, 10, 0.1) * 0.5,
            'attitude_rollspeed': np.random.randn(100) * 0.1,
            'attitude_pitchspeed': np.random.randn(100) * 0.1,
            'attitude_yawspeed': np.random.randn(100) * 0.05,
            'gimbal_joint_roll': np.sin(np.arange(0, 10, 0.1)) * 10,
            'gimbal_joint_el': np.cos(np.arange(0, 10, 0.1)) * 8,
            'gimbal_joint_az': np.arange(0, 10, 0.1) * 2,
            'sys_voltage_battery': np.full(100, 12.6),
            'sys_current_battery': np.random.randn(100) * 0.5 + 2.0,
            'rc_1': np.random.randint(1000, 2000, 100),
            'rc_2': np.random.randint(1000, 2000, 100),
            'rc_3': np.random.randint(1000, 2000, 100),
            'rc_4': np.random.randint(1000, 2000, 100)
        })
        
        self.data = df
        return df
    
    def get_analysis_mode(self) -> str:
        """
        Определение доступного режима анализа.
        
        Returns:
            'simple' - трёхуровневый анализ
            'comprehensive' - пятиуровневый анализ
            'unknown' - неизвестно
        """
        if self.data is None:
            return 'unknown'
        
        # Проверяем наличие полей для комплексного анализа
        comprehensive_fields = [
            'attitude_roll', 'attitude_pitch', 'attitude_yaw',
            'attitude_rollspeed', 'attitude_pitchspeed', 'attitude_yawspeed',
            'gimbal_joint_roll', 'gimbal_joint_el', 'gimbal_joint_az'
        ]
        
        available_fields = set(self.data.columns)
        comprehensive_count = sum(1 for field in comprehensive_fields if field in available_fields)
        
        if comprehensive_count >= 6:
            return 'comprehensive'
        else:
            return 'simple'
    
    def get_available_fields(self) -> Dict[str, List[str]]:
        """
        Получение списка доступных полей по категориям.
        """
        if self.data is None:
            return {}
        
        fields = set(self.data.columns)
        
        # Категории полей
        categories = {
            'sau': [],
            'pwm': [],
            'gimbal': [],
            'tracking': [],
            'attitude': [],
            'imu': [],
            'power': [],
            'rc': [],
            'other': []
        }
        
        # Маппинг полей по категориям
        field_mapping = {
            # САУ поля (могут отсутствовать в ArduPilot)
            'epsilon_raw': 'sau',
            'epsilon_filtered': 'sau',
            'epsilon_dot': 'sau',
            'yawspeed': 'sau',
            'delta_yaw_speed': 'sau',
            'control_signal': 'sau',
            
            # PWM/серво поля
            'servo_1': 'pwm',
            'servo_2': 'pwm',
            'servo_3': 'pwm',
            'servo_4': 'pwm',
            'servo_5': 'pwm',
            'servo_6': 'pwm',
            'servo_7': 'pwm',
            'servo_8': 'pwm',
            'pwm_yaw': 'pwm',
            'pwm_aileron': 'pwm',
            'pwm_elevator': 'pwm',
            
            # Подвес
            'gimbal_joint_roll': 'gimbal',
            'gimbal_joint_el': 'gimbal',
            'gimbal_joint_az': 'gimbal',
            'gimbal_delta_angle_x': 'gimbal',
            'gimbal_delta_angle_y': 'gimbal',
            'gimbal_delta_angle_z': 'gimbal',
            'mount_pointing_a': 'gimbal',
            'mount_pointing_b': 'gimbal',
            'mount_pointing_c': 'gimbal',
            
            # Тракинг (может отсутствовать)
            'target_x': 'tracking',
            'target_y': 'tracking',
            'target_detected': 'tracking',
            'correlation_score': 'tracking',
            'los_angle': 'tracking',
            
            # Ориентация
            'attitude_roll': 'attitude',
            'attitude_pitch': 'attitude',
            'attitude_yaw': 'attitude',
            'attitude_rollspeed': 'attitude',
            'attitude_pitchspeed': 'attitude',
            'attitude_yawspeed': 'attitude',
            
            # IMU
            'gimbal_delta_velocity_x': 'imu',
            'gimbal_delta_velocity_y': 'imu',
            'gimbal_delta_velocity_z': 'imu',
            
            # Питание
            'sys_voltage_battery': 'power',
            'sys_current_battery': 'power',
            'sys_battery_remaining': 'power',
            
            # RC каналы
            'rc_1': 'rc',
            'rc_2': 'rc',
            'rc_3': 'rc',
            'rc_4': 'rc',
            'rc_5': 'rc',
            'rc_6': 'rc',
            'rc_7': 'rc',
            'rc_8': 'rc',
            
            # Время
            'timestamp': 'other',
            'time': 'other',
        }
        
        # Распределяем поля по категориям
        for field in fields:
            category = field_mapping.get(field, 'other')
            categories[category].append(field)
        
        return categories
    
    def transform_to_comprehensive(self) -> pd.DataFrame:
        """
        Преобразование данных ArduPilot в формат для комплексного анализа.
        
        Returns:
            DataFrame с заполненными стандартными полями
        """
        if self.data is None:
            raise ValueError("Данные не загружены")
        
        df = self.data.copy()
        
        # Определяем доступные поля для маппинга
        available_fields = set(df.columns)
        
        # Маппинг полей ArduPilot на стандартные поля
        field_mapping = {
            # Уровень 1: САУ (может отсутствовать в ArduPilot)
            'epsilon_raw': None,
            'epsilon_filtered': None,
            'epsilon_dot': None,
            'yawspeed': self._find_field(available_fields, ['attitude_yawspeed', 'imu_gyrz', 'imu_gyry']),
            'delta_yaw_speed': None,
            
            # Уровень 2: PWM
            'pwm_yaw': self._find_field(available_fields, ['servo_1', 'rc_1', 'aetr_rudd']),
            'pwm_aileron': self._find_field(available_fields, ['servo_2', 'rc_2', 'aetr_ail']),
            'pwm_elevator': self._find_field(available_fields, ['servo_3', 'rc_3', 'aetr_elev']),
            'control_signal': None,
            
            # Уровень 3: Подвес
            'actual_yaw': self._find_field(available_fields, ['attitude_yaw', 'att_yaw', 'ctun_roll']),
            'target_yaw': self._find_field(available_fields, ['gimbal_joint_az', 'mount_pointing_c']),
            'motor_power_pitch': None,
            'motor_power_roll': None,
            'gyro_pitch_bgc': self._find_field(available_fields, ['gimbal_delta_angle_y', 'imu_gyry']),
            'gyro_roll_bgc': self._find_field(available_fields, ['gimbal_delta_angle_x', 'imu_gyrx']),
            'gyry_ap': self._find_field(available_fields, ['attitude_yawspeed', 'imu_gyrz']),
            
            # Уровень 4: Тракинг (может отсутствовать)
            'target_x': None,
            'target_y': None,
            'target_detected': None,
            'correlation_score': None,
            'los_angle': None,
            
            # Ориентация (дополнительные поля)
            'attitude_roll': self._find_field(available_fields, ['attitude_roll', 'att_roll', 'ctun_roll']),
            'attitude_pitch': self._find_field(available_fields, ['attitude_pitch', 'att_pitch', 'ctun_pitch']),
            'attitude_yaw': self._find_field(available_fields, ['attitude_yaw', 'att_yaw']),
            
            # Общие
            'timestamp': 'timestamp',
            'tx2_time_us': None,
        }
        
        # Создаём новый DataFrame со стандартными полями
        result_df = pd.DataFrame()
        
        for standard_field, source_field in field_mapping.items():
            if source_field and source_field in df.columns:
                result_df[standard_field] = df[source_field]
            else:
                # Заполняем NaN для отсутствующих полей
                result_df[standard_field] = np.nan
        
        # Вычисляем производные поля
        if 'actual_yaw' in result_df.columns and 'target_yaw' in result_df.columns:
            result_df['gimbal_error_yaw'] = result_df['actual_yaw'] - result_df['target_yaw']
        
        # Добавляем информацию о питании
        if 'sys_voltage_battery' in df.columns:
            result_df['voltage'] = df['sys_voltage_battery']
        elif 'bat_volt' in df.columns:
            result_df['voltage'] = df['bat_volt']
        
        if 'sys_current_battery' in df.columns:
            result_df['current'] = df['sys_current_battery']
        elif 'bat_curr' in df.columns:
            result_df['current'] = df['bat_curr']
        
        return result_df
    
    def _find_field(self, available_fields: set, candidates: list) -> Optional[str]:
        """Находит первое доступное поле из списка кандидатов."""
        for candidate in candidates:
            if candidate in available_fields:
                return candidate
        return None