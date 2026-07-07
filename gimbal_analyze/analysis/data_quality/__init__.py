"""
Пакет анализа качества данных для логов гиростабилизатора.

Содержит модули для анализа недостающих полей, расчета метрик качества,
проверки порогов и вывода результатов в лог.
"""

from .missing_fields_analyzer import (
    MissingFieldsAnalyzer,
    analyze_missing_fields,
    log_data_quality_report
)

from .quality_metrics import (
    DataQualityMetrics,
    calculate_data_quality,
    get_quality_summary
)

from .threshold_checker import (
    ThresholdChecker,
    check_thresholds,
    get_critical_violations,
    log_threshold_report
)

from .log_reporter import (
    DataQualityReporter,
    generate_data_quality_report,
    log_data_quality_summary,
    quick_data_quality_check,
    analyze_and_log_data_quality
)

__all__ = [
    # Missing fields analyzer
    'MissingFieldsAnalyzer',
    'analyze_missing_fields',
    'log_data_quality_report',
    
    # Quality metrics
    'DataQualityMetrics',
    'calculate_data_quality',
    'get_quality_summary',
    
    # Threshold checker
    'ThresholdChecker',
    'check_thresholds',
    'get_critical_violations',
    'log_threshold_report',
    
    # Log reporter
    'DataQualityReporter',
    'generate_data_quality_report',
    'log_data_quality_summary',
    'quick_data_quality_check',
    'analyze_and_log_data_quality'
]

__version__ = '1.0.0'
__author__ = 'GimbalAnalyze Team'
__description__ = 'Модуль анализа качества данных логов гиростабилизатора'