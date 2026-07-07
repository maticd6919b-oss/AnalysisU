# КОМПЛЕКСНЫЙ АНАЛИЗ СИСТЕМЫ УПРАВЛЕНИЯ  
## Контур САУ → Подвес → Плоскости → Трекинг → LOS

**Версия**: 2.0 (Integrated SAU + Gimbal + PWM + LOS)  
**Дата**: 23 декабря 2025  
**Назначение**: Полная цепь анализа от входных параметров САУ до KPI точности попадания.

---

## ВВЕДЕНИЕ: Комплексный поток данных

```mermaid
graph TD
    A["ВХОДЫ САУ<br/>angle_camera_yaw, yaw<br/>yawspeed, airspeed<br/>target_distance<br/>[ENTRY_SAU_STATE]"] 
    B["ОБРАБОТКА САУ<br/>ε_raw → Калман → ε_filtered<br/>ε_dot → Форсинг<br/>control_signal"]
    C["ВЫХОДЫ САУ<br/>PWM_yaw → ПГО/ПВО<br/>pwm_aileron, pwm_elevator<br/>[ENTRY_PWM_SURFACES]"]
    D["РЕАКЦИЯ ПОДВЕСА<br/>cmd_yaw + cmd_roll/pitch<br/>→ SimpleBGC<br/>[ENTRY_GIMBAL_CMD]"]
    E["СОСТОЯНИЕ ПОДВЕСА<br/>actual_angle<br/>motor_power<br/>gyro вибрации<br/>[ENTRY_GIMBAL_REALTIME]"]
    F["РЕАКЦИЯ САМОЛЁТА<br/>roll, pitch, yaw<br/>yawspeed (ATTITUDE)<br/>новая ориентация"]
    G["РЕЗУЛЬТАТ ТРАКИНГА<br/>target_x, target_y<br/>target_detected<br/>correlation_score<br/>[ENTRY_TRACKING]"]
    H["ИТОГОВЫЙ KPI<br/>RMS LOS Error<br/>Holding Ratio<br/>Success Rate"]
    
    A --> B
    B --> C
    C --> D
    D --> E
    E --> F
    F --> G
    G --> H
```

---

# ЧАСТЬ 3: КОМПЛЕКСНЫЙ АНАЛИЗ И ИНТЕРПРЕТАЦИЯ

## 3.1 Архитектура комплексного анализа

**5 ВЗАИМОСВЯЗАННЫХ СЛОЁВ:**

```mermaid
graph TB
    subgraph L5["Уровень 5: ИТОГОВЫЙ KPI"]
        K1["RMS LOS Error"]
        K2["Holding Ratio"]
        K3["Success Rate"]
    end
    
    subgraph L4["Уровень 4: ТРАКИНГ"]
        T1["target_detected"]
        T2["correlation_score"]
        T3["LOS angle, LOS-rate"]
        T4["Frame rate stability"]
    end
    
    subgraph L3["Уровень 3: ДИНАМИКА САМОЛЁТА + ПОДВЕС"]
        D1["roll, pitch, yaw"]
        D2["Gimbal error cmd vs actual"]
        D3["Vibration suppression ratio"]
        D4["Motor power saturation"]
    end
    
    subgraph L2["Уровень 2: ВЫХОДЫ САУ"]
        P1["PWM aileron/elevator saturation"]
        P2["PWM dynamics dPWM/dt"]
        P3["Control signal stability"]
    end
    
    subgraph L1["Уровень 1: ВХОДЫ САУ"]
        S1["ε_raw, ε_filtered, ε_dot"]
        S2["Kalman gain"]
        S3["Forcing correlation"]
        S4["RMS ε_filtered"]
    end
    
    K1 --> T1
    K1 --> T2
    K1 --> T3
    K2 --> T1
    K3 --> K1
    K3 --> K2
    
    T1 --> D1
    T2 --> D2
    T3 --> D3
    T4 --> D4
    
    D1 --> P1
    D2 --> P2
    D3 --> P3
    
    P1 --> S1
    P2 --> S2
    P3 --> S3
```

---

