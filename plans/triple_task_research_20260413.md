# Исследование по трём задачам: метрики, конфигурируемые метрики, attack_state и tracking_mode

Дата: 2026-04-13 — обновлено 2026-05-25

Связанные документы:
- [`plans/analysis_metrics_improvement_report_20260410.md`](analysis_metrics_improvement_report_20260410.md)
- [`plans/clean_architecture_and_refactor_plan_20260413.md`](clean_architecture_and_refactor_plan_20260413.md)
- [`plans/fixes_runtime_stability_and_canonical_mapping_20260515.md`](fixes_runtime_stability_and_canonical_mapping_20260515.md)
- [`config/metric_config_klinlog.yaml`](../config/metric_config_klinlog.yaml)
- [`gimbal_analyze/analysis/quality_validator_v2/klinlog_messages.json`](../gimbal_analyze/analysis/quality_validator_v2/klinlog_messages.json)

---

## Актуализированный архитектурный контракт

- `attack_state`, `tracking_status` и другие latch-like boolean fields должны нормализоваться на уровне парсера до любого анализа.
- Для `attack_state` нужен контракт удержания состояния: значение `1` сохраняется до следующего `0`.
- Сегментация эпизодов — отдельный шаг после parser-level normalization, а не замена нормализации.
- И для режима атаки, и для режима сопровождения единый порядок такой:
  1. parser-level normalization для latch-like boolean fields;
  2. сегментация эпизодов;
  3. per-episode анализ;
  4. робастная агрегация по эпизодам.
- `AttackSegmenter` и `TrackingSegmenter` должны работать только на уже нормализованных данных.
- Робастная итоговая оценка должна строиться по эпизодам, а не по всему логу целиком.

## Задача 1. Состояние метрик: что сделано, что предстоит, что улучшить

### 1.1.b Дополнительное выравнивание runtime-контракта (2026-05-26)

- [`Level1Analyzer`](../gimbal_analyze/analysis/level1.py:39) больше не обязан шуметь warning'ами о legacy `epsilon_*`, если вход уже соответствует современному KlinLog-контракту.
- Real-log проверки после выравнивания L1 продолжают проходить, включая [`tests/test_shadow_compare_migration.py`](../tests/test_shadow_compare_migration.py:1) и [`tests/test_integrator_report_alignment_real_log.py`](../tests/test_integrator_report_alignment_real_log.py:1).
- Это снижает ложный шум при оценке качества миграции в `shadow_compare` и делает real-log regression более читабельным.

### 1.1.a Текущее подтверждённое состояние (2026-05-25)

- [`MetricEngine`](../gimbal_analyze/analysis/metric_engine.py:377) работает как безопасный declarative слой через [`FunctionRegistry`](../gimbal_analyze/analysis/metric_engine.py:87).
- Real-log проверки [`tests/test_metric_engine.py`](../tests/test_metric_engine.py:1), [`tests/test_shadow_compare_migration.py`](../tests/test_shadow_compare_migration.py:1) и [`tests/test_integrator_report_alignment_real_log.py`](../tests/test_integrator_report_alignment_real_log.py:1) проходят.
- В `shadow_compare` на real-log уже видны `migration_candidates` и `blocked_metrics`, а переходный контракт отчёта и metadata подтверждён.
- Конфиг метрик уже переведён к более детерминированному и provenance-явному виду для уровней L4–L6.

### 1.1.c Точечная миграция shadow_compare-кандидатов (2026-05-26)

- [`l4_forcing_total`](../gimbal_analyze/config/data/metric_config_klinlog.yaml:429) переведён в декларативный путь без hardcoded special-case в adaptive-анализаторе.
- [`l5_attack_transitions`](../gimbal_analyze/config/data/metric_config_klinlog.yaml:482) и [`l5_uav_speed_variation`](../gimbal_analyze/config/data/metric_config_klinlog.yaml:498) теперь считаются через конфиг/универсальный path, а не через отдельные bespoke-ветки.
- [`tracking_status`](../gimbal_analyze/data/parsers/klin_log_parser_v4.py:515) и [`tracker_state`](../gimbal_analyze/data/parsers/klin_log_parser_v4.py:515) выровнены как симметричные alias-колонки на parser level и в tracking-ветках L4/L5.
- После каждого переноса real-log delta-check продолжает проходить без регрессий в [`tests/test_shadow_compare_migration.py`](../tests/test_shadow_compare_migration.py:1) и [`tests/test_integrator_report_alignment_real_log.py`](../tests/test_integrator_report_alignment_real_log.py:1).

