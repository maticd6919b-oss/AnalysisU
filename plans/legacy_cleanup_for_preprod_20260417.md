# Список файлов на удаление и легаси-код для препродакшена

Дата: 2026-04-17

## 0. Правила перед удалением

- Сначала выполнить повторную проверку зависимостей: импорты, runtime-пути, тесты, GUI-точки входа, конфиги и скрипты запуска.
- Не удалять ничего только по названию или по предположению о неиспользуемости.
- Для корня проекта действует общее правило: любой файл с датой изменения раньше [`2026-04-10`](plans/legacy_cleanup_for_preprod_20260417.md:1), который не входит в список исключений ниже, считается кандидатом на удаление.
- Проект изначально универсальный для разных логов и должен оставаться таким в будущем.
- [`gimbal_analyze/data/adapters/ardupilot_adapter.py`](gimbal_analyze/data/adapters/ardupilot_adapter.py:1) **оставить**.
- [`gimbal_analyze/data/synchronization/field_mapper_v2.py`](gimbal_analyze/data/synchronization/field_mapper_v2.py:1) удалять **только после** проверки, что [`field_mapper_v3.py`](gimbal_analyze/data/synchronization/field_mapper_v3.py:1) не наследует его и не импортирует из него критичные части.

## 1. Файлы backup (все удалить)

### Корень проекта
- `backup/` — вся директория (30+ файлов, устаревшие отчёты и планы)

### Вложенные backup
- `config/backup/` — вся директория
- `gimbal_analyze/analysis/level1.py.backup_20260310`
- `gimbal_analyze/analysis/level2.py.backup`
- `gimbal_analyze/analysis/level3.py.backup`
- `gimbal_analyze/analysis/level4.py.backup`
- `gimbal_analyze/analysis/level5.py.backup`
- `gimbal_analyze/analysis/level6.py.backup`
- `gimbal_analyze/analysis/quality_validator_v2/validator.py.backup`
- `gimbal_analyze/data/adapters/klin_log_adapter_corrected.py.backup`
- `gimbal_analyze/data/adapters/klin_log_adapter_v2.py.backup`
- `gimbal_analyze/data/adapters/klin_log_adapter.py.backup`
- `gimbal_analyze/data/adapters/klin_log_adapter.py.backup_20260310`
- `gimbal_analyze/data/adapters/klin_log_field_mapper.py.backup`
- `gimbal_analyze/data/adapters/klin_log_adapter_v3/klin_log_adapter_v3_full.py.backup`
- `gimbal_analyze/data/adapters/klin_log_adapter_v3/klin_log_adapter_v3.py.backup`
- `gimbal_analyze/data/synchronization/field_mapper_v3.py.backup_20260310`
- `gimbal_analyze/data/adapters/klin_log_field_mapper_v2/config/field_rename_mapping.json.backup`
- `config/metric_config_klinlog.yaml.backup`
- `config/metric_config_updated.json` (устаревший)
- `config/metric_config.json.backup`
- `config/metric_config.yaml.backup`

## 2. Устаревшие/дублирующие файлы (удалить)

### Анализаторы качества
- `gimbal_analyze/analysis/quality_validator.py` — устаревшая версия, есть `quality_validator_v2/`
- `gimbal_analyze/analysis/quality_validator_v2_complete.py` — дубликат, есть `quality_validator_v2/validator.py`
- `gimbal_analyze/analysis/quality_validator_v2/test_*.py` — тесты внутри пакета, перенести в `tests/` или удалить
- `gimbal_analyze/analysis/quality_validator_v2/test_data.csv` — тестовые данные, удалить
- `gimbal_analyze/analysis/provenance_tracker.py` — функциональность интегрирована в `base_analyzer.py`, удалить

