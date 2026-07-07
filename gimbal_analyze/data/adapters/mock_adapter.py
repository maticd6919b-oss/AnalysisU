"""
Адаптер для mock-данных, генерируемых MockDataGenerator.
"""
import pandas as pd
from typing import Dict, List, Optional
from .base_adapter import DataAdapter
from ..mock_generator import MockDataGenerator


class MockAdapter(DataAdapter):
    """Адаптер для генерации mock-данных."""
    
    def __init__(self, scenario: str = "normal", duration_sec: float = 60.0):
        """
        Инициализация адаптера.
        
        Args:
            scenario: Сценарий данных ('normal', 'vibration', 'saturation', 'tracking_loss', 'combined')
            duration_sec: Длительность данных в секундах
        """
        self.scenario = scenario
        self.duration_sec = duration_sec
        self.generator = MockDataGenerator()
        
    def load(self, filepath: Optional[str] = None) -> pd.DataFrame:
        """
        Генерация mock-данных.
        
        Args:
            filepath: Не используется для mock-данных, может быть None
            
        Returns:
            DataFrame с mock-данными
        """
        return self.generator.generate_comprehensive_data(
            duration_sec=self.duration_sec,
            scenario=self.scenario
        )
    
    def get_analysis_mode(self) -> str:
        """
        Возвращает режим анализа, доступный для этих данных.
        
        Returns:
            'comprehensive' - mock-данные содержат все поля для комплексного анализа
        """
        return "comprehensive"
    
    def get_available_fields(self) -> Dict[str, List[str]]:
        """
        Возвращает список доступных полей, сгруппированных по уровням.
        
        Returns:
            Словарь с полями по уровням
        """
        # Генерируем небольшой образец данных, чтобы получить список полей
        sample_df = self.generator.generate_comprehensive_data(duration_sec=1.0)
        
        # Группируем поля по уровням (упрощённо)
        fields_by_level = {
            "level1": [
                'epsilon_raw', 'epsilon_filtered', 'epsilon_dot',
                'yawspeed', 'delta_yaw_speed', 'control_signal'
            ],
            "level2_pwm": [
                'pwm_yaw', 'pwm_aileron', 'pwm_elevator'
            ],
            "level3_dynamics": [
                'roll', 'pitch', 'yaw',
                'target_yaw', 'target_roll', 'target_pitch',
                'actual_yaw', 'actual_roll', 'actual_pitch',
                'motor_power_pitch', 'motor_power_roll',
                'gyro_pitch_bgc', 'gyro_roll_bgc', 'gyry_ap',
                'gimbal_error_yaw'
            ],
            "level4_tracking": [
                'target_x', 'target_y', 'target_detected',
                'correlation_score', 'los_angle', 'los_rate',
                'los_error_px', 'los_error_deg'
            ],
            "level5_kpi": [
                'los_error_rms', 'gimbal_error_rms',
                'pwm_saturation_ratio', 'tracking_reliability',
                'suppression_ratio', 'control_effort',
                'diagnostic_flags'
            ],
            "common": [
                'timestamp', 'tx2_time_us'
            ]
        }
        
        # Фильтруем только те поля, которые действительно есть в данных
        available_fields = {}
        for level, fields in fields_by_level.items():
            available = [f for f in fields if f in sample_df.columns]
            if available:
                available_fields[level] = available
        
        return available_fields