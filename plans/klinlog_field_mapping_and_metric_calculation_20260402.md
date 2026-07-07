# ДЕТАЛЬНОЕ ОПИСАНИЕ МАППИНГА ПОЛЕЙ И РАСЧЁТА МЕТРИК ДЛЯ KLINLOG
## Для проекта GimbalAnalyze
### Дата: 2026-04-02

---

## СВЯЗАННЫЕ ДОКУМЕНТЫ

1. **Финальный план правок**: [`plans/final_production_fixes_plan_20260402.md`](plans/final_production_fixes_plan_20260402.md)
2. **Архитектурный анализ**: [`plans/adapter_architecture_and_data_synchronization_report_20260401.md`](plans/adapter_architecture_and_data_synchronization_report_20260401.md)
3. **Точный маппинг переменных**: [`plans/accurate_variable_mapping_v2.md`](plans/accurate_variable_mapping_v2.md) - содержит точные коэффициенты масштабирования

---

## 1. ОБЗОР СТРУКТУРЫ KLINLOG ДАННЫХ

### 1.1. Три категории сообщений

KlinLog содержит 17 типов сообщений, которые делятся на три категории:

1. **SimpleBGC (подвес)** - только сообщение `REALTIME_DATA_4` (message_id=1)
2. **САУ Клин (система управления)** - сообщения 2-11, 14-17 (все кроме 1, 12, 13)
3. **MAVLink (БПЛА)** - сообщения `UAV_ATTITUDE` (12) и `UAV_VFR` (13)

### 1.2. Ключевые особенности

- **Разные частоты обновления**: SimpleBGC (50-1000 Гц), САУ Клин (25 Гц), MAVLink (10-25 Гц)
- **Разные единицы измерения**: int16 с коэффициентами, float (градусы, радианы, м/с)
- **Разные системы координат**: углы подвеса vs углы БПЛА
- **Разные временные метки**: необходимо синхронизировать по времени

---

## 2. ДЕТАЛЬНЫЙ МАППИНГ ПОЛЕЙ ПО УРОВНЯМ АНАЛИЗА

### 2.1. Уровень 1 (L1): IMU углы (стабильность подвеса)

**Цель**: Анализ стабильности углов IMU подвеса

**Источник данных**: SimpleBGC (message_id=1)

**Маппинг полей** (на основе `accurate_variable_mapping_v2.md`):
```
Исходное поле (KlinLog) → Целевое поле (анализ) → Коэффициент масштабирования
IMU_ANGLE_ROLL → imu_angle_roll → 0.02197265625 (int16 → градусы)
IMU_ANGLE_PITCH → imu_angle_pitch → 0.02197265625
IMU_ANGLE_YAW → imu_angle_yaw → 0.02197265625
```

**Примечание**: В документе указано "0.02197°" за единицу int16, что соответствует коэффициенту 0.02197265625

**Метрики**:
- `l1_imu_stability_roll`: стандартное отклонение `imu_angle_roll` (град)
- `l1_imu_stability_pitch`: стандартное отклонение `imu_angle_pitch` (град)
- `l1_imu_stability_yaw`: стандартное отклонение `imu_angle_yaw` (град)

### 2.2. Уровень 2 (L2): Точность наведения

**Цель**: Анализ точности наведения по угловым ошибкам

**Источник данных**: САУ Клин (message_id=15 - KLIN_DELTA_ANGLES)

**Маппинг полей**:
```
target_angle_pitch → target_angle_pitch → 1.0 (уже в градусах, тип float)
target_angle_yaw → target_angle_yaw → 1.0
```

**Примечание**: Поля `target_angle_pitch` и `target_angle_yaw` уже имеют тип float и единицы измерения "градусы" (см. раздел 1.2.11 документа)

**Метрики**:
- `l2_tracking_error_pitch`: RMSE `target_angle_pitch` (град)
- `l2_tracking_error_yaw`: RMSE `target_angle_yaw` (град)
- `l2_tracking_error_combined`: комбинированная ошибка (sqrt(pitch² + yaw²))

### 2.3. Уровень 3 (L3): Гироскоп и акселерометр