### Адаптеры
- `gimbal_analyze/data/adapters/klin_logger_adapter.py` — устаревший, есть `klin_log_adapter_v3/` и `klin_log_adapter_v4/`
- `gimbal_analyze/data/adapters/simplebgc_adapter.py` — не используется в текущем пайплайне
- `gimbal_analyze/data/adapters/ardupilot_adapter.py` — не используется
- `gimbal_analyze/data/adapters/csv_adapter.py` — не используется
- `gimbal_analyze/data/adapters/mock_adapter.py` — только для тестов
- `gimbal_analyze/data/adapters/klin_log_data_processor.py` — устаревший, есть `klin_log_field_mapper_v2/`
- `gimbal_analyze/data/adapters/klin_log_field_mapper.py` — устаревший, есть `klin_log_field_mapper_v2/`

### Синхронизация
- `gimbal_analyze/data/synchronization/field_mapper.py` — устаревший, есть `field_mapper_v2.py` и `field_mapper_v3.py`
- `gimbal_analyze/data/synchronization/field_mapper_v2.py` — устаревший, есть `field_mapper_v3.py`

### Парсеры
- `gimbal_analyze/parser/` — вся директория (не используется)
- `gimbal_analyze/gui/` — вся директория (заменено на `klinlog_gui/`)

### Jump Detection (дубликаты)
- `gimbal_analyze/analysis/jump_detector.py` — устаревший, есть `jump_detector_v2.py`
- `gimbal_analyze/preprocessing/jump_correction_processor.py` — устаревший, есть `v2` и `v3`
- `gimbal_analyze/preprocessing/jump_correction_processor_v2.py` — устаревший, есть `v3`

### Визуализация
- `gimbal_analyze/analysis/visualization/` — вся директория (не используется, визуализация в GUI)

### Config
- `gimbal_analyze/config/yaml_config_loader.py` — дублирует `config_manager.py`
- `gimbal_analyze/config/data_sources_config.py` — не используется
- `gimbal_analyze/config/schema/` — вся директория (схемы не валидируются)

### Утилиты
- `gimbal_analyze/utils/unit_conversion.py` — дублирует `unit_converter.py`
- `gimbal_analyze/utils/units.py` — дублирует `unit_converter.py`

### Тесты
- `gimbal_analyze/tests/test_parser.py` — тесты устаревшего парсера
- `gimbal_analyze/tests/test_level1.py` — устаревшие тесты
- `gimbal_analyze/tests/test_level2.py` — устаревшие тесты
- `gimbal_analyze/tests/test_level3.py` — устаревшие тесты

### Корень проекта
- `main.txt` — текстовая копия main.py
- `main_klinlog_simple.py` — упрощённая версия, не используется
- `mock_data_visualization.png` — временный файл
- `nan_explanation.md` — временная заметка
- `base_doc_testing_analysis_logging.md` — временная заметка
- `test_*.py` в корне — все перенести в `tests/` или удалить

### Корневые legacy-скрипты и дубли, которые нужно проверить первыми
- `gui_klinlog.py` — старый GUI-entrypoint, проверить на актуальные импорты и запуск
- `klin_log_parser_gui.py` — старый GUI для парсера, проверить на использование
- `klinlog_gui_complete.py` — монолитная сборка GUI, вероятный дубликат
- `klinlog_gui_complete_fixed.py` — монолитная сборка GUI, вероятный дубликат
- `klinlog_gui_complete_fixed_v2.py` — монолитная сборка GUI, вероятный дубликат
- `klinlog_gui_complete_fixed_full.py` — монолитная сборка GUI, вероятный дубликат
- `raw_klin_parser.py` — legacy-парсер, сравнить с [`raw_klin_parser_complete.py`](raw_klin_parser_complete.py:1)
- `raw_klin_parser_complete.py` — оставить только если нужен как актуальный runtime-путь; иначе отметить как кандидат на объединение
- `update_main_for_klinlog.py` — вспомогательный миграционный скрипт, проверить на использование
- `run_gui_analysis*.py` — одноразовые запускалки GUI-анализа, проверить на актуальность
- `check_*.py` — диагностические скрипты, оставить только реально используемые
- `debug_*.py` — отладочные скрипты, оставить только если они нужны для воспроизведения/диагностики
- `analyze_*.py` — исследовательские/одноразовые скрипты, оставить только если используются как tooling
- `fix_*.py` — одноразовые исправляющие скрипты, проверить на необходимость
- `test_*.py` — корневые тестовые скрипты, перенести в [`tests/`](tests:1) или удалить после ревизии
- `*_report.txt`, `*_summary.md`, `*_results.md` в корне — удалить, если это только артефакты прошлых запусков

