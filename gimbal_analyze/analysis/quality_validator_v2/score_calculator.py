"""
Класс для расчёта оценки качества данных.
"""

import pandas as pd
from typing import Dict, List, Any


class ScoreCalculator:
    """Калькулятор оценки качества данных."""
    
    def __init__(self, base_validator: Any):
        """
        Инициализация калькулятора.
        
        Args:
            base_validator: Экземпляр BaseValidator для доступа к спискам полей.
        """
        self.base = base_validator
    
    def calculate_quality_score(self, df: pd.DataFrame, issues: List[Dict], summary: Dict) -> float:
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
            if field in self.base._critical_fields:
                severity_weight *= 2
            
            # Уменьшаем штраф для проблем KlinLog
            issue_type = issue.get('type', '')
            if issue_type == 'high_missing_klinlog':
                severity_weight *= 0.3  # Сильно уменьшаем штраф
            elif issue_type == 'high_zero_values_klinlog':
                severity_weight *= 0.1  # Очень маленький штраф для нулевых значений KlinLog
            elif issue_type == 'value_out_of_range' and field in self.base._klinlog_partial_fields:
                severity_weight *= 0.5  # Уменьшаем штраф для диапазонов KlinLog
            elif issue_type == 'high_outliers' and field in self.base._klinlog_partial_fields:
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