# Оценка автодокументирования для Sphinx

Дата: 2026-04-21

## 1. Текущее состояние Sphinx-документации

### 1.1 Структура docs/

```
docs/
├── conf.py              # Конфигурация Sphinx
├── index.rst            # Главная страница
├── Makefile             # Сборка
├── metrics.rst          # Документация метрик
├── api/
│   ├── modules.rst
│   ├── gimbal_analyze.rst
│   ├── gimbal_analyze.analysis.rst
│   ├── gimbal_analyze.analysis.level1.rst
│   ├── gimbal_analyze.analysis.level2.rst
│   ├── gimbal_analyze.analysis.level3.rst
│   ├── gimbal_analyze.analysis.level4.rst
│   ├── gimbal_analyze.analysis.level5.rst
│   ├── gimbal_analyze.analysis.level6.rst
│   ├── gimbal_analyze.data.rst
│   ├── gimbal_analyze.gui.rst
│   ├── gimbal_analyze.gui.analysis_tab.rst
│   ├── gimbal_analyze.parser.rst
│   ├── gimbal_analyze.parser.entry_types.rst
│   ├── gimbal_analyze.parser.simplebgc_parser.rst
│   ├── gimbal_analyze.report.rst
│   ├── gimbal_analyze.report.report_generator.rst
│   ├── gimbal_analyze.tests.rst
│   ├── gimbal_analyze.tests.test_*.rst
│   └── gimbal_analyze.utils.rst
```

### 1.2 Конфигурация Sphinx (conf.py)

| Параметр | Значение | Статус |
|---|---|---|
| `extensions` | autodoc, viewcode, napoleon, todo, mathjax | Хорошо |
| `napoleon_google_docstring` | True | Хорошо |
| `autodoc_default_options` | members, member-order, special-members, undoc-members | Хорошо |
| `html_theme` | sphinx_rtd_theme | Хорошо |
| `language` | 'ru' | Хорошо |

## 2. Качество docstrings в коде

### 2.1 Покрытие docstrings по модулям

| Модуль | Классы с docstrings | Методы с docstrings | Оценка |
|---|---|---|---|
| `analysis/adaptive_analyzer.py` | Да | Частично | 75% |
| `analysis/level1.py` | Да | Частично | 65% |
| `analysis/level2.py` | Да | Хорошо | 72% |
| `analysis/level3.py` | Нет | Нет | 10% |
| `analysis/level4.py` | Да | Хорошо | 72% |
| `analysis/level5.py` | Да | Частично | 50% |
| `analysis/level6.py` | Да | Частично | 50% |
| `analysis/integrator.py` | Да | Частично | 65% |
| `analysis/base_analyzer.py` | Да | Хорошо | 85% |
| `analysis/attack_segmenter.py` | Да | Хорошо | 90% |
| `config/config_manager.py` | Да | Хорошо | 85% |
| `config/hardware_config.py` | Да | Хорошо | 85% |
| `config/metric_config.py` | Да | Хорошо | 85% |
| `config/runtime_config.py` | Да | Хорошо | 85% |
| `config/metric_config_selector.py` | Нет | Частично | 45% |
| `data/adapters/` | Да | Частично | 50% |
| `data/synchronization/field_mapper_v3.py` | Да | Частично | 60% |
| `preprocessing/angular_jump_corrector.py` | Да | Хорошо | 80% |
| `report/report_generator.py` | Нет | Частично | 40% |
| `utils/error_handler.py` | Да | Хорошо | 85% |
| `utils/unit_converter.py` | Да | Хорошо | 85% |
| `klinlog_gui/config_editor.py` | Да | Нет | 30% |
| `klinlog_gui/analysis_tab.py` | Да | Частично | 55% |
| `klinlog_gui/visualization_tab.py` | Да | Частично | 55% |

### 2.2 Качество docstrings

**Хорошие примеры (Google-style):**
- Классы с полными описаниями: `MetricResult`, `LevelResult`, `AnalysisResult`
- Методы с описаниями: `_load_schemas`, `_validate_config` в `ConfigManager`

