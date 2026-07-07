# Приоритеты развития архитектуры и багфиксов

Дата: 2026-04-23

## 0. Старт работ по текущему этапу

Работа начинается с аудита базового конвейера данных: адаптер, маппинг, синхронизация времени и формирование стандартного DataFrame.

### 0.1. Что уже выявлено на первом проходе

1. [`KlinLogAdapterV3R`](../gimbal_analyze/data/adapters/klin_log_adapter_v3/klin_log_adapter_v3_r.py) выполняет не только загрузку, но и часть нормализации, фильтрации и восстановления булевых полей с удержанием состояния.
2. [`FieldMapperV3`](../gimbal_analyze/data/synchronization/field_mapper_v3.py) содержит собственные fallback-преобразования, которые частично дублируют логику адаптера.
3. [`TimeNormalizer`](../gimbal_analyze/data/synchronization/time_normalizer.py) использует эвристическое определение формата времени и требует отдельной валидации на реальных логах.
4. Семантика `attack_state` уже обрабатывается как состояние с удержанием значения, но путь от сырого события до канонического поля ещё нужно формально закрепить.
5. Для дальнейшей работы необходимо отделить:
   - сырые поля;
   - нормализованные поля;
   - производные поля;
   - итоговые признаки для метрик.

### 0.2. Следующий шаг

На ближайшем шаге нужно зафиксировать целевую архитектуру конвейера и минимизировать дублирование между адаптером и маппером, не ломая текущую совместимость.

### 0.3. Ближайший фокус работ

1. Сначала провести аудит путей данных от парсера до аналитики.
2. Затем убрать дублирование преобразований между адаптером и [`FieldMapperV3`](../gimbal_analyze/data/synchronization/field_mapper_v3.py).
3. После этого формально зафиксировать путь переменных и слой оценки пригодности данных.
4. Завершить этап синхронизацией отчётов, документации и GUI с новой архитектурой.

## 1. Критические багфиксы (Трек A — 1-3 дня)

## 0. Общий план продолжения

Этот документ фиксирует **общие приоритеты развития** проекта после стабилизации L6-документации, отчётов и синхронизации данных.

### 0.1. Цель ближайшего этапа

Сначала нужно укрепить базовый инженерный контур:

1. привести в единый вид архитектуру адаптера, синхронизацию времени и маппинг полей;
2. обеспечить прозрачный путь переменных от сырых логов до метрик;
3. закрепить оценку качества данных до аналитики;
4. сохранить эпизодный анализ как основной способ расчёта итогов;
5. поддерживать документацию и GUI в согласованном состоянии.

### 0.2. Главные приоритеты

- убрать дублирование преобразований между слоями загрузки и маппинга;
- снизить зависимость от эвристик в нормализации времени;
- формализовать семантику сырых, нормализованных и производных полей;
- усилить слой оценки пригодности данных;
- обеспечить единый производственный путь: парсинг → нормализация → маппинг → качество данных → сегментация → эпизодный анализ → робастная агрегация → отчёт;
- не допускать расхождения между кодом, документацией и GUI.

### 0.3. Связанные документы

- [`plans/adapter_architecture_and_data_synchronization_report_20260401.md`](adapter_architecture_and_data_synchronization_report_20260401.md)
- [`plans/adapter_architecture_and_data_synchronization_followup_plan_20260507.md`](adapter_architecture_and_data_synchronization_followup_plan_20260507.md)
- [`plans/metric_calculation_academic_review_20260424.md`](metric_calculation_academic_review_20260424.md)
- [`actual_docs/metrics_l6.md`](../actual_docs/metrics_l6.md)

## 1. Критические багфиксы (Трек A — 1-3 дня)

### 1.1 Tracking NaN на yaw-метриках
**Проблема:** `l1_imu_stability_yaw = NaN`, `l4_control_smoothness_yaw = NaN` в режиме сопровождения
**Причина:** После изучения кода: `_filter_by_paradigm()` в `adaptive_analyzer.py` (строки 58-77) фильтрует tracking-данные по `attack_state <= 0` и `tracking_status > 0`, что может приводить к пустым сериям. Circular-aware preprocessing (`_prepare_angle_series`) работает корректно, но если после фильтрации остаётся < 2 точек, `std()` возвращает NaN.
**Решение:**
- Добавить проверку на минимальную длину серии после фильтрации
- Для tracking-режима использовать fallback на полный dataset если filtered пуст
- Добавить regression-тесты на реальный лог
**Оценка:** 0.5-1 день

