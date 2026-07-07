# Gap-анализ метрик: идеальная модель (new_var_analize) vs текущая реализация

Дата: 2026-04-15 — обновлено 2026-04-15 (post-review)

**Статус на сегодня:**
- ✅ Parser-level normalization для `attack_state` — реализовано
- ✅ `AttackSegmenter` — реализован, сегментирует лог на эпизоды
- ✅ Per-episode анализ — реализован в интеграторе
- ✅ Attack/Tracking split — в работе (tracking должен исключать attack-интервалы)
- ⚠️ Tracking NaN на yaw-метриках (`l1_imu_stability_yaw`, `l4_control_smoothness_yaw`) — локализованы и частично закрыты, требуется финальная валидация на реальном потоке
- ⚠️ Post-analysis GUI — базовый блок эпизодов есть, нужен полноценный view
- ❌ L1 перестроен на реальные поля KlinLog — **не сделано, критический gap**
- ❌ L6 как агрегатор L1-L5 — **не сделано**
- ❌ MetricEngine — **не сделано**

Связанные документы:
- [`new_var_analize/L1.md`](../new_var_analize/L1.md) — L6.md — идеальная модель метрик
- [`plans/triple_task_research_20260413.md`](triple_task_research_20260413.md) — предыдущее исследование
- [`plans/clean_architecture_and_refactor_plan_20260413.md`](clean_architecture_and_refactor_plan_20260413.md) — архитектурный план
- [`config/metric_config_klinlog.yaml`](../config/metric_config_klinlog.yaml) — текущий конфиг

---

## 1. Главная цель системы

**Метрики должны рассчитывать качество БПЛА по готовности атаки на цель и вероятности поражения.**

Это означает, что каждый уровень L1-L6 должен работать как ступень пирамиды, где:
- L1-L4 — качество трекинга и управления (техническая база)
- L5 — адаптивность к условиям (ветер, высота, скорость)
- L6 — интегральная оценка: готовность к атаке + вероятность поражения

---

## 2. Сравнение по уровням: new_var_analize vs реализация

### 2.1 Уровень L1: Точность трекинга

| Аспект | Идеальная модель (new_var_analize) | Текущая реализация (`level1.py`) | Gap |
|---|---|---|---|
| **Входные данные** | `tracker_offset_x`, `tracker_offset_y`, `tracker_state`, `fov_h`, `fov_v`, `TARGET_ANGLE_*`, `FRAME_IMU_ANGLE_*`, `ACTUAL_ANGLE_*` | `epsilon_raw`, `epsilon_filtered`, `epsilon_dot`, `yawspeed`, `delta_yaw_speed` + частично `target_angle_*`, `pwm_*` | **КРИТИЧЕСКИЙ**: L1 требует поля, которых нет в KlinLog нативно (`epsilon_raw`, `epsilon_filtered`, `epsilon_dot`). Частично компенсировано `_analyze_tracking_error()`, но это не основа анализа. |
| **Производные** | `error_yaw_raw = tracker_offset_x * fov_h / 2`, `error_pitch_raw = tracker_offset_y * fov_v / 2`, `loss_rate`, `stability_index`, `bbox_jitter` | RMS/СКО `epsilon_raw`, корреляция Калмана, эффективность форсинга, PID settling time | **КРИТИЧЕСКИЙ**: Формула расчёта ошибки через FOV не реализована. `loss_rate` и `stability_index` отсутствуют. |
| **Метрики** | Средняя ошибка yaw/pitch (< 2°), полная ошибка (< 2.5°), СКО (< 2°), loss_rate (< 5%), stability_index (> 0.7) | RMS сырой ошибки, СКО, размах, коэффициент снижения, корреляция Калмана, эффективность форсинга, PID settling/overshoot/steady-state, PWM saturation, loop delay, resonance | **БОЛЬШОЙ**: Метрики L1 в реализации — это смесь старой модели (epsilon-based) и добавленных "поверх" PWM/резонанс метрик. Нет прямой привязки к `tracker_offset_*` как основе. |
| **Диагностика** | Чёткая таблица: симптом → причина → решение | Отчёт группирует по категориям, но без чёткой диагностики | СРЕДНИЙ |
| **PASS-критерий** | `error_raw < 2.5°`, `σ < 2°`, `loss_rate < 5%`, `stability_index > 0.7` | Зависит от конфигурации порогов, нет единого PASS-критерия | СРЕДНИЙ |

