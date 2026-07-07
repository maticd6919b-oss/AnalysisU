"""
Пакет адаптеров данных для различных форматов логов.
"""

from .base_adapter import DataAdapter, DataAdapterFactory
from .simplebgc_adapter import SimpleBGCAdapter
from .csv_adapter import CSVAdapter
from .klin_log_adapter_v3.klin_log_adapter_v3_r import KlinLogAdapterV3R

# Основной адаптер Klin Log - используем V3R как стандарт
KlinLogAdapter = KlinLogAdapterV3R

__all__ = [
    'DataAdapter',
    'DataAdapterFactory',
    'SimpleBGCAdapter',
    'CSVAdapter',
    'KlinLogAdapterV3R',
    'KlinLogAdapter',           # Основной адаптер (V3R)
]