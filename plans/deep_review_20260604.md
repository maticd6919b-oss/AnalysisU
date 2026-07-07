# Глубокий обзор проекта GimbalAnalyze

Дата: 2026-06-04

## 1. Краткая справка

**GimbalAnalyze** — система анализа бинарных логов гиростабилизатора БПЛА формата KlinLog с шестиуровневой моделью метрик (L1–L6) и графическим интерфейсом (`klinlog_gui`). Проект находится в состоянии подготовки к препродакшену.

### Количественные показатели

| Показатель | Значение |
|---|---|
| Файлов Python (проект) | 265 |
| Строк Python | 73 299 |
| Строк YAML-конфигов | 3 038 |
| Тестовых файлов (`test_*.py`) | 85 |
| Строк тестов | 19 670 |
| Плановых документов (`plans/*.md`) | 94 |
| Ядро (`gimbal_analyze/`) | 116 файлов, 39 057 строк |
| GUI (`klinlog_gui/`) | 18 файлов, 6 917 строк |

---

## 2. Архитектура

### 2.1. Производственный конвейер данных

```
Сырой бинарный лог (.bin)
  → KlinLogParserV4 (парсинг сообщений, forward-fill latch-полей)
  → KlinLogAdapterV3R (нормализация, сборка wide DataFrame)
  → FieldMapperV3 (маппинг имён KlinLog → канонические поля)
  → TimeNormalizer (приведение к единой временной шкале)
  → KlinLogDataProcessor / calculate_missing_fields() (производные поля)
  → DataAvailabilityDetector + DataQualityValidator (оценка пригодности)
  → AttackSegmenter / TrackingSegmenter (сегментация эпизодов)
  → Per-episode анализ L1–L6
  → RobustAggregator (median, worst_case, trimmed_mean, duration_weighted)
  → Отчёт (HTML) + GUI (PyQt5)
```

### 2.2. Шестиуровневая модель метрик

| Уровень | Название | Назначение | Ключевые поля |
|---|---|---|---|
| **L1** | САУ | Стабильность IMU, ошибка наведения, потеря цели | `imu_angle_*`, `tracker_offset_*`, `tracker_state` |
| **L2** | Управление | Точность наведения, PWM-метрики, корреляция | `roll_pwm`, `pitch_pwm`, `yaw_pwm`, `target_angle_*` |
| **L3** | Форсинг и датчики | Режимы форсинга, гироскоп/акселерометр | `KLIN_FORSING_*`, `GYRO_DATA_*`, `ACC_DATA_*` |
| **L4** | Управляющие сигналы | Ошибка LOS, плавность управления, PWM-вариация | `TRACKER_OFFSET_ANGLES`, `GIMBAL_CONTROL` |
| **L5** | Состояние системы | Процент атаки, скорость БПЛА, высота | `attack_state`, `uav_airspeed`, `uav_alt` |
| **L6** | Интегральная оценка | CEP, P_hit, готовность к атаке | Агрегация L1–L5 + `attack_state` |

### 2.3. Две парадигмы анализа

| Парадигма | Поле сегментации | Семантика поля | Сегментатор |
|---|---|---|---|
| **attack** | `attack_state` | Latch-like: удержание 1 до следующего 0 | `AttackSegmenter` |
| **tracking** | `tracking_status` | Latch-like (основной), fallback на `tracker_state` | `TrackingSegmenter` |

Обе парадигмы используют единый эпизодный конвейер: нормализация → сегментация → per-episode анализ → робастная агрегация.

### 2.4. Два вычислительных контура

| Контур | Источник метрик | Где используется |
|---|---|---|
| **Standard (legacy)** | Hardcoded в `level1.py`–`level6.py` | Режим `standard` |
| **Adaptive (declarative)** | YAML-конфиг `metric_config_klinlog.yaml` + `AdaptiveAnalyzer` | Режим `adaptive` |
| **MetricEngine** | YAML-конфиг + `FunctionRegistry` (без `eval`) | Точечно в standard, шире в adaptive, целевой для всех |

Дуализм standard/adaptive — ключевой архитектурный долг: при разных режимах используются разные формулы, что даёт разные наборы метрик.

---