### 1.1.d Актуальный статус и следующий шаг (2026-05-27)

- Real-log regression после последней проверки остаётся стабильным: [`tests/test_metric_engine.py`](../tests/test_metric_engine.py:1), [`tests/test_shadow_compare_migration.py`](../tests/test_shadow_compare_migration.py:1) и [`tests/test_integrator_report_alignment_real_log.py`](../tests/test_integrator_report_alignment_real_log.py:1) проходят.
- В `L4` остаются кандидаты на точечную миграцию: [`l4_control_smoothness_pitch`](../gimbal_analyze/config/data/metric_config_klinlog.yaml:1), [`l4_pwm_variation_pitch`](../gimbal_analyze/config/data/metric_config_klinlog.yaml:1), [`l4_pwm_variation_yaw`](../gimbal_analyze/config/data/metric_config_klinlog.yaml:1).
- В `L5` остаются кандидаты на миграцию: [`l5_attack_transitions`](../gimbal_analyze/config/data/metric_config_klinlog.yaml:1), [`l5_uav_speed_variation`](../gimbal_analyze/config/data/metric_config_klinlog.yaml:1).
- Следующий безопасный цикл работы: переносить по одному кандидату в декларативный контур и после каждого переноса повторять real-log delta-check.

### 1.1.e Актуальный следующий этап после массовой миграции метрик (2026-06-03)

- Безопасный декларативный контур по уровням `L1`, `L2`, `L3`, `L4`, `L5`, `L6` уже существенно расширен; для `L4` и `L5` переведены также изолированные опасные хвосты, а для `L2` закрыта корреляционная динамика PWM/ошибка с сохранением спектрального fallback.
- `shadow_compare` стабилизирован как рабочий диагностический слой: подтверждён контракт `legacy_pipeline / metric_engine_pipeline`, исправлена передача runtime-переменных уровня `L1` (`fov_h`, `fov_v`) и добавлен отдельный real-log контрактный тест [`tests/test_shadow_compare_contract.py`](../tests/test_shadow_compare_contract.py:1).
- После этой стадии основной риск сместился с «объёма неперенесённых формул» на «поддержание двух параллельных вычислительных путей и отчётного слоя».

#### Рекомендуемые следующие шаги

1. **Зачистка остаточного legacy-кода**

- Пройтись по `L2`, `L4`, `L5` и отметить ветки, которые теперь являются только fallback-механизмом.
- Удалить мёртвый или дублирующий ручной расчёт там, где `MetricEngine` уже полностью покрывает метрику.
- Оставить в legacy только действительно отдельные fallback-сценарии или переходные ветки, которые ещё не сведены к единому контракту.

2. **Усиление `shadow_compare` как инструмента миграции**

- Добавить/расширить тесты так, чтобы они проверяли не только факт работы `shadow_compare`, но и:
  - попадание migrated-метрик в `configured_metrics`;
  - явную маркировку fallback-метрик;
  - корректные per-level summary для `L2`, `L4`, `L5` после миграции.
- Сохранить real-log regression как обязательную проверку после каждого следующего опасного изменения.

3. **Нормализация имён метрик и отчётного слоя**

- Развести внутренний идентификатор метрики и отображаемое имя для отчёта/GUI.
- Согласовать, какие имена живут в YAML/коде как технические идентификаторы, а какие отображаются пользователю.
- По возможности использовать русские технические термины в документации, `plans` и пользовательских текстах, а английские оставлять только для имён сущностей, API и конфигурационных ключей.

4. **Подготовка переключателя режимов в GUI**

- После зачистки legacy-веток подготовить GUI-переключатель режимов:
  - `legacy`
  - `metric_engine`
  - `shadow_compare`
- Делать это только после стабилизации отчётного контракта, чтобы GUI не переключал неоднородные или частично дублирующиеся пути.

5. **Не начинать новые массовые “опасные” миграции без явной цели**

