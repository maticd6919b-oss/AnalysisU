# Очищенная архитектура и план рефакторинга анализа KlinLog

Дата: 2026-04-10

## Статус выполнения

- [x] Этап 1: Анализ расхождения availability/analyzed уровней
- [x] Этап 2: Восстановление KlinLogFieldMapper в GUI runtime-пути
- [x] Этап 3: Гибридный mapper-подход в AnalysisIntegrator
- [x] Этап 4: Синхронизация REQUIRED_FIELDS с KlinLog-метриками
- [x] Этап 5: Проверка компиляции всех изменённых файлов
- [x] Этап 6: Тестирование pipeline end-to-end
- [ ] Этап 7: Финальная проверка GUI с gimbal_bak_2.bin и верификация partial/full/skipped в интерфейсе

## 1. Цель документа

Этот документ фиксирует целевую очищенную архитектуру анализа KlinLog и план рефакторинга на основе уже выполненного обзора из [`plans/analysis_metrics_improvement_report_20260410.md`](analysis_metrics_improvement_report_20260410.md:1).

Фокус документа:
- убрать дублирование между валидаторами, мапперами и анализаторами;
- выстроить единую цепочку данных от [`messages.xml`](../gimbal_analyze/data/adapters/messages_xml_parser.py:144) до уровней [`level1.py`](../gimbal_analyze/analysis/level1.py:19)-[`level6.py`](../gimbal_analyze/analysis/level6.py:27);
- зафиксировать, какие версии модулей используются сейчас в GUI и анализе;
- определить минимальный, но надёжный путь к production v1.

## 2. Что уже установлено по текущему состоянию

### 2.1 Актуальная цепочка в GUI

На момент анализа в [`klinlog_gui`](../klinlog_gui/main_window.py:61) реально используются следующие версии:

- загрузка KlinLog через [`KlinLogAdapterV3R`](../gimbal_analyze/data/adapters/klin_log_adapter_v3/klin_log_adapter_v3_r.py:1) в [`main_window.py`](../klinlog_gui/main_window.py:21-43)
- проверка доступности через [`FieldMapperV3`](../gimbal_analyze/data/synchronization/field_mapper_v3.py:19) в [`analysis_tab_ui.py`](../klinlog_gui/analysis_tab_ui.py:13-15,47-53)
- анализ через [`AnalysisWorker`](../klinlog_gui/analysis_worker.py:19) с интеграцией через [`AnalysisIntegrator`](../gimbal_analyze/analysis/integrator.py:77)

Внутри [`AnalysisWorker`](../klinlog_gui/analysis_worker.py:19) сейчас есть две активные ветки маппинга:

- [`FieldMapperV3`](../gimbal_analyze/data/synchronization/field_mapper_v3.py:19)
- [`KlinLogFieldMapper`](../gimbal_analyze/data/adapters/klin_log_field_mapper_v2/field_mapper.py:17)

То есть в GUI на данный момент это не конкурирующие "версии проекта", а две реально подключенные реализации внутри одного рабочего сценария. Их нужно либо унифицировать, либо явно оставить `FieldMapperV3` основной, а `KlinLogFieldMapper` перевести в backup-слой для совместимости.

Новые и целевые изменения должны строиться вокруг этой фактической цепочки, а не вокруг устаревших веток.

### 2.2 Основная проблема

Проблема не только в формулах уровней, а в отсутствии единого контракта данных между:

1. исходными полями KlinLog,
2. каноническими полями анализа,
3. валидатором покрытия и качества,
4. анализаторами уровней,
5. GUI.

Из-за этого происходят:
- двойное преобразование;
- смешение raw / derived / fallback полей;
- непредсказуемый выбор mapper-а;
- метрики с искусственными заглушками вместо честной деградации качества.

## 3. Целевая архитектура

### 3.1 Цепочка обработки данных

```mermaid
flowchart LR
    A[bin log + messages.xml] --> B[KlinLogAdapterV3R]
    B --> C[Canonical Field Registry]
    C --> D[Field Mapper V3]
    D --> E[Single Data Validator]
    E --> F[AnalysisIntegrator]
    F --> G[L1..L6 analyzers]
    G --> H[Report and GUI]
```

