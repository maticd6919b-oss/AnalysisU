"""
Маппинг полей между разными форматами логов с использованием конфигурационной системы и accurate_variable_mapping_v3.

Версия 3.0: Интеграция с accurate_variable_mapping_v3 для KlinLogAdapter.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Any, Optional, Set, Tuple
import logging
import re
import yaml

from gimbal_analyze.config import get_data_sources_config, get_config_manager

logger = logging.getLogger(__name__)


class FieldMapperV3:
    """Маппинг полей с поддержкой accurate_variable_mapping_v3 для KlinLogAdapter.

    Наследование от FieldMapperV2 разорвано (2026-07-06).
    Инициализация config/mapping_cache/standard_fields инлайн.
    """

    def __init__(self, config_path: Optional[str] = None):
        """
        Инициализация маппера полей V3.

        Args:
            config_path: Путь к файлу конфигурации источников данных
        """
        self.config = get_data_sources_config(config_path)
        self.mapping_cache = {}
        self._build_standard_fields()
        self._config_manager = get_config_manager()
        self._field_mapper_config = self._load_field_mapper_config(config_path)
        self.field_mapper_display_metadata: Dict[str, Dict[str, Any]] = {}
        self.field_mapper_level_fields: Dict[str, List[str]] = {}
        self.field_mapper_calculated_fields: Dict[str, Dict[str, Any]] = {}

        self._build_klin_log_mapping()
        self._build_klin_log_calculated_fields()

    def _build_standard_fields(self) -> None:
        """Построение словаря стандартных полей из конфигурации."""
        self.standard_fields: Dict[str, Dict[str, Any]] = {}
        for _source_name, source_config in self.config.get_sources().items():
            field_mapping = source_config.get('field_mapping', {})
            for _source_field, target_field in field_mapping.items():
                if target_field not in self.standard_fields:
                    self.standard_fields[target_field] = {
                        'description': self._get_field_description(target_field),
                        'sources': [],
                    }
                self.standard_fields[target_field]['sources'].append(_source_name)

    def _get_field_description(self, field_name: str) -> str:
        """Получение описания поля."""
        descriptions = {
            'target_x': 'Целевая координата X (пиксели)',
            'target_y': 'Целевая координата Y (пиксели)',
            'actual_x': 'Фактическая координата X (пиксели)',
            'actual_y': 'Фактическая координата Y (пиксели)',
            'tracking_status': 'Статус трекинга (0=потерян, 1=активен)',
            'target_angle': 'Целевой угол (градусы)',
            'actual_angle': 'Фактический угол (градусы)',
            'control_signal': 'Сигнал управления PWM',
            'gyro_roll': 'Угловая скорость по крену (град/с)',
            'gyro_pitch': 'Угловая скорость по тангажу (град/с)',
            'gyro_yaw': 'Угловая скорость по рысканью (град/с)',
            'accel_x': 'Ускорение по оси X (g)',
            'accel_y': 'Ускорение по оси Y (g)',
            'accel_z': 'Ускорение по оси Z (g)',
            'system_error': 'Код системной ошибки',
            'system_state': 'Код состояния системы',
            'adaptive_gain': 'Коэффициент адаптивного управления',
            'timestamp': 'Временная метка',
            'voltage': 'Напряжение',
            'current': 'Ток',
            'temperature': 'Температура',
        }
        return descriptions.get(field_name, field_name)

    def _load_field_mapper_config(self, config_path: Optional[str] = None) -> Dict[str, Any]:
        """Загружает YAML-конфиг маппинга полей KlinLog."""
        try:
            if config_path:
                config = self._config_manager.load_config('field_mapper_klinlog', config_path, use_cache=False)
                if config:
                    return config
            config = self._config_manager.load_config('field_mapper_klinlog')
            if config:
                return config
        except Exception as exc:
            logger.warning("Не удалось загрузить конфиг field_mapper_klinlog: %s", exc)
        return {}

    def _build_reverse_mapping(self, mapping: Dict[str, str]) -> Dict[str, str]:
        """Построить reverse-маппинг, не затирая канонический raw-ключ алиасами."""
        reverse: Dict[str, str] = {}
        for raw_name, standard_name in mapping.items():
            reverse.setdefault(standard_name, raw_name)
        return reverse

    def _build_klin_log_mapping(self) -> None:
        """Построение маппинга полей KlinLog на основе конфигурации или fallback-хардкода."""
        config = self._field_mapper_config or {}
        raw_to_standard = config.get('raw_to_standard', {}) if isinstance(config, dict) else {}
        identity_fields = config.get('identity_fields', []) if isinstance(config, dict) else []
        calculated_fields = config.get('calculated_fields', {}) if isinstance(config, dict) else {}
        self.field_mapper_display_metadata = config.get('display_metadata', {}) if isinstance(config, dict) else {}
        self.field_mapper_level_fields = config.get('level_fields', {}) if isinstance(config, dict) else {}
        self.field_mapper_calculated_fields = calculated_fields if isinstance(calculated_fields, dict) else {}
        if raw_to_standard:
            self.klin_log_mapping = dict(raw_to_standard)
            for field in identity_fields:
                self.klin_log_mapping.setdefault(field, field)
            for field in self.field_mapper_calculated_fields.keys():
                self.klin_log_mapping.setdefault(field, field)
            for field in self.field_mapper_display_metadata.keys():
                self.klin_log_mapping.setdefault(field, field)
            for fields in self.field_mapper_level_fields.values():
                if isinstance(fields, list):
                    for field in fields:
                        self.klin_log_mapping.setdefault(field, field)
            self.reverse_klin_log_mapping = self._build_reverse_mapping(self.klin_log_mapping)
            return

        # Fallback: загрузка из unified YAML (klin_log_mapping.yaml)
        self.klin_log_mapping = self._load_klin_log_mapping_from_yaml()
        self.reverse_klin_log_mapping = {v: k for k, v in self.klin_log_mapping.items()}

    def _load_klin_log_mapping_from_yaml(self) -> Dict[str, str]:
        """Загружает маппинг из unified YAML или возвращает минимальный identity-маппинг."""
        cfg = self._load_scaling_config()
        renames = cfg.get("renames", {})
        identity = cfg.get("identity", [])
        result = dict(renames)
        for field in identity:
            result.setdefault(field, field)
        if not result:
            logger.warning("Не удалось загрузить klin_log_mapping из YAML, используется пустой маппинг")
        else:
            logger.info("KlinLog маппинг загружен из unified YAML: %d renames + %d identity", len(renames), len(identity))
        return result
        
    def _build_klin_log_calculated_fields(self) -> None:
        """Построение списка расчётных полей для KlinLog."""
        if self.field_mapper_calculated_fields:
            self.klin_log_calculated_fields = list(self.field_mapper_calculated_fields.keys())
            return
        self.klin_log_calculated_fields = [
            'error_yaw_raw', 'error_pitch_raw',
            'filter_effectiveness_yaw', 'filter_effectiveness_pitch',
            'forcing_total', 'forcing_ratio_yaw', 'forcing_ratio_pitch',
            'control_effort_roll', 'control_effort_pitch', 'control_effort_yaw',
            'raw_error_roll', 'raw_error_pitch', 'raw_error_yaw',
            'filter_efficiency_roll', 'filter_efficiency_pitch', 'filter_efficiency_yaw',
            'total_forcing_roll', 'total_forcing_pitch', 'total_forcing_yaw',
        ]
        
    def detect_source_type(self, columns: List[str]) -> str:
        """
        Определение типа источника данных по именам колонок.
        Переопределено для добавления типа 'klin_log'.
        """
        columns_lower = [col.lower() for col in columns]
        config = self._field_mapper_config or {}
        raw_to_standard = config.get('raw_to_standard', {}) if isinstance(config, dict) else {}
        pattern_sources = list(raw_to_standard.keys()) if raw_to_standard else []
        if not pattern_sources:
            pattern_sources = [
                'sau_', 'acc_data_', 'gyro_data_', 'imu_angle_', 'frame_imu_angle_',
                'target_angle_', 'tracker_offset_', 'att_state', 'trs_state',
                'message_id', 'message_name', 'rc_roll', 'rc_pitch', 'rc_yaw', 'rc_cmd',
                'ext_fc_', 'cycle_time', 'i2c_error_count', 'error_code', 'bat_level',
                'rt_data_flags', 'cur_imu', 'cur_profile', 'motor_power_', 'frame_cam_angle_',
                'balance_error_', 'current', 'mag_data_', 'imu_temperature', 'frame_temperature',
                'imu_g_err', 'imu_h_err', 'motor_out_', 'calib_mode', 'can_imu_ext_sens_err',
                'actual_angle_', 'ground_distance_target', 'uav_roll', 'uav_pitch', 'uav_yaw',
                'uav_roll_speed', 'uav_pitch_speed', 'uav_yaw_speed', 'uav_airspeed', 'uav_alt',
                'yaw_control_angle', 'pitch_control_angle', 'yaw_control_speed', 'pitch_control_speed',
                'click_pitch_angle', 'click_yaw_angle', 'frc_stretcher', 'frc_integral',
                'integral_k', 'frc_sum', 'prop_k', 'frc_prop', 'roll_pid_angle',
                'roll_output_angle', 'roll_pwm', 'pitch_pwm', 'gas_pwm', 'yaw_pwm',
                'target_angle', 'pitch_output_angle', 'epsilon_raw_', 'epsilon_dot_', 'pwm_',
                'actual_', 'frame_', 'target_', 'pid_', 'error_', 'filtered_', 'forcing_', 'control_'
            ]
        for pattern in pattern_sources:
            if any(pattern.lower() in col.lower() for col in columns_lower):
                return 'klin_log'
        return self._detect_source_type_fallback(columns)

    def _detect_source_type_fallback(self, columns: List[str]) -> str:
        """Fallback-определение типа источника по паттернам (ранее из FieldMapperV2)."""
        columns_lower = [col.lower() for col in columns]
        source_patterns = {
            'klin_logger': ['gimbal_object.', 'klinTracker', 'attack_offset', 'copterState', 'cameraMode'],
            'simplebgc': ['rc_', 'imu_', 'motor_', 'battery_'],
            'ardupilot_bin': ['att_', 'ctun_', 'imu_', 'bat_', 'aetr_'],
            'ardupilot_tlog': ['attitude_', 'sys_', 'servo_output_raw'],
            'csv': ['.csv'],
            'mock': ['mock_', 'test_'],
        }
        for source_type, patterns in source_patterns.items():
            for pattern in patterns:
                if any(pattern in col for col in columns_lower):
                    return source_type
        return 'unknown'
    
    def map_fields(self, df: pd.DataFrame,
                  source_type: Optional[str] = None,
                  target_fields: Optional[List[str]] = None) -> pd.DataFrame:
        """
        Маппинг полей DataFrame к стандартным именам.
        Переопределено для обработки источника 'klin_log'.
        """
        if source_type is None:
            source_type = self.detect_source_type(list(df.columns))

        if self._looks_already_canonical(df):
            logger.info("Данные уже находятся в каноническом виде; повторный маппинг не применяется.")
            return df.copy()
        
        logger.info(f"Маппинг полей для источника типа: {source_type}")
        
        # Для KlinLog используем специальный маппинг
        if source_type == 'klin_log':
            return self._map_klin_log_fields(df, target_fields)
        
        # Для остальных источников используем fallback-маппинг
        return self._map_fields_fallback(df, source_type, target_fields)

    def _map_fields_fallback(self, df: pd.DataFrame,
                             source_type: str,
                             target_fields: Optional[List[str]] = None) -> pd.DataFrame:
        """Fallback-маппинг полей (ранее FieldMapperV2.map_fields)."""
        source_config = self.config.get_source_config(source_type)
        if source_config is None:
            logger.warning("Конфигурация для источника %s не найдена", source_type)
            return df
        field_mapping = source_config.get('field_mapping', {})
        mapped_df = pd.DataFrame()
        if 'timestamp' in df.columns:
            mapped_df['timestamp'] = df['timestamp']
        for source_field, target_field in field_mapping.items():
            if source_field in df.columns:
                mapped_df[target_field] = df[source_field]
                logger.debug("Маппинг: %s -> %s", source_field, target_field)
        self._map_by_patterns(df, mapped_df, source_type)
        if target_fields is not None:
            available_fields = set(mapped_df.columns)
            fields_to_keep = ['timestamp'] + [f for f in target_fields if f in available_fields]
            mapped_df = mapped_df[fields_to_keep]
            for field in target_fields:
                if field not in mapped_df.columns and field != 'timestamp':
                    mapped_df[field] = np.nan
        logger.info("Маппинг завершён: %s -> %s полей", len(df.columns), len(mapped_df.columns))
        return mapped_df

    def _map_by_patterns(self, source_df: pd.DataFrame, target_df: pd.DataFrame, source_type: str):
        """Дополнительный маппинг полей по паттернам (ранее FieldMapperV2)."""
        field_patterns = {
            'roll': r'.*roll.*',
            'pitch': r'.*pitch.*',
            'yaw': r'.*yaw.*',
            'gyro': r'.*gyro.*|.*imu.*',
            'accel': r'.*accel.*|.*acc.*',
            'voltage': r'.*volt.*|.*battery.*',
            'current': r'.*curr.*|.*amp.*',
            'temperature': r'.*temp.*',
            'servo': r'.*servo.*|.*pwm.*|.*rc_.*',
            'motor': r'.*motor.*',
            'error': r'.*error.*|.*err.*',
            'state': r'.*state.*|.*status.*',
        }
        pattern_to_standard = {
            'roll': 'actual_roll', 'pitch': 'actual_pitch', 'yaw': 'actual_yaw',
            'gyro': 'gyro_roll', 'accel': 'accel_x', 'voltage': 'voltage',
            'current': 'current', 'temperature': 'temperature',
            'servo': 'control_signal', 'motor': 'control_signal',
            'error': 'system_error', 'state': 'system_state',
        }
        for pattern_name, pattern_regex in field_patterns.items():
            pattern = re.compile(pattern_regex, re.IGNORECASE)
            matching_fields = [col for col in source_df.columns
                              if pattern.match(col) and col not in ['timestamp']]
            if not matching_fields:
                continue
            standard_field = pattern_to_standard.get(pattern_name)
            if standard_field is None or standard_field in target_df.columns:
                continue
            best_field = matching_fields[0]
            for priority in {
                'roll': ['roll', 'att_roll', 'rc_roll'],
                'pitch': ['pitch', 'att_pitch', 'rc_pitch'],
                'yaw': ['yaw', 'att_yaw', 'rc_yaw'],
            }.get(pattern_name, []):
                for field in matching_fields:
                    if priority in field.lower():
                        best_field = field
                        break
            target_df[standard_field] = source_df[best_field]
            logger.debug("Маппинг по паттерну: %s -> %s (паттерн: %s)", best_field, standard_field, pattern_name)
    
    def _map_klin_log_fields(self, df: pd.DataFrame,
                            target_fields: Optional[List[str]] = None) -> pd.DataFrame:
        """Маппинг полей KlinLog: rename → scale → unmapped pass-through.

        Не перезаписывает уже существующие целевые поля (процессор мог их создать).
        """
        # Строим rename-словарь: только если target ещё НЕ существует
        rename_mapping = {}
        for source_field, target_field in self.klin_log_mapping.items():
            if source_field in df.columns and source_field != target_field:
                if target_field not in df.columns:
                    rename_mapping[source_field] = target_field

        mapped_df = df.rename(columns=rename_mapping, errors='ignore')
        if rename_mapping:
            logger.debug("KlinLog rename: %d полей", len(rename_mapping))

        # Дополнительные расчетные поля
        self._add_calculated_fields(df, mapped_df)

        # Масштабирование (Simple BGC raw → физические единицы)
        mapped_df = self._apply_klinlog_scaling(mapped_df)

        # Если заданы целевые поля, оставляем только их
        if target_fields is not None:
            available_fields = set(mapped_df.columns)
            fields_to_keep = ['timestamp'] + [f for f in target_fields if f in available_fields]
            mapped_df = mapped_df[fields_to_keep]

            for field in target_fields:
                if field not in mapped_df.columns and field != 'timestamp':
                    mapped_df[field] = np.nan

        logger.info("KlinLog маппинг завершён: %d -> %d полей", len(df.columns), len(mapped_df.columns))
        return mapped_df

    def map_for_level(self, level: str, df: pd.DataFrame) -> pd.DataFrame:
        """Фильтрация данных для конкретного уровня анализа.

        Только фильтрация строк по message_id. Rename+scale уже выполнены
        в _prepare_data через _map_klin_log_fields. Повторное масштабирование
        не применяется (избегаем double-scaling).
        """
        cfg = self._load_scaling_config()
        levels = cfg.get("levels", {})
        level_config = levels.get(level, {})
        if not level_config:
            return df

        message_ids = level_config.get("message_ids", [])
        if not message_ids or "message_id" not in df.columns:
            return df

        filtered = df[df["message_id"].isin(message_ids)].copy()
        if len(filtered) == 0:
            logger.warning("Уровень %s: 0 строк после фильтрации", level)
            return df

        logger.info("Уровень %s: отфильтровано %d/%d строк", level, len(filtered), len(df))
        return filtered

    # --- Scaling support (consolidated from KlinLogFieldMapper v2) ---

    def _load_scaling_config(self) -> Dict[str, Any]:
        """Загружает unified YAML-конфиг масштабирования."""
        from pathlib import Path
        config_path = Path(__file__).resolve().parent / "config" / "klin_log_mapping.yaml"
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except Exception as exc:
            logger.warning("Не удалось загрузить scaling config %s: %s", config_path, exc)
            return {}

    def _build_field_to_scale_factor(self) -> Dict[str, float]:
        """Строит словарь field_name → scale_factor из unified YAML."""
        cfg = self._load_scaling_config()
        scale_factors = cfg.get("scale_factors", {})
        scaling_rules = cfg.get("scaling", {})

        field_to_scale: Dict[str, float] = {}
        for scale_type, field_list in scaling_rules.items():
            factor = float(scale_factors.get(scale_type, 1.0))
            for field in field_list:
                field_to_scale[field] = factor

        # Также добавляем для переименованных полей (target names)
        renames = cfg.get("renames", {})
        for source_field, target_field in renames.items():
            if source_field in field_to_scale:
                field_to_scale[target_field] = field_to_scale[source_field]

        return field_to_scale

    def _apply_klinlog_scaling(self, df: pd.DataFrame) -> pd.DataFrame:
        """Применяет масштабирование полей согласно unified YAML-конфигу."""
        field_to_scale = self._build_field_to_scale_factor()
        if not field_to_scale:
            return df

        scaled_df = df.copy()
        scaled_count = 0
        for field in scaled_df.columns:
            factor = field_to_scale.get(field, 1.0)
            if factor == 1.0:
                continue
            try:
                scaled_df[field] = scaled_df[field].astype(float) * factor
                scaled_count += 1
            except (ValueError, TypeError):
                pass

        if scaled_count > 0:
            logger.info("Масштабировано %d полей", scaled_count)
        return scaled_df
    
    def _looks_already_canonical(self, df: pd.DataFrame) -> bool:
        """Определяет, что DataFrame уже находится в каноническом виде после нормализации."""
        if df.empty:
            return False

        columns = {str(col).lower() for col in df.columns}
        raw_markers = {
            'imu_angle_', 'target_angle_', 'gyro_data_', 'acc_data_', 'mag_data_',
            'sau_', '_raw_clean', '_scaled_clean', 'message_id', 'message_name'
        }
        if any(any(marker in col for marker in raw_markers) for col in columns):
            return False

        canonical_markers = {
            'timestamp', 'att_state', 'trs_status', 'error_yaw_raw', 'error_pitch_raw',
            'tracker_offset_x_deg', 'tracker_offset_y_deg', 'target_yaw', 'target_pitch',
            'target_roll', 'sbgc_actual_yaw', 'sbgc_actual_pitch', 'sbgc_actual_roll', 'pwm_roll', 'pwm_pitch',
            'pwm_yaw', 'pwm_throttle', 'forcing_sum', 'forcing_proportional', 'forcing_derivative',
        }
        return len(columns.intersection(canonical_markers)) >= 6

    def _resolve_source_column(self, source_expr: Optional[str]) -> Optional[str]:
        """Преобразовать конфигурационное source-выражение в реальную колонку DataFrame."""
        if not source_expr:
            return None
        candidate = str(source_expr).split('.')[-1].strip()
        return candidate or None

    def _apply_configured_calculated_field(self,
                                           target_df: pd.DataFrame,
                                           field_name: str,
                                           definition: Dict[str, Any],
                                           source_df: pd.DataFrame) -> None:
        """Применить одно расчётное поле из YAML-конфига."""
        source_expr = definition.get('source')
        fallback_expr = definition.get('fallback')
        source_column = self._resolve_source_column(source_expr)
        fallback_column = self._resolve_source_column(fallback_expr)

        if field_name in {'error_yaw_raw', 'error_pitch_raw'}:
            if source_column and source_column in source_df.columns:
                target_df[field_name] = source_df[source_column]
                return
            if fallback_column and fallback_column in source_df.columns:
                target_df[field_name] = source_df[fallback_column]
                return

        formula = definition.get('formula')
        if formula == 'forcing_sum + forcing_proportional + forcing_derivative':
            if all(field in target_df.columns for field in ['forcing_sum', 'forcing_proportional', 'forcing_derivative']):
                target_df[field_name] = (
                    target_df['forcing_sum'] + target_df['forcing_proportional'] + target_df['forcing_derivative']
                )
            return

        if formula == 'forcing_total / yaw_control_angle':
            if 'forcing_total' in target_df.columns and 'yaw_control_angle' in target_df.columns:
                target_df[field_name] = 0.0
                mask = target_df['yaw_control_angle'] != 0
                target_df.loc[mask, field_name] = (
                    target_df.loc[mask, 'forcing_total'] / target_df.loc[mask, 'yaw_control_angle']
                )
            return

        if formula == 'forcing_total / pitch_control_angle':
            if 'forcing_total' in target_df.columns and 'pitch_control_angle' in target_df.columns:
                target_df[field_name] = 0.0
                mask = target_df['pitch_control_angle'] != 0
                target_df.loc[mask, field_name] = (
                    target_df.loc[mask, 'forcing_total'] / target_df.loc[mask, 'pitch_control_angle']
                )
            return

        if formula == 'target_yaw - sbgc_actual_yaw' and 'target_yaw' in target_df.columns and 'sbgc_actual_yaw' in target_df.columns:
            target_df[field_name] = target_df['target_yaw'] - target_df['sbgc_actual_yaw']
            return

        if formula == 'target_pitch - sbgc_actual_pitch' and 'target_pitch' in target_df.columns and 'sbgc_actual_pitch' in target_df.columns:
            target_df[field_name] = target_df['target_pitch'] - target_df['sbgc_actual_pitch']
            return

        if formula == 'target_roll - sbgc_actual_roll' and 'target_roll' in target_df.columns and 'sbgc_actual_roll' in target_df.columns:
            target_df[field_name] = target_df['target_roll'] - target_df['sbgc_actual_roll']
            return

    def _add_calculated_fields(self, source_df: pd.DataFrame, target_df: pd.DataFrame):
        """Добавление расчетных полей на основе конфигурации."""
        # tracker_offset_x/y уже в градусах, поэтому они уже являются сырыми ошибками
        # Но у нас есть отдельные поля target_angle_yaw/pitch из KLIN_DELTA_ANGLES
        # которые являются настоящими ошибками слежения
        
        # Сначала применяем поля, заданные в YAML.
        for field_name, definition in self.field_mapper_calculated_fields.items():
            if isinstance(definition, dict):
                self._apply_configured_calculated_field(target_df, field_name, definition, source_df)
        
        # Если есть target_angle_yaw/pitch, используем их как сырые ошибки, если YAML не дал значения.
        if 'error_yaw_raw' not in target_df.columns:
            if 'target_angle_yaw' in source_df.columns and 'target_angle_pitch' in source_df.columns:
                target_df['error_yaw_raw'] = source_df['target_angle_yaw']
                target_df['error_pitch_raw'] = source_df['target_angle_pitch']
                logger.debug("Использованы ошибки слежения из KLIN_DELTA_ANGLES")
            elif 'tracker_offset_x' in source_df.columns and 'tracker_offset_y' in source_df.columns:
                target_df['error_yaw_raw'] = source_df['tracker_offset_x']
                target_df['error_pitch_raw'] = source_df['tracker_offset_y']
                logger.debug("Использованы tracker_offset_x/y как сырые ошибки (градусы)")
        
        forcing_fields = ['forcing_sum', 'forcing_proportional', 'forcing_derivative']
        if 'forcing_total' not in target_df.columns and all(field in target_df.columns for field in forcing_fields):
            target_df['forcing_total'] = (
                target_df['forcing_sum'] + target_df['forcing_proportional'] + target_df['forcing_derivative']
            )
            logger.debug("Рассчитан суммарный форсинг")
        
        if 'forcing_ratio_yaw' not in target_df.columns and 'forcing_total' in target_df.columns and 'yaw_control_angle' in target_df.columns:
            mask = target_df['yaw_control_angle'] != 0
            target_df['forcing_ratio_yaw'] = 0
            target_df.loc[mask, 'forcing_ratio_yaw'] = (
                target_df.loc[mask, 'forcing_total'] / target_df.loc[mask, 'yaw_control_angle']
            )
            if 'pitch_control_angle' in target_df.columns:
                mask = target_df['pitch_control_angle'] != 0
                target_df['forcing_ratio_pitch'] = 0
                target_df.loc[mask, 'forcing_ratio_pitch'] = (
                    target_df.loc[mask, 'forcing_total'] / target_df.loc[mask, 'pitch_control_angle']
                )
            logger.debug("Рассчитано отношение форсинга к управляющему углу")
        
        if 'tracking_error_yaw' not in target_df.columns and 'target_yaw' in target_df.columns and 'sbgc_actual_yaw' in target_df.columns:
            target_df['tracking_error_yaw'] = target_df['target_yaw'] - target_df['sbgc_actual_yaw']
        
        if 'tracking_error_pitch' not in target_df.columns and 'target_pitch' in target_df.columns and 'sbgc_actual_pitch' in target_df.columns:
            target_df['tracking_error_pitch'] = target_df['target_pitch'] - target_df['sbgc_actual_pitch']
        
        if 'tracking_error_roll' not in target_df.columns and 'target_roll' in target_df.columns and 'sbgc_actual_roll' in target_df.columns:
            target_df['tracking_error_roll'] = target_df['target_roll'] - target_df['sbgc_actual_roll']
    
    def get_available_standard_fields(self, df: pd.DataFrame) -> Dict[str, List[str]]:
        """
        Получение списка доступных стандартных полей после маппинга.
        Переопределено для добавления категорий accurate_variable_mapping_v3.
        """
        mapped_df = self.map_fields(df)
        level_fields = self.field_mapper_level_fields
        if level_fields:
            categories: Dict[str, List[str]] = {}
            for category, fields in level_fields.items():
                if isinstance(fields, list):
                    categories[category] = [field for field in fields if field in mapped_df.columns]
            categories.setdefault('other', [])
            return categories

        categories = {
            'l1_tracking': [],
            'l2_filtering': [],
            'l3_pid': [],
            'l4_forcing': [],
            'l5_adaptation': [],
            'l6_diagnostic': [],
            'sensors': [],
            'system': [],
            'other': []
        }
        for column in mapped_df.columns:
            if column == 'timestamp':
                continue
            if any(keyword in column for keyword in ['error_', 'target_', 'tracking', 'actual_']):
                if 'raw' in column:
                    categories['l1_tracking'].append(column)
                elif 'filtered' in column:
                    categories['l2_filtering'].append(column)
                else:
                    categories['l1_tracking'].append(column)
            elif any(keyword in column for keyword in ['filter_effectiveness', 'speed']):
                categories['l2_filtering'].append(column)
            elif 'pid_' in column:
                categories['l3_pid'].append(column)
            elif 'forcing_' in column:
                categories['l4_forcing'].append(column)
            elif any(keyword in column for keyword in ['adaptive_', 'coeff_']):
                categories['l5_adaptation'].append(column)
            elif any(keyword in column for keyword in ['attack_', 'diagnostic', 'final_']):
                categories['l6_diagnostic'].append(column)
            elif any(keyword in column for keyword in ['gyro_', 'accel_', 'imu_', 'yawspeed', 'pitchspeed']):
                categories['sensors'].append(column)
            elif any(keyword in column for keyword in ['system_', 'error', 'state', 'status']):
                categories['system'].append(column)
            else:
                categories['other'].append(column)
        return categories
    
    def generate_klin_log_report(self, df: pd.DataFrame) -> str:
        """Генерация отчёта о маппинге полей KlinLog."""
        report_lines = []
        
        report_lines.append("=" * 80)
        report_lines.append("ОТЧЁТ О МАППИНГЕ ПОЛЕЙ KLINLOG (accurate_variable_mapping_v3)")
        report_lines.append(f"Исходных полей: {len(df.columns)}")
        report_lines.append("=" * 80)
        
        # Маппим поля
        mapped_df = self.map_fields(df)
        report_lines.append(f"Стандартных полей: {len(mapped_df.columns)}")
        
        # Показываем маппинг
        report_lines.append("\nДЕТАЛЬНЫЙ МАППИНГ:")
        report_lines.append("-" * 40)
        
        for source_field in df.columns:
            if source_field in self.klin_log_mapping:
                target_field = self.klin_log_mapping[source_field]
                report_lines.append(f"  {source_field} → {target_field}")
            else:
                report_lines.append(f"  {source_field} → (не маппится)")
        
        # Показываем доступные категории полей
        categories = self.get_available_standard_fields(df)
        report_lines.append("\nКАТЕГОРИИ ПОЛЕЙ:")
        report_lines.append("-" * 40)
        
        for category, fields in categories.items():
            if fields:
                report_lines.append(f"  {category}: {len(fields)} полей")
                if len(fields) <= 5:
                    report_lines.append(f"    {', '.join(fields)}")
        
        # Расчетные поля
        report_lines.append("\nРАСЧЕТНЫЕ ПОЛЯ:")
        report_lines.append("-" * 40)
        
        calculated = ['error_yaw_raw', 'error_pitch_raw', 'filter_effectiveness_yaw',
                     'filter_effectiveness_pitch', 'forcing_total', 'forcing_ratio_yaw',
                     'forcing_ratio_pitch']
        
        for field in calculated:
            if field in mapped_df.columns:
                report_lines.append(f"  {field}: рассчитано")
            else:
                report_lines.append(f"  {field}: недоступно (не хватает исходных данных)")
        
        report_lines.append("\n" + "=" * 80)
        report_lines.append("КОНЕЦ ОТЧЁТА")
        report_lines.append("=" * 80)
        
        return "\n".join(report_lines)