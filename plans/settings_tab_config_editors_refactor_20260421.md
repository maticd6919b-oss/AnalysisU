# План рефакторинга вкладки «Настройки» и редакторов конфигураций

Дата: 2026-04-21

## 1. Текущее состояние

### 1.1 Файлы конфигураций в `gimbal_analyze/config/`

| Файл | Класс | Статус |
|---|---|---|
| `hardware_config.yaml` | `HardwareConfig` | ✅ Активен |
| `runtime_config.yaml` | `RuntimeConfig` | ✅ Активен |
| `runtime_config.yaml.backup` | - | ❌ Удалить |
| `config_manager.py` | `ConfigManager` | ✅ Центральный менеджер |
| `metric_config.py` | `MetricConfig` | ✅ Активен |
| `hardware_config.py` | `HardwareConfig` | ✅ Активен |
| `runtime_config.py` | `RuntimeConfig` | ✅ Активен |
| `data_sources_config.py` | - | ❌ Устарел |
| `yaml_config_loader.py` | - | ❌ Устарел |
| `validation_config.py` | - | ❌ Устарел |
| `metric_config_selector.py` | - | ❓ Проверить использование |
| `schema/*.json` | - | ❌ Не используются |

### 1.2 Файлы конфигураций в `config/` (корень)

| Файл | Назначение | Статус |
|---|---|---|
| `metric_config_klinlog.yaml` | Метрики L1-L6 | ✅ Активен |
| `field_mapper_klinlog.yaml` | Маппинг полей | ✅ Активен |
| `data_sources.json` | Источники данных | ❓ Проверить |
| `validation_rules.json` | Правила валидации | ❓ Проверить |

### 1.3 GUI редакторы

| Файл | Класс | Статус |
|---|---|---|
| `klinlog_gui/config_editor.py` | `ConfigEditorWidget` | ✅ Активен, есть режимы |
| `klinlog_gui/settings_tab.py` | `SettingsTab` | ✅ Обёртка |

### 1.4 Текущие режимы отображения в ConfigEditorWidget

| Режим | Описание | Реализация |
|---|---|---|
| **Все** | Плоская таблица «Ключ | Значение» | ✅ Есть |
| **Пороги** | Таблица метрик с Good/Warning/Critical/Ед./Описание | ✅ Есть |
| **Численные** | Только числовые поля | ✅ Есть |
| **Описания** | Description + display_name + category | ✅ Есть |

## 2. Проблемы

**Вывод по сроку:** полный объём плана в текущем виде не укладывается в 2 часа даже с AI-помощником. Реалистично: **MVP-фаза 0 за 1.5-2.5 часа**, а остальное — отдельными итерациями.

### 2.1 ConfigEditorWidget

| Проблема | Описание | Приоритет |
|---|---|---|
| Нет редактирования порогов в режиме «Пороги» | Таблица только для просмотра, нельзя изменить значения | ВЫСОКИЙ |
| Нет валидации при редактировании | Можно ввести некорректные значения | ВЫСОКИЙ |
| Нет undo/redo | Случайные изменения нельзя отменить | СРЕДНИЙ |
| Нет поиска/фильтра | Трудно найти нужную метрику | СРЕДНИЙ |
| Нет группировки по уровням | Все метрики вперемешку | СРЕДНИЙ |

### 2.2 Конфигурационные файлы

| Проблема | Описание | Приоритет |
|---|---|---|
| `runtime_config.yaml.backup` | Мусор в репозитории | ВЫСОКИЙ |
| Устаревшие модули | `data_sources_config.py`, `yaml_config_loader.py`, `validation_config.py` | ВЫСОКИЙ |
| JSON схемы не используются | `schema/*.json` — мёртвый код | СРЕДНИЙ |
| Дублирование путей | `config_manager.py` хранит пути, `config_editor.py` дублирует | СРЕДНИЙ |

### 2.3 Отсутствующие конфиги

| Конфиг | Зачем нужен | Приоритет |
|---|---|---|
| `field_mapper_klinlog.yaml` | Нет класса-обёртки, читается напрямую | СРЕДНИЙ |
| GUI preferences | Настройки интерфейса (темы, размеры) | НИЗКИЙ |

## 3. Целевая архитектура

### 3.1 Структура конфигураций

```
gimbal_analyze/config/
├── config_manager.py          # Центральный менеджер (единая точка)
├── hardware_config.py         # HardwareConfig (FOV, камера)
├── hardware_config.yaml       # Данные hardware
├── runtime_config.py          # RuntimeConfig (режим анализа, GUI)
├── runtime_config.yaml        # Данные runtime
├── metric_config.py           # MetricConfig (метрики L1-L6)
├── field_mapper_config.py     # FieldMapperConfig (НОВЫЙ)
└── schema/                    # Удалить (не используются)
```

