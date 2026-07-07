# ФИНАЛЬНЫЙ ПЛАН ПРАВОК ПЕРЕД ПРОДАКШЕНОМ
## Для проекта GimbalAnalyze (KlinLog GUI)
### Дата: 2026-04-02

---

## 1. КРИТИЧЕСКИЕ ПРОБЛЕМЫ, ТРЕБУЮЩИЕ ИСПРАВЛЕНИЯ

### 1.1. Качество данных KlinLog (оценка 0.20)
**Проблема:** Валидатор качества данных показывает оценку 0.20 (плохо) из-за:
- Высокой доли нулевых значений (100% для многих полей)
- Большого количества NaN значений (252895 из 361795 записей)
- Неправильной обработки полей KlinLog

**Причина:**
- KlinLog данные содержат разные типы сообщений (message_id)
- Поля заполнены только для соответствующих message_id
- Валидатор считает NaN и нули проблемой, хотя для KlinLog это нормально

**Решение:**
1. **Обновить `quality_validator.py`** для учёта структуры KlinLog:
   - Добавить фильтрацию по message_id перед проверкой качества
   - Создать отдельные правила для каждого типа сообщений
   - Увеличить порог для `high_zero_values_klinlog` до 99%
   - Исключить поля, которые должны быть нулевыми для определённых message_id

2. **Добавить предварительную обработку данных**:
   - Фильтровать данные по message_id перед анализом
   - Заполнять NaN только для соответствующих типов сообщений
   - Использовать `KlinLogFieldMapper` для правильного маппинга полей

### 1.2. Путаница с полями из 17 сообщений KlinLog
**Проблема:** Смешивание данных из 17 различных сообщений KlinLog, которые делятся на три категории:
1. **SimpleBGC** (подвес) - только сообщение `REALTIME_DATA_4` (message_id=1)
   - `TARGET_ANGLE_PITCH`, `IMU_ANGLE_PITCH`, `GYRO_DATA_PITCH`, `ACC_DATA_PITCH`
2. **САУ Клин** (система управления) - **ВСЕ сообщения кроме 1, 12, 13** (message_id=2-11, 14-17)
   - Сообщения 2-11, 14-17: `CLICK`, `GIMBAL_CONTROL`, `KLIN_FORSING_SUM`, `KLIN_FORSING_PROP`, `KLIN_FORSING_DIFF`, `KLIN_ROLL_OUTPUT`, `KLIN_PITCH_OUTPUT`, `KLIN_YAW_OUTPUT`, `KLIN_PWM_OUTPUT`, `KLIN_DISTANCE`, `KLIN_DELTA_ANGLES`, `KLIN_ATTACK_STATE`, `TRACKER_STATE`
3. **MAVLink** (БПЛА) - сообщения `UAV_ATTITUDE` (message_id=12) и `UAV_VFR` (message_id=13)
   - `uav_roll`, `uav_pitch`, `uav_yaw`, `uav_airspeed`, `uav_alt`

**Полный список сообщений KlinLog:**
- **1:** `REALTIME_DATA_4` (SimpleBGC) - данные подвеса
- **2:** `CLICK` - углы клика
- **3:** `GIMBAL_CONTROL` - управляющие углы и скорости
- **4-7:** `KLIN_FORSING_SUM/PROP/DIFF` - форсинг (PID компоненты)
- **8-10:** `KLIN_ROLL/PITCH/YAW_OUTPUT` - выходные углы по осям
- **11:** `KLIN_PWM_OUTPUT` - PWM команды
- **12:** `UAV_ATTITUDE` (MAVLink) - углы БПЛА
- **13:** `UAV_VFR` (MAVLink) - скорость и высота БПЛА
- **14:** `KLIN_DISTANCE` - расстояние до цели
- **15:** `KLIN_DELTA_ANGLES` - угловые ошибки
- **16:** `KLIN_ATTACK_STATE` - состояние атаки
- **17:** `TRACKER_STATE` - состояние трекера

**Ссылки:**
- Подробное описание всех сообщений и маппинга переменных: [`plans/accurate_variable_mapping_v3.md`](plans/accurate_variable_mapping_v3.md)
- Архитектурный анализ и синхронизация данных: [`plans/adapter_architecture_and_data_synchronization_report_20260401.md`](plans/adapter_architecture_and_data_synchronization_report_20260401.md)

