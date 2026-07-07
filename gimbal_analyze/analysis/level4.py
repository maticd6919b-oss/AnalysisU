"""
Уровень 4: Анализ терминального наведения (Terminal Guidance).
Анализирует точность наведения, стабильность трекинга и корреляционные метрики.
Согласно методике KLIN v1.3 (Парадигма 2.0 - Терминальное наведение).
Обновлённая версия с поддержкой исправленных полей KlinLogAdapterV2 и форсинга.
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Any, Union, Optional
import logging

from gimbal_analyze.analysis.base_analyzer import BaseAnalyzer, LevelResult, MetricResult
from gimbal_analyze.analysis.calculations import calculate_missing_fields, calculate_tracking_correlation_score, calculate_tracking_detected, compute_los_rate
from gimbal_analyze.analysis.metric_engine import MetricEngine
from gimbal_analyze.preprocessing.angular_jump_corrector import AngularJumpCorrector

logger = logging.getLogger(__name__)


class Level4TrackingAnalyzer(BaseAnalyzer):
    """Анализатор уровня 4: Терминальное наведение."""
    
    def __init__(self, paradigm: str = "attack", confidence_calculator=None):
        """
        Инициализация анализатора уровня 4.
        
        Args:
            paradigm: Парадигма анализа ("tracking" или "attack")
            confidence_calculator: Экземпляр ConfidenceCalculator для вычисления доверенности
        """
        super().__init__(level=4, name="Терминальное наведение", paradigm=paradigm, confidence_calculator=confidence_calculator)

        # Declarative-слой используется точечно для переноса метрик в MetricEngine
        # без разрушения legacy-ветки L4.
        self.metric_engine = MetricEngine()

        # Корректор углов нужен, чтобы LOS/target метрики не разрушались на wrap-around.
        self._angular_jump_corrector = AngularJumpCorrector()
        # Совместимость с существующими вызовами внутри класса и внешними отладочными ссылками.
        self.angular_corrector = self._angular_jump_corrector
        
        # Поля для анализа (исправленные имена из KlinLogAdapterV2)
        self.required_fields = [
            'error_yaw_raw',
            'error_pitch_raw',
            'tracker_offset_x_deg',
            'tracker_offset_y_deg',
            'trs_status',
            'trs_state',
            'tracking_correlation_score',
        ]
        
        # Альтернативные имена для обратной совместимости
        self.field_mapping = {
            # Старые имена -> Новые имена
            'los_error_deg': 'target_angle_yaw',
            'los_rate': None,  # будет вычисляться
            'target_detected': 'tracking_detected',
            'correlation_score': 'tracking_correlation_score',
            'target_x': 'tracker_offset_x',
            'target_y': 'tracker_offset_y',
            'TRACKING_DETECTED': 'tracking_detected',
            'TRACKING_CORRELATION_SCORE': 'tracking_correlation_score',
            'TRACKING_TARGET_X': 'tracker_offset_x',
            'TRACKING_TARGET_Y': 'tracker_offset_y',
        }
        
        # Поля форсинга для анализа влияния на наведение
        self.forcing_fields = [
            'frc_stretcher',    # выход стрейчера
            'frc_integral',     # интегральная составляющая
            'frc_sum',          # суммарный выход
            'frc_prop',         # пропорциональная составляющая
            'frc_diff'          # дифференциальная составляющая
        ]
        
        # Параметры анализа
        self.window_size = 100  # размер окна для анализа (примерно 1 сек при 100 Гц)
    
    def analyze(self, data: Union[pd.DataFrame, Dict[str, Any]]) -> LevelResult:
        """
        Выполнение анализа уровня 4.
        
        Args:
            data: DataFrame с данными, должен содержать поля для анализа наведения
            
        Returns:
            LevelResult: Результат анализа уровня
        """
        logger.info("Запуск анализа уровня 4 (Терминальное наведение)")
        
        # Преобразуем данные в DataFrame если нужно
        if isinstance(data, dict):
            df = pd.DataFrame(data)
        else:
            df = data.copy()
        
        # Применяем маппинг полей для обратной совместимости
        df = self._apply_field_mapping(df)
        
        # Вычисляем недостающие поля через calculations.py
        df = calculate_missing_fields(df, calculate_tracking=True)

        # Сохраняем исходные error-like target_angle_* до глобального unwrap.
        # Для LOS error эти ряды нужно интерпретировать как ограниченную угловую ошибку,
        # а не как непрерывную траекторию.
        los_error_sources = {
            field: pd.to_numeric(df[field], errors='coerce').astype(float).copy()
            for field in ('target_angle_yaw', 'target_angle_pitch', 'target_angle_roll')
            if field in df.columns
        }
        
        # Сначала нормализуем угловые поля, затем отдельно корректируем
        # tracker_offset_* как circular-aware координаты для L4-метрик.
        df = self._normalize_angle_like_fields(df)
        df = self._normalize_tracker_offset_fields(df)
        df = self._ensure_tracking_only(df)
        
        # Проверяем наличие необходимых полей
        if 'trs_status' not in df.columns and 'trs_state' in df.columns:
            df['trs_status'] = df['trs_state']
        if 'trs_state' not in df.columns and 'trs_status' in df.columns:
            df['trs_state'] = df['trs_status']

        missing_fields = [f for f in self.required_fields if f not in df.columns]
        if missing_fields:
            logger.warning(f"Отсутствуют поля уровня 4: {missing_fields}")
            # Пытаемся вычислить недостающие поля
            for field in missing_fields:
                if field == 'tracking_correlation_score' and 'tracking_correlation_score' not in df.columns:
                    df['tracking_correlation_score'] = calculate_tracking_correlation_score(df)
                    logger.info("Вычислен tracking_correlation_score")
                elif field == 'tracking_detected' and 'tracking_detected' not in df.columns:
                    df['tracking_detected'] = calculate_tracking_detected(df)
                    logger.info("Вычислен tracking_detected")
                elif field == 'los_rate' and 'los_rate' not in df.columns:
                    df['los_rate'] = compute_los_rate(df)
                    logger.info("Вычислен los_rate")
                elif field in {'trs_status', 'trs_state'}:
                    # Alias-колонки должны существовать взаимозаменяемо; если не восстановились выше,
                    # подставляем пустой совместимый ряд, чтобы downstream-метрики не падали.
                    df[field] = np.nan
                else:
                    # Заполняем NaN для остальных отсутствующих полей
                    df[field] = np.nan
        
        # Вычисляем скорость LOS на основе исправленных полей (если ещё не вычислена)
        if 'los_rate' not in df.columns and 'tracker_offset_x' in df.columns and 'tracker_offset_y' in df.columns:
            df = self._compute_los_rate(df)
        
        # Вычисляем метрики
        metrics = []
        
        # 1. Анализ ошибки LOS (на основе исправленных полей)
        los_error_metrics = self._analyze_los_error(df, los_error_sources=los_error_sources)
        metrics.extend(los_error_metrics)
        
        # 2. Анализ скорости LOS — мигрирован в MetricEngine (_append_declarative_metrics)
        los_rate_metrics = self._analyze_los_rate(df)
        metrics.extend(los_rate_metrics)

        # 3. Анализ корреляционного score — мигрирован в MetricEngine
        correlation_metrics = self._analyze_correlation(df)
        metrics.extend(correlation_metrics)

        # 4. Анализ стабильности трекинга (l4_tracking_detection_rate мигрирован в ME)
        tracking_stability_metrics = self._analyze_tracking_stability(df)
        metrics.extend(tracking_stability_metrics)

        # 5. Анализ геометрических параметров — мигрирован в MetricEngine
        geometry_metrics = self._analyze_geometry(df)
        metrics.extend(geometry_metrics)

        # 6. Анализ влияния форсинга — мигрирован в MetricEngine
        forcing_metrics = self._analyze_forcing_influence(df)
        metrics.extend(forcing_metrics)

        # 7. Анализ влияния данных БПЛА — мигрирован в MetricEngine
        uav_influence_metrics = self._analyze_uav_influence(df)
        metrics.extend(uav_influence_metrics)

        # 8. Declarative path via MetricEngine
        metrics.extend(self._append_declarative_metrics(df, metrics))
        
        # Создаём результат уровня с доверенностью
        return self.create_level_result(metrics, data=df, attack_count=0)
    
    def _apply_field_mapping(self, df: pd.DataFrame) -> pd.DataFrame:
        """Применение маппинга полей для обратной совместимости."""
        for old_name, new_name in self.field_mapping.items():
            if old_name in df.columns and new_name and new_name not in df.columns:
                df[new_name] = df[old_name]
                logger.debug(f"Применён маппинг поля: {old_name} -> {new_name}")
        
        return df
    
    def _prepare_angle_series(self, series: pd.Series) -> pd.Series:
        """
        Circular-aware preprocessing для угловых серий.

        Обычный std()/diff() на циклических углах даёт ложные пики на wrap-around.
        Поэтому перед расчётом метрик нужно приводить углы к непрерывной траектории.
        """
        if isinstance(series, pd.DataFrame):
            if series.shape[1] == 0:
                return pd.Series(dtype=float)
            series = series.iloc[:, 0]

        numeric = pd.to_numeric(series, errors='coerce').astype(float).dropna()
        if numeric.empty:
            return numeric

        try:
            return self._angular_jump_corrector.unwrap_series(numeric)
        except Exception as exc:
            logger.debug("Не удалось применить unwrap_series в L4, fallback на principal-angle: %s", exc)
            return ((numeric + 180.0) % 360.0) - 180.0

    def _circular_residual_series(self, left: pd.Series, right: pd.Series) -> pd.Series:
        """Возвращает signed residual между двумя уже нормализованными рядами."""
        aligned = pd.concat([left, right], axis=1).dropna()
        if aligned.empty:
            return pd.Series(dtype=float)

        residual = aligned.iloc[:, 0] - aligned.iloc[:, 1]
        residual.name = f"{getattr(left, 'name', 'left')}_minus_{getattr(right, 'name', 'right')}"
        return residual

    def _angle_residual(self, target: pd.Series, actual: pd.Series) -> pd.Series:
        """
        Возвращает круговую ошибку между target и actual в непрерывном виде.
        """
        target_u = self._prepare_angle_series(target)
        actual_u = self._prepare_angle_series(actual)
        return self._circular_residual_series(target_u, actual_u)

    def _normalize_angle_like_fields(self, df: pd.DataFrame) -> pd.DataFrame:
        """Нормализует угловые и углеподобные поля для LOS/geometry метрик.

        Используется перед расчётом метрик уровня 4, чтобы wrap-around не приводил
        к искусственно завышенному std/RMS на корректных циклических сигналах.
        """
        angle_candidates = [
            col for col in df.columns
            if any(token in col.lower() for token in ('angle', 'yaw', 'pitch', 'roll', 'error'))
        ]
        if not angle_candidates:
            return df

        corrected_df = df.copy()
        for col in angle_candidates:
            corrected_df[col] = self._prepare_angle_series(corrected_df[col])
        return corrected_df

    def _ensure_tracking_only(self, data: pd.DataFrame) -> pd.DataFrame:
        """Исключает интервалы атаки из tracking-пути по att_state.

        Нужен, чтобы L4 в сопровождении не считал метрики на атакующих эпизодах.
        """
        if self.paradigm != "tracking" or 'att_state' not in data.columns:
            return data

        df = data.copy()
        attack_mask = pd.to_numeric(df['att_state'], errors='coerce').fillna(0) <= 0
        return df.loc[attack_mask].copy()

    def _normalize_tracker_offset_fields(self, df: pd.DataFrame) -> pd.DataFrame:
        """Делает tracker_offset_* circular-aware перед STD/RMS расчётами.

        В L4 эти поля участвуют в геометрии и терминальном наведении, поэтому
        wrap-around должен корректироваться явно, иначе стандартное отклонение
        и корреляции получают ложные пики на переходах через границу углов.
        """
        offset_candidates = [
            col for col in ('tracker_offset_x', 'tracker_offset_y')
            if col in df.columns
        ]
        if not offset_candidates:
            return df

        corrected_df, _ = self.angular_corrector.correct_dataframe(df, offset_candidates)
        return corrected_df

    def _append_declarative_metrics(self, data: pd.DataFrame, existing_metrics: List[MetricResult]) -> List[MetricResult]:
        """Добавляет точечно вычисленные declarative-метрики из MetricEngine.

        На этом этапе переносим только безопасных кандидатов уровня L4,
        которые уже описаны в YAML и не требуют дополнительной доменной логики.
        """
        influence_error = pd.Series(dtype=float)
        for candidate in ('target_angle_yaw', 'target_angle_pitch', 'target_angle_roll'):
            if candidate in data.columns:
                influence_error = self._prepare_angle_series(data[candidate])
                break

        candidate_metrics = [
            ('l4_los_rate_max', 'los_rate'),
            ('l4_los_rate_mean', 'los_rate'),
            ('l4_los_rate_rms', 'los_rate'),
            ('l4_tracking_correlation_mean', 'tracking_correlation_score'),
            ('l4_tracking_correlation_min', 'tracking_correlation_score'),
            ('l4_tracking_detection_rate', 'tracking_detected'),
            ('l4_geometry_max_radius', 'tracker_offset_x'),
            ('l4_geometry_mean_radius', 'tracker_offset_x'),
            ('l4_geometry_radius_std', 'tracker_offset_x'),
            ('l4_forcing_influence_frc_stretcher', 'frc_stretcher'),
            ('l4_forcing_influence_frc_integral', 'frc_integral'),
            ('l4_forcing_influence_frc_sum', 'frc_sum'),
            ('l4_forcing_influence_frc_prop', 'frc_prop'),
            ('l4_forcing_influence_frc_diff', 'frc_diff'),
            ('l4_uav_influence_uav_roll', 'uav_roll'),
            ('l4_uav_influence_uav_pitch', 'uav_pitch'),
            ('l4_uav_influence_uav_yaw', 'uav_yaw'),
            ('l4_uav_influence_uav_airspeed', 'uav_airspeed'),
            ('l4_uav_influence_uav_alt', 'uav_alt'),
            ('l4_control_smoothness_yaw', 'yaw_control_angle'),
            ('l4_control_smoothness_pitch', 'pitch_control_angle'),
            ('l4_control_speed_variation', 'yaw_control_speed'),
            ('l4_pwm_variation_roll', 'pwm_roll'),
            ('l4_pwm_variation_pitch', 'pwm_pitch'),
            ('l4_pwm_variation_yaw', 'pwm_yaw'),
            ('l4_forcing_total', 'forcing_sum'),
        ]
        return self.metric_engine.append_declarative_metric_results(
            data,
            existing_metrics,
            candidate_metrics,
            variables={'influence_error': influence_error},
        )

    def _compute_los_rate(self, df: pd.DataFrame) -> pd.DataFrame:
        """Вычисление скорости LOS на основе исправленных полей.

        Расчёт делается только по общим индексам, чтобы не смешивать разрозненные
        срезы tracker_offset_x/y/timestamp после dropna.
        """
        if 'timestamp' not in df.columns:
            logger.warning("Отсутствует поле timestamp для вычисления скорости LOS")
            return df
        
        aligned = df[['tracker_offset_x', 'tracker_offset_y', 'timestamp']].dropna()
        if len(aligned) < 2:
            return df
        
        # Угловое отклонение от центра (евклидова норма)
        angle = np.sqrt(aligned['tracker_offset_x']**2 + aligned['tracker_offset_y']**2)
        angle = pd.to_numeric(angle, errors='coerce').astype(float)
        timestamps = pd.to_numeric(aligned['timestamp'], errors='coerce').astype(float)
        valid = angle.notna() & timestamps.notna()
        angle = angle[valid]
        timestamps = timestamps[valid]
        
        if len(angle) < 2:
            return df
        
        # Производная по времени (центральная разность)
        dt = np.diff(timestamps.values)
        dangle = np.diff(angle.values)
        
        with np.errstate(divide='ignore', invalid='ignore'):
            los_rate = np.abs(dangle / dt)  # градус/сек
        
        los_rate = los_rate[np.isfinite(los_rate)]
        
        # Создаём массив с тем же размером, что и исходные данные
        los_rate_full = np.full(len(df), np.nan, dtype=float)
        valid_index = aligned.index[:len(los_rate)]
        los_rate_full[df.index.get_indexer(valid_index)] = los_rate
        
        df['los_rate'] = los_rate_full
        
        return df
    
    def _analyze_los_error(self, data: pd.DataFrame, los_error_sources: Optional[Dict[str, pd.Series]] = None) -> List[MetricResult]:
        """Анализ ошибки LOS (Line of Sight) на основе исправленных полей."""
        # Для legacy-совместимого терминального наведения приоритет ошибок LOS
        # остаётся yaw -> pitch -> roll. При этом сами error-like ряды уже
        # интерпретируются корректно как bounded angular error, без unwrap.
        error_fields = ['target_angle_yaw', 'target_angle_pitch', 'target_angle_roll']
        available_error_fields = [f for f in error_fields if (los_error_sources or {}).get(f) is not None or f in data.columns]
        
        if not available_error_fields:
            return []
        
        # Используем первую доступную bounded error series. Для error-like target_angle_*
        # нельзя применять unwrap: это локальная угловая ошибка, а не непрерывная траектория.
        error_field = available_error_fields[0]
        if los_error_sources and error_field in los_error_sources:
            raw_error = los_error_sources[error_field]
        else:
            raw_error = pd.to_numeric(data[error_field], errors='coerce').astype(float)

        # Simple BGC 14-bit angle scale: raw int16 → degrees
        raw_error = raw_error * 0.02197265625
        los_error = (((raw_error + 180.0) % 360.0) - 180.0).dropna()

        if len(los_error) < 10:
            return []
        
        # RMS ошибки
        rms_error = np.sqrt(np.mean(los_error**2))
        
        return [
            self.create_metric(
                name=f"RMS ошибки LOS ({error_field})",
                metric_id=f"l4_los_error_rms_{error_field.replace('target_angle_', '')}",
                value=float(rms_error),
                threshold_key="los_error_rms_max",
                unit="град",
                description=f"Среднеквадратичная ошибка LOS на основе {error_field} (чем меньше, тем лучше)"
            )
        ]
    
    def _analyze_los_rate(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ скорости LOS."""
        # Проверяем наличие поля, если нет - пытаемся вычислить
        if 'los_rate' not in data.columns:
            logger.warning("Поле los_rate отсутствует, вычисляем...")
            data['los_rate'] = compute_los_rate(data)
        
        los_rate = data['los_rate'].dropna()
        
        if len(los_rate) < 10:
            logger.warning("Недостаточно данных для анализа скорости LOS")
            return []
        
        # Добавляем информацию о том, что поле было вычислено
        description_suffix = ""
        if 'los_rate_computed' in data.columns and data['los_rate_computed'].any():
            description_suffix = " (вычислено на основе tracker_offset_x/y)"

        return []
    
    def _analyze_correlation(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ корреляционного score."""
        correlation_field = 'tracking_correlation_score'
        detection_field = 'tracking_detected'
        
        # Проверяем наличие полей, если нет - пытаемся вычислить
        if correlation_field not in data.columns:
            logger.warning(f"Поле {correlation_field} отсутствует, вычисляем...")
            data[correlation_field] = calculate_tracking_correlation_score(data)
        
        if detection_field not in data.columns:
            logger.warning(f"Поле {detection_field} отсутствует, вычисляем...")
            data[detection_field] = calculate_tracking_detected(data)
        
        correlation_score = data[correlation_field].dropna()
        target_detected = data[detection_field].dropna()
        
        if len(correlation_score) < 10 or len(target_detected) < 10:
            logger.warning("Недостаточно данных для анализа корреляции")
            return []

        return []
    
    def _analyze_tracking_stability(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ стабильности трекинга.

        l4_tracking_detection_rate перенесён в MetricEngine (declarative path).
        Здесь остаются только legacy-only метрики: частота потерь и средняя длительность.
        """
        detection_field = 'tracking_detected'

        if detection_field not in data.columns:
            return []

        target_detected = data[detection_field].fillna(0).astype(int)

        if len(target_detected) < 10:
            return []

        # Частота потерь цели (переходы 1->0)
        if len(target_detected) > 1:
            transitions = np.sum((target_detected.values[1:] == 0) & (target_detected.values[:-1] == 1))
            loss_frequency = transitions / (len(target_detected) / 100.0)
        else:
            loss_frequency = 0.0

        # Средняя длительность непрерывного трекинга
        if len(target_detected) > 0:
            tracking_sequences = []
            current_seq = 0
            for val in target_detected:
                if val == 1:
                    current_seq += 1
                else:
                    if current_seq > 0:
                        tracking_sequences.append(current_seq)
                        current_seq = 0
            if current_seq > 0:
                tracking_sequences.append(current_seq)

            if tracking_sequences:
                mean_tracking_duration = np.mean(tracking_sequences)
            else:
                mean_tracking_duration = 0.0
        else:
            mean_tracking_duration = 0.0

        return [
            MetricResult(
                name="Частота потерь цели",
                metric_id="l4_tracking_loss_frequency",
                value=float(loss_frequency),
                threshold=5.0 if self.paradigm == 'tracking' else 1.0,
                passed=loss_frequency <= (5.0 if self.paradigm == 'tracking' else 1.0),
                unit="потерь/100изм",
                description="Частота потерь цели (переходы обнаружение→потеря)"
            ),
            MetricResult(
                name="Средняя длительность трекинга",
                metric_id="l4_tracking_mean_duration",
                value=float(mean_tracking_duration),
                threshold=50.0,
                passed=mean_tracking_duration >= 50.0,
                unit="измерений",
                description="Средняя длительность непрерывного трекинга цели"
            )
        ]
    
    def _analyze_geometry(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ геометрических параметров трекинга."""
        if 'tracker_offset_x' not in data.columns or 'tracker_offset_y' not in data.columns:
            return []
        
        target_x = data['tracker_offset_x'].dropna()
        target_y = data['tracker_offset_y'].dropna()
        
        if len(target_x) < 10 or len(target_y) < 10:
            return []

        return []
    
    def _analyze_forcing_influence(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ влияния форсинга на точность наведения."""
        return []
    
    def _analyze_uav_influence(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ влияния данных БПЛА на точность наведения."""
        return []
    
    def generate_detailed_report(self, result: LevelResult) -> str:
        """Генерация детального текстового отчёта по результатам анализа."""
        report_lines = []
        
        report_lines.append("=" * 80)
        report_lines.append("ОТЧЁТ УРОВНЯ 4: АНАЛИЗ ТЕРМИНАЛЬНОГО НАВЕДЕНИЯ")
        report_lines.append(f"Парадигма: {self.paradigm}")
        report_lines.append(f"Общий скор: {result.overall_score:.2%}")
        report_lines.append(f"Статус: {'ПРОЙДЕНО' if result.passed else 'НЕ ПРОЙДЕНО'}")
        
        # Добавляем информацию о доверенности уровня
        if result.confidence:
            conf = result.confidence
            report_lines.append(f"Доверенность уровня: {conf.confidence_level.value.upper()} ({conf.numeric_confidence:.1%})")
        
        # Информация об используемых полях
        report_lines.append("Используемые поля (обновлённые):")
        report_lines.append(f"  • Ошибки слежения: target_angle_yaw, target_angle_pitch")
        report_lines.append(f"  • Трекинг: tracker_offset_x, tracker_offset_y (град)")
        report_lines.append(f"  • Обнаружение: tracking_detected, tracking_correlation_score")
        report_lines.append(f"  • Форсинг: {', '.join(self.forcing_fields)}")
        
        report_lines.append("=" * 80)
        
        # Группируем метрики по категориям
        categories = {
            "Ошибка LOS": [],
            "Скорость LOS": [],
            "Корреляция": [],
            "Стабильность трекинга": [],
            "Геометрия": [],
            "Влияние форсинга": [],
            "Влияние БПЛА": []
        }
        
        for metric in result.metrics:
            name = metric.name.lower()
            if "ошибка" in name or "rms" in name:
                categories["Ошибка LOS"].append(metric)
            elif "скорость" in name or "rate" in name:
                categories["Скорость LOS"].append(metric)
            elif "корреляция" in name or "score" in name:
                categories["Корреляция"].append(metric)
            elif "обнаружение" in name or "потерь" in name or "длительность" in name:
                categories["Стабильность трекинга"].append(metric)
            elif "отклонение" in name or "центр" in name or "амплитуда" in name:
                categories["Геометрия"].append(metric)
            elif "форсинг" in name or any(f in name for f in self.forcing_fields):
                categories["Влияние форсинга"].append(metric)
            elif "uav" in name or "бпла" in name or any(f in name for f in ['airspeed', 'alt', 'roll', 'pitch', 'yaw']):
                categories["Влияние БПЛА"].append(metric)
            else:
                categories["Ошибка LOS"].append(metric)  # по умолчанию
        
        # Выводим метрики по категориям
        for category_name, category_metrics in categories.items():
            if not category_metrics:
                continue
                
            report_lines.append(f"\n{category_name.upper()}:")
            report_lines.append("-" * 40)
            
            for metric in category_metrics:
                status = "✅" if metric.passed else "❌"
                confidence_info = ""
                if metric.confidence:
                    confidence_info = f" [доверенность: {metric.confidence.confidence_level.value}]"
                report_lines.append(
                    f"  {status} {metric.name}: {metric.value:.4f} {metric.unit} "
                    f"(порог: {metric.threshold:.4f}){confidence_info}"
                )
                if metric.description:
                    report_lines.append(f"     {metric.description}")
        
        # Сводка
        report_lines.append("\n" + "=" * 80)
        report_lines.append("СВОДКА:")
        passed_count = sum(1 for m in result.metrics if m.passed)
        total_count = len(result.metrics)
        report_lines.append(f"  Пройдено метрик: {passed_count}/{total_count} ({passed_count/total_count:.1%})")
        report_lines.append(f"  Общий скор уровня: {result.overall_score:.2%}")
        
        # Информация о доверенности
        if result.confidence:
            conf = result.confidence
            report_lines.append(f"  Доверенность уровня: {conf.confidence_level.value.upper()} ({conf.numeric_confidence:.1%})")
            if conf.missing_fields:
                report_lines.append(f"  Отсутствующие поля: {', '.join(conf.missing_fields[:3])}")
                if len(conf.missing_fields) > 3:
                    report_lines.append(f"    ... и ещё {len(conf.missing_fields) - 3} полей")
        
        # Специальная информация об обновлённых полях
        report_lines.append("\n" + "=" * 80)
        report_lines.append("ИНФОРМАЦИЯ ОБ ОБНОВЛЁННЫХ ПОЛЯХ:")
        report_lines.append("-" * 40)
        report_lines.append("  • Используются исправленные имена полей из KlinLogAdapterV2")
        report_lines.append("  • tracker_offset_x/y: офсет цели в градусах (не требует преобразования)")
        report_lines.append("  • target_angle_yaw/pitch: настоящие ошибки слежения из KLIN_DELTA_ANGLES")
        report_lines.append("  • Добавлен анализ влияния форсинга на точность наведения")
        report_lines.append("  • Добавлен анализ влияния данных БПЛА на наведение")
        
        if result.passed:
            report_lines.append("\n  ✅ Уровень 4 пройден успешно")
        else:
            report_lines.append("\n  ❌ Уровень 4 не пройден")
            
            # Рекомендации по улучшению
            failed_metrics = [m for m in result.metrics if not m.passed]
            if failed_metrics:
                report_lines.append("\n  РЕКОМЕНДАЦИИ ПО УЛУЧШЕНИЮ:")
                for metric in failed_metrics[:3]:  # первые 3 самые важные
                    report_lines.append(f"    • {metric.name}: текущее значение {metric.value:.4f} {metric.unit}, требуется ≤ {metric.threshold:.4f} {metric.unit}")
        
        report_lines.append("=" * 80)
        
        return "\n".join(report_lines)