**Проблемы:**
1. Короткие docstrings — большинство методов имеют только однострочное описание
2. Нет описания параметров — `Args:` отсутствует в большинстве методов
3. Нет описания возвращаемых значений — `Returns:` отсутствует
4. Нет примеров использования — `Example:` практически нигде нет
5. Нет описания исключений — `Raises:` отсутствует

## 3. Проблемы для Sphinx

### 3.1 Устаревшие RST файлы

| Файл | Проблема |
|---|---|
| `docs/api/gimbal_analyze.parser.*.rst` | Парсер SimpleBGC устарел |
| `docs/api/gimbal_analyze.gui.*.rst` | `gimbal_analyze/gui/` устарел, есть `klinlog_gui/` |
| `docs/api/gimbal_analyze.tests.*.rst` | Тесты не нужно документировать |
| `docs/api/gimbal_analyze.utils.unit_conversion.rst` | Дублирует `unit_converter.py` |

### 3.2 Отсутствующие RST файлы

| Модуль | Есть ли RST |
|---|---|
| `gimbal_analyze.config.runtime_config` | Нет |
| `gimbal_analyze.config.metric_config_selector` | Нет |
| `gimbal_analyze.config.hardware_config` | Нет |
| `gimbal_analyze.data.adapters.klin_log_adapter_v3` | Нет |
| `gimbal_analyze.data.synchronization.field_mapper_v3` | Нет |
| `gimbal_analyze.preprocessing.angular_jump_corrector` | Нет |
| `gimbal_analyze.analysis.adaptive_analyzer` | Нет |
| `gimbal_analyze.analysis.attack_segmenter` | Нет |
| `klinlog_gui.*` (все модули GUI) | Нет |

### 3.3 Несовместимости

| Проблема | Описание |
|---|---|
| `sys.path.insert(0, os.path.abspath('..'))` | Работает только при запуске из `docs/` |
| `gimbal_analyze.gui.*` в RST | Модуль устарел, вызовет ошибку импорта |
| `gimbal_analyze.parser.*` в RST | Модуль устарел, вызовет ошибку импорта |
| `gimbal_analyze.tests.*` в RST | Тесты не должны быть в API docs |
| ссылки на корневой `config/` или удалённые wrapper-скрипты | Больше не соответствуют runtime-пути и должны быть заменены на пакетные конфиги |

## 4. Оценка готовности

### 4.1 Общая оценка

| Критерий | Оценка | Комментарий |
|---|---|---|
| Покрытие docstrings | 58% | Базовые классы и критичные анализаторы улучшены, но многие методы всё ещё без Args/Returns |
| Качество docstrings | 48% | В ключевых L2/L4 добавлены circular-aware пояснения, но формат нужно унифицировать |
| Актуальность RST | 35% | Устаревшие файлы ещё есть, при этом появились новые актуальные модули для документирования |
| Конфигурация Sphinx | 82% | Стало лучше после перехода на пакетные конфиги, но нужны правки ссылок и автогенерации |
| Готовность к сборке | 52% | Ближе к рабочей, но сборку всё ещё могут ломать устаревшие RST и недостающие модули API |

### 4.2 Что работает

- `conf.py` настроен правильно (autodoc, napoleon, viewcode)
- Основные классы имеют docstrings
- Есть `index.rst` с хорошей структурой
- Есть `metrics.rst` для документации метрик

### 4.3 Что не работает

- Устаревшие RST файлы ссылаются на удалённые модули
- Отсутствуют RST файлы для новых модулей
- Docstrings не содержат Args/Returns/Example
- Нет документации для klinlog_gui
- Нет документации для конфигурационных модулей

## 5. План улучшения

### Шаг 1. Очистка устаревших RST файлов