**Вывод по L1:** Текущий L1 — это **гибрид старой и новой модели**. Он работает с полями, которых нет в логе, и не использует ключевые поля (`tracker_offset_x/y`, `fov_h/v`). Для production v1 это главная проблема.

---

### 2.2 Уровень L2: Фильтрация и подавление шума

| Аспект | Идеальная модель (new_var_analize) | Текущая реализация (`level2.py`) | Gap |
|---|---|---|---|
| **Входные данные** | `error_yaw_filtered`, `error_pitch_filtered`, `yawspeed`, `pitchspeed`, `distance_filtered` | `roll_pwm`, `pitch_pwm`, `yaw_pwm`, `gas_pwm` + RC команды | **КРИТИЧЕСКИЙ**: Идеальная модель — это анализ качества фильтрации (SNR, lag, prediction error, smoothness). Текущая реализация — это **PWM-анализ** (насыщение, джиттер, стабильность, динамика). Это разные метрики. |
| **Метрики** | SNR (> 15 дБ), T_lag (< 30 мс), ε_pred (< 1°), Smoothness (< 0.5°/цикл) | Насыщение PWM, джиттер PWM, стабильность управления, динамика PWM (корреляция с ошибкой) | **КРИТИЧЕСКИЙ**: L2 в реализации — это PWM-анализ, а не анализ фильтрации. PWM-метрики полезны, но они не заменяют SNR/lag/prediction. |
| **PASS-критерий** | SNR > 15 дБ, T_lag < 30 мс, ε_pred < 1°, Smoothness < 0.5°/цикл | Зависит от порогов PWM saturation/jitter | БОЛЬШОЙ |

**Вывод по L2:** Текущий L2 — это **полезный, но другой анализ**. PWM-метрики важны для оценки качества управления, но они не заменяют анализ фильтрации из идеальной модели. Нужно либо переименовать L2 в "PWM и управление", либо добавить метрики фильтрации.

---

### 2.3 Уровень L3: ПИД-регулирование

| Аспект | Идеальная модель (new_var_analize) | Текущая реализация (`level3.py`) | Gap |
|---|---|---|---|
| **Входные данные** | `pid_input_yaw = target_angle_yaw`, `pid_output_yaw = yaw_output_angle`, `pwm_commands` | `tracking_detected`, `tracker_offset_x/y`, `motor_power_*`, `roll_pwm`, `gyro_*`, `stretcher_output`, `integral_output`, `sum_output`, `prop_output`, `diff_output` | **СРЕДНИЙ**: Идеальная модель — классический PID-анализ (settling time, overshoot, steady-state error, phase margin). Текущая реализация — это **граничные режимы** (max LOS-rate, gimbal vs planes, vibration peaks, forcing analysis). |
| **Метрики** | t_settle (< 1.5 s), OS (< 20%), ε_inf (< 0.5°), PM (> 45°) | max_los_rate, gimbal_vs_planes (насыщение), vibration_peaks, forcing_analysis | **БОЛЬШОЙ**: L3 в реализации — это анализ граничных режимов и форсинга, а не PID-регулирования. PID-метрики частично есть в L1 (`_analyze_pid_performance`). |
| **PASS-критерий** | t_settle < 1.5 s, OS < 20%, ε_inf < 0.5°, PM > 45° | max_los_rate <= 10, отсутствие конфликтов насыщения, отсутствие вибраций, отсутствие форсинга | БОЛЬШОЙ |

**Вывод по L3:** L3 в реализации — это **boundary modes** (граничные режимы), а не PID. Это концептуально другой уровень. PID-метрики размазаны по L1. Форсинг-анализ в L3 полезен, но логика "отсутствие форсинга = PASS" противоречит идее L4, где форсинг — это норма.

---

### 2.4 Уровень L4: Форсинг

