# Результаты сессии 2026-06-04 — 2026-06-16

## 1. Выполненные фазы (из `plans/next_steps_20260604.md`)

| Фаза | Статус | Ключевой результат |
|---|---|---|
| **D — metric_id** | ✅ | 62 метрики с общим `metric_id` между standard и ME. Дедупликация по `metric_id`. 13 новых тестов в `test_metric_contract.py` |
| **B — score/diagnostic** | ✅ | 33 метрики → `score_metric: false`. `calculate_overall_score()` только по score |
| **A — Trust map** | ✅ | `plans/trust_map_20260604.md` — 132 метрики, 18 candidates, 84 blocked, 30 legacy-only |
| **C — Legacy cleanup** | ✅ | L4: убран hardcoded дубликат `l4_tracking_detection_rate`. L2: 12 избыточных ME-записей удалено. L5: dead code в `_analyze_compensation` |
| **E — Отчёт** | ✅ | Score/diagnostic split в обзоре уровней. [S]/[D] метки. `metric_id` + `source_fields` в проблемных метриках. Слабые уровни в рекомендациях |
| **F — Унификация standard/adaptive** | ✅ | `_analyze_level()` обогащается MetricEngine (ME primary, legacy fallback). Убрана adaptive-ветка из `analyze_all()`. L6 получает enriched L1-L5 от интегратора |
| **G — Структурные улучшения** | ✅ | V2 primary / V3 fallback (`integrator.py`). FieldMapperV3: unmapped поля сохраняются. Конфиги: удалён пустой `config/`. TimeNormalizer: контракт + валидация монотонности |
| **H — GUI + legacy cleanup** | ✅ | Расширенный CSV-экспорт (metric_id, provenance, score_metric). Визуальное разделение [S]/[D]. Удалено 23 устаревших теста, 10 файлов legacy |
| **I — Freeze** | 🟡 | Удалён `provenance_tracker.py`. Комментарии о состоянии кода. Документация — отложена |

## 2. Исправление метрик (P0/P1/P2 из `plans/deep_metrics_analyze_20260615.md`)

### P0 — Критические

| # | Проблема | Решение | Эффект |
|---|---|---|---|
| P0-1 | Деградированные пороги (12 метрик) | `l2_tracking_error_*`: 100°→2/5/10°. `l2_pwm_saturation_roll`: 200→0.1. `l6_uav_stability_*`: 100°→2/5/10° | L2: 64%→55%, L6: 40%→33% |
| P0-2 | `l2_tracking_error_combined = 231°` | `klin_log_field_mapper V2` перезаписывал САУ-данные сырыми SBGC. JSON-фикс: `TARGET_ANGLE_*` → `sbgc_target_*` | 231°→12.9° |
| P0-3 | `l6_cep = 0.048m` (углы вместо метров) | CEP по хвосту (`level6.py:_compute_cep_from_tail`), методика `task_docs/l6_cep_calc.md`. k=1.3, взвешенное СКО | CEP=15.3м |
| P0-4 | `fov_h`/`fov_v` недоступны в ME | `integrator._inject_hardware_fov()` — проброс из `hardware_config.yaml` | L1: 38%→62% |

### P1 — Высокий приоритет

| # | Проблема | Решение |
|---|---|---|
| P1-5 | Дубликат `l1_stability_index` (−0.07 vs 0.96) | `score_metric: false` на raw error версию. Основная — `l1_tracking_stability_index` |
| P1-6 | Порог `l4_los_error_rms_yaw` = 0.8° | `thresholds.json`: attack=3.0°, tracking=2.0° |

### P2 — Средний приоритет

| # | Результат |
|---|---|
| P2-10 | `l4_control_smoothness` — источник `yaw_pwm`/`pitch_pwm` корректен |
| P2-7,8,9,11 | Отложены |

## 3. Исправление Simple BGC масштабирования

**Коэффициенты из `plans/accurate_variable_mapping_v3.md`:**
- Углы: **×0.02197265625** (360°/2¹⁴) — `imu_angle_*`, `sbgc_target_*`, `sbgc_actual_*`
- Гироскоп: **×0.06103701895** град/с — `gyro_*`
- Акселерометр: **×0.001953125** (1/512) — не применялся

**Исправлено 8 метрик** в YAML + 1 в `level4.py`: угловые метрики теперь в физическом диапазоне.

## 4. Field naming convention (`plans/field_naming_convention_20260615.md`)