**Удалить:**
- `docs/api/gimbal_analyze.gui.*.rst`
- `docs/api/gimbal_analyze.parser.*.rst`
- `docs/api/gimbal_analyze.tests.*.rst`
- `docs/api/gimbal_analyze.utils.unit_conversion.rst`

**Дополнить:**
- пересобрать API-дерево для актуальных модулей `analysis/`, `config/`, `data/`, `preprocessing/` и `klinlog_gui/`
- отдельно зафиксировать `gimbal_analyze.config.metric_config_selector` и `gimbal_analyze.analysis.attack_segmenter`

**Оценка:** 1.5 часа

### Шаг 2. Обновить index.rst и api/gimbal_analyze.rst

**Изменить:**
- убрать ссылки на устаревшие пакеты и root-level config-артефакты
- добавить ссылки на новые/актуальные пакеты:
  - `gimbal_analyze.config`
  - `gimbal_analyze.config.metric_config_selector`
  - `gimbal_analyze.data.synchronization`
  - `gimbal_analyze.preprocessing`
  - `gimbal_analyze.analysis.attack_segmenter`
  - `klinlog_gui`

**Оценка:** 2 часа

### Шаг 3. Сгенерировать новые RST файлы

**Рекомендуемый запуск через shell-скрипт:** [`docs/build_sphinx.sh`](docs/build_sphinx.sh:1)

```bash
bash docs/build_sphinx.sh
```

Если нужен только API-слой без HTML-сборки, допустим ручной запуск:

```bash
cd docs/
sphinx-apidoc -o api/ ../gimbal_analyze/
```

**Оценка:** 30-60 минут

### Шаг 3.1 Адаптировать Sphinx под [`klinlog_gui`](klinlog_gui:1) как публичный GUI-пакет

**Что сделать:**
- проверить, что [`docs/conf.py`](docs/conf.py:9-65) включает актуальный import path для `klinlog_gui`;
- добавить `klinlog_gui` в API-дерево документации без смешивания с устаревшим `gimbal_analyze.gui`;
- оставить в автодоке только публичные точки входа GUI (например, [`klinlog_gui/main_window.py`](klinlog_gui/main_window.py:1), [`klinlog_gui/analysis_tab.py`](klinlog_gui/analysis_tab.py:1), [`klinlog_gui/visualization_tab.py`](klinlog_gui/visualization_tab.py:1));
- исключить внутренние worker/helper-модули из пользовательской документации, если они не являются контрактом для end-user.

**Оценка:** 1-2 часа

### Шаг 3.2 Добавить пользовательский guide отдельно от autodoc

**Что сделать:**
- создать отдельный guide в [`docs/`](docs:1) для сценариев работы в GUI;
- описать запуск приложения, загрузку логов, выбор режима анализа, интерпретацию результатов и типовые ошибки;
- добавить ссылки из главного индекса документации и/или из GUI help-меню;
- не смешивать пользовательские инструкции с API-autodoc.

**Оценка:** 2-4 часа

### Шаг 4. Улучшить docstrings в коде

**Приоритет 1 (критичные модули):**
- `gimbal_analyze/analysis/adaptive_analyzer.py`
- `gimbal_analyze/analysis/integrator.py`
- `gimbal_analyze/analysis/level1.py`
- `gimbal_analyze/analysis/level2.py`
- `gimbal_analyze/analysis/level3.py`
- `gimbal_analyze/analysis/level4.py`
- `gimbal_analyze/analysis/level5.py`
- `gimbal_analyze/analysis/level6.py`
- `gimbal_analyze/config/metric_config_selector.py`

**Приоритет 2 (важные модули):**
- `gimbal_analyze/config/*.py`
- `gimbal_analyze/data/synchronization/field_mapper_v3.py`
- `gimbal_analyze/preprocessing/*.py`

**Приоритет 3 (GUI):**
- `klinlog_gui/config_editor.py`
- `klinlog_gui/analysis_tab.py`
- `klinlog_gui/visualization_tab.py`
- `klinlog_gui/main_window.py`

