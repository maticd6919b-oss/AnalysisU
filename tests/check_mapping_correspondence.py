#!/usr/bin/env python3
"""
Проверка соответствия маппинга полей KlinLog в FieldMapperV3 документу accurate_variable_mapping_v3.md.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from gimbal_analyze.data.synchronization.field_mapper_v3 import FieldMapperV3

def main():
    print("Проверка соответствия маппинга полей KlinLog accurate_variable_mapping_v3.md")
    print("=" * 80)
    
    mapper = FieldMapperV3()
    mapping = mapper.klin_log_mapping
    
    # Создадим ожидаемый маппинг на основе документа (выборочно)
    # Из раздела 3 документа
    expected_mapping = {
        # Уровень L1
        'tracker_offset_x': 'target_x',
        'tracker_offset_y': 'target_y',
        'tracker_state': 'tracking_status',
        'FRAME_IMU_ANGLE_ROLL': 'actual_roll',
        'FRAME_IMU_ANGLE_PITCH': 'actual_pitch',
        'FRAME_IMU_ANGLE_YAW': 'actual_yaw',
        'IMU_ANGLE_ROLL': 'imu_roll',
        'IMU_ANGLE_PITCH': 'imu_pitch',
        'IMU_ANGLE_YAW': 'imu_yaw',
        
        # Уровень L2
        'TARGET_ANGLE_YAW': 'error_yaw_filtered',
        'TARGET_ANGLE_PITCH': 'error_pitch_filtered',
        'GYRO_DATA_YAW': 'yawspeed',
        'GYRO_DATA_PITCH': 'pitchspeed',
        'GYRO_DATA_ROLL': 'rollspeed',
        'ground_distance_target': 'distance_filtered',
        
        # Уровень L3
        'yaw_output_angle': 'pid_output_yaw',
        'pitch_output_angle': 'pid_output_pitch',
        'roll_output_angle': 'pid_output_roll',
        
        # Уровень L4
        'sum_output': 'forcing_sum',
        'prop_output': 'forcing_prop',
        'diff_output': 'forcing_diff',
        'prop_k': 'forcing_kp',
        'integral_k': 'forcing_ki',
        'diff_k': 'forcing_kd',
        
        # Уровень L6
        'attack_state': 'attack_state',
        
        # Датчики IMU (из раздела 2)
        'ACC_DATA_ROLL': 'acc_x',
        'ACC_DATA_PITCH': 'acc_y',
        'ACC_DATA_YAW': 'acc_z',
        'GYRO_DATA_ROLL': 'gyro_x',
        'GYRO_DATA_PITCH': 'gyro_y',
        'GYRO_DATA_YAW': 'gyro_z',
        'IMU_TEMPERATURE': 'imu_temp',
        
        # Магнитометр
        'MAG_DATA_ROLL': 'mag_x',
        'MAG_DATA_PITCH': 'mag_y',
        'MAG_DATA_YAW': 'mag_z',
        
        # Позиция, скорость
        'ACTUAL_ANGLE_ROLL': 'pos_roll',
        'ACTUAL_ANGLE_PITCH': 'pos_pitch',
        'ACTUAL_ANGLE_YAW': 'pos_yaw',
        'uav_roll_speed': 'vel_roll',
        'uav_pitch_speed': 'vel_pitch',
        'uav_yaw_speed': 'vel_yaw',
    }
    
    print("Сравнение ожидаемого маппинга с реализованным:")
    print("-" * 80)
    
    missing_in_implementation = []
    extra_in_implementation = []
    
    for expected_source, expected_target in expected_mapping.items():
        if expected_source in mapping:
            actual_target = mapping[expected_source]
            if actual_target != expected_target:
                print(f"⚠️  Несоответствие: {expected_source} -> ожидается '{expected_target}', фактически '{actual_target}'")
        else:
            missing_in_implementation.append(expected_source)
    
    # Поля, которые есть в реализации, но нет в ожидаемых (возможно, дополнительные)
    for source in mapping.keys():
        if source not in expected_mapping:
            extra_in_implementation.append(source)
    
    print(f"\nОтсутствуют в реализации ({len(missing_in_implementation)}):")
    for source in missing_in_implementation[:20]:
        print(f"  {source}")
    if len(missing_in_implementation) > 20:
        print(f"  ... и ещё {len(missing_in_implementation) - 20}")
    
    print(f"\nДополнительные поля в реализации ({len(extra_in_implementation)}):")
    for source in extra_in_implementation[:20]:
        print(f"  {source} -> {mapping[source]}")
    if len(extra_in_implementation) > 20:
        print(f"  ... и ещё {len(extra_in_implementation) - 20}")
    
    # Проверим, какие поля из документа отсутствуют в логе (нужно загрузить реальные данные)
    print("\n" + "=" * 80)
    print("Проверка наличия полей в реальном логе:")
    print("-" * 80)
    
    from gimbal_analyze.data.adapters.klin_log_adapter import KlinLogAdapter
    adapter = KlinLogAdapter(messages_xml_path='test_logs/custom_log/messages.xml')
    df = adapter.load('test_logs/custom_log/gimbal.bin')
    log_fields = set(df.columns)
    
    missing_in_log = []
    present_in_log = []
    
    for expected_source in expected_mapping.keys():
        if expected_source in log_fields:
            present_in_log.append(expected_source)
        else:
            missing_in_log.append(expected_source)
    
    print(f"Поля из документа присутствуют в логе: {len(present_in_log)}")
    print(f"Поля из документа отсутствуют в логе: {len(missing_in_log)}")
    if missing_in_log:
        print("Примеры отсутствующих полей:")
        for field in missing_in_log[:15]:
            print(f"  {field}")
    
    # Проверим, какие поля из маппинга присутствуют в логе
    print(f"\nПоля из маппинга присутствуют в логе: {sum(1 for src in mapping if src in log_fields)}/{len(mapping)}")
    
    # Генерация отчёта о маппинге
    print("\n" + "=" * 80)
    print("Отчёт о маппинге полей KlinLog:")
    print("-" * 80)
    
    report = mapper.generate_klin_log_report(df)
    # Выведем первые 50 строк отчёта
    lines = report.split('\n')
    for line in lines[:50]:
        print(line)
    
    print("\n" + "=" * 80)
    print("Выводы:")
    print("-" * 80)
    
    if len(missing_in_implementation) == 0:
        print("✅ Маппинг в FieldMapperV3 полностью соответствует документу.")
    else:
        print(f"⚠️  Маппинг в FieldMapperV3 не полностью соответствует документу: отсутствует {len(missing_in_implementation)} полей.")
        print("   Рекомендуется дополнить маппинг недостающими полями.")
    
    if len(missing_in_log) > 0:
        print(f"⚠️  Некоторые поля из документа отсутствуют в реальном логе ({len(missing_in_log)}).")
        print("   Возможно, лог содержит другие имена полей или версия прошивки отличается.")
    
    print("\nРекомендации:")
    print("1. Обновить маппинг в FieldMapperV3 для полного соответствия документу.")
    print("2. Проверить, что все необходимые для анализа поля присутствуют после маппинга.")
    print("3. Убедиться, что расчётные поля (error_yaw_raw, filter_effectiveness и т.д.) корректно вычисляются.")

if __name__ == "__main__":
    main()