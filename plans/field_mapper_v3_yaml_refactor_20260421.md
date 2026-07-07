# План рефакторинга FieldMapperV3: вынос маппингов в YAML

## Проблема

В [`FieldMapperV3`](gimbal_analyze/data/synchronization/field_mapper_v3.py:19) смешаны три слоя:

1. **raw→standard маппинг** — привязка имён из `messages.xml` к стандартным полям анализа
2. **identity-список** — поля, которые уже стандартные и не требуют маппинга
3. **calculated fields** — производные поля, вычисляемые при маппинге
4. **display metadata** — описания, единицы, категории для GUI
5. **level categorization** — привязка полей к уровням L1–L6

Это приводит к:
- путанице семантики (например, `pid_output_yaw` вместо `yaw_control_angle`),
- дублированию алиасов в разных местах кода,
- сложной поддержке при изменении `messages.xml`,
- ошибкам в GUI и метриках из-за неверных `source_fields`.

## Цель

Вынести все статические маппинги из [`FieldMapperV3`](gimbal_analyze/data/synchronization/field_mapper_v3.py:19) в YAML-конфиг, разделив слои по секциям.

## Структура YAML-конфига

Предлагаемый файл: `config/field_mapper_klinlog.yaml`

```yaml
version: "3.0"
metadata:
  description: "Маппинг полей KlinLog на стандартные имена анализа"
  source: "parser_klin/messages.xml"
  created: "2026-04-21"

# 1. Raw→Standard маппинг: привязка имён из messages.xml к стандартным полям
raw_to_standard:
  # REALTIME_DATA_4 (message id=1)
  IMU_ANGLE_ROLL: imu_angle_roll
  IMU_ANGLE_PITCH: imu_angle_pitch
  IMU_ANGLE_YAW: imu_angle_yaw
  FRAME_IMU_ANGLE_ROLL: frame_roll
  FRAME_IMU_ANGLE_PITCH: frame_pitch
  FRAME_IMU_ANGLE_YAW: frame_yaw
  ACTUAL_ANGLE_ROLL: actual_roll
  ACTUAL_ANGLE_PITCH: actual_pitch
  ACTUAL_ANGLE_YAW: actual_yaw
  TARGET_ANGLE_ROLL: target_angle_roll
  TARGET_ANGLE_PITCH: target_angle_pitch
  TARGET_ANGLE_YAW: target_angle_yaw
  RC_ROLL: rc_roll
  RC_PITCH: rc_pitch
  RC_YAW: rc_yaw
  RC_CMD: rc_cmd
  MOTOR_POWER_ROLL: motor_power_roll
  MOTOR_POWER_PITCH: motor_power_pitch
  MOTOR_POWER_YAW: motor_power_yaw
  MOTOR_OUT_ROLL: motor_out_roll
  MOTOR_OUT_PITCH: motor_out_pitch
  MOTOR_OUT_YAW: motor_out_yaw
  BALANCE_ERROR_ROLL: balance_error_roll
  BALANCE_ERROR_PITCH: balance_error_pitch
  BALANCE_ERROR_YAW: balance_error_yaw
  FRAME_CAM_ANGLE_ROLL: frame_cam_angle_roll
  FRAME_CAM_ANGLE_PITCH: frame_cam_angle_pitch
  FRAME_CAM_ANGLE_YAW: frame_cam_angle_yaw
  ACC_DATA_ROLL: acc_roll
  ACC_DATA_PITCH: acc_pitch
  ACC_DATA_YAW: acc_yaw
  GYRO_DATA_ROLL: gyro_roll
  GYRO_DATA_PITCH: gyro_pitch
  GYRO_DATA_YAW: gyro_yaw
  MAG_DATA_ROLL: mag_x
  MAG_DATA_PITCH: mag_y
  MAG_DATA_YAW: mag_z
  IMU_TEMPERATURE: imu_temp
  FRAME_TEMPERATURE: frame_temperature
  BAT_LEVEL: battery_level
  CYCLE_TIME: cycle_time

  # TRACKER_OFFSET_ANGLES (message id=2)
  tracker_offset_x: tracker_offset_x_deg
  tracker_offset_y: tracker_offset_y_deg

  # GIMBAL_CONTROL (message id=4)
  yaw_control_angle: yaw_control_angle
  pitch_control_angle: pitch_control_angle
  yaw_control_speed: yaw_control_speed
  pitch_control_speed: pitch_control_speed

  # KLIN_FORSING_SUM (message id=5)
  stretcher_output: forcing_feedforward
  integral_output: forcing_integral
  integral_k: forcing_ki
  sum_output: forcing_sum

  # KLIN_FORSING_PROP (message id=6)
  prop_k: forcing_kp
  prop_output: forcing_proportional

  # KLIN_FORSING_DIFF (message id=7)
  diff_k: forcing_kd
  diff_output: forcing_derivative

  # KLIN_ROLL_OUTPUT (message id=8)
  roll_pid_angle: pid_roll_angle
  roll_output_angle: roll_control_angle

  # KLIN_PITCH_OUTPUT (message id=9)
  target_angle: target_angle_pitch
  pitch_output_angle: pitch_control_angle

  # KLIN_YAW_OUTPUT (message id=10)
  yaw_output_angle: yaw_control_angle

  # KLIN_PWM_OUTPUT (message id=11)
  roll_pwm: pwm_roll
  pitch_pwm: pwm_pitch
  gas_pwm: pwm_throttle
  yaw_pwm: pwm_yaw

  # UAV_ATTITUDE (message id=12)
  uav_roll: uav_roll
  uav_pitch: uav_pitch
  uav_yaw: uav_yaw
  uav_roll_speed: uav_roll_speed
  uav_pitch_speed: uav_pitch_speed
  uav_yaw_speed: uav_yaw_speed

  # UAV_VFR (message id=13)
  uav_airspeed: uav_airspeed
  uav_alt: uav_alt

  # KLIN_DISTANCE (message id=14)
  ground_distance_target: distance_filtered

  # KLIN_DELTA_ANGLES (message id=15)
  target_angle_yaw: error_yaw_raw
  target_angle_pitch: error_pitch_raw

  # KLIN_ATTACK_STATE (message id=16)
  attack_state: attack_state

  # TRACKER_STATE (message id=17)
  tracker_state: tracking_status

  # SAU_* legacy aliases (backward compatibility)
  SAU_IMU_ANGLE_ROLL: actual_roll
  SAU_IMU_ANGLE_PITCH: actual_pitch
  SAU_IMU_ANGLE_YAW: actual_yaw
  SAU_TARGET_ANGLE_YAW: target_angle_yaw
  SAU_TARGET_ANGLE_PITCH: target_angle_pitch
  SAU_TARGET_ANGLE_ROLL: target_angle_roll
  SAU_GYRO_DATA_YAW: yawspeed
  SAU_GYRO_DATA_PITCH: pitchspeed
  SAU_GYRO_DATA_ROLL: rollspeed
  SAU_GROUND_DISTANCE_TARGET: distance_filtered
  SAU_YAW_OUTPUT_ANGLE: yaw_control_angle
  SAU_PITCH_OUTPUT_ANGLE: pitch_control_angle
  SAU_ROLL_OUTPUT_ANGLE: roll_control_angle
  SAU_SUM_OUTPUT: forcing_sum
  SAU_PROP_OUTPUT: forcing_proportional
  SAU_DIFF_OUTPUT: forcing_derivative
  SAU_PROP_K: forcing_kp
  SAU_INTEGRAL_K: forcing_ki
  SAU_DIFF_K: forcing_kd
  SAU_ATTACK_STATE: attack_state
  SAU_TRACKER_OFFSET_X: tracker_offset_x_deg
  SAU_TRACKER_OFFSET_Y: tracker_offset_y_deg
  SAU_TRACKER_STATE: tracking_status

# 2. Identity-список: поля, которые уже стандартные и не требуют маппинга
identity_fields:
  - epsilon_raw_yaw
  - epsilon_raw_pitch
  - tracker_offset_x_deg
  - tracker_offset_y_deg
  - pwm_roll
  - pwm_pitch
  - pwm_yaw
  - pwm_throttle
  - actual_roll
  - actual_pitch
  - actual_yaw
  - frame_roll
  - frame_pitch
  - frame_yaw
  - target_roll
  - target_pitch
  - target_yaw
  - error_yaw_raw
  - error_pitch_raw
  - tracking_error_yaw
  - tracking_error_pitch
  - tracking_error_roll
  - yawspeed
  - pitchspeed
  - rollspeed
  - distance_filtered
  - pid_roll_angle
  - yaw_control_angle
  - pitch_control_angle
  - roll_control_angle
  - yaw_control_speed
  - pitch_control_speed
  - roll_control_speed
  - forcing_feedforward
  - forcing_integral
  - forcing_sum
  - forcing_proportional
  - forcing_derivative
  - forcing_ki
  - forcing_kp
  - forcing_kd
  - forcing_total
  - forcing_ratio_yaw
  - forcing_ratio_pitch
  - attack_state
  - tracking_status
  - acc_x
  - acc_y
  - acc_z
  - gyro_x
  - gyro_y
  - gyro_z
  - mag_x
  - mag_y
  - mag_z
  - imu_temp
  - uav_roll
  - uav_pitch
  - uav_yaw
  - uav_roll_speed
  - uav_pitch_speed
  - uav_yaw_speed
  - uav_airspeed
  - uav_altitude
  - cycle_time
  - battery_level
  - frame_temperature
  - target_x
  - target_y
  - target_detected
  - pid_proportional
  - pid_integral
  - epsilon_dot_yaw
  - epsilon_dot_pitch
  - error_yaw_filtered
  - error_pitch_filtered
  - imu_roll
  - imu_pitch
  - imu_yaw
  - pos_roll
  - pos_pitch
  - pos_yaw
  - vel_roll
  - vel_pitch
  - vel_yaw
  - acc_roll
  - acc_pitch
  - acc_yaw
  - motor_power
  - motor_current
  - motor_voltage
  - motor_temp
  - pid_roll_p
  - pid_roll_i
  - pid_roll_d

# 3. Calculated fields: производные поля, вычисляемые при маппинге
calculated_fields:
  error_yaw_raw:
    description: "Сырая ошибка наведения по рысканью"
    source: "KLIN_DELTA_ANGLES.target_angle_yaw или tracker_offset_x * fov_h / 2"
    fallback: "tracker_offset_x"

  error_pitch_raw:
    description: "Сырая ошибка наведения по тангажу"
    source: "KLIN_DELTA_ANGLES.target_angle_pitch или tracker_offset_y * fov_v / 2"
    fallback: "tracker_offset_y"

  forcing_total:
    description: "Суммарный форсинг"
    formula: "forcing_sum + forcing_proportional + forcing_derivative"

  forcing_ratio_yaw:
    description: "Отношение форсинга к управляющему углу по рысканью"
    formula: "forcing_total / yaw_control_angle (при yaw_control_angle != 0)"

  forcing_ratio_pitch:
    description: "Отношение форсинга к управляющему углу по тангажу"
    formula: "forcing_total / pitch_control_angle (при pitch_control_angle != 0)"

  tracking_error_yaw:
    description: "Ошибка трекинга по рысканью"
    formula: "target_yaw - actual_yaw"

  tracking_error_pitch:
    description: "Ошибка трекинга по тангажу"
    formula: "target_pitch - actual_pitch"

  tracking_error_roll:
    description: "Ошибка трекинга по крену"
    formula: "target_roll - actual_roll"

# 4. Display metadata: описания, единицы, категории для GUI
display_metadata:
  imu_angle_roll:
    display_name: "Угол крена IMU"
    description: "Угол крена подвеса"
    unit: "градусы"
    range: [-180, 180]
    category: "Углы"

  imu_angle_pitch:
    display_name: "Угол тангажа IMU"
    description: "Угол тангажа подвеса"
    unit: "градусы"
    range: [-90, 90]
    category: "Углы"

  imu_angle_yaw:
    display_name: "Угол рысканья IMU"
    description: "Угол рысканья подвеса"
    unit: "градусы"
    range: [-180, 180]
    category: "Углы"

  target_angle_yaw:
    display_name: "Ошибка по рысканью"
    description: "Целевая ошибка наведения по рысканью"
    unit: "градусы"
    range: [-180, 180]
    category: "Целевые"

  target_angle_pitch:
    display_name: "Ошибка по тангажу"
    description: "Целевая ошибка наведения по тангажу"
    unit: "градусы"
    range: [-90, 90]
    category: "Целевые"

  yaw_control_angle:
    display_name: "Управляющий угол рысканья"
    description: "Управляющий угол подвеса по рысканью"
    unit: "градусы"
    range: [-180, 180]
    category: "Управление"

  pitch_control_angle:
    display_name: "Управляющий угол тангажа"
    description: "Управляющий угол подвеса по тангажу"
    unit: "градусы"
    range: [-90, 90]
    category: "Управление"

  attack_state:
    display_name: "Режим атаки"
    description: "Latch-like сигнал: 1=атака, 0=сопровождение"
    unit: "бинарный"
    range: [0, 1]
    category: "Состояния"

  tracker_state:
    display_name: "Состояние трекера"
    description: "Дискретный флаг состояния трекера"
    unit: "бинарный"
    range: [0, 1]
    category: "Состояния"

  pwm_yaw:
    display_name: "PWM рысканья"
    description: "Управляющий PWM по рысканью"
    unit: "мкс"
    range: [1000, 2000]
    category: "Управление"

  pwm_pitch:
    display_name: "PWM тангажа"
    description: "Управляющий PWM по тангажу"
    unit: "мкс"
    range: [1000, 2000]
    category: "Управление"

  pwm_roll:
    display_name: "PWM крена"
    description: "Управляющий PWM по крену"
    unit: "мкс"
    range: [1000, 2000]
    category: "Управление"

  gas_pwm:
    display_name: "PWM газа"
    description: "PWM двигателя БПЛА"
    unit: "мкс"
    range: [1000, 2000]
    category: "Управление"

# 5. Level categorization: привязка полей к уровням L1–L6
level_fields:
  l1_tracking:
    - tracker_offset_x_deg
    - tracker_offset_y_deg
    - tracking_status
    - imu_angle_roll
    - imu_angle_pitch
    - imu_angle_yaw
    - actual_roll
    - actual_pitch
    - actual_yaw
    - target_angle_roll
    - target_angle_pitch
    - target_angle_yaw
    - error_yaw_raw
    - error_pitch_raw

  l2_filtering:
    - error_yaw_filtered
    - error_pitch_filtered
    - distance_filtered
    - yawspeed
    - pitchspeed
    - rollspeed

  l3_pid:
    - pid_roll_angle
    - yaw_control_angle
    - pitch_control_angle
    - roll_control_angle
    - yaw_control_speed
    - pitch_control_speed

  l4_forcing:
    - forcing_feedforward
    - forcing_integral
    - forcing_sum
    - forcing_proportional
    - forcing_derivative
    - forcing_ki
    - forcing_kp
    - forcing_kd
    - forcing_total
    - forcing_ratio_yaw
    - forcing_ratio_pitch
    - pwm_roll
    - pwm_pitch
    - pwm_yaw
    - pwm_throttle

  l5_adaptation:
    - attack_state
    - tracking_status
    - uav_airspeed
    - uav_alt

  l6_diagnostic:
    - uav_roll
    - uav_pitch
    - uav_yaw
    - uav_roll_speed
    - uav_pitch_speed
    - uav_yaw_speed

  sensors:
    - acc_roll
    - acc_pitch
    - acc_yaw
    - gyro_roll
    - gyro_pitch
    - gyro_yaw
    - mag_x
    - mag_y
    - mag_z
    - imu_temp

  system:
    - cycle_time
    - battery_level
    - frame_temperature
    - error_code
    - i2c_error_count
    - serial_err_cnt
    - system_error
```

