"""
Нормализатор временных меток для синхронизации данных из разных источников.

Контракт времени:
- Все логи приводятся к единой шкале: секунды от старта (первой метки).
- Целевой формат: относительное время (секунды, монотонно возрастающее).
- Если контракт нарушен (немонотонность), выдаётся диагностическое предупреждение.
- Определение формата источника — эвристическое (по диапазону значений).
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Any, Optional, Tuple
import logging
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class TimeNormalizer:
    """Нормализатор временных меток для различных форматов логов."""
    
    # Пороги для определения формата времени
    UNIX_THRESHOLD = 1_000_000_000  # 2001-09-09 (секунды с 1970)
    MICROSECONDS_THRESHOLD = 1_000_000_000_000  # 2001-09-09 (микросекунды)
    NANOSECONDS_THRESHOLD = 1_000_000_000_000_000  # 2001-09-09 (наносекунды)
    
    # Уточненные пороги для более точного определения
    # 1e9 - 1 миллиард (секунды с 1970, примерно 2001 год)
    # 1e12 - 1 триллион (микросекунды с 1970, примерно 2001 год)
    # 1e15 - 1 квадриллион (наносекунды с 1970, примерно 2001 год)
    
    def __init__(self, reference_time: Optional[float] = None):
        """
        Инициализация нормализатора.
        
        Args:
            reference_time: Опорное время для нормализации (секунды с 1970)
        """
        self.reference_time = reference_time
        self.detected_formats = {}
        
    def normalize_timestamps(self, df: pd.DataFrame,
                           source_format: Optional[str] = None,
                           target_format: str = "relative",
                           reference_time: Optional[float] = None) -> pd.DataFrame:
        """
        Нормализация временных меток в DataFrame.
        
        Args:
            df: DataFrame с данными
            source_format: Исходный формат времени (если None, определяется автоматически)
            target_format: Целевой формат времени:
                - "relative": относительное время от начала записи (секунды)
                - "unix": UNIX время (секунды с 1970)
                - "datetime": объекты datetime
            reference_time: Опорное время для нормализации (секунды с 1970).
                Если не задано, будет вычислено автоматически как минимальная временная метка.
                Используется только для target_format="relative".
        
        Returns:
            DataFrame с нормализованными временными метками
        """
        df = df.copy()
        
        # Определяем колонку с временем
        time_column = self._detect_time_column(df)
        if time_column is None:
            logger.warning("DataFrame не содержит колонки с временными метками")
            return df
        
        # Переименовываем колонку времени в 'timestamp' для единообразия
        if time_column != 'timestamp':
            df = df.rename(columns={time_column: 'timestamp'})
            logger.debug(f"Переименована колонка времени: {time_column} -> timestamp")
        
        # Определяем исходный формат
        if source_format is None:
            source_format = self.detect_time_format(df['timestamp'])
        
        # Сохраняем информацию о формате
        self.detected_formats[source_format] = self.detected_formats.get(source_format, 0) + 1
        
        # Нормализуем временные метки
        if source_format == target_format:
            logger.debug(f"Формат уже соответствует целевому: {target_format}")
            return df
        
        # Преобразуем в промежуточный формат (секунды с 1970)
        unix_timestamps = self._convert_to_unix(df['timestamp'], source_format)
        
        # Преобразуем в целевой формат
        if target_format == "unix":
            df['timestamp'] = unix_timestamps
        elif target_format == "relative":
            # Относительное время от начала записи
            if reference_time is not None:
                # Используем переданное опорное время
                df['timestamp'] = unix_timestamps - reference_time
                # Сохраняем reference_time для статистики
                if self.reference_time is None:
                    self.reference_time = reference_time
            else:
                # Автоматическое вычисление опорного времени
                if self.reference_time is None:
                    self.reference_time = unix_timestamps.min()
                df['timestamp'] = unix_timestamps - self.reference_time
        elif target_format == "datetime":
            df['timestamp'] = pd.to_datetime(unix_timestamps, unit='s')
        else:
            raise ValueError(f"Неизвестный целевой формат: {target_format}")
        
        logger.info(f"Нормализовано {len(df)} записей: {source_format} -> {target_format}")

        # Валидация монотонности временной шкалы
        if 'timestamp' in df.columns and len(df) > 1:
            timestamps = df['timestamp'].dropna().values
            if len(timestamps) > 1:
                diffs = np.diff(timestamps)
                non_monotonic = np.sum(diffs < 0)
                if non_monotonic > 0:
                    logger.warning(
                        "Обнаружена немонотонность временной шкалы: %d из %d шагов "
                        "с отрицательной разницей (макс. отрицательная: %.6f с). "
                        "Контракт времени нарушен.",
                        non_monotonic, len(diffs), abs(min(diffs))
                    )

        return df
    
    def _detect_time_column(self, df: pd.DataFrame) -> Optional[str]:
        """
        Определение колонки с временными метками.
        
        Args:
            df: DataFrame для анализа
            
        Returns:
            Имя колонки с временем или None
        """
        # Список возможных имён колонок времени
        time_column_candidates = [
            'timestamp', 'time', 'Time', 'TIME',
            'TimeUS', 'TimeMS', 'TimeSec',
            't', 'T', 'ts', 'TS'
        ]
        
        for column in df.columns:
            # Проверяем точное совпадение
            if column in time_column_candidates:
                return column
            
            # Проверяем частичное совпадение
            column_lower = column.lower()
            if any(keyword in column_lower for keyword in ['time', 'timestamp', 'ts']):
                return column
        
        # Если не нашли, проверяем числовые колонки
        numeric_columns = df.select_dtypes(include=[np.number]).columns
        if len(numeric_columns) > 0:
            # Берём первую числовую колонку как предположение
            return numeric_columns[0]
        
        return None
    
    def detect_time_format(self, timestamps: pd.Series) -> str:
        """
        Автоматическое определение формата временных меток.
        
        Args:
            timestamps: Серия временных меток
            
        Returns:
            Строка с идентификатором формата
        """
        if len(timestamps) == 0:
            return "unknown"
        
        sample = timestamps.iloc[0]
        
        # Проверяем различные форматы с более точными порогами
        if sample > self.UNIX_THRESHOLD:
            # Значение больше 1e9 - вероятно UNIX время
            if sample > 1e15:  # Более 1e15 - наносекунды
                return "unix_nanoseconds"
            elif sample > 1e12:  # Более 1e12 - микросекунды
                return "unix_microseconds"
            else:
                return "unix_seconds"
        elif sample < 100000:  # Меньше ~27 часов
            return "relative_seconds"  # Относительное время в секундах
        elif sample < 1e6:  # Меньше ~11 дней
            return "relative_milliseconds"  # Относительное время в миллисекундах
        else:
            # Значения между 1e6 и 1e9 могут быть миллисекундами или другими форматами
            if sample < 1e9:
                return "relative_milliseconds"
            else:
                return "unknown"
    
    def _convert_to_unix(self, timestamps: pd.Series, source_format: str) -> np.ndarray:
        """Преобразование временных меток в UNIX время (секунды с 1970)."""
        if source_format == "unix_seconds":
            return timestamps.values
        elif source_format == "unix_microseconds":
            return timestamps.values / 1e6
        elif source_format == "unix_nanoseconds":
            # Наносекунды с 1970, делим на 1e9
            return timestamps.values / 1e9
        elif source_format == "relative_seconds":
            # Предполагаем, что это секунды от начала записи
            # Для преобразования в UNIX нужно знать абсолютное время начала
            # Используем текущее время как опорное, если не задано
            if self.reference_time is None:
                self.reference_time = datetime.now().timestamp()
            return self.reference_time + timestamps.values
        elif source_format == "relative_milliseconds":
            if self.reference_time is None:
                self.reference_time = datetime.now().timestamp()
            return self.reference_time + (timestamps.values / 1000)
        else:
            logger.warning(f"Неизвестный формат времени: {source_format}")
            return timestamps.values
    
    def align_time_ranges(self, dataframes: Dict[str, pd.DataFrame], 
                         method: str = "intersection") -> Dict[str, pd.DataFrame]:
        """
        Выравнивание временных диапазонов нескольких DataFrame.
        
        Args:
            dataframes: Словарь {имя: DataFrame}
            method: Метод выравнивания:
                - "intersection": использовать пересечение временных диапазонов
                - "union": использовать объединение временных диапазонов
                - "reference": использовать диапазон reference_df
        
        Returns:
            Словарь с выровненными DataFrame
        """
        if not dataframes:
            return {}
        
        # Нормализуем все DataFrame к относительному времени
        normalized_dfs = {}
        for name, df in dataframes.items():
            normalized_df = self.normalize_timestamps(df, target_format="relative")
            normalized_dfs[name] = normalized_df
        
        # Определяем общий временной диапазон
        all_min_times = []
        all_max_times = []
        
        for name, df in normalized_dfs.items():
            if len(df) > 0:
                all_min_times.append(df['timestamp'].min())
                all_max_times.append(df['timestamp'].max())
        
        if not all_min_times:
            return normalized_dfs
        
        if method == "intersection":
            common_min = max(all_min_times)
            common_max = min(all_max_times)
        elif method == "union":
            common_min = min(all_min_times)
            common_max = max(all_max_times)
        else:
            raise ValueError(f"Неизвестный метод: {method}")
        
        # Обрезаем DataFrame по общему диапазону
        aligned_dfs = {}
        for name, df in normalized_dfs.items():
            if len(df) > 0:
                mask = (df['timestamp'] >= common_min) & (df['timestamp'] <= common_max)
                aligned_df = df[mask].copy()
                if len(aligned_df) > 0:
                    aligned_dfs[name] = aligned_df
                    logger.info(f"Выровнен {name}: {len(aligned_df)} записей, "
                              f"диапазон {common_min:.1f}-{common_max:.1f} сек")
                else:
                    logger.warning(f"Нет данных в общем диапазоне для {name}")
        
        return aligned_dfs
    
    def resample_to_common_frequency(self, dataframes: Dict[str, pd.DataFrame],
                                   target_frequency: float = 10.0,
                                   method: str = "linear") -> Dict[str, pd.DataFrame]:
        """
        Ресемплинг данных к общей частоте дискретизации.
        
        Args:
            dataframes: Словарь с выровненными DataFrame
            target_frequency: Целевая частота (Гц)
            method: Метод интерполяции ("linear", "nearest", "cubic")
        
        Returns:
            Словарь с ресемплированными DataFrame
        """
        resampled_dfs = {}
        
        for name, df in dataframes.items():
            if len(df) < 2:
                logger.warning(f"Недостаточно данных для ресемплинга {name}")
                resampled_dfs[name] = df
                continue
            
            # Создаём равномерную временную сетку
            time_min = df['timestamp'].min()
            time_max = df['timestamp'].max()
            dt = 1.0 / target_frequency
            uniform_times = np.arange(time_min, time_max, dt)
            
            if len(uniform_times) < 2:
                logger.warning(f"Слишком короткий временной диапазон для {name}")
                resampled_dfs[name] = df
                continue
            
            # Интерполируем все числовые колонки
            resampled_data = {'timestamp': uniform_times}
            
            for column in df.columns:
                if column == 'timestamp':
                    continue
                
                # Пропускаем нечисловые колонки
                if not pd.api.types.is_numeric_dtype(df[column]):
                    continue
                
                try:
                    # Удаляем NaN значения перед интерполяцией
                    valid_mask = ~np.isnan(df[column].values)
                    if np.sum(valid_mask) < 2:
                        continue
                    
                    # Простая линейная интерполяция без scipy
                    x_original = df['timestamp'].values[valid_mask]
                    y_original = df[column].values[valid_mask]
                    
                    # Сортируем по времени
                    sort_idx = np.argsort(x_original)
                    x_original = x_original[sort_idx]
                    y_original = y_original[sort_idx]
                    
                    # Линейная интерполяция
                    if method == "linear":
                        # Используем numpy.interp для линейной интерполяции
                        resampled_values = np.interp(
                            uniform_times,
                            x_original,
                            y_original,
                            left=np.nan,
                            right=np.nan
                        )
                    elif method == "nearest":
                        # Ближайший сосед
                        indices = np.searchsorted(x_original, uniform_times)
                        indices = np.clip(indices, 0, len(x_original) - 1)
                        resampled_values = y_original[indices]
                    else:
                        # По умолчанию линейная интерполяция
                        resampled_values = np.interp(
                            uniform_times,
                            x_original,
                            y_original,
                            left=np.nan,
                            right=np.nan
                        )
                    
                    resampled_data[column] = resampled_values
                    
                except Exception as e:
                    logger.warning(f"Ошибка интерполяции колонки {column} для {name}: {e}")
                    # Заполняем NaN
                    resampled_data[column] = np.full(len(uniform_times), np.nan)
            
            # Создаём новый DataFrame
            resampled_df = pd.DataFrame(resampled_data)
            resampled_dfs[name] = resampled_df
            
            logger.info(f"Ресемплирован {name}: {len(df)} -> {len(resampled_df)} записей, "
                       f"частота {target_frequency} Гц")
        
        return resampled_dfs
    
    def merge_dataframes(self, dataframes: Dict[str, pd.DataFrame],
                        merge_method: str = "outer") -> pd.DataFrame:
        """
        Объединение нескольких DataFrame в один.
        
        Args:
            dataframes: Словарь с выровненными и ресемплированными DataFrame
            merge_method: Метод объединения ("outer", "inner", "left")
        
        Returns:
            Объединённый DataFrame
        """
        if not dataframes:
            return pd.DataFrame()
        
        # Собираем все DataFrame в список
        dfs_to_merge = []
        
        for name, df in dataframes.items():
            if len(df) == 0:
                continue
            
            # Добавляем префикс к именам колонок (кроме timestamp)
            df_prefixed = df.copy()
            for column in df.columns:
                if column != 'timestamp':
                    df_prefixed = df_prefixed.rename(columns={column: f"{name}_{column}"})
            
            dfs_to_merge.append(df_prefixed)
        
        if not dfs_to_merge:
            return pd.DataFrame()
        
        # Объединяем по timestamp
        merged_df = dfs_to_merge[0]
        
        for i in range(1, len(dfs_to_merge)):
            merged_df = pd.merge(merged_df, dfs_to_merge[i],
                               on='timestamp',
                               how=merge_method,
                               suffixes=('', f'_dup{i}'))
        
        # Сортируем по времени
        merged_df = merged_df.sort_values('timestamp').reset_index(drop=True)
        
        logger.info(f"Объединено {len(dataframes)} источников, "
                   f"итого {len(merged_df)} записей, {len(merged_df.columns)} колонок")
        
        return merged_df
    
    def get_statistics(self) -> Dict[str, Any]:
        """Получение статистики по обработанным данным."""
        reference_time_human = None
        if self.reference_time:
            try:
                reference_time_human = datetime.fromtimestamp(self.reference_time).isoformat()
            except (ValueError, OSError):
                # Если значение выходит за пределы допустимого диапазона дат
                reference_time_human = f"Invalid timestamp: {self.reference_time}"
        
        return {
            "detected_formats": self.detected_formats,
            "reference_time": self.reference_time,
            "reference_time_human": reference_time_human
        }