| Аспект | Идеальная модель (new_var_analize) | Текущая реализация (`level4.py`) | Gap |
|---|---|---|---|
| **Входные данные** | `forcing_sum`, `forcing_prop`, `forcing_diff`, `forcing_total`, `forcing_ratio` | `target_angle_yaw/pitch`, `tracker_offset_x/y`, `tracking_detected`, `tracking_correlation_score`, `stretcher_output`, `integral_output`, `sum_output`, `prop_output`, `diff_output` | **СРЕДНИЙ**: Идеальная модель — это ratio-metrics по форсингу (RR_SUM, RR_PROP, RR_DIFF, B_total, η_forcing). Текущая реализация — это **терминальное наведение** (LOS error, LOS rate, correlation, tracking stability, geometry, forcing influence, UAV influence). |
| **Метрики** | RR_SUM (> 2.0), RR_PROP (> 1.5), B_total (0.4-0.8), η_forcing (> 0.5) | RMS ошибки LOS, скорость LOS, корреляция, стабильность трекинга, геометрия, влияние форсинга, влияние БПЛА | **БОЛЬШОЙ**: L4 в реализации — это терминальное наведение, а не анализ форсинга. Форсинг-метрики есть (`_analyze_forcing_influence`), но они оценивают влияние форсинга на ошибку, а не ratio-metrics. |
| **PASS-критерий** | RR_SUM > 2.0, RR_PROP > 1.5, B_total в 0.4-0.8, η_forcing > 0.5 | Зависит от порогов LOS error/rate/correlation | БОЛЬШОЙ |

**Вывод по L4:** L4 в реализации — это **терминальное наведение**, а не форсинг. Метрики форсинга есть, но они вторичны. Идеальная модель L4 — это чистый анализ форсинга через ratio-metrics.

---

### 2.5 Уровень L5: Адаптивное управление

| Аспект | Идеальная модель (new_var_analize) | Текущая реализация (`level5.py`) | Gap |
|---|---|---|---|
| **Входные данные** | `adaptive_coeff_kp`, `adaptive_coeff_ki`, `adaptive_coeff_kd`, `external_conditions`, `adaptation_speed` | `ballistic_correction_applied`, `wind_compensation`, `temperature_compensation`, `altitude_compensation`, `lead_angle`, `correction_accuracy` + UAV fields | **КРИТИЧЕСКИЙ**: Идеальная модель — это анализ адаптации PID-коэффициентов к внешним условиям (ΔK_i, ρ_Ki,R, ρ_Ki,V, S_Ki, η_adapt). Текущая реализация — это **баллистическая коррекция** (компенсация ветра, температуры, высоты, угол упреждения). |
| **Метрики** | ΔK_i (0.5-3.0), ρ_Ki,R (> 0.7), ρ_Ki,V (> 0.7), S_Ki (< 0.1/цикл), η_adapt (> 0.2) | Доля коррекции, компенсация ветра/температуры/высоты, угол упреждения, точность коррекции, стабильность, влияние БПЛА | **КРИТИЧЕСКИЙ**: L5 в реализации — это баллистическая коррекция, а не адаптивное управление. Поля `adaptive_coeff_kp/ki/kd` есть в логе, но не используются для анализа адаптации. |
| **PASS-критерий** | ΔK_i > 0.3, ρ_Ki,R < -0.5, ρ_Ki,V < -0.3, S_Ki < 0.1, η_adapt > 0.2 | correction_accuracy > 85%, wind/temp/alt compensation в пределах | КРИТИЧЕСКИЙ |

**Вывод по L5:** L5 в реализации — это **баллистическая коррекция**, а не адаптивное управление. Это разные концепции. Адаптация коэффициентов — это про то, как PID-параметры меняются в зависимости от условий. Баллистическая коррекция — это про компенсацию внешних факторов.

---

### 2.6 Уровень L6: Интегральная оценка

