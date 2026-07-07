# Миграция с KlinLogAdapter V2 на V3

## Обзор

Адаптер KlinLogAdapterV3Correct представляет собой значительное улучшение по сравнению с V2, решающее фундаментальные проблемы с временными шкалами и качеством данных. Этот документ описывает изменения, преимущества и инструкции по миграции.

## Ключевые улучшения V3

### 1. Решение проблемы временных шкал
**Проблема V2:** Разные переменные в Klin Log имеют разные частоты дискретизации (64.8 Гц, 14.2 Гц, 19.6 Гц и т.д.), но адаптер V2 создавал DataFrame со всеми колонками для всех сообщений, что приводило к 69.9% NaN в критических полях.

**Решение V3:** Адаптер анализирует ВСЕ переменные, находит лучшую временную шкалу, создает равномерный временной ряд и интерполирует все данные.

### 2. Улучшение качества данных
**До V3:** `epsilon_raw_yaw` имел 69.9% NaN значений.
**После V3:** `epsilon_raw_yaw` имеет 0.0000% NaN значений.

### 3. Правильный маппинг полей
V3 корректно маппит поля из разных сообщений:
- `REALTIME_DATA_4` → данные подвеса (IMU, гироскопы, акселерометры)
- `KLIN_DELTA_ANGLES` → ошибки слежения
- `UAV_ATTITUDE` → данные БПЛА (опционально)

## Изменения API

### Импорт
```python
# Старый способ (V2)
from gimbal_analyze.data.adapters.klin_log_adapter_v2 import KlinLogAdapterV2

# Новый способ (V3) - через единую точку импорта
from gimbal_analyze.data.adapters import KlinLogAdapter  # Теперь указывает на V3
```

### Методы
Методы остались совместимыми:
- `load(filepath)` - загрузка бинарного лога
- `transform_to_standard_format()` - преобразование в стандартный формат
- `get_available_fields()` - получение списка доступных полей

### Новые поля в стандартном формате
V3 добавляет дополнительные поля, необходимые для детектора доступности данных:
- `target_roll`, `target_pitch`, `target_yaw` (из `TARGET_ANGLE_*`)
- `tracking_error_roll`, `tracking_error_pitch`, `tracking_error_yaw` (расчетные)
- `error_yaw_raw`, `error_pitch_raw` (дубли `epsilon_raw_yaw`, `epsilon_raw_pitch`)

## Инструкции по миграции

### 1. Обновление импортов
Замените все импорты KlinLogAdapterV2 на KlinLogAdapter:

```python
# БЫЛО
from gimbal_analyze.data.adapters.klin_log_adapter_v2 import KlinLogAdapterV2
adapter = KlinLogAdapterV2(messages_xml_path='...')

# СТАЛО
from gimbal_analyze.data.adapters import KlinLogAdapter
adapter = KlinLogAdapter(messages_xml_path='...')
```

### 2. Обновление фабрики адаптеров
Фабрика адаптеров уже обновлена для использования V3 как стандарта. Проверьте файл `gimbal_analyze/data/adapters/base_adapter.py`.

### 3. Проверка совместимости
Запустите тесты совместимости:
```bash
python -m pytest tests/test_klin_log_adapter_v3.py -v
python -m pytest tests/test_klin_adapter_comparison.py -v
python -m pytest tests/test_full_pipeline_v3.py -v
```

### 4. Обработка предупреждений
V3 может генерировать предупреждения о:
- Качестве данных (значения вне ожидаемого диапазона)
- Отсутствии некоторых полей (например, `tracking_correlation_score`)

Эти предупреждения нормальны для реальных данных и не влияют на работу анализа.

## Изменения в поведении

### 1. Временная шкала
V3 создает равномерную временную шкалу, что улучшает анализ, но может незначительно увеличить время обработки.

### 2. Интерполяция данных
Все переменные интерполируются на общую временную шкалу, что устраняет NaN значения, но может создавать артефакты интерполяции.

