# Сводный статус метрик и дорожная карта

Дата: 2026-04-15

Этот документ объединяет результаты всех исследований и фиксирует актуальный статус.

---

## 1. Что уже реализовано

| Компонент | Статус | Где реализовано |
|---|---|---|
| **Parser-level normalization** `attack_state` | ✅ Готово | Парсер выполняет forward-fill latch-сигнала |
| **AttackSegmenter** | ✅ Готово | Делит лог на эпизоды по переходам `attack_state` |
| **Per-episode анализ** | ✅ Готово | Интегратор анализирует каждый эпизод отдельно |
| **Provenance для метрик** | ✅ Частично | `MetricResult.provenance_type`, `source_fields` — есть в base_analyzer |
| **Circular-aware обработка** | ✅ Частично | `AngularJumpCorrector`, `_prepare_angle_series`, `_circular_residual_series` |
| **Attack/Tracking split** | ⚠️ В работе | Tracking должен исключать attack-интервалы — логика есть, но требует проверки |
| **GUI: блок эпизодов атаки** | ✅ Базовый | Вкладка анализа показывает список эпизодов |

## 2. Критические проблемы (требуют исправления)

### 2.1 L1 не использует реальные поля KlinLog

**Проблема:** [`level1.py`](../gimbal_analyze/analysis/level1.py:54) требует `epsilon_raw`, `epsilon_filtered`, `epsilon_dot`, `yawspeed`, `delta_yaw_speed` — поля, которых **нет нативно в KlinLog**.

**Идеальная модель** ([`new_var_analize/L1.md`](../new_var_analize/L1.md)):
- `error_yaw_raw = tracker_offset_x * fov_h / 2`
- `error_pitch_raw = tracker_offset_y * fov_v / 2`
- `loss_rate = N_lost / N_total * 100%`
- `stability_index = 1 - σ_raw / (mean_raw + 1)`

**Что нужно:** Перестроить L1 вокруг `tracker_offset_x/y`, `target_angle_yaw/pitch`, `tracker_state`.

**Приоритет:** КРИТИЧЕСКИЙ — без правильного L1 все остальные уровни считают по неверным данным.

### 2.2 L6 не агрегирует L1-L5

**Проблема:** [`level6.py`](../gimbal_analyze/analysis/level6.py:28) — самостоятельный анализ с нуля, а не агрегатор результатов L1-L5.

**Идеальная модель** ([`new_var_analize/L6.md`](../new_var_analize/L6.md)):
- CEP = 0.59·(σ_x + σ_y)
- P_hit = P(Δ_miss < r_kill)
- Score = w1·f_CEP + w2·f_Phit + w3·f_ε

**Что нужно:** L6 должен брать результаты L1-L5 и сворачивать в единый скор + сохранить текущие метрики как дополнительные.

**Приоритет:** ВЫСОКИЙ

### 2.3 Tracking NaN на yaw-метриках

**Проблема:** В tracking-режиме:
- `l1_imu_stability_yaw = NaN`
- `l4_control_smoothness_yaw = NaN`

**Возможные причины:**
1. После фильтрации `attack_state <= 0` остаётся слишком мало данных для yaw
2. Circular-aware preprocessing теряет точки на wrap-around
3. `_ensure_tracking_only()` в L2/L4 слишком агрессивно фильтрует

**Что нужно:**
- Проследить цепочку данных от фильтрации до расчёта
- Проверить, что yaw-серия не пустая после фильтрации
- Добавить regression-тест на живом логе

**Приоритет:** ВЫСОКИЙ

### 2.4 Дуализм анализаторов

**Проблема:** Две параллельные цепочки дают разные результаты:
- Стандартные: [`level1.py`](../gimbal_analyze/analysis/level1.py) ... [`level6.py`](../gimbal_analyze/analysis/level6.py) — hardcoded
- Адаптивные: [`adaptive_analyzer.py`](../gimbal_analyze/analysis/adaptive_analyzer.py) — YAML + `eval()`

**Что нужно:** Унифицировать — оставить один путь расчёта.

**Приоритет:** СРЕДНИЙ (можно отложить на Трек B)

---

## 3. Gap-анализ по уровням: идеальная модель vs реализация