| Аспект | Идеальная модель (new_var_analize) | Текущая реализация (`level6.py`) | Gap |
|---|---|---|---|
| **Входные данные** | Метрики L1-L5 + `ground_distance_target`, `target_angle_yaw/pitch` | `target_angle_yaw/pitch`, `los_rate`, `tracking_detected`, `tracking_correlation_score`, `tracker_offset_x/y`, UAV fields | **СРЕДНИЙ**: Идеальная модель — это свёртка метрик L1-L5 в CEP, P_hit, Score. Текущая реализация — это самостоятельный анализ (miss distance, intercept probability, tracking stability, UAV influence, target geometry). |
| **Метрики** | CEP (< 3 м), P_hit (> 0.8), Score (w1·f_CEP + w2·f_Phit + w3·f_ε) | Прогнозируемый промах, вероятность поражения, стабильность трекинга, готовность к атаке, влияние БПЛА, геометрия цели | **СРЕДНИЙ**: L6 в реализации — это хороший анализ, но он **не использует результаты L1-L5** как входные данные. Идеальная модель — это чистый агрегатор. |
| **Диагностика** | CEP > 5 м → проблема L1, CEP 3-5 м → проблема L2, и т.д. | Рекомендации по непройденным метрикам | СРЕДНИЙ |
| **PASS-критерий** | CEP < 3 м, P_hit > 0.8, Score > 0.6 | Зависит от порогов miss_distance, intercept_probability | СРЕДНИЙ |

**Вывод по L6:** L6 в реализации — это **самостоятельный анализ**, а не агрегатор L1-L5. Это полезно, но противоречит идее L6 как интегральной оценки.

---

## 2.7 Анализ адаптивных анализаторов: связи и проблемы

### 2.7.1 Архитектура адаптивных анализаторов

[`adaptive_analyzer.py`](../gimbal_analyze/analysis/adaptive_analyzer.py) содержит **две параллельные реализации** для каждого уровня:

```
AdaptiveAnalyzer (базовый класс)
├── AdaptiveLevel1Analyzer → читает YAML → _calculate_metric() → _evaluate_calculation()
├── AdaptiveLevel2Analyzer → читает YAML → _calculate_metric() → _evaluate_calculation()
├── AdaptiveLevel3Analyzer → читает YAML → _calculate_metric() → _evaluate_calculation()
├── AdaptiveLevel4Analyzer → читает YAML → _calculate_metric() → _evaluate_calculation()
├── AdaptiveLevel5Analyzer → читает YAML → _calculate_metric() → _evaluate_calculation()
└── AdaptiveLevel6Analyzer → читает YAML → _calculate_metric() → _evaluate_calculation()
```

### 2.7.2 Ключевые связи

| Компонент | Связь | Проблема |
|---|---|---|
| `AdaptiveAnalyzer._filter_by_paradigm()` | Фильтрует по `attack_state > 0` или `tracking_status > 0` | **Не сегментирует на эпизоды** — смешивает все атаки в один кусок |
| `AdaptiveAnalyzer._evaluate_calculation()` | Вычисляет формулы из YAML через `eval()` | **Безопасность**: `eval()` с пользовательским вводом; **Нет валидации** выражений |
| `AdaptiveAnalyzer.create_metric_result()` | Берёт пороги из `metric_config_klinlog.yaml` | **Нет provenance** — не отличает native от derived |
| `AdaptiveLevel1Analyzer._calculate_metric()` | Хардкод для `l1_tracking_error`, `l1_gimbal_angles` | **Дублирование** логики с `level1.py` — два разных пути расчёта |
| `AdaptiveLevel2Analyzer._calculate_metric()` | Хардкод для `l2_control_error`, `l2_tracking_error_*` | **Частичная circular-aware** — `_circular_residual_series` есть, но не везде |
| `AdaptiveLevel5Analyzer._calculate_metric()` | `l5_attack_percentage`, `l5_attack_transitions` | **Не сегментирует** — считает по всему логу, а не по эпизодам |
| `AdaptiveLevel6Analyzer._calculate_metric()` | `l6_integrated_stability` = среднее std(uav_roll/pitch/yaw) | **Не агрегирует L1-L5** — самостоятельный анализ, как и `level6.py` |

### 2.7.3 Проблемы `_evaluate_calculation()` (строки 347-478)

1. **`eval()` с `{"__builtins__": {}}`** — это лучше, чем голый `eval()`, но всё ещё уязвимо. Нет whitelist допустимых операций.
2. **Дублирующиеся столбцы** — есть обработка (строки 369-377), но это симптом более глубокой проблемы: данные приходят с дубликатами.
3. **Circular-aware функции** — `_circular_std_func`, `_circular_rmse_func`, `_count_transitions_func`, `_weighted_score_func` — это хорошо, но они **не используются в стандартных анализаторах**.
4. **Нет кэширования** — каждый вызов `_evaluate_calculation()` копирует DataFrame (`data.copy()`), что дорого для больших логов.