### 3.2 Принципы архитектуры

#### A. Один источник истины по полям

Единый registry должен содержать для каждого поля:
- raw name
- canonical name
- source message
- message_id
- unit
- scale
- derived_from
- supported levels
- semantic role

Источники для registry:
- [`klinlog_messages.json`](../gimbal_analyze/analysis/quality_validator_v2/klinlog_messages.json:1)
- [`messages_xml_parser.py`](../gimbal_analyze/data/adapters/messages_xml_parser.py:144)

#### B. Один mapper

Нужен один основной mapper, который:
- переводит raw fields в canonical fields,
- применяет scale/unit корректно,
- сохраняет provenance,
- не делает лишних повторных преобразований.

#### C. Один валидатор

Валидатор должен проверять:
- покрытие обязательных полей,
- качество значений,
- временную целостность,
- семантическую корректность единиц и диапазонов,
- доступность полей для конкретного уровня.

#### D. Анализ только по canonical schema

Уровни должны работать не с разрозненными именами, а с canonical schema. Это позволит:
- легче поддерживать новые версии adapter/mapping;
- унифицировать расчёт confidence;
- сделать результаты воспроизводимыми.

## 4. Что нужно сохранить из текущей системы

Сохраняем как полезные компоненты:

- [`messages_xml_parser.py`](../gimbal_analyze/data/adapters/messages_xml_parser.py:144) — как источник структуры сообщений и scale/unit;
- [`KlinLogAdapterV3R`](../gimbal_analyze/data/adapters/klin_log_adapter_v3/klin_log_adapter_v3_r.py:1) — как текущую точку загрузки;
- [`FieldMapperV3`](../gimbal_analyze/data/synchronization/field_mapper_v3.py:19) — как базовую актуальную линию маппинга;
- [`AnalysisIntegrator`](../gimbal_analyze/analysis/integrator.py:77) — как координирующий слой;
- уровневую модель [`level1.py`](../gimbal_analyze/analysis/level1.py:19)-[`level6.py`](../gimbal_analyze/analysis/level6.py:27).

## 5. Что нужно убрать или сократить

### 5.1 Дублирующие mapper-ветки

В `klinlog_gui` активны только:

- [`field_mapper_v3.py`](../gimbal_analyze/data/synchronization/field_mapper_v3.py:19) — основная актуальная ветка;
- [`klin_log_field_mapper_v2/field_mapper.py`](../gimbal_analyze/data/adapters/klin_log_field_mapper_v2/field_mapper.py:17) — временная ветка совместимости, используемая в [`AnalysisWorker`](../klinlog_gui/analysis_worker.py:19) для поддержки части сценариев KlinLog.

Важно: они выглядят как конкуренты, потому что обе формируют каноническое представление KlinLog, но на практике это разные архитектурные подходы. [`FieldMapperV3`](../gimbal_analyze/data/synchronization/field_mapper_v3.py:19) — конфигурируемый общий mapper на базе [`FieldMapperV2`](../gimbal_analyze/data/synchronization/field_mapper_v2.py:18), а [`KlinLogFieldMapper`](../gimbal_analyze/data/adapters/klin_log_field_mapper_v2/field_mapper.py:17) — KlinLog-специализированный pipeline с фильтрацией по `message_id`, переименованием и масштабированием по уровням. При этом в GUI они пересекаются по результату, и именно это создаёт риск двойного преобразования.

Остальные реализации следует считать legacy / backup и не использовать в GUI без явного перевода:

- [`field_mapper.py`](../gimbal_analyze/data/synchronization/field_mapper.py:13)
- [`field_mapper_v2.py`](../gimbal_analyze/data/synchronization/field_mapper_v2.py:18)

Цель рефакторинга — оставить одну основную цепочку выбора mapper-а в GUI, а все неиспользуемые версии переводить в backup-слой с именем вида `*_backup_<date>.py` перед удалением или долгим отключением.

### 5.2 Дублирующие валидаторы

По текущему runtime-анализу в `klinlog_gui` активен один валидатор: [`DataQualityValidator`](../gimbal_analyze/analysis/quality_validator.py:17). Он используется в [`AnalysisIntegrator`](../gimbal_analyze/analysis/integrator.py:52-54,119-123) и в [`KlinLogDataProcessor`](../gimbal_analyze/data/adapters/klin_log_data_processor.py:12,156-162).