### 3.2 ConfigEditorWidget — целевое состояние

```
ConfigEditorWidget
├── Выбор конфига (QComboBox)
│   ├── Runtime config
│   ├── Hardware config
│   ├── Metric config (KlinLog)
│   └── Field mapper config (НОВЫЙ)
│
├── Режим отображения (QComboBox)
│   ├── Все (flat table, editable)
│   ├── Пороги (metric thresholds table, editable)
│   ├── Численные (numeric only)
│   └── Описания (descriptions only)
│
├── Поиск/фильтр (QLineEdit) — НОВЫЙ
│
├── Таблица (QTableWidget)
│   └── Контекстное меню:
│       ├── Undo (Ctrl+Z) — НОВОЕ
│       ├── Redo (Ctrl+Y) — НОВОЕ
│       └── Reset to default — ЕСТЬ
│
└── Preview (QTextEdit)
    └── YAML/JSON preview, editable
```

## 4. Пошаговый план

### Фаза 0. Быстрый MVP для редактора настроек

Цель: убрать явные мусорные файлы и добавить поддержку `field_mapper_klinlog` в существующий редактор без тяжёлого UX-рефакторинга.

**Состав фазы:**
- удалить `runtime_config.yaml.backup`;
- проверить и убрать реально неиспользуемые устаревшие модули;
- добавить `field_mapper_klinlog` в `ConfigEditorWidget` как новый target;
- подключить чтение/сохранение через `ConfigManager` без новой архитектуры редактора;
- не делать undo/redo, группировку по уровням и сложный поиск в этой итерации.

**Оценка:** 1.5-2.5 часа

### Фаза 1. Расширение редактора и валидация

### Шаг 1. Очистка устаревших файлов

**Что удалить:**
- `gimbal_analyze/config/runtime_config.yaml.backup`
- `gimbal_analyze/config/data_sources_config.py`
- `gimbal_analyze/config/yaml_config_loader.py`
- `gimbal_analyze/config/validation_config.py`
- `gimbal_analyze/config/schema/` (вся директория)
- `gimbal_analyze/config/metric_config_selector.py` (если не используется)

**Проверить:**
- Импорт `data_sources_config` — если есть, заменить на `config_manager`
- Импорт `yaml_config_loader` — если есть, заменить на `config_manager`
- Импорт `validation_config` — если есть, заменить на `config_manager`
- Использование `metric_config_selector` — если есть, оценить

**Оценка:** 2-3 часа

### Шаг 2. Создать FieldMapperConfig

**Файл:** `gimbal_analyze/config/field_mapper_config.py`

```python
class FieldMapperConfig:
    """Конфигурация маппинга полей KlinLog."""
    
    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path
        self.manager = get_config_manager()
        self._config: Optional[Dict[str, Any]] = None
        self._load_config()
    
    def get_config(self) -> Dict[str, Any]:
        ...
    
    def get_field_mapping(self, field_name: str) -> Optional[str]:
        """Получить стандартное имя для raw-поля."""
        ...
    
    def get_scaling_factor(self, field_name: str) -> float:
        """Получить коэффициент масштабирования."""
        ...
```

**Добавить в ConfigEditorWidget:**
```python
ConfigTarget(
    key="field_mapper",
    label="Field mapper config",
    path=base_dir / "config" / "field_mapper_klinlog.yaml",
    config_type="field_mapper_klinlog",
    format="yaml",
    default_factory="field_mapper",
)
```

**Примечание:** если `FieldMapperConfig` не нужен как отдельный класс для текущего UX, этот шаг лучше упростить до регистрации нового target в [`ConfigEditorWidget`](klinlog_gui/config_editor.py:1) и не вводить лишнюю обёртку.

**Оценка:** 1-2 часа

### Шаг 3. Улучшить режим «Пороги» — редактирование

**Текущее:** Таблица только для просмотра

**Целевое:**
- Ячейки Good/Warning/Critical — редактируемые
- Валидация при вводе (только числа > 0)
- При изменении — обновление preview и `current_data`
- Кнопка «Применить» для сохранения

**Реализация:**
```python
def _render_data(self):
    ...
    if self.display_mode == "thresholds":
        # Сделать ячейки 1-3 редактируемыми
        for row_idx in range(len(rows)):
            for col_idx in [1, 2, 3]:  # Good, Warning, Critical
                item = self.editor_table.item(row_idx, col_idx)
                if item:
                    item.setFlags(item.flags() | Qt.ItemIsEditable)
```

