# Сводка по маппингу полей и типам масштабирования KlinLog

**Дата:** 3 апреля 2026 г.  
**Проект:** GimbalAnalyze  
**Цель:** Создать единый справочник соответствий полей KlinLog, типов масштабирования и коэффициентов для исправления ошибок в конфигурациях.

## 1. Категоризация сообщений (message_types.json)

| ID | Название | Частота | Категория | Тип масштабирования (общий) | Поля |
|----|----------|---------|-----------|----------------------------|------|
| 1 | REALTIME_DATA_4 | 100-1000 Гц | simplebgc | simplebgc | ACC_DATA_ROLL, GYRO_DATA_ROLL, ACC_DATA_PITCH, GYRO_DATA_PITCH, ACC_DATA_YAW, GYRO_DATA_YAW, IMU_ANGLE_ROLL, IMU_ANGLE_PITCH, IMU_ANGLE_YAW, FRAME_IMU_ANGLE_ROLL, FRAME_IMU_ANGLE_PITCH, FRAME_IMU_ANGLE_YAW, TARGET_ANGLE_ROLL, TARGET_ANGLE_PITCH, TARGET_ANGLE_YAW, ACTUAL_ANGLE_ROLL, ACTUAL_ANGLE_PITCH, ACTUAL_ANGLE_YAW, MOTOR_POWER_ROLL, MOTOR_POWER_PITCH, MOTOR_POWER_YAW, MOTOR_OUT_ROLL, MOTOR_OUT_PITCH, MOTOR_OUT_YAW, BALANCE_ERROR_ROLL, BALANCE_ERROR_PITCH, BALANCE_ERROR_YAW, RC_ROLL, RC_PITCH, RC_YAW, RC_CMD |
| 2 | TRACKER_OFFSET_ANGLES | 25 Гц | klin | klin | tracker_offset_x, tracker_offset_y |
| 3 | CLICK | 25 Гц | klin | klin | click_pitch_angle, click_yaw_angle |
| 4 | GIMBAL_CONTROL | 25 Гц | klin | klin | yaw_control_angle, pitch_control_angle, yaw_control_speed, pitch_control_speed |
| 5 | KLIN_FORSING_SUM | 25 Гц | klin | klin | sum_output, integral_k |
| 6 | KLIN_FORSING_PROP | 25 Гц | klin | klin | prop_output, prop_k |
| 7 | KLIN_FORSING_DIFF | 25 Гц | klin | klin | diff_output, diff_k |
| 8 | KLIN_ROLL_OUTPUT | 25 Гц | klin | klin | roll_output_angle |
| 9 | KLIN_PITCH_OUTPUT | 25 Гц | klin | klin | pitch_output_angle |
| 10 | KLIN_YAW_OUTPUT | 25 Гц | klin | klin | yaw_output_angle |
| 11 | KLIN_PWM_OUTPUT | 25 Гц | klin | klin | roll_pwm, pitch_pwm, gas_pwm, yaw_pwm |
| 12 | UAV_ATTITUDE | 10-25 Гц | mavlink | uav | uav_roll, uav_pitch, uav_yaw, uav_roll_speed, uav_pitch_speed, uav_yaw_speed |
| 13 | UAV_VFR | 10 Гц | mavlink | klin | uav_airspeed, uav_alt |
| 14 | KLIN_DISTANCE | 25 Гц | klin | klin | ground_distance_target |
| 15 | KLIN_DELTA_ANGLES | 25 Гц | klin | klin | target_angle_yaw, target_angle_pitch |
| 16 | KLIN_ATTACK_STATE | 1 Гц | klin | klin | attack_state |
| 17 | TRACKER_STATE | 25 Гц | klin | klin | tracker_state |

**Примечание:** Общий тип масштабирования (`scaling_type`) в `message_types.json` используется для группировки, но детальный тип для каждого поля должен быть указан в `field_scaling_mapping.json`.

## 2. Типы масштабирования для полей (field_scaling_mapping.json)

Текущее состояние (выявлены несоответствия):

### 2.1 Сообщение 1 (SimpleBGC32) – угловые меры
Все поля углов (например, `IMU_ANGLE_ROLL`, `TARGET_ANGLE_ROLL`, `ACTUAL_ANGLE_ROLL`, `FRAME_IMU_ANGLE_ROLL`, `FRAME_CAM_ANGLE_ROLL`, `BALANCE_ERROR_ROLL`) должны иметь тип **`angle_simplebgc`**.

