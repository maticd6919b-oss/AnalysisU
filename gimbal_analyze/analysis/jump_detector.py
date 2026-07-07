"""
Детектор скачков и компенсация переполнения (wrap-around) для данных лога Klin.
"""
import numpy as np
import pandas as pd
from typing import List, Tuple, Dict, Optional, Union
import logging

logger = logging.getLogger(__name__)

class JumpDetector:
    """
    Обнаружение скачков в временных рядах с адаптивным порогом.
    Поддерживает классификацию полей и определение переполнения.
    """
    
    # Известные диапазоны для wrap-around (значение, погрешность)
    KNOWN_WRAP_VALUES = {
        '16bit_signed': 32768,
        '16bit_unsigned': 65536,
        'angle_360': 360,
        'angle_180': 180,
        'angle_720': 720,  # 32768 * 0.02197265625 (масштабированные сырые 16-битные углы)
        'angle_2pi': 6.283185307179586,  # 2π радиан
        'byte': 256,
    }
    
    def __init__(self, threshold_factor: float = 10.0, min_jump_ratio: float = 0.01):
        """
        Args:
            threshold_factor: множитель медианной разности для определения скачка.
            min_jump_ratio: минимальная доля скачков для классификации поля как подверженного переполнению.
        """
        self.threshold_factor = threshold_factor
        self.min_jump_ratio = min_jump_ratio
    
    def detect_jumps(self, series: pd.Series, threshold: Optional[float] = None) -> Dict:
        """
        Обнаружение скачков в ряду.
        
        Returns:
            Словарь с результатами:
            - 'jump_indices': индексы скачков (перед скачком)
            - 'jump_magnitudes': величины скачков (после - до)
            - 'threshold': использованный порог
            - 'median_diff': медианная абсолютная разность
            - 'stats': статистика разностей
        """
        if len(series) < 2:
            return {'jump_indices': [], 'jump_magnitudes': [], 'threshold': 0, 'median_diff': 0, 'stats': {}}
        
        values = series.values
        diff = np.diff(values)
        abs_diff = np.abs(diff)
        
        # Игнорируем NaN
        mask = ~np.isnan(diff)
        if not mask.any():
            return {'jump_indices': [], 'jump_magnitudes': [], 'threshold': 0, 'median_diff': 0, 'stats': {}}
        
        diff = diff[mask]
        abs_diff = abs_diff[mask]
        
        # Вычисляем медианную абсолютную разность (MAD)
        median_diff = np.median(abs_diff)
        if median_diff == 0:
            median_diff = np.mean(abs_diff) if np.mean(abs_diff) > 0 else 1.0
        
        # Порог скачка
        if threshold is None:
            threshold = median_diff * self.threshold_factor
        
        # Находим скачки
        jump_mask = abs_diff > threshold
        jump_indices = np.where(jump_mask)[0]
        jump_magnitudes = diff[jump_mask]
        
        # Статистика разностей
        stats = {
            'median_diff': median_diff,
            'mean_diff': np.mean(abs_diff),
            'std_diff': np.std(abs_diff),
            'max_diff': np.max(abs_diff),
            'min_diff': np.min(abs_diff),
            'num_jumps': len(jump_indices),
            'jump_ratio': len(jump_indices) / len(diff) if len(diff) > 0 else 0,
        }
        
        return {
            'jump_indices': jump_indices,
            'jump_magnitudes': jump_magnitudes,
            'threshold': threshold,
            'median_diff': median_diff,
            'stats': stats,
        }
    
    def classify_field(self, series: pd.Series) -> Dict:
        """
        Классификация поля по диапазону и статистике скачков.
        
        Returns:
            Словарь с классификацией:
            - 'type': 'angle', 'distance', 'time', 'raw_16bit', 'raw_8bit', 'unknown'
            - 'wrap_candidate': предполагаемое значение wrap-around (или None)
            - 'range': (min, max)
            - 'suggested_unit': предполагаемая единица измерения
        """
        if len(series) == 0:
            return {'type': 'unknown', 'wrap_candidate': None, 'range': (0, 0), 'suggested_unit': 'unknown'}
        
        min_val = series.min()
        max_val = series.max()
        range_val = max_val - min_val
        
        # Проверяем известные диапазоны
        wrap_candidate = None
        field_type = 'unknown'
        unit = 'unknown'
        
        # 16-битные знаковые значения
        if min_val >= -32768 and max_val <= 32767 and (max_val - min_val > 30000):
            field_type = 'raw_16bit_signed'
            wrap_candidate = 32768
            unit = 'LSB'
        
        # 16-битные беззнаковые значения
        if min_val >= 0 and max_val <= 65535 and (max_val - min_val > 60000):
            field_type = 'raw_16bit_unsigned'
            wrap_candidate = 65536
            unit = 'LSB'
        
        # 8-битные значения
        if min_val >= 0 and max_val <= 255:
            field_type = 'raw_8bit'
            wrap_candidate = 256
            unit = 'LSB'
        
        # Углы в градусах (диапазон около 360, 180, 720)
        # Расширенный диапазон для масштабированных углов (до ±1000 градусов)
        if -1000 <= min_val <= 1000 and -1000 <= max_val <= 1000:
            # Проверяем типичные wrap значения через анализ скачков
            jump_result = self.detect_jumps(series)
            if jump_result['stats']['num_jumps'] > 0:
                jump_magnitudes = jump_result['jump_magnitudes']
                abs_jumps = np.abs(jump_magnitudes)
                # Проверяем, близки ли скачки к известным wrap значениям
                for wrap_val in [360, 180, 720, 90]:
                    # Считаем сколько скачков близко к wrap_val
                    close_count = np.sum(np.abs(abs_jumps - wrap_val) < wrap_val * 0.3)  # в пределах 30%
                    if close_count > 0 and close_count / len(jump_magnitudes) > 0.5:  # более 50% скачков соответствуют
                        field_type = 'angle'
                        wrap_candidate = wrap_val
                        unit = 'deg'
                        break
        
        # Если не определили через скачки, проверяем диапазон
        if field_type == 'unknown' and -1000 <= min_val <= 1000 and -1000 <= max_val <= 1000:
            # Просто предположим, что это угол
            field_type = 'angle'
            unit = 'deg'
            # Попробуем угадать wrap по диапазону
            if range_val > 700:
                wrap_candidate = 720
            elif range_val > 350:
                wrap_candidate = 360
            elif range_val > 170:
                wrap_candidate = 180
            else:
                wrap_candidate = None
        
        # Время (значения в миллисекундах? микросекундах?)
        if max_val > 1000 and series.mean() > 1000 and field_type == 'unknown':
            # Возможно время в микросекундах
            field_type = 'time'
            unit = 'us'
        
        # Расстояние (положительные большие значения)
        if min_val >= 0 and max_val > 1000 and field_type == 'unknown':
            field_type = 'distance'
            unit = 'cm'
        
        return {
            'type': field_type,
            'wrap_candidate': wrap_candidate,
            'range': (min_val, max_val),
            'suggested_unit': unit,
        }
    
    def detect_wrap_around(self, series: pd.Series, wrap_value: float) -> Dict:
        """
        Детектирование скачков, вызванных переполнением (wrap-around).
        
        Args:
            series: временной ряд
            wrap_value: значение, при котором происходит переполнение (например, 360 для углов)
        
        Returns:
            Словарь с результатами:
            - 'wrap_indices': индексы, где произошло переполнение
            - 'wrap_directions': направление (+1 для увеличения через границу, -1 для уменьшения)
            - 'corrected_series': ряд с компенсированными скачками (unwrap)
        """
        if len(series) < 2:
            return {'wrap_indices': [], 'wrap_directions': [], 'corrected_series': series}
        
        values = series.values.copy()
        diff = np.diff(values)
        # Ужесточённый порог: скачок должен быть близок к wrap_value в пределах 5%
        tolerance = wrap_value * 0.05  # 5%
        wrap_mask = np.abs(np.abs(diff) - wrap_value) < tolerance
        
        wrap_indices = np.where(wrap_mask)[0]
        wrap_directions = np.sign(diff[wrap_mask])
        
        # Объединяем близкие индексы (разница <= 5) в одно событие
        if len(wrap_indices) > 0:
            merged_indices = []
            merged_directions = []
            i = 0
            while i < len(wrap_indices):
                idx = wrap_indices[i]
                dir = wrap_directions[i]
                # Ищем следующий индекс, который близок к текущему
                j = i + 1
                while j < len(wrap_indices) and (wrap_indices[j] - idx) <= 5:
                    # Объединяем направления (берём преобладающее)
                    dir = np.sign(dir + wrap_directions[j])
                    j += 1
                merged_indices.append(idx)
                merged_directions.append(dir)
                i = j
            wrap_indices = np.array(merged_indices)
            wrap_directions = np.array(merged_directions)
        
        # Компенсация (unwrap)
        corrected = values.copy()
        cumulative_shift = 0.0
        for i, idx in enumerate(wrap_indices):
            direction = wrap_directions[i]
            # Определяем, нужно ли добавлять или вычитать wrap_value
            # Если direction > 0 (скачок положительный), значит значение перескочило снизу вверх через границу
            # Например, -179 -> 179 (разница +358). Чтобы компенсировать, нужно вычесть wrap_value
            if direction > 0:
                cumulative_shift -= wrap_value
            else:
                cumulative_shift += wrap_value
            
            # Применяем сдвиг ко всем последующим значениям
            corrected[idx+1:] += cumulative_shift
        
        # Пост-проверка: если скорректированные значения выходят за разумные пределы,
        # возможно, коррекция ошибочна. Откатываем.
        reasonable_limit = wrap_value * 10  # например, 7200 градусов
        max_abs = np.nanmax(np.abs(corrected))
        if max_abs > reasonable_limit:
            logger.warning(
                f"Коррекция переполнения для ряда {series.name} привела к большим значениям "
                f"(max abs={max_abs:.2f}, limit={reasonable_limit}). Коррекция отменена."
            )
            # Отладочный вывод
            print(f"DEBUG: wrap_value={wrap_value}, max_abs={max_abs}, limit={reasonable_limit}, returning original series")
            return {'wrap_indices': [], 'wrap_directions': [], 'corrected_series': series}
        
        return {
            'wrap_indices': wrap_indices,
            'wrap_directions': wrap_directions,
            'corrected_series': pd.Series(corrected, index=series.index),
        }
    
    def analyze_field(self, series: pd.Series) -> Dict:
        """
        Полный анализ поля: классификация, обнаружение скачков, обнаружение переполнения.
        
        Returns:
            Словарь с полной информацией.
        """
        classification = self.classify_field(series)
        jump_result = self.detect_jumps(series)
        
        wrap_result = None
        if classification['wrap_candidate'] is not None:
            wrap_result = self.detect_wrap_around(series, classification['wrap_candidate'])
            # Если wrap_indices пустые, считаем, что переполнения нет
            if len(wrap_result['wrap_indices']) == 0:
                wrap_result = None
        
        return {
            'classification': classification,
            'jumps': jump_result,
            'wrap': wrap_result,
        }


