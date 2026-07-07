"""
Класс для сбора статистики по полям данных.
"""

import pandas as pd
from typing import Dict, List


class StatisticsCollector:
    """Сборщик статистики по полям данных."""
    
    def get_field_statistics(self, df: pd.DataFrame, fields: List[str]) -> Dict[str, Dict]:
        """Возвращает статистику по каждому полю."""
        stats = {}
        for field in fields:
            if field in df.columns:
                series = df[field]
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
        return stats