**Текущее состояние:** Верно, все угловые поля сообщения 1 имеют `angle_simplebgc`.

### 2.2 Сообщение 1 – гироскопы
Поля `GYRO_DATA_ROLL`, `GYRO_DATA_PITCH`, `GYRO_DATA_YAW` должны иметь тип **`gyro_simplebgc`**.

**Текущее состояние:** Верно.

### 2.3 Сообщение 1 – акселерометры
Поля `ACC_DATA_ROLL`, `ACC_DATA_PITCH`, `ACC_DATA_YAW` должны иметь тип **`acc_simplebgc`**.

**Текущее состояние:** Верно.

### 2.4 Сообщение 1 – мощность двигателей
Поля `MOTOR_POWER_ROLL`, `MOTOR_POWER_PITCH`, `MOTOR_POWER_YAW` – это процент мощности (0‑255). Коэффициент: `1/255 * 100`. Тип масштабирования должен быть **`motor_power_simplebgc`** (отсутствует в `scale_factors.json`). Вместо этого сейчас используется `klin` (ошибка).

**Рекомендация:** Добавить тип `motor_power_simplebgc` с коэффициентом `0.39215686274509803` (100/255) или использовать существующий тип `klin` с коэффициентом 1.0, но тогда нужно применять дополнительный множитель в коде. Лучше создать отдельный тип.

### 2.5 Сообщение 1 – выходы двигателей
Поля `MOTOR_OUT_ROLL`, `MOTOR_OUT_PITCH`, `MOTOR_OUT_YAW` – это сырые значения (int16) без единиц измерения. Тип масштабирования должен быть **`motor_out_simplebgc`** (коэффициент 1.0). Сейчас используется `klin` (ошибка).

### 2.6 Сообщение 1 – PWM команды
Поля `RC_ROLL`, `RC_PITCH`, `RC_YAW`, `RC_CMD` – это микросекунды (µs). Тип масштабирования **`pwm`** (коэффициент 0.001 для перевода в миллисекунды). Сейчас верно.

### 2.7 Сообщение 12 (UAV_ATTITUDE) – углы БПЛА
Поля `uav_roll`, `uav_pitch`, `uav_yaw` – радианы. Тип масштабирования **`angle_uav`** (коэффициент 57.2957795131 для перевода в градусы). Сейчас верно.

### 2.8 Сообщение 12 – угловые скорости БПЛА
Поля `uav_roll_speed`, `uav_pitch_speed`, `uav_yaw_speed` – радианы/с. Тип масштабирования **`gyro_uav`** (коэффициент 57.2957795131). Сейчас верно.

### 2.9 Сообщение 13 (UAV_VFR) – скорость и высота
Поля `uav_airspeed`, `uav_alt` – метры/с и метры. Тип масштабирования **`klin`** (коэффициент 1.0). Сейчас верно.

### 2.10 Сообщение 15 (KLIN_DELTA_ANGLES) – угловые ошибки
Поля `target_angle_yaw`, `target_angle_pitch` – градусы. Тип масштабирования **`angle_klin`** (коэффициент 1.0). Сейчас верно.

### 2.11 Сообщение 2 (TRACKER_OFFSET_ANGLES) – смещения
Поля `tracker_offset_x`, `tracker_offset_y` – пиксели (позже переводятся в градусы). Тип масштабирования **`angle_klin`** (коэффициент 1.0). Сейчас верно.

### 2.12 Сообщение 4 (GIMBAL_CONTROL) – управляющие углы и скорости
- `yaw_control_angle`, `pitch_control_angle` – градусы → `angle_klin`.
- `yaw_control_speed`, `pitch_control_speed` – градусы/с → `gyro_klin`.

Сейчас верно.

### 2.13 Сообщения 5‑7 (Форсинг)
Поля `sum_output`, `prop_output`, `diff_output`, `prop_k`, `integral_k`, `diff_k` – безразмерные коэффициенты. Тип масштабирования **`klin`** (коэффициент 1.0). Сейчас верно.

### 2.14 Сообщения 8‑10 (Выходы ПИД)
Поля `roll_output_angle`, `pitch_output_angle`, `yaw_output_angle` – градусы → `angle_klin`. Сейчас верно.

