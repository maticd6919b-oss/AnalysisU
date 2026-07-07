"""
Модуль для работы с данными: адаптеры, загрузка, преобразование.
"""

from .adapters.base_adapter import DataAdapter, DataAdapterFactory
from .mock_generator import MockDataGenerator

__all__ = ['DataAdapter', 'DataAdapterFactory', 'MockDataGenerator']