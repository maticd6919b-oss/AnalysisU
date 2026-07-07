#!/usr/bin/env python3
"""
Улучшенный корректор скачков для угловых мер.
"""
import numpy as np
import pandas as pd
import logging
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class AngularFieldInfo:
    """Информация об угловом поле."""
    name: str
    series: pd.Series
    unit: str  # 'degrees', 'millidegrees', 'raw_16bit_signed', 'raw_16bit_unsigned', 'unknown'
    wrap_value: float  # значение переполнения (360, 360000, 32768, 65536)
    scaling_factor: float = 1.0  # коэффициент масштабирования в градусы
    physical_range: Tuple[float, float] = (-180.0, 180.0)  # физический диапазон в градусах
    
    @property
    def is_angle(self) -> bool:
        return self.unit in ('degrees', 'millidegrees')
    
    @property
    def is_raw(self) -> bool:
        return self.unit in ('raw_16bit_signed', 'raw_16bit_unsigned')
    
    def to_degrees(self, value: float) -> float:
        """Преобразовать значение в градусы."""
        if self.unit == 'degrees':
            return value
        elif self.unit == 'millidegrees':
            return value * 0.001
        elif self.unit == 'raw_16bit_signed':
            return value * self.scaling_factor
        elif self.unit == 'raw_16bit_unsigned':
            return (value - 32768) * self.scaling_factor  # предположение о смещении
        else:
            return value
    
    def from_degrees(self, value_deg: float) -> float:
        """Преобразовать градусы обратно в исходные единицы."""
        if self.unit == 'degrees':
            return value_deg
        elif self.unit == 'millidegrees':
            return value_deg * 1000.0
        elif self.unit == 'raw_16bit_signed':
            return value_deg / self.scaling_factor
        elif self.unit == 'raw_16bit_unsigned':
            return (value_deg / self.scaling_factor) + 32768
        else:
            return value_deg