### 1.2 Дуализм анализаторов
**Проблема:** `integrator.py` имеет два пути: `_analyze_level()` (строки 583-631) и `adaptive_analyzers[level].analyze()` (строки 502-510). По умолчанию используется `analysis_mode = "adaptive"` (строка 774), но fallback на стандартные анализаторы всё ещё существует.
**Решение:** См. [`plans/eliminate_analyzer_dualism_20260415.md`](eliminate_analyzer_dualism_20260415.md)
**Оценка:** 2-3 дня

### 1.3 FieldMapperV3 наследует FieldMapperV2
**Проблема:** `FieldMapperV3(FieldMapperV2)` (строка 19) — наследование от устаревшей версии. При этом V3 уже имеет собственный `_build_klin_log_mapping()` с YAML-конфигом и fallback-хардкодом.
**Решение:** Убрать наследование, сделать `FieldMapperV3` независимым классом. Fallback-маппинг уже есть в строках 84-218.
**Оценка:** 1-2 дня

---

## 2. Архитектурные улучшения (Трек B — 1-2 недели)

### 2.1 Консолидация конфигураций
**Проблема:** Две директории конфигов (`config/` и `gimbal_analyze/config/`), дубликаты, путаница
**Решение:** См. [`plans/config_consolidation_plan_20260421.md`](config_consolidation_plan_20260421.md)
**Оценка:** 1-2 дня

### 2.2 Legacy cleanup
**Проблема:** ~50 файлов на удаление (backup, устаревшие модули, дубликаты)
**Решение:** См. [`plans/legacy_cleanup_for_preprod_20260417.md`](legacy_cleanup_for_preprod_20260417.md), [`plans/full_codebase_inspection_report_20260420.md`](full_codebase_inspection_report_20260420.md)
**Оценка:** 2-3 дня

### 2.3 Provenance для всех уровней
**Проблема:** Provenance реализован в `create_metric_result()` (adaptive_analyzer.py строки 257-310), но не все уровни используют этот метод
**Решение:** См. [`plans/clean_architecture_and_refactor_plan_20260413.md`](clean_architecture_and_refactor_plan_20260413.md)
**Оценка:** 2-3 дня

### 2.4 Circular-aware слой
**Проблема:** `_prepare_angle_series()` и `_circular_residual_series()` уже реализованы (строки 394-596), но не все метрики их используют
**Решение:** Унифицировать использование во всех уровнях, особенно L2 tracking error
**Оценка:** 1-2 дня

---

## 2.5 Метрика CEP (Круговое вероятное отклонение)

**Статус:** ✅ Реализована и подробно описана в [`actual_docs/metrics_l6.md`](../actual_docs/metrics_l6.md)

**Текущее состояние:**
- Реализована в [`AdaptiveLevel6Analyzer._calculate_metric()`](../gimbal_analyze/analysis/adaptive_analyzer.py:1457)
- Добавлена в [`gimbal_analyze/config/data/metric_config_klinlog.yaml`](../gimbal_analyze/config/data/metric_config_klinlog.yaml:573)
- Описана в [`actual_docs/metrics_l6.md`](../actual_docs/metrics_l6.md)
- Использует детерминированные raw error fields и явный fallback provenance

**Формула:**

$$\text{CEP} = 0.59 \cdot (\sigma_x + \sigma_y)$$

Где:
- $\sigma_x$ — СКО ошибки наведения по горизонтали (градусы)
- $\sigma_y$ — СКО ошибки наведения по вертикали (градусы)
- Для перевода в метры: $\text{CEP}_{\text{м}} = R \cdot \tan(\text{CEP}_{\text{град}})$

**Входные поля:**
- `error_yaw_raw` — ошибка по рысканью (градусы)
- `error_pitch_raw` — ошибка по тангажу (градусы)

**Пороги:**

