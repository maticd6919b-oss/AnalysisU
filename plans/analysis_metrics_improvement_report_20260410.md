# Отчет по состоянию анализа и улучшению метрик KlinLog

Дата: 2026-04-10

## 1. Контекст

Цель: оценить текущее состояние системы анализа в [`gimbal_analyze/analysis`](../gimbal_analyze/analysis) с фокусом на [`level1.py`](../gimbal_analyze/analysis/level1.py:1)-[`level6.py`](../gimbal_analyze/analysis/level6.py:1), понять, какие метрики реально используются, насколько они соответствуют данным из [`messages.xml`](../gimbal_analyze/data/adapters/messages_xml_parser.py:144) и что можно быстро улучшить для production v1.

Дополнительно были просмотрены идеи из [`new_var_analize`](../new_var_analize) и текущая связка с GUI в [`klinlog_gui/main.py`](../klinlog_gui/main.py:1) и интеграторе [`integrator.py`](../gimbal_analyze/analysis/integrator.py:77).

## 2. Ключевой вывод

Текущий анализ уже не ограничивается только одним логом, но фактически **логика уровней сильно завязана на старые и частично неактуальные имена полей**, а часть метрик опирается на производные признаки, которые либо не гарантированы в KlinLog, либо вычисляются очень грубо.

Итог: основная точка улучшения не в переписывании всей архитектуры, а в **перепривязке метрик к реальным полям из [`klinlog_messages.json`](../gimbal_analyze/analysis/quality_validator_v2/klinlog_messages.json:1)** и в корректной интерпретации того, что действительно присутствует в KlinLog.

## 3. Что есть сейчас

### 3.1 Поток анализа

Схема текущего пайплайна:

```mermaid
flowchart LR
    A[GUI или внешний entrypoint] --> B[AnalysisIntegrator]
    B --> C[Предобработка данных]
    C --> D[FieldMapper и calculations]
    D --> E[Level1..Level6 analyzers]
    E --> F[Summary and diagnostics]
```

### 3.2 Интеграция

- [`AnalysisIntegrator`](../gimbal_analyze/analysis/integrator.py:77) создаёт анализаторы уровней 1..6.
- Перед анализом выполняет предобработку: маппинг полей, вычисление недостающих признаков, опциональную фильтрацию по `attack_state`.
- GUI в [`klinlog_gui/main.py`](../klinlog_gui/main.py:34) является лишь точкой входа; реальная логика анализа находится в [`gimbal_analyze/analysis`](../gimbal_analyze/analysis).

### 3.3 Источник истинной структуры данных

Для KlinLog наиболее полезный текущий ориентир — [`gimbal_analyze/analysis/quality_validator_v2/klinlog_messages.json`](../gimbal_analyze/analysis/quality_validator_v2/klinlog_messages.json:1). Там уже перечислены фактические сообщения и поля:

- `REALTIME_DATA_4`
- `TRACKER_OFFSET_ANGLES`
- `CLICK`
- `GIMBAL_CONTROL`
- `KLIN_FORSING_*`
- `KLIN_*_OUTPUT`
- `KLIN_PWM_OUTPUT`
- `UAV_ATTITUDE`
- `UAV_VFR`
- `KLIN_DISTANCE`
- `KLIN_DELTA_ANGLES`
- `KLIN_ATTACK_STATE`
- `TRACKER_STATE`

Это намного ближе к реальным данным, чем старые универсальные поля, которые еще живут в уровнях.

## 4. Что реально считает каждый уровень

### 4.1 [`level1.py`](../gimbal_analyze/analysis/level1.py:19)

Сейчас L1 считает:

- RMS сырой ошибки
- СКО сырой ошибки
- Размах сырой ошибки
- RMS фильтрованной ошибки
- коэффициент снижения ошибки
- оценку фильтра Калмана по корреляции
- оценку форсинга по корреляции `delta_yaw_speed` и `epsilon_dot`
- PID-метрики по окну
- tracking error, PWM saturation, latency, resonance