**Причина:** В текущем маппинге поля из разных сообщений объединяются, что приводит к некорректному анализу. Например, `imu_angle_pitch_klin` не существует в данных - углы IMU подвеса есть только в SimpleBGC. Углы БПЛА можно получить из UAV_ATTITUDE, но они не эквивалентны углам подвеса.

**Решение:**
1. **Разделить поля по трём категориям** в `KlinLogFieldMapper`:
   - **SimpleBGC** (message_id=1): `target_angle_pitch_simplebgc`, `imu_angle_pitch_simplebgc`, `gyro_pitch_simplebgc`, `acc_pitch_simplebgc`
   - **САУ Клин** (message_id=2-11,14-17): `target_angle_pitch_klin`, `target_angle_yaw_klin`, `click_pitch_angle`, `click_yaw_angle`, `yaw_control_angle`, `pitch_control_angle`, `roll_pwm`, `pitch_pwm`, `attack_state`, `tracker_state`
   - **MAVLink** (message_id=12-13): `uav_pitch_mavlink`, `uav_roll_mavlink`, `uav_yaw_mavlink`, `uav_airspeed_mavlink`

2. **Использовать углы БПЛА как альтернативу** для анализа ориентации:
   - Если нет углов IMU подвеса из SimpleBGC, использовать `uav_pitch_mavlink` для анализа ориентации БПЛА
   - Учитывать разницу между углами подвеса и углами БПЛА
   - Для анализа стабильности подвеса (L1) использовать только SimpleBGC данные

3. **Обновить конфигурацию метрик** для использования правильных полей:
   - Создать отдельные конфигурации для каждой категории сообщений
   - Обновить адаптивные анализаторы для поддержки всех 17 сообщений
   - Включить проверку доступности данных по message_id

### 1.3. Отсутствие ожидаемых полей в конфигурации метрик
**Проблема:** Конфигурация метрик не содержит ожидаемых полей (пустые списки).

**Причина:** Структура конфигурации `metric_config.yaml` не соответствует ожиданиям анализаторов.

**Решение:**
1. **Обновить `config/metric_config.yaml`**:
   - Добавить раздел `data_requirements` для каждого уровня
   - Определить `required_fields` для каждого уровня
   - Добавить поля KlinLog в раздел `klinlog_fields`

2. **Обновить `MetricConfig` класс**:
   - Добавить метод `get_klinlog_fields(level_name)`
   - Обновить `get_required_fields()` для поддержки KlinLog

### 1.4. Логика анализа данных в режиме атаки
**Проблема:** Анализ не фильтрует данные по `attack_state > 0`.

**Причина:** Параметр `paradigm` передаётся в анализаторы, но не используется для фильтрации данных.

**Решение:**
1. **Добавить фильтрацию данных** в адаптивных анализаторах:
   - Если `paradigm == "attack"`, фильтровать данные где `attack_state > 0`
   - Если данных с `attack_state > 0` недостаточно, использовать все данные с предупреждением

2. **Обновить метрику `l6_attack_state`**:
   - Возвращать не только моду, но и процент времени в режиме атаки
   - Добавить проверку достаточности данных для анализа режима атаки

---

## 2. АРХИТЕКТУРНЫЕ УЛУЧШЕНИЯ

### 2.1. Унификация пайплайна обработки KlinLog
**Текущий пайплайн:**
```
KlinLogAdapter.load() → FieldMapperV3.map_fields() → KlinLogDataProcessor.process() → AnalysisIntegrator
```

**Проблема:** Несколько независимых компонентов, сложная интеграция.

**Решение:**
1. **Создать единый `KlinLogPipeline`**:
   ```python
   class KlinLogPipeline:
       def process(self, log_path):
           # 1. Загрузка адаптером
           # 2. Маппинг полей
           # 3. Предварительная обработка
           # 4. Фильтрация по message_id
           # 5. Масштабирование
           # 6. Возврат готовых данных
   ```

2. **Интегрировать в `AnalysisIntegrator`**:
   - Автоматическое определение типа данных (KlinLog vs SimpleBGC)
   - Выбор соответствующего пайплайна

### 2.2. Улучшение детекторов доступности уровней
**Проблема:** Детекторы не учитывают структуру KlinLog данных.