class AngularJumpCorrector:
    """
    Корректор скачков для угловых мер с учётом физических ограничений.
    """
    
    # Ключевые слова для идентификации угловых полей
    ANGULAR_KEYWORDS = ['yaw', 'pitch', 'roll', 'angle', 'imu', 'target', 'frame', 'camera', 'gyro', 'acc']
    
    def __init__(self, max_jump_threshold_ratio: float = 0.2, min_continuity_improvement: float = 0.5):
        """
        Args:
            max_jump_threshold_ratio: максимальное отношение величины скачка к wrap_value для классификации как переполнения
            min_continuity_improvement: минимальное улучшение непрерывности для применения коррекции
        """
        self.max_jump_threshold_ratio = max_jump_threshold_ratio
        self.min_continuity_improvement = min_continuity_improvement
        
    def identify_angular_field(self, series: pd.Series) -> Optional[AngularFieldInfo]:
        """
        Идентификация углового поля и определение его характеристик.
        """
        name = series.name if hasattr(series, 'name') else 'unknown'
        values = series.dropna().values
        
        if len(values) < 10:
            return None
        
        # Базовая статистика
        min_val = np.min(values)
        max_val = np.max(values)
        range_val = max_val - min_val
        
        # Определение единиц измерения на основе диапазона и имени
        unit = 'unknown'
        wrap_value = None
        scaling_factor = 1.0
        
        # Проверка на сырые 16-битные беззнаковые (0..65535)
        if min_val >= 0 and max_val <= 65535 and range_val > 30000:
            # Возможно raw 16-bit unsigned
            # Проверяем наличие скачков около 65536
            unit = 'raw_16bit_unsigned'
            wrap_value = 65536.0
            scaling_factor = 360.0 / 65536.0  # предположение: полный круг = 65536 единиц
        # Проверка на сырые 16-битные знаковые (-32768..32767)
        elif min_val >= -32768 and max_val <= 32767 and range_val > 30000:
            unit = 'raw_16bit_signed'
            wrap_value = 32768.0
            scaling_factor = 360.0 / 65536.0  # полный круг = 65536 единиц, но wrap 32768
        # Проверка на миллиградусы (-180000..180000)
        elif min_val >= -200000 and max_val <= 200000 and range_val > 100000:
            unit = 'millidegrees'
            wrap_value = 360000.0
            scaling_factor = 0.001
        # Проверка на градусы (-360..360)
        elif min_val >= -400 and max_val <= 400 and range_val > 100:
            unit = 'degrees'
            wrap_value = 360.0
            scaling_factor = 1.0
        else:
            # Попробуем определить по имени
            name_lower = name.lower()
            if any(keyword in name_lower for keyword in self.ANGULAR_KEYWORDS):
                # Предполагаем градусы
                unit = 'degrees'
                wrap_value = 360.0
                scaling_factor = 1.0
            else:
                return None
        
        # Уточнение wrap_value на основе гистограммы разностей
        diff = np.diff(values)
        abs_diff = np.abs(diff)
        if len(abs_diff) > 0:
            median_diff = np.median(abs_diff)
            # Ищем скачки, близкие к wrap_value
            near_wrap = abs_diff[np.abs(abs_diff - wrap_value) < wrap_value * self.max_jump_threshold_ratio]
            if len(near_wrap) > 0:
                # Уточняем wrap_value как медиану близких скачков
                refined_wrap = np.median(near_wrap)
                if abs(refined_wrap - wrap_value) < wrap_value * 0.1:
                    wrap_value = refined_wrap
        
        return AngularFieldInfo(
            name=name,
            series=series,
            unit=unit,
            wrap_value=wrap_value,
            scaling_factor=scaling_factor,
            physical_range=(-180.0, 180.0) if unit in ('degrees', 'millidegrees') else (-180.0, 180.0)
        )
    
    def detect_jumps(self, series: pd.Series, wrap_value: float) -> Dict:
        """
        Обнаружение скачков, соответствующих переполнению.
        
        Returns:
            Словарь с индексами скачков и их направлениями.
        """
        values = series.values
        diff = np.diff(values)
        abs_diff = np.abs(diff)
        
        # Порог для обнаружения скачков
        threshold = wrap_value * (1 - self.max_jump_threshold_ratio)
        
        # Индексы, где разность близка к wrap_value
        jump_indices = np.where(abs_diff > threshold)[0]
        
        # Определение направления скачка (+1 или -1)
        jump_directions = []
        valid_indices = []
        for idx in jump_indices:
            jump = diff[idx]
            # Проверяем, что скачок близок к wrap_value или -wrap_value
            if abs(abs(jump) - wrap_value) < wrap_value * self.max_jump_threshold_ratio:
                direction = 1 if jump < 0 else -1  # если jump отрицательный, значит значение упало (переход через верхнюю границу)
                jump_directions.append(direction)
                valid_indices.append(idx)
        
        return {
            'indices': valid_indices,
            'directions': jump_directions,
            'wrap_value': wrap_value,
            'count': len(valid_indices)
        }
    
    def unwrap_series(self, series: pd.Series, field_info: Optional[AngularFieldInfo] = None) -> pd.Series:
        """
        Развёртывание ряда с учётом переполнения.
        
        Алгоритм:
        1. Автоматически идентифицировать угловое поле, если не передан field_info.
        2. Преобразовать в градусы.
        3. Применить стандартный unwrap (np.unwrap).
        4. Сохранить развёрнутый непрерывный ряд без возврата в wrap-around диапазон.
        5. Преобразовать обратно в исходные единицы.
        """
        if field_info is None:
            field_info = self.identify_angular_field(series)
            if field_info is None:
                return series

        values = series.values.copy()
        mask = ~np.isnan(values)
        
        if not np.any(mask):
            return series
        
        # Преобразование в градусы
        values_deg = np.array([field_info.to_degrees(v) for v in values])
        
        # Применяем unwrap (в радианах, потом обратно)
        values_rad = np.deg2rad(values_deg)
        unwrapped_rad = np.unwrap(values_rad)
        unwrapped_deg = np.rad2deg(unwrapped_rad)
        
        # Преобразуем обратно в исходные единицы; для degree-like полей это
        # сохраняет непрерывный развёрнутый ряд, а не возвращает его в wrap-around.
        corrected_values = np.array([field_info.from_degrees(v) for v in unwrapped_deg])
        
        # Создаём новый ряд
        corrected_series = pd.Series(corrected_values, index=series.index, name=series.name)
        
        return corrected_series
    
    def evaluate_correction_quality(self, original: pd.Series, corrected: pd.Series, field_info: AngularFieldInfo) -> Dict:
        """
        Оценка качества коррекции.
        
        Метрики:
        1. Непрерывность: средняя абсолютная разность (должна уменьшиться).
        2. Физическая осмысленность: значения должны оставаться в разумных пределах.
        3. Сохранение формы сигнала: корреляция между производными.
        """
        orig_diff = np.abs(np.diff(original.dropna().values))
        corr_diff = np.abs(np.diff(corrected.dropna().values))
        
        if len(orig_diff) == 0 or len(corr_diff) == 0:
            return {'improvement': 0.0, 'is_acceptable': False}
        
        # Средняя абсолютная разность
        mean_orig = np.mean(orig_diff)
        mean_corr = np.mean(corr_diff)
        
        # Улучшение непрерывности
        if mean_orig > 0:
            continuity_improvement = (mean_orig - mean_corr) / mean_orig
        else:
            continuity_improvement = 0.0
        
        # Проверка физических пределов
        corrected_deg = np.array([field_info.to_degrees(v) for v in corrected.dropna().values])
        within_limits = np.all(np.abs(corrected_deg) < 1000)  # не более 1000 градусов
        
        # Корреляция производных
        if len(orig_diff) > 10 and len(corr_diff) > 10:
            min_len = min(len(orig_diff), len(corr_diff))
            correlation = np.corrcoef(orig_diff[:min_len], corr_diff[:min_len])[0, 1]
            if np.isnan(correlation):
                correlation = 0.0
        else:
            correlation = 0.0
        
        # Итоговое решение
        is_acceptable = (
            continuity_improvement > self.min_continuity_improvement and
            within_limits and
            correlation > -0.5  # не должна быть сильная отрицательная корреляция
        )
        
        return {
            'continuity_improvement': continuity_improvement,
            'within_limits': within_limits,
            'correlation': correlation,
            'is_acceptable': is_acceptable,
            'mean_orig_diff': mean_orig,
            'mean_corr_diff': mean_corr
        }
    
    def correct_field(self, series: pd.Series) -> Tuple[pd.Series, Dict]:
        """
        Коррекция скачков для одного поля.
        
        Returns:
            (скорректированный_ряд, отчёт)
        """
        report = {
            'field': series.name,
            'is_angular': False,
            'correction_applied': False,
            'quality_metrics': None,
            'error': None
        }
        
        try:
            # Идентификация поля
            field_info = self.identify_angular_field(series)
            if field_info is None:
                report['is_angular'] = False
                return series, report
            
            report['is_angular'] = True
            report['field_info'] = {
                'unit': field_info.unit,
                'wrap_value': field_info.wrap_value,
                'scaling_factor': field_info.scaling_factor
            }
            
            # Обнаружение скачков
            jump_info = self.detect_jumps(series, field_info.wrap_value)
            report['jump_info'] = jump_info
            
            if jump_info['count'] == 0:
                # Нет скачков для коррекции
                return series, report
            
            # Применяем unwrap
            corrected_series = self.unwrap_series(series, field_info)
            
            # Оцениваем качество коррекции
            quality = self.evaluate_correction_quality(series, corrected_series, field_info)
            report['quality_metrics'] = quality
            
            if quality['is_acceptable']:
                report['correction_applied'] = True
                return corrected_series, report
            else:
                # Коррекция не улучшила данные
                return series, report
                
        except Exception as e:
            logger.error(f"Ошибка коррекции поля {series.name}: {e}")
            report['error'] = str(e)
            return series, report
    
    def correct_dataframe(self, df: pd.DataFrame, fields: Optional[List[str]] = None) -> Tuple[pd.DataFrame, Dict]:
        """
        Коррекция скачков для нескольких полей DataFrame.
        
        Returns:
            (скорректированный_DataFrame, сводный_отчёт)
        """
        df_corrected = df.copy()
        summary = {
            'total_fields': 0,
            'angular_fields': 0,
            'corrected_fields': 0,
            'field_reports': []
        }
        
        if fields is None:
            fields = df.columns.tolist()
        
        for field in fields:
            if field not in df.columns:
                continue
            
            summary['total_fields'] += 1
            series = df[field]
            
            corrected_series, report = self.correct_field(series)
            
            if report.get('is_angular'):
                summary['angular_fields'] += 1
            
            if report.get('correction_applied'):
                summary['corrected_fields'] += 1
                df_corrected[field] = corrected_series
            
            summary['field_reports'].append(report)
        
        logger.info(f"Угловых полей: {summary['angular_fields']}, скорректировано: {summary['corrected_fields']}")
        return df_corrected, summary