**Цель**: Анализ стабильности гироскопа и вибраций

**Источник данных**: SimpleBGC (message_id=1)

**Маппинг полей** (на основе `accurate_variable_mapping_v2.md`):
```
GYRO_DATA_ROLL → gyro_roll → 0.061037 (int16 → град/с)
GYRO_DATA_PITCH → gyro_pitch → 0.061037
GYRO_DATA_YAW → gyro_yaw → 0.061037
ACC_DATA_ROLL → acc_roll → 1/512 = 0.001953125 (int16 → g)
ACC_DATA_PITCH → acc_pitch → 0.001953125
ACC_DATA_YAW → acc_yaw → 0.001953125
```

**Примечание**: 
- Гироскоп: "0.061037° /с" за единицу int16
- Акселерометр: "1/512 g" за единицу int16

**Метрики**:
- `l3_gyro_stability_roll`: стандартное отклонение `gyro_roll` (град/с)
- `l3_gyro_stability_pitch`: стандартное отклонение `gyro_pitch` (град/с)
- `l3_accel_vibration_roll`: стандартное отклонение `acc_roll` (g)
- `l3_accel_vibration_pitch`: стандартное отклонение `acc_pitch` (g)

### 2.4. Уровень 4 (L4): Управляющие сигналы

**Цель**: Анализ плавности управляющих сигналов

**Источник данных**: САУ Клин (message_id=4 - GIMBAL_CONTROL)

**Маппинг полей**:
```
yaw_control_angle → yaw_control_angle → 1.0 (уже в градусах, тип float)
pitch_control_angle → pitch_control_angle → 1.0
yaw_control_speed → yaw_control_speed → 1.0 (уже в град/с, тип float)
pitch_control_speed → pitch_control_speed → 1.0
```

**Примечание**: Поля уже имеют тип float и правильные единицы измерения (см. раздел 1.2.4 документа)

**Метрики**:
- `l4_control_smoothness_yaw`: стандартное отклонение `yaw_control_angle` (град)
- `l4_control_smoothness_pitch`: стандартное отклонение `pitch_control_angle` (град)
- `l4_control_speed_variation`: коэффициент вариации управляющих скоростей

### 2.5. Уровень 5 (L5): Состояние системы

**Цель**: Анализ состояния атаки и трекера

**Источник данных**: САУ Клин (message_id=16, 17)

**Маппинг полей**:
```
attack_state → attack_state → 1.0 (без масштабирования, bool 0/1)
tracker_state → tracker_state → 1.0 (без масштабирования, bool 0/1)
```

**Метрики**:
- `l5_attack_percentage`: процент времени в режиме атаки (mean(attack_state) * 100)
- `l5_tracker_percentage`: процент времени с активным трекером (mean(tracker_state) * 100)
- `l5_attack_transitions`: количество переходов в/из режима атаки

### 2.6. Уровень 6 (L6): Интегральный анализ

**Цель**: Интегральный анализ с использованием данных БПЛА

**Источник данных**: MAVLink (message_id=12, 13)

**Маппинг полей**:
```
uav_roll → uav_roll → 57.2957795131 (радианы → градусы)
uav_pitch → uav_pitch → 57.2957795131
uav_yaw → uav_yaw → 57.2957795131
uav_airspeed → uav_airspeed → 1.0 (м/с, без масштабирования)
uav_alt → uav_alt → 1.0 (метры, без масштабирования)
```

**Примечание**: Поля `uav_roll`, `uav_pitch`, `uav_yaw` имеют тип float и единицы "радианы" (см. раздел 1.2.8 документа)

**Метрики**:
- `l6_uav_stability_roll`: стандартное отклонение `uav_roll` (град)
- `l6_uav_stability_pitch`: стандартное отклонение `uav_pitch` (град)
- `l6_airspeed_variation`: коэффициент вариации воздушной скорости
- `l6_altitude_variation`: стандартное отклонение высоты (м)

---

## 3. ПРОЦЕСС ОБРАБОТКИ ДАННЫХ

### 3.1. Последовательность обработки