**Решение:**
1. **Обновить `DataAvailabilityDetector`**:
   - Добавить поддержку KlinLog полей
   - Учитывать message_id при проверке доступности полей
   - Добавить проверку минимального количества записей для каждого типа сообщений

2. **Создать `KlinLogAvailabilityDetector`**:
   - Специализированный детектор для KlinLog
   - Проверка доступности полей по уровням анализа

### 2.3. Улучшение логгирования и отладки
**Проблема:** Сложно отследить проблемы в пайплайне обработки.

**Решение:**
1. **Добавить детальное логгирование**:
   - Логировать каждый шаг обработки KlinLog
   - Сохранять статистику по message_id
   - Логировать проблемы с качеством данных

2. **Создать инструменты отладки**:
   - Скрипты для анализа структуры KlinLog данных
   - Визуализация распределения по message_id
   - Отчёты о покрытии полей

---

## 3. ПРАВКИ В КОДЕ (ПРИОРИТЕТНЫЕ)

### 3.1. Высокий приоритет (необходимо перед продакшеном)

#### 3.1.1. Обновление `quality_validator.py`
**Проблема:** Текущая реализация не учитывает структуру KlinLog данных, где поля заполнены только для соответствующих message_id.

**Исправления:**
1. **Добавить фильтрацию по message_id** в методах проверки качества
2. **Создать карту соответствия полей и message_id** для KlinLog
3. **Обновить пороги для KlinLog полей**

```python
# В классе DataQualityValidator добавить:
class DataQualityValidator:
    # Карта соответствия полей KlinLog и message_id
    KLINLOG_FIELD_MESSAGE_MAP = {
        # SimpleBGC (message_id=1)
        'IMU_ANGLE_ROLL': [1], 'IMU_ANGLE_PITCH': [1], 'IMU_ANGLE_YAW': [1],
        'TARGET_ANGLE_ROLL': [1], 'TARGET_ANGLE_PITCH': [1], 'TARGET_ANGLE_YAW': [1],
        'GYRO_DATA_ROLL': [1], 'GYRO_DATA_PITCH': [1], 'GYRO_DATA_YAW': [1],
        'ACC_DATA_ROLL': [1], 'ACC_DATA_PITCH': [1], 'ACC_DATA_YAW': [1],
        
        # САУ Клин (message_id=2-11,14-17)
        'click_pitch_angle': [2], 'click_yaw_angle': [2],
        'yaw_control_angle': [3], 'pitch_control_angle': [3],
        'target_angle_pitch': [15], 'target_angle_yaw': [15],
        'attack_state': [16], 'tracker_state': [17],
        
        # MAVLink (message_id=12-13)
        'uav_roll': [12], 'uav_pitch': [12], 'uav_yaw': [12],
        'uav_airspeed': [13], 'uav_alt': [13]
    }
    
    def _get_relevant_message_ids_for_field(self, field):
        """Получить message_id, для которых поле должно быть заполнено"""
        return self.KLINLOG_FIELD_MESSAGE_MAP.get(field, [])
    
    def _check_high_zero_values_klinlog(self, df, field):
        """Проверка нулевых значений с учётом message_id"""
        if 'message_id' not in df.columns:
            # Если нет message_id, использовать стандартную проверку
            return self._check_high_zero_values(df, field)
        
        relevant_ids = self._get_relevant_message_ids_for_field(field)
        if not relevant_ids:
            # Поле не связано с конкретными message_id - проверять все данные
            zero_ratio = (df[field] == 0).sum() / len(df)
        else:
            # Фильтровать только по relevant message_id
            filtered_df = df[df['message_id'].isin(relevant_ids)]
            if len(filtered_df) == 0:
                return None  # Нет данных для этого типа сообщений
            zero_count = (filtered_df[field] == 0).sum()
            zero_ratio = zero_count / len(filtered_df)
        
        # Увеличить порог для KlinLog (99% вместо 90%)
        if zero_ratio > 0.99:
            return self._create_problem(
                'high_zero_values_klinlog',
                field=field,
                severity='low',
                weight=0.05,  # Низкий вес для KlinLog
                details=f'Высокая доля нулевых значений ({zero_ratio:.1%}) для поля {field}'
            )
        return None
```

