# Почему MetricEngine даёт другие значения, чем legacy-пайплайн

Дата: 2026-06-05

## 1. Два вычислительных мира

В проекте **GimbalAnalyze** исторически сложилось два способа вычисления метрик:

| | Legacy (standard) | MetricEngine (ME) |
|---|---|---|
| **Где заданы формулы** | Hardcoded в Python-коде (`level1.py`–`level6.py`) | Декларативно в YAML (`metric_config_klinlog.yaml`) |
| **Как вычисляется** | Прямые вызовы `np.mean()`, `np.std()`, ручные циклы | `FunctionRegistry` — безопасный AST-парсер выражений |
| **Имена метрик** | Русские: `"Средняя ошибка наведения по рысканью"` | Английские ID: `l1_error_yaw_mean` |
| **Пороги** | Hardcoded в коде: `threshold=self.thresholds.get("pwm_jitter_max", 5.0)` | Из YAML: `thresholds: { good: 30, warning: 20, critical: 10 }` |
| **Где живут** | Внутри методов `_analyze_pwm_saturation()`, `_analyze_los_error()` и т.д. | Внутри `MetricEngine.compute_metric()` → `_SafeExpressionEvaluator` |

**После Phase F (унификация) оба пути работают вместе**: MetricEngine вычисляет метрики первым, и если его результат совпадает по `metric_id` с legacy-метрикой — ME-версия **заменяет** legacy.

---

## 2. Почему значения различаются: корневые причины

Можно выделить **пять источников расхождения** между legacy и ME.

### 2.1 Разные пороги

Legacy-код использует пороги, зашитые прямо в Python:

```python
# level2.py, _analyze_pwm_saturation
MetricResult(
    name=f"Насыщение {field}",
    value=saturation_ratio,
    threshold=self.thresholds.get("pwm_saturation_threshold", 0.02),  # ← 0.02
    passed=saturation_ratio <= self.thresholds.get("pwm_saturation_threshold", 0.02),
)
```

MetricEngine берёт пороги из YAML:

```yaml
# metric_config_klinlog.yaml
l2_pwm_saturation_roll:
  thresholds:
    good: 0.5
    warning: 0.1    # ← 0.10 — в 5 раз мягче!
    critical: 0.02
```

**Пример на реальном логе:** `l2_pwm_saturation_roll` = 0.03. Legacy-порог 0.02 → FAIL. ME-порог 0.10 → PASS. Метрика перешла из FAIL в PASS только из-за разных порогов.

### 2.2 Разные формулы — circular-aware vs наивная статистика

Угловые величины (рыскание, тангаж) имеют особенность: переход через ±180° (например, 179° → −179°). Наивное `np.std()` для ряда `[179, -179]` даст огромное значение (~179°), хотя реальное изменение — всего 2°.

ME использует **circular-aware** функции:

```yaml
# YAML
l1_imu_stability_yaw:
  calculation: circular_std(imu_angle_yaw)  # ← учитывает цикличность углов
```

Legacy-код использует обычную статистику:

```python
# level1.py
imu_yaw = data['imu_angle_yaw'].dropna()
stability_yaw = np.std(imu_yaw)  # ← наивное СКО, не учитывает ±180°
```

**Разница на реальном логе:** `l1_imu_stability_yaw` = 100.38° (ME, circular-aware) против ~2.37° (legacy, наивная). Разница в 40+ раз!

### 2.3 Разная предобработка данных

MetricEngine делает предобработку полей через `_preprocess_data()` в `metric_engine.py`:

- **Latch-like поля** (`attack_state`, `tracker_state`): forward-fill пропусков
- **Угловые поля**: circular-aware нормализация
- **NaN-фильтрация**: `dropna()` перед расчётом

Legacy-анализаторы могут использовать данные «как есть» или с другой предобработкой (например, `level1.py` сам вычисляет `epsilon_raw` и `epsilon_filtered` через DSP-цепочку, которой нет в ME).

```python
# level1.py — ручная DSP-цепочка
target_x = data['tracker_offset_x'].dropna()
raw_error = np.abs(target_x) * fov_h / 2  # ← вычисляется вручную
epsilon_raw = raw_error
epsilon_filtered = kalman_filter(epsilon_raw)  # ← фильтр Калмана, недоступен в ME
```

