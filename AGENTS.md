# AGENTS.md — Правила разработки GimbalAnalyze

**GimbalAnalyze** — система анализа полётных логов БПЛА.

## Конвенция именования полей

**Правило:** префикс источника (`sbgc_`, `frc_`, `uav_`, etc.) добавляется к имени поля **только при наличии конфликта имён** с другим источником. Поле из единственного источника с уникальным именем — НЕ переименовывается.

Примеры:
- ✅ `sbgc_target_yaw` — был конфликт с `target_angle_yaw` из KLIN_DELTA_ANGLES
- ✅ `sbgc_actual_roll` — подготовка к ArduPilot-адаптеру (будет `ap_actual_roll`)
- ✅ `target_angle_yaw` — поле теперь из одного источника (KLIN_DELTA_ANGLES), конфликта нет
- ❌ `trs_state` вместо `tracker_state` — избыточно, поле из одного источника
- ❌ `att_state` вместо `attack_state` — избыточно

## Масштабирование Simple BGC (REALTIME_DATA_4)

Все поля из Simple BGC (REALTIME_DATA_4) — raw int16, требуют масштабирования:

| Тип данных | Коэффициент | Применение |
|---|---|---|
| Углы | ×0.02197265625 (360°/2¹⁴) | `imu_angle_*`, `sbgc_target_*`, `sbgc_actual_*` |
| Гироскоп | ×0.06103701895 град/с/bit | `gyro_*` |
| Акселерометр | ×0.001953125 (1/512) | `acc_*` |

## Эталонный лог

`test_logs/full_test_logset/gimbal_bak_2.bin` — 20 MB, 84059 строк, 95 колонок, 17 типов сообщений.

## Ключевые файлы

- `gimbal_analyze/config/data/metric_config_klinlog.yaml` — декларативные метрики ME
- `gimbal_analyze/analysis/metric_engine.py` — движок вычисления метрик
- `gimbal_analyze/analysis/integrator.py` — оркестрация анализа
- `gimbal_analyze/data/synchronization/field_mapper_v3.py` — маппинг полей
- `gimbal_analyze/data/adapters/klin_log_adapter_v3/klin_log_adapter_v3_r.py` — адаптер KlinLog
- `gimbal_analyze/config/thresholds.json` — пороги для attack/tracking парадигм

## Тестирование

```bash
python -m pytest tests/test_shadow_compare_migration.py tests/test_metric_contract.py -v
```

## Написание кода

**Правило** максимально документировать любой код, неважно на каком языке. Python документируется совместимо со Sphinx, с использованием формул (если нужно). Для С/C++ используется Doxygen нотация
