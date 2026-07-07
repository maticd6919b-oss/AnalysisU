# План исправления интерпретации переменных Klin log

## Основание для исправлений
На основе анализа структуры messages.xml, фактических данных лога и уточнений от пользователя выявлены системные ошибки в интерпретации переменных Klin log.

## Сводная таблица правильной интерпретации переменных

### 1. REALTIME_DATA_4 (данные подвеса)
| Переменная | Тип | Единицы измерения | Назначение | Текущая ошибка |
|------------|-----|-------------------|------------|----------------|
| IMU_ANGLE_ROLL | int16 | 0.01 градус (?) | Угол крена IMU | Не масштабирован |
| IMU_ANGLE_PITCH | int16 | 0.01 градус (?) | Угол тангажа IMU | Не масштабирован |
| IMU_ANGLE_YAW | int16 | 0.01 градус (?) | Угол рыскания IMU | Не масштабирован |
| ACTUAL_ANGLE_ROLL | int16 | 0.01 градус (?) | Фактический угол крена | Не масштабирован |
| ACTUAL_ANGLE_PITCH | int16 | 0.01 градус (?) | Фактический угол тангажа | Не масштабирован |
| ACTUAL_ANGLE_YAW | int16 | 0.01 градус (?) | Фактический угол рыскания | Не масштабирован |
| TARGET_ANGLE_ROLL | int16 | 0.01 градус (?) | Целевой угол крена подвеса | Используется как ошибка слежения |
| TARGET_ANGLE_PITCH | int16 | 0.01 градус (?) | Целевой угол тангажа подвеса | Используется как ошибка слежения |
| TARGET_ANGLE_YAW | int16 | 0.01 градус (?) | Целевой угол рыскания подвеса | Используется как ошибка слежения |
| MOTOR_OUT_ROLL | int16 | ? | Выход мотора крена | Не используется |
| MOTOR_OUT_PITCH | int16 | ? | Выход мотора тангажа | Не используется |
| MOTOR_OUT_YAW | int16 | ? | Выход мотора рыскания | Не используется |

**Примечание**: Требуется проверка протокола SimpleBGC32 для точного определения масштаба.

### 2. TRACKER_OFFSET_ANGLES (трекинг)
| Переменная | Тип | Единицы измерения | Назначение | Текущая ошибка |
|------------|-----|-------------------|------------|----------------|
| tracker_offset_x | float | градусы | Офсет от центра кадра по X | Конвертируется в пиксели |
| tracker_offset_y | float | градусы | Офсет от центра кадра по Y | Конвертируется в пиксели |

### 3. KLIN_DELTA_ANGLES (ошибки слежения)
| Переменная | Тип | Единицы измерения | Назначение | Текущая ошибка |
|------------|-----|-------------------|------------|----------------|
| target_angle_yaw | float | градусы | Ошибка слежения по рысканию | Используется верно |
| target_angle_pitch | float | градусы | Ошибка слежения по тангажу | Используется верно |

### 4. KLIN_PWM_OUTPUT (ШИМ управление)
| Переменная | Тип | Единицы измерения | Назначение | Текущая ошибка |
|------------|-----|-------------------|------------|----------------|
| roll_pwm | float | микросекунды | ШИМ крена (пересчитанный) | Используется верно |
| pitch_pwm | float | микросекунды | ШИМ тангажа (пересчитанный) | Используется верно |
| yaw_pwm | float | микросекунды | ШИМ рыскания (пересчитанный) | Всегда 0 в тестовом логе |
| gas_pwm | float | микросекунды | ШИМ двигателя БПЛА | Используется как yaw_pwm |

### 5. KLIN_FORSING_* (форсинг)
| Переменная | Тип | Единицы измерения | Назначение | Текущая ошибка |
|------------|-----|-------------------|------------|----------------|
| stretcher_output | float | ? | Выход stretcher (форсинг) | Маппится на forcing_feedforward |
| integral_output | float | ? | Интегральная составляющая форсинга | Маппится на pid_integral |
| integral_k | float | ? | Коэффициент интегральной составляющей | Маппится на pid_integral |
| sum_output | float | ? | Суммарный выход форсинга | Маппится на forcing_total |
| prop_k | float | ? | Коэффициент пропорциональной составляющей | Маппится на pid_proportional |
| prop_output | float | ? | Пропорциональная составляющая форсинга | Маппится на pid_proportional |
| diff_k | float | ? | Коэффициент дифференциальной составляющей | Маппится на pid_derivative |
| diff_output | float | ? | Дифференциальная составляющая форсинга | Маппится на pid_derivative |

### 6. KLIN_*_OUTPUT (выходы управления)
| Переменная | Тип | Единицы измерения | Назначение | Текущая ошибка |
|------------|-----|-------------------|------------|----------------|
| roll_pid_angle | float | градусы | Угол после ПИД регулятора (предварительный) | Маппится на pid_roll_angle |
| roll_output_angle | float | градусы | Угол после всех контуров управления | Маппится на control_roll_angle |
| target_angle (pitch) | float | градусы | Угол коррекции БПЛА по тангажу | Не используется |
| pitch_output_angle | float | градусы | Результирующий угол pitch | Маппится на control_pitch_angle |
| yaw_output_angle | float | градусы | Результирующий угол yaw | Маппится на control_yaw_angle |

## Рекомендации по исправлению

### 1. Исправление KlinLogAdapter.transform_to_standard_format()

#### 1.1. Масштабирование углов подвеса
```python
# Текущий код (строки 370-383):
if 'IMU_ANGLE_ROLL' in df.columns:
    result_df['actual_roll'] = df['IMU_ANGLE_ROLL']
    
# Исправленный код:
if 'IMU_ANGLE_ROLL' in df.columns:
    # Предполагаем масштаб 0.01 градус на единицу (требуется проверка)
    result_df['actual_roll'] = df['IMU_ANGLE_ROLL'] * 0.01
```