| Параметр | Good | Warning | Critical |
|---|---|---|---|
| CEP (метры) | < 3.0 м | < 5.0 м | < 8.0 м |

**Что ещё важно добавить/улучшить в отчёте:**
- executive summary с общим verdict и числом эпизодов;
- блок per-episode с лучшим/худшим эпизодом и разбросом score;
- явный `robust_score`, `median`, `worst_case`, `mean`, `duration_weighted`, `success_rate`;
- `provenance_type`, `source_fields`, `fallback_note` для каждой метрики;
- короткую интерпретацию FAIL для CEP и связанных L6-метрик;
- блок качества данных и предупреждения о partial/fallback ветках;
- явную пометку circular-aware обработки углов.

**Оценка:** 0.5-1 день

---

## 2.6 Метрика P_hit (Вероятность поражения)

**Статус:** ✅ Реализована и подробно описана в [`actual_docs/metrics_l6.md`](../actual_docs/metrics_l6.md)

**Текущее состояние:**
- Упоминания только в `confidence_calculator.py` (строка 222) как имя в словаре зависимостей
- В `config/metric_config_klinlog.yaml` метрика отсутствует
- В `actual_docs/metrics_l6.md` `P_hit` подробно описан вместе с физической интерпретацией и настройкой параметров

**Формула (из new_var_analize/L6.md):**

$$P_{\text{hit}} = P(\Delta_{\text{miss}} < r_{\text{kill}})$$

Где:
- $\Delta_{\text{miss}}$ — промах (отклонение от цели)
- $r_{\text{kill}}$ — радиус поражения боевой части

**Упрощённая реализация (без модели БЧ):**

Если известен CEP, то для кругового нормального распределения:

$$P_{\text{hit}} \approx 1 - e^{-\frac{r_{\text{kill}}^2}{2 \cdot \text{CEP}^2}}$$

Или через эмпирическую формулу:

$$P_{\text{hit}} \approx 0.5 \cdot \left(1 + \text{erf}\left(\frac{r_{\text{kill}}}{\sqrt{2} \cdot \sigma}\right)\right)$$

Где $\sigma = \sqrt{\sigma_x^2 + \sigma_y^2}$ — суммарное СКО ошибки.

**Входные поля:**
- `error_yaw_raw` — ошибка по рысканью (градусы)
- `error_pitch_raw` — ошибка по тангажу (градусы)
- `distance_filtered` — дальность до цели (метры)
- `r_kill` — радиус поражения (метры, настраиваемый параметр, по умолчанию 5м)

**Пороги:**

| Параметр | Good | Warning | Critical |
|---|---|---|---|
| P_hit | > 0.8 | > 0.6 | > 0.4 |

**Примечание:** пороги `P_hit` должны калиброваться совместно с `CEP` и физически обоснованным `r_kill`, а не изолированно.

**Реализация:**

1. Добавить в `config/metric_config_klinlog.yaml`:
```yaml
l6_hit_probability:
  level: 6
  description: Вероятность поражения цели
  calculation: 1 - exp(-(r_kill^2) / (2 * CEP^2))
  required_fields: [error_yaw_raw, error_pitch_raw, distance_filtered]
  units: безразмерный (0..1)
  thresholds:
    good: 0.8
    warning: 0.6
    critical: 0.4
  provenance_type: derived
  source_fields: [error_yaw_raw, error_pitch_raw, distance_filtered]
  params:
    r_kill: 5.0  # радиус поражения, метры
  enabled: true
```

2. Добавить в `AdaptiveLevel6Analyzer._calculate_metric()`:
```python
elif metric_name == 'l6_hit_probability':
    if 'error_yaw_raw' in data.columns and 'error_pitch_raw' in data.columns:
        sigma_x = float(pd.to_numeric(data['error_yaw_raw'], errors='coerce').std())
        sigma_y = float(pd.to_numeric(data['error_pitch_raw'], errors='coerce').std())
        if np.isfinite(sigma_x) and np.isfinite(sigma_y) and (sigma_x + sigma_y) > 0:
            cep = 0.59 * (sigma_x + sigma_y)  # CEP в градусах
            # Перевод в метры через дальность
            if 'distance_filtered' in data.columns:
                R = float(pd.to_numeric(data['distance_filtered'], errors='coerce').mean())
                if np.isfinite(R) and R > 0:
                    cep_m = R * np.tan(np.deg2rad(cep))
                else:
                    cep_m = cep  # fallback: используем градусы как метры
            else:
                cep_m = cep  # fallback
            
            r_kill = 5.0  # радиус поражения, метры
            # P_hit = 1 - exp(-r_kill^2 / (2 * CEP^2))
            if cep_m > 0:
                return float(1 - np.exp(-(r_kill**2) / (2 * cep_m**2)))
    return np.nan
```

