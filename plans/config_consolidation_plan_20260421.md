# План консолидации конфигураций: config/ → gimbal_analyze/config/

Дата: 2026-04-21

## 1. Текущее состояние

### 1.1 Файлы в `config/` (корень)

| Файл | Размер | Используется в | Назначение |
|---|---|---|---|
| `metric_config_klinlog.yaml` | 742 строки | ConfigEditorWidget, ConfigManager, MetricConfig | Метрики L1-L6 |
| `field_mapper_klinlog.yaml` | ~200 строк | ConfigManager, FieldMapperV3 | Маппинг полей KlinLog |
| `data_sources.json` | ~50 строк | ConfigManager (default paths) | Источники данных |
| `data_sources.yaml` | ~50 строк | - | Дубликат data_sources.json |
| `validation_rules.json` | ~100 строк | ConfigManager (default paths) | Правила валидации |
| `validation_rules.yaml` | ~100 строк | - | Дубликат validation_rules.json |
| `gimbal_config.yaml` | ~100 строк | ConfigManager (default paths), тесты | Общая конфигурация |
| `analysis_config.json` | ~50 строк | Тесты | Настройки анализа |
| `analysis_config.yaml` | ~50 строк | - | Дубликат analysis_config.json |
| `migration_report.json` | ~20 строк | - | Отчёт миграции (удалить) |
| `custom_log_config/messages.xml` | ~500 строк | Тесты, KlinLogAdapter | Описание сообщений KlinLog |
| `field_mapping/schema/field_mapping_schema.json` | ~100 строк | - | Схема маппинга (не используется) |

### 1.2 Файлы в `gimbal_analyze/config/`

| Файл | Размер | Используется в | Назначение |
|---|---|---|---|
| `config_manager.py` | 782 строки | Весь проект | Центральный менеджер |
| `hardware_config.py` | 115 строк | AdaptiveAnalyzer, ConfigEditorWidget | Hardware параметры (FOV) |
| `hardware_config.yaml` | 33 строки | HardwareConfig | Данные hardware |
| `metric_config.py` | 539 строк | ConfigEditorWidget, анализаторы | Класс для метрик |
| `runtime_config.py` | 97 строк | ConfigEditorWidget | Runtime настройки |
| `runtime_config.yaml` | ~20 строк | RuntimeConfig | Данные runtime |
| `runtime_config.yaml.backup` | ~20 строк | - | Мусор (удалить) |
| `data_sources_config.py` | ~100 строк | - | Устарел (удалить) |
| `yaml_config_loader.py` | ~100 строк | - | Устарел (удалить) |
| `validation_config.py` | ~100 строк | - | Устарел (удалить) |
| `metric_config_selector.py` | ~100 строк | - | Устарел (удалить) |
| `schema/*.json` | 4 файла | - | Не используются (удалить) |

## 2. Проблема

**Две директории конфигураций:**
- `config/` в корне — основные YAML/JSON файлы
- `gimbal_analyze/config/` — Python классы + некоторые YAML

**Почему это плохо:**
1. **Путаница** — где какой файл? Новые разработчики не понимают
2. **Дубликаты** — `.json` и `.yaml` версии одних и тех же конфигов
3. **Неконсистентность** — `runtime_config.yaml` в пакете, `metric_config_klinlog.yaml` в корне
4. **Импорты** — `ConfigManager` хранит пути к `config/`, но классы в `gimbal_analyze/config/`
5. **Пакетирование** — при установке через `pip` `config/` может не попасть в package

**Вывод по сроку:** полный перенос, удаление корневого `config/` и обновление всех потребителей в одну итерацию сделать за 1 час нереалистично. По факту такой объём делится на короткий MVP-срез и отдельную миграцию потребителей. MVP-срез действительно можно уложить примерно в 0.5-1 час, если ограничиться единым слоем резолвинга путей и обратной совместимостью.

## 3. Целевое состояние

### 3.1 Единая директория `gimbal_analyze/config/`