```
1. Загрузка данных (KlinLogAdapter)
   ↓
2. Фильтрация по message_id
   ↓
3. Маппинг полей (KlinLogFieldMapper)
   ↓
4. Масштабирование единиц измерения (только для SimpleBGC int16 полей)
   ↓
5. Синхронизация временных меток
   ↓
6. Интерполяция недостающих данных
   ↓
7. Расчёт метрик (анализаторы)
```

### 3.2. Масштабирование единиц измерения

**Ключевые коэффициенты** (на основе `accurate_variable_mapping_v2.md`):

1. **Углы SimpleBGC (int16 → градусы)**: `0.02197265625`
   - Применяется к: `IMU_ANGLE_*`, `FRAME_IMU_ANGLE_*`, `TARGET_ANGLE_*`, `ACTUAL_ANGLE_*`
   - Формула: `градусы = int16_значение × 0.02197265625`

2. **Угловые скорости SimpleBGC (int16 → град/с)**: `0.061037`
   - Применяется к: `GYRO_DATA_*`
   - Формула: `град/с = int16_значение × 0.061037`

3. **Ускорения SimpleBGC (int16 → g)**: `0.001953125` (1/512)
   - Применяется к: `ACC_DATA_*`
   - Формула: `g = int16_значение × 0.001953125`

4. **Радианы → градусы**: `57.2957795131` (180/π)
   - Применяется к: `uav_roll`, `uav_pitch`, `uav_yaw`
   - Формула: `градусы = радианы × 57.2957795131`

5. **Поля САУ Клин (float)**: `1.0` (без масштабирования)
   - Применяется к: `target_angle_pitch`, `target_angle_yaw`, `yaw_control_angle`, и т.д.
   - Эти поля уже имеют правильные единицы измерения (градусы, град/с)

### 3.3. Реализация масштабирования в коде

```python
class KlinLogFieldMapper:
    """Маппер полей KlinLog с правильным масштабированием"""
    
    # Коэффициенты масштабирования из accurate_variable_mapping_v2.md
    SCALE_FACTORS = {
        # SimpleBGC углы (int16 → градусы)
        'IMU_ANGLE_ROLL': 0.02197265625,
        'IMU_ANGLE_PITCH': 0.02197265625,
        'IMU_ANGLE_YAW': 0.02197265625,
        'FRAME_IMU_ANGLE_ROLL': 0.02197265625,
        'FRAME_IMU_ANGLE_PITCH': 0.02197265625,
        'FRAME_IMU_ANGLE_YAW': 0.02197265625,
        'TARGET_ANGLE_ROLL': 0.02197265625,
        'TARGET_ANGLE_PITCH': 0.02197265625,
        'TARGET_ANGLE_YAW': 0.02197265625,
        'ACTUAL_ANGLE_ROLL': 0.02197265625,
        'ACTUAL_ANGLE_PITCH': 0.02197265625,
        'ACTUAL_ANGLE_YAW': 0.02197265625,
        
        # SimpleBGC гироскоп (int16 → град/с)
        'GYRO_DATA_ROLL': 0.061037,
        'GYRO_DATA_PITCH': 0.061037,
        'GYRO_DATA_YAW': 0.061037,
        
        # SimpleBGC акселерометр (int16 → g)
        'ACC_DATA_ROLL': 0.001953125,  # 1/512
        'ACC_DATA_PITCH': 0.001953125,
        'ACC_DATA_YAW': 0.001953125,
        
        # MAVLink углы (радианы → градусы)
        'uav_roll': 57.2957795131,
        'uav_pitch': 57.2957795131,
        'uav_yaw': 57.2957795131,
    }
    
    def map_and_scale(self, df, level):
        """
        Маппинг и масштабирование полей для указанного уровня
        
        Args:
            df: исходный DataFrame
            level: уровень анализа (L1-L6)
        
        Returns:
            DataFrame с маппированными и масштабированными полями
        """
        # Получить конфигурацию маппинга для уровня
        level_config = self.LEVEL_FIELD_MAPPING.get(level, {})
        
        # Создать копию DataFrame
        df_mapped = df.copy()
        
        # Применить маппинг и масштабирование
        for source_field, target_field in level_config.get('mapping', {}).items():
            if source_field in df_mapped.columns:
                # Применить масштабирование, если есть коэффициент
                scale_factor = self.SCALE_FACTORS.get(source_field, 1.0)
                if scale_factor != 1.0:
                    df_mapped[target_field] = df_mapped[source_field] * scale_factor
                else:
                    df_mapped[target_field] = df_mapped[source_field]
        
        return df_mapped
```

