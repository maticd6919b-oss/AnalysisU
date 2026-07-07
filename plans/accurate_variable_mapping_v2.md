# Точное соответствие переменных САУ Клин для анализа (Версия 2)

**Дата:** 26 февраля 2026 г.  
**Проект:** GimbalAnalyze  
**Цель:** Создание точного соответствия между переменными в логе САУ Клин (messages.xml) и метриками анализа

## 1. Анализ структуры лога из messages.xml

### 1.1 Общая структура лога
Файл `config/custom_log_config/messages.xml` определяет бинарный формат лога САУ Клин с 17 типами сообщений:

| **ID** | **Название сообщения** | **Описание** | **Частота** |
|--------|------------------------|--------------|-------------|
| 1 | `REALTIME_DATA_4` | Данные подвеса SimpleBGC32 | Высокая (100-1000 Гц) |
| 2 | `TRACKER_OFFSET_ANGLES` | Смещение цели в кадре | 25 Гц |
| 3 | `CLICK` | Углы кликов (управление) | 25 Гц |
| 4 | `GIMBAL_CONTROL` | Управление подвесом | 25 Гц |
| 5 | `KLIN_FORSING_SUM` | Интегральный форсинг | 25 Гц |
| 6 | `KLIN_FORSING_PROP` | Пропорциональный форсинг | 25 Гц |
| 7 | `KLIN_FORSING_DIFF` | Дифференциальный форсинг | 25 Гц |
| 8 | `KLIN_ROLL_OUTPUT` | Выход по крену | 25 Гц |
| 9 | `KLIN_PITCH_OUTPUT` | Выход по тангажу | 25 Гц |
| 10 | `KLIN_YAW_OUTPUT` | Выход по рысканью | 25 Гц |
| 11 | `KLIN_PWM_OUTPUT` | PWM команды | 25 Гц |
| 12 | `UAV_ATTITUDE` | Ориентация БПЛА | 10-25 Гц |
| 13 | `UAV_VFR` | Скорость и высота БПЛА | 10 Гц |
| 14 | `KLIN_DISTANCE` | Расстояние до цели | 25 Гц |
| 15 | `KLIN_DELTA_ANGLES` | Угловые ошибки | 25 Гц |
| 16 | `KLIN_ATTACK_STATE` | Состояние атаки | 1 Гц |
| 17 | `TRACKER_STATE` | Состояние трекера | 25 Гц |

### 1.2 Детальный анализ полей сообщений

#### 1.2.1 Сообщение 1: REALTIME_DATA_4 (SimpleBGC32 данные)
**Источник:** Подвес SimpleBGC32  
**Частота:** 100-1000 Гц  
**Поля:**

