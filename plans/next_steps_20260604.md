# План следующих шагов

Дата: 2026-06-04 18:15 (актуализировано после выполнения фаз D, B, A, C, E и багфиксов)

## Выполнено сегодня (2026-06-04)

### Phase D — Нормализация имён метрик (metric_id) ✅

| Файл | Изменения |
|---|---|
| `base_analyzer.py` | `MetricResult`: поля `metric_id`, `score_metric`; `create_metric`: параметры `metric_id`, `score_metric`; `_deduplicate_metrics`: двухпроходная дедупликация (сначала по metric_id, затем по name) |
| `metric_engine.py` | `MetricDefinition`: поля `display_name`, `score_metric`; `MetricComputation`: поле `score_metric`; `to_metric_result()`: проброс `metric_id=self.metric_name`, `score_metric=self.score_metric` |
| `level1.py` | 9 метрик получили `metric_id` (yaw/pitch mean/std, combined, stability_index) |
| `level2.py` | `metric_id` через f-строки для saturation/jitter/stability/dynamics/correlation |
| `level4.py` | 6 метрик получили `metric_id` (LOS RMS, detection, loss, duration, correlation, geometry, UAV influence, control smoothness) |
| `level6.py` | `metric_id` через f-строку для per-level scores |
| `adaptive_analyzer.py` | `create_metric_result` пробрасывает `metric_id=metric_name` |
| `test_metric_contract.py` | **13 новых тестов**: metric_id presence, score_metric classification, deduplication, YAML loading |
| **Результат:** Стандартный пайплайн (94/112 метрик) и MetricEngine (102 метрики) разделяют общий `metric_id`. Cross-reference между контурами возможен. |

### Phase B — Разделение score/diagnostic ✅

| Файл | Изменения |
|---|---|
| `metric_config_klinlog.yaml` | 31 метрика помечена `score_metric: false` (11 L2 + 8 L4 + 12 L5) — все корреляции, влияния, джиттер, агрегаты, промежуточные компенсации |
| `base_analyzer.py` | `calculate_overall_score()`: учитывает только `score_metric=True`; крайний случай: нет score-метрик → score=1.0 |
| `metric_engine.py` | `MetricComputation` → `MetricResult` пробрасывает `score_metric` из YAML |
| `level2.py` | `_analyze_pwm_jitter`: `score_metric=False` на джиттер-метриках |
| **Результат:** L2: 12 score + 5 diag, L4: 21 score + 7 diag, L5: 10 score + 9 diag. Диагностические метрики больше не просаживают overall_score. |

### Phase A — Trust map ✅

| Артефакт | Содержание |
|---|---|
| `plans/trust_map_20260604.md` | 132 метрики, 7 статусов, per-level детализация, рекомендации |
| **Ключевые цифры:** 18 migration candidates, 84 blocked, 30 legacy-only, 0 divergent, 0 match-exact |
| **Ключевой вывод:** L1 и L5 содержат больше всего legacy-only метрик (14 и 0 соответственно). L2/L4 migration candidates уже через MetricEngine. |

### Phase C — Зачистка legacy ✅

| Уровень | Действие | Результат |
|---|---|---|
| L4 | Убран hardcoded `l4_tracking_detection_rate` (дубль с ME). 5 пустых методов помечены как мигрированные | 26 уникальных metric_id, без дублей |
| L2 | Удалены 12 избыточных записей из `candidate_metrics` (hardcoded `_analyze_pwm_*` дублировали ME) | Устранён wasted computation |
| L5 | Убран dead code в `_analyze_compensation` — 8 `MetricResult.append()` вызовов, которые никогда не возвращались | Метод сокращён с ~85 до 20 строк |

### Багфиксы (по результатам GUI-тестирования) ✅

| Баг | Статус | Решение |
|---|---|---|
| L3 binary (forcing_analysis, gimbal_vs_planes, vibration_peaks) | ❌ не баг | Код корректен: value=1.0 = хорошо, value=0.0 = плохо |
| `max_los_rate = NaN` в CSV | ✅ исправлено | value=0.0 + описание «данные недоступны» |
| `l5_attack_percentage = 100% → FAIL` | ✅ исправлено | Пороги в YAML: `{0,10,30}` → `{90,70,30}` |

### Phase I (частично) — Расширенный CSV-экспорт ✅

| Файл | Изменения |
|---|---|
| `klinlog_gui/analysis_tab_helpers.py` | `populate_metrics_table`: сохраняет `_extended_rows` с metric_id, provenance, score_metric |
| `klinlog_gui/analysis_tab.py` | `save_analysis_results_csv`: диалог «Расширенный экспорт?» — добавляет колонки metric_id, provenance_type, score_metric, source_fields, описание |

### Phase E — Улучшение отчёта ✅