**Оценка:** 0.5-1 день

---

## 3. UX-улучшения GUI (Трек C — 1-2 недели)

### 3.1 Визуализация — выбор переменных
**Проблема:** `QListWidget` показывает только технические имена, нет описаний и размерностей
**Решение:** Добавить `field_metadata` в YAML, заменить на `QTreeWidget` с чекбоксами
**Оценка:** 4-6 часов

### 3.2 Визуализация — наложение шкал
**Проблема:** При 4+ полях шкалы накладываются, легенда нечитаемая
**Решение:** Subplot grid при >2 полях, отдельное окно по кнопке
**Оценка:** 4-8 часов

### 3.3 Настройки — редактор конфигураций
**Проблема:** Плоская таблица «Ключ | Значение» для 742-строчного YAML
**Решение:** Переключатель режимов (Все/Пороги/Численные/Описания), поиск/фильтр, группировка по уровням
**Оценка:** 8-12 часов

### 3.4 Post-analysis view для attack-эпизодов
**Проблема:** Нет отдельного просмотра per-episode метрик
**Решение:** Список эпизодов, переключатель, consolidated summary
**Оценка:** 1-2 дня

### 3.5 Концепция нового отчёта анализа
**Проблема:** Текущий отчёт в [`AnalysisIntegrator.generate_comprehensive_report()`](../gimbal_analyze/analysis/integrator.py:784) остаётся слишком плоским: он перечисляет уровни и метрики, но не объясняет, как именно данные, эпизоды и L6-метрики приводят к итоговому verdict о готовности к атаке.
**Цель:** Перепроектировать отчёт как диагностический и исполнительный документ, в котором итоговая оценка строится по эпизодам атаки, а L6-интегральные метрики (`CEP`, `P_hit`, `integrated_stability`) становятся верхним слоем интерпретации.
**Новая концепция отчёта:**
- краткое исполнительное резюме в начале: режим, число эпизодов, число пригодных эпизодов, `overall_score`, `attack_readiness`, краткий человеческий verdict;
- блок доверия к анализу: качество данных, полнота полей, частичные и запасные ветви, уровень уверенности в результате;
- разбор каждого эпизода: длительность, локальный скор, готовность, слабые уровни, локальные L6-метрики;
- робастная сводка по эпизодам: `median`, `worst_case`, `mean`, `duration_weighted`, `success_rate`, `robust_score`, разброс между эпизодами;
- L6 как верхний слой: `l6_cep`, `l6_hit_probability`, `l6_integrated_stability`, интерпретация риска и боевой готовности;
- диагностический вывод по L1–L5: 2–4 ключевые метрики на уровень, статус `норма / предупреждение / критично`, влияние на итог;
- рекомендации: практические действия по навигации, управлению, стабильности, качеству данных и нормализации булевых полей с удержанием состояния.
**Что обязательно показать в отчёте:**
- ranking эпизодов: лучший/худший, разброс score, место каждого эпизода относительно медианы;
- provenance для проблемных метрик: `provenance_type`, `source_fields`, `fallback_note`;
- короткую интерпретацию FAIL, а не только числовое сравнение с порогом;
- явную пометку circular-aware обработки углов и нормализации latch-like полей;
- завершение отчёта кратким инженерным выводом о готовности к атаке.
**Критерии готовности:**
- отчёт читается сверху вниз без обращения к GUI;
- по каждой метрике понятны значение, порог, происхождение и причина FAIL;
- per-episode вывод объясняет, как формируется итоговая агрегация;
- L6-метрики используются как основной источник итогового verdict, а не как второстепенный набор чисел.
**Оценка:** 1-2 дня

