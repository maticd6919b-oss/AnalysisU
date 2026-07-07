"""
Маппинг полей между разными форматами логов для синхронизации данных.
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Any, Optional, Set
import logging
import re

logger = logging.getLogger(__name__)


class FieldMapper:
    """Маппинг полей между различными форматами логов."""
    
    # Стандартные имена полей для комплексного анализа
    STANDARD_FIELDS = {
        # Уровень 1: САУ
        'epsilon_raw': 'Ошибка САУ (сырая)',
        'epsilon_filtered': 'Ошибка САУ (фильтрованная)',
        'epsilon_dot': 'Производная ошибки САУ',
        'yawspeed': 'Скорость рыскания',
        'delta_yaw_speed': 'Изменение скорости рыскания',
        'control_signal': 'Управляющий сигнал',
        
        # Уровень 2: PWM/Управление
        'pwm_yaw': 'PWM рыскания',
        'pwm_aileron': 'PWM элеронов',
        'pwm_elevator': 'PWM руля высоты',
        'servo_yaw': 'Сервопривод рыскания',
        'servo_roll': 'Сервопривод крена',
        'servo_pitch': 'Сервопривод тангажа',
        
        # Уровень 3: Подвес
        'actual_yaw': 'Фактический угол рыскания',
        'target_yaw': 'Целевой угол рыскания',
        'actual_pitch': 'Фактический угол тангажа',
        'target_pitch': 'Целевой угол тангажа',
        'actual_roll': 'Фактический угол крена',
        'target_roll': 'Целевой угол крена',
        'motor_power_pitch': 'Мощность мотора тангажа',
        'motor_power_roll': 'Мощность мотора крена',
        'gyro_pitch_bgc': 'Гироскоп тангажа (BGC)',
        'gyro_roll_bgc': 'Гироскоп крена (BGC)',
        'gyry_ap': 'Скорость рыскания (AP)',
        
        # Уровень 4: Тракинг
        'target_x': 'Координата цели X',
        'target_y': 'Координата цели Y',
        'target_detected': 'Цель обнаружена',
        'correlation_score': 'Скор корреляции',
        'los_angle': 'Угол линии визирования',
        
        # Общие
        'timestamp': 'Временная метка',
        'voltage': 'Напряжение',
        'current': 'Ток',
        'temperature': 'Температура',
    }
    
    # Маппинг полей по источникам данных
    SOURCE_MAPPINGS = {
        'simplebgc': {
            # SimpleBGC поля -> стандартные поля
            'rc_roll': 'actual_roll',
            'rc_pitch': 'actual_pitch',
            'rc_yaw': 'actual_yaw',
            'imu_gyro_x': 'gyro_roll_bgc',
            'imu_gyro_y': 'gyro_pitch_bgc',
            'imu_gyro_z': 'gyry_ap',
            'motor_roll': 'motor_power_roll',
            'motor_pitch': 'motor_power_pitch',
            'motor_yaw': 'motor_power_yaw',
            'battery_voltage': 'voltage',
            'battery_current': 'current',
            'temperature': 'temperature',
        },
        
        'ardupilot_bin': {
            # ArduPilot BIN поля -> стандартные поля
            'att_roll': 'actual_roll',
            'att_pitch': 'actual_pitch',
            'att_yaw': 'actual_yaw',
            'ctun_roll': 'actual_roll',
            'ctun_pitch': 'actual_pitch',
            'imu_gyrx': 'gyro_roll_bgc',
            'imu_gyry': 'gyro_pitch_bgc',
            'imu_gyrz': 'gyry_ap',
            'bat_volt': 'voltage',
            'bat_curr': 'current',
            'aetr_ail': 'pwm_aileron',
            'aetr_elev': 'pwm_elevator',
            'aetr_rudd': 'pwm_yaw',
        },
        
        'ardupilot_tlog': {
            # ArduPilot TLOG поля -> стандартные поля
            'attitude_roll': 'actual_roll',
            'attitude_pitch': 'actual_pitch',
            'attitude_yaw': 'actual_yaw',
            'attitude_rollspeed': 'gyro_roll_bgc',
            'attitude_pitchspeed': 'gyro_pitch_bgc',
            'attitude_yawspeed': 'gyry_ap',
            'sys_voltage_battery': 'voltage',
            'sys_current_battery': 'current',
            'servo_output_raw.0': 'pwm_yaw',
            'servo_output_raw.1': 'pwm_aileron',
            'servo_output_raw.2': 'pwm_elevator',
        },
        
        'klin_logger': {
            # Klin Logger поля -> стандартные поля
            'gimbal_object.gimbal_frame_yaw': 'actual_yaw',
            'gimbal_object.gimbal_frame_pitch': 'actual_pitch',
            'gimbal_object.gimbal_frame_roll': 'actual_roll',
            'gimbal_object.gimbal_imu_yaw': 'gyro_pitch_bgc',
            'gimbal_object.gimbal_imu_pitch': 'gyro_roll_bgc',
            'gimbal_object.gimbal_imu_roll': 'gyry_ap',
            'gimbal_object.uav_yaw': 'yawspeed',
            'gimbal_object.uav_pitch': 'actual_pitch',
            'gimbal_object.uav_roll': 'actual_roll',
            'gimbal_object.klinTrackerOffsetX': 'target_x',
            'gimbal_object.klinTrackerOffsetY': 'target_y',
            'gimbal_object.isTrack': 'target_detected',
            'gimbal_object.Target_Distance': 'los_angle',
            'gimbal_object.attack_offset': 'epsilon_raw',
            'gimbal_object.copterState': 'control_signal',
            'gimbal_object.cameraMode': 'correlation_score',
            'gimbal_object.current_camera_zoom': 'motor_power_pitch',
            'gimbal_object.zoomState': 'motor_power_roll',
            'gimbal_object.hfow': 'voltage',
            'gimbal_object.vfow': 'current',
            'gimbal_object.global_rollAngle': 'actual_roll',
            'gimbal_object.global_pitchAngle': 'actual_pitch',
            'gimbal_object.global_courseAngle': 'actual_yaw',
        }
    }
    
    # Регулярные выражения для определения полей
    FIELD_PATTERNS = {
        'roll': r'.*roll.*',
        'pitch': r'.*pitch.*',
        'yaw': r'.*yaw.*',
        'gyro': r'.*gyro.*|.*imu.*',
        'voltage': r'.*volt.*|.*battery.*',
        'current': r'.*curr.*|.*amp.*',
        'temperature': r'.*temp.*',
        'servo': r'.*servo.*|.*pwm.*|.*rc_.*',
        'motor': r'.*motor.*',
    }
    
    def __init__(self):
        """Инициализация маппера полей."""
        self.mapping_cache = {}
        
    def detect_source_type(self, columns: List[str]) -> str:
        """
        Определение типа источника данных по именам колонок.
        
        Args:
            columns: Список имён колонок
            
        Returns:
            Тип источника ('simplebgc', 'ardupilot_bin', 'ardupilot_tlog', 'klin_logger', 'unknown')
        """
        columns_lower = [col.lower() for col in columns]
        
        # Проверяем признаки SimpleBGC
        simplebgc_indicators = ['rc_', 'imu_', 'motor_', 'battery_']
        if any(any(indicator in col for col in columns_lower)
               for indicator in simplebgc_indicators):
            return 'simplebgc'
        
        # Проверяем признаки ArduPilot BIN
        bin_indicators = ['att_', 'ctun_', 'imu_', 'bat_', 'aetr_']
        if any(any(indicator in col for col in columns_lower)
               for indicator in bin_indicators):
            return 'ardupilot_bin'
        
        # Проверяем признаки ArduPilot TLOG
        tlog_indicators = ['attitude_', 'sys_', 'servo_output_raw']
        if any(any(indicator in col for col in columns_lower)
               for indicator in tlog_indicators):
            return 'ardupilot_tlog'
        
        # Проверяем признаки Klin Logger
        klin_logger_indicators = ['gimbal_object.', 'klinTracker', 'attack_offset', 'copterState', 'cameraMode']
        if any(any(indicator in col for col in columns_lower)
               for indicator in klin_logger_indicators):
            return 'klin_logger'
        
        return 'unknown'
    
    def map_fields(self, df: pd.DataFrame, 
                  source_type: Optional[str] = None,
                  target_fields: Optional[List[str]] = None) -> pd.DataFrame:
        """
        Маппинг полей DataFrame к стандартным именам.
        
        Args:
            df: Исходный DataFrame
            source_type: Тип источника (если None, определяется автоматически)
            target_fields: Список целевых полей (если None, используются все доступные)
            
        Returns:
            DataFrame с переименованными полями
        """
        if source_type is None:
            source_type = self.detect_source_type(list(df.columns))
        
        logger.info(f"Маппинг полей для источника типа: {source_type}")
        
        # Получаем маппинг для данного типа источника
        source_mapping = self.SOURCE_MAPPINGS.get(source_type, {})
        
        # Создаём новый DataFrame с маппированными полями
        mapped_df = pd.DataFrame()
        
        # Копируем timestamp без изменений
        if 'timestamp' in df.columns:
            mapped_df['timestamp'] = df['timestamp']
        
        # Маппим остальные поля
        for source_field, target_field in source_mapping.items():
            if source_field in df.columns:
                mapped_df[target_field] = df[source_field]
                logger.debug(f"Маппинг: {source_field} -> {target_field}")
        
        # Дополнительно ищем поля по паттернам
        self._map_by_patterns(df, mapped_df, source_type)
        
        # Если заданы целевые поля, оставляем только их
        if target_fields is not None:
            available_fields = set(mapped_df.columns)
            fields_to_keep = ['timestamp'] + [f for f in target_fields if f in available_fields]
            mapped_df = mapped_df[fields_to_keep]
            
            # Добавляем отсутствующие поля как NaN
            for field in target_fields:
                if field not in mapped_df.columns and field != 'timestamp':
                    mapped_df[field] = np.nan
        
        logger.info(f"Маппинг завершён: {len(df.columns)} -> {len(mapped_df.columns)} полей")
        return mapped_df
    
    def _map_by_patterns(self, source_df: pd.DataFrame, 
                        target_df: pd.DataFrame,
                        source_type: str):
        """Дополнительный маппинг полей по паттернам."""
        for target_pattern, pattern_regex in self.FIELD_PATTERNS.items():
            # Ищем поля, соответствующие паттерну
            pattern = re.compile(pattern_regex, re.IGNORECASE)
            matching_fields = [col for col in source_df.columns 
                             if pattern.match(col) and col not in ['timestamp']]
            
            if not matching_fields:
                continue
            
            # Определяем стандартное имя для этого паттерна
            standard_field = self._get_standard_field_for_pattern(target_pattern, source_type)
            if standard_field is None:
                continue
            
            # Если поле уже есть, пропускаем
            if standard_field in target_df.columns:
                continue
            
            # Выбираем наиболее подходящее поле
            best_field = self._select_best_field(matching_fields, target_pattern)
            target_df[standard_field] = source_df[best_field]
            
            logger.debug(f"Маппинг по паттерну: {best_field} -> {standard_field} "
                        f"(паттерн: {target_pattern})")
    
    def _get_standard_field_for_pattern(self, pattern: str, source_type: str) -> Optional[str]:
        """Получение стандартного имени поля для паттерна."""
        # Маппинг паттернов на стандартные поля
        pattern_to_standard = {
            'roll': 'actual_roll',
            'pitch': 'actual_pitch',
            'yaw': 'actual_yaw',
            'gyro': 'gyro_roll_bgc' if 'roll' in pattern else 'gyro_pitch_bgc',
            'voltage': 'voltage',
            'current': 'current',
            'temperature': 'temperature',
            'servo': 'pwm_yaw',
            'motor': 'motor_power_roll',
        }
        
        return pattern_to_standard.get(pattern)
    
    def _select_best_field(self, fields: List[str], pattern: str) -> str:
        """Выбор наиболее подходящего поля из списка."""
        if len(fields) == 1:
            return fields[0]
        
        # Приоритеты для разных типов полей
        priority_keywords = {
            'roll': ['roll', 'att_roll', 'rc_roll'],
            'pitch': ['pitch', 'att_pitch', 'rc_pitch'],
            'yaw': ['yaw', 'att_yaw', 'rc_yaw'],
            'gyro': ['gyro', 'imu'],
            'voltage': ['volt', 'battery'],
            'current': ['curr', 'amp'],
        }
        
        priorities = priority_keywords.get(pattern, [])
        
        for priority in priorities:
            for field in fields:
                if priority in field.lower():
                    return field
        
        # Возвращаем первое поле
        return fields[0]
    
    def get_available_standard_fields(self, df: pd.DataFrame) -> Dict[str, List[str]]:
        """
        Получение списка доступных стандартных полей после маппинга.
        
        Args:
            df: Исходный DataFrame
            
        Returns:
            Словарь с категориями полей
        """
        # Сначала маппим поля
        mapped_df = self.map_fields(df)
        
        # Группируем поля по категориям
        categories = {
            'sau': [],
            'control': [],
            'gimbal': [],
            'tracking': [],
            'power': [],
            'other': []
        }
        
        field_categories = {
            # САУ поля
            'epsilon_raw': 'sau',
            'epsilon_filtered': 'sau',
            'epsilon_dot': 'sau',
            'yawspeed': 'sau',
            'delta_yaw_speed': 'sau',
            'control_signal': 'sau',
            
            # Управление
            'pwm_yaw': 'control',
            'pwm_aileron': 'control',
            'pwm_elevator': 'control',
            'servo_yaw': 'control',
            'servo_roll': 'control',
            'servo_pitch': 'control',
            
            # Подвес
            'actual_yaw': 'gimbal',
            'target_yaw': 'gimbal',
            'actual_pitch': 'gimbal',
            'target_pitch': 'gimbal',
            'actual_roll': 'gimbal',
            'target_roll': 'gimbal',
            'motor_power_pitch': 'gimbal',
            'motor_power_roll': 'gimbal',
            'gyro_pitch_bgc': 'gimbal',
            'gyro_roll_bgc': 'gimbal',
            'gyry_ap': 'gimbal',
            
            # Тракинг
            'target_x': 'tracking',
            'target_y': 'tracking',
            'target_detected': 'tracking',
            'correlation_score': 'tracking',
            'los_angle': 'tracking',
            
            # Питание
            'voltage': 'power',
            'current': 'power',
            'temperature': 'power',
        }
        
        for column in mapped_df.columns:
            if column == 'timestamp':
                continue
            
            category = field_categories.get(column, 'other')
            categories[category].append(column)
        
        return categories
    
    def create_unified_dataframe(self, dataframes: Dict[str, pd.DataFrame],
                               priority_order: List[str] = None) -> pd.DataFrame:
        """
        Создание унифицированного DataFrame из нескольких источников.
        
        Args:
            dataframes: Словарь {имя_источника: DataFrame}
            priority_order: Порядок приоритета источников для разрешения конфликтов
            
        Returns:
            Унифицированный DataFrame
        """
        if not dataframes:
            return pd.DataFrame()
        
        if priority_order is None:
            priority_order = list(dataframes.keys())
        
        # Маппим все DataFrame к стандартным полям
        mapped_dfs = {}
        for name, df in dataframes.items():
            mapped_df = self.map_fields(df)
            mapped_dfs[name] = mapped_df
            logger.info(f"Маппирован {name}: {len(df.columns)} -> {len(mapped_df.columns)} полей")
        
        # Начинаем с DataFrame с наивысшим приоритетом
        unified_df = None
        
        for source_name in priority_order:
            if source_name not in mapped_dfs:
                continue
            
            df = mapped_dfs[source_name]
            
            if unified_df is None:
                unified_df = df.copy()
            else:
                # Объединяем, заполняя пропущенные значения
                unified_df = self._merge_with_priority(unified_df, df, source_name)
        
        if unified_df is None:
            return pd.DataFrame()
        
        # Сортируем по времени
        if 'timestamp' in unified_df.columns:
            unified_df = unified_df.sort_values('timestamp').reset_index(drop=True)
        
        logger.info(f"Создан унифицированный DataFrame: {len(unified_df)} записей, "
                   f"{len(unified_df.columns)} полей")
        
        return unified_df
    
    def _merge_with_priority(self, primary_df: pd.DataFrame,
                           secondary_df: pd.DataFrame,
                           secondary_name: str) -> pd.DataFrame:
        """Объединение DataFrame с приоритетом первичного."""
        if 'timestamp' not in primary_df.columns or 'timestamp' not in secondary_df.columns:
            return primary_df
        
        # Объединяем по timestamp
        merged_df = pd.merge(primary_df, secondary_df, on='timestamp', how='outer', suffixes=('', f'_{secondary_name}'))
        
        # Для конфликтующих полей используем значения из primary_df
        for column in secondary_df.columns:
            if column == 'timestamp':
                continue
            
            conflict_column = f'{column}_{secondary_name}'
            if conflict_column in merged_df.columns:
                # Заполняем пропущенные значения в primary значениями из secondary
                primary_col = column
                if primary_col in merged_df.columns:
                    mask = merged_df[primary_col].isna() & merged_df[conflict_column].notna()
                    merged_df.loc[mask, primary_col] = merged_df.loc[mask, conflict_column]
                
                # Удаляем временную колонку
                merged_df = merged_df.drop(columns=[conflict_column])
        
        return merged_df
    
    def generate_mapping_report(self, dataframes: Dict[str, pd.DataFrame]) -> str:
        """Генерация отчёта о маппинге полей."""
        report_lines = []
        
        report_lines.append("=" * 80)
        report_lines.append("ОТЧЁТ О МАППИНГЕ ПОЛЕЙ")
        report_lines.append(f"Источников: {len(dataframes)}")
        report_lines.append("=" * 80)
        
        for name, df in dataframes.items():
            report_lines.append(f"\n{name.upper()}:")
            report_lines.append("-" * 40)
            
            # Определяем тип источника
            source_type = self.detect_source_type(list(df.columns))
            report_lines.append(f"Тип источника: {source_type}")
            report_lines.append(f"Исходных полей: {len(df.columns)}")
            
            # Маппим поля
            mapped_df = self.map_fields(df, source_type)
            report_lines.append(f"Стандартных полей: {len(mapped_df.columns)}")
            
            # Показываем доступные категории полей
            categories = self.get_available_standard_fields(df)
            for category, fields in categories.items():
                if fields:
                    report_lines.append(f"  {category}: {len(fields)} полей")
                    if len(fields) <= 5:
                        report_lines.append(f"    {', '.join(fields)}")
        
        # Сводка по всем источникам
        report_lines.append("\n" + "=" * 80)
        report_lines.append("СВОДКА ПО ВСЕМ ИСТОЧНИКАМ:")
        report_lines.append("-" * 40)
        
        all_standard_fields = set()
        for name, df in dataframes.items():
            mapped_df = self.map_fields(df)
            all_standard_fields.update(mapped_df.columns)
        
        all_standard_fields.discard('timestamp')
        report_lines.append(f"Всего уникальных стандартных полей: {len(all_standard_fields)}")
        
        if all_standard_fields:
            report_lines.append("\nДоступные стандартные поля:")
            for field in sorted(all_standard_fields):
                description = self.STANDARD_FIELDS.get(field, 'Нет описания')
                report_lines.append(f"  • {field}: {description}")
        
        report_lines.append("\n" + "=" * 80)
        report_lines.append("КОНЕЦ ОТЧЁТА")
        report_lines.append("=" * 80)
        
        return "\n".join(report_lines)