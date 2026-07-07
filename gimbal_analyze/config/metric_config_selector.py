"""
Селектор конфигурации метрик для автоматического выбора на основе типа данных.

Определяет, является ли DataFrame данными KlinLog, и выбирает соответствующую конфигурацию метрик.
"""

from pathlib import Path
import pandas as pd
from typing import Dict, Any, Optional
import logging

from .metric_config import MetricConfig, get_metric_config

logger = logging.getLogger(__name__)


def detect_data_type(df: pd.DataFrame) -> str:
    """
    Определение типа данных в DataFrame.
    В этом проекте используются только KlinLog логи.
    
    Args:
        df: DataFrame для анализа
        
    Returns:
        Тип данных: 'klin_log' или 'unknown'
    """
    if df is None or df.empty:
        return 'unknown'
    
    # Всегда возвращаем 'klin_log', так как SimpleBGC логи не используются
    # Проверяем только наличие данных
    return 'klin_log'


def get_adaptive_metric_config(df: pd.DataFrame, config_path: Optional[str] = None) -> MetricConfig:
    """
    Получение адаптивной конфигурации метрик.
    В этом проекте всегда используется конфигурация для KlinLog.
    
    Args:
        df: DataFrame с данными для анализа
        config_path: Базовый путь к конфигурации
        
    Returns:
        Экземпляр MetricConfig с конфигурацией для KlinLog
    """
    # Всегда используем конфигурацию для KlinLog
    if config_path is None:
        config_path = str(Path(__file__).resolve().parent / "data" / "metric_config_klinlog.yaml")
    logger.info(f"Используется конфигурация для KlinLog: {config_path}")
    return MetricConfig(config_path)


def create_adaptive_analyzer_with_config(level: int, df: pd.DataFrame, paradigm: str = "attack"):
    """
    Создание адаптивного анализатора с автоматическим выбором конфигурации.
    
    Args:
        level: Номер уровня (1-6)
        df: DataFrame с данными для анализа
        paradigm: Парадигма анализа
        
    Returns:
        Экземпляр адаптивного анализатора или None
    """
    from gimbal_analyze.analysis.adaptive_analyzer import create_adaptive_analyzer
    
    # Получаем адаптивную конфигурацию
    metric_config = get_adaptive_metric_config(df)
    
    # Создаём анализатор с правильной конфигурацией
    if level == 1:
        from gimbal_analyze.analysis.adaptive_analyzer import AdaptiveLevel1Analyzer
        analyzer = AdaptiveLevel1Analyzer(paradigm)
        analyzer.metric_config = metric_config
        return analyzer
    elif level == 2:
        from gimbal_analyze.analysis.adaptive_analyzer import AdaptiveLevel2Analyzer
        analyzer = AdaptiveLevel2Analyzer(paradigm)
        analyzer.metric_config = metric_config
        return analyzer
    else:
        # Для других уровней используем стандартный метод
        return create_adaptive_analyzer(level, paradigm)


def update_adaptive_analyzers_with_data(analyzers: Dict[int, Any], df: pd.DataFrame) -> Dict[int, Any]:
    """
    Обновление адаптивных анализаторов с конфигурацией на основе данных.
    
    Args:
        analyzers: Словарь анализаторов {уровень: анализатор}
        df: DataFrame с данными
        
    Returns:
        Обновлённый словарь анализаторов
    """
    if not analyzers or df is None or df.empty:
        return analyzers
    
    # Получаем адаптивную конфигурацию
    metric_config = get_adaptive_metric_config(df)
    
    # Обновляем конфигурацию у всех анализаторов
    for level, analyzer in analyzers.items():
        if hasattr(analyzer, 'metric_config'):
            analyzer.metric_config = metric_config
            logger.debug(f"Обновлена конфигурация анализатора уровня {level}")
    
    return analyzers