## 3.2 Полная таблица KPI и метрик (комплексная)

### Группа A: Первичные KPI (успех/неудача)

| KPI | Уровень | Формула | Единица | Порог | Источник |
|-----|---------|---------|---------|--------|----------|
| **KPI-1: RMS LOS Error** | 5 | sqrt(mean((target_x-cx)² + (target_y-cy)²)) × (FOV/width) × (π/180) | град | < 2° | `ENTRY_TRACKING` |
| **KPI-2: Holding Ratio** | 5 | count(target_detected=1) / total | % | > 95% | `ENTRY_TRACKING.target_detected` |
| **KPI-3: Success Rate** | 5 | RMS_LOS < 2° AND Holding > 95% | bool | TRUE | Комбинированный |

### Группа B: Диагностика Уровня 1 (входы САУ)

| Параметр | Блок САУ | Формула | Порог | Диагноз при нарушении |
|----------|----------|---------|-------|------------------------|
| **RMS ε_raw** | Рассогласование | sqrt(mean((angle_camera_yaw - yaw)²)) | > 0.1 рад | Камера/синхронизация |
| **Kalman Gain** | Калман | var(ε_filtered) / var(ε_raw) | > 0.6 | Калман не сглаживает |
| **Forcing Correlation** | Форсинг | R²(Δ yawspeed, yawspeed) | < 0.8 | Ветер не компенсируется |
| **PID Settling Time** | PID | t(ε_filtered < 0.01 рад) | > 200 мс | PID медленный |

### Группа C: Диагностика Уровня 2 (выходы САУ)

| Параметр | Компонент | Формула | Порог | Диагноз |
|----------|-----------|---------|-------|---------|
| **PWM_yaw Saturation** | ПГО | count(PWM_yaw ∈ [1000,1100] ∪ [1900,2000]) / total | > 5% | Рыскание на пределе |
| **PWM_aileron Saturation** | ПВО | аналогично | > 5% | Крен на пределе |
| **PWM Jitter** | ПГО/ПВО | std(d(PWM)/dt) | > threshold | Рывки САУ |
| **Control Signal Stability** | PID | std(control_signal) | > 0.05 | Нестабильность |

### Группа D: Диагностика Уровня 3 (динамика самолёта + подвес)

| Параметр | Источник | Формула | Порог | Диагноз |
|----------|----------|---------|-------|---------|
| **Gimbal Error (yaw)** | SimpleBGC | RMS(target_yaw - actual_yaw) | > 2° | Подвес не успевает |
| **Motor Power Saturation** | SimpleBGC | count(motor_power > 90%) / total | > 5% | Лимит скорости подвеса |
| **Gimbal Settling Time** | SimpleBGC | t(\|actual_yaw - target_yaw\| < 0.5°) | > 150 мс | Инертность |
| **Vibration Suppression Ratio** | AP+BGC | mean(FFT(GyrY_AP)[3-8Hz]) / mean(FFT(gyro_pitch_BGC)[3-8Hz]) | > 5 | Вибрации не подавлены |
| **Body Rate Stability** | ArduPilot | std(yawspeed) | > 0.2 рад/с | Нестабильность по рысканию |

### Группа E: Диагностика Уровня 4 (тракинг и видео)

| Параметр | Источник | Формула | Порог | Диагноз |
|----------|----------|---------|-------|---------|
| **LOS-rate** | TX2 Tracker | d(LOS_angle) / dt | > 8 град/с | Цель быстрее возможностей |
| **Correlation Score Trend** | TX2 Tracker | mean(correlation_score) | < 0.5 | Плохой трекинг |
| **Target Loss Events** | TX2 Tracker | count(target_detected=0) / total | > 5% | Частые потери |
| **Frame Rate Stability** | Камера | FPS | < 28 | Пропуски кадров |
| **Motion Blur (indirect)** | Камера | R²(exposure_time, LOS_error) | > 0.5 | Размытие влияет |

### Группа F: Специфика цепочки (корреляции)