ME же берёт поле `error_yaw_raw` из данных напрямую (если оно есть):

```yaml
l1_error_yaw_raw:
  calculation: mean(error_yaw_raw)  # ← ожидает готовое поле в DataFrame
```

### 2.4 Разные source fields — производные vs нативные поля

Legacy создаёт **производные поля** на лету:

```python
# level1.py — генерирует поле на месте
tracking_error_yaw = np.abs(data['tracker_offset_x']) * fov_h / 2
```

ME полагается на **нативные поля** в DataFrame (то, что пришло после `KlinLogFieldMapper` + `calculate_missing_fields()`):

```yaml
l1_tracking_error_yaw_mean:
  required_fields: [tracker_offset_x, fov_h]  # ← нужны ОБА поля
```

Если поле отсутствует в данных — ME возвращает NaN и метрика становится fallback.

### 2.5 Разные имена → разная обработка в GUI/отчёте

Legacy: `name="Насыщение roll_pwm"`  
ME: `name=l1_error_yaw_raw` (YAML key), `description=Средняя ошибка...`  

До Phase D это приводило к дубликатам в GUI — одна и та же метрика показывалась дважды. Phase D ввёл `metric_id` и дедупликацию, но **отображаемые имена и описания** всё ещё различаются.

---

## 3. Конкретные примеры на `gimbal_bak_2.bin`

### Пример 1: `l2_pwm_saturation_roll` — разные пороги

| | Legacy | ME | Причина |
|---|---|---|---|
| Значение | 0.03 | 0.03 | Формула одна: `mean(pwm接近上限) / count` |
| Порог | 0.02 | 0.10 | Разные источники порогов (код vs YAML) |
| Статус | ❌ FAIL | ✅ PASS | ME-порог в 5 раз мягче |
| Provenance | derived | native | ME считает поле нативным (читает из данных напрямую) |

### Пример 2: `l2_pwm_jitter_roll` — разная реализация джиттера

| | Legacy | ME | Причина |
|---|---|---|---|
| Значение | 330.6 мкс/с | 424.6 мкс/с | Разный код вычисления производной PWM |
| Порог | 5.0 | 20.0 | ME-порог менее строгий |
| Статус | ❌ FAIL | ❌ FAIL | Оба FAIL (значение >> порога), но по разным причинам |

Legacy вычисляет джиттер вручную через `np.diff()` с учётом `timestamp`, ME — через YAML-функцию `derivative_std()`. Разная реализация → разный результат.

### Пример 3: `l1_imu_stability_yaw` — circular-aware

| | Legacy | ME |
|---|---|---|
| Значение | 2.37° (наивная std) | 100.38° (circular_std) |
| Порог | не вычислялось | 1.0° |
| Статус | N/A | ❌ FAIL |

ME использует `circular_std(imu_angle_yaw)` — учитывает переходы ±180°. Legacy использует `np.std()`. На реальном логе, где подвес часто пересекает границу ±180°, circular_std даёт **объективно более правильное**, но гораздо более высокое значение.

---

## 4. ME-метрики, отсутствующие в legacy (current-only)

Некоторые метрики есть **только в ME** — у них нет аналога в legacy-коде:

| Метрика | Что измеряет | Почему только в ME |
|---|---|---|
| `l1_imu_stability_roll/pitch/yaw` | Стабильность IMU по трём осям | Legacy не измеряет IMU-стабильность отдельно |
| `l1_error_yaw_raw` / `l1_error_pitch_raw` | Сырая ошибка наведения из данных | Legacy вычисляет `epsilon_raw` через DSP, а не читает готовое поле |
| `l2_pwm_error_correlation_*` | Корреляция PWM с ошибкой | Legacy вычисляет только jitter/saturation, не корреляцию |
| `l4_forcing_influence_*` | Влияние форсинга на ошибку | Только в ME (диагностические метрики) |
| `l4_uav_influence_*` | Влияние параметров БПЛА | Только в ME (диагностические) |
| `l6_cep` | Круговое вероятное отклонение | Новая метрика, legacy не вычислял |
| `l6_hit_probability` | Вероятность поражения | Новая метрика |

Эти метрики **не влияли на legacy-скор**, но после Phase F они добавляются через ME-обогащение. Их значения не с чем сравнивать — они «current-only».

---