| Изменение | Детали |
|---|---|
| Score/diagnostic в обзоре уровней | `метрик=4/12 + 2/5 diagnostic` вместо `метрик=6/17` |
| [S]/[D] метки на проблемных метриках | `[S] Средняя ошибка... metric_id=l1_error_yaw_mean` |
| metric_id + source_fields | `источники_полей: tracker_offset_x, fov_h` |
| Слабые уровни в рекомендациях | `проблемные уровни: L3(20%), L6(25%), L2(33%)` |
| Счёт score/diagnostic fails | `21 score-метрик в FAIL [S], 15 диагностических в FAIL [D]` |
| L6-интерпретация | CEP, P_hit, integrated_stability с ⚠ и конкретными рекомендациями |
| Источник данных уровней | Исправлено для per-episode режима (сбор из episode_results, а не пустого result.levels) |

### Тесты

- **26 тестов проходят** (13 старых + 13 новых `test_metric_contract.py`)
- Real-log regression на `gimbal_bak_2.bin`: стабильна
- Overall robust score: 40.34%

---

## План на завтра (2026-06-05)

### Приоритет 1: Phase F — Унификация standard/adaptive (ориентир 2–3 дня)

Цель: сделать MetricEngine единым вычислительным ядром для обоих режимов.

**F.1. Анализ текущего разрыва (0.5 дня)**
- Сравнить output contract standard vs adaptive: какие метрики есть в одном режиме, но отсутствуют в другом
- Определить, какие hardcoded методы в standard ещё не покрыты MetricEngine
- Составить матрицу «метрика → источник (hardcoded / ME / оба)»

**F.2. Выровнять output contract (1 день)**
- Для метрик, которые есть в adaptive но нет в standard: добавить в standard через MetricEngine
- Для метрик, которые есть в standard но нет в adaptive: либо добавить в YAML, либо признать legacy-only
- Убедиться, что оба режима возвращают одинаковый набор score-метрик

**F.3. Сделать MetricEngine первичным путём (0.5 дня)**
- В `_analyze_level()`: сначала MetricEngine, потом fallback на legacy
- Убрать дублирующие вызовы, где hardcoded и ME считают одно и то же

### Приоритет 2: Phase G — Структурные улучшения (ориентир 1–2 дня)

**G.1. FieldMapperV3 — убрать наследование от V2 (0.5 дня)**
- Сделать независимым классом
- Проверить, что V2 нигде не используется → удалить

**G.2. Консолидация конфигов (0.5 дня)**
- Удалить пустую `config/`
- Проверить `ConfigManager` на единственный путь

**G.3. TimeNormalizer (0.5 дня)**
- Зафиксировать контракт «логи в секундах от старта»
- Добавить валидацию монотонности

### Приоритет 3 (если останется время): Phase H — Оставшиеся улучшения

**H.1. Визуальное разделение score/diagnostic в GUI**
- Diagnostic-метрики серым цветом или в отдельной секции
- Score-метрики с индикатором passed/failed

**H.2. Удаление legacy-файлов (~50 файлов)**
- Свериться с `plans/legacy_cleanup_for_preprod_20260417.md`

---

## Статус критериев завершения MetricEngine

| # | Критерий | Статус |
|---|---|---|
| 1 | standard использует MetricEngine для всех score-метрик | ⬜ (Phase F) |
| 2 | adaptive использует то же ядро | ⬜ (Phase F) |
| 3 | Legacy-ветки не участвуют в расчёте score (только fallback) | 🟡 частично (L4/L5 чисты, L1/L2/L3 требуют F) |
| 4 | GUI показывает единый output contract | 🟡 частично (нет визуального разделения score/diag) |
| 5 | shadow_compare служит диагностикой | ✅ |
| 6 | Для каждой метрики зафиксирован trust-статус | ✅ (trust_map_20260604.md) |
| 7 | Введён score_metric и разделение score/diagnostic | ✅ |
| 8 | Real-log regression стабильна | ✅ (22 теста) |
| 9 | Документация синхронизирована | ⬜ (Phase J) |

---

## Карта выполненных фаз (обновлённая)

| Порядок | Фаза | Статус | Дней |
|---|---|---|---|
| 1 | D — metric_id (нормализация имён) | ✅ выполнено | 1 |
| 2 | B — score_metric (разделение score/diagnostic) | ✅ выполнено | 1 |
| 3 | A — Trust map | ✅ выполнено | 1 |
| 4 | C — Legacy cleanup (L4/L2/L5) | ✅ выполнено | 1 |
| 5 | Багфиксы (L5 thresholds, L3 NaN, CSV export) | ✅ выполнено | 0.5 |
| 6 | E — Улучшение отчёта | ✅ выполнено | 1 |
| **7** | **F — Унификация standard/adaptive** | **⬜ завтра** | **2–3** |
| 8 | G — Структурные улучшения | ⬜ завтра | 1–2 |
| 9 | H — GUI + legacy cleanup | ⬜ | 1 |
| 10 | I — Freeze и документация | ⬜ | 1 |

**Выполнено: 5.5 дней из ~14. Осталось: ~8.5 дней.**
