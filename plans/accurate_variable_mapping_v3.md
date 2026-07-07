# Точное соответствие переменных САУ Клин для анализа (Версия 3)

**Дата:** 26 февраля 2026 г.  
**Проект:** GimbalAnalyze  
**Цель:** Создание точного соответствия между переменными в логе САУ Клин (messages.xml) и метриками анализа с учетом исправлений

## 1. Ключевые исправления и уточнения

### 1.1 Исправленные названия полей (по информации пользователя)

1. **TRACKER_OFFSET_ANGLES:**
   - `tracker_offset_x` (было `tracker_offsex_x`) - смещение цели по X
   - `tracker_offset_y` (было `tracker_offsex_y`) - смещение цели по Y

2. **KLIN_DELTA_ANGLES:**
   - `target_angle_yaw` = `angleDelta_yaw_filtered` - отфильтрованная ошибка по рысканью
   - `target_angle_pitch` = `angleDelta_pitch_filtered` - отфильтрованная ошибка по тангажу

**Важное уточнение:** Поля `target_angle_yaw` и `target_angle_pitch` в сообщении `KLIN_DELTA_ANGLES` представляют собой **отфильтрованные угловые ошибки** (разницы между линией визирования и положением БПЛА), которые являются **управляющими воздействиями** для расчета PWM.

### 1.2 Смысловое значение переменных

| **Переменная в логе** | **Физический смысл** | **Использование в САУ** |
|----------------------|----------------------|-------------------------|
| `target_angle_yaw` | Отфильтрованная угловая ошибка по рысканью (разница LOS - БПЛА) | Управляющее воздействие для расчета PWM по рысканью |
| `target_angle_pitch` | Отфильтрованная угловая ошибка по тангажу (разница LOS - БПЛА) | Управляющее воздействие для расчета PWM по тангажу |
| `tracker_offset_x` | Смещение цели по X в кадре (пиксели → углы) | Для расчета сырой ошибки |
| `tracker_offset_y` | Смещение цели по Y в кадре (пиксели → углы) | Для расчета сырой ошибки |

## 2. Обновленное соответствие с переменными из кода САУ Клин

### 2.1 Основные соответствия (с учетом исправлений)

| **Переменная в коде** | **Сообщение в логе** | **Поле в логе** | **Тип данных** | **Примечания** |
|----------------------|----------------------|-----------------|----------------|----------------|
| `self.angleDelta_yaw_filtered` | KLIN_DELTA_ANGLES | `target_angle_yaw` | float | **Отфильтрованная ошибка рысканья** |
| `self.angleDelta_pitch_filtered` | KLIN_DELTA_ANGLES | `target_angle_pitch` | float | **Отфильтрованная ошибка тангажа** |
| `gimbal.klinTrackerOffsetX` | TRACKER_OFFSET_ANGLES | `tracker_offset_x` | float | Смещение цели по X |
| `gimbal.klinTrackerOffsetY` | TRACKER_OFFSET_ANGLES | `tracker_offset_y` | float | Смещение цели по Y |
| `gimbal.gimbal_frame_yaw` | REALTIME_DATA_4 | `FRAME_IMU_ANGLE_YAW` | int16 | × 0.02197265625 → градусы |
| `gimbal.gimbal_frame_pitch` | REALTIME_DATA_4 | `FRAME_IMU_ANGLE_PITCH` | int16 | × 0.02197265625 → градусы |
| `gimbal.gimbal_imu_yaw` | REALTIME_DATA_4 | `IMU_ANGLE_YAW` | int16 | × 0.02197265625 → градусы |
| `gimbal.gimbal_imu_pitch` | REALTIME_DATA_4 | `IMU_ANGLE_PITCH` | int16 | × 0.02197265625 → градусы |
| `gimbal.yawspeed` | REALTIME_DATA_4 | `GYRO_DATA_YAW` | int16 | × 0.061037 → град/с |
| `gimbal.pitchspeed` | REALTIME_DATA_4 | `GYRO_DATA_PITCH` | int16 | × 0.061037 → град/с |
| `gimbal.uav_speed` | UAV_VFR | `uav_airspeed` | float | Прямое соответствие |
| `gimbal.uav_alt` | UAV_VFR | `uav_alt` | float | Прямое соответствие |
| `self.ground_distance_target` | KLIN_DISTANCE | `ground_distance_target` | float | Прямое соответствие |
| `self.forcing_wind_PWM_sum` | KLIN_FORSING_SUM | `sum_output` | float | Прямое соответствие |
| `self.force_prop_coeff` | KLIN_FORSING_PROP | `prop_k` | float | Прямое соответствие |
| `self.force_diff_coeff` | KLIN_FORSING_DIFF | `diff_k` | float | Прямое соответствие |
| `self.force_sum_coeff` | KLIN_FORSING_SUM | `integral_k` | float | Прямое соответствие |
| `gimbal.isTrack` | TRACKER_STATE | `tracker_state` | bool | Прямое соответствие |

