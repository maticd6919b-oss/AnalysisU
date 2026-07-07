"""
Исправленный адаптер V3R, использующий только raw_clean данные и переименовывающий их в обычные имена.
"""
import pandas as pd
import numpy as np
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import logging

from ...parsers.klin_log_parser_v4 import KlinLogParserV4, ParserOptions
from ..base_adapter import DataAdapter

logger = logging.getLogger(__name__)


class KlinLogAdapterV3R(DataAdapter):
    """
    Адаптер V3R Fixed: использует только raw_clean данные, переименовывает их в обычные имена.
    """
    def __init__(self, messages_xml_path: Optional[str] = None):
        super().__init__()
        self.metadata = {
            'format': 'KlinLog',
            'description': 'Бинарные логи САУ Клин с улучшенным парсингом (версия 3.R Fixed)',
            'version': '3.R-fixed',
            'supports_confidence': True
        }
        self.messages_xml_path = messages_xml_path
        self.parser: Optional[KlinLogParserV4] = None
        self.options = ParserOptions(
            fill_strategy="interp",
            zero_as_missing=True,
            zero_as_missing_columns=None,
            resample_dt_s=0.02,
            align_method="nearest",
            align_tolerance_ms=50,
            keep_raw_columns=True,
            add_gap_flags=True,
            apply_scaling=False,  # ОТКЛЮЧЕНО: масштабирование будет применено позже в валидаторе
            spike_threshold=3.5,
            spike_columns=None
        )
        
        if messages_xml_path and Path(messages_xml_path).exists():
            self._initialize_parser(messages_xml_path)
    
    def _find_messages_xml(self, filepath: str) -> str:
        """Поиск файла messages.xml."""
        log_path = Path(filepath)
        
        if self.messages_xml_path and Path(self.messages_xml_path).exists():
            return self.messages_xml_path
        
        possible_locations = [
            log_path.parent / "messages.xml",
            log_path.parent.parent / "messages.xml",
            Path(__file__).parent.parent.parent / "config" / "custom_log_config" / "messages.xml",
            Path(__file__).parent.parent.parent.parent / "parser_klin" / "messages.xml",
        ]
        
        for xml_path in possible_locations:
            if xml_path.exists():
                logger.info(f"Найден messages.xml: {xml_path}")
                return str(xml_path)
        
        raise FileNotFoundError(f"Не найден файл messages.xml")
    
    def _find_scaling_factors(self, xml_path: str) -> Optional[str]:
        """Поиск файла scaling_factors.json (не используется, но оставлен для совместимости)."""
        xml_dir = Path(xml_path).parent
        possible_paths = [
            xml_dir / "scaling_factors.json",
            xml_dir.parent / "scaling_factors.json",
            Path(__file__).parent.parent.parent.parent / "parser_klin" / "scaling_factors.json",
        ]
        for path in possible_paths:
            if path.exists():
                logger.info(f"Найден scaling_factors.json: {path} (но не используется)")
                return None  # возвращаем None, чтобы парсер не применял масштабирование
        logger.warning("Файл scaling_factors.json не найден, масштабирование не будет применено")
        return None
    
    def _find_field_scaling_mapping(self, xml_path: str) -> Optional[str]:
        """Поиск файла field_scaling_mapping.json (не используется)."""
        xml_dir = Path(xml_path).parent
        possible_paths = [
            xml_dir / "field_scaling_mapping.json",
            xml_dir.parent / "field_scaling_mapping.json",
            Path(__file__).parent.parent.parent.parent / "parser_klin" / "field_scaling_mapping.json",
        ]
        for path in possible_paths:
            if path.exists():
                logger.info(f"Найден field_scaling_mapping.json: {path} (но не используется)")
                return None
        logger.warning("Файл field_scaling_mapping.json не найден, масштабирование не будет применено")
        return None
    
    def _initialize_parser(self, xml_path: str):
        """Инициализирует парсер V4 с отключённым масштабированием."""
        try:
            # Не передаём scaling_factors_path и field_scaling_mapping_path, чтобы парсер не применял масштабирование
            self.parser = KlinLogParserV4(
                log_path="",  # временно
                xml_path=xml_path,
                scaling_factors_path=None,  # не используем
                field_scaling_mapping_path=None,  # не используем
                options=self.options,
                logger=logger
            )
            logger.info(f"Парсер V4 инициализирован с {xml_path} (масштабирование отключено)")
        except Exception as e:
            logger.error(f"Ошибка инициализации парсера V4: {e}")
            raise
    
    def load(self, filepath: str) -> pd.DataFrame:
        """
        Загрузка бинарного лога, фильтрация только raw_clean колонок и переименование.
        """
        abs_filepath = str(Path(filepath).resolve())
        
        try:
            xml_path = self._find_messages_xml(abs_filepath)
        except FileNotFoundError as e:
            logger.error(f"Не найден messages.xml: {e}")
            return self._create_test_data()
        
        if self.parser is None:
            self._initialize_parser(xml_path)
        
        try:
            # Обновляем путь к логу в парсере
            self.parser.log_path = Path(abs_filepath)
            
            # Строим wide DataFrame
            wide_df = self.parser.build_wide_dataframe()
            
            if wide_df.empty:
                logger.warning(f"Файл {abs_filepath} пуст после парсинга")
                return self._create_test_data()
            
            logger.info(f"Загружено {len(wide_df)} записей с улучшенным парсингом")
            logger.info(f"Колонок до фильтрации: {len(wide_df.columns)}")
            
            # 1. Оставляем только колонки, оканчивающиеся на '_raw_clean' (и timestamp)
            raw_clean_cols = [c for c in wide_df.columns if c.endswith('_raw_clean')]
            # Для latch-like полей дополнительно сохраняем канонические колонки и clean-колонки из scaled-ветки.
            # После parser-level нормализации здесь важно не потерять attack_state и симметричные
            # поля сопровождения, которые downstream-слой использует как canonical contract.
            latch_like_fields = {'attack_state', 'tracking_status', 'tracker_state'}
            latch_like_cols = []
            for field in latch_like_fields:
                latch_like_cols.extend([
                    field,
                    f'{field}_raw',
                    f'{field}_raw_clean',
                    f'{field}_scaled',
                    f'{field}_scaled_clean',
                ])
            latch_like_cols = [c for c in wide_df.columns if c in latch_like_cols]
            # Также оставляем timestamp (есть колонка 'timestamp' и 'timestamp_ns')
            time_cols = [c for c in wide_df.columns if c in ['timestamp', 'timestamp_ns']]
            selected_cols = time_cols + raw_clean_cols + latch_like_cols
            selected_cols = list(dict.fromkeys(selected_cols))

            if not raw_clean_cols and not latch_like_cols:
                logger.warning("Нет колонок с суффиксами '_raw_clean' или latch-like clean-колонок. Используем все колонки.")
                selected_cols = list(wide_df.columns)

            filtered_df = wide_df[selected_cols].copy()

            # 2. Переименовываем колонки: удаляем суффиксы '_raw_clean', '_scaled_clean' и '_scaled'.
            rename_map = {}
            for col in filtered_df.columns:
                if col.endswith('_raw_clean'):
                    base_name = col.replace('_raw_clean', '')
                    if base_name.endswith('_raw'):
                        rename_map[col] = base_name[:-4]
                    else:
                        rename_map[col] = base_name
                elif col.endswith('_scaled_clean'):
                    rename_map[col] = col.replace('_scaled_clean', '')
                elif col.endswith('_scaled'):
                    rename_map[col] = col.replace('_scaled', '')
                elif col == 'timestamp_ns':
                    # timestamp_ns оставляем как есть (или можно удалить)
                    pass
                elif col == 'timestamp':
                    # timestamp оставляем
                    pass

            filtered_df = filtered_df.rename(columns=rename_map)

            # 2.1 Явно восстанавливаем latch-like поля из wide_df, если после фильтрации
            #      они не попали в канонический вид. Это нужно для attack_state/tracker_state.
            for canonical_name in ['attack_state', 'tracker_state']:
                if canonical_name not in filtered_df.columns:
                    latch_series = self._extract_latch_like_series(
                        wide_df,
                        canonical_name,
                        aliases=[
                            canonical_name,
                            f'{canonical_name}_raw',
                            f'{canonical_name}_raw_clean',
                            f'{canonical_name}_clean',
                            f'{canonical_name}_scaled',
                            f'{canonical_name}_scaled_clean',
                        ],
                    )
                    if latch_series is not None:
                        filtered_df[canonical_name] = latch_series

            # 2.2 Если канонический attack_state всё ещё не восстановлен, собираем его
            #      напрямую из parser.parse_messages() по данным msg_id=16, как в parser_klin2.py.
            if 'attack_state' not in filtered_df.columns:
                try:
                    parser_messages = self.parser.parse_messages()
                    attack_rows = parser_messages.loc[
                        parser_messages['msg_id'] == 16,
                        ['timestamp', 'attack_state']
                    ].copy()
                    if not attack_rows.empty and 'timestamp' in filtered_df.columns:
                        attack_rows = attack_rows.sort_values('timestamp')
                        attack_rows['attack_state'] = pd.to_numeric(attack_rows['attack_state'], errors='coerce').fillna(0).astype(float)
                        attack_rows = attack_rows.dropna(subset=['attack_state'])
                        merged_attack = pd.merge_asof(
                            filtered_df[['timestamp']].sort_values('timestamp'),
                            attack_rows,
                            on='timestamp',
                            direction='backward',
                        )
                        merged_attack = merged_attack.sort_index()
                        merged_attack['attack_state'] = pd.to_numeric(merged_attack['attack_state'], errors='coerce').fillna(0.0)
                        filtered_df['attack_state'] = merged_attack['attack_state'].reindex(filtered_df.index).fillna(0.0)
                except Exception as e:
                    logger.warning(f"Не удалось восстановить attack_state из raw messages: {e}")
            
            logger.info(f"Колонок после фильтрации и переименования: {len(filtered_df.columns)}")
            logger.info(f"Примеры колонок: {list(filtered_df.columns)[:10]}")
            
            self.data = filtered_df
            return filtered_df
            
        except Exception as e:
            logger.error(f"Ошибка парсинга V4: {e}")
            return self._create_test_data()
    
    def _create_test_data(self) -> pd.DataFrame:
        """Создание тестовых данных (fallback)."""
        logger.info("Создание тестовых данных")
        
        duration = 10.0
        freq = 100.0
        num_points = int(duration * freq)
        
        test_data = {
            'timestamp': np.linspace(0, duration, num_points),
            'yaw_control_angle': np.sin(np.linspace(0, 10, num_points)) * 10,
            'pitch_control_angle': np.cos(np.linspace(0, 10, num_points)) * 5,
            'target_angle_yaw': np.random.randn(num_points) * 2,
            'tracker_offset_x': np.random.randn(num_points) * 1,
        }
        
        return pd.DataFrame(test_data)
    
    def _extract_latch_like_series(self, df: pd.DataFrame, canonical_name: str, aliases: list[str]) -> Optional[pd.Series]:
        """Вернуть каноническую latch-like серию из набора возможных алиасов."""
        for name in [canonical_name, *aliases]:
            if name in df.columns:
                series = pd.to_numeric(df[name], errors='coerce').copy()
                state = 0.0
                normalized = []
                for value in series.tolist():
                    if pd.isna(value):
                        normalized.append(state)
                    else:
                        state = 1.0 if float(value) > 0 else 0.0
                        normalized.append(state)
                return pd.Series(normalized, index=df.index, name=canonical_name)
        return None

    def transform_to_standard_format(self) -> pd.DataFrame:
        """Преобразование в стандартный формат (использует уже переименованные колонки)."""
        if self.data is None:
            raise ValueError("Данные не загружены")
        
        df = self.data.copy()
        result_df = pd.DataFrame()
        
        # Константа масштабирования (из градусов в радианы) - НЕ применяем, так как данные сырые
        # ANGLE_SCALE_FACTOR = 0.02197265625
        
        # Уровень 1: САУ - ошибки слежения
        if 'target_angle_yaw' in df.columns:
            result_df['epsilon_raw_yaw'] = df['target_angle_yaw']
            result_df['error_yaw_raw'] = df['target_angle_yaw']
        if 'target_angle_pitch' in df.columns:
            result_df['epsilon_raw_pitch'] = df['target_angle_pitch']
            result_df['error_pitch_raw'] = df['target_angle_pitch']
        
        # tracker_offset_x/y - альтернативные ошибки слежения
        if 'tracker_offset_x' in df.columns:
            result_df['epsilon_raw_yaw_from_tracker'] = df['tracker_offset_x']
            if 'error_yaw_raw' not in result_df.columns:
                result_df['error_yaw_raw'] = df['tracker_offset_x']
        if 'tracker_offset_y' in df.columns:
            result_df['epsilon_raw_pitch_from_tracker'] = df['tracker_offset_y']
            if 'error_pitch_raw' not in result_df.columns:
                result_df['error_pitch_raw'] = df['tracker_offset_y']
        
        # Уровень 1: Целевые углы подвеса (TARGET_ANGLE_*)
        if 'TARGET_ANGLE_ROLL' in df.columns:
            result_df['target_roll'] = df['TARGET_ANGLE_ROLL']  # без масштабирования
        if 'TARGET_ANGLE_PITCH' in df.columns:
            result_df['target_pitch'] = df['TARGET_ANGLE_PITCH']
        if 'TARGET_ANGLE_YAW' in df.columns:
            result_df['target_yaw'] = df['TARGET_ANGLE_YAW']
        
        # Уровень 3: Подвес - фактические углы
        if 'IMU_ANGLE_ROLL' in df.columns:
            result_df['sbgc_actual_roll'] = df['IMU_ANGLE_ROLL']
        if 'IMU_ANGLE_PITCH' in df.columns:
            result_df['sbgc_actual_pitch'] = df['IMU_ANGLE_PITCH']
        if 'IMU_ANGLE_YAW' in df.columns:
            result_df['sbgc_actual_yaw'] = df['IMU_ANGLE_YAW']
        
        # Расчет ошибок слежения как разница между целевыми и фактическими углами
        if 'target_roll' in result_df.columns and 'sbgc_actual_roll' in result_df.columns:
            result_df['tracking_error_roll'] = result_df['target_roll'] - result_df['sbgc_actual_roll']
        
        if 'target_pitch' in result_df.columns and 'sbgc_actual_pitch' in result_df.columns:
            result_df['tracking_error_pitch'] = result_df['target_pitch'] - result_df['sbgc_actual_pitch']
        
        if 'target_yaw' in result_df.columns and 'sbgc_actual_yaw' in result_df.columns:
            result_df['tracking_error_yaw'] = result_df['target_yaw'] - result_df['sbgc_actual_yaw']
        
        # Уровень 2: PWM сигналы
        if 'roll_pwm' in df.columns:
            result_df['pwm_roll'] = df['roll_pwm']
        if 'pitch_pwm' in df.columns:
            result_df['pwm_pitch'] = df['pitch_pwm']
        if 'yaw_pwm' in df.columns:
            result_df['pwm_yaw'] = df['yaw_pwm']
        if 'gas_pwm' in df.columns:
            result_df['pwm_throttle'] = df['gas_pwm']
        
        # Уровень 3: Датчики IMU (гироскопы, акселерометры)
        if 'GYRO_DATA_ROLL' in df.columns:
            result_df['gyro_x'] = df['GYRO_DATA_ROLL']
        if 'GYRO_DATA_PITCH' in df.columns:
            result_df['gyro_y'] = df['GYRO_DATA_PITCH']
        if 'GYRO_DATA_YAW' in df.columns:
            result_df['gyro_z'] = df['GYRO_DATA_YAW']
        
        if 'ACC_DATA_ROLL' in df.columns:
            result_df['acc_x'] = df['ACC_DATA_ROLL']
        if 'ACC_DATA_PITCH' in df.columns:
            result_df['acc_y'] = df['ACC_DATA_PITCH']
        if 'ACC_DATA_YAW' in df.columns:
            result_df['acc_z'] = df['ACC_DATA_YAW']
        
        # Уровень 4: Трекинг
        if 'tracker_offset_x' in df.columns:
            result_df['tracker_offset_x_deg'] = df['tracker_offset_x']
        if 'tracker_offset_y' in df.columns:
            result_df['tracker_offset_y_deg'] = df['tracker_offset_y']
        if 'tracker_state' in df.columns:
            result_df['tracking_status'] = df['tracker_state']
        
        # Уровень 5: Форсинг
        if 'sum_output' in df.columns:
            result_df['forcing_sum'] = df['sum_output']
        if 'prop_output' in df.columns:
            result_df['forcing_proportional'] = df['prop_output']
        if 'diff_output' in df.columns:
            result_df['forcing_derivative'] = df['diff_output']
        if 'integral_output' in df.columns:
            result_df['forcing_integral'] = df['integral_output']
        if 'stretcher_output' in df.columns:
            result_df['forcing_feedforward'] = df['stretcher_output']
        
        # Уровень 6: Диагностика
        attack_state = self._extract_latch_like_series(
            df,
            'attack_state',
            aliases=['attack_state_raw', 'attack_state_raw_clean', 'attack_state_clean', 'attack_state_scaled', 'attack_state_scaled_clean']
        )
        if attack_state is not None:
            result_df['attack_state'] = attack_state
        
        # Общие поля
        if 'timestamp' in df.columns:
            result_df['timestamp'] = df['timestamp']
        
        logger.info(f"Преобразовано в стандартный формат: {len(result_df)} записей, {len(result_df.columns)} полей")
        return result_df
    
    def get_available_fields(self) -> Dict[str, List[str]]:
        """Получение списка доступных полей (после фильтрации)."""
        if self.data is None:
            return {}
        
        fields = list(self.data.columns)
        
        categories = {
            'all': fields,
            'gimbal_angles': [f for f in fields if 'ANGLE' in f],
            'tracking': [f for f in fields if 'target' in f.lower() or 'tracker' in f.lower()],
            'other': [f for f in fields if f not in ['timestamp', 'timestamp_ns']]
        }
        
        return categories
    
    def get_analysis_mode(self) -> str:
        """Определение режима анализа."""
        if self.data is None:
            return 'unknown'
        
        required = ['timestamp', 'target_angle_yaw', 'IMU_ANGLE_ROLL']
        missing = [f for f in required if f not in self.data.columns]
        
        return 'simple' if len(missing) > 1 else 'comprehensive'