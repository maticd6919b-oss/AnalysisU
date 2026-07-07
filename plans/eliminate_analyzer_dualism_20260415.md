# План устранения дуализма анализаторов

Дата: 2026-04-15

## 1. Проблема

Сейчас в системе **две параллельные цепочки** анализа:

```
integrator.py → analyze_all()
    ├── if use_adaptive_analyzers=True:
    │       adaptive_analyzers[level].analyze(data)  ← читает YAML, считает по формулам через eval()
    └── else:
            self._analyze_level(level, data)         ← hardcoded метрики в level*.py
```

**Результат:** при разных флагах получаем **радикально разные метрики** для одних и тех же данных. Нет валидации, что результаты согласованы.

### 1.1 Детали проблемы

| Аспект | Стандартные анализаторы | Адаптивные анализаторы |
|---|---|---|
| Источник метрик | Hardcoded в `level*.py` | YAML-конфиг |
| Расчёт | Прямые вызовы numpy/scipy | `eval()` формул из YAML |
| Provenance | Частично (L6) | Нет |
| Circular-aware | Частично | Частично |
| Тестирование | Отдельные тесты | Отдельные тесты |

**Критический риск:** пользователь может получить разные результаты для одного и того же лога, просто переключив флаг `use_adaptive_analyzers`.

## 2. Целевая архитектура

### 2.1 Единый путь

```
integrator.py → analyze_all()
    └── MetricEngine.compute_level(level, data)
            ├── 1. Читает metric_config_klinlog.yaml
            ├── 2. Проверяет наличие required_fields
            ├── 3. Вызывает зарегистрированную функцию расчёта
            └── 4. Возвращает LevelResult с provenance
```

### 2.2 Компоненты

#### MetricEngine

```python
class MetricEngine:
    def __init__(self, config_path: str):
        self.config = load_yaml(config_path)
        self.registry = FunctionRegistry()
        self._register_builtins()  # std, mean, circular_std, rmse, etc.
    
    def compute_level(self, level: int, data: pd.DataFrame) -> LevelResult:
        """Вычисляет все метрики для указанного уровня."""
        level_config = self.config['level_configuration'][f'level{level}']
        metrics = []
        for metric_name in level_config['metrics']:
            if not self.config['metrics'][metric_name].get('enabled', True):
                continue
            result = self._compute_metric(metric_name, data)
            metrics.append(result)
        return LevelResult(level=level, metrics=metrics)
    
    def _compute_metric(self, metric_name: str, data: pd.DataFrame) -> MetricResult:
        """Вычисляет одну метрику через зарегистрированную функцию."""
        metric_config = self.config['metrics'][metric_name]
        required_fields = metric_config.get('required_fields', [])
        
        # Проверяем наличие полей
        missing = [f for f in required_fields if f not in data.columns]
        if missing:
            return self._fallback_result(metric_name, missing)
        
        # Вызываем зарегистрированную функцию
        func = self.registry.get(metric_name)
        value = func(data)
        
        # Формируем результат с provenance
        return MetricResult(
            name=metric_name,
            value=value,
            threshold=metric_config['thresholds']['warning'],
            passed=value <= metric_config['thresholds']['warning'],
            unit=metric_config.get('units', 'unknown'),
            description=metric_config.get('description', ''),
            provenance_type=metric_config.get('provenance_type', 'derived'),
            source_fields=required_fields
        )
```

#### FunctionRegistry

```python
class FunctionRegistry:
    def __init__(self):
        self._functions = {}
        self._register_builtins()
    
    def register(self, name: str, func: Callable):
        """Регистрирует функцию для расчёта метрики."""
        self._functions[name] = func
    
    def get(self, name: str) -> Callable:
        """Возвращает зарегистрированную функцию."""
        if name not in self._functions:
            raise ValueError(f"Функция для метрики '{name}' не зарегистрирована")
        return self._functions[name]
    
    def _register_builtins(self):
        """Регистрирует встроенные функции."""
        self._functions['std'] = lambda s: s.std()
        self._functions['mean'] = lambda s: s.mean()
        self._functions['circular_std'] = circular_std
        self._functions['circular_rmse'] = circular_rmse
        self._functions['count_transitions'] = count_transitions
        self._functions['weighted_score'] = weighted_score
```

## 3. Пошаговый план

### Шаг 1. Создать MetricEngine и FunctionRegistry

**Файлы:**
- `gimbal_analyze/analysis/metric_engine.py` — новый файл
- `gimbal_analyze/analysis/function_registry.py` — новый файл

