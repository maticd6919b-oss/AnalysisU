# GimbalAnalyze

Система анализа полётных логов БПЛА, которая превращает сырую телеметрию в **понятную оценку боевой готовности**: от стабильности наведения (L1) до кругового вероятного отклонения в метрах (L6) и вероятности поражения цели.

**Что умеет:**
- Автоматически масштабировать сырые данные Simple BGC → физические единицы
- Вычислять CEP по хвосту (финальная фаза атаки) и P_hit по Рэлею
- Работать в трёх режимах: `metric_engine` (основной), `legacy`, `shadow_compare`
- Декларативно задавать метрики в YAML — без правки кода
- Разделять score-метрики (`[S]`) и diagnostic (`[D]`) — diagnostic не влияет на скор
- Сегментировать лог на эпизоды атаки и агрегировать результаты робастно (trimmed mean)

**Скоры** (`gimbal_bak_2.bin`, attack, FieldMapperV3): L1=67%, L2=70%, L3=62%, L4=82%, L5=86%, L6=62%, **Robust=68%**

## Текущий статус (2026-07-06)

- **MetricEngine** — основное вычислительное ядро (YAML-декларативные метрики, 576 метрик на 6 эпизодах)
- **FieldMapperV3** — единственный маппер полей (rename + scale + unmapped pass-through)
- **Консолидация мапперов завершена** — KlinLogFieldMapper V1/V2 удалены, FieldMapperV3 primary
- **Режимы анализа:** `metric_engine` (ME primary), `legacy` (hardcoded), `shadow_compare` (диагностика)
- **Скоры** (`gimbal_bak_2.bin`, attack): L1=67%, L2=70%, L3=62%, L4=82%, L5=86%, L6=62%, **Robust=68%**
- **Тесты:** 81 passed, 2 skipped, 0 failures (без GUI); GUI-тесты — в графической среде

## Быстрый старт

```bash
# Установка
pip install -r requirements.txt

# Запуск GUI
python run_klinlog_gui.py

# Тесты (ключевые)
python -m pytest tests/test_metric_contract.py tests/test_architecture_contracts.py tests/test_shadow_compare_migration.py -v

# Все тесты
python -m pytest tests/ -q
```

## Архитектура

```
Бинарный лог (.bin)
  → KlinLogParserV4
  → KlinLogAdapterV3R
  → FieldMapperV3 (rename + scale + unmapped)
  → KlinLogDataProcessor
  → AnalysisIntegrator
    ├── AttackSegmenter / TrackingSegmenter
    ├── MetricEngine (YAML-декларативный)
    └── L1-L6 анализаторы (legacy fallback)
  → Отчёт + GUI (PyQt5)
```

## Ключевые файлы

| Файл | Назначение |
|---|---|
| `gimbal_analyze/analysis/integrator.py` | Оркестрация анализа, `_enrich_with_metric_engine()` |
| `gimbal_analyze/analysis/metric_engine.py` | Декларативный движок метрик, FunctionRegistry |
| `gimbal_analyze/config/data/metric_config_klinlog.yaml` | Все метрики ME (YAML) |
| `gimbal_analyze/data/synchronization/field_mapper_v3.py` | Единственный маппер полей |
| `gimbal_analyze/data/synchronization/config/klin_log_mapping.yaml` | Конфиг маппера (renames + scaling + identity) |
| `gimbal_analyze/config/thresholds.json` | Пороги для attack/tracking парадигм |
| `gimbal_analyze/config/hardware_config.yaml` | Аппаратные параметры (fov, r_kill) |
| `klinlog_gui/main_window.py` | Главное окно GUI |

## Документация

- `AGENTS.md` — правила разработки (конвенция имён, масштабирование, тестирование)
- `plans/project_status_20260617.md` — полный статус проекта
- `plans/sessions_results_20260616.md` — результаты сессии, отложенные задачи
- `plans/accurate_variable_mapping_v4.md` — маппинг полей с коэффициентами
- `plans/deep_metrics_analyze_20260615.md` — аудит метрик (P0/P1/P2)
- `plans/me_debt_20260617.md` — архитектурный долг MetricEngine
- `plans/mapper_consolidation_debt_20260616.md` — консолидация мапперов (завершена)
- `docs/why_me_differs_from_legacy.md` — почему ME даёт другие значения

## Масштабирование Simple BGC

| Тип | Коэффициент | Поля |
|---|---|---|
| Углы | ×0.02197265625 (360°/2¹⁴) | `imu_angle_*`, `sbgc_target_*`, `sbgc_actual_*` |
| Гироскоп | ×0.06103701895 | `gyro_*` |
| Акселерометр | ×0.001953125 (1/512) | `acc_*` |