**Что дополнять в docstrings:**
- описание контракта метода;
- `Args`, `Returns`, при необходимости `Raises`;
- формулы расчёта метрик, если метод содержит нетривиальную математику, circular-aware preprocessing или fallback-логику;
- краткий `Example` для публичных API и сложных helper-методов, если это помогает Sphinx/autodoc;
- явное указание provenance/source_fields для fallback-веток в конфиг-зависимых расчётах.
- для шагов генерации документации — обновить shell-скрипт [`docs/build_sphinx.sh`](docs/build_sphinx.sh:1) и проверку его запуска в CI/локально.

**Формат docstrings:**
```python
def analyze(self, data: pd.DataFrame) -> LevelResult:
    """Анализ уровня N с адаптацией к доступным данным.
    
    Args:
        data: DataFrame с нормализованными данными лога.
              Должен содержать поля, указанные в required_fields.
    
    Returns:
        LevelResult с метриками уровня.
        
    Raises:
        ValueError: Если data пустой или не содержит required_fields.
        
    Example:
        >>> analyzer = AdaptiveLevel1Analyzer()
        >>> result = analyzer.analyze(df)
        >>> print(result.metrics)
    """
```

**Оценка:** 18-28 часов (2.5-3.5 дня)

### Шаг 5. Настроить автогенерацию RST

**Файл:** `docs/conf.py`

```python
# Автоматическая генерация RST при изменении кода
extensions.append('sphinx.ext.autosummary')
autosummary_generate = True
```

**Оценка:** 1 час

### Шаг 6. Добавить документацию метрик

**Файл:** `docs/metrics.rst`

Обновить таблицу метрик L1-L6 с актуальными формулами и порогами.

**Оценка:** 4-6 часов

### Шаг 7. Настроить CI для сборки документации

**Файл:** `.github/workflows/docs.yml`

```yaml
name: Build Docs
on: [push, pull_request]
jobs:
  docs:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Setup Python
        uses: actions/setup-python@v4
      - name: Install Sphinx
        run: pip install sphinx sphinx-rtd-theme
      - name: Build docs
        run: cd docs && make html
```

**Оценка:** 2 часа

## 6. Сводная оценка

| Шаг | Описание | Время | Приоритет |
|---|---|---|---|
| 1 | Очистка устаревших RST | 1 ч | Высокий |
| 2 | Обновить index.rst и api/*.rst | 2 ч | Высокий |
| 3 | Сгенерировать новые RST и адаптировать GUI/Sphinx-слой | 3.5-7 ч | Высокий |
| 4 | Улучшить docstrings в коде | 18-28 ч | Высокий |
| 5 | Настроить автогенерацию RST | 1 ч | Средний |
| 6 | Добавить документацию метрик | 4-6 ч | Средний |
| 7 | Настроить CI для сборки | 2 ч | Низкий |
| **Итого** | | **31.5-47 часов** | - |

## 7. Итоговая оценка готовности

| Критерий | Текущее | После улучшения |
|---|---|---|
| Покрытие docstrings | 50% | 90%+ |
| Качество docstrings | 40% | 85%+ |
| Актуальность RST | 30% | 95%+ |
| Готовность к сборке | 40% | 95%+ |

**Вывод:** Проект частично автодокументирован. Основные классы имеют docstrings, но:
- Много устаревших RST файлов
- Отсутствуют docstrings для методов (Args/Returns/Example)
- Нет документации для GUI и новых модулей
- Сборка Sphinx сейчас завершится с ошибками

**Рекомендация:** Начать с Шага 1-3 (очистка и генерация RST), затем постепенно улучшать docstrings (Шаг 4).

## 8. Связанные документы

- [`plans/settings_tab_config_editors_refactor_20260421.md`](plans/settings_tab_config_editors_refactor_20260421.md)
- [`plans/config_consolidation_plan_20260421.md`](plans/config_consolidation_plan_20260421.md)
- [`plans/full_codebase_inspection_report_20260420.md`](plans/full_codebase_inspection_report_20260420.md)