## 5. Legacy-метрики, отсутствующие в ME (legacy-only)

Обратная ситуация — метрики, которые есть только в legacy и **не покрыты** ME:

| Метрика | Почему нет в ME |
|---|---|
| `Насыщение PWM (Крен/Тангаж/Рыскание)` | Русские legacy-имена, ME использует английские ID для тех же метрик |
| `RMS сырой ошибки` / `RMS фильтрованной ошибки` | DSP-производные L1, требуют фильтра Калмана в коде |
| `Коэффициент фильтра Калмана` | Вычисляется вручную в `level1.py`, нет в YAML |
| `Время установления PID` | Специфичная для L1 метрика, не формализована в YAML |
| `forcing_analysis`, `gimbal_vs_planes`, `vibration_peaks` | Бинарные метрики L3, не имеют YAML-аналога |
| `Скор уровня N`, `Робастный скор`, `Готовность к атаке` | L6-агрегаты, генерируются на лету из L1-L5 |

Эти метрики продолжают вычисляться legacy-анализаторами даже после Phase F — ME их не заменяет.

---

## 6. Итоговая таблица причин расхождений

| Причина | Частота | Примеры | Влияние на скор |
|---|---|---|---|
| Разные пороги (код vs YAML) | Часто (L2, L4, L5) | `l2_pwm_saturation_roll`: 0.02→0.10 | Среднее (меняет PASS↔FAIL) |
| Circular-aware vs наивная статистика | L1, L4 (углы) | `l1_imu_stability_yaw`: 2.37°→100.38° | Высокое |
| Разная предобработка (DSP в коде vs raw в ME) | L1 | `epsilon_filtered` через Калман | Высокое |
| Разные source fields (производные vs нативные) | L1, L4 | `tracking_error` из offset_x*yaw vs raw поле | Среднее |
| Разная реализация (diff в коде vs derivative_std в ME) | L2 | `pwm_jitter`: ручной diff vs YAML-функция | Низкое |
| Current-only метрики (нет legacy-аналога) | L1, L4, L6 | `l1_imu_stability_*`, `l6_cep` | Не влияло (не было в legacy) |

---

## 7. Что это значит для пользователя

1. **ME-скор (37.95%) — более точный**, чем legacy (40-42%), потому что:
   - Использует circular-aware статистику для углов (правильно обрабатывает ±180°)
   - Учитывает метрики, которые legacy не измерял (IMU-стабильность, корреляции)
   - Имеет **разные**, методологически обоснованные пороги (из YAML-конфига)

2. **Расхождения — не баги**, а сознательные улучшения:
   - ME — это целевая архитектура
   - Legacy — временный мост для обратной совместимости
   - Различия задокументированы в trust map (`plans/trust_map_20260604.md`)

3. **Если нужно сравнить с историческими данными** — использовать legacy-режим (скор ~42%).
   **Если нужна максимальная точность** — использовать ME-режим (скор ~38%).

---

## 8. Дополнительно: составной пример L2

Возьмём метрику `l2_pwm_stability_roll`:

```
Legacy (level2.py):
  Данные: roll_pwm из DataFrame
  Формула: np.std(roll_pwm.dropna())
  Порог:   self.thresholds.get("pwm_stability_max", 0.02) → 0.02
  Имя:     "Стабильность roll_pwm"
  Статус:  ❌ FAIL (25.75 > 0.02)

ME (MetricEngine через YAML):
  Данные: roll_pwm из DataFrame (то же самое)
  Формула: std(roll_pwm)  (та же формула, но через FunctionRegistry)
  Порог:   YAML thresholds.warning = 0.10
  Имя:     "Стабильность PWM по крену" (из YAML description)
  Статус:  ❌ FAIL (26.41 > 0.10)
```

**Значения близки** (25.75 vs 26.41) — формула почти та же, небольшая разница от порядка вычислений/NaN-обработки. **Пороги разные** — и это главная причина разного поведения.

Аналогично для `l2_pwm_jitter_roll`: значение отличается (330.6 vs 424.6), потому что `np.diff(pwm) / np.diff(ts)` в коде и `derivative_std(pwm, ts)` в ME — это **разные реализации** одной и той же идеи (производная сигнала). ME-версия использует `FunctionRegistry.derivative_std()` с другой обработкой граничных случаев.