| **Поле в логе** | **Тип** | **Описание** | **Единицы** | **Коэффициент** |
|-----------------|---------|--------------|-------------|-----------------|
| `ACC_DATA_ROLL` | int16 | Акселерометр Roll | 1/512 g | ÷ 512 |
| `GYRO_DATA_ROLL` | int16 | Гироскоп Roll | 0.061037° /с | × 0.061037 |
| `ACC_DATA_PITCH` | int16 | Акселерометр Pitch | 1/512 g | ÷ 512 |
| `GYRO_DATA_PITCH` | int16 | Гироскоп Pitch | 0.061037° /с | × 0.061037 |
| `ACC_DATA_YAW` | int16 | Акселерометр Yaw | 1/512 g | ÷ 512 |
| `GYRO_DATA_YAW` | int16 | Гироскоп Yaw | 0.061037° /с | × 0.061037 |
| `RC_ROLL` | int16 | PWM команда Roll | микросекунды | - |
| `RC_PITCH` | int16 | PWM команда Pitch | микросекунды | - |
| `RC_YAW` | int16 | PWM команда Yaw | микросекунды | - |
| `RC_CMD` | int16 | PWM команда CMD | микросекунды | - |
| `IMU_ANGLE_ROLL` | int16 | Угол IMU Roll | 0.02197° | × 0.02197265625 |
| `IMU_ANGLE_PITCH` | int16 | Угол IMU Pitch | 0.02197° | × 0.02197265625 |
| `IMU_ANGLE_YAW` | int16 | Угол IMU Yaw | 0.02197° | × 0.02197265625 |
| `FRAME_IMU_ANGLE_ROLL` | int16 | Угол рамки Roll | 0.02197° | × 0.02197265625 |
| `FRAME_IMU_ANGLE_PITCH` | int16 | Угол рамки Pitch | 0.02197° | × 0.02197265625 |
| `FRAME_IMU_ANGLE_YAW` | int16 | Угол рамки Yaw | 0.02197° | × 0.02197265625 |
| `TARGET_ANGLE_ROLL` | int16 | Целевой угол Roll | 0.02197° | × 0.02197265625 |
| `TARGET_ANGLE_PITCH` | int16 | Целевой угол Pitch | 0.02197° | × 0.02197265625 |
| `TARGET_ANGLE_YAW` | int16 | Целевой угол Yaw | 0.02197° | × 0.02197265625 |
| `MOTOR_POWER_ROLL` | uint8 | Мощность мотора Roll | % (0-255) | ÷ 255 × 100 |
| `MOTOR_POWER_PITCH` | uint8 | Мощность мотора Pitch | % (0-255) | ÷ 255 × 100 |
| `MOTOR_POWER_YAW` | uint8 | Мощность мотора Yaw | % (0-255) | ÷ 255 × 100 |
| `FRAME_CAM_ANGLE_ROLL` | int16 | Угол камеры Roll | 0.02197° | × 0.02197265625 |
| `FRAME_CAM_ANGLE_PITCH` | int16 | Угол камеры Pitch | 0.02197° | × 0.02197265625 |
| `FRAME_CAM_ANGLE_YAW` | int16 | Угол камеры Yaw | 0.02197° | × 0.02197265625 |
| `BALANCE_ERROR_ROLL` | int16 | Ошибка баланса Roll | 0.02197° | × 0.02197265625 |
| `BALANCE_ERROR_PITCH` | int16 | Ошибка баланса Pitch | 0.02197° | × 0.02197265625 |
| `BALANCE_ERROR_YAW` | int16 | Ошибка баланса Yaw | 0.02197° | × 0.02197265625 |
| `MOTOR_OUT_ROLL` | int16 | Выход мотора Roll | - | - |
| `MOTOR_OUT_PITCH` | int16 | Выход мотора Pitch | - | - |
| `MOTOR_OUT_YAW` | int16 | Выход мотора Yaw | - | - |
| `ACTUAL_ANGLE_ROLL` | int16 | Фактический угол Roll | 0.02197° | × 0.02197265625 |
| `ACTUAL_ANGLE_PITCH` | int16 | Фактический угол Pitch | 0.02197° | × 0.02197265625 |
| `ACTUAL_ANGLE_YAW` | int16 | Фактический угол Yaw | 0.02197° | × 0.02197265625 |

#### 1.2.2 Сообщение 2: TRACKER_OFFSET_ANGLES
**Поля:**
- `tracker_offsex_x` (float) - Смещение цели по X (пиксели → градусы)
- `tracker_offsex_y` (float) - Смещение цели по Y (пиксели → градусы)

**Примечание:** Опечатка в названии поля (`offsex` вместо `offset`)

#### 1.2.3 Сообщение 3: CLICK
**Поля:**
- `click_pitch_angle` (float) - Угол клика по тангажу (градусы)
- `click_yaw_angle` (float) - Угол клика по рысканью (градусы)

#### 1.2.4 Сообщение 4: GIMBAL_CONTROL
**Поля:**
- `yaw_control_angle` (float) - Управляющий угол по рысканью (градусы)
- `pitch_control_angle` (float) - Управляющий угол по тангажу (градусы)
- `yaw_control_speed` (float) - Управляющая скорость по рысканью (град/с)
- `pitch_control_speed` (float) - Управляющая скорость по тангажу (град/с)

#### 1.2.5 Сообщения 5-7: Форсинг
- **Сообщение 5:** `KLIN_FORSING_SUM` (интегральный)
  - `stretcher_output` (float) - Выход растяжителя
  - `integral_output` (float) - Интегральный выход
  - `integral_k` (float) - Коэффициент интегральный
  - `sum_output` (float) - Суммарный выход

- **Сообщение 6:** `KLIN_FORSING_PROP` (пропорциональный)
  - `prop_k` (float) - Коэффициент пропорциональный
  - `prop_output` (float) - Пропорциональный выход

- **Сообщение 7:** `KLIN_FORSING_DIFF` (дифференциальный)
  - `diff_k` (float) - Коэффициент дифференциальный
  - `diff_output` (float) - Дифференциальный выход

**Примечание:** Опечатка в названии (`FORSING` вместо `FORCING`)

#### 1.2.6 Сообщения 8-10: Выходы по осям
- **Сообщение 8:** `KLIN_ROLL_OUTPUT`
  - `roll_pid_angle` (float) - Угол от ПИД по крену
  - `roll_output_angle` (float) - Выходной угол по крену

- **Сообщение 9:** `KLIN_PITCH_OUTPUT`
  - `target_angle` (float) - Целевой угол по тангажу
  - `pitch_output_angle` (float) - Выходной угол по тангажу

- **Сообщение 10:** `KLIN_YAW_OUTPUT`
  - `yaw_output_angle` (float) - Выходной угол по рысканью