- На текущем этапе почти все массовые безопасные batch уже закрыты.
- Дальше изменения затрагивают скорее методику и семантику метрик, чем технический перенос формул.
- Поэтому новые опасные изменения стоит делать только под конкретную цель: устранение оставшегося дублирования, уточнение физического смысла или подготовка GUI/отчётов.

#### Практический приоритет

1. Сначала зачистить остаточный legacy/fallback в `L2`, `L4`, `L5`.
2. Затем усилить `shadow_compare`-контракт и регрессионные проверки по migrated-уровням.
3. После этого переходить к переключателю режимов в GUI.

### 1.1 Что сделано

Согласно [`analysis_metrics_improvement_report_20260410.md`](analysis_metrics_improvement_report_20260410.md) и [`clean_architecture_and_refactor_plan_20260413.md`](clean_architecture_and_refactor_plan_20260413.md):

| Выполнено | Где |
|---|---|
| Система provenance для MetricResult: `native` / `derived` / `fallback` | [`base_analyzer.py`](../gimbal_analyze/analysis/base_analyzer.py:25) — поля `provenance_type`, `source_fields` |
| L6 приведён к прозрачному контракту с provenance | [`level6.py`](../gimbal_analyze/analysis/level6.py:27) — fallback-ветки помечены, source_fields указаны |
| Интегратор показывает provenance в отчёте | [`integrator.py`](../gimbal_analyze/analysis/integrator.py:731) — сводка provenance по каждому уровню |
| Конфиг метрик обновлён с provenance-заметками | [`metric_config_klinlog.yaml`](../config/metric_config_klinlog.yaml:36) — часть метрик помечена native/derived |
| Circular-aware обработка для углов | [`adaptive_analyzer.py`](../gimbal_analyze/analysis/adaptive_analyzer.py:359) — `_circular_residual_series`, `_principal_angle_series` |
| AngularJumpCorrector как preprocessing-слой | [`angular_jump_corrector.py`](../gimbal_analyze/preprocessing/angular_jump_corrector.py:1) |
| Адаптивные анализаторы L1-L6 | [`adaptive_analyzer.py`](../gimbal_analyze/analysis/adaptive_analyzer.py:1) — чтение метрик из YAML-конфига |
| ReducedAnalyze: пропуск уровней при нехватке данных | [`integrator.py`](../gimbal_analyze/analysis/integrator.py:396) |
| Confidence-калькулятор для доверия метрик | [`confidence_calculator.py`](../gimbal_analyze/analysis/confidence_calculator.py:1) |
| Tracking mode: отдельная сегментация и per-episode путь | [`integrator.py`](../gimbal_analyze/analysis/integrator.py:515), [`tracking_segmenter.py`](../gimbal_analyze/analysis/tracking_segmenter.py:1) |
| L2 больше не фильтрует tracking-данные скрыто | [`level2.py`](../gimbal_analyze/analysis/level2.py:205) |
| L4 уже содержит circular-aware preprocessing и residual helpers | [`level4.py`](../gimbal_analyze/analysis/level4.py:170) |

### 1.2 Что предстоит сделать

На основе анализа текущего кода уровней:

#### Критические проблемы

1. **L1 всё ещё завязан на устаревшие поля** — [`level1.py`](../gimbal_analyze/analysis/level1.py:54) требует `epsilon_raw`, `epsilon_filtered`, `epsilon_dot`, `yawspeed`, `delta_yaw_speed`, которых нет в KlinLog нативно. Для production v1 L1 нужно перестроить вокруг `target_angle_*`, `tracker_offset_*`, `tracker_state`.

2. **Дуализм стандартных и адаптивных анализаторов** — существуют две параллельные цепочки:
   - Стандартные: [`level1.py`](../gimbal_analyze/analysis/level1.py:19) ... [`level6.py`](../gimbal_analyze/analysis/level6.py:28) — hardcoded метрики
   - Адаптивные: [`adaptive_analyzer.py`](../gimbal_analyze/analysis/adaptive_analyzer.py:404) — читают из YAML, но fallback на `_evaluate_calculation` через `eval()`
   
   Проблема: при `use_adaptive_analyzers=True` используются одни формулы, при `False` — совсем другие. Результаты анализа могут радикально отличаться.

3. **metric_config_klinlog.yaml и стандартные анализаторы не связаны** — YAML определяет ~30 метрик, но [`level1.py`](../gimbal_analyze/analysis/level1.py:19) ни читает, ни пишет в эту конфигурацию. Конфиг обслуживает только адаптивные анализаторы.

