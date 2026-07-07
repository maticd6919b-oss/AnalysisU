# Отчёт о маппинге полей KlinLog и метриках анализа

## 1. Маппинг полей KlinLog

Таблица соответствия сырых полей стандартизированным именам, типам масштабирования и уровням анализа.

| Сырое поле             | Стандартизированное поле   | Тип масштабирования   |   Коэффициент | Message ID   | Уровни   |
|:-----------------------|:---------------------------|:----------------------|--------------:|:-------------|:---------|
| IMU_ANGLE_ROLL         | imu_angle_roll             | angle_simplebgc       |    0.0219727  |              |          |
| IMU_ANGLE_PITCH        | imu_angle_pitch            | angle_simplebgc       |    0.0219727  |              |          |
| IMU_ANGLE_YAW          | imu_angle_yaw              | angle_simplebgc       |    0.0219727  |              |          |
| TARGET_ANGLE_ROLL      | target_angle_roll          | angle_simplebgc       |    0.0219727  |              |          |
| TARGET_ANGLE_PITCH     | target_angle_pitch         | angle_simplebgc       |    0.0219727  |              |          |
| TARGET_ANGLE_YAW       | target_angle_yaw           | angle_simplebgc       |    0.0219727  |              |          |
| GYRO_DATA_ROLL         | gyro_roll                  | gyro_simplebgc        |    0.061037   |              |          |
| GYRO_DATA_PITCH        | gyro_pitch                 | gyro_simplebgc        |    0.061037   |              |          |
| GYRO_DATA_YAW          | gyro_yaw                   | gyro_simplebgc        |    0.061037   |              |          |
| ACC_DATA_ROLL          | acc_roll                   | acc_simplebgc         |    0.00195312 |              |          |
| ACC_DATA_PITCH         | acc_pitch                  | acc_simplebgc         |    0.00195312 |              |          |
| ACC_DATA_YAW           | acc_yaw                    | acc_simplebgc         |    0.00195312 |              |          |
| ACTUAL_ANGLE_ROLL      | actual_roll                | angle_simplebgc       |    0.0219727  |              |          |
| ACTUAL_ANGLE_PITCH     | actual_pitch               | angle_simplebgc       |    0.0219727  |              |          |
| ACTUAL_ANGLE_YAW       | actual_yaw                 | angle_simplebgc       |    0.0219727  |              |          |
| FRAME_IMU_ANGLE_ROLL   | frame_roll                 | angle_simplebgc       |    0.0219727  |              |          |
| FRAME_IMU_ANGLE_PITCH  | frame_pitch                | angle_simplebgc       |    0.0219727  |              |          |
| FRAME_IMU_ANGLE_YAW    | frame_yaw                  | angle_simplebgc       |    0.0219727  |              |          |
| target_angle_yaw       | uav_target_angle_yaw       | angle_klin            |    1          |              |          |
| target_angle_pitch     | uav_target_angle_pitch     | angle_klin            |    1          |              |          |
| uav_roll               | uav_roll                   | angle_uav             |   57.2958     |              |          |
| uav_pitch              | uav_pitch                  | angle_uav             |   57.2958     |              |          |
| uav_yaw                | uav_yaw                    | angle_uav             |   57.2958     |              |          |
| uav_roll_speed         | uav_roll_speed             | gyro_uav              |   57.2958     |              |          |
| uav_pitch_speed        | uav_pitch_speed            | gyro_uav              |   57.2958     |              |          |
| uav_yaw_speed          | uav_yaw_speed              | gyro_uav              |   57.2958     |              |          |
| uav_airspeed           | uav_airspeed               | klin                  |    1          |              |          |
| uav_alt                | uav_alt                    | klin                  |    1          |              |          |
| tracker_offset_x       | tracker_offset_x           | angle_klin            |    1          |              |          |
| tracker_offset_y       | tracker_offset_y           | angle_klin            |    1          |              |          |
| attack_state           | attack_state               | klin                  |    1          |              |          |
| tracker_state          | tracker_state              | klin                  |    1          |              |          |
| yaw_control_angle      | yaw_control_angle          | angle_klin            |    1          |              |          |
| pitch_control_angle    | pitch_control_angle        | angle_klin            |    1          |              |          |
| yaw_control_speed      | yaw_control_speed          | gyro_klin             |    1          |              |          |
| pitch_control_speed    | pitch_control_speed        | gyro_klin             |    1          |              |          |
| roll_pwm               | pwm_roll                   | pwm                   |    0.001      |              |          |
| pitch_pwm              | pwm_pitch                  | pwm                   |    0.001      |              |          |
| yaw_pwm                | pwm_yaw                    | pwm                   |    0.001      |              |          |
| gas_pwm                | pwm_gas                    | pwm                   |    0.001      |              |          |
| RC_ROLL                | rc_roll                    | pwm                   |    0.001      |              |          |
| RC_PITCH               | rc_pitch                   | pwm                   |    0.001      |              |          |
| RC_YAW                 | rc_yaw                     | pwm                   |    0.001      |              |          |
| RC_CMD                 | rc_cmd                     | pwm                   |    0.001      |              |          |
| sum_output             | forcing_sum                | klin                  |    1          |              |          |
| prop_output            | forcing_prop               | klin                  |    1          |              |          |
| diff_output            | forcing_diff               | klin                  |    1          |              |          |
| prop_k                 | forcing_kp                 | klin                  |    1          |              |          |
| integral_k             | forcing_ki                 | klin                  |    1          |              |          |
| diff_k                 | forcing_kd                 | klin                  |    1          |              |          |
| roll_output_angle      | pid_output_roll            | angle_klin            |    1          |              |          |
| pitch_output_angle     | pid_output_pitch           | angle_klin            |    1          |              |          |
| yaw_output_angle       | pid_output_yaw             | angle_klin            |    1          |              |          |
| ground_distance_target | distance_target            | klin                  |    1          |              |          |
| click_pitch_angle      | click_pitch                | angle_klin            |    1          |              |          |
| click_yaw_angle        | click_yaw                  | angle_klin            |    1          |              |          |
| MOTOR_POWER_ROLL       | motor_power_roll           | motor_power_simplebgc |    0.392157   |              |          |
| MOTOR_POWER_PITCH      | motor_power_pitch          | motor_power_simplebgc |    0.392157   |              |          |
| MOTOR_POWER_YAW        | motor_power_yaw            | motor_power_simplebgc |    0.392157   |              |          |
| MOTOR_OUT_ROLL         | motor_out_roll             | motor_out_simplebgc   |    1          |              |          |
| MOTOR_OUT_PITCH        | motor_out_pitch            | motor_out_simplebgc   |    1          |              |          |
| MOTOR_OUT_YAW          | motor_out_yaw              | motor_out_simplebgc   |    1          |              |          |
| BALANCE_ERROR_ROLL     | balance_error_roll         | angle_simplebgc       |    0.0219727  |              |          |
| BALANCE_ERROR_PITCH    | balance_error_pitch        | angle_simplebgc       |    0.0219727  |              |          |
| BALANCE_ERROR_YAW      | balance_error_yaw          | angle_simplebgc       |    0.0219727  |              |          |
| FRAME_CAM_ANGLE_ROLL   | frame_cam_angle_roll       | angle_simplebgc       |    0.0219727  |              |          |
| FRAME_CAM_ANGLE_PITCH  | frame_cam_angle_pitch      | angle_simplebgc       |    0.0219727  |              |          |
| FRAME_CAM_ANGLE_YAW    | frame_cam_angle_yaw        | angle_simplebgc       |    0.0219727  |              |          |