| Корреляция | Формула | Интерпретация |
|-----------|---------|---------------|
| **PWM_yaw → ε_dot** | cross-corr(PWM_yaw, ε_dot) | САУ → самолёт → рассогласование |
| **Motor_power → Gimbal_error** | corr(motor_power>90%, error>2°) | Лимит подвеса ⇒ ошибка растёт |
| **Gimbal_error → LOS_error** | corr(error, LOS) | Ориентация → LOS |
| **Suppression_ratio → RMS_LOS** | corr(suppression, LOS) | Вибрации → точность |

---

## 3.3 Конвейер анализа (комплексный поток)

```mermaid
graph LR
    A["unified_flight.bin"]
    B["Parser → CSV<br/>tx2_time_us, ε_raw, ε_filtered<br/>PWM_yaw, actual_yaw, target"]
    C["Stage 1: SAU<br/>RMS_ε_raw, Kalman_gain<br/>Forcing_corr, PID_settling"]
    D["Stage 2: PWM<br/>saturation_yaw<br/>saturation_aileron, jitter"]
    E["Stage 3: Gimbal<br/>gimbal_error, motor_sat<br/>settling_time, suppression"]
    F["Stage 4: Tracking<br/>RMS_LOS, LOS-rate<br/>correlation, FPS"]
    G["Stage 5: KPI + Correlations<br/>Success, цепочки причин"]
    H["Report Generator<br/>Markdown + графики"]
    
    A --> B
    B --> C
    B --> D
    B --> E
    B --> F
    C --> G
    D --> G
    E --> G
    F --> G
    G --> H
```

### 3.3.1 Парсер (все ENTRY_* типы)

```python
def parse_unified_log(filename):
    """Parse unified_flight.bin → Pandas DataFrame"""
    entries = []
    
    with open(filename, 'rb') as f:
        while True:
            header = f.read(4)
            if not header: break
            
            entry_type = header[1]
            length = int.from_bytes(header[2:4], 'little')
            timestamp = int.from_bytes(f.read(8), 'little')
            payload = f.read(length)
            crc = f.read(1)
            
            # 0x01-0x0F: ArduPilot
            if entry_type == 0x01:  # ATTITUDE
                entries.append(parse_attitude(timestamp, payload))
            # ... остальные типы
            
            # 0x10-0x1F: Gimbal + SAU
            elif entry_type == 0x13:  # SAU_STATE
                entries.append(parse_sau_state(timestamp, payload))
            elif entry_type == 0x12:  # PWM_SURFACES
                entries.append(parse_pwm(timestamp, payload))
            
            # 0x20-0x2F: Tracking
            elif entry_type == 0x20:  # TRACKING
                entries.append(parse_tracking(timestamp, payload))
    
    return pd.DataFrame(entries)
```

### 3.3.2 Stage 1: SAU анализ

```python
def analyze_sau(df):
    """Уровень 1 анализ: входы САУ"""
    return {
        'rms_epsilon_raw': np.sqrt(np.mean(df.epsilon_raw**2)),
        'kalman_gain': np.var(df.epsilon_filtered) / np.var(df.epsilon_raw),
        'forcing_correlation': df[['yawspeed', 'delta_yaw_speed']].corr().iloc[0,1]**2,
        'pid_settling_time_ms': compute_settling_time(df.epsilon_filtered, 0.01),
        'epsilon_filtered_std': np.std(df.epsilon_filtered),
    }
```

### 3.3.3 Stage 2: PWM анализ

```python
def analyze_pwm(df):
    """Уровень 2 анализ: выходы САУ (управление плоскостями)"""
    pwm_yaw_sat = ((df.pwm_yaw < 1100) | (df.pwm_yaw > 1900)).mean() * 100
    pwm_aileron_sat = ((df.pwm_aileron < 1100) | (df.pwm_aileron > 1900)).mean() * 100
    
    # Jitter: производная PWM (сглажена окном 5)
    d_pwm_yaw = df.pwm_yaw.diff().rolling(5).mean()
    jitter = np.std(d_pwm_yaw[d_pwm_yaw.notna()])
    
    return {
        'pwm_yaw_saturation_pct': pwm_yaw_sat,
        'pwm_aileron_saturation_pct': pwm_aileron_sat,
        'pwm_yaw_jitter': jitter,
        'pwm_yaw_mean': df.pwm_yaw.mean(),
        'pwm_aileron_mean': df.pwm_aileron.mean(),
    }
```

