# Анализ отсутствующих метрик L2-L6 и план добавления

Дата: 2026-04-15

## L2: Фильтрация и подавление шума

### Идеальная модель (new_var_analize/L2.md)

| Метрика | Формула | Норма |
|---|---|---|
| SNR | `10 * log10(sigma_raw^2 / sigma_filtered^2)` | > 15 дБ |
| T_lag | `argmax(R_cross(tau))` | < 30 мс |
| epsilon_pred | `abs(epsilon_predicted - epsilon_actual)` | < 1 |
| Smoothness | `mean(abs(epsilon_{i+1} - epsilon_i))` | < 0.5/цикл |

### Текущий конфиг

| Метрика | Статус |
|---|---|
| `l2_tracking_error_pitch` | Есть (RMSE) |
| `l2_tracking_error_yaw` | Есть (circular_rmse) |
| `l2_tracking_error_combined` | Есть |
| `l2_control_error_roll/pitch/yaw` | Есть |
| **SNR** | Отсутствует |
| **T_lag** | Отсутствует |
| **epsilon_pred** | Отсутствует |
| **Smoothness** | Отсутствует |

### Что добавить

```yaml
l2_snr:
  level: 2
  description: Отношение сигнал/шум фильтрации
  calculation: 10 * log10(std(error_raw)**2 / std(error_filtered)**2)
  required_fields: [tracker_offset_x, tracker_offset_x_filtered]
  units: дБ
  thresholds: {good: 20.0, warning: 15.0, critical: 10.0}
  provenance_type: derived
  enabled: true

l2_filter_lag:
  level: 2
  description: Задержка фильтра
  calculation: cross_correlation_lag(error_raw, error_filtered)
  required_fields: [tracker_offset_x, tracker_offset_x_filtered]
  units: мс
  thresholds: {good: 15.0, warning: 30.0, critical: 50.0}
  provenance_type: derived
  enabled: true

l2_prediction_error:
  level: 2
  description: Ошибка предсказания
  calculation: mean(abs(error_predicted - error_actual))
  required_fields: [tracker_offset_x]
  units: градусы
  thresholds: {good: 0.5, warning: 1.0, critical: 2.0}
  provenance_type: derived
  enabled: true

l2_smoothness:
  level: 2
  description: Сглаженность ошибки
  calculation: mean(abs(diff(error_raw)))
  required_fields: [tracker_offset_x]
  units: градусы/отсчёт
  thresholds: {good: 0.3, warning: 0.5, critical: 1.0}
  provenance_type: derived
  enabled: true
```

**Оценка:** 2-3 дня

---

## L3: ПИД-регулирование

### Идеальная модель (new_var_analize/L3.md)

| Метрика | Формула | Норма |
|---|---|---|
| t_settle | `min t: abs(epsilon(t)) < 0.05 * epsilon_0` | < 1.5 с |
| OS | `(epsilon_max - epsilon_inf) / epsilon_inf * 100%` | < 20% |
| epsilon_inf | `lim_{t->inf} epsilon(t)` | < 0.5 |
| PM | `180 + angle(G(j*omega_c))` | > 45 |

### Текущий конфиг

| Метрика | Статус |
|---|---|
| `l3_gyro_stability_roll/pitch/yaw` | Есть (std гироскопа) |
| `l3_accel_vibration_roll/pitch/yaw` | Есть (std акселерометра) |
| **t_settle** | Отсутствует |
| **OS** | Отсутствует |
| **epsilon_inf** | Отсутствует |
| **PM** | Отсутствует |

### Что добавить

```yaml
l3_settling_time:
  level: 3
  description: Время установления ПИД
  calculation: settling_time(target_angle_yaw, actual_yaw, threshold=0.05)
  required_fields: [target_angle_yaw, actual_yaw]
  units: с
  thresholds: {good: 1.0, warning: 1.5, critical: 2.0}
  provenance_type: derived
  enabled: true

l3_overshoot:
  level: 3
  description: Перерегулирование
  calculation: (max(error) - steady_state_error) / steady_state_error * 100
  required_fields: [target_angle_yaw, actual_yaw]
  units: процент
  thresholds: {good: 10.0, warning: 20.0, critical: 30.0}
  provenance_type: derived
  enabled: true

l3_steady_state_error:
  level: 3
  description: Стационарная ошибка
  calculation: mean(abs(error[-window:]))
  required_fields: [target_angle_yaw, actual_yaw]
  units: градусы
  thresholds: {good: 0.2, warning: 0.5, critical: 1.0}
  provenance_type: derived
  enabled: true
```

