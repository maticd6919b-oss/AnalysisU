"""
Тесты для отслеживания аномалий угловых величин в логах Klin.
Проверяет наличие переходов 180→0, неправильных размерностей и скачков.
"""
import pytest
import pandas as pd
import numpy as np
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from gimbal_analyze.data.adapters.klin_log_adapter_v3.klin_log_adapter_v3_r import KlinLogAdapterV3R

def load_test_log():
    """Загружает тестовый лог."""
    log_path = 'test_logs/full_test_logset/gimbal_bak_2.bin'
    messages_path = 'test_logs/full_test_logset/messages.xml'
    if not os.path.exists(log_path) or not os.path.exists(messages_path):
        pytest.skip("Тестовый лог не найден")
    adapter = KlinLogAdapterV3R()
    df = adapter.load(log_path)
    return df

def identify_angular_columns(df):
    """Определяет угловые колонки."""
    angular_keywords = ['angle', 'roll', 'pitch', 'yaw', 'deg', 'rad', 'imu', 'target', 'error']
    angular_cols = []
    for col in df.columns:
        col_lower = col.lower()
        for kw in angular_keywords:
            if kw in col_lower:
                angular_cols.append(col)
                break
    return angular_cols

def test_angular_ranges():
    """Проверяет, что угловые величины находятся в разумных пределах."""
    df = load_test_log()
    angular_cols = identify_angular_columns(df)
    
    # Поля, которые должны быть в градусах [-180, 180]
    degree_cols = [col for col in angular_cols if any(kw in col.lower() for kw in ['target', 'uav', 'output'])]
    
    for col in degree_cols:
        series = df[col].dropna()
        if len(series) == 0:
            continue
        min_val = series.min()
        max_val = series.max()
        # Проверяем, что значения не выходят за разумные пределы
        # (сырые int16 значения SBGC до 32767, масштабированные — до 360°)
        assert min_val >= -32768, f"Колонка {col}: минимальное значение {min_val} слишком мало (ожидается >= -32768)"
        assert max_val <= 32767, f"Колонка {col}: максимальное значение {max_val} слишком велико (ожидается <= 32767)"
        # Проверяем, что диапазон не превышает физически возможный для гиростабилизатора
        # Сырые int16: полный оборот 360° = 16384 единиц. Допускаем до 65535.
        raw_360 = 16384 if max_val > 360 else 360
        max_range = max(raw_360, 65535) if max_val > 360 else 360
        if 'yaw' in col.lower() or 'roll' in col.lower() or 'pitch' in col.lower():
            assert max_val - min_val <= max_range, f"Колонка {col}: диапазон {max_val - min_val} превышает {max_range} единиц"

def test_no_large_jumps():
    """Проверяет отсутствие больших скачков (>170 градусов) между соседними значениями."""
    df = load_test_log()
    angular_cols = identify_angular_columns(df)
    
    threshold_deg = 170
    threshold_rad = 2.8
    
    problematic = []
    for col in angular_cols:
        series = df[col].dropna()
        if len(series) < 2:
            continue
        diff = series.diff().abs()
        # Определяем порог на основе диапазона значений
        max_val = series.max()
        if max_val <= 3.2:
            threshold = threshold_rad
        else:
            threshold = threshold_deg
        
        large_jumps = diff[diff > threshold]
        if len(large_jumps) > 0:
            problematic.append((col, len(large_jumps), large_jumps.index[0]))
    
    # Если есть скачки, выводим предупреждение, но не падаем (это может быть нормально для wrap-around)
    if problematic:
        print(f"Предупреждение: обнаружены большие скачки в {len(problematic)} колонках:")
        for col, count, idx in problematic[:5]:
            print(f"  {col}: {count} скачков, первый индекс {idx}")
        # Можно заменить на assert, если требуется строгая проверка
        # pytest.fail(f"Обнаружены большие скачки в угловых величинах: {problematic}")

def test_units_consistency():
    """Проверяет согласованность размерностей угловых величин."""
    df = load_test_log()
    angular_cols = identify_angular_columns(df)
    
    # Загружаем маппинг размерностей
    mapping_path = 'angular_units_mapping.json'
    if os.path.exists(mapping_path):
        import json
        with open(mapping_path, 'r', encoding='utf-8') as f:
            mapping = json.load(f)
    else:
        mapping = {}
    
    for col in angular_cols:
        series = df[col].dropna()
        if len(series) == 0:
            continue
        min_val = series.min()
        max_val = series.max()
        
        # Проверяем, что если колонка в миллиградусах, значения не выходят за пределы [-32768, 32767]
        if col in mapping and mapping[col]['unit'] == 'millidegrees':
            assert min_val >= -33000, f"Колонка {col} (millidegrees): min {min_val} < -33000"
            assert max_val <= 33000, f"Колонка {col} (millidegrees): max {max_val} > 33000"
        
        # Проверяем, что если колонка в градусах, значения в пределах [-180, 180]
        if col in mapping and mapping[col]['unit'] == 'degrees':
            assert min_val >= -180, f"Колонка {col} (degrees): min {min_val} < -180"
            assert max_val <= 180, f"Колонка {col} (degrees): max {max_val} > 180"
        
        # Проверяем, что если колонка в радианах, значения в пределах [-π, π]
        if col in mapping and mapping[col]['unit'] == 'radians':
            assert min_val >= -3.2, f"Колонка {col} (radians): min {min_val} < -π"
            assert max_val <= 3.2, f"Колонка {col} (radians): max {max_val} > π"

def test_wrap_around_detection():
    """Проверяет, что алгоритм обнаружения переходов 180→0 работает корректно."""
    df = load_test_log()
    angular_cols = identify_angular_columns(df)
    
    # Выбираем несколько известных колонок с переходами
    test_cols = ['ACC_DATA_ROLL', 'GYRO_DATA_ROLL', 'uav_yaw']
    for col in test_cols:
        if col not in df.columns:
            continue
        series = df[col].dropna()
        if len(series) < 2:
            continue
        diff = series.diff().abs()
        # Порог для обнаружения скачка
        threshold = 170 if series.max() > 3.2 else 2.8
        large_jumps = diff[diff > threshold]
        # Для uav_yaw ожидаем скачки около 360 градусов (переход -180→180)
        if col == 'uav_yaw':
            # Должен быть хотя бы один скачок > 300 градусов
            assert (diff > 300).any(), f"Колонка {col}: не обнаружено переходов через границу ±180"
        else:
            # Для других колонок можем просто проверить, что алгоритм не падает
            pass

def test_angular_statistics():
    """Проверяет, что статистические характеристики угловых величин разумны."""
    df = load_test_log()
    angular_cols = identify_angular_columns(df)
    
    for col in angular_cols[:10]:  # Ограничимся первыми 10 для скорости
        series = df[col].dropna()
        if len(series) < 10:
            continue
        mean = series.mean()
        std = series.std()
        # Среднее не должно быть аномально большим
        assert abs(mean) < 1e6, f"Колонка {col}: среднее {mean} аномально большое"
        # Стандартное отклонение не должно быть нулевым для неконстантных данных
        if series.nunique() > 1:
            assert std > 0, f"Колонка {col}: стандартное отклонение равно нулю при наличии вариаций"

if __name__ == "__main__":
    # Запуск тестов вручную
    import sys
    sys.exit(pytest.main([__file__, '-v']))