#### 1.2.7 Сообщение 11: KLIN_PWM_OUTPUT
**Поля:**
- `roll_pwm` (float) - PWM команда по крену (микросекунды)
- `pitch_pwm` (float) - PWM команда по тангажу (микросекунды)
- `gas_pwm` (float) - PWM команда газа (микросекунды)
- `yaw_pwm` (float) - PWM команда по рысканью (микросекунды)

#### 1.2.8 Сообщение 12: UAV_ATTITUDE
**Поля:**
- `uav_roll` (float) - Крен БПЛА (радианы)
- `uav_pitch` (float) - Тангаж БПЛА (радианы)
- `uav_yaw` (float) - Рыскание БПЛА (радианы)
- `uav_roll_speed` (float) - Скорость крена (рад/с)
- `uav_pitch_speed` (float) - Скорость тангажа (рад/с)
- `uav_yaw_speed` (float) - Скорость рыскания (рад/с)

#### 1.2.9 Сообщение 13: UAV_VFR
**Поля:**
- `uav_airspeed` (float) - Воздушная скорость (м/с)
- `uav_alt` (float) - Высота (метры)

#### 1.2.10 Сообщение 14: KLIN_DISTANCE
**Поля:**
- `ground_distance_target` (float) - Расстояние до цели по земле (метры)

#### 1.2.11 Сообщение 15: KLIN_DELTA_ANGLES
**Поля:**
- `target_angle_yaw` (float) - Угловая ошибка по рысканью (градусы)
- `target_angle_pitch` (float) - Угловая ошибка по тангажу (градусы)

#### 1.2.12 Сообщение 16: KLIN_ATTACK_STATE
**Поля:**
- `attack_state` (bool) - Состояние атаки (0/1)

#### 1.2.13 Сообщение 17: TRACKER_STATE
**Поля:**
- `tracker_state` (bool) - Состояние трекера (0/1)

## 2. Соответствие с переменными из кода САУ Клин

### 2.1 Основные соответствия

| **Переменная в коде** | **Сообщение в логе** | **Поле в логе** | **Примечания** |
|----------------------|----------------------|-----------------|----------------|
| `gimbal.gimbal_frame_yaw` | REALTIME_DATA_4 | `FRAME_IMU_ANGLE_YAW` | Требуется конвертация |
| `gimbal.gimbal_frame_pitch` | REALTIME_DATA_4 | `FRAME_IMU_ANGLE_PITCH` | Требуется конвертация |
| `gimbal.gimbal_imu_yaw` | REALTIME_DATA_4 | `IMU_ANGLE_YAW` | Требуется конвертация |
| `gimbal.gimbal_imu_pitch` | REALTIME_DATA_4 | `IMU_ANGLE_PITCH` | Требуется конвертация |
| `gimbal.yawspeed` | REALTIME_DATA_4 | `GYRO_DATA_YAW` | Требуется конвертация |
| `gimbal.pitchspeed` | REALTIME_DATA_4 | `GYRO_DATA_PITCH` | Требуется конвертация |
| `gimbal.uav_speed` | UAV_VFR | `uav_airspeed` | Прямое соответствие |
| `gimbal.uav_alt` | UAV_VFR | `uav_alt` | Прямое соответствие |
| `gimbal.Target_Distance` | KLIN_DISTANCE | `ground_distance_target` | Прямое соответствие |
| `gimbal.klinTrackerOffsetX` | TRACKER_OFFSET_ANGLES | `tracker_offsex_x` | Опечатка в названии |
| `gimbal.klinTrackerOffsetY` | TRACKER_OFFSET_ANGLES | `tracker_offsex_y` | Опечатка в названии |
| `self.angleDelta_yaw` | KLIN_DELTA_ANGLES | `target_angle_yaw` | Прямое соответствие |
| `self.angleDelta_yaw_filtered` | Нет в логе | - | Не логируется |
| `self.forcing_wind_PWM_sum` | KLIN_FORSING_SUM | `sum_output` | Прямое соответствие |
| `self.force_prop_coeff` | KLIN_FORSING_PROP | `prop_k` | Прямое соответствие |
| `self.force_diff_coeff` | KLIN_FORSING_DIFF | `diff_k` | Прямое соответствие |
| `self.force_sum_coeff` | KLIN_FORSING_SUM | `integral_k` | Прямое соответствие |
| `self.ground_distance_target` | KLIN_DISTANCE | `ground_distance_target` | Прямое соответствие |
| `self.ground_speed_target` | Нет в логе | - | Не логируется |
| `gimbal.isTrack` | TRACKER_STATE | `tracker_state` | Прямое соответствие |
| `gimbal.copterState` | Нет в логе | - | Не логируется |
| `gimbal.attack_wind_forcing` | Нет в логе | - | Не логируется |
| `gimbal.attack_filters_mode` | Нет в логе | - | Не логируется |
|