### 3.3.4 Stage 3: Gimbal анализ

```python
def analyze_gimbal(df):
    """Уровень 3 анализ: подвес и вибрации"""
    gimbal_error_yaw = np.abs(df.target_yaw - df.actual_yaw)
    
    # Suppression ratio (FFT)
    from scipy import signal
    f_ap, pxx_ap = signal.welch(df.gyry_ap, fs=400)
    f_bgc, pxx_bgc = signal.welch(df.gyro_pitch_bgc, fs=100)
    freq_band = (f_ap >= 3) & (f_ap <= 8)
    suppression = np.mean(pxx_ap[freq_band]) / np.mean(pxx_bgc[freq_band])
    
    return {
        'gimbal_error_yaw_rms': np.sqrt(np.mean(gimbal_error_yaw**2)),
        'motor_power_saturation_pct': (df.motor_power_pitch > 90).mean() * 100,
        'gimbal_settling_time_ms': compute_settling_time(df.actual_yaw, df.target_yaw, 0.5),
        'vibration_suppression_ratio': suppression,
    }
```

### 3.3.5 Stage 4: Tracking анализ

```python
def analyze_tracking(df):
    """Уровень 4 анализ: тракинг и точность"""
    los_error = np.sqrt((df.target_x - 960)**2 + (df.target_y - 540)**2)
    los_error_deg = los_error * (70/1920) * (180/np.pi)
    
    # LOS-rate (с фильтром для стабильности)
    los_angle = np.arctan2(df.target_y - 540, df.target_x - 960)
    los_rate = np.abs(np.gradient(los_angle))
    
    return {
        'rms_los_error_deg': np.sqrt(np.mean(los_error_deg**2)),
        'los_rate_max_degs': np.percentile(los_rate, 95),
        'correlation_score_mean': df.correlation_score.mean(),
        'target_loss_pct': (1 - df.target_detected.mean()) * 100,
        'frame_rate_mean': len(df) / (df.tx2_time_us.max() - df.tx2_time_us.min()) * 1e6,
    }
```

### 3.3.6 Stage 5: KPI + Корреляции

```python
def analyze_kpi_and_correlations(df, sau, pwm, gimbal, tracking):
    """Уровень 5: интегральные KPI и цепочки"""
    
    # KPI
    kpi = {
        'rms_los_error': tracking['rms_los_error_deg'],
        'holding_ratio_pct': (df.target_detected.mean()) * 100,
        'success': tracking['rms_los_error_deg'] < 2 and df.target_detected.mean() > 0.95,
    }
    
    # Корреляции (с временным смещением)
    correlations = {
        'pwm_yaw_to_epsilon_dot': cross_correlation(df.pwm_yaw, df.epsilon_dot, lag=20),
        'motor_power_to_gimbal_error': cross_correlation(
            df.motor_power_pitch > 90, df.gimbal_error_yaw > 0.02, lag=0),
        'gimbal_error_to_los_error': cross_correlation(
            df.gimbal_error_yaw, los_error_deg, lag=50),
    }
    
    return {'kpi': kpi, 'correlations': correlations}
```

---

## 3.4 Интегральная диагностическая матрица: «симптом → диагноз»