### 3.4. Синхронизация временных меток

**Проблема**: Разные сообщения имеют разные временные метки и частоты обновления

**Решение**:
1. **Приведение к общему временному ряду** с фиксированной частотой (50 Гц)
2. **Линейная интерполяция** для заполнения пропущенных значений
3. **Временное окно синхронизации**: ±10 мс

---

## 4. РАСЧЁТ МЕТРИК С УЧЁТОМ ПРАВИЛЬНОГО МАСШТАБИРОВАНИЯ

### 4.1. Общий подход

Каждая метрика рассчитывается после:
1. **Фильтрации данных** по соответствующему message_id
2. **Применения маппинга полей**
3. **Правильного масштабирования единиц измерения** (согласно `accurate_variable_mapping_v2.md`)
4. **Синхронизации временных меток**

### 4.2. Пример: Расчёт метрики L1 (стабильность IMU) с правильным масштабированием

```python
def calculate_l1_metrics(df):
    """
    Расчёт метрик уровня 1 (стабильность IMU) с правильным масштабированием
    
    Args:
        df: DataFrame с маппированными и масштабированными данными
    
    Returns:
        dict: словарь с метриками уровня 1
    """
    # Фильтрация данных SimpleBGC (message_id=1)
    df_simplebgc = df[df['message_id'] == 1]
    
    # Проверка наличия данных
    if len(df_simplebgc) < 10:
        return {'l1_imu_stability_roll': None,
                'l1_imu_stability_pitch': None,
                'l1_imu_stability_yaw': None}
    
    # Расчёт стандартного отклонения (в градусах, после масштабирования)
    metrics = {
        'l1_imu_stability_roll': df_simplebgc['imu_angle_roll'].std(),
        'l1_imu_stability_pitch': df_simplebgc['imu_angle_pitch'].std(),
        'l1_imu_stability_yaw': df_simplebgc['imu_angle_yaw'].std()
    }
    
    return metrics
```

### 4.3. Пример: Расчёт метрики L3 (гироскоп и акселерометр) с правильным масштабированием

```python
def calculate_l3_metrics(df):
    """
    Расчёт метрик уровня 3 (гироскоп и акселерометр) с правильным масштабированием
    
    Args:
        df: DataFrame с маппированными и масштабированными данными
    
    Returns:
        dict: словарь с метриками уровня 3
    """
    # Фильтрация данных SimpleBGC (message_id=1)
    df_simplebgc = df[df['message_id'] == 1]
    
    # Проверка наличия данных
    if len(df_simplebgc) < 10:
        return {'l3_gyro_stability_roll': None,
                'l3_gyro_stability_pitch': None,
                'l3_accel_vibration_roll': None,
                'l3_accel_vibration_pitch': None}
    
    # Расчёт метрик с правильными единицами измерения
    metrics = {
        # Гироскоп (град/с)
        'l3_gyro_stability_roll': df_simplebgc['gyro_roll'].std(),
        'l3_gyro_stability_pitch': df_simplebgc['gyro_pitch'].std(),
        'l3_gyro_stability_yaw': df_simplebgc['gyro_yaw'].std(),
        
        # Акселерометр (g)
        'l3_accel_vibration_roll': df_simplebgc['acc_roll'].std(),
        'l3_accel_vibration_pitch': df_simplebgc['acc_pitch'].std(),
        'l3_accel_vibration_yaw': df_simplebgc['acc_yaw'].std()
    }
    
    return metrics
```

### 4.4. Режим атаки: специальная обработка с правильным маппингом

**Особенности**:
- **Фильтрация данных**: только строки с `attack_state > 0`
- **Коррекция временных меток**: учёт задержки перехода в режим атаки
- **Специальные метрики**: анализ эффективности в режиме атаки