**Что сделать:**
1. Создать `FunctionRegistry` с встроенными функциями
2. Создать `MetricEngine`, который читает YAML и вызывает функции
3. Написать unit-тесты на базовую функциональность

**Оценка:** 2-3 дня

### Шаг 2. Перенести расчёты из `level*.py` в функции

Каждая метрика становится отдельной функцией:

```python
# gimbal_analyze/analysis/metrics/l1_metrics.py

def l1_imu_stability_roll(data: pd.DataFrame) -> float:
    """Стабильность угла IMU по крену."""
    return float(data['imu_angle_roll'].std())

def l1_imu_stability_pitch(data: pd.DataFrame) -> float:
    """Стабильность угла IMU по тангажу."""
    return float(data['imu_angle_pitch'].std())

def l1_imu_stability_yaw(data: pd.DataFrame) -> float:
    """Стабильность угла IMU по рысканью (circular-aware)."""
    return circular_std(data['imu_angle_yaw'])
```

**Оценка:** 3-4 дня (на все уровни)

### Шаг 3. Зарегистрировать функции в MetricEngine

```python
# gimbal_analyze/analysis/metric_engine.py

def _register_metric_functions(self):
    """Регистрирует все функции расчёта метрик."""
    from gimbal_analyze.analysis.metrics import l1_metrics, l2_metrics, ...
    
    self.registry.register('l1_imu_stability_roll', l1_metrics.l1_imu_stability_roll)
    self.registry.register('l1_imu_stability_pitch', l1_metrics.l1_imu_stability_pitch)
    # ... и так далее для всех метрик
```

**Оценка:** 1 день

### Шаг 4. Обновить интегратор

```python
# gimbal_analyze/analysis/integrator.py

class AnalysisIntegrator:
    def __init__(self, ...):
        self.metric_engine = MetricEngine(config_path)
    
    def _analyze_level(self, level: int, data: pd.DataFrame) -> LevelResult:
        """Единый путь расчёта уровня."""
        return self.metric_engine.compute_level(level, data)
```

**Оценка:** 1 день

### Шаг 5. Параллельный режим для валидации

Первый запуск — параллельное сравнение результатов старого и нового пути:

```python
def analyze_all(self, data: pd.DataFrame, validate: bool = True) -> AnalysisResult:
    # Новый путь
    new_result = self.metric_engine.compute_level(level, data)
    
    # Старый путь (для валидации)
    if validate:
        old_result = self._analyze_level_old(data)
        self._validate_results(new_result, old_result)
    
    return new_result
```

**Оценка:** 2-3 дня

### Шаг 6. Удалить старые анализаторы

После валидации:
1. Удалить `level1.py` ... `level6.py` (или переместить в `legacy/`)
2. Удалить `adaptive_analyzer.py`
3. Обновить тесты

**Оценка:** 2-3 дня

## 4. Общая оценка

| Шаг | Оценка |
|---|---|
| Шаг 1: MetricEngine + FunctionRegistry | 2-3 дня |
| Шаг 2: Перенос расчётов в функции | 3-4 дня |
| Шаг 3: Регистрация функций | 1 день |
| Шаг 4: Обновление интегратора | 1 день |
| Шаг 5: Параллельный режим валидации | 2-3 дня |
| Шаг 6: Удаление старых анализаторов | 2-3 дня |
| **Итого** | **11-17 дней (2-3 недели)** |

## 5. Риски и митигация

| Риск | Вероятность | Влияние | Митигация |
|---|---|---|---|
| Обратная совместимость | Высокая | Высокое | Параллельный режим валидации |
| Производительность | Средняя | Среднее | Кэширование, lazy loading |
| Ошибки в миграции | Средняя | Высокое | Пошаговая миграция L6→L1 |
| Потеря функциональности | Низкая | Высокое | Полный набор regression-тестов |

## 6. Критерии успеха

- [ ] Один путь расчёта для всех уровней
- [ ] Результаты нового пути совпадают со старым (±1%)
- [ ] Все метрики имеют provenance
- [ ] Нет `eval()` в расчётах
- [ ] Добавление новой метрики = правка YAML + функция
- [ ] Все тесты проходят

## 7. Связанные документы

- [`plans/metrics_status_and_roadmap_20260415.md`](metrics_status_and_roadmap_20260415.md) — сводный статус
- [`plans/metrics_gap_analysis_and_roadmap_20260415.md`](metrics_gap_analysis_and_roadmap_20260415.md) — gap-анализ
- [`config/metric_config_klinlog.yaml`](../config/metric_config_klinlog.yaml) — конфигурация метрик
