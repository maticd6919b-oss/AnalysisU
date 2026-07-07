"""
Базовый класс адаптера данных.
Определяет интерфейс для загрузки и преобразования данных из различных форматов.
"""
import pandas as pd
import numpy as np
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any, Tuple
import logging

logger = logging.getLogger(__name__)


class DataAdapter(ABC):
    """Абстрактный базовый класс адаптера данных."""
    
    def __init__(self):
        self.data = None
        self.metadata = {}
    
    @abstractmethod
    def load(self, filepath: str) -> pd.DataFrame:
        """
        Загрузка данных из файла.
        
        Args:
            filepath: Путь к файлу с данными
            
        Returns:
            DataFrame с данными в общем формате
        """
        pass
    
    @abstractmethod
    def get_analysis_mode(self) -> str:
        """
        Определение доступного режима анализа на основе данных.
        
        Returns:
            'simple' - трёхуровневый анализ
            'comprehensive' - пятиуровневый анализ
            'unknown' - неизвестно
        """
        pass
    
    @abstractmethod
    def get_available_fields(self) -> Dict[str, List[str]]:
        """
        Получение списка доступных полей по категориям.
        
        Returns:
            Словарь с категориями полей:
            {
                'sau': ['epsilon_raw', 'epsilon_filtered', ...],
                'pwm': ['pwm_yaw', 'pwm_aileron', ...],
                'gimbal': ['sbgc_actual_yaw', 'target_yaw', ...],
                'tracking': ['target_x', 'target_y', ...],
                'attitude': ['roll', 'pitch', 'yaw', ...]
            }
        """
        pass
    
    def validate_data(self, required_fields: List[str]) -> Tuple[bool, List[str]]:
        """
        Проверка наличия обязательных полей.
        
        Args:
            required_fields: Список обязательных полей
            
        Returns:
            (is_valid, missing_fields)
        """
        if self.data is None:
            return False, ["Данные не загружены"]
        
        missing = [field for field in required_fields if field not in self.data.columns]
        return len(missing) == 0, missing
    
    def get_data(self) -> pd.DataFrame:
        """
        Получение загруженных данных.
        
        Returns:
            DataFrame с данными
        """
        if self.data is None:
            raise ValueError("Данные не загружены. Сначала вызовите load().")
        return self.data
    
    def get_metadata(self) -> Dict[str, Any]:
        """
        Получение метаданных адаптера.
        
        Returns:
            Словарь с метаданными
        """
        return self.metadata
    
    def fill_missing_fields(self, strategy: str = "nan") -> pd.DataFrame:
        """
        Заполнение отсутствующих полей.
        
        Args:
            strategy: Стратегия заполнения
                - 'nan': заполнить NaN
                - 'zero': заполнить нулями
                - 'mean': заполнить средним значением
                - 'forward': forward fill
                
        Returns:
            DataFrame с заполненными полями
        """
        if self.data is None:
            raise ValueError("Данные не загружены")
        
        df = self.data.copy()
        
        # Определяем стандартные поля для комплексного анализа
        standard_fields = {
            # Уровень 1: САУ
            'epsilon_raw': np.float32,
            'epsilon_filtered': np.float32,
            'epsilon_dot': np.float32,
            'yawspeed': np.float32,
            'delta_yaw_speed': np.float32,
            
            # Уровень 2: PWM
            'pwm_yaw': np.float32,
            'pwm_aileron': np.float32,
            'pwm_elevator': np.float32,
            'control_signal': np.float32,
            
            # Уровень 3: Подвес
            'sbgc_actual_yaw': np.float32,
            'target_yaw': np.float32,
            'motor_power_pitch': np.float32,
            'motor_power_roll': np.float32,
            'gyro_pitch_bgc': np.float32,
            'gyro_roll_bgc': np.float32,
            'gyry_ap': np.float32,
            
            # Уровень 4: Тракинг
            'target_x': np.float32,
            'target_y': np.float32,
            'target_detected': np.bool_,
            'correlation_score': np.float32,
            'los_angle': np.float32,
            
            # Уровень 5: KPI (вычисляемые)
            'los_error': np.float32,
            'los_error_deg': np.float32,
            
            # Общие
            'timestamp': np.float64,
            'tx2_time_us': np.float64,
        }
        
        # Добавляем отсутствующие поля
        for field, dtype in standard_fields.items():
            if field not in df.columns:
                if strategy == "nan":
                    df[field] = np.nan
                elif strategy == "zero":
                    df[field] = 0
                elif strategy == "mean":
                    # Для числовых полей можно попробовать найти похожие
                    df[field] = 0
                elif strategy == "forward":
                    df[field] = np.nan
                else:
                    df[field] = np.nan
                
                # Приводим к правильному типу
                try:
                    df[field] = df[field].astype(dtype)
                except:
                    pass
        
        return df