### 3. Маппинг полей
Поля маппятся согласно `accurate_variable_mapping_v3.md`:
- `GYRO_DATA_ROLL` → `gyro_x`
- `GYRO_DATA_PITCH` → `gyro_y`
- `GYRO_DATA_YAW` → `gyro_z`
- `ACC_DATA_ROLL` → `acc_x`
- и т.д.

## Обратная совместимость

### Поддерживается
- Все методы API V2
- Стандартный формат данных
- Интеграция с анализаторами L1-L6
- FieldMapperV3

### Не поддерживается
- Прямое использование внутренних структур данных V2
- Старые маппинги полей (используйте FieldMapperV3)

## Тестирование миграции

### 1. Тест сравнения адаптеров
```bash
python tests/test_klin_adapter_comparison.py
```
Этот тест показывает улучшение качества данных:
- V2: 69.9% NaN в `epsilon_raw_yaw`
- V3: 0.0000% NaN в `epsilon_raw_yaw`

### 2. Тест полного пайплайна
```bash
python -m pytest tests/test_full_pipeline_v3.py -v
```
Проверяет интеграцию V3 со всей системой анализа.

### 3. Тест производительности
V3 может быть медленнее V2 из-за сложной логики интерполяции. Это ожидаемо и приемлемо для улучшения качества данных.

## Решение проблем

### 1. Ошибка "Не найден messages.xml"
V3 ищет `messages.xml` в нескольких местах:
1. Указанный путь в конструкторе
2. Рядом с файлом лога
3. В родительской директории
4. В `config/custom_log_config/messages.xml`

### 2. Предупреждения о качестве данных
Если валидатор качества данных жалуется на значения вне диапазона [-1, 1], это нормально для реальных данных. Ошибки слежения могут быть больше 1 градуса.

### 3. Отсутствующие поля
Некоторые поля, ожидаемые анализаторами (например, `tracking_correlation_score`), могут отсутствовать в логе. Это нормально - анализаторы будут работать с доступными данными.

## Рекомендации

### 1. Использование FieldMapperV3
Всегда используйте FieldMapperV3 для маппинга полей после адаптера V3:
```python
from gimbal_analyze.data.synchronization.field_mapper_v3 import FieldMapperV3

adapter = KlinLogAdapter(messages_xml_path='...')
df_raw = adapter.load('log.bin')
df_standard = adapter.transform_to_standard_format()

field_mapper = FieldMapperV3()
df_mapped = field_mapper.map_fields(df_standard)
```

### 2. Принудительный анализ
Для тестирования используйте принудительный анализ:
```python
from gimbal_analyze.analysis.integrator import AnalysisIntegrator

integrator = AnalysisIntegrator(paradigm="attack", enable_reduced_analyze=True)
result = integrator.analyze_all(df_mapped, use_reduced_mode=True, force_analyze=True)
```

### 3. Логирование
Включите логирование для отладки:
```python
import logging
logging.basicConfig(level=logging.INFO)
```

## Заключение

Миграция на KlinLogAdapterV3Correct рекомендуется для всех проектов, использующих Klin Log. Улучшение качества данных (с 69.9% NaN до 0.0000% NaN) значительно повышает точность анализа.

Адаптер V3 обратно совместим с API V2, что делает миграцию простой. Основные изменения касаются внутренней логики обработки временных шкал и интерполяции данных.

## Дополнительные ресурсы

1. [accurate_variable_mapping_v3.md](../backup/accurate_variable_mapping_v3.md) - Детальное описание маппинга полей
2. [test_klin_adapter_comparison.py](../tests/test_klin_adapter_comparison.py) - Тест сравнения V2 и V3
3. [test_full_pipeline_v3.py](../tests/test_full_pipeline_v3.py) - Тест полного пайплайна с V3
4. [field_mapper_v3.py](../gimbal_analyze/data/synchronization/field_mapper_v3.py) - Маппер полей V3