Проблема: многие поля уровня построены вокруг старой модели имен:

- `epsilon_raw`
- `epsilon_filtered`
- `epsilon_dot`
- `delta_yaw_speed`
- `GIMBAL_CMD_ROLL`
- `GYRO_ROLL`

Для KlinLog это часто не прямые поля, а производные или устаревшие названия.

### 4.2 [`level2.py`](../gimbal_analyze/analysis/level2.py:17)

Сейчас L2 — это PWM-анализ:

- насыщение PWM
- джиттер PWM
- стабильность управления
- динамика PWM

Это наиболее близкий к реальным данным уровень, потому что в [`klinlog_messages.json`](../gimbal_analyze/analysis/quality_validator_v2/klinlog_messages.json:80) есть `KLIN_PWM_OUTPUT` и поля `roll_pwm`, `pitch_pwm`, `yaw_pwm`, `gas_pwm`.

Проблема: часть метрик всё ещё рассчитывается через универсальные эвристики, а не через специфику сообщений.

### 4.3 [`level3.py`](../gimbal_analyze/analysis/level3.py:28)

Сейчас L3 — это boundary modes:

- `max_los_rate`
- `gimbal_vs_planes`
- `vibration_peaks`
- `forcing_analysis`

Слабое место: анализ сильно опирается на старые/обобщенные названия полей:

- `tracking_detected`
- `tracker_offset_x`
- `tracker_offset_y`
- `motor_power_*`
- `gyro_*`
- `stretcher_output`, `integral_output`, `sum_output`, `prop_output`, `diff_output`

Часть из этого может быть получена, но не всё является нативным отражением того, что есть в messages.xml.

### 4.4 [`level4.py`](../gimbal_analyze/analysis/level4.py:18)

Сейчас L4 — terminal guidance:

- ошибка LOS
- скорость LOS
- корреляция
- стабильность трекинга
- геометрия
- влияние форсинга
- влияние UAV

Это хорошо концептуально, но напрямую зависит от полей:

- `target_angle_yaw`
- `target_angle_pitch`
- `tracker_offset_x_deg`
- `tracker_offset_y_deg`
- `tracking_status`
- `tracking_correlation_score`

Проблема: в текущих данных реальной базой должны быть `KLIN_DELTA_ANGLES`, `TRACKER_OFFSET_ANGLES`, `TRACKER_STATE`, `REALTIME_DATA_4`.

### 4.5 [`level5.py`](../gimbal_analyze/analysis/level5.py:28)

Сейчас L5 — ballistic correction:

- применение коррекции
- компенсации ветра, температуры, высоты
- lead angle
- correction accuracy
- stability
- influence from UAV
- correlation with tracking error

Здесь самая большая архитектурная проблема: метрики выглядят полезно, но **часть входных полей не подтверждена как нативная часть KlinLog**. Если поля не приходят из лога, метрика становится искусственной или заполняется заглушкой.

### 4.6 [`level6.py`](../gimbal_analyze/analysis/level6.py:27)

Сейчас L6 — attack readiness:

- miss distance
- intercept probability
- tracking stability
- readiness
- UAV influence
- target geometry

Это самый высокий уровень, но он наиболее зависим от производных признаков и от корректности предыдущих уровней.

## 5. Что видно по messages.xml / структуре KlinLog

Наиболее значимые поля из [`klinlog_messages.json`](../gimbal_analyze/analysis/quality_validator_v2/klinlog_messages.json:1), которые стоит использовать как основу:

- трекинг: `tracker_offset_x`, `tracker_offset_y`, `tracker_state`
- угловые ошибки: `target_angle_yaw`, `target_angle_pitch`
- управляющие команды: `yaw_control_angle`, `pitch_control_angle`, `yaw_control_speed`, `pitch_control_speed`
- форсинг: `stretcher_output`, `integral_output`, `prop_output`, `diff_output`, `sum_output`
- выходы подвеса: `roll_output_angle`, `pitch_output_angle`, `yaw_output_angle`
- PWM: `roll_pwm`, `pitch_pwm`, `gas_pwm`, `yaw_pwm`
- БПЛА: `uav_roll`, `uav_pitch`, `uav_yaw`, `uav_airspeed`, `uav_alt`
- состояние атаки: `attack_state`
- данные realtime: `ACC_DATA_*`, `GYRO_DATA_*`, `IMU_ANGLE_*`, `FRAME_IMU_ANGLE_*`, `TARGET_ANGLE_*`, `MOTOR_POWER_*`