- **Правило зафиксировано в `AGENTS.md`:** префикс источника только при конфликте имён
- `TARGET_ANGLE_*` → `sbgc_target_*` (FieldMapperV3 + V2 JSON)
- `ACTUAL_ANGLE_*` → `sbgc_actual_*`
- `actual_*` → `sbgc_actual_*` (адаптер V3R)
- `sum_output` → `frc_sum`, `prop_output` → `frc_prop` и др.
- `target_angle_yaw/pitch` — **оставлены без префикса** (единственный источник — KLIN_DELTA_ANGLES, конфликта нет)

## 5. Мапперы (`plans/mapper_consolidation_debt_20260616.md`)

- **V2 (KlinLogFieldMapper) — primary** в `integrator._prepare_data()`. JSON-фикс (`field_rename_mapping.json`) решает конфликт `target_angle_yaw`
- **V3 (FieldMapperV3) — primary** в GUI worker и `data_integrator`, **fallback** в интеграторе
- **V2 (FieldMapperV2) — только родитель V3**, нигде не инстанцируется
- **Задача:** консолидация 3→1 (8 этапов, 13 часов)

## 6. Метрики: текущие скоры (`gimbal_bak_2.bin`)

| Уровень | Скор | Score-метрик | Diagnostic | Ключевые изменения |
|---|---|---|---|---|
| L1 | **62%** | 7 + 1d | Было 38% → +24 п.п. (`fov_h`/`fov_v` инжекция) |
| L2 | **55%** | 9 + 5d | Пороги исправлены, `l2_tracking_error_combined` = 12.9° |
| L3 | **62%** | 8 + 2d | Гироскоп в град/с, форсинг diagnostic |
| L4 | **72%** | 15 + 6d | LOS error порог 3°, forcing_total порог 100 |
| L5 | **57%** | 7 + 3d | Altitude порог 200м, correction_accuracy diagnostic |
| L6 | **33%** | 15 + 1d | CEP хвоста 15.3м, пороги исправлены |
| **Robust** | **46%** | — | Старт сессии: ~40% |

## 7. Тесты

| Действие | Результат |
|---|---|
| Удалено устаревших | 23 файла (импортировали удалённые модули V1/V2/GUI) |
| Новых написано | 13 (`test_metric_contract.py`) |
| Активно проходят | 18+ (metric_contract + architecture + shadow_compare) |
| Всего файлов | 62 (после удаления устаревших) |

## 8. Изменённые файлы

**Ключевые (алгоритмические):**
- `integrator.py` — V2 primary/V3 fallback, `_inject_hardware_fov()`, L6 получает enriched L1-L5, режимы metric_engine/legacy/shadow_compare
- `metric_engine.py` — MetricComputation.score_metric, MetricDefinition.display_name
- `base_analyzer.py` — MetricResult.metric_id/score_metric, дедупликация по metric_id, calculate_overall_score
- `level1.py` — 9 metric_id, UNIFY error→tracking_error, DSP-метрики удалены
- `level2.py` — metric_id f-строки, 12 избыточных ME-записей, score_metric=False для джиттера
- `level3.py` — metric_id для бинарных метрик, PWM saturation fix, forcing проверка std, gyro scaling
- `level4.py` — l4_tracking_detection_rate убран, migrated-методы помечены, LOS error scaling
- `level5.py` — dead code removal, metric_id, correction_accuracy → [], correction_stability → ME-only
- `level6.py` — L1-L5 от интегратора, metric_id для агрегатов, `_compute_cep_from_tail()`
- `adaptive_analyzer.py` — metric_id в create_metric_result
- `field_mapper_v3.py` — identity mappings, unmapped поля сохраняются
- `klin_log_field_mapper.py` (V1) — TARGET_ANGLE_* → sbgc_target_*
- `field_rename_mapping.json` (V2) — TARGET_ANGLE_* → sbgc_target_*, ACTUAL_ANGLE_* → sbgc_actual_*
- `field_mapper_v3.py` — ACTUAL_ANGLE_* → sbgc_actual_*, field_rename fix
- `klin_log_adapter_v3_r.py` — actual_* → sbgc_actual_*

**Конфигурационные:**
- `metric_config_klinlog.yaml` — 33 score_metric:false, Simple BGC scaling, пороги P0/P1, CEP формула
- `thresholds.json` — control_stability_max, pwm_jitter_max, los_error_rms_max
- `runtime_config.py` — metric_engine/legacy/shadow_compare
- `hardware_config.yaml` — источник fov_h/fov_v

