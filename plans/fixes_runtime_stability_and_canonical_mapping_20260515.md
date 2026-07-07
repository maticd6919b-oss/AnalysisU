# Фиксы runtime-стабильности, canonical-мэппинга и предупреждений

Дата: 2026-05-15

## Контекст

На этом этапе были исправлены основные проблемы в новом контуре анализа KlinLog, связанные с:
- некорректной семантикой latch-like булевых полей;
- расхождением угловых метрик из-за не-circular-aware формул;
- дублирующимися колонками после маппинга и расчётных стадий;
- предупреждениями pandas/numpy при обработке пустых и константных рядов;
- устойчивостью оценки доступности и качества данных.

## Что исправлено

### 1. Семантика latch-like полей и attack_state

- Зафиксирован контракт, что `attack_state` и похожие latch-like поля нормализуются на parser-level.
- Для `attack_state` сохранена семантика удержания состояния до следующего `0`.
- Сегментация атак теперь идёт после нормализации, а не вместо неё.

### 2. Угловые метрики и формулы

В [`gimbal_analyze/config/data/metric_config_klinlog.yaml`](../gimbal_analyze/config/data/metric_config_klinlog.yaml) приведены в порядок формулы:
- `l1_imu_stability_roll` → `circular_std(imu_angle_roll)`
- `l1_imu_stability_pitch` → `circular_std(imu_angle_pitch)`
- `l1_imu_stability_yaw` → circular-aware вариант
- `l2_control_error_roll` / `pitch` / `yaw` → circular-aware `angle_residual(...)`

Это устранило абсурдные значения, которые ранее получались из обычного `std()` и линейной ошибки на циклических углах.

### 3. Защита от дублирующихся колонок

Добавлены защитные меры:
- в [`gimbal_analyze/data/parsers/klin_log_parser_v4.py`](../gimbal_analyze/data/parsers/klin_log_parser_v4.py) итоговый wide-`DataFrame` собирается пакетно через `pd.concat(...)`, а не множеством поштучных присваиваний;
- в [`gimbal_analyze/analysis/integrator.py`](../gimbal_analyze/analysis/integrator.py) добавлено удаление дублей после:
  - [`KlinLogDataProcessor`](../gimbal_analyze/analysis/integrator.py:376),
  - [`KlinLogFieldMapper`](../gimbal_analyze/analysis/integrator.py:396),
  - [`FieldMapperV3`](../gimbal_analyze/analysis/integrator.py:411),
  - [`calculate_missing_fields()`](../gimbal_analyze/analysis/integrator.py:446).
- В [`gimbal_analyze/analysis/calculations.py`](../gimbal_analyze/analysis/calculations.py) нормализация PWM и вычисление недостающих полей стали устойчивее к дублирующимся столбцам.

### 4. Подавление warning-ов и устойчивость расчётов

- В [`gimbal_analyze/analysis/calculations.py`](../gimbal_analyze/analysis/calculations.py) безопасно считается mean только по finite-значениям для `los_rate` и `forcing_ratio_*`.
- В [`gimbal_analyze/analysis/quality_validator.py`](../gimbal_analyze/analysis/quality_validator.py) и [`gimbal_analyze/analysis/quality_validator_v2/field_validator.py`](../gimbal_analyze/analysis/quality_validator_v2/field_validator.py) добавлена защита от вызова `zscore()` на константных рядах и включён `nan_policy='omit'`.

### 5. Устойчивость оценки доступности данных

- В [`gimbal_analyze/analysis/availability_detector.py`](../gimbal_analyze/analysis/availability_detector.py) добавлена обработка дублирующихся колонок и корректный расчёт качества на очищенном DataFrame.
- `availability_summary` и `data_suitability` стали более стабильными для runtime-пути.

## Проверка

Проверены и пройдены на реальном логе:
- [`tests/test_real_log_architecture_pipeline.py::test_real_log_attack_pipeline_contracts`](../tests/test_real_log_architecture_pipeline.py)
- [`tests/test_report_regression_real_log.py`](../tests/test_report_regression_real_log.py)

## Результат

- Корректность анализа сохранена.
- Основные runtime-баги закрыты.
- Предупреждения и шум в логах уменьшены.
- Canonical-путь данных стал устойчивее к конфликтам маппинга и дубликатам столбцов.

## Следующий этап

После завершения блока bugfixes логично переходить к:
1. оптимизации;
2. реализации анализа режима сопровождения по аналогии с режимом атаки;
3. последующему рефакторингу в сторону `MetricEngine`.