## 2. Метрики анализа

Таблица метрик, их формул, требуемых полей и порогов.

| Метрика                     |   Уровень | Описание                                                            | Формула                                                                                                                      | Required Fields                                      | Единицы      | Пороги                               |
|:----------------------------|----------:|:--------------------------------------------------------------------|:-----------------------------------------------------------------------------------------------------------------------------|:-----------------------------------------------------|:-------------|:-------------------------------------|
| l1_imu_stability_roll       |         1 | Стабильность угла IMU по крену (стандартное отклонение)             | std(imu_angle_roll)                                                                                                          | imu_angle_roll                                       | градусы      | good=0.5, warning=1.0, critical=2.0  |
| l1_imu_stability_pitch      |         1 | Стабильность угла IMU по тангажу (стандартное отклонение)           | std(imu_angle_pitch)                                                                                                         | imu_angle_pitch                                      | градусы      | good=0.5, warning=1.0, critical=2.0  |
| l1_imu_stability_yaw        |         1 | Стабильность угла IMU по рысканью (стандартное отклонение)          | std(imu_angle_yaw)                                                                                                           | imu_angle_yaw                                        | градусы      | good=0.5, warning=1.0, critical=2.0  |
| l2_tracking_error_pitch     |         2 | Ошибка трекинга по тангажу (RMSE)                                   | sqrt(mean(target_angle_pitch^2))                                                                                             | target_angle_pitch                                   | градусы      | good=1.0, warning=3.0, critical=5.0  |
| l2_tracking_error_yaw       |         2 | Ошибка трекинга по рысканью (RMSE)                                  | sqrt(mean(target_angle_yaw^2))                                                                                               | target_angle_yaw                                     | градусы      | good=1.0, warning=3.0, critical=5.0  |
| l2_tracking_error_combined  |         2 | Комбинированная ошибка трекинга                                     | sqrt(mean(target_angle_pitch^2 + target_angle_yaw^2))                                                                        | target_angle_pitch, target_angle_yaw                 | градусы      | good=1.5, warning=4.0, critical=7.0  |
| l2_control_error_roll       |         2 | Ошибка управления по крену (среднее абсолютное отклонение)          | mean(abs(target_angle_roll - actual_roll))                                                                                   | target_angle_roll, actual_roll                       | градусы      | good=0.5, warning=1.0, critical=2.0  |
| l2_control_error_pitch      |         2 | Ошибка управления по тангажу (среднее абсолютное отклонение)        | mean(abs(target_angle_pitch - actual_pitch))                                                                                 | target_angle_pitch, actual_pitch                     | градусы      | good=0.5, warning=1.0, critical=2.0  |
| l2_control_error_yaw        |         2 | Ошибка управления по рысканью (среднее абсолютное отклонение)       | mean(abs(target_angle_yaw - actual_yaw))                                                                                     | target_angle_yaw, actual_yaw                         | градусы      | good=0.5, warning=1.0, critical=2.0  |
| l3_gyro_stability_roll      |         3 | Стабильность гироскопа по крену (стандартное отклонение)            | std(gyro_roll)                                                                                                               | gyro_roll                                            | град/с       | good=0.1, warning=0.3, critical=0.5  |
| l3_gyro_stability_pitch     |         3 | Стабильность гироскопа по тангажу (стандартное отклонение)          | std(gyro_pitch)                                                                                                              | gyro_pitch                                           | град/с       | good=0.1, warning=0.3, critical=0.5  |
| l3_gyro_stability_yaw       |         3 | Стабильность гироскопа по рысканью (стандартное отклонение)         | std(gyro_yaw)                                                                                                                | gyro_yaw                                             | град/с       | good=0.1, warning=0.3, critical=0.5  |
| l3_accel_vibration_roll     |         3 | Вибрация акселерометра по крену (стандартное отклонение)            | std(acc_roll)                                                                                                                | acc_roll                                             | g            | good=0.05, warning=0.1, critical=0.2 |
| l3_accel_vibration_pitch    |         3 | Вибрация акселерометра по тангажу (стандартное отклонение)          | std(acc_pitch)                                                                                                               | acc_pitch                                            | g            | good=0.05, warning=0.1, critical=0.2 |
| l3_accel_vibration_yaw      |         3 | Вибрация акселерометра по рысканью (стандартное отклонение)         | std(acc_yaw)                                                                                                                 | acc_yaw                                              | g            | good=0.05, warning=0.1, critical=0.2 |
| l4_control_smoothness_yaw   |         4 | Плавность управляющего сигнала по рысканью (стандартное отклонение) | std(yaw_control_angle)                                                                                                       | yaw_control_angle                                    | градусы      | good=0.5, warning=1.0, critical=2.0  |
| l4_control_smoothness_pitch |         4 | Плавность управляющего сигнала по тангажу (стандартное отклонение)  | std(pitch_control_angle)                                                                                                     | pitch_control_angle                                  | градусы      | good=0.5, warning=1.0, critical=2.0  |
| l4_control_speed_variation  |         4 | Вариация управляющих скоростей (коэффициент вариации)               | (std(yaw_control_speed) + std(pitch_control_speed)) / (mean(abs(yaw_control_speed)) + mean(abs(pitch_control_speed)) + 1e-6) | yaw_control_speed, pitch_control_speed               | безразмерный | good=0.1, warning=0.3, critical=0.5  |
| l4_pwm_variation_roll       |         4 | Вариация PWM сигнала по крену (стандартное отклонение)              | std(pwm_roll)                                                                                                                | pwm_roll                                             | микросекунды | good=50, warning=100, critical=200   |
| l4_pwm_variation_pitch      |         4 | Вариация PWM сигнала по тангажу (стандартное отклонение)            | std(pwm_pitch)                                                                                                               | pwm_pitch                                            | микросекунды | good=50, warning=100, critical=200   |
| l4_pwm_variation_yaw        |         4 | Вариация PWM сигнала по рысканью (стандартное отклонение)           | std(pwm_yaw)                                                                                                                 | pwm_yaw                                              | микросекунды | good=50, warning=100, critical=200   |
| l4_forcing_total            |         4 | Суммарный форсинг (среднее абсолютное значение)                     | mean(abs(forcing_sum) + abs(forcing_prop) + abs(forcing_diff))                                                               | forcing_sum, forcing_prop, forcing_diff              | безразмерный | good=0.1, warning=0.3, critical=0.5  |
| l5_attack_percentage        |         5 | Процент времени в режиме атаки                                      | mean(attack_state) * 100                                                                                                     | attack_state                                         | процент      | good=0, warning=10, critical=30      |
| l5_tracker_percentage       |         5 | Процент времени с активным трекером                                 | mean(tracker_state) * 100                                                                                                    | tracker_state                                        | процент      | good=90, warning=70, critical=50     |
| l5_attack_transitions       |         5 | Количество переходов в/из режима атаки                              | count_transitions(attack_state)                                                                                              | attack_state                                         | количество   | good=0, warning=3, critical=10       |
| l5_uav_speed_variation      |         5 | Вариация воздушной скорости БПЛА (коэффициент вариации)             | std(uav_airspeed) / (mean(uav_airspeed) + 1e-6)                                                                              | uav_airspeed                                         | безразмерный | good=0.1, warning=0.2, critical=0.3  |
| l5_uav_altitude_variation   |         5 | Вариация высоты БПЛА (стандартное отклонение)                       | std(uav_alt)                                                                                                                 | uav_alt                                              | метры        | good=1.0, warning=3.0, critical=5.0  |
| l6_uav_stability_roll       |         6 | Стабильность БПЛА по крену (стандартное отклонение)                 | std(uav_roll)                                                                                                                | uav_roll                                             | градусы      | good=1.0, warning=3.0, critical=5.0  |
| l6_uav_stability_pitch      |         6 | Стабильность БПЛА по тангажу (стандартное отклонение)               | std(uav_pitch)                                                                                                               | uav_pitch                                            | градусы      | good=1.0, warning=3.0, critical=5.0  |
| l6_uav_stability_yaw        |         6 | Стабильность БПЛА по рысканью (стандартное отклонение)              | std(uav_yaw)                                                                                                                 | uav_yaw                                              | градусы      | good=1.0, warning=3.0, critical=5.0  |
| l6_airspeed_variation       |         6 | Вариация воздушной скорости (коэффициент вариации)                  | std(uav_airspeed) / (mean(uav_airspeed) + 1e-6)                                                                              | uav_airspeed                                         | безразмерный | good=0.1, warning=0.2, critical=0.3  |
| l6_altitude_variation       |         6 | Вариация высоты (стандартное отклонение)                            | std(uav_alt)                                                                                                                 | uav_alt                                              | метры        | good=1.0, warning=3.0, critical=5.0  |
| l6_integrated_stability     |         6 | Интегральная стабильность (комбинированная метрика)                 | 0.3*std(imu_angle_roll) + 0.3*std(imu_angle_pitch) + 0.2*std(uav_roll) + 0.2*std(uav_pitch)                                  | imu_angle_roll, imu_angle_pitch, uav_roll, uav_pitch | градусы      | good=1.0, warning=2.0, critical=3.0  |

