"""
Класс для проверки временной целостности данных.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Any


class TemporalValidator:
    """Валидатор временной целостности данных."""
    
    def validate_temporal_integrity(self, df: pd.DataFrame) -> List[Dict[str, Any]]:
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