### 2.2 Цепочка преобразований данных

```
Камера → Трекер → САУ Клин → Лог → Анализатор
```

1. **Камера:** Получает изображение с целью
2. **Трекер:** Определяет `tracker_offset_x`, `tracker_offset_y` (сырые смещения)
3. **САУ Клин:** 
   - Преобразует смещения в угловые ошибки
   - Фильтрует ошибки через Калмана → `target_angle_yaw`, `target_angle_pitch`
   - Применяет ПИД и форсинг
   - Вычисляет PWM команды
4. **Лог:** Записывает все промежуточные и конечные переменные
5. **Анализатор:** Использует записанные переменные для оценки работы системы

## 3. Обновленный маппинг для анализаторов GimbalAnalyze

### 3.1 Уровень L1: Базовая точность (СЫРЫЕ данные)

| **Метрика L1** | **Источник в логе** | **Расчет/Преобразование** | **Комментарий** |
|----------------|---------------------|---------------------------|-----------------|
| `error_yaw_raw` | **Расчетная** | Из `tracker_offset_x` и FOV | Сырая ошибка из трекера |
| `error_pitch_raw` | **Расчетная** | Из `tracker_offset_y` и FOV | Сырая ошибка из трекера |
| `tracking_status` | TRACKER_STATE | `tracker_state` (bool) | Статус трекинга |
| `target_position_x` | TRACKER_OFFSET_ANGLES | `tracker_offset_x` (нормализация) | Смещение цели по X |
| `target_position_y` | TRACKER_OFFSET_ANGLES | `tracker_offset_y` (нормализация) | Смещение цели по Y |
| `gimbal_angles` | REALTIME_DATA_4 | Углы подвеса (после конвертации) | Фактические углы камеры |

**Формула расчета сырой ошибки:**
```
error_yaw_raw = tracker_offset_x * (hfow / width)  [градусы]
error_pitch_raw = tracker_offset_y * (vfow / height) [градусы]
```

### 3.2 Уровень L2: Фильтрация (ОТФИЛЬТРОВАННЫЕ данные)

| **Метрика L2** | **Источник в логе** | **Расчет/Преобразование** | **Комментарий** |
|----------------|---------------------|---------------------------|-----------------|
| `error_yaw_filtered` | KLIN_DELTA_ANGLES | `target_angle_yaw` (прямо) | **Отфильтрованная ошибка рысканья** |
| `error_pitch_filtered` | KLIN_DELTA_ANGLES | `target_angle_pitch` (прямо) | **Отфильтрованная ошибка тангажа** |
| `filter_effectiveness` | **Расчетная** | 1 - RMS(фильтр)/RMS(сырой) | Эффективность фильтрации |
| `yawspeed` | REALTIME_DATA_4 | `GYRO_DATA_YAW` × 0.061037 | Угловая скорость рысканья |
| `pitchspeed` | REALTIME_DATA_4 | `GYRO_DATA_PITCH` × 0.061037 | Угловая скорость тангажа |
| `distance_filtered` | KLIN_DISTANCE | `ground_distance_target` | Отфильтрованное расстояние |

**Важно:** Теперь у нас есть прямые данные об отфильтрованных ошибках!

### 3.3 Уровень L3: ПИД-регулятор (УПРАВЛЯЮЩИЕ воздействия)

| **Метрика L3** | **Источник в логе** | **Расчет/Преобразование** | **Комментарий** |
|----------------|---------------------|---------------------------|-----------------|
| `pid_output_yaw` | KLIN_YAW_OUTPUT | `yaw_output_angle` | Выход ПИД по рысканью |
| `pid_output_pitch` | KLIN_PITCH_OUTPUT | `pitch_output_angle` | Выход ПИД по тангажу |
| `pid_output_roll` | KLIN_ROLL_OUTPUT | `roll_output_angle` | Выход ПИД по крену |
| `pid_input_yaw` | KLIN_DELTA_ANGLES | `target_angle_yaw` | Вход ПИД (отфильтрованная ошибка) |
| `pid_input_pitch` | KLIN_DELTA_ANGLES | `target_angle_pitch` | Вход ПИД (отфильтрованная ошибка) |
| `pwm_commands` | KLIN_PWM_OUTPUT | Roll, Pitch, Yaw, Gas PWM | Конечные PWM команды |

### 3.4 Уровень L4: Форсинг (КОМПЕНСАЦИЯ внешних воздействий)

