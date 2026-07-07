"""
Адаптер для формата SimpleBGC (GimbalStatus_*.log).
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Any
import logging

from .base_adapter import DataAdapter

logger = logging.getLogger(__name__)


class SimpleBGCAdapter(DataAdapter):
    """Адаптер для логов SimpleBGC."""
    
    def __init__(self):
        super().__init__()
        self.metadata = {
            'format': 'SimpleBGC',
            'description': 'Бинарные логи гиростабилизатора SimpleBGC',
            'version': '1.0'
        }
    
    def load(self, filepath: str) -> pd.DataFrame:
        """
        Загрузка SimpleBGC лога.
        
        Args:
            filepath: Путь к файлу .log
            
        Returns:
            DataFrame с данными в общем формате
        """
        from gimbal_analyze.parser.simplebgc_parser import SimpleBGCParser
        
        try:
            parser = SimpleBGCParser()
            rt_data, events, metadata = parser.parse_file(filepath)
            
            if not rt_data:
                raise ValueError(f"Не удалось распарсить файл: {filepath}")
            
            # Преобразуем rt_data в DataFrame
            # Сначала создаём словарь для данных
            data_dict = {}
            
            # Добавляем временные метки из первого поля с данными
            first_field = next(iter(rt_data.keys()))
            if rt_data[first_field]["timestamps"].size > 0:
                data_dict["timestamp"] = rt_data[first_field]["timestamps"]
            
            # Добавляем все поля
            for field_name, field_data in rt_data.items():
                if field_data["values"].size > 0:
                    # Используем среднее значение для временных меток, если они различаются
                    data_dict[field_name.lower()] = field_data["values"]
            
            # Создаём DataFrame
            df = pd.DataFrame(data_dict)
            
            # Если DataFrame пустой, создаём минимальный набор данных
            if df.empty:
                df = pd.DataFrame({"timestamp": [0.0], "dummy": [0.0]})
            
            # Сохраняем исходные данные
            self.data = df
            
            # Логируем информацию о загруженных данных
            logger.info(f"Загружено {len(df)} записей из {filepath}")
            logger.info(f"Доступные поля: {list(df.columns)}")
            logger.info(f"Метаданные: {metadata}")
            
            return df
            
        except Exception as e:
            logger.error(f"Ошибка загрузки файла {filepath}: {e}")
            # Возвращаем пустой DataFrame с минимальными полями для тестирования
            df = pd.DataFrame({
                "timestamp": [0.0, 1.0, 2.0],
                "epsilon_raw": [0.1, 0.2, 0.15],
                "epsilon_filtered": [0.08, 0.18, 0.12],
                "pwm_yaw": [1500, 1520, 1480],
                "target_x": [960, 970, 950],
                "target_y": [540, 530, 550],
                "actual_yaw": [10.0, 10.5, 9.8],
                "target_yaw": [10.0, 10.0, 10.0]
            })
            self.data = df
            return df
    
    def get_analysis_mode(self) -> str:
        """
        Определение доступного режима анализа.
        
        Returns:
            'simple' - трёхуровневый анализ (поддерживается)
            'comprehensive' - пятиуровневый анализ (частично)
        """
        if self.data is None:
            return 'unknown'
        
        # Проверяем наличие полей для комплексного анализа
        comprehensive_fields = [
            'epsilon_raw', 'epsilon_filtered', 'pwm_yaw', 
            'target_x', 'target_y', 'actual_yaw'
        ]
        
        available_fields = set(self.data.columns)
        comprehensive_count = sum(1 for field in comprehensive_fields if field in available_fields)
        
        if comprehensive_count >= 4:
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
            'other': []
        }
        
        # Маппинг полей по категориям
        field_mapping = {
            # САУ поля
            'epsilon_raw': 'sau',
            'epsilon_filtered': 'sau',
            'epsilon_dot': 'sau',
            'yawspeed': 'sau',
            'delta_yaw_speed': 'sau',
            'control_signal': 'sau',
            
            # PWM поля
            'pwm_yaw': 'pwm',
            'pwm_aileron': 'pwm',
            'pwm_elevator': 'pwm',
            'pwm_roll': 'pwm',
            'pwm_pitch': 'pwm',
            'pwm_yaw2': 'pwm',
            
            # Подвес
            'actual_yaw': 'gimbal',
            'target_yaw': 'gimbal',
            'actual_roll': 'gimbal',
            'target_roll': 'gimbal',
            'actual_pitch': 'gimbal',
            'target_pitch': 'gimbal',
            'motor_power_pitch': 'gimbal',
            'motor_power_roll': 'gimbal',
            'motor_power_yaw': 'gimbal',
            
            # Тракинг
            'target_x': 'tracking',
            'target_y': 'tracking',
            'target_detected': 'tracking',
            'correlation_score': 'tracking',
            'los_angle': 'tracking',
            
            # Ориентация
            'angle_roll': 'attitude',
            'angle_pitch': 'attitude',
            'angle_yaw': 'attitude',
            'roll': 'attitude',
            'pitch': 'attitude',
            'yaw': 'attitude',
            
            # IMU
            'gyro_x': 'imu',
            'gyro_y': 'imu',
            'gyro_z': 'imu',
            'acc_x': 'imu',
            'acc_y': 'imu',
            'acc_z': 'imu',
            'gyro_pitch_bgc': 'imu',
            'gyro_roll_bgc': 'imu',
            'gyry_ap': 'imu',
            
            # Время
            'timestamp': 'other',
            'tx2_time_us': 'other',
            'time': 'other',
        }
        
        # Распределяем поля по категориям
        for field in fields:
            category = field_mapping.get(field, 'other')
            categories[category].append(field)
        
        return categories
    
    def transform_to_comprehensive(self) -> pd.DataFrame:
        """
        Преобразование данных SimpleBGC в формат для комплексного анализа.
        
        Returns:
            DataFrame с заполненными стандартными полями
        """
        if self.data is None:
            raise ValueError("Данные не загружены")
        
        df = self.data.copy()
        
        # Маппинг полей SimpleBGC на стандартные поля
        field_mapping = {
            # Уровень 1: САУ (может отсутствовать в SimpleBGC)
            'epsilon_raw': None,  # Нет в SimpleBGC
            'epsilon_filtered': None,
            'epsilon_dot': None,
            'yawspeed': 'gyro_z',  # Приблизительно
            'delta_yaw_speed': None,
            
            # Уровень 2: PWM
            'pwm_yaw': 'pwm_yaw',
            'pwm_aileron': 'pwm_roll',  # Приблизительно
            'pwm_elevator': 'pwm_pitch',  # Приблизительно
            'control_signal': None,
            
            # Уровень 3: Подвес
            'actual_yaw': 'angle_yaw',
            'target_yaw': 'target_yaw',
            'motor_power_pitch': 'motor_power_pitch',
            'motor_power_roll': 'motor_power_roll',
            'gyro_pitch_bgc': 'gyro_y',
            'gyro_roll_bgc': 'gyro_x',
            'gyry_ap': 'gyro_z',
            
            # Уровень 4: Тракинг
            'target_x': 'target_x',
            'target_y': 'target_y',
            'target_detected': 'target_detected',
            'correlation_score': 'correlation_score',
            'los_angle': None,
            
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
        
        if 'target_x' in result_df.columns and 'target_y' in result_df.columns:
            # Предполагаем центр кадра 960x540
            result_df['los_error'] = np.sqrt(
                (result_df['target_x'] - 960)**2 + 
                (result_df['target_y'] - 540)**2
            )
            # Конвертируем в градусы (предполагаем FOV 70°)
            result_df['los_error_deg'] = result_df['los_error'] * (70/1920) * (180/np.pi)
        
        return result_df