```python
def calculate_attack_mode_metrics(df, paradigm="attack"):
    """
    Расчёт метрик для режима атаки с правильным маппингом полей
    
    Args:
        df: DataFrame с данными (уже масштабированными)
        paradigm: "attack" или "tracking"
    
    Returns:
        dict: словарь с метриками режима атаки
    """
    if paradigm != "attack":
        return {}  # Не рассчитывать для режима слежения
    
    # Фильтрация данных в режиме атаки
    df_attack = df[df['attack_state'] > 0]
    
    if len(df_attack) < 10:
        return {'attack_mode_available': False}
    
    # Расчёт метрик только для данных в режиме атаки
    metrics = {
        'attack_mode_available': True,
        'attack_duration_seconds': len(df_attack) / 50.0,  # Предполагаем 50 Гц
        'attack_percentage': len(df_attack) / len(df) * 100,
        
        # Метрики стабильности в режиме атаки (градусы)
        'attack_imu_stability_roll': df_attack['imu_angle_roll'].std(),
        'attack_imu_stability_pitch': df_attack['imu_angle_pitch'].std(),
        
        # Метрики точности в режиме атаки (градусы)
        'attack_tracking_error_pitch': np.sqrt(np.mean(df_attack['target_angle_pitch'] ** 2)),
        'attack_tracking_error_yaw': np.sqrt(np.mean(df_attack['target_angle_yaw'] ** 2)),
        
        # Метрики гироскопа в режиме атаки (град/с)
        'attack_gyro_stability_roll': df_attack['gyro_roll'].std(),
        'attack_gyro_stability_pitch': df_attack['gyro_pitch'].std()
    }
    
    return metrics
```

---

## 5. ИНТЕГРАЦИЯ С СУЩЕСТВУЮЩЕЙ СИСТЕМОЙ

### 5.1. Связь с `KlinLogFieldMapper`

Документ `accurate_variable_mapping_v2.md` предоставляет точные коэффициенты масштабирования, которые должны быть интегрированы в `KlinLogFieldMapper`:

```python
# В KlinLogFieldMapper.__init__()
self.scale_factors = {
    'IMU_ANGLE_ROLL': 0.02197265625,
    'IMU_ANGLE_PITCH': 0.02197265625,
    'IMU_ANGLE_YAW': 0.02197265625,
    'GYRO_DATA_ROLL': 0.061037,
    'GYRO_DATA_PITCH': 0.061037,
    'GYRO_DATA_YAW': 0.061037,
    'ACC_DATA_ROLL': 0.001953125,
    'ACC_DATA_PITCH': 0.001953125,
    'ACC_DATA_YAW': 0.001953125,
    'uav_roll': 57.2957795131,
    'uav_pitch': 57.2957795131,
    'uav_yaw': 57.2957795131
}
```

### 5.2. Связь с `AnalysisIntegrator`

`AnalysisIntegrator` должен использовать правильный маппинг и масштабирование при анализе KlinLog данных:

```python
class AnalysisIntegrator:
    def analyze_klinlog(self, df, paradigm="tracking"):
        """
        Анализ KlinLog данных с правильным маппингом и масштабированием
        
        Args:
            df: исходный DataFrame KlinLog
            paradigm: режим анализа
        
        Returns:
            dict: результаты анализа
        """
        # 1. Маппинг и масштабирование полей
        field_mapper = KlinLogFieldMapper()
        df_mapped = field_mapper.map_and_scale(df, 'all_levels')
        
        # 2. Фильтрация по режиму атаки (если нужно)
        if paradigm == "attack":
            df_mapped = self._filter_attack_mode(df_mapped)
        
        # 3. Расчёт метрик для каждого уровня
        results = {}
        for level in ['L1', 'L2', 'L3', 'L4', 'L5', 'L6']:
            analyzer = self._create_analyzer_for_level(level, paradigm)
            if analyzer:
                results[level] = analyzer.analyze(df_mapped)
        
        return results
```

### 5.3. Связь с `quality_validator`