### 2.15 Сообщение 11 (PWM команды)
Поля `roll_pwm`, `pitch_pwm`, `gas_pwm`, `yaw_pwm` – микросекунды → `pwm`. Сейчас верно.

### 2.16 Сообщение 14 (KLIN_DISTANCE)
Поле `ground_distance_target` – метры → `klin`. Сейчас верно.

### 2.17 Сообщение 16 (KLIN_ATTACK_STATE)
Поле `attack_state` – булево → `klin`. Сейчас верно.

### 2.18 Сообщение 17 (TRACKER_STATE)
Поле `tracker_state` – булево → `klin`. Сейчас верно.

## 3. Коэффициенты масштабирования (scale_factors.json)

Текущие коэффициенты:

| Тип | Коэффициент | Описание |
|-----|-------------|----------|
| `angle_simplebgc` | 0.02197265625 | миллиградусы → градусы |
| `gyro_simplebgc` | 0.061037 | миллиградусы/с → градусы/с |
| `acc_simplebgc` | 0.001953125 | 1/512 g → g |
| `angle_uav` | 57.2957795131 | радианы → градусы |
| `gyro_uav` | 57.2957795131 | радианы/с → градусы/с |
| `pwm` | 0.001 | микросекунды → миллисекунды |
| `angle_klin` | 1.0 | без изменений (градусы) |
| `gyro_klin` | 1.0 | без изменений (градусы/с) |
| `acc_klin` | 1.0 | зарезервировано |
| `klin` | 1.0 | общий тип для безразмерных данных |

**Отсутствующие типы:**
- `motor_power_simplebgc` – коэффициент 0.39215686274509803 (100/255)
- `motor_out_simplebgc` – коэффициент 1.0
- `motor_current_simplebgc` – не используется
- `temperature_simplebgc` – не используется

## 4. Несоответствия и ошибки

### 4.1 Ошибки в field_scaling_mapping.json (по результатам check_scaling_types.py)

1. **Поля сообщения 1, которые ошибочно имеют тип `klin`:**
   - `MOTOR_POWER_ROLL`, `MOTOR_POWER_PITCH`, `MOTOR_POWER_YAW`
   - `MOTOR_OUT_ROLL`, `MOTOR_OUT_PITCH`, `MOTOR_OUT_YAW`

2. **Поля сообщения 1, которые ошибочно имеют тип `pwm`:**
   - `EXT_FC_ROLL`, `EXT_FC_PITCH` (их нет в сообщении 1, возможно, лишние)

3. **Поля сообщения 15, которые имеют тип `angle_klin` – верно.**

4. **Поля сообщения 12, которые имеют тип `angle_uav` и `gyro_uav` – верно.**

5. **Дублирование `BALANCE_ERROR_*` (строки 85‑87) – дубликаты, нужно удалить.**

### 4.2 Рекомендации по исправлению

1. **Добавить новые типы масштабирования в `scale_factors.json`:**
   - `motor_power_simplebgc`: 0.39215686274509803
   - `motor_out_simplebgc`: 1.0

2. **Обновить `field_scaling_mapping.json`:**
   - Для `MOTOR_POWER_*` установить `motor_power_simplebgc`
   - Для `MOTOR_OUT_*` установить `motor_out_simplebgc`
   - Удалить дубликаты `BALANCE_ERROR_*` (оставить только первые вхождения)
   - Удалить лишние поля `EXT_FC_ROLL`, `EXT_FC_PITCH`, если они не существуют в messages.xml

3. **Проверить, что все поля из `message_types.json` присутствуют в `field_scaling_mapping.json`.** Если отсутствуют – добавить с соответствующим типом.

4. **Убедиться, что для каждого типа в `field_scaling_mapping.json` есть запись в `scale_factors.json`.**

## 5. Практические шаги

1. Создать скрипт для автоматического исправления на основе этого документа.
2. Запустить проверку после исправлений.
3. Протестировать маппинг на реальных данных (анализ покрытия полей).
4. Обновить конфигурацию метрик, если требуется.

## 6. Ссылки

- `accurate_variable_mapping_v2.md` – исходное соответствие полей.
- `accurate_variable_mapping_v3.md` – уточнённое соответствие с фильтрацией.
- `message_types.json` – категоризация сообщений.
- `field_scaling_mapping.json` – текущий маппинг типов масштабирования.
- `scale_factors.json` – коэффициенты.

---
*Документ составлен для исправления архитектурных ошибок в маппинге полей KlinLog.*