**GUI:**
- `analysis_tab.py` — metric_engine/legacy/shadow_compare, расширенный CSV
- `analysis_tab_helpers.py` — [D]/[S] префиксы, metric_id в таблице, _extended_rows
- `analysis_worker.py` — mapper detection

**Тесты:**
- `test_metric_contract.py` — **13 новых** (metric_id, score_metric, dedup, YAML)
- `test_architecture_contracts.py` — обновлены field names
- `test_attack_segmenter.py` — обновлена `fake_analyze_level`
- `test_integrator.py` — исправлены ассерты отчёта

**Документация:**
- `AGENTS.md` — создан (правила проекта)
- `plans/field_naming_convention_20260615.md`
- `plans/mapper_consolidation_debt_20260616.md`
- `plans/legacy_metrics_disposition.md`
- `plans/deep_metrics_analyze_20260615.md` — обновлён по всем P0/P1/P2
- `plans/questions1_answers.md`
- `plans/accurate_variable_mapping_v4.md`
- `docs/why_me_differs_from_legacy.md`
- `plans/next_steps_20260604.md` — актуализирован

## 9. Отложенные задачи

### Ближайшие (следующая сессия)
- [ ] Документация — README, roadmap, Sphinx
- [ ] Прогнать все 62 теста, починить сломанные
- [ ] `diff` функция в ME FunctionRegistry

### Среднесрочные
- [ ] Консолидация мапперов 3→1 (`plans/mapper_consolidation_debt_20260616.md`)
- [x] ~~`l6_hit_probability` — всегда 0.0, зависит от CEP~~ → **ИСПРАВЛЕНО.** P_hit = 48.6% (R_KILL=15м, CEP=15.3м). См. раздел «Долги» ниже.
- [ ] Общее решение DATA_UNAVAILABLE
- [ ] `l3_accel_vibration_*` — масштабирование ×0.001953
- [ ] `l3_gyro_stability` — порог pitch 0.51°/s граничит с 0.50

### Низкоприоритетные
- [ ] Гистерезис ±5% для порогов
- [ ] `l5_uav_altitude_variation` — отклонение от профиля вместо std
- [ ] `l3_vibration_peaks`, `l3_gimbal_vs_planes` — source_fields
- [ ] Пороги diagnostic-метрик
- [ ] Фильтр Калмана — оставить инструментом, не метрикой
- [ ] `target_angle_yaw/pitch` → `sau_` префикс (не нужно — конфликта нет)

---

## 10. Архитектурные долги

### 10.1 Консолидация мапперов

**Документ:** `plans/mapper_consolidation_debt_20260616.md`

Три маппера (KlinLogFieldMapper, FieldMapperV3, FieldMapperV2) с разными конфигами (JSON, YAML, hardcoded dict) и разными правилами. Нужна консолидация в один маппер (FieldMapperV3) с единым конфигом. 8 этапов, 13 часов.

### 10.2 CEP и P_hit — нарушение архитектуры ME

**Контекст:**

Правильный архитектурный контракт: все метрики — в YAML, вычисляются через MetricEngine. `level6.py` — только агрегатор L1-L5.

**Что нарушено:**

CEP и P_hit вынесены в `level6.py:_compute_cep_from_tail()` — прямое вычисление в обход MetricEngine. Причина: ME не умеет фильтровать данные по условию (хвост `R ≤ k × R_min`). Для CEP/P_hit нужна хвостовая фильтрация, которая невыразима в stateless ME-формулах.

**Что нарушено дополнительно:**

- `l6_hit_probability` отключен в YAML (`enabled: false`) и убран из `_append_declarative_metrics`
- Параметр `R_KILL = 15.0` висит константой в `level6.py`, а не в YAML `params` (как `r_kill: 1.0` было в старой формуле)
- Попытка вынести `r_kill` в `hardware_config.yaml` провалилась — `HardwareConfig` парсит только секции `camera`, `tracking`, `normalization`, игнорируя `warhead`

**Правильное решение (на будущее):**

1. Хвостовая фильтрация — шаг предобработки ДО MetricEngine (аналог `KlinLogFieldMapper` с `enable_filtering=True`)
2. CEP: ME-формула `0.5887 × (σ_x + σ_y)` на уже отфильтрованных данных
3. P_hit: ME-формула `1 − exp(−r_kill² / 2σ²)` с CEP как входным параметром
4. `r_kill` — в YAML `params` (где он и был изначально)

**Приоритет:** Средний. Текущая реализация вычисляет физически корректные значения (CEP=15.3м, P_hit=48.6%), но архитектурно нечиста. Блокирует: хвостовой pre-processing в ME-пайплайне.
