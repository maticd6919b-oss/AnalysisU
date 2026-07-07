"""
Адаптер для CSV файлов.
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Any
import logging

from .base_adapter import DataAdapter

logger = logging.getLogger(__name__)


class CSVAdapter(DataAdapter):
    """Адаптер для CSV файлов."""
    
    def __init__(self):
        super().__init__()
        self.metadata = {
            'format': 'CSV',
            'description': 'Текстовый CSV файл с данными',
            'version': '1.0'
        }
    
    def load(self, filepath: str) -> pd.DataFrame:
        """
        Загрузка CSV файла.
        
        Args:
            filepath: Путь к файлу .csv
            
        Returns:
            DataFrame с данными
        """
        try:
            # Пробуем разные разделители
            for delimiter in [',', ';', '\t', '|']:
                try:
                    df = pd.read_csv(filepath, delimiter=delimiter)
                    if len(df.columns) > 1:  # Успешно
                        break
                except:
                    continue
            else:
                # Если не удалось с разделителями, пробуем фиксированную ширину
                try:
                    df = pd.read_fwf(filepath)
                except Exception as e:
                    raise ValueError(f"Не удалось прочитать CSV файл {filepath}: {e}")
            
            # Сохраняем данные
            self.data = df
            
            # Логируем информацию
            logger.info(f"Загружено {len(df)} строк из {filepath}")
            logger.info(f"Колонки: {list(df.columns)}")
            logger.info(f"Типы данных: {df.dtypes.to_dict()}")
            
            return df
            
        except Exception as e:
            logger.error(f"Ошибка загрузки CSV файла {filepath}: {e}")
            raise
    
    def get_analysis_mode(self) -> str:
        """
        Определение доступного режима анализа.
        
        Returns:
            'simple' или 'comprehensive' в зависимости от полей
        """
        if self.data is None:
            return 'unknown'
        
        # Проверяем наличие полей для простого анализа
        simple_fields = ['angle_roll', 'angle_pitch', 'angle_yaw', 'pwm_roll', 'pwm_pitch', 'pwm_yaw']
        simple_count = sum(1 for field in simple_fields if field in self.data.columns)
        
        # Проверяем наличие полей для комплексного анализа
        comprehensive_fields = [
            'epsilon_raw', 'epsilon_filtered', 'pwm_yaw', 
            'target_x', 'target_y', 'actual_yaw'
        ]
        comprehensive_count = sum(1 for field in comprehensive_fields if field in self.data.columns)
        
        if comprehensive_count >= 4:
            return 'comprehensive'
        elif simple_count >= 3:
            return 'simple'
        else:
            return 'unknown'
    
    def get_available_fields(self) -> Dict[str, List[str]]:
        """
        Получение списка доступных полей по категориям.
        """
        if self.data is None:
            return {}
        
        # Используем ту же логику, что и в SimpleBGCAdapter
        from .simplebgc_adapter import SimpleBGCAdapter
        temp_adapter = SimpleBGCAdapter()
        temp_adapter.data = self.data
        return temp_adapter.get_available_fields()
    
    def normalize_column_names(self) -> pd.DataFrame:
        """
        Нормализация имён колонок.
        
        Returns:
            DataFrame с нормализованными именами колонок
        """
        if self.data is None:
            raise ValueError("Данные не загружены")
        
        df = self.data.copy()
        
        # Словарь для нормализации имён колонок
        normalization_map = {
            # Варианты написания
            'timestamp': ['time', 'Timestamp', 'TIME', 't', 'T'],
            'angle_yaw': ['yaw', 'Yaw', 'YAW', 'angle_y', 'yaw_angle'],
            'angle_roll': ['roll', 'Roll', 'ROLL', 'angle_r', 'roll_angle'],
            'angle_pitch': ['pitch', 'Pitch', 'PITCH', 'angle_p', 'pitch_angle'],
            'pwm_yaw': ['pwm_y', 'PWM_Y', 'pwm_yaw', 'PWM_YAW'],
            'pwm_roll': ['pwm_r', 'PWM_R', 'pwm_roll', 'PWM_ROLL'],
            'pwm_pitch': ['pwm_p', 'PWM_P', 'pwm_pitch', 'PWM_PITCH'],
            'target_x': ['targetX', 'TargetX', 'TARGET_X', 'tx', 'TX'],
            'target_y': ['targetY', 'TargetY', 'TARGET_Y', 'ty', 'TY'],
            'target_detected': ['detected', 'Detected', 'DETECTED', 'target_detect'],
            'correlation_score': ['correlation', 'Correlation', 'CORRELATION', 'score', 'Score'],
            'epsilon_raw': ['epsilon', 'Epsilon', 'EPSILON', 'error_raw', 'ErrorRaw'],
            'epsilon_filtered': ['epsilon_filt', 'EpsilonFiltered', 'error_filtered'],
        }
        
        # Обратный маппинг: варианты -> стандартное имя
        reverse_map = {}
        for standard_name, variants in normalization_map.items():
            for variant in variants:
                reverse_map[variant.lower()] = standard_name
        
        # Переименовываем колонки
        new_columns = []
        for col in df.columns:
            col_lower = str(col).lower()
            if col_lower in reverse_map:
                new_columns.append(reverse_map[col_lower])
            else:
                new_columns.append(col)
        
        df.columns = new_columns
        
        return df