## 3. Текущее состояние (на 2026-06-04)

### 3.1. Что реализовано и стабилизировано

#### Данные и парсинг
- `KlinLogParserV4` — парсинг бинарных логов, сборка wide DataFrame через `pd.concat` (защита от дублей колонок).
- Forward-fill latch-like полей (`attack_state`) на уровне парсера.
- `tracking_status` и `tracker_state` выровнены как симметричные alias-колонки.
- `FieldMapperV3` с YAML-конфигом и fallback-хардкодом маппинга.
- `TimeNormalizer` — эвристическое определение формата времени.

#### Анализ
- `MetricEngine` (915 строк) — безопасный декларативный движок с `FunctionRegistry` (без `eval`).
  - Поддерживает: `std`, `mean`, `circular_std`, `circular_rmse`, `count_transitions`, `weighted_score`, `rolling_std_mean`, `derivative_std`, `pairwise_abs_correlation`, `transition_rate`, `mean_abs_diff`, `saturation_ratio` и др.
  - Безопасный AST-парсер выражений, совместим с `MetricResult`/`LevelResult`.
- `AttackSegmenter` (193 строки) — сегментация по `attack_state`, `AttackEpisode`, `AttackAggregationResult`.
- `TrackingSegmenter` (113 строк) — наследует `AttackSegmenter`, основной путь по `tracking_status`, fallback на `tracker_state`/`tracking_correlation_score`.
- `AdaptiveAnalyzer` — читает метрики из YAML, circular-aware preprocessing углов, normalise latch-полей.
- Provenance-система: `native` / `derived` / `fallback` с `source_fields`.
- `DataAvailabilityDetector` и `DataQualityValidator` — оценка пригодности данных до анализа.
- Защита от дубликатов метрик в GUI через `BaseAnalyzer.create_level_result()`.

#### Метрики
- **L1**: Базовое legacy-ядро по PWM-метрикам здорово. Безопасные и часть опасных хвостов L2 переведены в декларативный контур.
- **L2**: PWM-корреляционная динамика закрыта с сохранением спектрального fallback.
- **L3**: Стабилен.
- **L4**: Исправлен семантический дефект LOS error (bounded angular error вместо `unwrap`). `l4_forcing_total` переведён в декларативный путь.
- **L5**: `l5_attack_transitions` и `l5_uav_speed_variation` переведены в декларативный путь. Исправлена передача `sample_rate`.
- **L6**: CEP и P_hit реализованы, работает как агрегатор L1–L5.

#### Режимы анализа
- `standard` — основной стабильный путь, максимально legacy-совместимый, с точечным MetricEngine.
- `adaptive` — отдельная стратегия с `adaptive_analyzers`, возвращает компактный набор метрик.
- `shadow_compare` — стандартный verdict + параллельное сравнение legacy и декларативного контура, результаты и дельты в metadata.
- Переключатель режимов в GUI (standard/adaptive/shadow_compare) через `RuntimeConfig`.

#### GUI (klinlog_gui)
- Вкладки: Анализ, Данные, Визуализация, Диагностика, Jump Correction, Отчёты, Настройки.
- Асинхронная загрузка логов через `LogLoaderWorker`.
- Сохранение результатов анализа в CSV из GUI.
- Встроенная справка.

#### Тестирование
- 85 тестовых файлов, 19 670 строк тестов.
- Real-log regression: `test_metric_engine.py`, `test_shadow_compare_migration.py`, `test_shadow_compare_contract.py`, `test_integrator_report_alignment_real_log.py`.
- Контрактные тесты архитектуры: `test_architecture_contracts.py`.
- Тесты на реальном логе `gimbal_bak_2.bin`.

### 3.2. Инструментально подтверждённые выводы (из сравнения current vs legacy)

1. **L2**: базовое legacy-ядро PWM здорово; безопасные хвосты в декларативном контуре без регресса.
2. **L4**: найден и исправлен дефект LOS error (выбор source field, bounded angular error вместо unwrap).
3. **L1**: исправлены legacy-расхождения по средним ошибкам yaw/pitch; прямой расчёт вместо промежуточного декларативного.
4. **L5**: исправлена передача `sample_rate`; декларативные метрики больше не падают.
5. Дубли метрик в GUI (`Ошибка слежения`) устранены через системную дедупликацию.