#### По уровням

| Уровень | Что нужно сделать |
|---|---|
| L1 | Переписать вокруг `imu_angle_*`, `tracker_offset_*`, `target_angle_*`, `tracker_state`. Убрать зависимость от `epsilon_*`. Добавить provenance. |
| L2 | Привязать к `roll_pwm`, `pitch_pwm`, `yaw_pwm` через `KLIN_PWM_OUTPUT`. Ошибка управления — через `target_angle_*` минус `actual_*`. |
| L3 | Перестроить форсинг от `KLIN_FORSING_SUM/PROP/DIFF` и `KLIN_*_OUTPUT`. Гироскоп/акселерометр — от `GYRO_DATA_*`, `ACC_DATA_*` из `REALTIME_DATA_4`. |
| L4 | Строго привязать к `TRACKER_OFFSET_ANGLES`, `TRACKER_STATE`, `KLIN_DELTA_ANGLES`. Управляющие сигналы — от `GIMBAL_CONTROL`. |
| L5 | Оставить только подтверждённые поля. Убрать спекулятивные баллистические компенсации. Свести к: `attack_state`, `tracker_state`, `uav_airspeed`, `uav_alt`. |
| L6 | Сделать чистым агрегатором L1-L5 + `attack_state`. Не добавлять новую физику. |
| Tracking mode | Использовать тот же эпизодный конвейер, что и attack mode: parser-level normalization → `TrackingSegmenter` → per-episode анализ → robust aggregation. |

### 1.3 Что можно улучшить

1. **Унифицировать расчёт через конфиг** — убрать дублирование между стандартными и адаптивными анализаторами. Один движок расчёта, один источник порогов.

2. **Автоматическая валидация покрытия** — перед запуском анализа проверять, какие `required_fields` реально присутствуют в данных, и помечать недоступные метрики как `fallback` с `confidence=LOW`.

3. **Separation of concerns** — вынести расчёт конкретных метрик из классов уровней в отдельные calculation functions, которые можно конфигурировать.

4. **GUI должен показывать provenance** — пользователь должен видеть, какие метрики достоверны, а какие — оценки.

---

## Задача 2. Конфигурируемые метрики — концепция метапрограммирования

### 2.1 Текущее состояние конфигурации

[`metric_config_klinlog.yaml`](../config/metric_config_klinlog.yaml) уже задаёт декларативное описание метрик:

```yaml
l1_imu_stability_roll:
  level: 1
  description: Стабильность угла IMU по крену
  calculation: std(imu_angle_roll)
  required_fields: [imu_angle_roll]
  units: градусы
  thresholds: {good: 0.5, warning: 1.0, critical: 2.0}
  enabled: true
```

И `level_configuration` группирует метрики по уровням с весами.

Но **расчётный движок не завершён**:
- Адаптивные анализаторы используют `_evaluate_calculation()` через `eval()` — это хрупко
- Стандартные анализаторы полностью игнорируют конфиг
- Нет поддержки составных функций (напр. `circular_rmse`, `count_transitions`)

### 2.2 Предлагаемая архитектура метапрограммирования

```mermaid
flowchart TD
    A[metric_config.yaml] --> B[MetricEngine]
    B --> C[Function Registry]
    C --> D[std, mean, rmse, circular_std]
    C --> E[count_transitions, weighted_score]
    C --> F[Расширяемые пользовательские функции]
    B --> G[LevelAggregator]
    G --> H[L1: IMU стабильность]
    G --> I[L2: Точность наведения]
    G --> J[L3: Форсинг и датчики]
    G --> K[L4: Управляющие сигналы]
    G --> L[L5: Состояние системы]
    G --> M[L6: Интегральная оценка]
    B --> N[MetricResult с provenance]
```

### 2.3 Ключевые компоненты

#### 2.3.1 MetricEngine — движок расчёта

Единый движок, который:
1. Читает YAML-конфигурацию
2. Для каждой включённой метрики проверяет наличие `required_fields` в DataFrame
3. Вызывает зарегистрированную функцию расчёта
4. Формирует `MetricResult` с provenance