#### 3.1.2. Обновление `KlinLogFieldMapper`
**Проблема:** Текущий маппинг содержит несуществующие поля (например, `imu_angle_roll_klin`) и не учитывает разделение по 17 сообщениям.

**Исправления:**
1. **Исправить карту маппинга** для всех 6 уровней анализа
2. **Разделить поля по трём категориям** (SimpleBGC, САУ Клин, MAVLink)
3. **Добавить преобразование единиц измерения** (миллиградусы → градусы)

```python
# В классе KlinLogFieldMapper обновить LEVEL_FIELD_MAPPING:
LEVEL_FIELD_MAPPING = {
    'L1': {
        'name': 'Уровень 1: IMU углы (стабильность подвеса)',
        'description': 'Анализ стабильности углов IMU подвеса',
        'expected_fields': ['imu_angle_roll', 'imu_angle_pitch', 'imu_angle_yaw'],
        'klinlog_fields': {
            'SimpleBGC': {
                'message_ids': [1],
                'mapping': {
                    'IMU_ANGLE_ROLL': 'imu_angle_roll',
                    'IMU_ANGLE_PITCH': 'imu_angle_pitch',
                    'IMU_ANGLE_YAW': 'imu_angle_yaw'
                },
                'scale_factor': 0.001  # миллиградусы → градусы
            }
        },
        'min_coverage': 0.3
    },
    
    'L2': {
        'name': 'Уровень 2: Точность наведения',
        'description': 'Анализ точности наведения по угловым ошибкам',
        'expected_fields': ['target_angle_pitch', 'target_angle_yaw'],
        'klinlog_fields': {
            'САУ Клин': {
                'message_ids': [15],
                'mapping': {
                    'target_angle_pitch': 'target_angle_pitch',
                    'target_angle_yaw': 'target_angle_yaw'
                },
                'scale_factor': 0.001  # миллиградусы → градусы
            }
        },
        'min_coverage': 0.3
    },
    
    'L3': {
        'name': 'Уровень 3: Гироскоп и акселерометр',
        'description': 'Анализ стабильности гироскопа и вибраций',
        'expected_fields': ['gyro_roll', 'gyro_pitch', 'gyro_yaw', 'acc_roll', 'acc_pitch', 'acc_yaw'],
        'klinlog_fields': {
            'SimpleBGC': {
                'message_ids': [1],
                'mapping': {
                    'GYRO_DATA_ROLL': 'gyro_roll',
                    'GYRO_DATA_PITCH': 'gyro_pitch',
                    'GYRO_DATA_YAW': 'gyro_yaw',
                    'ACC_DATA_ROLL': 'acc_roll',
                    'ACC_DATA_PITCH': 'acc_pitch',
                    'ACC_DATA_YAW': 'acc_yaw'
                },
                'scale_factor': 1.0  # без масштабирования (сырые значения)
            }
        },
        'min_coverage': 0.3
    },
    
    'L4': {
        'name': 'Уровень 4: Управляющие сигналы',
        'description': 'Анализ управляющих углов и скоростей',
        'expected_fields': ['yaw_control_angle', 'pitch_control_angle', 'yaw_control_speed', 'pitch_control_speed'],
        'klinlog_fields': {
            'САУ Клин': {
                'message_ids': [3],
                'mapping': {
                    'yaw_control_angle': 'yaw_control_angle',
                    'pitch_control_angle': 'pitch_control_angle',
                    'yaw_control_speed': 'yaw_control_speed',
                    'pitch_control_speed': 'pitch_control_speed'
                },
                'scale_factor': 0.001  # миллиградусы → градусы
            }
        },
        'min_coverage': 0.2
    },
    
    'L5': {
        'name': 'Уровень 5: Состояние системы',
        'description': 'Анализ состояния атаки и трекера',
        'expected_fields': ['attack_state', 'tracker_state'],
        'klinlog_fields': {
            'САУ Клин': {
                'message_ids': [16, 17],
                'mapping': {
                    'attack_state': 'attack_state',
                    'tracker_state': 'tracker_state'
                },
                'scale_factor': 1.0  # без масштабирования (0/1)
            }
        },
        'min_coverage': 0.5
    },
    
    'L6': {
        'name': 'Уровень 6: Интегральный анализ',
        'description': 'Интегральный анализ с использованием данных БПЛА',
        'expected_fields': ['uav_pitch', 'uav_roll', 'uav_yaw', 'uav_airspeed'],
        'klinlog_fields': {
            'MAVLink': {
                'message_ids': [12, 13],
                'mapping': {
                    'uav_pitch': 'uav_pitch',
                    'uav_roll': 'uav_roll',
                    'uav_yaw': 'uav_yaw',
                    'uav_airspeed': 'uav_airspeed'
                },
                'scale_factor': 1.0  # радианы → градусы (если нужно)
            }
        },
        'min_coverage': 0.3
    }
}
```