| **Метрика L4** | **Источник в логе** | **Расчет/Преобразование** | **Комментарий** |
|----------------|---------------------|---------------------------|-----------------|
| `forcing_sum` | KLIN_FORSING_SUM | `sum_output` | Интегральный форсинг |
| `forcing_prop` | KLIN_FORSING_PROP | `prop_output` | Пропорциональный форсинг |
| `forcing_diff` | KLIN_FORSING_DIFF | `diff_output` | Дифференциальный форсинг |
| `forcing_kp` | KLIN_FORSING_PROP | `prop_k` | Коэффициент Kp форсинга |
| `forcing_ki` | KLIN_FORSING_SUM | `integral_k` | Коэффициент Ki форсинга |
| `forcing_kd` | KLIN_FORSING_DIFF | `diff_k` | Коэффициент Kd форсинга |
| `forcing_total` | **Расчетная** | sum + prop + diff | Суммарный форсинг |
| `forcing_ratio` | **Расчетная** | forcing_total / pid_output | Отношение форсинга к ПИД |

### 3.5 Уровень L5: Адаптация (ИЗМЕНЕНИЕ параметров)

| **Метрика L5** | **Источник в логе** | **Расчет/Преобразование** | **Комментарий** |
|----------------|---------------------|---------------------------|-----------------|
| `adaptive_coeff_kp` | KLIN_FORSING_PROP | `prop_k` (изменения во времени) | Адаптация Kp |
| `adaptive_coeff_ki` | KLIN_FORSING_SUM | `integral_k` (изменения во времени) | Адаптация Ki |
| `adaptive_coeff_kd` | KLIN_FORSING_DIFF | `diff_k` (изменения во времени) | Адаптация Kd |
| `external_conditions` | UAV_VFR, UAV_ATTITUDE | Скорость, высота, ориентация | Условия для адаптации |
| `adaptation_speed` | **Расчетная** | Производная коэффициентов | Скорость адаптации |

### 3.6 Уровень L6: Диагностика (ИНТЕГРАЛЬНАЯ оценка)

| **Метрика L6** | **Источник в логе** | **Расчет/Преобразование** | **Комментарий** |
|----------------|---------------------|---------------------------|-----------------|
| `final_distance` | KLIN_DISTANCE | `ground_distance_target` (конечное) | Результат атаки |
| `final_error_yaw` | KLIN_DELTA_ANGLES | `target_angle_yaw` (конечное) | Конечная ошибка рысканья |
| `final_error_pitch` | KLIN_DELTA_ANGLES | `target_angle_pitch` (конечное) | Конечная ошибка тангажа |
| `attack_state` | KLIN_ATTACK_STATE | `attack_state` | Состояние атаки |
| `system_performance` | **Интегральная** | Все метрики L1-L5 | Общая оценка |
| `diagnostic_flags` | **Аналитическая** | Анализ аномалий | Диагностические флаги |

## 4. Практическая реализация для GimbalAnalyze

### 4.1 Необходимые адаптеры данных

1. **KlinLogAdapter:** Парсер бинарного лога САУ Клин
   - Чтение структуры из messages.xml
   - Применение коэффициентов конвертации
   - Объединение сообщений по timestamp

2. **KlinDataIntegrator:** Интегратор данных из разных источников
   - Синхронизация с данными ArduPilot
   - Синхронизация с данными SimpleBGC
   - Создание единого DataFrame

### 4.2 Расчетные метрики (которые нужно реализовать)

1. **Сырая ошибка из смещений:**
```python
def calculate_raw_error(tracker_offset_x, tracker_offset_y, hfow, vfow, width, height):
    error_yaw_raw = tracker_offset_x * (hfow / width)  # градусы
    error_pitch_raw = tracker_offset_y * (vfow / height)  # градусы
    return error_yaw_raw, error_pitch_raw
```

2. **Эффективность фильтрации:**
```python
def calculate_filter_effectiveness(error_raw, error_filtered):
    rms_raw = np.sqrt(np.mean(error_raw**2))
    rms_filtered = np.sqrt(np.mean(error_filtered**2))
    effectiveness = 1 - (rms_filtered / rms_raw) if rms_raw > 0 else 0
    return effectiveness
```

3. **Отношение форсинга к ПИД:**
```python
def calculate_forcing_ratio(forcing_total, pid_output):
    ratio = forcing_total / pid_output if pid_output != 0 else 0
    return ratio
```

### 4.3 Конфигурационные параметры

1. **Коэффициенты конвертации SimpleBGC32:**
```json
{
  "simplebgc_conversion": {
    "angle_scale": 0.02197265625,
    "gyro_scale": 0.06103701895,
    "acc_scale": 0.001953125  # 1/512
  }
}
```

2. **Пороговые значения для метрик:**
```json
{
  "thresholds": {
    "l1": {
      "max_raw_error": 5.0,
      "min_tracking_confidence": 0.7
    },
    "l2": {
      "min_filter_effectiveness": 0.3,
      "max_yawspeed": 10.0
    },
    "l4": {
      "max_forcing_ratio": 0.5,
      "forcing_activation_threshold": 0.1
    }
  }
}
```

## 5. Выводы и рекомендации

### 5.1 Положительные аспекты

1. **Полные данные для анализа L2:** Теперь есть прямые данные об отфильтрованных ошибках
2. **Хорошая инструментация форсинга:** Все компоненты