#### 1.2. Исправление tracker_offset_x/y
```python
# Текущий код (строки 401-404):
if 'tracker_offset_x' in df.columns:
    result_df['target_x'] = 960 + df['tracker_offset_x']  # ошибка!
    
# Исправленный код:
if 'tracker_offset_x' in df.columns:
    # tracker_offset_x уже в градусах, используем как ошибку слежения
    result_df['tracker_offset_x_deg'] = df['tracker_offset_x']
    # Для совместимости со старым кодом можно оставить target_x как есть
    # но лучше переименовать или убрать
    
# Текущий код (строки 349-358):
if 'tracker_offset_x' in df.columns and 'tracker_offset_y' in df.columns:
    hfow = 70.0  # градусов
    vfow = 40.0  # градусов
    width = 1920
    height = 1080
    result_df['epsilon_raw_yaw_from_tracker'] = df['tracker_offset_x'] * (hfow / width)
    
# Исправленный код:
if 'tracker_offset_x' in df.columns and 'tracker_offset_y' in df.columns:
    # tracker_offset_x уже в градусах, не нужно умножать
    result_df['epsilon_raw_yaw_from_tracker'] = df['tracker_offset_x']
    result_df['epsilon_raw_pitch_from_tracker'] = df['tracker_offset_y']
```

#### 1.3. Исправление маппинга форсинга
```python
# Текущий код (строки 411-430):
if 'prop_output' in df.columns:
    result_df['pid_proportional'] = df['prop_output']
    
# Исправленный код:
# Разделить форсинг и ПИД
if 'prop_output' in df.columns:
    result_df['forcing_proportional'] = df['prop_output']
if 'prop_k' in df.columns:
    result_df['forcing_proportional_k'] = df['prop_k']
```

### 2. Исправление level1.py

#### 2.1. Исправление расчета ошибки слежения
```python
# Текущий код (строки 58-80):
target_key = f"TARGET_ANGLE_{axis}"
actual_key = f"ACTUAL_ANGLE_{axis}"

# Исправленный код:
# Для ошибки слежения использовать KLIN_DELTA_ANGLES
if axis == "YAW":
    target_key = "target_angle_yaw"
elif axis == "PITCH":
    target_key = "target_angle_pitch"
elif axis == "ROLL":
    # Для крена может не быть отдельной переменной
    target_key = f"TARGET_ANGLE_{axis}"
    
actual_key = f"ACTUAL_ANGLE_{axis}"
```

### 3. Исправление FieldMapperV3

#### 3.1. Исправление маппинга ошибок слежения
```python
# Текущий код (строки 51-52):
'TARGET_ANGLE_YAW': 'error_yaw_filtered',
'TARGET_ANGLE_PITCH': 'error_pitch_filtered',

# Исправленный код:
'target_angle_yaw': 'error_yaw_filtered',
'target_angle_pitch': 'error_pitch_filtered',
# Убрать или переименовать маппинг для TARGET_ANGLE_*
```

#### 3.2. Добавление маппинга для форсинга
```python
# Добавить в klin_log_mapping:
'stretcher_output': 'forcing_feedforward',
'integral_output': 'forcing_integral',
'sum_output': 'forcing_total',
'prop_output': 'forcing_proportional',
'diff_output': 'forcing_derivative',
```

### 4. Исправление level2.py

#### 4.1. Исправление использования PWM переменных
```python
# Текущий код (строка 30):
self.pwm_fields = ["PWM_AILERON", "PWM_ELEVATOR", "PWM_RUDDER"]

# Исправленный код:
# Добавить поддержку Klin log PWM
self.pwm_fields = ["PWM_AILERON", "PWM_ELEVATOR", "PWM_RUDDER", 
                   "roll_pwm", "pitch_pwm", "yaw_pwm", "gas_pwm"]
```

## Приоритеты реализации

### Высокий приоритет (критические ошибки):
1. Исправление масштабирования углов подвеса в KlinLogAdapter
2. Исправление интерпретации tracker_offset_x/y
3. Исправление использования TARGET_ANGLE_* в level1.py

### Средний приоритет (функциональные ошибки):
1. Исправление маппинга в FieldMapperV3
2. Разделение форсинга и ПИД регулятора
3. Добавление поддержки Klin log PWM в level2.py

### Низкий приоритет (улучшения):
1. Документирование правильной интерпретации переменных
2. Добавление проверок масштабирования
3. Создание тестов для проверки корректности маппинга

## План тестирования исправлений

1. **Тест масштабирования углов**:
   - Загрузить тестовый лог
   - Проверить, что actual_roll/pitch/yaw в разумном диапазоне (например, ±180 градусов)

2. **Тест ошибки слежения**:
   - Сравнить target_angle_yaw/pitch с tracker_offset_x/y
   - Проверить, что значения коррелируют

3. **Тест PWM**:
   - Проверить, что roll_pwm, pitch_pwm в диапазоне [1000, 2000]
   - Проверить использование gas_pwm как yaw_pwm при необходимости

4. **Тест форсинга**:
   - Проверить, что переменные форсинга маппятся правильно
   - Убедиться, что не смешиваются с ПИД регулятором

## Заключение

Исправление интерпретации переменных Klin log необходимо для корректного расчета метрик анализа. Наиболее критичные ошибки связаны с масштабированием углов и неправильным использованием переменных для расчета ошибки слежения. Рекомендуется начать с исправлений высокого приоритета и провести тщательное тестирование.