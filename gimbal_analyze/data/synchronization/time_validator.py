"""
Валидатор временной синхронизации логов.

Проверяет, соответствуют ли логи из разных источников по времени одному полёту,
вычисляет перекрытие временных диапазонов и генерирует предупреждения.
"""

import pandas as pd
from typing import Dict, List, Tuple, Optional, Any
import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class TimeSynchronizationValidator:
    """Валидатор временной синхронизации логов."""
    
    def __init__(self, max_time_gap_seconds: float = 5.0, min_overlap_ratio: float = 0.8):
        """
        Инициализация валидатора.
        
        Args:
            max_time_gap_seconds: Максимально допустимый разрыв между логами (секунды).
                                  Если разрыв больше, выдается предупреждение.
            min_overlap_ratio: Минимальное требуемое перекрытие временных диапазонов (0.0-1.0).
                               Если перекрытие меньше, выдается предупреждение.
        """
        self.max_time_gap_seconds = max_time_gap_seconds
        self.min_overlap_ratio = min_overlap_ratio
        self.logger = logger
    
    def validate(self, data_sources: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Проверка синхронизации нескольких источников данных.
        
        Args:
            data_sources: Список словарей с информацией об источниках данных.
                          Каждый словарь должен содержать:
                          - 'name': имя источника (str)
                          - 'df': DataFrame с данными (pd.DataFrame)
                          - 'timestamp_column': имя столбца с временными метками (str, optional)
        
        Returns:
            Словарь с результатами валидации:
            {
                'synchronized': bool,               # Все ли логи синхронизированы
                'overlap_ratio': float,             # Коэффициент перекрытия (0.0-1.0)
                'max_gap_seconds': float,           # Максимальный разрыв между логами (секунды)
                'time_ranges': List[Dict],          # Временные диапазоны каждого источника
                'warnings': List[str],              # Предупреждения о проблемах
                'recommendations': List[str],       # Рекомендации по исправлению
            }
        """
        if len(data_sources) < 2:
            return {
                'synchronized': True,
                'overlap_ratio': 1.0,
                'max_gap_seconds': 0.0,
                'time_ranges': [],
                'warnings': [],
                'recommendations': ['Только один источник данных, проверка синхронизации не требуется']
            }
        
        # Извлечение временных диапазонов
        time_ranges = []
        for source in data_sources:
            try:
                df = source['df']
                timestamp_col = source.get('timestamp_column', 'timestamp')
                
                if df is None or df.empty:
                    self.logger.warning(f"Источник {source.get('name', 'unknown')}: DataFrame пуст")
                    continue
                
                if timestamp_col not in df.columns:
                    self.logger.warning(f"Источник {source.get('name', 'unknown')}: столбец '{timestamp_col}' не найден")
                    continue
                
                timestamps = df[timestamp_col]
                if timestamps.isnull().all():
                    self.logger.warning(f"Источник {source.get('name', 'unknown')}: все временные метки NaN")
                    continue
                
                # Преобразование в числовой формат, если необходимо
                if not pd.api.types.is_numeric_dtype(timestamps):
                    try:
                        timestamps = pd.to_numeric(timestamps, errors='coerce')
                    except Exception:
                        self.logger.warning(f"Источник {source.get('name', 'unknown')}: не удалось преобразовать временные метки")
                        continue
                
                # Удаление NaN
                timestamps_clean = timestamps.dropna()
                if timestamps_clean.empty:
                    self.logger.warning(f"Источник {source.get('name', 'unknown')}: нет валидных временных меток")
                    continue
                
                start = timestamps_clean.min()
                end = timestamps_clean.max()
                duration = end - start
                
                time_ranges.append({
                    'source': source.get('name', f'Source_{len(time_ranges)}'),
                    'start': start,
                    'end': end,
                    'duration': duration,
                    'num_samples': len(timestamps_clean),
                    'sample_rate': len(timestamps_clean) / duration if duration > 0 else 0,
                })
                
            except Exception as e:
                self.logger.error(f"Ошибка при обработке источника {source.get('name', 'unknown')}: {e}")
                continue
        
        if len(time_ranges) < 2:
            return {
                'synchronized': True,
                'overlap_ratio': 1.0,
                'max_gap_seconds': 0.0,
                'time_ranges': time_ranges,
                'warnings': ['Не удалось извлечь временные диапазоны из достаточного количества источников'],
                'recommendations': ['Проверьте наличие столбца timestamp в данных']
            }
        
        # Вычисление перекрытия и разрывов
        overlap_info = self._calculate_overlap_and_gaps(time_ranges)
        
        # Генерация предупреждений и рекомендаций
        warnings = []
        recommendations = []
        
        if overlap_info['max_gap_seconds'] > self.max_time_gap_seconds:
            warnings.append(
                f"Обнаружен большой разрыв между логами: {overlap_info['max_gap_seconds']:.1f} сек "
                f"(максимально допустимо: {self.max_time_gap_seconds} сек)"
            )
            recommendations.append(
                "Проверьте, что логи записаны во время одного полёта. "
                "Возможно, один из логов начался раньше или закончился позже."
            )
        
        if overlap_info['overlap_ratio'] < self.min_overlap_ratio:
            warnings.append(
                f"Недостаточное перекрытие логов: {overlap_info['overlap_ratio']*100:.1f}% "
                f"(минимально требуется: {self.min_overlap_ratio*100:.0f}%)"
            )
            recommendations.append(
                "Убедитесь, что логи записаны одновременно. "
                "Возможно, нужно синхронизировать время на устройствах."
            )
        
        # Проверка синхронизации
        synchronized = (
            overlap_info['max_gap_seconds'] <= self.max_time_gap_seconds and
            overlap_info['overlap_ratio'] >= self.min_overlap_ratio
        )
        
        if synchronized:
            self.logger.info(
                f"Логи синхронизированы: перекрытие {overlap_info['overlap_ratio']*100:.1f}%, "
                f"максимальный разрыв {overlap_info['max_gap_seconds']:.1f} сек"
            )
        else:
            self.logger.warning(
                f"Логи не синхронизированы: перекрытие {overlap_info['overlap_ratio']*100:.1f}%, "
                f"максимальный разрыв {overlap_info['max_gap_seconds']:.1f} сек"
            )
        
        return {
            'synchronized': synchronized,
            'overlap_ratio': overlap_info['overlap_ratio'],
            'max_gap_seconds': overlap_info['max_gap_seconds'],
            'time_ranges': time_ranges,
            'warnings': warnings,
            'recommendations': recommendations,
            'overlap_details': overlap_info,
        }
    
    def _calculate_overlap_and_gaps(self, time_ranges: List[Dict]) -> Dict[str, Any]:
        """
        Вычисление перекрытия и разрывов между временными диапазонами.
        
        Args:
            time_ranges: Список словарей с временными диапазонами.
        
        Returns:
            Словарь с информацией о перекрытии.
        """
        if not time_ranges:
            return {
                'overlap_ratio': 0.0,
                'max_gap_seconds': 0.0,
                'common_start': None,
                'common_end': None,
                'common_duration': 0.0,
            }
        
        # Находим общее пересечение всех диапазонов
        common_start = max(r['start'] for r in time_ranges)
        common_end = min(r['end'] for r in time_ranges)
        
        if common_end < common_start:
            # Нет пересечения
            common_duration = 0.0
            overlap_ratio = 0.0
        else:
            common_duration = common_end - common_start
            # Средняя продолжительность источников
            avg_duration = sum(r['duration'] for r in time_ranges) / len(time_ranges)
            overlap_ratio = common_duration / avg_duration if avg_duration > 0 else 0.0
        
        # Вычисляем максимальный разрыв между любыми двумя источниками
        max_gap = 0.0
        for i in range(len(time_ranges)):
            for j in range(i + 1, len(time_ranges)):
                r1 = time_ranges[i]
                r2 = time_ranges[j]
                
                # Разрыв между концом первого и началом второго
                gap1 = r2['start'] - r1['end'] if r2['start'] > r1['end'] else 0.0
                # Разрыв между концом второго и началом первого
                gap2 = r1['start'] - r2['end'] if r1['start'] > r2['end'] else 0.0
                
                max_gap = max(max_gap, gap1, gap2)
        
        return {
            'overlap_ratio': max(0.0, min(1.0, overlap_ratio)),  # Ограничиваем 0-1
            'max_gap_seconds': max(0.0, max_gap),
            'common_start': common_start,
            'common_end': common_end,
            'common_duration': common_duration,
        }
    
    def validate_dataframes(self, dfs: List[pd.DataFrame], names: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Упрощённый интерфейс для проверки синхронизации списка DataFrame.
        
        Args:
            dfs: Список DataFrame с данными.
            names: Список имён для каждого DataFrame (опционально).
        
        Returns:
            Результаты валидации.
        """
        if names is None:
            names = [f'DataFrame_{i}' for i in range(len(dfs))]
        
        data_sources = []
        for df, name in zip(dfs, names):
            data_sources.append({
                'name': name,
                'df': df,
                'timestamp_column': 'timestamp',
            })
        
        return self.validate(data_sources)
    
    def get_synchronization_status(self, validation_result: Dict[str, Any]) -> str:
        """
        Возвращает текстовый статус синхронизации.
        
        Args:
            validation_result: Результат вызова validate().
        
        Returns:
            Текстовый статус: 'perfect', 'good', 'warning', 'error'.
        """
        if validation_result['synchronized']:
            if validation_result['overlap_ratio'] > 0.95 and validation_result['max_gap_seconds'] < 1.0:
                return 'perfect'
            else:
                return 'good'
        else:
            if validation_result['overlap_ratio'] < 0.5:
                return 'error'
            else:
                return 'warning'


# Утилитарная функция для быстрого использования
def validate_time_synchronization(
    data_sources: List[Dict[str, Any]],
    max_time_gap_seconds: float = 5.0,
    min_overlap_ratio: float = 0.8
) -> Dict[str, Any]:
    """
    Быстрая проверка синхронизации временных меток.
    
    Args:
        data_sources: Список источников данных.
        max_time_gap_seconds: Максимально допустимый разрыв.
        min_overlap_ratio: Минимальное требуемое перекрытие.
    
    Returns:
        Результаты валидации.
    """
    validator = TimeSynchronizationValidator(
        max_time_gap_seconds=max_time_gap_seconds,
        min_overlap_ratio=min_overlap_ratio
    )
    return validator.validate(data_sources)