## Этапы рефакторинга

### Этап 1: Создание YAML-конфига
- [ ] Создать `config/field_mapper_klinlog.yaml` с полной структурой выше
- [ ] Верифицировать все raw→standard маппинги по `messages.xml`
- [ ] Убедиться, что нет подмены семантики (например, `yaw_output_angle` → `yaw_control_angle`, а не `pid_output_yaw`)

### Этап 2: Обновление FieldMapperV3
- [ ] Добавить загрузку YAML-конфига в `__init__`
- [ ] Заменить хардкод `self.klin_log_mapping` на загрузку из `raw_to_standard`
- [ ] Заменить `standard_fields_identity` на загрузку из `identity_fields`
- [ ] Заменить `_build_klin_log_calculated_fields` на загрузку из `calculated_fields`
- [ ] Заменить `_build_field_catalog` на загрузку из `display_metadata`
- [ ] Заменить категоризацию по уровням на загрузку из `level_fields`

### Этап 3: Обновление зависимых компонентов
- [ ] Обновить `VisualizationTab` для загрузки `display_metadata` из конфига
- [ ] Обновить `analysis_tab_helpers.py` для загрузки метаданных из конфига
- [ ] Обновить `config_editor.py` для поддержки нового конфига

### Этап 4: Тестирование
- [ ] Написать тест на загрузку конфига
- [ ] Написать тест на корректность raw→standard маппинга
- [ ] Проверить, что `yaw_control_angle` остаётся `yaw_control_angle`, а не подменяется на `pid_output_yaw`
- [ ] Проверить, что `target_angle_yaw` из `KLIN_DELTA_ANGLES` не конфликтует с `TARGET_ANGLE_YAW` из `REALTIME_DATA_4`
- [ ] Проверить, что `source_fields` в метриках совпадают с реальными полями в DataFrame

