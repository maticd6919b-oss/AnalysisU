# Точное соответствие переменных — актуальное состояние (v4)

Дата: 2026-06-15  
Основание: `plans/accurate_variable_mapping_v3.md`, `test_logs/full_test_logset/messages.xml`  
Версия: 4 (после исправления Simple BGC scaling и сверки с реальными данными)

## 1. Структура сообщений в логе

| ID | Сообщение | Тип данных | Назначение |
|---|---|---|---|
| 1 | REALTIME_DATA_4 | int16/uint8/uint16 | **Simple BGC** — углы IMU, гироскоп, акселерометр, моторы, RC |
| 2 | TRACKER_OFFSET_ANGLES | float | Смещения цели от трекера ОЭС |
| 3 | CLICK | — | Данные клика |
| 4 | GIMBAL_CONTROL | float | Управляющие углы гиростабилизатора |
| 5 | KLIN_FORSING_SUM | float | Интегральный форсинг |
| 6 | KLIN_FORSING_PROP | float | Пропорциональный форсинг |
| 7 | KLIN_FORSING_DIFF | float | Дифференциальный форсинг |
| 8 | KLIN_ROLL_OUTPUT | float | Выход ПИД по крену |
| 9 | KLIN_PITCH_OUTPUT | float | Выход ПИД по тангажу |
| 10 | KLIN_YAW_OUTPUT | float | Выход ПИД по рысканью |
| 11 | KLIN_PWM_OUTPUT | float | **PWM команды** (1000-2000 мкс) |
| 12 | UAV_ATTITUDE | float | **MAVLink** — ориентация БПЛА (уже градусы) |
| 13 | UAV_VFR | float | **MAVLink** — скорость, высота БПЛА |
| 14 | KLIN_DISTANCE | float | Расстояние до цели |
| 15 | KLIN_DELTA_ANGLES | **float** | **Отфильтрованные ошибки САУ** (градусы) |
| 16 | KLIN_ATTACK_STATE | bool | Состояние атаки |
| 17 | TRACKER_STATE | bool | Статус трекера |

## 2. Коэффициенты масштабирования Simple BGC (REALTIME_DATA_4)

Из документации Simple BGC 32-bit:

| Параметр | Коэффициент | Применяется к |
|---|---|---|
| **Углы** (IMU_ANGLE_*, TARGET_ANGLE_*, FRAME_IMU_ANGLE_*, ACTUAL_ANGLE_*) | **0.02197265625** (360°/2¹⁴) | int16 → градусы |
| **Гироскоп** (GYRO_DATA_*) | **0.06103701895** град/с/bit | int16 → град/с |
| **Акселерометр** (ACC_DATA_*) | **0.001953125** (1/512) | int16 → g (или м/с² × scale) |

## 3. Маппинг полей — текущее состояние

### 3.1 Поля из REALTIME_DATA_4 (Simple BGC — int16, требуют масштабирования)

| Поле в логе | Внутреннее имя (lowercase) | Масштаб | Статус в ME |
|---|---|---|---|
| `IMU_ANGLE_ROLL` | `imu_angle_roll` | ×0.02197 → ° | ✅ `l1_imu_stability_*` |
| `IMU_ANGLE_PITCH` | `imu_angle_pitch` | ×0.02197 → ° | ✅ применяется |
| `IMU_ANGLE_YAW` | `imu_angle_yaw` | ×0.02197 → ° | ✅ применяется |
| `TARGET_ANGLE_ROLL` | `target_angle_roll` | ×0.02197 → ° | ❌ **не применяется** |
| `TARGET_ANGLE_PITCH` | `target_angle_pitch` | ⚠️ **конфликт с KLIN_DELTA_ANGLES** | см. раздел 4 |
| `TARGET_ANGLE_YAW` | `target_angle_yaw` | ⚠️ **конфликт с KLIN_DELTA_ANGLES** | см. раздел 4 |
| `GYRO_DATA_ROLL` | `gyro_roll` / `gyro_x` | ×0.061037 → град/с | ✅ `l3_gyro_stability_*` |
| `GYRO_DATA_PITCH` | `gyro_pitch` / `gyro_y` | ×0.061037 → град/с | ✅ применяется |
| `GYRO_DATA_YAW` | `gyro_yaw` / `gyro_z` | ×0.061037 → град/с | ✅ применяется |
| `ACC_DATA_ROLL` | `acc_roll` | ×0.001953 → g | Не применяется |
| `ACC_DATA_PITCH` | `acc_pitch` | ×0.001953 → g | Не применяется |
| `ACC_DATA_YAW` | `acc_yaw` | ×0.001953 → g | Не применяется |
| `MOTOR_POWER_ROLL` | `motor_power_roll` | uint8, 0-255 | Не масштабируется |
| `FRAME_IMU_ANGLE_*` | `frame_imu_*` | ×0.02197 → ° | Не используется в ME |

### 3.2 Поля из KLIN_DELTA_ANGLES (САУ — float, УЖЕ в градусах)

| Поле в логе | Внутреннее имя | Единицы | Статус |
|---|---|---|---|
| `target_angle_yaw` | `target_angle_yaw` | **градусы (уже)** | ✅ БЕЗ масштабирования |
| `target_angle_pitch` | `target_angle_pitch` | **градусы (уже)** | ✅ БЕЗ масштабирования |