if __name__ == "__main__":
    # Тестирование
    import matplotlib.pyplot as plt
    
    # Создаём тестовые данные с переполнением
    np.random.seed(42)
    n = 1000
    time = np.linspace(0, 10, n)
    
    # Имитация угла рысканья с переполнением
    true_angle = 50 * np.sin(2 * np.pi * 0.5 * time)  # плавное изменение
    raw_values = true_angle * 182.044  # коэффициент для перевода в сырые единицы SimpleBGC
    
    # Добавляем переполнение на 300-м и 700-м индексах
    jump_indices = [300, 700]
    for idx in jump_indices:
        raw_values[idx:] += 65536  # переполнение 16-битных беззнаковых
    
    # Добавляем шум
    noise = np.random.normal(0, 10, n)
    raw_values += noise
    
    # Создаём Series
    series = pd.Series(raw_values, name='TEST_ANGLE_YAW')
    
    # Коррекция
    corrector = AngularJumpCorrector()
    corrected_series, report = corrector.correct_field(series)
    
    print(f"Поле: {report['field']}")
    print(f"Угловое: {report['is_angular']}")
    print(f"Коррекция применена: {report['correction_applied']}")
    if report.get('quality_metrics'):
        print(f"Улучшение непрерывности: {report['quality_metrics']['continuity_improvement']:.2%}")
    
    # Визуализация
    fig, axes = plt.subplots(2, 1, figsize=(10, 6))
    axes[0].plot(time, series.values, label='Исходный', alpha=0.7)
    axes[0].plot(time, corrected_series.values, label='Скорректированный', alpha=0.7)
    axes[0].set_title('Исходный и скорректированный ряд')
    axes[0].legend()
    axes[0].grid(True)
    
    axes[1].plot(time, np.abs(np.diff(series.values, prepend=series.values[0])), label='|Δ| исходный', alpha=0.7)
    axes[1].plot(time, np.abs(np.diff(corrected_series.values, prepend=corrected_series.values[0])), label='|Δ| скорректированный', alpha=0.7)
    axes[1].set_title('Абсолютные разности')
    axes[1].legend()
    axes[1].grid(True)
    
    plt.tight_layout()
    plt.savefig('test_angular_correction.png', dpi=150)
    print("График сохранён в test_angular_correction.png")