### Этап 5: Документация
- [ ] Обновить документацию по маппингу
- [ ] Добавить описание семантики каждого поля
- [ ] Зафиксировать, какие поля приходят из каких сообщений `messages.xml`

## Ключевые семантические различия

| Raw message field | Standard field | Семантика | Уровень |
|---|---|---|---|
| `TARGET_ANGLE_YAW` (REALTIME_DATA_4) | `target_angle_yaw` | Целевой угол подвеса | L1 |
| `target_angle_yaw` (KLIN_DELTA_ANGLES) | `error_yaw_raw` | Ошибка наведения (дельта) | L1 |
| `yaw_control_angle` (GIMBAL_CONTROL) | `yaw_control_angle` | Управляющий угол | L3/L4 |
| `yaw_output_angle` (KLIN_YAW_OUTPUT) | `yaw_control_angle` | Выходной угол (alias управляющего) | L3/L4 |
| `pid_output_yaw` | **НЕ СУЩЕСТВУЕТ** | Внутренний alias, не должен использоваться | — |

## Риски

1. **Обратная совместимость**: старый код может зависеть от `pid_output_yaw` и других внутренних alias-ов
2. **Миграция GUI**: `VisualizationTab` и `analysis_tab` могут использовать старые имена
3. **Метрики**: `config/metric_config_klinlog.yaml` может ссылаться на неверные `source_fields`

## Митигация

- Добавить deprecated-aliases в конфиг для плавной миграции
- Написать миграционные тесты
- Проверить все `source_fields` в метриках на соответствие реальным полям