### 3.3 Поля из других сообщений (НЕ требуют масштабирования)

| Сообщение | Поля | Тип | Единицы |
|---|---|---|---|
| KLIN_PWM_OUTPUT | `roll_pwm`, `pitch_pwm`, `yaw_pwm`, `gas_pwm` | float | микросекунды (1000-2000) |
| KLIN_FORSING_* | `sum_output`, `prop_output`, `diff_output`, `stretcher_output`, `integral_output` | float | raw |
| KLIN_*_OUTPUT | `roll_output`, `pitch_output`, `yaw_output` | float | raw |
| KLIN_ATTACK_STATE | `attack_state` | bool | 0/1 |
| TRACKER_STATE | `tracker_state`, `tracking_status` | bool | 0/1 |
| TRACKER_OFFSET_ANGLES | `tracker_offset_x`, `tracker_offset_y`, `fov_h`, `fov_v` | float | норм. координаты |
| UAV_ATTITUDE | `uav_roll`, `uav_pitch`, `uav_yaw` | float | градусы (уже) |
| UAV_VFR | `uav_airspeed`, `uav_alt` | float | м/с, метры |
| KLIN_DISTANCE | `ground_distance_target` | float | метры |

## 4. КОНФЛИКТ: `target_angle_yaw/pitch` — два источника

**Проблема:** В логе существует ДВА поля с именем `target_angle_yaw`:

| Источник | Сообщение | Тип | Диапазон в логе | Что это |
|---|---|---|---|---|
| `target_angle_yaw` (lowercase) | KLIN_DELTA_ANGLES | **float** | −80.6…+69.4° | **Отфильтрованная ошибка из САУ (градусы)** |
| `TARGET_ANGLE_YAW` (UPPERCASE) | REALTIME_DATA_4 | int16 → float | −11787…+32646 | **Сырые данные Simple BGC** |

**Текущее состояние:**  
- В DataFrame **присутствуют оба** поля (lowercase от KLIN_DELTA_ANGLES, UPPERCASE от REALTIME_DATA_4)
- MetricEngine использует **lowercase** версию (уже градусы) — масштабирование НЕ применяется
- `target_angle_pitch` — та же ситуация
- `target_angle_roll` — только UPPERCASE от REALTIME_DATA_4 (raw)

**Решение в YAML:**
- `target_angle_yaw` / `target_angle_pitch` → **БЕЗ масштабирования** (уже градусы из САУ)
- `target_angle_roll` → **с масштабированием** ×0.02197 (только raw существует)
- В будущем: переименовать поля для устранения конфликта (например, `sau_target_yaw` vs `sbgc_target_yaw`)

## 5. Состояние масштабирования в ME-метриках

| Метрика | Поле | Масштабирование | Статус |
|---|---|---|---|
| `l1_imu_stability_*` | `imu_angle_*` | ✅ ×0.02197 | Корректно |
| `l2_tracking_error_pitch/yaw` | `target_angle_pitch/yaw` | ❌ БЕЗ (уже градусы) | Корректно |
| `l2_tracking_error_combined` | `target_angle_*` | ❌ БЕЗ (уже градусы) | Корректно |
| `l2_control_error_*` | `target_angle_*` + `actual_*` | ❌ target / ✅ actual | Корректно |
| `l3_gyro_stability_*` | `gyro_*` | ✅ ×0.061037 | Корректно |
| `l3_accel_vibration_*` | `acc_*` | ❌ не применяется | Требует ×0.001953 |
| `l4_los_error_rms_yaw` | `target_angle_yaw` | ❌ БЕЗ (уже градусы) | Корректно (legacy, level4.py) |

## 6. Фактические данные гироскопа (gimbal_bak_2.bin)

| Поле | Raw std | ×0.061037 → град/с | Порог 0.5 град/с | Статус |
|---|---|---|---|---|
| `gyro_roll` | 1.06 | **0.065** | 0.5 | ✅ PASS |
| `gyro_pitch` | 8.40 | **0.513** | 0.5 | ❌ FAIL (0.513 > 0.5) |
| `gyro_yaw` | 2.83 | **0.173** | 0.5 | ✅ PASS |

Pitch — наиболее шумная ось (raw range −382…+424), после масштабирования всё ещё чуть выше порога.

## 7. Известные проблемы маппинга

| # | Проблема | Статус |
|---|---|---|
| 1 | Конфликт имён `target_angle_yaw` (САУ vs Simple BGC) | ⚠️ Работает, но хрупко. Нужно переименование |
| 2 | `acc_*` — без масштабирования | ❌ Пороги не соответствуют единицам |
| 3 | `actual_roll/pitch/yaw` — raw, требуют FieldMapper | ✅ Работает через FieldMapperV3 |
| 4 | `MOTOR_POWER_*` — uint8, нормировка `/100` вместо `/255` | ❌ Ложные срабатывания в `gimbal_vs_planes` |
| 5 | GYRO_DATA → `gyro_x/y/z` vs `gyro_roll/pitch/yaw` | ⚠️ Адаптер создаёт `gyro_x`, FieldMapper — `gyro_roll` |
