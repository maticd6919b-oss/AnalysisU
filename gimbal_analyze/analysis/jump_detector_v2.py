#!/usr/bin/env python3
"""
Улучшенный детектор скачков с поддержкой угловых мер и интеллектуальной коррекцией.
"""
import numpy as np
import pandas as pd
import logging
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class FieldClassification:
    """Классификация поля."""
    type: str  # 'angle_degrees', 'angle_millidegrees', 'raw_16bit_signed', 'raw_16bit_unsigned', 'raw_8bit', 'unknown'
    wrap_candidate: Optional[float]  # кандидат на переполнение (360, 360000, 32768, 65536, 256)
    scaling_factor: float = 1.0  # коэффициент масштабирования в градусы
    physical_range: Tuple[float, float] = (-180.0, 180.0)  # физический диапазон в градусах
    confidence: float = 0.0  # уверенность классификации (0..1)

class JumpDetectorV2:
    """
    Улучшенный детектор скачков с адаптивным порогом и поддержкой угловых мер.
    """
    
    # Ключевые слова для идентификации угловых полей
    ANGULAR_KEYWORDS = ['yaw', 'pitch', 'roll', 'angle', 'imu', 'target', 'frame', 'camera', 'gyro', 'acc']
    
    def __init__(self, 
                 jump_threshold_multiplier: float = 5.0,
                 wrap_tolerance: float = 0.1,
                 min_jump_magnitude_ratio: float = 0.2):
        """
        Args:
            jump_threshold_multiplier: множитель медианы разностей для порога обнаружения скачков
            wrap_tolerance: допуск для определения переполнения (доля от wrap_value)
            min_jump_magnitude_ratio: минимальное отношение величины скачка к wrap_value для классификации как переполнения
        """
        self.jump_threshold_multiplier = jump_threshold_multiplier
        self.wrap_tolerance = wrap_tolerance
        self.min_jump_magnitude_ratio = min_jump_magnitude_ratio
    
    def classify_field(self, series: pd.Series) -> FieldClassification:
        """
        Классификация поля с улучшенной эвристикой.
        """
        values = series.dropna().values
        if len(values) < 10:
            return FieldClassification(type='unknown', wrap_candidate=None, confidence=0.0)
        
        name = series.name if hasattr(series, 'name') else ''
        name_lower = name.lower()
        
        # Базовая статистика
        min_val = np.min(values)
        max_val = np.max(values)
        range_val = max_val - min_val
        median = np.median(values)
        std = np.std(values)
        
        # Анализ разностей
        diff = np.diff(values)
        abs_diff = np.abs(diff)
        median_diff = np.median(abs_diff) if len(abs_diff) > 0 else 0
        
        # Определение типа на основе диапазона и имени
        field_type = 'unknown'
        wrap_candidate = None
        scaling_factor = 1.0
        confidence = 0.5
        
        # Проверка на raw 16-bit unsigned (0..65535)
        if min_val >= 0 and max_val <= 65535 and range_val > 30000:
            field_type = 'raw_16bit_unsigned'
            wrap_candidate = 65536.0
            scaling_factor = 360.0 / 65536.0
            confidence = 0.8
            # Уточнение по имени
            if any(keyword in name_lower for keyword in self.ANGULAR_KEYWORDS):
                confidence = 0.9
        
        # Проверка на raw 16-bit signed (-32768..32767)
        elif min_val >= -32768 and max_val <= 32767 and range_val > 30000:
            field_type = 'raw_16bit_signed'
            wrap_candidate = 32768.0
            scaling_factor = 360.0 / 65536.0
            confidence = 0.8
            if any(keyword in name_lower for keyword in self.ANGULAR_KEYWORDS):
                confidence = 0.9
        
        # Проверка на миллиградусы (-180000..180000)
        elif min_val >= -200000 and max_val <= 200000 and range_val > 100000:
            field_type = 'angle_millidegrees'
            wrap_candidate = 360000.0
            scaling_factor = 0.001
            confidence = 0.9
        
        # Проверка на градусы (-360..360)
        elif min_val >= -400 and max_val <= 400 and range_val > 100:
            field_type = 'angle_degrees'
            wrap_candidate = 360.0
            scaling_factor = 1.0
            confidence = 0.9
        
        # Проверка на raw 8-bit (0..255)
        elif min_val >= 0 and max_val <= 255 and range_val > 100:
            field_type = 'raw_8bit'
            wrap_candidate = 256.0
            scaling_factor = 1.0
            confidence = 0.7
        
        else:
            # Попробуем определить по имени
            if any(keyword in name_lower for keyword in self.ANGULAR_KEYWORDS):
                field_type = 'angle_degrees'
                wrap_candidate = 360.0
                scaling_factor = 1.0
                confidence = 0.6
            else:
                # Неизвестный тип
                field_type = 'unknown'
                wrap_candidate = None
                scaling_factor = 1.0
                confidence = 0.3
        
        # Уточнение wrap_candidate на основе гистограммы разностей
        if wrap_candidate is not None and len(abs_diff) > 10:
            # Ищем скачки, близкие к wrap_candidate
            near_wrap = abs_diff[np.abs(abs_diff - wrap_candidate) < wrap_candidate * self.wrap_tolerance]
            if len(near_wrap) > 3:
                # Проверяем, что близкие скачки составляют значительную долю от всех скачков
                # (чтобы избежать уточнения на основе случайных скачков)
                all_jumps = abs_diff[abs_diff > np.median(abs_diff) * self.jump_threshold_multiplier]
                if len(all_jumps) > 0 and len(near_wrap) / len(all_jumps) > 0.3:
                    # Уточняем wrap_candidate как медиану близких скачков
                    refined_wrap = np.median(near_wrap)
                    if abs(refined_wrap - wrap_candidate) < wrap_candidate * 0.2:
                        wrap_candidate = refined_wrap
                        confidence = min(1.0, confidence + 0.1)
        
        return FieldClassification(
            type=field_type,
            wrap_candidate=wrap_candidate,
            scaling_factor=scaling_factor,
            physical_range=(-180.0, 180.0) if field_type.startswith('angle') else (-180.0, 180.0),
            confidence=confidence
        )
    
    def detect_jumps(self, series: pd.Series, classification: FieldClassification) -> Dict:
        """
        Обнаружение скачков с адаптивным порогом.
        """
        values = series.dropna().values
        if len(values) < 2:
            return {'num_jumps': 0, 'jump_indices': [], 'jump_magnitudes': []}
        
        diff = np.diff(values)
        abs_diff = np.abs(diff)
        
        # Адаптивный порог на основе медианы разностей
        median_diff = np.median(abs_diff) if len(abs_diff) > 0 else 0
        threshold = median_diff * self.jump_threshold_multiplier
        
        # Индексы скачков
        jump_indices = np.where(abs_diff > threshold)[0].tolist()
        jump_magnitudes = diff[jump_indices].tolist() if len(jump_indices) > 0 else []
        
        # Фильтрация ложных скачков (слишком маленькие относительно wrap_candidate)
        if classification.wrap_candidate is not None:
            filtered_indices = []
            filtered_magnitudes = []
            for idx, mag in zip(jump_indices, jump_magnitudes):
                if abs(mag) > classification.wrap_candidate * self.min_jump_magnitude_ratio:
                    filtered_indices.append(idx)
                    filtered_magnitudes.append(mag)
            jump_indices = filtered_indices
            jump_magnitudes = filtered_magnitudes
        
        return {
            'num_jumps': len(jump_indices),
            'jump_indices': jump_indices,
            'jump_magnitudes': jump_magnitudes,
            'threshold': threshold,
            'median_diff': median_diff
        }
    
    def validate_wrap(self, series: pd.Series, classification: FieldClassification, wrap_indices: List[int], wrap_directions: List[int], wrap_value: float) -> Tuple[bool, float]:
        """
        Валидация обнаруженных переполнений.
        Возвращает (is_valid, confidence_factor).
        """
        if len(wrap_indices) == 0:
            return False, 0.0
        
        values = series.dropna().values
        diff = np.diff(values)
        
        # 1. Проверка регулярности интервалов
        if len(wrap_indices) > 2:
            intervals = np.diff(wrap_indices)
            mean_interval = np.mean(intervals)
            std_interval = np.std(intervals)
            regularity_ratio = std_interval / (mean_interval + 1e-9)
            if regularity_ratio > 0.8:
                logger.debug(f"Переполнения нерегулярны (std/mean={regularity_ratio:.2f})")
                # Не отменяем, но снижаем уверенность
                regularity_confidence = 0.3
            else:
                regularity_confidence = 1.0
        else:
            regularity_confidence = 0.5
        
        # 2. Проверка точности величины скачков
        magnitudes = []
        for idx in wrap_indices:
            if idx < len(diff):
                magnitudes.append(abs(diff[idx]))
        if magnitudes:
            avg_deviation = np.mean(np.abs(np.array(magnitudes) - wrap_value))
            tolerance = wrap_value * self.wrap_tolerance
            if avg_deviation > tolerance * 2:
                logger.debug(f"Среднее отклонение скачков от wrap_value велико: {avg_deviation:.2f} (допуск {tolerance:.2f})")
                magnitude_confidence = max(0.1, 1.0 - avg_deviation / (wrap_value * 0.5))
            else:
                magnitude_confidence = 1.0
        else:
            magnitude_confidence = 0.0
        
        # 3. Доля близких скачков от общего числа скачков
        all_jumps = np.where(np.abs(diff) > np.median(np.abs(diff)) * self.jump_threshold_multiplier)[0]
        if len(all_jumps) > 0:
            near_wrap = [idx for idx in wrap_indices if idx in all_jumps]
            proportion = len(near_wrap) / len(all_jumps)
            proportion_confidence = min(1.0, proportion * 2)  # если доля >0.5, уверенность высокая
        else:
            proportion_confidence = 0.0
        
        # Итоговая уверенность
        confidence = (regularity_confidence + magnitude_confidence + proportion_confidence) / 3.0
        is_valid = confidence > 0.5
        
        return is_valid, confidence
    
    def detect_wrap_around(self, series: pd.Series, classification: FieldClassification) -> Dict:
        """
        Обнаружение переполнения (wrap-around) с валидацией.
        """
        if classification.wrap_candidate is None:
            return {'wrap_indices': [], 'wrap_directions': [], 'wrap_value': None, 'count': 0, 'valid': False, 'confidence': 0.0}
        
        values = series.dropna().values
        if len(values) < 2:
            return {'wrap_indices': [], 'wrap_directions': [], 'wrap_value': classification.wrap_candidate, 'count': 0, 'valid': False, 'confidence': 0.0}
        
        diff = np.diff(values)
        wrap_value = classification.wrap_candidate
        tolerance = wrap_value * self.wrap_tolerance
        
        # Индексы, где разность близка к ±wrap_value
        wrap_indices = []
        wrap_directions = []
        
        for i, d in enumerate(diff):
            if abs(abs(d) - wrap_value) < tolerance:
                direction = 1 if d < 0 else -1  # 1: переход через верхнюю границу, -1: через нижнюю
                wrap_indices.append(i)
                wrap_directions.append(direction)
        
        # Объединение близких индексов (чтобы не считать один скачок несколько раз)
        if len(wrap_indices) > 1:
            merged_indices = []
            merged_directions = []
            current_idx = wrap_indices[0]
            current_dir = wrap_directions[0]
            
            for idx, dir in zip(wrap_indices[1:], wrap_directions[1:]):
                if idx - current_idx <= 5:  # слишком близко, вероятно тот же скачок
                    continue
                merged_indices.append(current_idx)
                merged_directions.append(current_dir)
                current_idx = idx
                current_dir = dir
            
            merged_indices.append(current_idx)
            merged_directions.append(current_dir)
            wrap_indices = merged_indices
            wrap_directions = merged_directions
        
        # Валидация
        valid, confidence = self.validate_wrap(series, classification, wrap_indices, wrap_directions, wrap_value)
        
        return {
            'wrap_indices': wrap_indices,
            'wrap_directions': wrap_directions,
            'wrap_value': wrap_value,
            'count': len(wrap_indices),
            'valid': valid,
            'confidence': confidence
        }
    
    def correct_wrap_around(self, series: pd.Series, classification: FieldClassification, wrap_info: Dict) -> pd.Series:
        """
        Коррекция переполнения с учётом физических ограничений.
        """
        if wrap_info['count'] == 0:
            return series
        
        values = series.values.copy()
        wrap_value = wrap_info['wrap_value']
        wrap_indices = wrap_info['wrap_indices']
        wrap_directions = wrap_info['wrap_directions']
        
        # Проверка регулярности скачков
        if len(wrap_indices) > 2:
            intervals = np.diff(wrap_indices)
            mean_interval = np.mean(intervals)
            std_interval = np.std(intervals)
            if std_interval > mean_interval * 0.8:
                logger.warning(f"Скачки переполнения для ряда {series.name} нерегулярны (std={std_interval:.1f}, mean={mean_interval:.1f}). Коррекция может быть ошибочной.")
                # Не отменяем, но предупреждаем
        
        # Применяем коррекцию
        cumulative_shift = 0.0
        corrected_values = values.astype(np.float64).copy()
        
        for i, (idx, direction) in enumerate(zip(wrap_indices, wrap_directions)):
            # direction: 1 означает, что значение упало (переход через верхнюю границу)
            # нужно добавить wrap_value
            shift = direction * wrap_value
            cumulative_shift += shift
            
            # Применяем сдвиг ко всем последующим значениям
            corrected_values[idx+1:] += shift
        
        # Проверка физической осмысленности
        # Преобразуем в градусы для проверки
        if classification.type.startswith('angle'):
            # Уже в градусах или миллиградусах
            if classification.type == 'angle_millidegrees':
                corrected_deg = corrected_values * 0.001
            else:
                corrected_deg = corrected_values
        else:
            # Сырые значения: применяем scaling_factor
            corrected_deg = corrected_values * classification.scaling_factor
        
        # Проверяем, что значения не выходят за физические пределы с запасом
        phys_min, phys_max = classification.physical_range
        # Расширяем пределы на 20% для учёта шума и погрешностей
        expanded_min = phys_min - 0.2 * (phys_max - phys_min)
        expanded_max = phys_max + 0.2 * (phys_max - phys_min)
        
        if np.any(corrected_deg < expanded_min) or np.any(corrected_deg > expanded_max):
            logger.warning(f"Коррекция переполнения для ряда {series.name} вышла за физические пределы (диапазон {corrected_deg.min():.2f}..{corrected_deg.max():.2f}, допустимый {expanded_min:.2f}..{expanded_max:.2f}). Коррекция отменена.")
            return series
        
        # Дополнительная проверка: максимальное абсолютное значение не должно превышать разумный предел
        max_abs_deg = np.max(np.abs(corrected_deg))
        reasonable_limit = 5000.0  # абсолютный предел в градусах (очень большой)
        
        if max_abs_deg > reasonable_limit:
            logger.warning(f"Коррекция переполнения для ряда {series.name} привела к большим значениям (max abs={max_abs_deg:.2f}, limit={reasonable_limit}). Коррекция отменена.")
            return series
        
        # Создаём новый ряд
        corrected_series = pd.Series(corrected_values, index=series.index, name=series.name)
        return corrected_series
    
    def analyze_field(self, series: pd.Series) -> Dict:
        """
        Полный анализ поля.
        """
        classification = self.classify_field(series)
        jump_info = self.detect_jumps(series, classification)
        wrap_info = self.detect_wrap_around(series, classification)
        
        # Коррекция, если обнаружено переполнение и оно валидно
        corrected_series = None
        correction_applied = False
        if wrap_info['count'] > 0 and wrap_info.get('valid', True):
            corrected_series = self.correct_wrap_around(series, classification, wrap_info)
            correction_applied = not corrected_series.equals(series)
        
        return {
            'classification': classification,
            'jumps': jump_info,
            'wrap': wrap_info,
            'correction_applied': correction_applied,
            'corrected_series': corrected_series if correction_applied else series
        }
    
    def analyze_dataframe(self, df: pd.DataFrame, fields: Optional[List[str]] = None) -> Dict:
        """
        Анализ нескольких полей DataFrame.
        """
        if fields is None:
            fields = df.columns.tolist()
        
        results = {}
        for field in fields:
            if field not in df.columns:
                continue
            
            series = df[field]
            results[field] = self.analyze_field(series)
        
        return results