#### 3.1.3. Обновление конфигурации метрик
**Проблема:** Конфигурация не содержит ожидаемых полей для KlinLog и не учитывает разделение по message_id.

**Исправления:**
1. **Создать отдельную конфигурацию для KlinLog** (`config/metric_config_klinlog.yaml`)
2. **Добавить раздел `data_requirements`** с указанием message_id
3. **Обновить структуру для поддержки всех 6 уровней**

```yaml
# config/metric_config_klinlog.yaml
version: "2.0"
data_source: "klinlog"
description: "Конфигурация метрик для анализа KlinLog данных"

levels:
  L1:
    name: "Уровень 1: IMU углы (стабильность подвеса)"
    enabled: true
    data_requirements:
      required_fields: ["imu_angle_roll", "imu_angle_pitch", "imu_angle_yaw"]
      klinlog_mapping:
        SimpleBGC:
          message_ids: [1]
          fields:
            IMU_ANGLE_ROLL: "imu_angle_roll"
            IMU_ANGLE_PITCH: "imu_angle_pitch"
            IMU_ANGLE_YAW: "imu_angle_yaw"
          scale_factor: 0.001  # миллиградусы → градусы
      min_coverage: 0.3
    metrics:
      - name: "l1_imu_stability"
        calculation: "std"
        fields: ["imu_angle_roll", "imu_angle_pitch", "imu_angle_yaw"]
        unit: "градусы"
        
  L2:
    name: "Уровень 2: Точность наведения"
    enabled: true
    data_requirements:
      required_fields: ["target_angle_pitch", "target_angle_yaw"]
      klinlog_mapping:
        САУ Клин:
          message_ids: [15]
          fields:
            target_angle_pitch: "target_angle_pitch"
            target_angle_yaw: "target_angle_yaw"
          scale_factor: 0.001  # миллиградусы → градусы
      min_coverage: 0.3
    metrics:
      - name: "l2_tracking_error"
        calculation: "rmse"
        fields: ["target_angle_pitch", "target_angle_yaw"]
        unit: "градусы"
        
  L3:
    name: "Уровень 3: Гироскоп и акселерометр"
    enabled: true
    data_requirements:
      required_fields: ["gyro_roll", "gyro_pitch", "gyro_yaw", "acc_roll", "acc_pitch", "acc_yaw"]
      klinlog_mapping:
        SimpleBGC:
          message_ids: [1]
          fields:
            GYRO_DATA_ROLL: "gyro_roll"
            GYRO_DATA_PITCH: "gyro_pitch"
            GYRO_DATA_YAW: "gyro_yaw"
            ACC_DATA_ROLL: "acc_roll"
            ACC_DATA_PITCH: "acc_pitch"
            ACC_DATA_YAW: "acc_yaw"
          scale_factor: 1.0  # без масштабирования
      min_coverage: 0.3
    metrics:
      - name: "l3_gyro_stability"
        calculation: "std"
        fields: ["gyro_roll", "gyro_pitch", "gyro_yaw"]
        unit: "град/с"
        
  L4:
    name: "Уровень 4: Управляющие сигналы"
    enabled: true
    data_requirements:
      required_fields: ["yaw_control_angle", "pitch_control_angle", "yaw_control_speed", "pitch_control_speed"]
      klinlog_mapping:
        САУ Клин:
          message_ids: [3]
          fields:
            yaw_control_angle: "yaw_control_angle"
            pitch_control_angle: "pitch_control_angle"
            yaw_control_speed: "yaw_control_speed"
            pitch_control_speed: "pitch_control_speed"
          scale_factor: 0.001  # миллиградусы → градусы
      min_coverage: 0.2
    metrics:
      - name: "l4_control_smoothness"
        calculation: "std"
        fields: ["yaw_control_angle", "pitch_control_angle"]
        unit: "градусы"
        
  L5:
    name: "Уровень 5: Состояние системы"
    enabled: true
    data_requirements:
      required_fields: ["attack_state", "tracker_state"]
      klinlog_mapping:
        САУ Клин:
          message_ids: [16, 17]
          fields:
            attack_state: "attack_state"
            tracker_state: "tracker_state"
          scale_factor: 1.0  # без масштабирования (0/1)
      min_coverage: 0.5
    metrics:
      - name: "l5_attack_percentage"
        calculation: "mean"
        fields: ["attack_state"]
        unit: "%"
        
  L6:
    name: "Уровень 6: Интегральный анализ"
    enabled: true
    data_requirements:
      required_fields: ["uav_pitch", "uav_roll", "uav_yaw", "uav_airspeed"]
      klinlog_mapping:
        MAVLink:
          message_ids: [12, 13]
          fields:
            uav_pitch: "uav_pitch"
            uav_roll: "uav_roll"
            uav_yaw: "uav_yaw"
            uav_airspeed: "uav_airspeed"
          scale_factor: 57.2958  # радианы → градусы (если нужно)
      min_coverage: 0.3
    metrics:
      - name: "l6_uav_stability"
        calculation: "std"
        fields: ["uav_pitch", "uav_roll", "uav_yaw"]
        unit: "градусы"
```