### klinlog_gui
- `klinlog_gui/jump_correction_widget.py` — устаревший, есть `jump_correction_widget_v2.py`
- `klinlog_gui/jump_correction_widget_v2.py` — устаревший, есть `jump_correction_tab.py`

### parser_klin
- `parser_klin/.DS_Store` — macOS файл
- `parser_klin/*.png` — временные графики
- `parser_klin/*.csv` — временные данные

### test_logs
- `test_logs/` — вся директория (тестовые логи, не нужны в репозитории)

### test_results
- `test_results/*.json` — результаты тестов, не нужны в репозитории
- `test_results/*.md` — отчёты тестов, не нужны

### debug_reports
- `debug_reports/` — вся директория

### reports_raw_jumps
- `reports_raw_jumps/` — вся директория

### scripts
- `scripts/` — вся директория (если не используется)

### docs
- `docs/` — вся директория (если дублирует plans/)

### dev_status
- `dev_status/` — вся директория (устаревшие отчёты)

### angular_analysis_plots
- `angular_analysis_plots/` — вся директория (временные графики)

### improved_jump_correction_results
- `improved_jump_correction_results/` — вся директория

### jump_correction_plots
- `jump_correction_plots/` — вся директория

### logs
- `logs/` — вся директория (лог-файлы)

### .VSCodeCounter
- `.VSCodeCounter/` — вся директория (статистика VS Code)

## 3. Легаси-зависимости (проверить перед удалением)

### FieldMapperV3 и FieldMapperV2
**Файлы:** `gimbal_analyze/data/synchronization/field_mapper_v3.py`, `gimbal_analyze/data/synchronization/field_mapper_v2.py`
**Проверка:**
- подтвердить, наследует ли `FieldMapperV3` `FieldMapperV2`
- проверить, есть ли прямые импорты `field_mapper_v2` из runtime-кода и тестов
- проверить, не используется ли `field_mapper_v2` как fallback или совместимый слой для старых форматов
**Решение:** `field_mapper_v2.py` удалять только после подтверждения, что он не нужен `field_mapper_v3.py` и остальному коду

### KlinLog-адаптеры
**Файлы:** `gimbal_analyze/data/adapters/klin_log_adapter_v3/`, `gimbal_analyze/data/adapters/klin_log_adapter_v4/`
**Проверка:**
- определить, какие версии реально участвуют в текущем GUI / CLI / тестах
- отдельно проверить legacy-варианты и дублирующие entrypoints
**Решение:** удалять только подтверждённые дубликаты; универсальный путь для разных логов сохраняется

### GUI/Parser legacy-директории
**Файлы:** `gimbal_analyze/gui/`, `gimbal_analyze/parser/`
**Проверка:**
- убедиться, что они не участвуют в runtime и не нужны как переходные обвязки
- проверить, нет ли ссылок из документации, тестов и вспомогательных скриптов
**Решение:** удалять только после подтверждения отсутствия зависимостей

### Устаревшие вспомогательные слои
**Файлы:** `gimbal_analyze/analysis/provenance_tracker.py`, `gimbal_analyze/config/yaml_config_loader.py`, `gimbal_analyze/config/data_sources_config.py`, `gimbal_analyze/utils/unit_conversion.py`, `gimbal_analyze/utils/units.py`
**Проверка:**
- найти, не используются ли они как совместимые слои в старых анализаторах, тестах или GUI
- проверить, не остались ли на них ссылки через косвенные импорты
**Решение:** удалять только после проверки всех ссылок