**Примечание:** Phase Margin (PM) требует частотного анализа — сложнее, можно отложить.

**Оценка:** 2-3 дня

---

## L4: Форсинг

### Идеальная модель (new_var_analize/L4.md)

| Метрика | Формула | Норма |
|---|---|---|
| RR_SUM | `u_SUM / u_PID` | > 2.0 |
| RR_PROP | `u_PROP / u_PID` | > 1.5 |
| RR_DIFF | `u_DIFF / u_PID` | - |
| B_total | `(u_PROP + u_DIFF) / u_total` | 0.4-0.8 |
| eta_forcing | `(delta_eps_without - delta_eps_with) / delta_eps_without` | > 0.5 |

### Текущий конфиг

| Метрика | Статус |
|---|---|
| `l4_control_smoothness_yaw/pitch` | Есть |
| `l4_control_speed_variation` | Есть |
| `l4_pwm_variation_roll/pitch/yaw` | Есть |
| `l4_forcing_total` | Есть |
| **RR_SUM** | Отсутствует |
| **RR_PROP** | Отсутствует |
| **RR_DIFF** | Отсутствует |
| **B_total** | Отсутствует |
| **eta_forcing** | Отсутствует |

### Что добавить

```yaml
l4_forcing_ratio_sum:
  level: 4
  description: Отношение интегрального форсинга к ПИД
  calculation: mean(abs(forcing_sum) / abs(pid_output))
  required_fields: [forcing_sum, yaw_output_angle]
  units: безразмерный
  thresholds: {good: 3.0, warning: 2.0, critical: 1.0}
  provenance_type: derived
  enabled: true

l4_forcing_ratio_prop:
  level: 4
  description: Отношение пропорционального форсинга к ПИД
  calculation: mean(abs(forcing_prop) / abs(pid_output))
  required_fields: [forcing_prop, yaw_output_angle]
  units: безразмерный
  thresholds: {good: 2.0, warning: 1.5, critical: 1.0}
  provenance_type: derived
  enabled: true

l4_forcing_balance:
  level: 4
  description: Баланс форсинга (PROP+DIFF) / total
  calculation: mean((abs(forcing_prop) + abs(forcing_diff)) / (abs(forcing_sum) + abs(forcing_prop) + abs(forcing_diff)))
  required_fields: [forcing_sum, forcing_prop, forcing_diff]
  units: безразмерный
  thresholds: {good: 0.6, warning: 0.4, critical: 0.2}
  provenance_type: derived
  enabled: true

l4_forcing_efficiency:
  level: 4
  description: Эффективность форсинга
  calculation: (error_without_forcing - error_with_forcing) / error_without_forcing
  required_fields: [forcing_sum, target_angle_yaw]
  units: безразмерный
  thresholds: {good: 0.7, warning: 0.5, critical: 0.3}
  provenance_type: derived
  enabled: true
```

**Оценка:** 2-3 дня

---

## L5: Адаптивное управление

### Идеальная модель (new_var_analize/L5.md)

| Метрика | Формула | Норма |
|---|---|---|
| Delta_K_i | `K_i_max - K_i_min` | 0.5-3.0 |
| rho_Ki_R | `corr(K_i, R)` | > 0.7 |
| rho_Ki_V | `corr(K_i, V_air)` | > 0.7 |
| S_Ki | `mean(abs(K_{i,k+1} - K_{i,k}))` | < 0.1/цикл |
| eta_adapt | `(eps_fixed - eps_adapt) / eps_fixed` | > 0.2 |

### Текущий конфиг

| Метрика | Статус |
|---|---|
| `l5_attack_percentage` | Есть |
| `l5_tracker_percentage` | Есть |
| `l5_attack_transitions` | Есть |
| `l5_uav_speed_variation` | Есть |
| `l5_uav_altitude_variation` | Есть |
| **Delta_K_i** | Отсутствует |
| **rho_Ki_R** | Отсутствует |
| **rho_Ki_V** | Отсутствует |
| **S_Ki** | Отсутствует |
| **eta_adapt** | Отсутствует |

### Что добавить

