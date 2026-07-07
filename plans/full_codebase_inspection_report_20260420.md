# Full Codebase Inspection Report

Дата: 2026-04-20

## 1. Структура проекта

### 1.1 Основные модули

| Модуль | Статус | Примечание |
|---|---|---|
| `gimbal_analyze/analysis/` | ✅ Активен | Основной анализ |
| `gimbal_analyze/data/adapters/` | ⚠️ Смешанный | Есть активные и устаревшие |
| `gimbal_analyze/config/` | ⚠️ Смешанный | Есть активные и устаревшие |
| `gimbal_analyze/preprocessing/` | ✅ Активен | Коррекция скачков |
| `gimbal_analyze/report/` | ✅ Активен | Генерация отчётов |
| `gimbal_analyze/utils/` | ⚠️ Смешанный | Дубликаты утилит |
| `klinlog_gui/` | ✅ Активен | Основной GUI |

### 1.2 Устаревшие/неиспользуемые модули

| Модуль | Статус | Почему |
|---|---|---|
| `gimbal_analyze/gui/` | ❌ Устарел | Заменено на `klinlog_gui/` |
| `gimbal_analyze/parser/` | ❌ Устарел | SimpleBGC parser, не используется |
| `gimbal_analyze/generator/` | ❌ Пустой | Нет файлов |
| `gimbal_analyze/data/parsers/` | ❌ Устарел | Заменено на адаптеры |

## 2. Критические проблемы

### 2.1 Неиспользуемые импорты

**Найдено:**
- `gimbal_analyze/gui/analysis_tab.py` импортирует `SimpleBGCParser` (не используется в основном потоке)
- `gimbal_analyze/tests/test_parser.py` тестирует устаревший парсер
- `gimbal_analyze/data/adapters/simplebgc_adapter.py` — адаптер для устаревшего парсера

**Решение:** Удалить `gimbal_analyze/gui/`, `gimbal_analyze/parser/`, `simplebgc_adapter.py`, `test_parser.py`

### 2.2 Дубликаты утилит

**Найдено:**
- `gimbal_analyze/utils/unit_conversion.py`
- `gimbal_analyze/utils/unit_converter.py`
- `gimbal_analyze/utils/units.py`

**Решение:** Оставить только `unit_converter.py`, удалить остальные

### 2.3 Дубликаты валидаторов качества

**Найдено:**
- `gimbal_analyze/analysis/quality_validator.py` — устаревший
- `gimbal_analyze/analysis/quality_validator_v2.py` — устаревший
- `gimbal_analyze/analysis/quality_validator_v2_complete.py` — дубликат
- `gimbal_analyze/analysis/quality_validator_v2/` — пакет с тестами внутри

**Решение:** Оставить только `quality_validator_v2/validator.py`, остальное удалить

### 2.4 Тесты внутри пакета

**Найдено:**
- `gimbal_analyze/analysis/quality_validator_v2/test_*.py` — 5 тестовых файлов
- `gimbal_analyze/analysis/quality_validator_v2/test_data.csv` — тестовые данные

**Решение:** Перенести в `tests/` или удалить

### 2.5 Устаревшие конфиги

**Найдено:**
- `gimbal_analyze/config/data_sources_config.py` — не используется
- `gimbal_analyze/config/yaml_config_loader.py` — дублирует `config_manager.py`
- `gimbal_analyze/config/schema/` — схемы не валидируются

**Решение:** Удалить

### 2.6 Устаревшие адаптеры

**Найдено:**
- `gimbal_analyze/data/adapters/ardupilot_adapter.py` — не используется
- `gimbal_analyze/data/adapters/csv_adapter.py` — не используется
- `gimbal_analyze/data/adapters/mock_adapter.py` — только для тестов
- `gimbal_analyze/data/adapters/klin_log_data_processor.py` — устаревший
- `gimbal_analyze/data/adapters/klin_log_field_mapper.py` — устаревший

**Решение:** Удалить

### 2.7 Устаревшие синхронизаторы

**Найдено:**
- `gimbal_analyze/data/synchronization/field_mapper.py` — устаревший
- `gimbal_analyze/data/synchronization/field_mapper_v2.py` — устаревший
- Актуальный: `field_mapper_v3.py`

**Решение:** Удалить v1 и v2

### 2.8 Устаревшие jump детекторы