```python
class MetricEngine:
    def __init__(self, config_path: str):
        self.config = load_yaml(config_path)
        self.functions = FunctionRegistry()
        # Регистрируем стандартные функции
        self.functions.register('std', lambda s: s.std())
        self.functions.register('mean', lambda s: s.mean())
        self.functions.register('circular_std', circular_std)
        self.functions.register('circular_rmse', circular_rmse)
        self.functions.register('count_transitions', count_transitions)
        self.functions.register('weighted_score', weighted_score)
    
    def compute_metric(self, name: str, data: pd.DataFrame) -> MetricResult:
        cfg = self.config['metrics'][name]
        # Проверяем наличие полей
        missing = [f for f in cfg['required_fields'] if f not in data.columns]
        if missing:
            return fallback_result(name, missing)
        # Вычисляем
        value = self.functions.evaluate(cfg['calculation'], data)
        return MetricResult(
            name=name, value=value,
            threshold=cfg['thresholds']['warning'],
            provenance_type=cfg.get('provenance_type', 'derived'),
            source_fields=cfg.get('source_fields', cfg['required_fields'])
        )
```

#### 2.3.2 FunctionRegistry — реестр функций

Позволяет добавлять новые расчётные функции без изменения кода движка:

```python
class FunctionRegistry:
    def __init__(self):
        self._functions = {}
    
    def register(self, name: str, func: Callable):
        self._functions[name] = func
    
    def evaluate(self, expression: str, data: pd.DataFrame) -> float:
        # Парсим выражение и вызываем зарегистрированные функции
        # Без eval() — через безопасный парсер
        pass
```

#### 2.3.3 LevelAggregator — агрегатор уровня

Заменяет отдельные классы `Level1Analyzer`, `Level2Analyzer` и т.д.:

```python
class LevelAggregator:
    def __init__(self, level: int, engine: MetricEngine):
        self.level = level
        self.engine = engine
        self.metrics = engine.get_metrics_for_level(level)
    
    def analyze(self, data: pd.DataFrame) -> LevelResult:
        results = []
        for metric_name in self.metrics:
            if not self.engine.is_enabled(metric_name):
                continue
            result = self.engine.compute_metric(metric_name, data)
            results.append(result)
        return LevelResult(level=self.level, metrics=results)
```

### 2.4 Что даёт метапрограммирование

| Возможность | Текущее состояние | После внедрения |
|---|---|---|
| Добавить новую метрику | Правка кода анализатора + конфиг | Только правка YAML |
| Изменить пороги | Правка кода или конфига | Только YAML |
| Изменить уровень метрики | Правка кода | Только YAML |
| Добавить новую функцию расчёта | Правка анализатора | Plugin в FunctionRegistry |
| Отключить метрику | Правка кода | `enabled: false` в YAML |
| Внедрить метрику между L3 и L4 | Переписывать цепочку | Добавить секцию в YAML |

### 2.5 План внедрения

1. **Создать `MetricEngine` и `FunctionRegistry`** — центральный движок
2. **Мигрировать расчёты из адаптивных анализаторов** — они уже ближе к конфигурируемой модели
3. **Заменить `_evaluate_calculation` с `eval()`** на безопасный парсер выражений
4. **Мигрировать стандартные анализаторы** — L1 самый сложный, начать с L2/L3
5. **Сделать L6 чистым `LevelAggregator`** — он уже ближе всего к этому
6. **Удалить дуализм** — оставить только MetricEngine + LevelAggregator

### 2.6 Риски

- **Безопасность парсера** — `eval()` опасен; нужен whitelist-подход или собственный парсер
- **Обратная совместимость** — стандартные анализаторы могут давать другие результаты; нужны тесты-эталоны
- **Производительность** — универсальный движок может быть медленнее hardcoded-расчётов; для 100 Гц логов это допустимо

---

## Задача 3. Исследование поведения attack_state и сегментация эпизодов атаки

### 3.1 Семантика attack_state: подтверждённое latch-поведение

**Источник:** [`parser_klin/attack_state_raw.csv`](../parser_klin/attack_state_raw.csv)

`attack_state` — это **булевый latch-сигнал по событию**:
- При событии начала атаки записывается `True` / `1`
- Состояние **удерживается** до следующего события, записывающего `False` / `0`
- `0` означает завершение атаки