Также полезно учесть, что [`messages_xml_parser.py`](../gimbal_analyze/data/adapters/messages_xml_parser.py:144) уже умеет читать `scale` и `unit`, значит для части метрик можно отказаться от ручных пересчётов или хотя бы сверить их с конфигурацией.

## 6. Несоответствия между текущими метриками и данными KlinLog

### 6.1 Общие проблемы

1. **Смешение прямых и производных полей**
   - Анализаторы часто считают производные метрики так, будто они присутствуют в сыром логе.

2. **Старые имена полей**
   - В коде много исторических названий, которые не совпадают с актуальными именами из messages.xml.

3. **Слишком сильная зависимость от заглушек**
   - Если поле отсутствует, метрика часто получает искусственное значение вместо пометки `not enough data`.

4. **Слабая привязка к реальным сообщениям**
   - Не всегда понятно, из какого сообщения появляется то или иное поле и какой частотой оно обновляется.

### 6.2 По уровням

- L1: слишком много метрик вокруг абстрактных `epsilon_*`, хотя в KlinLog есть прямые `tracker_offset_*`, `target_angle_*`, `TRACKER_STATE`.
- L2: наименее проблемный, но надо уточнить, какие PWM действительно есть и как они нормализуются.
- L3: метрики полезны, но форсинг нужно строить от реальных `KLIN_FORSING_*` и `KLIN_*_OUTPUT`.
- L4: требует более строгой привязки к `TRACKER_OFFSET_ANGLES`, `TRACKER_STATE`, `KLIN_DELTA_ANGLES`.
- L5: сейчас выглядит наиболее «спекулятивным» уровнем; часть метрик может не иметь нативного источника в KlinLog.
- L6: стоит оставить как интегральную сводку, но считать её в первую очередь от уровней L1-L4 и от реальных данных цели/трекинга.

## 7. Что полезного есть в `new_var_analize`

Идеи из [`new_var_analize/L1.md`](../new_var_analize/L1.md:3)-[`L6.md`](../new_var_analize/L6.md:3) показывают более прямой путь:

- L1: ошибка по `tracker_offset_x/y`, `tracker_state`, `loss_rate`, `stability_index`
- L2: SNR, lag, prediction error, smoothness
- L3: settling time, overshoot, steady-state error, phase margin
- L4: ratio-metrics по forcing components
- L5: адаптация коэффициентов по внешним условиям
- L6: интегральная оценка качества наведения с привязкой к L1-L5

Главная ценность этих файлов — не в готовой реализации, а в том, что они лучше отражают **физический смысл управления**, чем текущие универсальные эвристики.

Но есть риск: `new_var_analize` предлагает более радикальный переход, где часть маппинга можно обойти. Для production v1 это слишком рискованно как единственный путь, зато хорошо подходит как источник приоритета для рефакторинга метрик.

## 8. Рекомендации по улучшению для production v1

### 8.1 Приоритет 1: привести метрики к реальным полям KlinLog

Нужно официально зафиксировать маппинг уровнями:

- L1: `tracker_offset_x`, `tracker_offset_y`, `tracker_state`, `target_angle_*`, `ACTUAL_ANGLE_*`, `FRAME_IMU_ANGLE_*`
- L2: `roll_pwm`, `pitch_pwm`, `yaw_pwm`, `gas_pwm`, `RC_*`
- L3: `KLIN_FORSING_SUM`, `KLIN_FORSING_PROP`, `KLIN_FORSING_DIFF`, `KLIN_ROLL_OUTPUT`, `KLIN_PITCH_OUTPUT`, `KLIN_YAW_OUTPUT`
- L4: `TRACKER_OFFSET_ANGLES`, `TRACKER_STATE`, `KLIN_DELTA_ANGLES`
- L5: использовать только те метрики, у которых есть подтвержденные поля; остальное убрать или перевести в derived-only mode
- L6: интегральный сводный уровень, а не отдельный источник новых физических метрик