---

## 4. Документация (Трек D — 3-5 дней)

### 4.1 Метрики L1-L6
**Статус:** ✅ Завершено — [`actual_docs/metrics_guide.md`](../actual_docs/metrics_guide.md), `metrics_l1.md`...`metrics_l6.md`

### 4.2 Sphinx-документация
**Статус:** ✅ Завершено — [`docs/metrics.rst`](../docs/metrics.rst) обновлён

### 4.3 Field Mapper документация
**Статус:** ⏳ В процессе — [`plans/field_mapper_v3_yaml_refactor_20260421.md`](field_mapper_v3_yaml_refactor_20260421.md)

---

## 5. Рекомендуемый порядок реализации

| Приоритет | Задача | Трек | Время |
|---|---|---|---|
| **1** | Tracking NaN fix (проверка мин. длины после фильтрации) | A | 0.5-1 дня |
| **2** | FieldMapperV3 — убрать наследование от V2 | A | 1-2 дня |
| **3** | Дуализм анализаторов (MetricEngine) | A | 2-3 дня |
| **4** | Circular-aware унификация (L2 tracking error) | B | 1-2 дня |
| **5** | Provenance для всех уровней | B | 2-3 дня |
| **6** | Legacy cleanup (~50 файлов) | B | 2-3 дня |
| **7** | Консолидация конфигураций | B | 1-2 дня |
| **8** | Визуализация — выбор переменных + subplot grid | C | 1-2 дня |
| **9** | Настройки — переключатель режимов | C | 1-2 дня |
| **10** | Post-analysis view для attack-эпизодов | C | 1-2 дня |
| **11** | Улучшение отчёта: summary, episode ranking, provenance, diagnostics | C | 1-2 дня |

---

## 6. Найденные особенности кода

### 6.1 AdaptiveAnalyzer — уже хорошая база
- `_prepare_angle_series()` и `_circular_residual_series()` уже реализованы (строки 394-596)
- `_normalize_latch_series()` для attack_state/tracker_state уже есть (строки 81-91)
- `_get_fov_value()` уже берёт FOV из данных → hardware config → default (строки 104-125)
- Production L1 метрики (`l1_error_yaw_raw`, `l1_error_pitch_raw`, `l1_loss_rate`, `l1_stability_index`) уже считаются в `_calculate_production_l1_metrics()` (строки 687-747)

### 6.2 Integrator — два пути анализа
- `_should_use_adaptive_analyzers()` (строка 780) возвращает True только если `analysis_mode == "adaptive"` И `use_adaptive_analyzers == True`
- По умолчанию `analysis_mode = "adaptive"` (строка 774)
- Fallback на стандартные анализаторы всё ещё существует (строки 507-510)

### 6.3 FieldMapperV3 — уже имеет YAML-конфиг
- `_load_field_mapper_config()` загружает YAML (строки 38-50)
- Fallback-хардкод маппинга есть (строки 84-218)
- Наследование от V2 нужно только для обратной совместимости

---

## 7. Связанные документы

- [`plans/analysis_metrics_improvement_report_20260410.md`](analysis_metrics_improvement_report_20260410.md)
- [`plans/clean_architecture_and_refactor_plan_20260413.md`](clean_architecture_and_refactor_plan_20260413.md)
- [`plans/triple_task_research_20260415.md`](triple_task_research_20260415.md)
- [`plans/preprod_assessment_critical_issues_20260420.md`](preprod_assessment_critical_issues_20260420.md)
- [`plans/full_codebase_inspection_report_20260420.md`](full_codebase_inspection_report_20260420.md)
- [`plans/config_consolidation_plan_20260421.md`](config_consolidation_plan_20260421.md)
- [`plans/metrics_docs_rework_plan_20260422.md`](metrics_docs_rework_plan_20260422.md)
- [`plans/eliminate_analyzer_dualism_20260415.md`](eliminate_analyzer_dualism_20260415.md)
- [`plans/settings_tab_config_editors_refactor_20260421.md`](settings_tab_config_editors_refactor_20260421.md)
- [`plans/field_mapper_v3_yaml_refactor_20260421.md`](field_mapper_v3_yaml_refactor_20260421.md)