Это **не** частота 1 Гц в смысле регулярных отсчётов. Это **event-driven** поле: значение записывается только при изменении состояния. Парсер должен корректно обрабатывать эту семантику, распространяя последнее значение вперёд (forward-fill).

### 3.2 Реальные данные: 6 эпизодов атаки в тестовом логе

Из [`attack_state_raw.csv`](../parser_klin/attack_state_raw.csv) — 6 чётких эпизодов:

| Эпизод | Начало (сек) | Конец (сек) | Длительность (сек) |
|---|---|---|---|
| 1 | 51.9 | 86.7 | ~34.7 |
| 2 | 364.1 | 399.7 | ~35.6 |
| 3 | 636.3 | 674.0 | ~37.7 |
| 4 | 878.5 | 904.0 | ~25.5 |
| 5 | 1058.3 | 1089.4 | ~31.1 |
| 6 | 1368.4 | 1401.4 | ~33.0 |

**Выводы:**
- Атаки длительностью ~25-38 сек — это **нормально** и подтверждается изменением `uav_pitch` при наведении на цель
- В одном логе может быть **4-6 заходов** на атаку
- Между атаками — длительные паузы (от ~277 сек до ~180 сек)

### 3.3 Текущее использование в коде

#### 3.3.1 Фильтрация по парадигме в AdaptiveAnalyzer

В [`adaptive_analyzer.py`](../gimbal_analyze/analysis/adaptive_analyzer.py:58):

```python
if self.paradigm == "attack" and "attack_state" in data.columns:
    if (data["attack_state"] > 0).any():
        filtered = data[data["attack_state"] > 0].copy()
        return filtered
    else:
        return data  # Если все <= 0, фильтрация не применяется
```

**Проблема:** фильтрует все строки с `attack_state > 0` в один общий кусок, **не разделяя на эпизоды**.

#### 3.3.2 Управление фильтрацией в интеграторе

В [`integrator.py`](../gimbal_analyze/analysis/integrator.py:336):

```python
if not self.enable_attack_filtering:
    processed_data[col] = 0  # Полностью отключает фильтрацию
```

#### 3.3.3 Метрики L5

В [`adaptive_analyzer.py`](../gimbal_analyze/analysis/adaptive_analyzer.py:1121):

```python
# l5_attack_percentage: mean(attack_state) * 100
# l5_attack_transitions: count_transitions(attack_state) — переходы 0->1
```

### 3.4 Ключевая проблема: парсинг latch-сигнала

Проблема не в анализаторе, а в **парсере/preprocessing**. Если парсер не выполняет forward-fill для `attack_state`, то между двумя событиями (начало и конец атаки) в DataFrame стоят NaN или 0 вместо 1. Это ломает фильтрацию.

**Контракт для булевых latch-like полей:**
1. Парсер получает event-driven значение `attack_state`
2. При сборке широкого DataFrame выполняется **forward-fill**: значение `1` удерживается до появления `0`
3. Только после этого `AttackSegmenter` может корректно сегментировать

```mermaid
flowchart LR
    A[Сырые события attack_state] --> B[Forward-fill в парсере]
    B --> C[DataFrame с latch-сигналом]
    C --> D[AttackSegmenter]
    D --> E[Эпизоды атаки]
```

### 3.5 Подтверждённые альтернативные признаки атаки

Даже при корректном `attack_state`, полезно иметь кросс-проверку. Из реальных данных подтверждены:

| Признак | Поле | Подтверждение | Вес в эвристике |
|---|---|---|---|
| **Пикирование БПЛА** | `uav_pitch` | Резкое изменение тангажа при заходе на цель | 0.30 |
| **Активация форсинга** | `forcing_sum`, `forcing_prop`, `forcing_diff` | Включение форсинга в режиме атаки | 0.30 |
| **Захват цели трекером** | `tracker_state` | Переход в состояние захвата | 0.25 |
| **Изменение управления** | `yaw_control_angle`, `pitch_control_angle` | Активное наведение | 0.15 |

### 3.6 Согласованная стратегия: segment -> per-episode -> robust aggregation

**Ключевое решение:** AttackSegmenter нужен, но анализ **не должен** сводиться к простому суммированию метрик по всем атакам.