`quality_validator` должен учитывать правильные диапазоны значений после масштабирования:

```python
class DataQualityValidator:
    def _check_value_ranges_klinlog(self, df, field):
        """
        Проверка диапазонов значений для полей KlinLog после масштабирования
        
        Args:
            df: DataFrame с данными
            field: имя поля
        
        Returns:
            Problem или None
        """
        if field not in df.columns:
            return None
        
        # Получить ожидаемый диапазон после масштабирования
        expected_range = self._get_expected_range_for_field(field)
        
        # Проверить значения
        min_val = df[field].min()
        max_val = df[field].max()
        
        if min_val < expected_range['min'] or max_val > expected_range['max']:
            return self._create_problem(
                'value_out_of_range_klinlog',
                field=field,
                severity='medium',
                details=f'Значения поля {field} вне ожидаемого диапазона: [{min_val:.2f}, {max_val:.2f}]'
            )
        
        return None
    
    def _get_expected_range_for_field(self, field):
        """
        Получить ожидаемый диапазон значений для поля KlinLog после масштабирования
        """
        ranges = {
            # Углы IMU (градусы): ±180°
            'imu_angle_roll': {'min': -180.0, 'max': 180.0},
            'imu_angle_pitch': {'min': -180.0, 'max': 180.0},
            'imu_angle_yaw': {'min': -180.0, 'max': 180.0},
            
            # Гироскоп (град/с): ±2000°/с (типично для MPU6050)
            'gyro_roll': {'min': -2000.0, 'max': 2000.0},
            'gyro_pitch': {'min': -2000.0, 'max': 2000.0},
            'gyro_yaw': {'min': -2000.0, 'max': 2000.0},
            
            # Акселерометр (g): ±16g (типично для MPU6050)
            'acc_roll': {'min': -16.0, 'max': 16.0},
            'acc_pitch': {'min': -16.0, 'max': 16.0},
            'acc_yaw': {'min': -16.0, 'max': 16.0},
            
            # Углы БПЛА (градусы): ±180°
            'uav_roll': {'min': -180.0, 'max': 180.0},
            'uav_pitch': {'min': -180.0, 'max': 180.0},
            'uav_yaw': {'min': -180.0, 'max': 180.0},
        }
        
        return ranges.get(field, {'min': -1e6, 'max': 1e6})
```

---

## 6. ЗАКЛЮЧЕНИЕ

Данный документ описывает детальный процесс маппинга полей KlinLog и расчёта метрик с правильным масштабированием единиц измерения.

### 6.1. Ключевые выводы

1. **Правильные коэффициенты масштабирования** взяты из документа [`plans/accurate_variable_mapping_v2.md`](plans/accurate_variable_mapping_v2.md)
2. **Разные типы данных требуют разного подхода**:
   - SimpleBGC (int16): требует масштабирования с коэффициентами
   - САУ Клин (float): уже имеет правильные единицы измерения
   - MAVLink (float): требует конвертации радианы → градусы
3. **Режим атаки** требует специальной обработки с фильтрацией по `attack_state > 0`
4. **Качество данных** должно проверяться с учётом правильных диапазонов значений после масштабирования

### 6.2. Рекомендации по реализации

1. **Обновить `KlinLogFieldMapper`** с коэффициентами из данного документа
2. **Интегрировать правильное масштабирование** в `AnalysisIntegrator`
3. **Обновить `quality_validator`** для проверки диапазонов после масштабирования
4. **Создать тесты** для проверки правильности масштабирования

### 6.3. Ожидаемые результаты

После реализации правильного маппинга и масштабирования:
- **Метрики будут иметь правильные единицы измерения** (градусы, град/с, g)
- **Значения метрик будут в разумных пределах** (не запредельные)
- **Качество данных улучшится** за счёт правильной обработки полей KlinLog
- **Режим атаки будет корректно анализироваться** с фильтрацией по `attack_state > 0`

---

*Документ подготовлен на основе анализа `plans/accurate_variable_mapping_v2.md` и `plans/final_production_fixes_plan_20260402.md`*
*Дата: 2026-04-02*
*Автор: STAN*