### Jump-detection и preprocessing legacy
**Файлы:** `gimbal_analyze/analysis/jump_detector.py`, `gimbal_analyze/preprocessing/jump_correction_processor.py`, `gimbal_analyze/preprocessing/jump_correction_processor_v2.py`
**Проверка:**
- сверить с актуальными v2/v3 модулями
- убедиться, что нет сценариев, где старые версии используются для совместимости или тестов
**Решение:** удалять только подтверждённые дубликаты

## 4. Рекомендуемый порядок удаления

### Этап 1: Безопасная инвентаризация и подтверждение
1. Собрать все кандидаты на удаление
2. Проверить реальные импорты и ссылки по проекту
3. Проверить CLI / GUI / тесты / конфиги / документацию
4. Отдельно подтвердить, что `field_mapper_v2.py` не нужен для `field_mapper_v3.py`
5. Отдельно подтвердить, что `ardupilot_adapter.py` остаётся в проекте

### Этап 2: Безопасное удаление (backup и временные файлы)
1. Все `*.backup` файлы
2. Директория `backup/`
3. Временные графики (`*.png` в корне и `parser_klin/`)
4. Временные заметки (`*.md` в корне, кроме основных plans)
5. `.DS_Store`
6. `.VSCodeCounter/`
7. `logs/` только если подтверждено, что это не нужен runtime-артефакт
8. `debug_reports/`
9. `reports_raw_jumps/`
10. `test_results/`
11. `angular_analysis_plots/`
12. `improved_jump_correction_results/`
13. `jump_correction_plots/`

### Этап 3: Удаление устаревших модулей
1. `gimbal_analyze/gui/` только после подтверждения, что все GUI-точки уже переведены
2. `gimbal_analyze/parser/` только после подтверждения, что legacy-parser не нужен
3. `gimbal_analyze/analysis/visualization/`
4. `gimbal_analyze/analysis/quality_validator.py`
5. `gimbal_analyze/analysis/quality_validator_v2_complete.py`
6. `gimbal_analyze/analysis/provenance_tracker.py`
7. `gimbal_analyze/analysis/jump_detector.py`
8. `gimbal_analyze/preprocessing/jump_correction_processor.py`
9. `gimbal_analyze/preprocessing/jump_correction_processor_v2.py`
10. `gimbal_analyze/data/synchronization/field_mapper.py`
11. `gimbal_analyze/data/synchronization/field_mapper_v2.py` только после проверки наследования и ссылок

### Этап 4: Удаление устаревших адаптеров
1. `gimbal_analyze/data/adapters/klin_logger_adapter.py`
2. `gimbal_analyze/data/adapters/simplebgc_adapter.py`
3. `gimbal_analyze/data/adapters/csv_adapter.py`
4. `gimbal_analyze/data/adapters/mock_adapter.py`
5. `gimbal_analyze/data/adapters/klin_log_data_processor.py`
6. `gimbal_analyze/data/adapters/klin_log_field_mapper.py`
7. Лишь подтверждённые legacy-файлы внутри `gimbal_analyze/data/adapters/klin_log_adapter_v3/`

### Этап 5: Исправление зависимостей
1. Убрать наследование `FieldMapperV3(FieldMapperV2)` только если это подтвердится кодом
2. Удалить дублирующие утилиты (`unit_conversion.py`, `units.py`) только после поиска всех ссылок
3. Удалить устаревшие конфиги только после проверки, что их не читает runtime или тесты

### Этап 6: Очистка тестов
1. Удалить устаревшие тесты только после подтверждения, что они не покрывают актуальный путь
2. Перенести тесты из `quality_validator_v2/` в `tests/` либо удалить после ревизии