Версии из [`quality_validator_v2`](../gimbal_analyze/analysis/quality_validator_v2/__init__.py:7-15) выглядят как модульная эволюция, но по текущему анализу они используются в основном в тестах, утилитах и отдельных сценариях, а не как основной GUI/runtime-путь. Поэтому здесь ситуация отличается от mapper-слоя: валидаторы не конкурируют как равноправные runtime-ветки, а представляют собой активную основную реализацию плюс устаревший/запасной набор v2.

Следовательно, для рефакторинга нужно:

- закрепить [`DataQualityValidator`](../gimbal_analyze/analysis/quality_validator.py:17) как основной runtime-валидатор для GUI и analysis pipeline;
- остальные реализации из `quality_validator_v2` пометить как backup/deprecated, если они не входят в целевой runtime-путь;
- при отключении старых файлов использовать именование вида `*_backup_<date>.py`, чтобы сохранить историю и не ломать зависимые сценарии сразу.

### 5.3 Повторный маппинг в integrator

В [`integrator.py`](../gimbal_analyze/analysis/integrator.py:270) нужно убрать ситуацию, когда данные уже были преобразованы, но затем ещё раз прогоняются через mapper на уровне конкретного анализа.

## 6. Рекомендуемая целевая модель данных

### 6.1 Слои данных

#### Raw layer

Содержит поля прямо из KlinLog:
- `tracker_offset_x`
- `tracker_offset_y`
- `tracker_state`
- `target_angle_yaw`
- `target_angle_pitch`
- `roll_pwm`, `pitch_pwm`, `yaw_pwm`, `gas_pwm`
- `stretcher_output`, `integral_output`, `prop_output`, `diff_output`, `sum_output`
- `uav_roll`, `uav_pitch`, `uav_yaw`, `uav_airspeed`, `uav_alt`

#### Canonical layer

Содержит нормализованные поля для анализа:
- `tracking_error_yaw`
- `tracking_error_pitch`
- `tracking_state`
- `pwm_roll`
- `pwm_pitch`
- `pwm_yaw`
- `pwm_throttle`
- `forcing_sum`
- `forcing_prop`
- `forcing_diff`
- `uav_attitude_*`
- `uav_environment_*`

#### Derived layer

Содержит вычисленные поля:
- RMS, SNR, lag, stability index
- loss rate
- settling time
- overshoot
- miss distance
- readiness score

#### Fallback layer

Используется только если native/derived значения невозможны.

### 6.2 Правила для fallback

Fallback должен:
- быть явно помечен;
- снижать confidence;
- не маскироваться под полноценные данные;
- не использоваться как равнозначный raw/native input.

## 7. Рефакторинг по модулям

### 7.1 [`KlinLogAdapterV3R`](../gimbal_analyze/data/adapters/klin_log_adapter_v3/klin_log_adapter_v3_r.py:1)

Что проверить и улучшить:
- возвращает ли adapter уже canonical columns или только raw columns;
- где именно применяются scale и filtering;
- не теряется ли provenance после загрузки;
- не дублируется ли поиск `messages.xml`.

Цель:
- сделать adapter максимально тонким;
- пусть он загружает и структурирует, но не решает задачи уровня анализа.

### 7.2 [`FieldMapperV3`](../gimbal_analyze/data/synchronization/field_mapper_v3.py:19)

Что нужно оформить:
- список canonical names;
- список raw aliases;
- правила для KlinLog;
- правила для совместимости;
- точную семантику `map_fields()` и `map_for_level()`.

Цель:
- один понятный mapper для всего пайплайна;
- минимизация скрытых преобразований;
- прозрачный output schema.

### 7.3 Валидатор

Валидатор должен быть разделён на компоненты:
- `FieldCoverageValidator`
- `FieldSemanticsValidator`
- `TemporalValidator`
- `QualityValidator`
- `LevelReadinessValidator`

Цель:
- давать результат по каждому уровню;
- использовать registry;
- возвращать не только pass/fail, но и причину деградации.

### 7.4 [`AnalysisIntegrator`](../gimbal_analyze/analysis/integrator.py:77)

