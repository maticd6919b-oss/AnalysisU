"""
Unit-тесты для модуля анализа Уровня 1.
Тесты для Level1Analyzer (классовый подход) и устаревших функций (обратная совместимость).
"""
import pytest
import numpy as np
import pandas as pd
from gimbal_analyze.analysis.level1 import Level1Analyzer


class TestLevel1Analyzer:
    """Тесты для класса Level1Analyzer."""
    
    def test_level1_analyzer_initialization(self):
        """Инициализация анализатора уровня 1."""
        analyzer = Level1Analyzer(paradigm="attack")
        assert analyzer.level == 1
        assert analyzer.name == "САУ (Система автоматического управления)"
        assert analyzer.paradigm == "attack"
    
    def test_level1_analyzer_analyze_with_dataframe(self):
        """Анализ с DataFrame."""
        # Создаём тестовые данные
        n = 100
        t = np.linspace(0, 10, n)
        
        data = {
            'timestamp': t,
            'epsilon_raw': np.sin(t) + 0.1 * np.random.randn(n),
            'epsilon_filtered': 0.8 * np.sin(t) + 0.05 * np.random.randn(n),
            'epsilon_dot': np.cos(t) + 0.1 * np.random.randn(n),
            'yawspeed': np.sin(0.5 * t),
            'delta_yaw_speed': 0.5 * np.cos(0.5 * t),
            'target_angle_roll': np.sin(t),
            'pwm_roll': np.clip(np.abs(np.sin(t)), 0, 1),
            'GIMBAL_CMD_ROLL': np.sin(t),
            'GYRO_ROLL': np.cos(t),
        }
        
        df = pd.DataFrame(data)
        analyzer = Level1Analyzer()
        result = analyzer.analyze(df)
        
        assert isinstance(result, type(analyzer.create_level_result([])))
        assert result.level == 1
        assert len(result.metrics) > 0
    
    def test_level1_analyzer_analyze_with_dict(self):
        """Анализ со словарём (обратная совместимость)."""
        n = 50
        t = np.linspace(0, 10, n)
        
        rt_data = {
            'timestamp': t,
            'epsilon_raw': np.sin(t),
            'epsilon_filtered': 0.8 * np.sin(t),
            'epsilon_dot': np.cos(t),
            'yawspeed': np.sin(0.5 * t),
            'delta_yaw_speed': 0.5 * np.cos(0.5 * t),
        }
        
        analyzer = Level1Analyzer()
        result = analyzer.analyze(rt_data)
        
        assert result.level == 1
        assert len(result.metrics) > 0
    
    def test_level1_analyzer_missing_fields(self):
        """Обработка отсутствующих полей."""
        data = {
            'timestamp': np.linspace(0, 10, 100),
            # Отсутствуют epsilon_raw, epsilon_filtered и др.
        }
        
        df = pd.DataFrame(data)
        analyzer = Level1Analyzer()
        result = analyzer.analyze(df)
        
        # Должен вернуть результат, но с NaN значениями для отсутствующих метрик
        assert result.level == 1




if __name__ == "__main__":
    pytest.main([__file__, "-v"])