```yaml
l5_adaptive_range_kp:
  level: 5
  description: Диапазон адаптации Kp
  calculation: max(forcing_kp) - min(forcing_kp)
  required_fields: [forcing_kp]
  units: безразмерный
  thresholds: {good: 1.5, warning: 0.5, critical: 0.3}
  provenance_type: derived
  enabled: true

l5_adaptive_range_ki:
  level: 5
  description: Диапазон адаптации Ki
  calculation: max(forcing_ki) - min(forcing_ki)
  required_fields: [forcing_ki]
  units: безразмерный
  thresholds: {good: 1.5, warning: 0.5, critical: 0.3}
  provenance_type: derived
  enabled: true

l5_adaptive_smoothness:
  level: 5
  description: Плавность изменения коэффициентов
  calculation: mean(abs(diff(forcing_ki)))
  required_fields: [forcing_ki]
  units: безразмерный/цикл
  thresholds: {good: 0.05, warning: 0.1, critical: 0.2}
  provenance_type: derived
  enabled: true

l5_adaptive_efficiency:
  level: 5
  description: Эффективность адаптации
  calculation: correlation(forcing_ki, uav_airspeed)
  required_fields: [forcing_ki, uav_airspeed]
  units: безразмерный
  thresholds: {good: 0.7, warning: 0.5, critical: 0.3}
  provenance_type: derived
  enabled: true
```

**Оценка:** 2-3 дня

---

## L6: Интегральная оценка

### Идеальная модель (new_var_analize/L6.md)

| Метрика | Формула | Норма |
|---|---|---|
| CEP | `0.59 * (sigma_x + sigma_y)` | < 3 м |
| P_hit | `P(delta_miss < r_kill)` | > 0.8 |
| Score | `w1*f_CEP + w2*f_Phit + w3*f_epsilon` | > 0.6 |

### Текущий конфиг

| Метрика | Статус |
|---|---|
| `l6_uav_stability_roll/pitch/yaw` | Есть |
| `l6_airspeed_variation` | Есть |
| `l6_altitude_variation` | Есть |
| `l6_integrated_stability` | Есть |
| **CEP** | Отсутствует |
| **P_hit** | Отсутствует |
| **Score** | Отсутствует |

### Что добавить

```yaml
l6_cep:
  level: 6
  description: Круговая вероятная ошибка
  calculation: 0.59 * (std(tracker_offset_x * fov_h / 2) + std(tracker_offset_y * fov_v / 2))
  required_fields: [tracker_offset_x, tracker_offset_y, fov_h, fov_v]
  units: градусы
  thresholds: {good: 1.0, warning: 2.0, critical: 3.0}
  provenance_type: derived
  enabled: true

l6_hit_probability:
  level: 6
  description: Вероятность поражения
  calculation: mean(tracker_state) * mean(tracking_correlation_score) * (1 - loss_rate / 100)
  required_fields: [tracker_state, tracking_correlation_score]
  units: безразмерный
  thresholds: {good: 0.9, warning: 0.8, critical: 0.7}
  provenance_type: derived
  enabled: true

l6_readiness_score:
  level: 6
  description: Интегральная оценка готовности
  calculation: 0.3 * f(cep) + 0.4 * f(hit_probability) + 0.3 * f(stability)
  required_fields: [tracker_offset_x, tracker_offset_y, tracker_state]
  units: безразмерный
  thresholds: {good: 0.8, warning: 0.6, critical: 0.4}
  provenance_type: derived
  enabled: true
```

**Оценка:** 2-3 дня

---

## Сводная таблица

| Уровень | Отсутствующих метрик | Оценка | Приоритет |
|---|---|---|---|
| L1 | 5 | 3.5 дня | КРИТИЧЕСКИЙ |
| L2 | 4 | 2-3 дня | ВЫСОКИЙ |
| L3 | 3-4 | 2-3 дня | ВЫСОКИЙ |
| L4 | 4 | 2-3 дня | СРЕДНИЙ |
| L5 | 4 | 2-3 дня | СРЕДНИЙ |
| L6 | 3 | 2-3 дня | СРЕДНИЙ |
| **Итого** | **23-24** | **14-18 дней** | - |

## Рекомендуемый порядок

1. **L1** — критический, без него все уровни считают по неверным данным
2. **L2** — фильтрация влияет на все последующие уровни
3. **L6** — интегральная оценка, нужна для production отчётов
4. **L3** — PID-метрики важны, но не блокируют production
5. **L4** — форсинг-метрики полезны, но есть fallback
6. **L5** — адаптация — самая спекулятивная часть

## Связанные документы

- [`plans/add_l1_tracking_metrics_20260415.md`](add_l1_tracking_metrics_20260415.md) — детальный план L1
- [`new_var_analize/L1.md`](../new_var_analize/L1.md) — L6.md — идеальная модель
- [`config/metric_config_klinlog.yaml`](../config/metric_config_klinlog.yaml) — текущий конфиг