if __name__ == "__main__":
    # Тестирование
    import matplotlib.pyplot as plt
    
    # Создаём тестовые данные
    np.random.seed(42)
    n = 500
    time = np.linspace(0, 10, n)
    
    # Тестовое угловое поле с переполнением
    true_angle = 30 * np.sin(2 * np.pi * 0.3 * time)
    raw_values = true_angle * 182.044  # имитация сырых единиц
    
    # Добавляем переполнение
    raw_values[200:] += 65536
    raw_values[400:] += 65536
    
    # Шум
    raw_values += np.random.normal(0, 50, n)
    
    series = pd.Series(raw_values, name='IMU_ANGLE_YAW')
    
    # Анализ
    detector = JumpDetectorV2()
    result = detector.analyze_field(series)
    
    print(f"Поле: {series.name}")
    print(f"Классификация: {result['classification'].type} (уверенность: {result['classification'].confidence:.2f})")
    print(f"Кандидат на wrap: {result['classification'].wrap_candidate}")
    print(f"Скачков: {result['jumps']['num_jumps']}")
    print(f"Переполнений: {result['wrap']['count']}")
    print(f"Коррекция применена: {result['correction_applied']}")
    
    # Визуализация
    fig, axes = plt.subplots(2, 1, figsize=(10, 6))
    
    axes[0].plot(time, series.values, label='Исходный', alpha=0.7)
    if result['correction_applied']:
        axes[0].plot(time, result['corrected_series'].values, label='Скорректированный', alpha=0.7)
    axes[0].set_title(f"Поле: {series.name}")
    axes[0].legend()
    axes[0].grid(True)
    
    # Разности
    diff_orig = np.abs(np.diff(series.values, prepend=series.values[0]))
    axes[1].plot(time, diff_orig, label='|Δ| исходный', alpha=0.7)
    if result['correction_applied']:
        diff_corr = np.abs(np.diff(result['corrected_series'].values, prepend=result['corrected_series'].values[0]))
        axes[1].plot(time, diff_corr, label='|Δ| скорректированный', alpha=0.7)
    axes[1].set_title('Абсолютные разности')
    axes[1].legend()
    axes[1].grid(True)
    
    plt.tight_layout()
    plt.savefig('test_jump_detector_v2.png', dpi=150)
    print("График сохранён в test_jump_detector_v2.png")