```mermaid
graph TD
    A["RMS LOS Error > 2°?"]
    
    A -->|Да| B{"Holding < 95%?"}
    A -->|Нет| OK["✅ PASS<br/>KPI выполнены"]
    
    B -->|Да| TRK["❌ ТРАКЕР<br/>target_detected низкий<br/>или score < 0.5"]
    B -->|Нет| C{"Gimbal_error_yaw > 2°?"}
    
    C -->|Да| C1{"motor_power > 90%?"}
    C1 -->|Да| GIM_LIM["❌ ПОДВЕС ЛИМИТ<br/>скорость/мощность"]
    C1 -->|Нет| GIM_SLOW["❌ ПОДВЕС ИНЕРТЕН<br/>settling_time > 150мс"]
    
    C -->|Нет| D{"LOS-rate > 8°/с?"}
    
    D -->|Да| D1{"PWM_yaw_sat > 5%?"}
    D1 -->|Да| SURF_LIM["❌ ПЛОСКОСТИ<br/>недостаточно эффективны"]
    D1 -->|Нет| PROFILE["❌ ПРОФИЛЬ АТАКИ<br/>слишком агрессивный"]
    
    D -->|Нет| E{"Suppression_ratio > 5?"}
    
    E -->|Да| VIB["❌ ВИБРАЦИИ<br/>влияют на LOS"]
    E -->|Нет| F{"ε_filtered > 0.02 рад?"}
    
    F -->|Да| S1{"ε_raw > 0.1 рад?"}
    S1 -->|Да| IN_RAW["❌ ВХОДЫ САУ<br/>зашумлены"]
    S1 -->|Нет| S2{"Kalman_gain > 0.6?"}
    S2 -->|Да| KAL["❌ КАЛМАН<br/>не сглаживает"]
    S2 -->|Нет| S3{"Forcing_corr < 0.8?"}
    S3 -->|Да| FORC["❌ ФОРСИНГ ВЕТРА<br/>недостаточная"]
    S3 -->|Нет| PIDP["❌ PID<br/>медленная отработка"]
    
    F -->|Нет| OK
```

---

## 3.5 Визуализация (графики)

### График 1: Полная цепь «входы→выходы» САУ во времени

```mermaid
graph LR
    E["ε_raw<br/>(скачок ошибки)"] --> F["ε_filtered<br/>(Калман)"]
    F --> D["ε_dot<br/>(производная)"]
    D --> C["control_signal<br/>(PID)"]
    C --> P["PWM_yaw<br/>(плоскости)"]
    P --> Y["actual_yaw<br/>(самолёт)"]
    Y --> T["target_x,y<br/>(в кадре)"]
```

### График 2: Фазовый портрет САУ (тип поведения)

```mermaid
graph TB
    A["Сходимость:<br/>спираль к нулю<br/>✅ НОРМА"]
    B["Медленная:<br/>вытянутая спираль<br/>недостаточный Kd"]
    C["Осцилляции:<br/>колебания вокруг нуля<br/>слишком большой Kp"]
    D["Расходящаяся:<br/>спираль наружу<br/>нестабильная"]
    
    A -->|уменьшить Kp| B
    A -->|увеличить Kp| C
    C -->|уменьшить Kp,Kd| A
    B -->|увеличить Kd| A
    A -->|агрессивный тюнинг| D
```

### График 3: PWM saturation events

```mermaid
graph TD
    P["PWM_yaw(t)"] --> S{"PWM<br/>> 1900 или < 1100?"}
    S -->|Да| EV["Событие saturation<br/>(накапливаем Δt)"]
    S -->|Нет| CONT["Продолжить"]
    
    EV --> STAT["Saturation_pct = sum(Δt)/T_total"]
```

### График 4: Gimbal Error vs Motor Power (зоны)

```mermaid
graph TB
    Z1["Зона 1: Power < 50%<br/>Error < 0.5°<br/>✅ НОРМА"]
    Z2["Зона 2: 50–80%<br/>Error 0.5–1.5°<br/>⚠️ рабочая"]
    Z3["Зона 3: > 90%<br/>Error > 2°<br/>❌ лимит"]
    
    Z1 --> Z2
    Z2 --> Z3
```

### График 5: LOS error vs Suppression ratio (вибрации)

```mermaid
graph TB
    V1["Suppression > 10<br/>RMS LOS < 0.5°<br/>✅ вибрации контролируются"]
    V2["Suppression 5–10<br/>RMS LOS 0.5–1.5°<br/>⚠️ частичное влияние"]
    V3["Suppression < 5<br/>RMS LOS > 2°<br/>❌ вибрации критичны"]
    
    V1 --> V2
    V2 --> V3
```

### График 6: Блоковая матрица «метрики vs пороги»