---

## 4. Ключевой технический долг

### 4.1. Дуализм анализаторов (standard vs adaptive)

**Проблема**: Два параллельных вычислительных пути с разными формулами и разным output contract. `adaptive` показывает меньше метрик не из-за GUI-фильтра, а потому что `adaptive_analyzers` возвращают другой `LevelResult.metrics`.

**Целевое состояние**: MetricEngine как единое ядро; standard и adaptive — разные политики оркестрации поверх общего ядра.

### 4.2. Наследование FieldMapperV3 от FieldMapperV2

`FieldMapperV3(FieldMapperV2)` — наследование от устаревшей версии создаёт ненужную связанность. V3 уже имеет собственный YAML-конфиг и fallback-хардкод.

### 4.3. Дублирование конфигураций

Две директории: `config/` (пустая) и `gimbal_analyze/config/` (фактическая). Требуется консолидация.

### 4.4. Неполный охват provenance

Provenance реализован через `create_metric_result()` в adaptive_analyzer, но не все уровни стандартных анализаторов его используют.

### 4.5. L1 и устаревшие поля

`Level1Analyzer` всё ещё содержит логику, завязанную на `epsilon_raw`, `epsilon_filtered` и другие поля, отсутствующие в KlinLog нативно. Предупреждения подавлены, но код остаётся.

### 4.6. TimeNormalizer и эвристики

Определение формата времени по диапазону значений — временное решение, требующее замены на метаданные о единицах времени.

### 4.7. Legacy-код (~50 файлов)

Устаревшие модули, backup-файлы, дубликаты — требуют зачистки (см. `plans/legacy_cleanup_for_preprod_20260417.md`).

### 4.8. Отчёт — «плоский»

Текущий отчёт перечисляет уровни и метрики, но не объясняет, как эпизоды и L6-метрики приводят к итоговому verdict. Не хватает: executive summary, per-episode ranking, provenance для проблемных метрик, интерпретации FAIL.

### 4.9. Различие output contract standard vs adaptive

В долгосрочной схеме оба режима должны опираться на один MetricEngine, различаясь только политикой выбора/агрегации метрик.

---

## 5. Направления развития (из дорожной карты)

| Направление | Приоритет | Статус |
|---|---|---|
| **MetricEngine** — единый декларативный движок | Высокий | Частично реализован, активная миграция |
| **Визуализация** — интерактивные графики | Высокий | Базовая реализация есть, требуется доработка |
| **ArduPilot** — адаптер для `.bin` логов | Средний | Не начат |
| **Плагинная архитектура** — расширение без правки ядра | Средний | Не начата |
| **Сервисная архитектура** — REST/gRPC API | Низкий | Не начата |
| **Облачное хранилище** — S3-выгрузка артефактов | Низкий | Не начато |

---

## 6. Текущий фокус и рекомендуемые шаги

### 6.1. Ближайшие шаги (на основе актуализации от 2026-06-04)

1. **Завершить trust map по оставшимся уровням**: для каждой legacy-метрики зафиксировать статус `совпадает / расходится / current-only / legacy-only`.

2. **Разделить внутри score**: legacy-совместимое ядро метрик и current-only диагностические/расширяющие метрики.

3. **Зачистка остаточного legacy-кода**: пройти L2, L4, L5 — отметить ветки, ставшие только fallback. Удалить мёртвый код там, где MetricEngine полностью покрывает метрику.

4. **Усиление shadow_compare**: тесты на `configured_metrics`, маркировку fallback, per-level summary после миграции.

5. **Нормализация имён метрик**: развести внутренний `metric_id` и отображаемое `display_name`.

6. **Подготовка расширенного GUI-экспорта**: не только видимая таблица, но и `metric_id`, `provenance_type`, `source_fields`, `analysis_status`.

7. **Постепенная унификация standard и adaptive** через единый MetricEngine.

### 6.2. Среднесрочные шаги

1. Завершить миграцию всех метрик в MetricEngine (L2, L4, L5 — оставшиеся кандидаты).
2. Убрать дуализм анализаторов.
3. Консолидировать конфигурации.
4. Улучшить отчёт: executive summary, per-episode ranking, provenance.
5. Добавить интерактивные графики временных рядов метрик.