### 8.2 Приоритет 2: отделить native metrics от derived metrics

В каждом уровне стоит явно делить:

- `native` — метрика рассчитывается напрямую из поля из messages.xml
- `derived` — метрика вычисляется из нескольких полей
- `fallback` — метрика временно доступна, но качество низкое

Это поможет не смешивать достоверные и эвристические оценки.

### 8.3 Приоритет 3: усилить L1 как основу всей пирамиды

Для v1 лучше сделать L1 главным источником качества трекинга:

- средняя и RMS ошибка по `tracker_offset_x/y`
- частота потерь по `tracker_state`
- стабильность трекинга
- jitter по offset
- SNR / smoothness как дополнительные признаки

### 8.4 Приоритет 4: упростить L5

Если нативных полей для адаптивной баллистики нет, L5 лучше свести к:

- устойчивости коррекций
- связи между `uav_airspeed`, `uav_alt` и угловыми ошибками
- качеству прогноза `lead_angle`, если он реально присутствует

Иначе L5 будет создавать ощущение точности без достаточной опоры на данные.

### 8.5 Приоритет 5: L6 сделать агрегатором

L6 желательно считать как:

- свёртку scores из L1-L5
- бонусы/штрафы за `attack_state`, устойчивость, потери цели, перегрузку PWM, резонансы
- итоговую готовность, а не новую отдельную «физику»

## 9. Рекомендуемая схема изменения метрик

| Уровень | Роль | Что оставить | Что сократить |
|---|---|---|---|
| L1 | Трекинг и базовая ошибка | offset, state, error, stability | абстрактные заглушки epsilon без привязки к полям |
| L2 | PWM и управление | saturation, jitter, stability, dynamics | неочевидные метрики без опоры на pwm fields |
| L3 | Форсинг и переходные режимы | real forcing outputs, response, resonance | старые названия и дубли |
| L4 | Терминальное наведение | target offset, correlation, detection | метрики, которые повторяют L1/L3 |
| L5 | Баллистическая коррекция | только подтвержденные параметры коррекции | искусственные компенсации без исходных полей |
| L6 | Интегральная готовность | агрегирование L1-L5 и attack_state | новые независимые физические модели |

## 10. Что делать дальше

### Немедленно

1. Зафиксировать актуальный маппинг полей для всех уровней.
2. Убрать или пометить как `fallback` метрики, которые не подтверждены `messages.xml`.
3. Перестроить L1 и L4 вокруг `tracker_offset_x/y`, `tracker_state`, `target_angle_*`.
4. Проверить, какие из метрик L3/L5 реально можно вычислить на klin log без искусственных полей.

### Следующим этапом

1. Ввести классификацию метрик по типам: `native`, `derived`, `fallback`.
2. Обновить отчеты уровней, чтобы они показывали источник данных.
3. Добавить короткую проверку покрытия по сообщениям из [`klinlog_messages.json`](../gimbal_analyze/analysis/quality_validator_v2/klinlog_messages.json:1).
4. Сделать L6 чистым агрегатором.

## 11. Итог

Система анализа уже достаточно зрелая, чтобы не начинать с нуля, но для production v1 требуется не расширение числа эвристик, а **очистка и нормализация метрик под реальные поля KlinLog**.

Наиболее практичный путь:

- сохранить уровневую архитектуру,
- переопределить входные данные через фактические сообщения из `messages.xml`,
- усилить L1/L2/L4,
- упростить L5,
- сделать L6 сводным индексом.

Это даст максимальный эффект в короткий срок без рискованного полного переписывания модели анализа.