Что нужно изменить:
- убрать повторный маппинг;
- вынести `preprocess` в отдельный stage with clear contract;
- хранить metadata о применённых преобразованиях;
- использовать canonical schema перед запуском уровней.

Цель:
- сделать интегратор оркестратором, а не местом скрытой логики преобразований.

### 7.5 Уровни [`level1.py`](../gimbal_analyze/analysis/level1.py:19)-[`level6.py`](../gimbal_analyze/analysis/level6.py:27)

#### L1

Сделать базовым уровнем оценки трекинга:
- ошибка по offset;
- loss rate;
- stability index;
- jitter;
- SNR/smoothness как derived metrics.

#### L2

Оставить PWM и стабильность управления:
- saturation;
- jitter;
- stability;
- dynamics.

#### L3

Сделать уровнем переходных и форсирующих режимов:
- forcing components;
- response quality;
- резонанс/возмущения.

#### L4

Сделать уровнем terminal guidance:
- correlation;
- LOS speed;
- detection stability;
- geometry.

#### L5

Сократить до подтверждённых метрик баллистической коррекции:
- не выдумывать поля без источника;
- использовать только подтверждённые compensation inputs;
- остальное переводить в fallback/derived with low confidence.

#### L6

Сделать агрегатором готовности:
- сводить результаты L1-L5;
- учитывать attack_state;
- не вводить лишнюю независимую физику, если для неё нет опоры в данных.

## 8. Приоритеты рефакторинга

### Этап 1. Зафиксировать фактическую схему данных

- описать raw поля KlinLog;
- описать canonical names;
- описать aliases;
- описать источники для каждого поля.

### Этап 2. Нормализовать mapper

- оставить единую реализацию;
- убрать скрытую конкуренцию;
- встроить provenance.

### Этап 3. Объединить валидатор

- убрать разрозненные версии;
- сделать проверку readiness;
- встроить reporting по уровню.

### Этап 4. Упростить integrator

- убрать повторное преобразование;
- оставить один preprocess stage;
- передавать canonical data дальше без переписывания схемы.

### Этап 5. Подчистить уровни анализа

- перепривязать метрики к canonical schema;
- убрать заглушки там, где нет native данных;
- вводить fallback только явно.

## 9. Как использовать выводы из [`analysis_metrics_improvement_report_20260410.md`](analysis_metrics_improvement_report_20260410.md:1)

Из предыдущего документа сохраняем следующие выводы:

1. Метрики надо максимально привязывать к реальным полям из [`klinlog_messages.json`](../gimbal_analyze/analysis/quality_validator_v2/klinlog_messages.json:1).
2. L1 и L4 являются ключевыми для quality and tracking interpretation.
3. L5 следует упростить и сделать осторожнее.
4. L6 должен быть интегральным показателем, а не отдельной новой физической моделью.
5. Лучший путь для production v1 — не переписывать систему, а очистить контракт данных и убрать дублирование.

Этот документ развивает именно эти выводы в виде очищенной архитектуры.

## 10. Mermaid-схема целевого потока

```mermaid
flowchart TD
    A[Raw KlinLog bin] --> B[KlinLogAdapterV3R]
    B --> C[Field Registry]
    C --> D[FieldMapperV3]
    D --> E[Single Validator]
    E --> F[Canonical DataFrame]
    F --> G[AnalysisIntegrator]
    G --> H[L1]
    G --> I[L2]
    G --> J[L3]
    G --> K[L4]
    G --> L[L5]
    G --> M[L6]
    H --> N[Report]
    I --> N
    J --> N
    K --> N
    L --> N
    M --> N
```

## 11. Риски, если не рефакторить

- дальнейшее расхождение между GUI и analysis pipeline;
- рост числа несовместимых представлений полей;
- ложная уверенность в метриках из-за fallback значений;
- сложность добавления новых сообщений из `messages.xml`;
- увеличение стоимости поддержки и тестирования.

## 12. Итог

Для production v1 наиболее рациональная стратегия такая:

1. закрепить текущую новую цепочку через [`KlinLogAdapterV3R`](../gimbal_analyze/data/adapters/klin_log_adapter_v3/klin_log_adapter_v3_r.py:1) и [`FieldMapperV3`](../gimbal_analyze/data/synchronization/field_mapper_v3.py:19);
2. ввести единый registry полей и единый validator;
3. убрать повторный маппинг из [`integrator.py`](../gimbal_analyze/analysis/integrator.py:77);
4. перепривязать уровни к canonical schema;
5. оставить fallback только как явный degraded mode.

Это создаст более чистую, объяснимую и поддерживаемую архитектуру без полной переписи системы.

## 13. Восстановление недостающих уровней в итоговом анализе

### 13.1 Проблема

Сейчас [`DataAvailabilityDetector`](../gimbal_analyze/analysis/availability_detector.py:15) и адаптивные анализаторы в [`adaptive_analyzer.py`](../gimbal_analyze/analysis/adaptive_analyzer.py:21) используют разные модели доступа к данным. Из-за этого уровень может быть доступен на стадии проверки, но не попасть в итоговый [`AnalysisResult`](../gimbal_analyze/analysis/base_analyzer.py:123), если анализатор вернул частичный или слабый результат.

### 13.2 Цель

Вернуть в отчёт все уровни, которые:
- либо доступны для полноценного анализа;
- либо доступны в degraded/partial режиме;
- либо должны быть явно показаны как skipped, а не исчезать.

### 13.3 Решение

1. В [`AnalysisIntegrator.analyze_all()`](../gimbal_analyze/analysis/integrator.py:380) ввести явные статусы:
   - `available_levels`
   - `analyzed_levels`
   - `partial_levels`
   - `skipped_levels`
2. В [`AdaptiveAnalyzer.create_partial_result()`](../gimbal_analyze/analysis/adaptive_analyzer.py:229) помечать partial-анализ через `metadata['partial_analysis'] = True`.
3. В [`AnalysisIntegrator.generate_comprehensive_report()`](../gimbal_analyze/analysis/integrator.py:626) выводить отдельные секции для full / partial / skipped уровней.
4. Для уровней, у которых есть хотя бы часть метрик, всегда возвращать structured [`LevelResult`](../gimbal_analyze/analysis/base_analyzer.py:42), а не терять уровень из отчёта.
5. Согласовать [`DataAvailabilityDetector.REQUIRED_FIELDS`](../gimbal_analyze/analysis/availability_detector.py:19) с [`config/metric_config_klinlog.yaml`](../config/metric_config_klinlog.yaml:8), чтобы availability и metric coverage говорили об одном и том же.

### 13.4 Порядок реализации

- Шаг 1: добавить статусы уровней в метаданные результата.
- Шаг 2: изменить reduced/analyze flow так, чтобы partial results всегда попадали в итог.
- Шаг 3: обновить отчёт, чтобы он показывал разницу между available, analyzed и skipped.
- Шаг 4: после этого точечно поднимать покрытие L1-L6 по метрикам.

### 13.5 Критерий успеха

После изменений проверка доступности может показывать частичное покрытие, но отчёт обязан явно отражать:
- какие уровни доступны;
- какие уровни проанализированы;
- какие уровни были деградированы;
- какие уровни пропущены.

### 13.6 Диагностика L6: контракт данных и семантика

Для точечной диагностики провала L6 нужно строить таблицу для каждого поля вида:
- `поле`
- `есть/нет`
- `dtype`
- `диапазон`
- `используется ли L6-анализатором`
- `используется ли L6-конфигом`

Проверку выполнять отдельно для двух стадий пайплайна:
1. после [`KlinLogFieldMapper`](../gimbal_analyze/data/adapters/klin_log_field_mapper_v2/field_mapper.py:53)
2. после [`calculate_missing_fields()`](../gimbal_analyze/analysis/level6.py:132)

### 13.7 Подробный статус по уровням L1-L6

#### L1
- [`l1_imu_stability_yaw`](../config/metric_config_klinlog.yaml:36) и остальные IMU-метрики теперь должны оцениваться с учётом wrap-around/unwrap, иначе `std()` даёт ложные пики.
- Для L1 требуется дополнительно проверить согласованность `imu_angle_yaw` с источником и диапазоном после маппинга.