### 3.2. Средний приоритет (рекомендуется)

#### 3.2.1. Создание `KlinLogPipeline`
**Проблема:** Отсутствие единого пайплайна для обработки KlinLog данных.

**Исправления:**
1. **Создать класс `KlinLogPipeline`** для унификации обработки
2. **Интегрировать все компоненты** (адаптер, маппер, процессор, валидатор)
3. **Добавить фильтрацию по message_id** и режиму атаки

```python
class KlinLogPipeline:
    """Унифицированный пайплайн обработки KlinLog данных"""
    
    def __init__(self, config_path=None):
        self.adapter = KlinLogAdapter()
        self.field_mapper = KlinLogFieldMapper()
        self.data_processor = KlinLogDataProcessor()
        self.quality_validator = DataQualityValidator()
        
        # Загрузка конфигурации
        if config_path:
            self.config = self._load_config(config_path)
        else:
            self.config = self._load_default_config()
    
    def process(self, log_path, target_levels=None, paradigm="tracking"):
        """
        Обработка KlinLog файла
        
        Args:
            log_path: путь к файлу KlinLog
            target_levels: список уровней для анализа (по умолчанию все)
            paradigm: "tracking" или "attack" (режим анализа)
        
        Returns:
            dict: словарь с обработанными данными для каждого уровня
        """
        # 1. Загрузка данных
        df_raw = self.adapter.load(log_path)
        
        # 2. Проверка качества данных
        quality_report = self.quality_validator.validate(df_raw)
        
        # 3. Определение целевых уровней
        if target_levels is None:
            target_levels = self._detect_available_levels(df_raw, quality_report)
        
        result = {}
        
        # 4. Обработка каждого уровня
        for level in target_levels:
            # 4.1. Маппинг полей для уровня
            df_mapped = self.field_mapper.map_for_level(level, df_raw)
            
            # 4.2. Фильтрация по message_id
            level_info = self.field_mapper.get_level_info(level)
            message_ids = level_info.get('message_ids', [])
            if message_ids:
                df_filtered = df_mapped[df_mapped['message_id'].isin(message_ids)]
            else:
                df_filtered = df_mapped
            
            # 4.3. Фильтрация по режиму атаки (если paradigm="attack")
            if paradigm == "attack" and 'attack_state' in df_filtered.columns:
                df_filtered = df_filtered[df_filtered['attack_state'] > 0]
                if len(df_filtered) == 0:
                    # Нет данных в режиме атаки - использовать все данные с предупреждением
                    df_filtered = df_mapped
            
            # 4.4. Предварительная обработка
            df_processed = self.data_processor.process(df_filtered)
            
            # 4.5. Масштабирование
            df_scaled = self._scale_data(df_processed, level_info)
            
            result[level] = {
                'data': df_scaled,
                'quality': quality_report.get_score(),
                'coverage': len(df_scaled) / len(df_raw) if len(df_raw) > 0 else 0,
                'message_ids': message_ids
            }
        
        return result
    
    def _detect_available_levels(self, df, quality_report):
        """Определить доступные уровни на основе данных"""
        available_levels = []
        
        for level in ['L1', 'L2', 'L3', 'L4', 'L5', 'L6']:
            level_info = self.field_mapper.get_level_info(level)
            required_fields = level_info.get('expected_fields', [])
            
            # Проверить наличие полей
            field_coverage = self._check_field_coverage(df, required_fields, level_info)
            
            # Проверить качество данных
            quality_score = quality_report.get_score()
            
            if field_coverage >= level_info.get('min_coverage', 0.3) and quality_score > 0.2:
                available_levels.append(level)
        
        return available_levels
    
    def _scale_data(self, df, level_info):
        """Масштабирование данных согласно конфигурации уровня"""
        scale_factors = level_info.get('scale_factors', {})
        
        for field, scale_factor in scale_factors.items():
            if field in df.columns and scale_factor != 1.0:
                df[field] = df[field] * scale_factor
        
        return df
```