## 5. Файлы, которые нужно СОХРАНИТЬ

### Основные модули
- `gimbal_analyze/analysis/` (кроме удалённых выше)
- `gimbal_analyze/data/adapters/ardupilot_adapter.py`
- `gimbal_analyze/data/adapters/klin_log_adapter_v4/`
- `gimbal_analyze/data/adapters/klin_log_field_mapper_v2/`
- `gimbal_analyze/data/synchronization/field_mapper_v3.py` (после проверки или устранения наследования от v2, если потребуется)
- `gimbal_analyze/preprocessing/angular_jump_corrector.py`
- `gimbal_analyze/preprocessing/jump_correction_processor_v3.py`
- `gimbal_analyze/config/config_manager.py`
- `gimbal_analyze/config/metric_config.py`
- `gimbal_analyze/config/metric_config_selector.py`
- `gimbal_analyze/utils/error_handler.py`
- `gimbal_analyze/utils/unit_converter.py`
- `gimbal_analyze/utils/color_palette.py`
- `gimbal_analyze/report/report_generator.py`
- `gimbal_analyze/tests/` (актуальные тесты)

### GUI
- `klinlog_gui/` — вся директория (кроме подтверждённых устаревших виджетов)

### Конфигурация
- `config/metric_config_klinlog.yaml`
- `config/validation_rules.yaml`
- `config/gimbal_config.yaml`
- `config/custom_log_config/messages.xml`

### Парсер
- `parser_klin/parser_klin2.py`
- `parser_klin/messages.xml`
- `parser_klin/klinlog_messages.json`

### Планы и документация
- `plans/` — вся директория

## 6. Оценка времени на cleanup

| Этап | Файлов | Время |
|---|---|---|
| Этап 1: backup и временные | ~50 | 1 час |
| Этап 2: устаревшие модули | ~15 | 2 часа |
| Этап 3: устаревшие адаптеры | ~10 | 1 час |
| Этап 4: исправление зависимостей | ~5 | 2 часа |
| Этап 5: очистка тестов | ~10 | 1 час |
| **Итого** | **~90** | **7 часов** |

## 7. .gitignore рекомендации

Добавить в `.gitignore`:
```
# Временные файлы
*.png
*.csv
*.log
*.backup
*.DS_Store

# Директории
backup/
logs/
debug_reports/
reports_raw_jumps/
test_results/
angular_analysis_plots/
improved_jump_correction_results/
jump_correction_plots/
.VSCodeCounter/
test_logs/

# Python
__pycache__/
*.pyc
.pytest_cache/
```

## 8. Итог уже выполненной cleanup-фазы

### Удалено
- Корневые legacy-файлы и одноразовые артефакты, попадавшие под правило даты раньше `2026-04-10`.
- `dev_status/` — устаревшие отчёты.
- `task_docs_new/` — неиспользуемый дублирующий набор документации.
- `docs/_build/` — сгенерированная документация Sphinx.
- `scripts/migrate_configs.py` — неиспользуемый скрипт миграции.

### Сохранено по явному согласованию
- `run_klinlog_gui.py`
- `main.py`
- `main_with_klinlog.py`
- `README.md`
- `requirements.txt`
- `pytest.ini`
- `LICENSE`
- `setup.sh`
- `setup_mac.sh`
- `package_project.sh`
- `parser_klin/`
- `new_var_analize/`
- `scripts/validate_config.py`
- `task_docs/`
- `docs/api/`
- `test_logs/`
- `config/`
- `config/field_mapping/`
- `.idea/` — пропущен по вашему указанию

### Статус процесса
- Cleanup остановлен по вашему решению.
- Дальнейшие удаления не выполняются без отдельного согласования.
- Следующие кандидаты на точечную чистку должны определяться отдельно по подкаталогам, без затрагивания эталонных данных и документации.