#### L2
- [`Level2ControlAnalyzer`](../gimbal_analyze/analysis/level2.py:18) теперь явно применяет circular-aware предобработку для angle-like полей перед расчётом динамики PWM.
- [`l2_tracking_error_yaw`](../config/metric_config_klinlog.yaml:63) и [`l2_tracking_error_pitch`](../config/metric_config_klinlog.yaml:49) по-прежнему требуют отдельной валидации на переходы через 180/360°, но runtime-контур уже не полагается на случайные fallback-ветки.

#### L3
- [`Level3BoundaryAnalyzer`](../gimbal_analyze/analysis/level3.py:28) использует LOS/gyro/vibration метрики; LOS-составляющая может быть искажена, если входные углы не развёрнуты.
- `max_los_rate` и вибрационные пики нужно сверять с реальным диапазоном и частотой дискретизации.

#### L4
- [`Level4TrackingAnalyzer`](../gimbal_analyze/analysis/level4.py:19) теперь нормализует `target_angle_*`, `tracking_error_*`, `error_*` и `tracker_offset_*` до расчёта метрик.
- [`l4_control_smoothness_yaw`](../config/metric_config_klinlog.yaml:211) и связанные PWM/geometry метрики зависят от корректности `tracker_offset_x/y` и производных ошибок.
- Нужно проверить, что `los_rate` считается только по общим индексам и не повторно синтезируется из несогласованных срезов.

#### L5
- Следует убрать не только случайность, но и проверить, не подставляются ли синтетические компенсации там, где уже есть реальные значения.
- `lead_angle`, `correction_accuracy` и поля компенсаций должны иметь прозрачный provenance.

#### L6
- [`l6_integrated_stability`](../config/metric_config_klinlog.yaml:438) опирается на IMU + UAV поля и должен использовать уже очищенные угловые значения.
- После нормализации контракта входов L6 нужно проверить, не смешиваются ли canonical и legacy поля в одном расчёте.

### 13.8 Зафиксированные изменения по расчёту углов и fallback-веток

В вычислительном контуре уже внедрены следующие изменения:
- в [`adaptive_analyzer.py`](../gimbal_analyze/analysis/adaptive_analyzer.py:295) угловые поля проходят через [`AngularJumpCorrector`](../gimbal_analyze/preprocessing/angular_jump_corrector.py:57) перед вычислением формул;
- в [`calculate_tracking_correlation_score()`](../gimbal_analyze/analysis/calculations.py:34) убрана случайность из ветки `tracker_state`;
- в [`fill_missing_ballistic_fields()`](../gimbal_analyze/analysis/calculations.py:250) случайные fallback-значения заменены на детерминированные;
- в [`Level6AttackReadinessAnalyzer`](../gimbal_analyze/analysis/level6.py:27) расширен контракт входных полей и добавлены legacy-алиасы.
- добавлены тесты [`tests/test_circular_aware_metrics.py`](../tests/test_circular_aware_metrics.py:1), которые подтверждают circular-aware поведение для L1/L2/L4 на wrap-around данных.

### 13.8 Результат проверки circular-aware метрик

Проверка тестом [`tests/test_circular_aware_metrics.py`](../tests/test_circular_aware_metrics.py:1) завершена успешно:
- `3 passed in 0.30s`
- подтверждено, что [`l1_imu_stability_yaw`](../config/metric_config_klinlog.yaml:36), [`l2_tracking_error_yaw`](../config/metric_config_klinlog.yaml:63), [`l2_tracking_error_combined`](../config/metric_config_klinlog.yaml:76) и [`l4_control_smoothness_yaw`](../config/metric_config_klinlog.yaml:212) больше не раздуваются на wrap-around в тестовом контуре.

### 13.8 Оставшиеся уровни для проверки

Следующими нужно проверить на те же классы проблем:
- [`l6_integrated_stability`](../config/metric_config_klinlog.yaml:438)

Цель диагностики L6 — фиксировать не только сырые или неверно масштабированные значения, но и расхождение семантики между [`Level6AttackReadinessAnalyzer`](../gimbal_analyze/analysis/level6.py:27) и [`config/metric_config_klinlog.yaml`](../config/metric_config_klinlog.yaml:372).

Анализ метрик plans/analysis_metrics_improvement_report_20260410.md