```mermaid
flowchart TD
    A[Сырой лог] --> B[Preprocessing: forward-fill attack_state]
    B --> C[AttackSegmenter]
    C --> D[Эпизод 1: L1-L6]
    C --> E[Эпизод 2: L1-L6]
    C --> F[Эпизод N: L1-L6]
    D --> G[Per-episode MetricResults]
    E --> G
    F --> G
    G --> H[Robust Aggregation]
    H --> I[Сводный отчёт по логу]
```

#### 3.6.1 Почему не simple sum/mean

| Подход | Проблема |
|---|---|
| `mean` по всем атакам | Один сильный эпизод маскирует один плохой |
| `sum` | Зависит от количества атак, не отражает качество |
| `best-case` | Слишком оптимистично, скрывает проваленные заходы |

#### 3.6.2 Рекомендуемая агрегация

```python
class AttackAggregator:
    """Агрегация результатов по эпизодам атаки."""
    
    def aggregate(self, episode_results: List[LevelResult]) -> AggregatedResult:
        return AggregatedResult(
            # worst-case: самый плохой скор среди всех эпизодов
            worst_case=min(ep.overall_score for ep in episode_results),
            # median: типичное качество атаки
            median=statistics.median(ep.overall_score for ep in episode_results),
            # Доля успешных эпизодов (score >= 0.8)
            success_rate=sum(1 for ep in episode_results if ep.overall_score >= 0.8) / len(episode_results),
            # Вес по длительности: более длинные атаки важнее
            duration_weighted=self._weighted_by_duration(episode_results),
            # Детализация по каждому эпизоду
            per_episode=episode_results,
            # Количество эпизодов
            episode_count=len(episode_results),
        )
```

#### 3.6.3 Итоговый показатель для production

Для оценки готовности БПЛА к атаке рекомендуется **двухуровневый итог**:

1. **Per-episode** — метрики L1-L6 по каждому заходу отдельно
2. **Overall summary** — `worst_case` + `success_rate` + `per_episode details`

Это даёт:
- Честную оценку: если 5 из 6 заходов успешны, а 1 провален — это видно
- Информативность: можно анализировать, какие именно заходы хуже
- Агрегированный скор для быстрого принятия решений

### 3.7 Влияние на архитектуру

#### Изменения в данных

| Компонент | Что меняется |
|---|---|
| Парсер/preprocessing | Forward-fill для `attack_state` и аналогичных latch-полей |
| `AnalysisResult` | Поддержка списка эпизодов + агрегации |
| `AnalysisIntegrator` | Вызов `AttackSegmenter` перед `analyze_all()` |
| Отчёты | Показывать per-episode и overall summary |
| GUI | Отображение результатов по эпизодам атаки |

#### Новый класс AttackEpisode

```python
@dataclass
class AttackEpisode:
    idx: int                    # порядковый номер эпизода (1-based)
    start_idx: int              # начальный индекс в DataFrame
    end_idx: int                # конечный индекс в DataFrame
    start_time: float           # время начала (сек)
    end_time: float             # время конца (сек)
    duration: float             # длительность (сек)
    detection_method: str       # 'attack_state' или 'heuristic'
    quality_flags: Dict         # флаги качества данных эпизода
```

### 3.8 План внедрения сегментации

1. **Исправить парсер** — гарантировать forward-fill для `attack_state` и аналогичных latch-like полей
2. **Добавить тесты на latch-поведение** — покрыть `attack_state` в `tests/`, проверить удержание состояния через `NaN` и канонизацию в V3R
3. **Создать `AttackSegmenter`** — минимальная версия на `attack_state` + fallback на эвристики
4. **Расширить `AnalysisResult`** — поддержка `episodes` и `aggregated_result`
5. **Обновить `AnalysisIntegrator`** — цикл по эпизодам вместо анализа всего лога
6. **Реализовать `AttackAggregator`** — worst-case + success_rate + per-episode
7. **Обновить отчёты и GUI** — показывать per-episode и overall summary

---

## Общий план действий

### Приоритет 1: Сегментация атак (фундамент)

**Шаг 1.1 — Исправить парсер: forward-fill для latch-полей**
- `attack_state` и аналогичные булевы поля (`tracker_state`, при подтверждении event-driven семантики) имеют event-driven семантику
- Парсер должен выполнять forward-fill при сборке широкого DataFrame
- Канонизация должна выполняться на уровне парсера/preprocessing, а не в AttackSegmenter
- Проверить текущий парсер на корректность обработки этих полей
- Добавить тест: после forward-fill в DataFrame должны быть заполнены все строки от `True` до следующего `False`