## 3. Проблемы с DataFrame и предложения по решению

### 3.1 Проблема NaN значений
В данных KlinLog многие поля присутствуют только в определённых сообщениях (message_id). Например, поля подвеса (IMU_ANGLE_ROLL) есть только в message_id=1, а поля САУ (target_angle_pitch) — в message_id=15. При объединении всех сообщений в один DataFrame возникают столбцы с большим количеством NaN.
**Текущая обработка:** адаптер KlinLogAdapter заменяет NaN на 0.0, что искажает данные.
**Предложение:** разделять данные по источникам (подвес, САУ, БПЛА) и анализировать каждый источник отдельно. Либо интерполировать NaN только в пределах каждого message_id.

### 3.2 Маппинг полей в integrator.py
Метод `_preprocess_data` в integrator.py применяет только переименование полей, но не масштабирование и не фильтрацию по message_id. Это приводит к тому, что данные для уровня L1 содержат строки из других сообщений, где поля отсутствуют (NaN).
**Предложение:** использовать метод `map_for_level` для каждого уровня, который фильтрует строки по message_id и применяет масштабирование. Это создаст отдельные DataFrame для каждого уровня, что улучшит покрытие полей.

### 3.3 Фильтрация по attack_state
Парадигма "attack" включает фильтрацию данных по `attack_state > 0`. В тестовом логе таких данных очень мало (64 записи), что приводит к нулевым результатам анализа.
**Предложение:** сделать фильтрацию отключаемой через параметр `enable_attack_filtering` в конфигурации метрик или в интерфейсе GUI. Также можно использовать парадигму "tracking" для анализа всех данных.

## 4. Рекомендации по реализации
1. **Исправить `_preprocess_data`** — применять полный маппинг (переименование + масштабирование) и фильтрацию по message_id для каждого уровня.
2. **Улучшить обработку NaN** — не заменять NaN на 0.0, а использовать интерполяцию только в пределах каждого message_id или разделять данные по источникам.
3. **Добавить переключатель фильтрации attack_state** — в конфигурации метрик добавить параметр `attack_state_filtering.enabled` и учитывать его в адаптивных анализаторах.
4. **Обновить GUI** — добавить опцию выбора парадигмы (attack/tracking) и отображения предупреждений о недостатке данных.