| Метрика | Факт | Норма | Порог | Статус |
|---------|------|-------|-------|--------|
| RMS_ε_raw | 0.08 рад | < 0.05 | > 0.1 | ⚠️ WARN |
| Kalman_gain | 0.58 | < 0.5 | > 0.6 | ⚠️ WARN |
| Forcing_R² | 0.71 | > 0.85 | < 0.8 | ❌ FAIL |
| PID_settling_ms | 210 | < 150 | > 300 | ⚠️ WARN |
| PWM_yaw_sat | 3.1% | < 2% | > 5% | ✅ OK |
| PWM_aileron_sat | 1.8% | < 2% | > 5% | ✅ OK |
| Gimbal_error_yaw | 1.23° | < 1° | > 2° | ✅ OK |
| Motor_power_sat | 4.2% | < 3% | > 5% | ✅ OK |
| Vibration_suppress | 6.1 | > 8 | < 5 | ⚠️ WARN |
| LOS_rate_95p | 4.2°/с | < 5°/с | > 8°/с | ✅ OK |
| RMS_LOS_error | 1.47° | < 1° | PASS < 2° | ✅ PASS |
| Holding_ratio | 96.8% | > 98% | PASS > 95% | ✅ PASS |

---

## 3.6 Полный алгоритм диагностики (комплексный)

```python
def comprehensive_diagnosis(df, all_metrics):
    diagnosis = {
        'level': 'NONE',
        'bottleneck': [],
        'chains': [],
        'recommendations': []
    }
    
    sau = all_metrics['sau']
    pwm = all_metrics['pwm']
    gimbal = all_metrics['gimbal']
    tracking = all_metrics['tracking']
    kpi = all_metrics['kpi']
    
    # ===== БЛОК САУ =====
    if sau['rms_epsilon_raw'] > 0.1:
        diagnosis['bottleneck'].append('САУ входы (ε_raw зашумлён)')
        diagnosis['recommendations'].append('Проверить синхр. angle_camera_yaw vs yaw')
    
    if sau['kalman_gain'] > 0.6:
        diagnosis['bottleneck'].append('САУ Калман (плохо фильтрует)')
        diagnosis['recommendations'].append('Увеличить Q_process или Q_measure')
    
    if sau['forcing_correlation'] < 0.8:
        diagnosis['bottleneck'].append('САУ форсинг (не компенсирует)')
        diagnosis['recommendations'].append('Проверить коэффициенты AdaptiveWindForcing')
    
    if sau['pid_settling_time_ms'] > 200:
        diagnosis['bottleneck'].append('САУ PID (медленная)')
        diagnosis['recommendations'].append('Увеличить Kp ПИД контроллера')
    
    # ===== PWM =====
    if pwm['pwm_yaw_saturation_pct'] > 5:
        diagnosis['bottleneck'].append('ПГО (рыскание на пределе)')
    
    if pwm['pwm_aileron_saturation_pct'] > 5:
        diagnosis['bottleneck'].append('ПВО (крен на пределе)')
    
    # ===== ПОДВЕС =====
    if gimbal['gimbal_error_yaw_rms'] > 2:
        diagnosis['bottleneck'].append('Подвес (не успевает)')
        if gimbal['motor_power_saturation_pct'] > 5:
            diagnosis['chains'].append('Подвес упирается в макс. скорость')
    
    if gimbal['vibration_suppression_ratio'] > 5:
        diagnosis['bottleneck'].append('Вибрации (не подавлены)')
    
    # ===== ТРАКИНГ =====
    if tracking['target_loss_pct'] > 5:
        diagnosis['bottleneck'].append('Тракер (теряет цель)')
    
    if tracking['los_rate_max_degs'] > 8:
        diagnosis['bottleneck'].append('Профиль атаки (LOS-rate > 8°/с)')
    
    # ===== KPI =====
    if not kpi['success']:
        diagnosis['level'] = 'FAIL'
    else:
        diagnosis['level'] = 'PASS'
    
    return diagnosis
```

---

## 3.7 Пример полного отчёта (комплексный)