#### 3.2.2. Обновление `AnalysisIntegrator`
**Проблема:** `AnalysisIntegrator` не определяет тип данных и не использует KlinLog пайплайн.

**Исправления:**
1. **Добавить метод определения типа данных** (KlinLog vs SimpleBGC)
2. **Интегрировать `KlinLogPipeline`** для обработки KlinLog данных
3. **Добавить поддержку режима атаки**

```python
class AnalysisIntegrator:
    def __init__(self, config_loader=None):
        self.config_loader = config_loader or MetricConfigLoader()
        self.klinlog_pipeline = None
    
    def _is_klinlog_data(self, df):
        """Определить, являются ли данные KlinLog"""
        # Проверка по наличию поля message_id
        if 'message_id' in df.columns:
            return True
        
        # Проверка по именам полей
        klinlog_fields = ['IMU_ANGLE_ROLL', 'IMU_ANGLE_PITCH', 'target_angle_pitch', 'attack_state']
        for field in klinlog_fields:
            if field in df.columns:
                return True
        
        return False
    
    def analyze(self, df, paradigm="tracking", force_levels=None):
        """
        Анализ данных с поддержкой KlinLog
        
        Args:
            df: DataFrame с данными
            paradigm: "tracking" или "attack" (режим анализа)
            force_levels: принудительный анализ указанных уровней
        
        Returns:
            dict: результаты анализа по уровням
        """
        # 1. Определить тип данных
        if self._is_klinlog_data(df):
            # Использовать KlinLog пайплайн
            if self.klinlog_pipeline is None:
                self.klinlog_pipeline = KlinLogPipeline()
            
            # Обработка данных через пайплайн
            pipeline_result = self.klinlog_pipeline.process(
                df,  # Передаём уже загруженный DataFrame
                target_levels=force_levels,
                paradigm=paradigm
            )
            
            # Анализ каждого уровня
            results = {}
            for level, level_data in pipeline_result.items():
                analyzer = self._create_analyzer_for_level(level, paradigm)
                if analyzer:
                    level_df = level_data['data']
                    if len(level_df) > 0:
                        results[level] = analyzer.analyze(level_df)
                        results[level]['quality'] = level_data['quality']
                        results[level]['coverage'] = level_data['coverage']
            
            return results
        else:
            # Использовать стандартный анализ (SimpleBGC)
            return self._analyze_standard(df, paradigm, force_levels)
    
    def _create_analyzer_for_level(self, level, paradigm):
        """Создать анализатор для указанного уровня"""
        from gimbal_analyze.analysis.adaptive_analyzer import (
            AdaptiveLevel1Analyzer, AdaptiveLevel2Analyzer,
            AdaptiveLevel3Analyzer, AdaptiveLevel4Analyzer,
            AdaptiveLevel5Analyzer, AdaptiveLevel6Analyzer
        )
        
        analyzers = {
            'L1': AdaptiveLevel1Analyzer,
            'L2': AdaptiveLevel2Analyzer,
            'L3': AdaptiveLevel3Analyzer,
            'L4': AdaptiveLevel4Analyzer,
            'L5': AdaptiveLevel5Analyzer,
            'L6': AdaptiveLevel6Analyzer
        }
        
        if level in analyzers:
            return analyzers[level](paradigm=paradigm)
        
        return None
```