**Шаг 1.2 — Создать `AttackSegmenter`**
- Минимальная версия: сегментация по переходам `attack_state` 0→1 и 1→0
- Fallback на эвристики при отсутствии `attack_state`: weighted score по `uav_pitch`, `forcing_*`, `tracker_state`, `yaw_control_angle`
- Выход: `List[AttackEpisode]` с `start_idx`, `end_idx`, `start_time`, `end_time`, `duration`, `detection_method`

**Шаг 1.3 — Расширить модель результатов**
- `AnalysisResult` — поддержка `episodes: List[AttackEpisode]` и `per_episode_results: Dict[int, AnalysisResult]`
- Каждый эпизод получает собственный набор L1-L6 результатов

**Шаг 1.4 — Реализовать `AttackAggregator`**
- Агрегация: `worst_case`, `median`, `success_rate`, `duration_weighted`
- Двухуровневый итог: per-episode details + overall summary
- Не simple sum/mean — чтобы не маскировать проваленные заходы

**Шаг 1.5 — Интегрировать в `AnalysisIntegrator`**
- Перед `analyze_all()`: вызвать `AttackSegmenter`
- Если эпизодов > 1: цикл по эпизодам, каждый с полным L1-L6
- Если эпизодов 0 или 1: стандартный путь анализа

**Шаг 1.6 — Обновить отчёты и GUI**
- Показывать per-episode результаты
- Показывать overall aggregated summary
- Флагировать метод обнаружения: `attack_state` или `heuristic`

### Приоритет 2: Конфигурируемые метрики (движок)

**Шаг 2.1 — Создать `MetricEngine` и `FunctionRegistry`**
- Единый движок: YAML → проверка полей → вызов функции → MetricResult с provenance
- FunctionRegistry: `std`, `mean`, `rmse`, `circular_std`, `circular_rmse`, `count_transitions`, `weighted_score`
- Безопасный парсер выражений вместо `eval()`

**Шаг 2.2 — Мигрировать адаптивные анализаторы**
- Они уже ближе к конфигурируемой модели
- Заменить `_evaluate_calculation` на MetricEngine

**Шаг 2.3 — Мигрировать стандартные анализаторы**
- Начать с L2/L3 (проще), затем L4, L1 (самый сложный)
- L6 уже близок к агрегатору

### Приоритет 3: Очистка уровней (качество)

**Шаг 3.1 — Переписать L1**
- Вокруг `imu_angle_*`, `tracker_offset_*`, `target_angle_*`, `tracker_state`
- Убрать зависимость от `epsilon_*`
- Добавить provenance

**Шаг 3.2 — Привести L2-L4 к конфигурируемой модели**
- L2: `roll_pwm`, `pitch_pwm`, `yaw_pwm`, `target_angle_* - actual_*`
- L3: `KLIN_FORSING_SUM/PROP/DIFF`, `GYRO_DATA_*`, `ACC_DATA_*`
- L4: `TRACKER_OFFSET_ANGLES`, `TRACKER_STATE`, `KLIN_DELTA_ANGLES`

**Шаг 3.3 — Упростить L5**
- Только подтверждённые поля: `attack_state`, `tracker_state`, `uav_airspeed`, `uav_alt`
- Убрать спекулятивные баллистические компенсации

**Шаг 3.4 — Сделать L6 чистым агрегатором**
- Свёртка L1-L5 + `attack_state`
- Не добавлять новую физику без источника данных

### Приоритет 4: Унификация (завершение)

- Убрать дуализм стандартных/адаптивных анализаторов
- Единый путь расчёта: YAML → MetricEngine → LevelAggregator → LevelResult
- Полный provenance во всех метриках
- GUI показывает provenance и per-episode детали

### Контракт на булевые latch-like поля

Нормализация таких полей должна происходить **до анализа**, на уровне парсера/preprocessing:
- `attack_state` — forward-fill от `True` до следующего `False`
- `tracker_state` — аналогично, если имеет event-driven семантику
- Эпизоды атаки выделяются **после** нормализации поля, а не вместо неё