### 2.7.4 Проблемы `_filter_by_paradigm()` (строки 43-91)

1. **Не сегментирует на эпизоды** — фильтрует все строки с `attack_state > 0` в один DataFrame. Если в логе 6 атак, они все смешиваются.
2. **Tracking-парадигма** — сначала исключает атаки (`attack_state <= 0`), потом фильтрует по `tracking_status > 0`. Это правильно, но **не работает**, если `attack_state` не forward-filled.
3. **Graceful degradation** — если все значения `attack_state <= 0`, фильтрация не применяется. Это маскирует проблему.

### 2.7.5 Связь с интегратором

В [`integrator.py`](../gimbal_analyze/analysis/integrator.py:460):

```python
if use_adaptive and level_num in self.adaptive_analyzers:
    analyzer = self.adaptive_analyzers[level_num]
    level_result = analyzer.analyze(processed_data)
else:
    level_result = self._analyze_level(level_num, processed_data)
```

**Проблема:** `use_adaptive_analyzers=True` → адаптивные, `False` → стандартные. Результаты **радикально отличаются**, потому что:
- Адаптивные читают YAML и считают по формулам
- Стандартные считают hardcoded метрики
- Нет валидации, что результаты согласованы

## 3. Сводная таблица проблем

| Уровень | Роль в идеальной модели | Роль в реализации | Совместимость | Приоритет исправления |
|---|---|---|---|---|
| **L1** | Точность трекинга (tracker_offset, FOV, loss_rate, stability_index) | Входы САУ (epsilon_raw/filtered, Kalman, PID, PWM, resonance) | **Низкая** — нет ключевых полей и формул | **КРИТИЧЕСКИЙ** |
| **L2** | Фильтрация (SNR, lag, prediction, smoothness) | PWM-анализ (saturation, jitter, stability, dynamics) | **Частичная** — PWM полезен, но не заменяет фильтрацию | **ВЫСОКИЙ** |
| **L3** | PID-регулирование (t_settle, OS, ε_inf, PM) | Boundary modes (max LOS-rate, gimbal vs planes, vibration, forcing) | **Низкая** — разные концепции | **ВЫСОКИЙ** |
| **L4** | Форсинг (RR_SUM, RR_PROP, B_total, η_forcing) | Терминальное наведение (LOS error/rate, correlation, tracking stability) | **Частичная** — forcing influence есть, но не ratio-metrics | **ВЫСОКИЙ** |
| **L5** | Адаптивное управление (ΔK_i, ρ_Ki,R, S_Ki, η_adapt) | Баллистическая коррекция (wind/temp/alt compensation, lead_angle) | **Низкая** — разные концепции | **КРИТИЧЕСКИЙ** |
| **L6** | Интегральная оценка (CEP, P_hit, Score из L1-L5) | Самостоятельный анализ (miss distance, intercept probability, UAV influence) | **Средняя** — хороший анализ, но не агрегатор | **СРЕДНИЙ** |

---

## 4. Ключевые архитектурные проблемы

### 4.1 Дуализм анализаторов

Существуют **две параллельные цепочки**:
- **Стандартные анализаторы** (`level1.py` ... `level6.py`) — hardcoded метрики, не читают конфиг
- **Адаптивные анализаторы** (`adaptive_analyzer.py`) — читают YAML-конфиг, но fallback на `eval()`

Проблема: при `use_adaptive_analyzers=True` и `False` результаты радикально отличаются.

### 4.2 L6 не использует результаты L1-L5

L6 в реализации — это самостоятельный анализ с нуля, а не агрегатор результатов предыдущих уровней. Это нарушает концепцию пирамиды.

### 4.3 Метрики не привязаны к главной цели

Главная цель — **готовность к атаке и вероятность поражения**. Но:
- L1 не считает `loss_rate` и `stability_index` — ключевые для оценки трекинга
- L2 не считает SNR и lag — ключевые для оценки фильтрации
- L3 не считает PID-метрики — они размазаны по L1
- L4 не считает ratio-metrics форсинга
- L5 не анализирует адаптацию коэффициентов
- L6 не агрегирует L1-L5