**Найдено:**
- `gimbal_analyze/analysis/jump_detector.py` — устаревший
- Актуальный: `jump_detector_v2.py`

**Решение:** Удалить v1

### 2.9 Устаревшие jump процессоры

**Найдено:**
- `gimbal_analyze/preprocessing/jump_correction_processor.py` — устаревший
- `gimbal_analyze/preprocessing/jump_correction_processor_v2.py` — устаревший
- Актуальный: `jump_correction_processor_v3.py`

**Решение:** Удалить v1 и v2

### 2.10 Визуализация внутри пакета

**Найдено:**
- `gimbal_analyze/analysis/visualization/` — 3 файла, не используется (визуализация в GUI)

**Решение:** Удалить

## 3. Проблемы klinlog_gui

### 3.1 Устаревшие виджеты

**Найдено:**
- `klinlog_gui/jump_correction_widget.py` — устаревший
- `klinlog_gui/jump_correction_widget_v2.py` — устаревший
- Актуальный: `jump_correction_tab.py`

**Решение:** Удалить

### 3.2 ConfigEditorWidget

**Найдено:**
- `config_editor.py` существует и уже встроен во вкладку «Настройки` как базовый MVP-редактор конфигов
- Поддержаны сохранение, backup и reset-to-defaults
- ~~Нужен следующий шаг: добавить переключатели режимов отображения (пороги, описания, численные)~~

**Решение:** Компонент уже реализован; следующий шаг — при необходимости расширять UI режимами отображения и фильтрацией полей

## 4. Проблемы конфигурации

### 4.1 Дубликаты конфигов

**Найдено:**
- ~~`config/metric_config_updated.json` — устаревший~~
- `config/metric_config_klinlog.yaml` — актуальный

**Решение:** Устаревший JSON уже удалён; актуальный конфиг — `config/metric_config_klinlog.yaml`

### 4.2 Схемы валидации

**Найдено:**
- `config/schema/*.json` — 4 схемы, не используются

**Решение:** Удалить или начать использовать

## 5. Тесты

### 5.1 Устаревшие тесты

**Найдено:**
- `gimbal_analyze/tests/test_parser.py` — тестирует устаревший парсер
- `gimbal_analyze/tests/test_level1.py` — устаревшие
- `gimbal_analyze/tests/test_level2.py` — устаревшие
- `gimbal_analyze/tests/test_level3.py` — устаревшие

**Решение:** Удалить

### 5.2 Актуальные тесты

**Найдено:**
- `tests/test_*.py` — ~30 тестовых файлов
- `gimbal_analyze/tests/test_gui_analysis.py` — актуальный

**Решение:** Оставить

## 6. Сводный список файлов на удаление

| Категория | Файлов | Приоритет |
|---|---|---|
| Устаревшие модули (gui, parser, generator) | ~10 | ВЫСОКИЙ |
| Устаревшие адаптеры | ~6 | ВЫСОКИЙ |
| Устаревшие синхронизаторы | ~2 | ВЫСОКИЙ |
| Устаревшие jump детекторы/процессоры | ~3 | ВЫСОКИЙ |
| Устаревшие валидаторы | ~4 | СРЕДНИЙ |
| Устаревшие конфиги и схемы | ~8 | СРЕДНИЙ |
| Устаревшие утилиты | ~2 | СРЕДНИЙ |
| Устаревшие тесты | ~4 | СРЕДНИЙ |
| Устаревшие GUI виджеты | ~2 | СРЕДНИЙ |
| Тесты внутри пакета | ~6 | НИЗКИЙ |
| Визуализация внутри пакета | ~3 | НИЗКИЙ |
| **Итого** | **~50** | - |

## 7. Рекомендации

1. **Удалить устаревшие модули** — уменьшит путаницу и размер репозитория
2. **Перенести тесты из пакетов** — правильная организация
3. **Удалить дубликаты утилит** — оставить один источник истины
4. **Начать использовать схемы валидации** — или удалить их
5. ~~**Добавить .gitignore** — предотвратить попадание мусора~~
6. ~~**Синхронизировать устаревшие пункты отчёта с фактическим кодом** — особенно по L1/FOV/attack_state~~

## 8. Связанные документы

- [`plans/legacy_cleanup_for_preprod_20260417.md`](legacy_cleanup_for_preprod_20260417.md)
- [`plans/preprod_assessment_critical_issues_20260420.md`](preprod_assessment_critical_issues_20260420.md)