def unwrap_series(series: pd.Series, wrap_value: float) -> pd.Series:
    """
    Компенсация переполнения в ряду (unwrap).
    
    Args:
        series: исходный ряд
        wrap_value: значение переполнения (например, 360 для углов в градусах)
    
    Returns:
        Ряд с компенсированными скачками.
    """
    detector = JumpDetector()
    result = detector.detect_wrap_around(series, wrap_value)
    return result['corrected_series']


def detect_and_correct_jumps(df: pd.DataFrame, field_names: List[str] = None) -> Tuple[pd.DataFrame, Dict]:
    """
    Обнаружение и коррекция скачков в указанных полях DataFrame.
    
    Args:
        df: исходный DataFrame
        field_names: список полей для анализа (если None, анализируются все числовые столбцы)
    
    Returns:
        Корректированный DataFrame и словарь с результатами анализа для каждого поля.
    """
    if field_names is None:
        field_names = df.select_dtypes(include=[np.number]).columns.tolist()
    
    detector = JumpDetector()
    results = {}
    df_corrected = df.copy()
    
    for field in field_names:
        if field not in df.columns:
            continue
        series = df[field]
        if not np.issubdtype(series.dtype, np.number):
            continue
        
        analysis = detector.analyze_field(series)
        results[field] = analysis
        
        # Если обнаружено переполнение, применяем коррекцию
        if analysis['wrap'] is not None:
            corrected = analysis['wrap']['corrected_series']
            df_corrected[field] = corrected
            logger.info(f"Скорректировано переполнение в поле {field}, wrap_value={analysis['classification']['wrap_candidate']}")
    
    return df_corrected, results


if __name__ == "__main__":
    # Пример использования
    import sys
    sys.path.insert(0, '.')
    
    # Создаём тестовые данные
    data = pd.DataFrame({
        'angle': np.array([0, 10, 20, 350, 360, 370, 380]),  # переполнение при 360
        'raw_16bit': np.array([0, 1000, 32700, 32767, -32768, -32700, 0]),
        'normal': np.array([1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6]),
    })
    
    detector = JumpDetector()
    for col in data.columns:
        print(f"\n--- Анализ поля {col} ---")
        analysis = detector.analyze_field(data[col])
        print(f"Классификация: {analysis['classification']}")
        print(f"Скачки: {analysis['jumps']['num_jumps']}")
        if analysis['wrap']:
            print(f"Переполнение обнаружено: {len(analysis['wrap']['wrap_indices'])} событий")
            print(f"Скорректированные значения: {analysis['wrap']['corrected_series'].values}")
        else:
            print("Переполнение не обнаружено.")