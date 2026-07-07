"""
Модуль визуализации для анализа метрик и диагностики.
Согласно методике KLIN v1.3, часть 4 плана рефакторинга.
"""

from .level_plots import LevelPlots
from .diagnostic_plots import DiagnosticPlots
from .comparison_plots import ComparisonPlots
# from .temporal_plots import TemporalPlots  # Временно отключено
# from .dashboard import AnalysisDashboard  # Временно отключено

__all__ = [
    'LevelPlots',
    'DiagnosticPlots',
    'ComparisonPlots',
    # 'TemporalPlots',  # Временно отключено
    # 'AnalysisDashboard'  # Временно отключено
]