### 4.4 Нет агрегации по эпизодам атаки

В одном логе может быть 4-6 атак. Текущий анализ смешивает все данные в один кусок, не разделяя на эпизоды.

---

## 5. План действий: два трека

### Трек A: Ближайний продакшен (что можно быстро сделать)

**Цель:** Выпустить продукт с работающими метриками, которые показывают готовность БПЛА к атаке.

**Уже сделано в Треке A:**
- ✅ A.2 (сегментация атак) — `AttackSegmenter` реализован
- ✅ Parser-level normalization — `attack_state` forward-fill реализован

**Осталось сделать:**

#### A.1. Исправить L1 — перестроить вокруг реальных полей KlinLog

**Что сделать:**
1. Заменить основу L1 с `epsilon_raw/filtered` на `tracker_offset_x/y`, `target_angle_yaw/pitch`, `tracker_state`
2. Реализовать формулы из new_var_analize:
   - `error_yaw_raw = tracker_offset_x * fov_h / 2` (если FOV доступен)
   - `error_pitch_raw = tracker_offset_y * fov_v / 2`
   - `loss_rate = N_lost / N_total * 100%`
   - `stability_index = 1 - σ_raw / (mean_raw + 1)`
3. Добавить PASS-критерии: `error_raw < 2.5°`, `σ < 2°`, `loss_rate < 5%`, `stability_index > 0.7`

**Оценка сложности:** Средняя (2-3 дня)
**Риск:** Низкий — поля есть в логе, формулы простые

#### A.3. Упростить L5 до подтверждённых полей

**Что сделать:**
1. Убрать спекулятивные метрики (temperature_compensation, altitude_compensation — если нет нативных полей)
2. Оставить: `attack_state`, `tracker_state`, `uav_airspeed`, `uav_alt`
3. Добавить: корреляцию между `uav_airspeed`/`uav_alt` и ошибкой трекинга

**Оценка сложности:** Низкая (1 день)
**Риск:** Низкий

#### A.4. Сделать L6 агрегатором L1-L5

**Что сделать:**
1. L6 должен брать результаты L1-L5 и сворачивать в единый скор
2. Формула: `Score = w1·f_L1 + w2·f_L2 + w3·f_L3 + w4·f_L4 + w5·f_L5`
3. Бонусы/штрафы за `attack_state`, устойчивость, потери цели
4. Сохранить текущие метрики L6 как дополнительные (miss distance, intercept probability)

**Оценка сложности:** Средняя (2-3 дня)
**Риск:** Средний — нужно аккуратно совместить с текущими метриками

#### A.5. Отчёт: интерпретация метрик

**Что сделать:**
1. Добавить чёткую интерпретацию: что означает каждый скор
2. Диагностика: CEP > 5 м → проблема L1, CEP 3-5 м → проблема L2, и т.д.
3. Рекомендации по улучшению на основе непройденных метрик

**Оценка сложности:** Низкая (1 день)
**Риск:** Низкий

**Итого Трек A (осталось):** 5-7 дней (сегментация уже сделана)

---

### Трек B: Среднесрочная перспектива

**Цель:** Полная реализация идеальной модели из new_var_analize.

#### B.1. Создать MetricEngine + FunctionRegistry

- Единый движок расчёта метрик из YAML-конфига
- Безопасный парсер выражений (без `eval()`)
- FunctionRegistry: `std`, `mean`, `rmse`, `circular_std`, `circular_rmse`, `count_transitions`, `weighted_score`

#### B.2. Реализовать L2 как анализ фильтрации

- SNR: `10·log10(σ²_raw / σ²_filtered)`
- T_lag: кросс-корреляция raw/filtered
- Prediction error: `|ε_predicted - ε_actual|`
- Smoothness: `mean(|ε_{i+1} - ε_i|)`

#### B.3. Реализовать L3 как PID-анализ

- t_settle: время до `|ε| < 0.05·ε_0`
- Overshoot: `(ε_max - ε_inf) / ε_inf`
- Steady-state error: `lim_{t→∞} ε(t)`
- Phase margin: `180° + ∠G(jω_c)`