---

## 7. Ключевые файлы проекта

### Ядро анализа
| Файл | Строк | Назначение |
|---|---|---|
| `gimbal_analyze/analysis/integrator.py` | 1868 | Оркестрация анализа, ReducedAnalyze, оба контура |
| `gimbal_analyze/analysis/metric_engine.py` | 915 | Декларативный движок метрик, FunctionRegistry |
| `gimbal_analyze/analysis/adaptive_analyzer.py` | ~2000+ | Адаптивные анализаторы L1–L6 из YAML |
| `gimbal_analyze/analysis/level1.py` | 974 | Стандартный L1 (САУ) |
| `gimbal_analyze/analysis/level2.py` | ~500 | Стандартный L2 (управление) |
| `gimbal_analyze/analysis/level6.py` | 284 | Стандартный L6 (агрегация готовности) |
| `gimbal_analyze/analysis/attack_segmenter.py` | 193 | Сегментация эпизодов атаки |
| `gimbal_analyze/analysis/tracking_segmenter.py` | 113 | Сегментация эпизодов сопровождения |
| `gimbal_analyze/analysis/base_analyzer.py` | 412 | Базовые классы MetricResult, LevelResult |

### Данные
| Файл | Назначение |
|---|---|
| `gimbal_analyze/data/parsers/klin_log_parser_v4.py` | Парсинг бинарных логов KlinLog |
| `gimbal_analyze/data/adapters/klin_log_adapter_v3/` | Основной адаптер KlinLog V3R |
| `gimbal_analyze/data/adapters/klin_log_data_processor.py` | Процессор данных KlinLog |
| `gimbal_analyze/data/synchronization/field_mapper_v3.py` | Маппинг полей V3 |
| `gimbal_analyze/data/synchronization/time_normalizer.py` | Нормализация времени |

### Конфигурация
| Файл | Назначение |
|---|---|
| `gimbal_analyze/config/data/metric_config_klinlog.yaml` | Декларативное описание метрик (~1893 строки) |
| `gimbal_analyze/config/runtime_config.py` | Runtime-настройки (режим анализа и др.) |
| `gimbal_analyze/config/runtime_config.yaml` | YAML runtime-конфигурации |
| `gimbal_analyze/config/hardware_config.yaml` | Аппаратные параметры (FOV и др.) |

### GUI
| Файл | Строк | Назначение |
|---|---|---|
| `klinlog_gui/main_window.py` | 437 | Главное окно, загрузка логов |
| `klinlog_gui/analysis_tab.py` | ~500+ | Вкладка анализа, переключатель режимов |
| `klinlog_gui/analysis_worker.py` | ~200+ | Фоновый поток анализа |

### Ключевые тесты
| Файл | Назначение |
|---|---|
| `tests/test_shadow_compare_migration.py` | Миграция метрик: сравнение legacy vs MetricEngine |
| `tests/test_shadow_compare_contract.py` | Контракт shadow_compare |
| `tests/test_metric_engine.py` | Тесты MetricEngine |
| `tests/test_integrator_report_alignment_real_log.py` | Real-log выравнивание интегратора и отчёта |
| `tests/test_real_log_architecture_pipeline.py` | Архитектурные контракты на реальном логе |
| `tests/test_architecture_contracts.py` | Контракты архитектуры |
| `tests/test_attack_segmenter.py` | Тесты сегментации атак |

---

## 8. Итоговая оценка

Проект прошёл значительный путь от исследовательского прототипа к структурированной системе с шестиуровневой аналитикой, эпизодным анализом, декларативным движком метрик и графическим интерфейсом. Ключевые архитектурные решения (MetricEngine, shadow_compare, эпизодная архитектура, provenance) уже внедрены и подтверждены на реальных логах.

Основной фронт работ сейчас — **завершение миграции на MetricEngine** как единое вычислительное ядро, **зачистка дуализма** standard/adaptive анализаторов и **улучшение отчёта и визуализации**. После этого проект будет готов к добавлению новых форматов логов (ArduPilot), плагинной архитектуры и сервисного слоя.