class DataAdapterFactory:
    """Фабрика для создания адаптеров данных."""
    
    @staticmethod
    def create_adapter(filepath: str, scenario: str = "normal") -> DataAdapter:
        """
        Создание адаптера на основе файла.
        
        Args:
            filepath: Путь к файлу
            scenario: Сценарий для mock-данных (если используется mock-адаптер)
            
        Returns:
            Подходящий адаптер данных
        """
        import os
        
        # Специальный случай для mock-данных
        if filepath.lower().endswith('.mock') or filepath == "mock:":
            from .mock_adapter import MockAdapter
            return MockAdapter(scenario=scenario)
        
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"Файл не найден: {filepath}")
        
        filename = os.path.basename(filepath).lower()
        
        # Определяем тип файла по расширению и содержимому
        # SimpleBGC логи больше не поддерживаются (помечены как backup)
        if filename.endswith('.log'):
            # Пытаемся определить по содержимому
            with open(filepath, 'rb') as f:
                header = f.read(100)
                if b'SimpleBGC' in header:
                    logger.warning("SimpleBGC лог обнаружен, но адаптер отключен. Используется базовый адаптер.")
                elif header.startswith(b'\x3E'):  # Klin Logger
                    logger.warning("Klin Logger лог обнаружен, но адаптер отключен. Используется базовый адаптер.")
            # Возвращаем базовый адаптер (не поддерживается)
            logger.error(f"Формат .log не поддерживается: {filepath}")
            return DataAdapter()
        
        elif filename.endswith('.bin') or filename.endswith('.tlog'):
            # Сначала проверяем, является ли это форматом KlinLog с messages.xml
            import os
            dir_path = os.path.dirname(filepath)
            messages_xml_path = os.path.join(dir_path, 'messages.xml')
            
            if os.path.exists(messages_xml_path):
                # Klin Log (бинарные логи САУ Клин)
                try:
                    from .klin_log_adapter_v3.klin_log_adapter_v3_r import KlinLogAdapterV3R
                    logger.info(f"Используется KlinLogAdapterV3R для файла {filename} (найден messages.xml)")
                    return KlinLogAdapterV3R(messages_xml_path=messages_xml_path)
                except ImportError as e:
                    logger.error(f"Не удалось загрузить адаптер KlinLogV3R: {e}")
                    # Если адаптер недоступен, возвращаем базовый адаптер
                    return DataAdapter()
            else:
                # ArduPilot лог (телеметрия tlog или flash log)
                try:
                    from .ardupilot_adapter import ArduPilotAdapter
                    logger.info(f"Используется ArduPilotAdapter для файла {filename}")
                    return ArduPilotAdapter()
                except ImportError as e:
                    logger.warning(f"Не удалось загрузить адаптер ArduPilot: {e}")
                    logger.info("Установите pymavlink: pip install pymavlink")
                    # Возвращаем базовый адаптер
                    return DataAdapter()
        
        elif filename.endswith('.csv'):
            from .csv_adapter import CSVAdapter
            return CSVAdapter()
        
        else:
            # Пробуем определить по содержимому
            with open(filepath, 'rb') as f:
                header = f.read(100)
                
            # Проверяем сигнатуры форматов (старые форматы больше не поддерживаются)
            if b'SimpleBGC' in header:
                logger.warning("SimpleBGC лог обнаружен, но адаптер отключен. Используется базовый адаптер.")
                return DataAdapter()
            elif header.startswith(b'\x3E'):  # Klin Logger
                logger.warning("Klin Logger лог обнаружен, но адаптер отключен. Используется базовый адаптер.")
                return DataAdapter()
            else:
                # По умолчанию используем CSV адаптер
                try:
                    from .csv_adapter import CSVAdapter
                    return CSVAdapter()
                except:
                    logger.warning("Не удалось определить формат. Используется базовый адаптер.")
                    return DataAdapter()
    
    @staticmethod
    def get_supported_formats() -> List[Dict[str, str]]:
        """
        Получение списка поддерживаемых форматов.
        
        Returns:
            Список словарей с информацией о форматах
        """
        return [
            {
                'format': 'ArduPilot BIN/TLOG',
                'extension': '.bin/.tlog',
                'description': 'Логи автопилота ArduPilot (телеметрия tlog и flash log)',
                'analysis_mode': 'comprehensive'
            },
            {
                'format': 'Klin Log',
                'extension': '.bin (с messages.xml)',
                'description': 'Бинарные логи САУ Клин с конфигурацией messages.xml',
                'analysis_mode': 'comprehensive'
            },
            {
                'format': 'CSV',
                'extension': '.csv',
                'description': 'Текстовый CSV файл с данными',
                'analysis_mode': 'comprehensive'
            },
            {
                'format': 'Mock Data',
                'extension': '.mock',
                'description': 'Сгенерированные тестовые данные',
                'analysis_mode': 'comprehensive'
            }
        ]