| Уровень | Идеальная модель (new_var_analize) | Текущая реализация | Gap |
|---|---|---|---|
| **L1** | Точность трекинга: `error_raw`, `loss_rate`, `stability_index` | Входы САУ: `epsilon_raw/filtered`, Kalman, PID, PWM | **КРИТИЧЕСКИЙ** — нет ключевых полей и формул |
| **L2** | Фильтрация: SNR, lag, prediction, smoothness | PWM-анализ: saturation, jitter, stability | **БОЛЬШОЙ** — разные концепции, но PWM полезен |
| **L3** | PID-регулирование: t_settle, OS, ε_inf, PM | Boundary modes: max LOS-rate, vibration, forcing | **БОЛЬШОЙ** — разные концепции |
| **L4** | Форсинг: RR_SUM, RR_PROP, B_total, η_forcing | Терминальное наведение: LOS error/rate, correlation | **БОЛЬШОЙ** — forcing influence есть, но не ratio-metrics |
| **L5** | Адаптивное управление: ΔK_i, ρ_Ki,R, S_Ki | Баллистическая коррекция: wind/temp/alt compensation | **КРИТИЧЕСКИЙ** — разные концепции |
| **L6** | Интегральная оценка: CEP, P_hit, Score из L1-L5 | Самостоятельный анализ: miss distance, intercept probability | **СРЕДНИЙ** — хороший анализ, но не агрегатор |

---

## 4. Дорожная карта

### Трек A: Ближайший продакшен (осталось 5-7 дней)

Текущий порядок выполнения:
1. L1 — перевести на реальные поля KlinLog.
2. L6 — сделать агрегатором L1-L5 без MetricEngine.
3. Тесты + прогоны на реальных логах.
4. Правка отчётов/диагностики по результатам.

| Шаг | Что сделать | Оценка | Статус |
|---|---|---|---|
| A.1 | Исправить L1: реальные поля KlinLog | 2-3 дня | [-] В работе |
| A.3 | Упростить L5: только подтверждённые поля | 1 день | ❌ Не начато |
| A.4 | L6 как агрегатор L1-L5 | 2-3 дня | ❌ Не начато |
| A.5 | Отчёт: интерпретация метрик + диагностика | 1 день | ❌ Не начато |
| A.6 | Исправить tracking NaN (yaw-метрики) | 1 день | ❌ Не начато |

### Трек B: Среднесрочная перспектива (4-6 недель)

| Шаг | Что сделать | Оценка |
|---|---|---|
| B.1 | MetricEngine + FunctionRegistry | 2 недели |
| B.2 | L2 как анализ фильтрации (SNR, lag, prediction) | 1 неделя |
| B.3 | L3 как PID-анализ (t_settle, OS, PM) | 1 неделя |
| B.4 | L4 как ratio-metrics форсинга | 1 неделя |
| B.5 | L5 как адаптивное управление (ΔK_i, ρ_Ki,V) | 1 неделя |
| B.6 | Убрать дуализм анализаторов | 1 неделя |

---

## 5. Практическая оценка сроков до продакшена

### 5.1 Что уже можно считать готовым для ближайшего продакшена
- Parser-level normalization для `attack_state`
- AttackSegmenter и per-episode attack анализ
- GUI post-analysis для атаки в базовом виде
- Circular-aware расчёты для L2/L4
- Базовая диагностика и перенос availability в DiagnosticsTab

### 5.2 Что всё ещё блокирует уверенный production-v1
1. **L1** — самый критичный gap: текущая реализация не опирается на ключевые поля KlinLog и не считает `error_raw`, `loss_rate`, `stability_index` как в идеальной модели.
2. **L6** — пока самостоятельный анализ, а не строгий агрегатор L1-L5.
3. **Единая семантика метрик** — L2-L5 частично решают свои реальные задачи, но не совпадают 1:1 с идеальной моделью `new_var_analize`.
4. **Tracking NaN** — уже локализованы и частично исправлены, но требуется окончательная валидация на реальном потоке данных.

### 5.3 Итоговая оценка сроков
- **Ближайший production-v1 на текущей архитектуре:** 5–7 дней
- **Production-v1 с закрытием L1/L6 и финальной отчётностью:** 8–11 дней
- **Полная унификация в духе идеальной модели метрик:** 4–6 недель

---

## 6. Критерии готовности к продакшену

- [ ] L1 считает `error_raw`, `loss_rate`, `stability_index` по реальным полям KlinLog
- [x] Лог разделён на эпизоды атаки
- [ ] L6 агрегирует L1-L5 в единый скор
- [ ] Отчёт показывает per-episode + overall summary
- [ ] Все метрики имеют provenance (native/derived/fallback)
- [ ] Tracking не содержит attack-интервалов
- [ ] `l1_imu_stability_yaw` и `l4_control_smoothness_yaw` не дают NaN

---

## 6. Связанные документы

- [`plans/triple_task_research_20260413.md`](triple_task_research_20260413.md) — исходное исследование по 3 задачам
- [`plans/triple_task_research_20260415.md`](triple_task_research_20260415.md) — обновлённый план с GUI post-analysis
- [`plans/clean_architecture_and_refactor_plan_20260413.md`](clean_architecture_and_refactor_plan_20260413.md) — архитектурный план
- [`plans/analysis_metrics_improvement_report_20260410.md`](analysis_metrics_improvement_report_20260410.md) — отчёт по улучшению метрик
- [`new_var_analize/L1.md`](../new_var_analize/L1.md) — L6.md — идеальная модель метрик