```
╔═══════════════════════════════════════════════════════════════════╗
║       КОМПЛЕКСНЫЙ ОТЧЁТ АНАЛИЗА СИСТЕМЫ УПРАВЛЕНИЯ             ║
║            Flight: flight_20251223_140000                        ║
╚═══════════════════════════════════════════════════════════════════╝

📊 ИТОГОВЫЙ СТАТУС
├─ Level 2: PASS (RMS LOS=1.47°, Holding=96.8%)
├─ Сценарий: "Атака на неподвижную цель"
└─ Длительность: 8 мин 42 сек

═══════════════════════════════════════════════════════════════════

🎯 ПЕРВИЧНЫЕ KPI (Уровень 5)
├─ RMS LOS Error: 1.47° [PASS < 2°] ✅
├─ Holding Ratio: 96.8% [PASS > 95%] ✅
└─ Success Rate: TRUE [PASS] ✅

═══════════════════════════════════════════════════════════════════

🔍 ДИАГНОСТИКА ПО УРОВНЯМ

УРОВЕНЬ 1: ВХОДЫ САУ
├─ RMS ε_raw: 0.082 рад [⚠️ WARN > 0.05]
├─ Kalman Gain: 0.58 [✅ OK < 0.6]
├─ Forcing Correlation: 0.71 [⚠️ WARN < 0.8]
└─ PID Settling: 210 мс [⚠️ WARN > 150мс]

УРОВЕНЬ 2: ВЫХОДЫ САУ (PWM)
├─ PWM_yaw Saturation: 3.1% [✅ OK < 5%]
├─ PWM_aileron Saturation: 1.8% [✅ OK < 5%]
└─ PWM Jitter: 12.5 мкс/дт [✅ OK < 20]

УРОВЕНЬ 3: ДИНАМИКА (подвес + самолёт)
├─ Gimbal Error (yaw): 1.23° [✅ OK < 2°]
├─ Motor Power Saturation: 4.2% [✅ OK < 5%]
├─ Gimbal Settling: 125 мс [✅ OK < 150мс]
├─ Vibration Suppression: 6.1 [⚠️ WARN > 5]
└─ Body Rate Stability: 0.18 рад/с [✅ OK < 0.2]

УРОВЕНЬ 4: ТРАКИНГ
├─ LOS-rate (95%): 4.2 град/с [✅ OK < 8°/с]
├─ Correlation Score: 0.74 [✅ OK > 0.5]
├─ Target Loss: 3.2% [✅ OK < 5%]
└─ Frame Rate: 29.97 ± 0.08 fps [✅ OK]

═══════════════════════════════════════════════════════════════════

⛓️ КРИТИЧЕСКИЕ ЦЕПОЧКИ

Цепочка 1: ε_raw → ε_filtered → control_signal → PWM_yaw → ПГО → yaw
├─ Задержка: ~50 мс (от ε_raw до PWM)
├─ Амплитуда: ε_raw (±0.1 рад) → ε_filtered (±0.01 рад) [хорошо]
└─ Статус: ✅ ОК, форсинг ветра работает

Цепочка 2: PWM_yaw → actual_yaw (через подвес) → target_x/y → LOS_error
├─ Задержка подвеса: ~80 мс (от cmd до actual)
├─ Gimbal error: 1.23° (хорошее слежение)
└─ Статус: ✅ ОК, подвес успевает

Цепочка 3: actual_yaw (ATTITUDE) → angle_camera_yaw → ε_raw (обратная связь)
├─ Замыкание цикла: ~130 мс (сенсор → ПГО → самолёт → новый сенсор)
└─ Статус: ✅ ОК

Цепочка 4: Вибрации (IMU) → спектр GyrY → suppression ratio → LOS_error
├─ Suppression ratio: 6.1 (вибрации 3-8 Hz не полностью подавлены)
├─ Корреляция с LOS: r² = 0.18 (слабая, не критична)
└─ Статус: ⚠️ Вибрации присутствуют, но не главная причина ошибки

═══════════════════════════════════════════════════════════════════

🚨 УЗКИЕ МЕСТА И ОГРАНИЧЕНИЯ

Приоритет 1 (критичные):
├─ Нет критичных узких мест
└─ Система работает в номинале

Приоритет 2 (внимание):
├─ Vibration Suppression Ratio = 6.1 (> 5)
│  └─ Вибрации 5-6 Hz не подавлены (проверить крепление гироскопов)
├─ Forcing Correlation = 0.71 (< 0.8)
│  └─ Форсинг ветра мог бы быть лучше (но не критично для 2.5 м/с ветра)
└─ PID Settling = 210 мс (> 150 мс идеал, но < 300 мс порог)
   └─ PID можно ускорить, но текущие параметры безопасны

Приоритет 3 (информационные):
├─ RMS ε_raw = 0.082 рад (есть небольшой шум)
│  └─ Рекомендуется: проверить калибровку камеры или синхронизацию Yaw
└─ ε_filtered STD = 0.012 рад (нормально)

═══════════════════════════════════════════════════════════════════

💡 РЕКОМЕНДАЦИИ НА СЛЕДУЮЩИЕ ТЕСТЫ

Фаза 2 (Усложнение сценария):
├─ ✅ Текущие параметры САУ пригодны
├─ ✅ Подвес + плоскости имеют запас
├─ ⚠️ Попробовать профиль с LOS-rate 5-6 град/с (есть запас до 8)
└─ ⚠️ Контролировать вибрации при активных манёврах

Оптимизация (необязательно для Фазы 2):
├─ Усилить подавление вибраций: проверить vibration isolation на подвесе
├─ Улучшить форсинг: уточнить коэффициенты для ветра > 3 м/с
└─ Ускорить PID: увеличить Kp на 15-20% (но тестировать плавно)

═══════════════════════════════════════════════════════════════════

📈 ГРАФИКИ (вложены)
[1] Полная цепь САУ (ε_raw → PWM_yaw)
[2] Фазовый портрет САУ (ε_dot vs ε_filtered)
[3] PWM saturation events
[4] Gimbal error vs Motor power (корреляция)
[5] LOS error vs Suppression ratio (вибрации)
[6] Блоковая матрица (норма vs факт)

═══════════════════════════════════════════════════════════════════

✅ ЗАКЛЮЧЕНИЕ

Система управления в режиме атаки работает ПРАВИЛЬНО и СТАБИЛЬНО.

Все критические параметры в пределах норм:
  • САУ: входы + фильтрация + выходы ОК
  • Плоскости: недоиспользованный запас ~95% нормально
  • Подвес: хорошее слежение за командами
  • Тракинг: стабильное без срывов
  • Вибрации: не критичны для точности

Граница возможностей (по данным этого теста):
  • LOS-rate: до 8 град/с (факт 4.2, запас 2x)
  • Gimbal speed: до 150 град/с (текущий используемый < 50 град/с)
  • Ветер: до 5-6 м/с (текущий 2.5 м/с, запас 2.3x)

Переход на Фазу 2 (усложнение сценариев): РЕКОМЕНДУЕТСЯ ✅
```

---

## 3.8 Быстрая интеграция в конвейер (автоматизация)

```bash
#!/bin/bash
# run_comprehensive_analysis.sh

LOGFILE=$1  # unified_flight.bin

echo "=== КОМПЛЕКСНЫЙ АНАЛИЗ НАЧАТ ==="
echo "Файл: $LOGFILE"

# Stage 1: Parse
python parse_log.py $LOGFILE > flight.csv
echo "✓ Парсинг завершён (30 сек)"

# Stage 2-5: Анализ всех уровней
python analyze_all_levels.py flight.csv > metrics.json
echo "✓ Анализ завершён (50 сек)"

# Report generation
python generate_report.py metrics.json > flight_report.md
echo "✓ Отчёт сгенерирован"

# Visualization
python plot_graphs.py metrics.json flight.csv
echo "✓ 6 графиков созданы"

echo "=== ИТОГО: ~2 минуты на 10-мин полёт ==="
echo "Открыть: flight_report.md"
```

---

**Комплексный анализ готов к развёртыванию на реальные полёты.**