```
gimbal_analyze/config/
├── config_manager.py          # Центральный менеджер
├── hardware_config.py         # HardwareConfig класс
├── hardware_config.yaml       # Hardware данные
├── metric_config.py           # MetricConfig класс
├── runtime_config.py          # RuntimeConfig класс
├── runtime_config.yaml        # Runtime данные
├── field_mapper_config.py     # FieldMapperConfig класс (НОВЫЙ)
│
├── data/                      # Данные конфигураций
│   ├── metric_config_klinlog.yaml
│   ├── field_mapper_klinlog.yaml
│   ├── data_sources.yaml
│   ├── validation_rules.yaml
│   └── gimbal_config.yaml
│
├── custom_log_config/
│   └── messages.xml
│
└── schema/                    # Удалить (не используются)
```

### 3.2 Корневая `config/` — удалить

После миграции корневая `config/` удаляется полностью, но только отдельным финальным шагом после того, как все потребители переведены на пакетные пути и пройдены тесты.

## 4. План миграции

### Фаза 0. Быстрый безопасный MVP-срез, который реалистичен за ~1 час

**Цель:** сделать один источник резолвинга конфигов без удаления старого дерева и без массового переписывания тестов.

**Состав:**
1. В [`ConfigManager`](gimbal_analyze/config/config_manager.py:1) добавить пакетный резолвер путей и fallback на старые корневые файлы.
2. Перевести на него только ключевые пути: `gimbal_config`, `metric_config`, `field_mapper_klinlog`, `data_sources`, `validation_rules`.
3. Для GUI/скриптов использовать тот же резолвер только в точках, где реально ломается чтение конфигов.
4. Не удалять [`config/`](config:1) в этой итерации.
5. Не трогать все тесты массово — только проверить критический путь загрузки.

**Оценка:** 0.5-1 час

### Фаза 1. Полная консолидация

**Включает:**
- перенос файлов в `gimbal_analyze/config/data/`
- обновление [`ConfigEditorWidget`](klinlog_gui/config_editor.py:1)
- массовое обновление тестов
- обновление скриптов
- перенос [`scripts/validate_config.py`](scripts/validate_config.py:1) в `gimbal_analyze/config/validate_config.py` или рядом с [`ConfigManager`](gimbal_analyze/config/config_manager.py:1) как пакетной утилиты
- настройку package data
- удаление корневой [`config/`](config:1)

**Оценка:** 4.5-8.5 часов дополнительно

## 5. Риски и митигация

| Риск | Вероятность | Влияние | Митигация |
|---|---|---|---|
| Сломанные пути в тестах | Высокая | Среднее | Пошаговое обновление тестов |
| Забытые импорты | Средняя | Высокое | Поиск по `config/` перед удалением |
| Package data не включён | Средняя | Высокое | Тест установки через pip |
| Обратная совместимость | Низкая | Среднее | Не удалять старый `config/` до финальной проверки |

## 6. Сводная оценка

| Фаза | Описание | Время | Приоритет |
|---|---|---|---|
| 0 | MVP-срез с fallback-резолвингом | 0.5-1 ч | ВЫСОКИЙ |
| 1 | Полная консолидация | 4.5-8.5 ч | ВЫСОКИЙ |
| **Итого** | | **5-9.5 ч** | - |

## 7. Рекомендуемый порядок

1. **Фаза 0** — добавить единый резолвер и fallback, без удаления старых файлов
2. **Фаза 1** — перенос файлов, обновление GUI/тестов/скриптов
3. **Финал** — убрать корневой [`config/`](config:1) только после зелёных тестов и проверки package data
4. **Практическая поправка** — если изменения затрагивают только уже существующие пути и 1-2 GUI потребителя, это часто укладывается в ~1 час; полная миграция требует отдельной сессии

## 8. Связанные документы

- [`plans/settings_tab_config_editors_refactor_20260421.md`](settings_tab_config_editors_refactor_20260421.md)
- [`plans/full_codebase_inspection_report_20260420.md`](full_codebase_inspection_report_20260420.md)
- [`plans/legacy_cleanup_for_preprod_20260417.md`](legacy_cleanup_for_preprod_20260417.md)
