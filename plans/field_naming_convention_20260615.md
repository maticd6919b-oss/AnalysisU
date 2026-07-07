# Конвенция именования полей — по источнику данных

Дата: 2026-06-15

## Принцип

**Правило:** префикс источника (`sbgc_`, `frc_`, `uav_`, etc.) добавляется к имени поля **только при наличии конфликта имён** с другим источником. Поле из единственного источника с уникальным именем — НЕ переименовывается.

Это правило зафиксировано в `AGENTS.md`.

## Таблица префиксов

| messages.xml | Префикс | Назначение |
|---|---|---|
| REALTIME_DATA_4 (id=1) | `sbgc_` | Simple BGC — сырые данные подвеса |
| TRACKER_OFFSET_ANGLES (id=2) | `trk_` | Трекер ОЭС |
| GIMBAL_CONTROL (id=4) | `gctl_` | Управление гиростабилизатора |
| KLIN_FORSING_SUM/PROP/DIFF (id=5-7) | `frc_` | Форсинг |
| KLIN_ROLL/PITCH/YAW_OUTPUT (id=8-10) | `pid_` | Выходы ПИД |
| KLIN_PWM_OUTPUT (id=11) | `pwm_` | PWM команды (уже с префиксом) |
| UAV_ATTITUDE (id=12) | `uav_` | Ориентация БПЛА (уже с префиксом) |
| UAV_VFR (id=13) | `uav_` | Скорость/высота БПЛА (уже) |
| KLIN_DELTA_ANGLES (id=15) | `sau_` | Отфильтрованные углы САУ |
| KLIN_ATTACK_STATE (id=16) | `att_` | Состояние атаки |
| TRACKER_STATE (id=17) | `trs_` | Статус трекера |

## Поля, которые МЕНЯЮТСЯ

### REALTIME_DATA_4 → `sbgc_`

| Старое имя | Новое имя | Причина |
|---|---|---|
| `imu_angle_roll/pitch/yaw` | ✅ оставить `imu_angle_*` | Уже уникально |
| `target_angle_roll/pitch/yaw` | `sbgc_target_roll/pitch/yaw` | Конфликт с KLIN_DELTA_ANGLES |
| `actual_roll/pitch/yaw` | `sbgc_actual_roll/pitch/yaw` | Неочевидный источник |
| `gyro_roll/pitch/yaw` | ✅ оставить `gyro_*` | Уже уникально |
| `acc_roll/pitch/yaw` | ✅ оставить `acc_*` | Уже уникально |

### KLIN_DELTA_ANGLES → `sau_`

| Старое имя | Новое имя | Причина |
|---|---|---|
| `target_angle_yaw` | `sau_target_yaw` | Разделение с SBGC |
| `target_angle_pitch` | `sau_target_pitch` | Разделение с SBGC |

### TRACKER_OFFSET_ANGLES → `trk_`

| Старое имя | Новое имя | Причина |
|---|---|---|
| `tracker_offset_x` | ✅ оставить | Уже уникально |
| `tracker_offset_y` | ✅ оставить | Уже уникально |
| `fov_h`, `fov_v` | ✅ оставить | Уже уникально |

### KLIN_ATTACK_STATE → `att_`

| Старое имя | Новое имя | Причина |
|---|---|---|
| `attack_state` | `att_state` | Уточнение источника |

### TRACKER_STATE → `trs_`

| Старое имя | Новое имя | Причина |
|---|---|---|
| `tracker_state` | `trs_state` | Уточнение источника |
| `tracking_status` | `trs_status` | Уточнение |

### KLIN_PWM_OUTPUT → `pwm_`

| Старое имя | Новое имя | Причина |
|---|---|---|
| `roll_pwm` | ✅ оставить | Уже с префиксом |
| `pitch_pwm` | ✅ оставить | Уже с префиксом |

### KLIN_FORSING_* → `frc_`

| Старое имя | Новое имя | Причина |
|---|---|---|
| `sum_output` | `frc_sum` | Неочевидный источник |
| `prop_output` | `frc_prop` | Неочевидный источник |
| `diff_output` | `frc_diff` | Неочевидный источник |
| `stretcher_output` | `frc_stretcher` | Неочевидный источник |
| `integral_output` | `frc_integral` | Неочевидный источник |

## План внедрения

### Этап 1: FieldMapperV3 — обновить маппинги (10 полей)
Изменить выходные имена полей в `field_mapper_v3.py`.

### Этап 2: KlinLogAdapter V3R — обновить имена (5 полей)
Адаптер создаёт `actual_*`, `target_*` — переименовать.

### Этап 3: YAML metric_config — обновить field references (30+ выражений)
Заменить старые имена на новые во всех `calculation`, `required_fields`, `source_fields`.

### Этап 4: Анализаторы L1-L6 — обновить прямые обращения (20+ обращений)
Заменить `data['old_name']` на `data['new_name']`.

### Этап 5: Тесты — обновить и прогнать

### Этап 6: Документация — обновить `accurate_variable_mapping_v4.md`