#### B.4. Реализовать L4 как анализ форсинга

- RR_SUM = u_SUM / u_PID
- RR_PROP = u_PROP / u_PID
- RR_DIFF = u_DIFF / u_PID
- B_total = (u_PROP + u_DIFF) / u_total
- η_forcing = (Δε_without - Δε_with) / Δε_without

#### B.5. Реализовать L5 как адаптивное управление

- ΔK_i = K_i,max - K_i,min
- ρ_Ki,R = corr(K_i, R)
- ρ_Ki,V = corr(K_i, V_air)
- S_Ki = mean(|K_{i,k+1} - K_{i,k}|)
- η_adapt = (ε_fixed - ε_adapt) / ε_fixed

#### B.6. Реализовать L6 как интегральную оценку

- CEP = 0.59·(σ_x + σ_y)
- P_hit = P(Δ_miss < r_kill)
- Score = w1·f_CEP + w2·f_Phit + w3·f_ε

#### B.7. Убрать дуализм анализаторов

- Оставить только MetricEngine + LevelAggregator
- Удалить `level1.py` ... `level6.py` как отдельные классы

**Итого Трек B:** 4-6 недель

---

## 6. Рекомендации по приоритетам

### Что уже сделано:
- ✅ Сегментация атак (`AttackSegmenter`)
- ✅ Parser-level normalization `attack_state`
- ✅ Per-episode анализ в интеграторе

### Что делать сейчас (Трек A — осталось):

1. **Исправить L1** — это фундамент. Без правильного L1 все остальные уровни считают по неверным данным.
2. **Упростить L5** — убрать спекуляции, оставить только подтверждённые поля.
3. **Сделать L6 агрегатором** — чтобы L6 показывал интегральную готовность, а не самостоятельный анализ.
4. **Улучшить отчёт** — чёткая интерпретация и диагностика.
5. **Исправить tracking NaN** — `l1_imu_stability_yaw` и `l4_control_smoothness_yaw` дают NaN.

### Что отложить на потом (Трек B):

- Полный MetricEngine — можно жить с текущими анализаторами, пока они дают правильные результаты
- L2 как анализ фильтрации — текущий PWM-анализ полезен для production
- L3 как PID-анализ — текущий boundary analysis тоже полезен
- L4 как ratio-metrics форсинга — текущий forcing influence достаточно для v1
- L5 как адаптивное управление — текущая баллистическая коррекция достаточно для v1

### Критерий готовности к продакшену:

- L1 считает `error_raw`, `loss_rate`, `stability_index` по реальным полям KlinLog
- ✅ Лог разделён на эпизоды атаки
- L6 агрегирует L1-L5 в единый скор
- Отчёт показывает per-episode + overall summary
- Все метрики имеют provenance (native/derived/fallback)
- ✅ Tracking не содержит attack-интервалов
- `l1_imu_stability_yaw` и `l4_control_smoothness_yaw` не дают NaN

---

## 7. Сводная диаграмма приоритетов

```
Приоритет 1 (КРИТИЧЕСКИЙ)     Приоритет 2 (ВЫСОКИЙ)      Приоритет 3 (СРЕДНИЙ)
┌─────────────────────────┐   ┌────────────────────────┐   ┌────────────────────────┐
│ L1: реальные поля       │   │ L5: упростить          │   │ Отчёт: интерпретация   │
│ + сегментация атак      │   │ L6: агрегатор          │   │                        │
└─────────────────────────┘   └────────────────────────┘   └────────────────────────┘
         ↓                              ↓                              ↓
    Трек A (8-11 дней)             Трек A (8-11 дней)             Трек A (8-11 дней)

Приоритет 4 (НИЗКИЙ)          Приоритет 5 (БУДУЩЕЕ)
┌─────────────────────────┐   ┌────────────────────────┐
│ MetricEngine            │   │ L2-L5: идеальная модель│
│ Убрать дуализм          │   │ L6: CEP, P_hit, Score  │
└─────────────────────────┘   └────────────────────────┘
         ↓                              ↓
    Трек B (4-6 недель)            Трек B (4-6 недель)
```
