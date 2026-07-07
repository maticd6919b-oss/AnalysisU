# План добавления ключевых L1 метрик трекинга

Дата: 2026-04-15

## 1. Проблема

В текущей системе **отсутствуют ключевые метрики L1** из идеальной модели (new_var_analize/L1.md):

| Метрика | Формула | Статус |
|---|---|---|
| `error_yaw_raw` | `tracker_offset_x * fov_h / 2` | Отсутствует |
| `error_pitch_raw` | `tracker_offset_y * fov_v / 2` | Отсутствует |
| `error_raw_combined` | `sqrt(error_yaw + error_pitch)` | Отсутствует |
| `loss_rate` | `N_lost / N_total * 100%` | Отсутствует |
| `stability_index` | `1 - sigma_raw / (mean_raw + 1)` | Отсутствует |

**Текущие L1 метрики в конфиге:**
- `l1_imu_stability_roll/pitch/yaw` — стабильность IMU (std углов)
- Это **не то же самое**, что ошибка трекинга

## 2. Решение

### 2.1 Добавить FOV-константы

`fov_h` и `fov_v` — горизонтальное и вертикальное поле зрения камеры в градусах.

**Варианты:**
1. **Константы в конфиге** — `config/metric_config_klinlog.yaml` -> секция `constants`
2. **Поля в данных** — preprocessing добавляет `fov_h`/`fov_v` как константные столбцы
3. **Параметры метрик** — передавать как параметры в формулы

**Рекомендация:** Вариант 1 + 2. Константы в конфиге + preprocessing добавляет в DataFrame.

**Дефолтные значения** (до уточнения):
- `fov_h = 50.0` (градусы)
- `fov_v = 40.0` (градусы)

### 2.2 Добавить метрики в YAML-конфиг

```yaml
# В config/metric_config_klinlog.yaml, секция metrics:

l1_error_yaw_raw:
  level: 1
  description: Сырая ошибка наведения по рысканью (из офсета цели)
  calculation: mean(abs(tracker_offset_x * fov_h / 2))
  required_fields: [tracker_offset_x, fov_h]
  units: градусы
  thresholds:
    good: 1.0
    warning: 2.0
    critical: 3.0
  provenance_type: derived
  source_fields: [tracker_offset_x, fov_h]
  enabled: true

l1_error_pitch_raw:
  level: 1
  description: Сырая ошибка наведения по тангажу (из офсета цели)
  calculation: mean(abs(tracker_offset_y * fov_v / 2))
  required_fields: [tracker_offset_y, fov_v]
  units: градусы
  thresholds:
    good: 1.0
    warning: 2.0
    critical: 3.0
  provenance_type: derived
  source_fields: [tracker_offset_y, fov_v]
  enabled: true

l1_error_raw_combined:
  level: 1
  description: Комбинированная сырая ошибка наведения
  calculation: mean(sqrt((tracker_offset_x * fov_h / 2)**2 + (tracker_offset_y * fov_v / 2)**2))
  required_fields: [tracker_offset_x, tracker_offset_y, fov_h, fov_v]
  units: градусы
  thresholds:
    good: 1.5
    warning: 2.5
    critical: 4.0
  provenance_type: derived
  source_fields: [tracker_offset_x, tracker_offset_y, fov_h, fov_v]
  enabled: true

l1_loss_rate:
  level: 1
  description: Частота потерь цели (процент времени без трекинга)
  calculation: mean(1 - tracker_state) * 100
  required_fields: [tracker_state]
  units: процент
  thresholds:
    good: 2.0
    warning: 5.0
    critical: 10.0
  provenance_type: native
  source_fields: [tracker_state]
  enabled: true

l1_stability_index:
  level: 1
  description: Индекс стабильности трекинга (1 = идеально, 0 = нестабильно)
  calculation: 1 - std(error_raw_combined) / (mean(abs(error_raw_combined)) + 1)
  required_fields: [tracker_offset_x, tracker_offset_y, fov_h, fov_v]
  units: безразмерный
  thresholds:
    good: 0.8
    warning: 0.7
    critical: 0.5
  provenance_type: derived
  source_fields: [tracker_offset_x, tracker_offset_y, fov_h, fov_v]
  enabled: true
```

### 2.3 Добавить функции расчёта в адаптивный анализатор

В `AdaptiveLevel1Analyzer._calculate_metric()`:

```python
# FOV-константы (дефолтные, можно переопределить в данных)
DEFAULT_FOV_H = 50.0
DEFAULT_FOV_V = 40.0

def _get_fov(self, data: pd.DataFrame, axis: str) -> float:
    """Получает FOV для оси из данных или дефолт."""
    if axis == 'h':
        return float(data['fov_h'].iloc[0]) if 'fov_h' in data.columns else DEFAULT_FOV_H
    else:
        return float(data['fov_v'].iloc[0]) if 'fov_v' in data.columns else DEFAULT_FOV_V

def _calculate_metric(self, metric_name, calculation, required_fields, data):
    # ... существующий код ...
    
    elif metric_name == 'l1_error_yaw_raw':
        if 'tracker_offset_x' in data.columns:
            fov_h = self._get_fov(data, 'h')
            error = np.abs(data['tracker_offset_x'] * fov_h / 2)
            return float(error.mean())
        return np.nan
    
    elif metric_name == 'l1_error_pitch_raw':
        if 'tracker_offset_y' in data.columns:
            fov_v = self._get_fov(data, 'v')
            error = np.abs(data['tracker_offset_y'] * fov_v / 2)
            return float(error.mean())
        return np.nan
    
    elif metric_name == 'l1_error_raw_combined':
        if 'tracker_offset_x' in data.columns and 'tracker_offset_y' in data.columns:
            fov_h = self._get_fov(data, 'h')
            fov_v = self._get_fov(data, 'v')
            error_yaw = data['tracker_offset_x'] * fov_h / 2
            error_pitch = data['tracker_offset_y'] * fov_v / 2
            error_combined = np.sqrt(error_yaw**2 + error_pitch**2)
            return float(error_combined.mean())
        return np.nan
    
    elif metric_name == 'l1_loss_rate':
        if 'tracker_state' in data.columns:
            tracker_state = data['tracker_state'].fillna(0)
            loss_rate = (1 - tracker_state) * 100
            return float(loss_rate.mean())
        return np.nan
    
    elif metric_name == 'l1_stability_index':
        if 'tracker_offset_x' in data.columns and 'tracker_offset_y' in data.columns:
            fov_h = self._get_fov(data, 'h')
            fov_v = self._get_fov(data, 'v')
            error_yaw = data['tracker_offset_x'] * fov_h / 2
            error_pitch = data['tracker_offset_y'] * fov_v / 2
            error_raw = np.sqrt(error_yaw**2 + error_pitch**2)
            std_raw = error_raw.std()
            mean_raw = error_raw.mean()
            if mean_raw + 1 > 0:
                return float(1 - std_raw / (mean_raw + 1))
        return np.nan
```

### 2.4 Добавить FOV-константы в preprocessing

В `_preprocess_data()` интегратора или в отдельном шаге:

```python
def _add_fov_constants(self, data: pd.DataFrame) -> pd.DataFrame:
    """Добавляет FOV-константы в DataFrame."""
    df = data.copy()
    if 'fov_h' not in df.columns:
        df['fov_h'] = DEFAULT_FOV_H
    if 'fov_v' not in df.columns:
        df['fov_v'] = DEFAULT_FOV_V
    return df
```

### 2.5 Обновить level_configuration

```yaml
level_configuration:
  level1:
    name: Точность трекинга
    description: Анализ точности трекинга и качества расчёта ошибки
    metrics:
    - l1_imu_stability_roll
    - l1_imu_stability_pitch
    - l1_imu_stability_yaw
    - l1_error_yaw_raw        # новая
    - l1_error_pitch_raw      # новая
    - l1_error_raw_combined   # новая
    - l1_loss_rate            # новая
    - l1_stability_index      # новая
    weight: 0.20
```

## 3. Пошаговый план

### Шаг 1. Добавить FOV-константы в preprocessing

**Файл:** `gimbal_analyze/analysis/integrator.py` или новый `fov_constants.py`

**Оценка:** 0.5 дня

### Шаг 2. Добавить метрики в YAML-конфиг

**Файл:** `config/metric_config_klinlog.yaml`

**Оценка:** 0.5 дня

### Шаг 3. Добавить функции расчёта в адаптивный анализатор

**Файл:** `gimbal_analyze/analysis/adaptive_analyzer.py`

**Оценка:** 1 день

### Шаг 4. Добавить тесты

**Файл:** `tests/test_l1_tracking_metrics.py`

**Оценка:** 1 день

### Шаг 5. Валидация на реальном логе

**Оценка:** 0.5 дня

**Итого:** 3.5 дня

## 4. PASS-критерии (из new_var_analize/L1.md)

| Метрика | Норма |
|---|---|
| `error_yaw_raw` (средняя) | < 2 |
| `error_pitch_raw` (средняя) | < 2 |
| `error_raw_combined` (средняя) | < 2.5 |
| `error_raw_combined` (СКО) | < 2 |
| `loss_rate` | < 5% |
| `stability_index` | > 0.7 |

## 5. Связанные документы

- [`new_var_analize/L1.md`](../new_var_analize/L1.md) — идеальная модель L1
- [`config/metric_config_klinlog.yaml`](../config/metric_config_klinlog.yaml) — конфиг метрик
- [`gimbal_analyze/analysis/adaptive_analyzer.py`](../gimbal_analyze/analysis/adaptive_analyzer.py) — адаптивные анализаторы
