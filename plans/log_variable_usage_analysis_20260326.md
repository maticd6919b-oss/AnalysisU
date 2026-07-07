# Анализ использования переменных лога в анализаторах уровней L1-L6
**Дата:** 2026-03-26  
**Основано на:** messages.xml и коде анализаторов уровней L1-L6

## Содержание
1. [Методология анализа](#методология-анализа)
2. [Структура лога (messages.xml)](#структура-лога-messagesxml)
3. [Использование переменных по уровням](#использование-переменных-по-уровням)
4. [Неиспользуемые переменные](#неиспользуемые-переменные)
5. [Дополнительные метрики на основе доступных переменных](#дополнительные-метрики-на-основе-доступных-переменных)
6. [Рекомендации для reduced версии](#рекомендации-для-reduced-версии)

## Методология анализа

Анализ проводился по следующим этапам:
1. **Изучение структуры лога:** Анализ файла `messages.xml` для определения всех доступных переменных
2. **Анализ кода анализаторов:** Изучение файлов `level1.py` - `level6.py` для определения фактически используемых полей
3. **Сопоставление:** Сравнение доступных переменных в логе с фактически используемыми в анализаторах
4. **Выявление неиспользуемых переменных:** Определение переменных, которые логируются, но не используются в анализах
5. **Предложение дополнительных метрик:** На основе неиспользуемых переменных и требований методики

## Структура лога (messages.xml)

### Основные сообщения и их поля:

#### 1. REALTIME_DATA_4 (id=1) - 71 поле
**Используемые в анализаторах:**
- `IMU_ANGLE_ROLL`, `IMU_ANGLE_PITCH`, `IMU_ANGLE_YAW` - углы IMU (L1, L3, L4)
- `GYRO_DATA_ROLL`, `GYRO_DATA_PITCH`, `GYRO_DATA_YAW` - данные гироскопа (L1, L3)
- `ACC_DATA_ROLL`, `ACC_DATA_PITCH`, `ACC_DATA_YAW` - данные акселерометра (не используются)
- `TARGET_ANGLE_ROLL`, `TARGET_ANGLE_PITCH`, `TARGET_ANGLE_YAW` - целевые углы (L1, L4, L6)
- `MOTOR_POWER_ROLL`, `MOTOR_POWER_PITCH`, `MOTOR_POWER_YAW` - мощность моторов (L3)
- `MOTOR_OUT_ROLL`, `MOTOR_OUT_PITCH`, `MOTOR_OUT_YAW` - выходы моторов (не используются)
- `BALANCE_ERROR_ROLL`, `BALANCE_ERROR_PITCH`, `BALANCE_ERROR_YAW` - ошибки баланса (не используются)
- `ACTUAL_ANGLE_ROLL`, `ACTUAL_ANGLE_PITCH`, `ACTUAL_ANGLE_YAW` - фактические углы (L1, L4)

**Неиспользуемые поля (44 из 71):**
- `SERIAL_ERR_CNT`, `SYSTEM_ERROR`, `SYSTEM_SUB_ERROR`, `RESERVED`
- `RC_ROLL`, `RC_PITCH`, `RC_YAW`, `RC_CMD`
- `EXT_FC_ROLL`, `EXT_FC_PITCH`
- `FRAME_IMU_ANGLE_ROLL`, `FRAME_IMU_ANGLE_PITCH`, `FRAME_IMU_ANGLE_YAW`
- `CYCLE_TIME`, `I2C_ERROR_COUNT`, `ERROR_CODE`, `BAT_LEVEL`
- `RT_DATA_FLAGS`, `CUR_IMU`, `CUR_PROFILE`
- `FRAME_CAM_ANGLE_ROLL`, `FRAME_CAM_ANGLE_PITCH`, `FRAME_CAM_ANGLE_YAW`
- `RESERVED2`, `CURRENT`, `MAG_DATA_ROLL`, `MAG_DATA_PITCH`, `MAG_DATA_YAW`
- `IMU_TEMPERATURE`, `FRAME_TEMPERATURE`, `IMU_G_ERR`, `IMU_H_ERR`
- `CALIB_MODE`, `CAN_IMU_EXT_SENS_ERR`, `RESERVED3`

#### 2. TRACKER_OFFSET_ANGLES (id=2) - 2 поля
- `tracker_offset_x`, `tracker_offset_y` - смещения трекера (L3, L4, L6)
- **Используются полностью**

#### 3. CLICK (id=3) - 2 поля
- `click_pitch_angle`, `click_yaw_angle` - углы клика (не используются)
- **Не используются**

#### 4. GIMBAL_CONTROL (id=4) - 4 поля
- `yaw_control_angle`, `pitch_control_angle` - углы управления (не используются)
- `yaw_control_speed`, `pitch_control_speed` - скорости управления (не используются)
- **Не используются**

#### 5. KLIN_FORSING_SUM (id=5) - 4 поля
- `stretcher_output` - выход стрейчера (L3, L4)
- `integral_output` - интегральная составляющая (L3, L4)
- `integral_k` - коэффициент интегральной составляющей (не используется)
- `sum_output` - суммарный выход (L3, L4)
- **Частично используются (3 из 4)**

#### 6. KLIN_FORSING_PROP (id=6) - 2 поля
- `prop_k` - пропорциональный коэффициент (не используется)
- `prop_output` - пропорциональная составляющая (L3, L4)
- **Частично используются (1 из 2)**

#### 7. KLIN_FORSING_DIFF (id=7) - 2 поля
- `diff_k` - дифференциальный коэффициент (не используется)
- `diff_output` - дифференциальная составляющая (L3, L4)
- **Частично используются (1 из 2)**

#### 8. KLIN_ROLL_OUTPUT (id=8) - 2 поля
- `roll_pid_angle` - угол PID по крену (не используется)
- `roll_output_angle` - выходной угол по крену (не используется)
- **Не используются**

#### 9. KLIN_PITCH_OUTPUT (id=9) - 2 поля
- `target_angle` - целевой угол (не используется, дублирует другие поля)
- `pitch_output_angle` - выходной угол по тангажу (не используется)
- **Не используются**

#### 10. KLIN_YAW_OUTPUT (id=10) - 1 поле
- `yaw_output_angle` - выходной угол по рысканью (не используется)
- **Не используется**

#### 11. KLIN_PWM_OUTPUT (id=11) - 4 поля
- `roll_pwm`, `pitch_pwm`, `gas_pwm`, `yaw_pwm` - PWM сигналы (L1, L2, L3)
- **Используются полностью**

#### 12. UAV_ATTITUDE (id=12) - 6 поля
- `uav_roll`, `uav_pitch`, `uav_yaw` - углы БПЛА (L4, L5, L6)
- `uav_roll_speed`, `uav_pitch_speed`, `uav_yaw_speed` - скорости БПЛА (не используются)
- **Частично используются (3 из 6)**

#### 13. UAV_VFR (id=13) - 2 поля
- `uav_airspeed` - скорость БПЛА (L4, L5, L6)
- `uav_alt` - высота БПЛА (L4, L5, L6)
- **Используются полностью**

#### 14. KLIN_DISTANCE (id=14) - 1 поле
- `ground_distance_target` - расстояние до цели (не используется)
- **Не используется**

#### 15. KLIN_DELTA_ANGLES (id=15) - 2 поля
- `target_angle_yaw` - целевой угол рысканья (L1, L4, L5, L6)
- `target_angle_pitch` - целевой угол тангажа (L1, L4, L5, L6)
- **Используются полностью**

#### 16. KLIN_ATTACK_STATE (id=16) - 1 поле
- `attack_state` - состояние атаки (не используется)
- **Не используется**

#### 17. TRACKER_STATE (id=17) - 1 поле
- `tracker_state` - состояние трекера (L3, L4, L6)
- **Используется полностью**

## Использование переменных по уровням

### Уровень L1 (Базовые измерения трекера)
**Используемые поля:**
- `target_angle_yaw`, `target_angle_pitch` (из KLIN_DELTA_ANGLES)
- `IMU_ANGLE_ROLL`, `IMU_ANGLE_PITCH`, `IMU_ANGLE_YAW` (из REALTIME_DATA_4)
- `GYRO_DATA_ROLL`, `GYRO_DATA_PITCH`, `GYRO_DATA_YAW` (из REALTIME_DATA_4)
- `roll_pwm`, `pitch_pwm`, `yaw_pwm` (из KLIN_PWM_OUTPUT)

**Недостающие поля (из требований):**
- `u_p`, `u_i`, `u_d` - компоненты PID (не логируются)
- `Kp`, `Ki`, `Kd` - коэффициенты PID (не логируются)

### Уровень L2 (Фильтрация и предобработка)
**Используемые поля (неправильно - анализ PWM вместо фильтрации):**
- `roll_pwm`, `pitch_pwm`, `yaw_pwm`, `gas_pwm` (из KLIN_PWM_OUTPUT)
- `target_angle_yaw`, `target_angle_pitch` (из KLIN_DELTA_ANGLES)

**Требуемые поля (для анализа фильтрации):**
- `target_angle_yaw_filtered`, `target_angle_pitch_filtered` (не логируются)
- SNR метрики (должны вычисляться)

### Уровень L3 (Граничные режимы)
**Используемые поля:**
- `tracker_offset_x`, `tracker_offset_y` (из TRACKER_OFFSET_ANGLES)
- `tracker_state` (из TRACKER_STATE)
- `motor_power_roll`, `motor_power_pitch`, `motor_power_yaw` (из REALTIME_DATA_4)
- `roll_pwm`, `pitch_pwm`, `yaw_pwm` (из KLIN_PWM_OUTPUT)
- `stretcher_output`, `integral_output`, `sum_output`, `prop_output`, `diff_output` (из форсинга)
- `target_angle_yaw`, `target_angle_pitch` (из KLIN_DELTA_ANGLES)

**Проблема:** L3 реализован как анализ граничных режимов, а не PID-регулятора

### Уровень L4 (Терминальное наведение)
**Используемые поля:**
- `target_angle_yaw`, `target_angle_pitch` (из KLIN_DELTA_ANGLES)
- `tracker_offset_x`, `tracker_offset_y` (из TRACKER_OFFSET_ANGLES)
- `tracker_state` (из TRACKER_STATE)
- `stretcher_output`, `integral_output`, `sum_output`, `prop_output`, `diff_output` (из форсинга)
- `uav_roll`, `uav_pitch`, `uav_yaw` (из UAV_ATTITUDE)
- `uav_airspeed`, `uav_alt` (из UAV_VFR)

**Хорошее использование доступных переменных**

### Уровень L5 (Баллистическая коррекция)
**Используемые поля:**
- `target_angle_yaw`, `target_angle_pitch` (из KLIN_DELTA_ANGLES)
- `uav_roll`, `uav_pitch`, `uav_yaw` (из UAV_ATTITUDE)
- `uav_airspeed`, `uav_alt` (из UAV_VFR)

**Проблема:** L5 реализован как баллистическая коррекция, а не адаптивный контроллер. Отсутствуют поля адаптивных коэффициентов.

### Уровень L6 (Боевая готовность)
**Используемые поля:**
- `target_angle_yaw` (из KLIN_DELTA_ANGLES)
- `tracker_offset_x`, `tracker_offset_y` (из TRACKER_OFFSET_ANGLES)
- `tracker_state` (из TRACKER_STATE)
- `uav_roll`, `uav_pitch`, `uav_yaw` (из UAV_ATTITUDE)
- `uav_airspeed`, `uav_alt` (из UAV_VFR)

**Хорошее использование доступных переменных**

## Неиспользуемые переменные

### Критически важные (логируются, но не используются):

#### 1. Компоненты форсинга (коэффициенты):
- `integral_k` (KLIN_FORSING_SUM) - коэффициент интегральной составляющей
- `prop_k` (KLIN_FORSING_PROP) - пропорциональный коэффициент
- `diff_k` (KLIN_FORSING_DIFF) - дифференциальный коэффициент

**Возможное использование:** Анализ адаптивности контроллера (L5), оценка стабильности коэффициентов

#### 2. Углы управления:
- `yaw_control_angle`, `pitch_control_angle` (GIMBAL_CONTROL)
- `yaw_control_speed`, `pitch_control_speed` (GIMBAL_CONTROL)

**Возможное использование:** Анализ команд управления, сравнение с фактическими углами

#### 3. Выходные углы PID:
- `roll_pid_angle` (KLIN_ROLL_OUTPUT)
- `roll_output_angle` (KLIN_ROLL_OUTPUT)
- `pitch_output_angle` (KLIN_PITCH_OUTPUT)
- `yaw_output_angle` (KLIN_YAW_OUTPUT)

**Возможное использование:** Анализ работы PID-регулятора (L3), сравнение с целевыми углами

#### 4. Данные акселерометра:
- `ACC_DATA_ROLL`, `ACC_DATA_PITCH`, `ACC_DATA_YAW` (REALTIME_DATA_4)

**Возможное использование:** Анализ вибраций, оценка качества измерений IMU

#### 5. Магнитометр:
- `MAG_DATA_ROLL`, `MAG_DATA_PITCH`, `MAG_DATA_YAW` (REALTIME_DATA_4)

**Возможное использование:** Анализ магнитных помех, калибровка

#### 6. Температура:
- `IMU_TEMPERATURE`, `FRAME_TEMPERATURE` (REALTIME_DATA_4)

**Возможное использование:** Анализ тепловых эффектов, компенсация дрейфа

#### 7. Ошибки системы:
- `SERIAL_ERR_CNT`, `SYSTEM_ERROR`, `SYSTEM_SUB_ERROR` (REALTIME_DATA_4)
- `I2C_ERROR_COUNT`, `ERROR_CODE` (REALTIME_DATA_4)
- `IMU_G_ERR`, `IMU_H_ERR` (REALTIME_DATA_4)

**Возможное использование:** Диагностика аппаратных проблем, оценка надежности системы

#### 8. Состояние атаки:
- `attack_state` (KLIN_ATTACK_STATE)

**Возможное использование:** Анализ фаз атаки, синхронизация с другими системами

#### 9. Расстояние до цели:
- `ground_distance_target` (KLIN_DISTANCE)

**Возможное использование:** Баллистические расчеты, оценка дальности

### Статистика использования:
- **Всего полей в логе:** ~100 полей (из messages.xml)
- **Используется в анализаторах:** ~35 полей (35%)
- **Не используется:** ~65 полей (65%)
- **Критически неиспользуемых:** ~20 полей (20%)

## Дополнительные метрики на основе доступных переменных

### 1. На основе неиспользуемых компонентов форсинга:

#### Метрика: "Стабильность коэффициентов форсинга"
- **Используемые поля:** `integral_k`, `prop_k`, `diff_k`
- **Расчет:** Стандартное отклонение коэффициентов во времени
- **Интерпретация:** Низкое отклонение = стабильные настройки, высокое = адаптация или нестабильность
- **Уровень:** L3 или L5

#### Метрика: "Баланс компонентов форсинга"
- **Используемые поля:** `stretcher_output`, `integral_output`, `prop_output`, `diff_output`
- **Расчет:** Отношение максимальной компоненты к сумме всех компон