**Оценка:** 3-4 часа

### Шаг 4. Добавить поиск/фильтр

**Файл:** `klinlog_gui/config_editor.py`

```python
# В init_ui():
self.search_edit = QLineEdit()
self.search_edit.setPlaceholderText("Поиск по имени метрики...")
self.search_edit.textChanged.connect(self._on_search_changed)
layout.addWidget(self.search_edit)

def _on_search_changed(self, text: str):
    """Фильтрация строк таблицы по тексту поиска."""
    for row in range(self.editor_table.rowCount()):
        match = False
        for col in range(self.editor_table.columnCount()):
            item = self.editor_table.item(row, col)
            if item and text.lower() in item.text().lower():
                match = True
                break
        self.editor_table.setRowHidden(row, not match)
```

**Оценка:** 2-3 часа

### Шаг 5. Добавить undo/redo

**Файл:** `klinlog_gui/config_editor.py`

```python
from PyQt5.QtGui import QUndoStack, QUndoCommand

class ConfigEditCommand(QUndoCommand):
    def __init__(self, editor, row, col, old_value, new_value):
        super().__init__()
        self.editor = editor
        self.row = row
        self.col = col
        self.old_value = old_value
        self.new_value = new_value
    
    def undo(self):
        self.editor.editor_table.item(self.row, self.col).setText(self.old_value)
    
    def redo(self):
        self.editor.editor_table.item(self.row, self.col).setText(self.new_value)

# В ConfigEditorWidget:
self.undo_stack = QUndoStack(self)

def _on_cell_changed(self, row, col):
    item = self.editor_table.item(row, col)
    if item:
        # Найти старое значение в current_data
        old_value = self._get_old_value(row, col)
        new_value = item.text()
        if old_value != new_value:
            cmd = ConfigEditCommand(self, row, col, old_value, new_value)
            self.undo_stack.push(cmd)
```

**Оценка:** 4-6 часов

### Шаг 6. Добавить группировку по уровням для метрик

**Файл:** `klinlog_gui/config_editor.py`

В режиме «Пороги» — добавить заголовки уровней:

```
=== Уровень L1: Стабильность IMU ===
l1_imu_stability_roll  | 0.5 | 1.0 | 2.0 | градусы | ...
l1_error_yaw_raw       | 1.0 | 2.0 | 4.0 | градусы | ...

=== Уровень L2: Точность наведения ===
l2_tracking_error_pitch | 1.0 | 3.0 | 5.0 | градусы | ...
```

**Реализация:**
- Использовать `QTableWidget.setSpan()` для заголовков уровней
- Или заменить на `QTreeWidget` с узлами-уровнями

**Оценка:** 3-4 часа

### Шаг 7. Обновить ConfigManager для field_mapper

**Файл:** `gimbal_analyze/config/config_manager.py`

Добавить в `DEFAULT_CONFIG_PATHS`:
```python
'field_mapper_klinlog': 'config/field_mapper_klinlog.yaml',
```

Добавить в `_get_default_config`:
```python
'field_mapper_klinlog': {
    'version': '1.0',
    'field_mapping': {...},
    'scaling_factors': {...},
}
```

**Оценка:** 1-2 часа

## 5. Сводная оценка

| Фаза | Описание | Время | Приоритет |
|---|---|---|---|
| 0 | MVP: очистка + новый target в ConfigEditorWidget + базовая связка с ConfigManager | 1.5-2.5 ч | ВЫСОКИЙ |
| 1 | Редактирование порогов + валидация | 3-4 ч | ВЫСОКИЙ |
| 2 | Поиск/фильтр + группировка по уровням | 5-7 ч | СРЕДНИЙ |
| 3 | Undo/redo + полировка UX | 4-6 ч | НИЗКИЙ |
| **Итого** | | **13.5-19.5 часов** | - |

## 6. Рекомендуемый порядок

1. **Фаза 0** — дать рабочий минимум без лишней архитектуры
2. **Фаза 1** — редактирование порогов и валидация
3. **Фаза 2** — поиск, фильтр, группировка
4. **Фаза 3** — undo/redo, если останется бюджет времени

## 7. Связанные документы

- [`plans/preprod_assessment_critical_issues_20260420.md`](preprod_assessment_critical_issues_20260420.md)
- [`plans/full_codebase_inspection_report_20260420.md`](full_codebase_inspection_report_20260420.md)
- [`plans/legacy_cleanup_for_preprod_20260417.md`](legacy_cleanup_for_preprod_20260417.md)
