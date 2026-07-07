# Очищенная архитектура и план рефакторинга анализа KlinLog

Дата: 2026-04-13

Связанный предыдущий документ: [`plans/clean_architecture_and_refactor_plan_20260410.md`](clean_architecture_and_refactor_plan_20260410.md:1)

## 1. Цель документа

Этот документ фиксирует актуальное состояние работ по clean architecture и продолжает план из [`plans/clean_architecture_and_refactor_plan_20260410.md`](clean_architecture_and_refactor_plan_20260410.md:1).

Фокус:
- зафиксировать уже выполненные изменения;
- выделить следующий приоритетный этап рефакторинга;
- сохранить единый маршрут от данных KlinLog до уровней L1-L6;
- удержать принцип: детерминированные расчёты, circular-aware обработка углов, явный provenance для fallback-веток.

## 2. Что уже сделано

### 2.1 Provenance для метрик

В [`gimbal_analyze/analysis/base_analyzer.py`](../gimbal_analyze/analysis/base_analyzer.py:15) расширен [`MetricResult`](../gimbal_analyze/analysis/base_analyzer.py:15):
- добавлено поле `provenance_type`;
- добавлено поле `source_fields`;
- `create_metric()` и `create_metric_with_confidence()` теперь принимают provenance-параметры.

Это позволяет различать:
- `native` — метрика считается напрямую из поля;
- `derived` — метрика вычисляется из нескольких полей;
- `fallback` — метрика получена как деградированный режим и должна быть явно помечена.

### 2.2 L6 приведён к прозрачному контракту

В [`gimbal_analyze/analysis/level6.py`](../gimbal_analyze/analysis/level6.py:27) выполнены изменения:
- L6-метрики помечены происхождением `native/derived/fallback`;
- fallback-ветки теперь не выглядят как нормальные данные;
- отчёт L6 сохраняет traceability через `source_fields`.

Особенно важно:
- `miss distance` и вероятность поражения больше не маскируют недостаток данных;
- геометрия цели и влияние UAV теперь подписаны по источникам;
- интегральная готовность L6 остаётся агрегатором, а не новой физической моделью.

### 2.3 Отчёт integrator теперь показывает provenance

В [`gimbal_analyze/analysis/integrator.py`](../gimbal_analyze/analysis/integrator.py:652) обновлён генератор комплексного отчёта:
- по каждому уровню выводится сводка `provenance_type`;
- в критических метриках выводится тип происхождения;
- это помогает отделять качественные native/derived результаты от fallback.

### 2.4 Конфиг метрик получил явные заметки по provenance

В [`config/metric_config_klinlog.yaml`](../config/metric_config_klinlog.yaml:36) обновлены ключевые метрики:
- [`l1_imu_stability_yaw`](../config/metric_config_klinlog.yaml:36) — circular-aware и помечена как `native`;
- [`l2_tracking_error_yaw`](../config/metric_config_klinlog.yaml:66) и [`l2_tracking_error_combined`](../config/metric_config_klinlog.yaml:82) — помечены как `derived`;
- [`l4_control_smoothness_yaw`](../config/metric_config_klinlog.yaml:222) — circular-aware и `derived`;
- [`l6_integrated_stability`](../config/metric_config_klinlog.yaml:451) — отмечена как агрегатор `derived`.

### 2.5 Синтаксическая проверка пройдена

Проверка [`python -m py_compile`](../gimbal_analyze/analysis/base_analyzer.py:15) для изменённых Python-файлов завершилась успешно.

## 3. Текущее состояние архитектуры

Сейчас в системе уже есть важная база:
- `MetricResult` умеет хранить provenance;
- L6 перестал скрывать fallback-ветки;
- отчёт начал показывать источник данных;
- конфиг сигнализирует, какие метрики circular-aware, derived или native.

Это означает, что архитектурная линия постепенно переходит от «число как результат» к «число + происхождение + доверие».

## 4. Следующие этапы рефакторинга

### Этап 1. Распространить provenance на остальные уровни

Следующий шаг — не только L6, но и L1-L5 должны начать явно сообщать источник метрик.

Приоритет:
1. L1 — IMU и tracking stability;
2. L2 — tracking error / control error;
3. L4 — control smoothness / LOS-related метрики;
4. L5 — только подтверждённые ballistic/adaptive fields;
5. L3 — только там, где источники действительно определены.

### Этап 2. Утвердить единый контракт метрик

Нужно закрепить единый формат описания метрики:
- `name`
- `value`
- `threshold`
- `passed`
- `unit`
- `description`
- `provenance_type`
- `source_fields`
- при наличии — `confidence`

Цель: чтобы GUI, отчёты и диагностика читали один и тот же контракт без локальных трактовок.

### Этап 3. Доработать circular-aware слой

Текущая фиксация важна, но её надо завершить системно:
- убрать оставшиеся `std()` для циклических углов там, где wrap-around может исказить результат;
- унифицировать `unwrap` / `circular_std` / `circular_rmse`;
- ввести общий helper для угловых серий.

### Этап 4. Очистить L5 и стабилизировать L6

Для L5:
- оставить только подтверждённые поля;
- всё непроверенное переводить в explicit fallback или удалять из runtime-пути.

Для L6:
- оставить агрегатор готовности;
- не добавлять новую физику без источника;
- следить, чтобы canonical и legacy поля не смешивались в одном расчёте.

### Этап 5. Согласовать конфиг, валидатор и GUI

Нужно, чтобы:
- [`config/metric_config_klinlog.yaml`](../config/metric_config_klinlog.yaml:1) и runtime использовали одну семантику;
- валидатор показывал не только coverage, но и provenance/quality;
- GUI выводил provenance там, где это важно пользователю.

## 5. Приоритетная задача на следующий проход

Приоритет №1 на следующий цикл работ:

**распространить provenance и circular-aware-логику за пределы L6, начиная с L1/L2/L4, и затем довести L5 до режима только подтверждённых полей.**

Это даст:
- меньше ложных пиков на wrap-around;
- меньше скрытых fallback-веток;
- более честную интерпретацию метрик в отчётах;
- устойчивую базу для production v1.

## 6. Критерий успеха следующего этапа

Следующий этап можно считать завершённым, если:
- L1/L2/L4/L6 показывают provenance в отчёте;
- circular-aware логика применяется последовательно;
- fallback-поля всегда явно помечены;
- GUI и интегратор не расходятся по смыслу метрик;
- L5 не содержит не подтверждённых источников данных.

## 7. Итог

Работа уже вышла на уровень не точечных правок, а архитектурного закрепления качества данных и происхождения метрик.

Базовая задача следующего этапа: **сделать provenance и circular-aware обработку общим правилом для всей цепочки анализа, а не только для L6**.