### 3.3. Низкий приоритет (по возможности)

#### 3.3.1. Улучшение визуализации
- Графики распределения по message_id
- Визуализация качества данных KlinLog
- Отчёты о покрытии полей

#### 3.3.2. Оптимизация производительности
- Кэширование результатов парсинга
- Оптимизация обработки больших логов
- Параллельная обработка уровней анализа

---

## 4. ПЛАН ВНЕДРЕНИЯ

### Фаза 1: Критические исправления (1-2 дня)
1. **Обновить `quality_validator.py`** для правильной обработки KlinLog
2. **Обновить `KlinLogFieldMapper`** для разделения полей по источникам
3. **Обновить конфигурацию метрик** с ожидаемыми полями

### Фаза 2: Архитектурные улучшения (2-3 дня)
1. **Создать `KlinLogPipeline`** для унификации обработки
2. **Обновить `AnalysisIntegrator`** для автоматического определения типа данных
3. **Добавить фильтрацию по `attack_state`** для режима атаки

### Фаза 3: Тестирование и валидация (1-2 дня)
1. **Протестировать исправления** на реальных данных KlinLog
2. **Проверить качество данных** (должно быть > 0.5)
3. **Проверить доступность всех уровней** L1-L6
4. **Проверить корректность метрик** (значения в разумных пределах)

### Фаза 4: Документация и развёртывание (1 день)
1. **Обновить документацию** по работе с KlinLog
2. **Создать руководство по устранению неполадок**
3. **Развернуть исправления** в продакшен

---

## 5. ОЖИДАЕМЫЕ РЕЗУЛЬТАТЫ

После внедрения всех исправлений:

1. **Качество данных KlinLog**: > 0.5 (хорошее)
2. **Доступность уровней**: Все 6 уровней доступны для анализа
3. **Корректность метрик**: Значения в разумных пределах (не запредельные)
4. **Логика режима атаки**: Корректная фильтрация данных по `attack_state > 0`
5. **Разделение источников данных**: Правильное использование SimpleBGC и Klin данных

---

## 6. РИСКИ И МИТИГАЦИЯ

### Риск 1: Нарушение обратной совместимости
**Митогиция:** Сохранить старый интерфейс, добавить новые методы с префиксом `_klinlog_`

### Риск 2: Увеличение времени обработки
**Митогиция:** Добавить кэширование, оптимизировать фильтрацию по message_id

### Риск 3: Сложность тестирования
**Митогиция:** Создать комплексные тесты с реальными данными KlinLog

---

## 7. ЗАКЛЮЧЕНИЕ

Данный план правок решает ключевые проблемы проекта GimbalAnalyze с KlinLog данными:
1. **Низкое качество данных** из-за неправильной обработки структуры KlinLog
2. **Путаница с полями** из трёх источников (SimpleBGC, САУ Клин, MAVLink)
3. **Отсутствие логики режима атаки** на основе `attack_state`

**Связанные документы:**
- Точный маппинг переменных: [`plans/accurate_variable_mapping_v3.md`](plans/accurate_variable_mapping_v3.md)
- Архитектурный анализ: [`plans/adapter_architecture_and_data_synchronization_report_20260401.md`](plans/adapter_architecture_and_data_synchronization_report_20260401.md)
- Финальный план правок: [`plans/final_production_fixes_plan_20260402.md`](plans/final_production_fixes_plan_20260402.md)

Реализация плана позволит:
- Улучшить точность анализа KlinLog данных (качество > 0.5)
- Обеспечить корректную работу всех 6 уровней анализа
- Правильно разделять данные по трём источникам
- Реализовать логику режима атаки на основе `attack_state > 0`
- Подготовить систему к продакшен использованию

**Рекомендуемый порядок выполнения:** Следовать фазам внедрения, начиная с критических исправлений.

---

*Документ подготовлен на основе анализа кода и тестирования от 2026-04-02*
*Автор: STAN*
*Статус: Обновлён с учётом трёх источников данных и ссылок на документацию*