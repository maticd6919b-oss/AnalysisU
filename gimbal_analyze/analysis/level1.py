"""
Уровень 1: Анализ входов САУ (системы автоматического управления).
Анализирует сигналы ошибки, фильтрацию, форсинг и работу PID-контроллера.
Обновлённая версия в соответствии с методикой KLIN v1.3.
Объединённая версия с добавлением метрик PWM, задержки и резонанса.
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional, Any, Union
import logging
from scipy import signal

from gimbal_analyze.analysis.base_analyzer import BaseAnalyzer, LevelResult, MetricResult
from gimbal_analyze.analysis.metric_engine import MetricEngine
from gimbal_analyze.config import get_hardware_config
from gimbal_analyze.utils.unit_converter import UnitConverter

logger = logging.getLogger(__name__)

DEFAULT_FOV_H_DEG = 50.0
DEFAULT_FOV_V_DEG = 40.0


class Level1Analyzer(BaseAnalyzer):
    """Анализатор уровня 1: Входы САУ с расширенными метриками."""
    
    def __init__(self, paradigm: str = "attack"):
        """
        Инициализация анализатора уровня 1.
        
        Args:
            paradigm: Парадигма анализа ("tracking" или "attack")
        """
        super().__init__(level=1, name="САУ (Система автоматического управления)", paradigm=paradigm)
        
        # Declarative-слой используется точечно для переноса безопасных L1-метрик в MetricEngine
        # без разрушения legacy-ветки уровня 1.
        self.metric_engine = MetricEngine()
        
        # Дополнительные параметры анализа
        self.window_size = 100  # размер окна для скользящих статистик
        self.frequency_analysis_bands = [(0.1, 1.0), (1.0, 5.0), (5.0, 20.0)]  # частотные диапазоны (Гц)
    
    def analyze(self, data: Union[pd.DataFrame, Dict[str, Any]]) -> LevelResult:
        """
        Выполнение анализа уровня 1.
        
        Args:
            data: DataFrame с данными, должен содержать поля уровня 1
            
        Returns:
            LevelResult: Результат анализа уровня
        """
        logger.info("Запуск анализа уровня 1 (САУ)")
        
        # Преобразуем данные в DataFrame если нужно
        if isinstance(data, dict):
            df = pd.DataFrame(data)
        else:
            df = data.copy()
        
        # Legacy-поля L1 больше не являются обязательными для runtime-пути.
        # Если они отсутствуют, но присутствует современный KlinLog-контракт,
        # не шумим warning'ами и работаем через production-метрики.
        legacy_fields = ['epsilon_raw', 'epsilon_filtered', 'epsilon_dot', 'yawspeed', 'delta_yaw_speed']
        modern_contract_fields = [
            'tracker_offset_x', 'tracker_offset_y',
            'target_angle_roll', 'target_angle_pitch', 'target_angle_yaw',
            'sbgc_actual_roll', 'sbgc_actual_pitch', 'sbgc_actual_yaw',
            'trs_state', 'trs_status',
        ]
        missing_legacy_fields = [f for f in legacy_fields if f not in df.columns]
        has_modern_contract = any(field in df.columns for field in modern_contract_fields)
        
        if missing_legacy_fields and not has_modern_contract:
            logger.warning(f"Отсутствуют поля уровня 1: {missing_legacy_fields}")
        
        # Заполняем NaN только для legacy fallback-метрик, чтобы downstream не падал.
        for field in missing_legacy_fields:
            if field not in df.columns:
                df[field] = np.nan
        
        # Вычисляем метрики
        metrics = []
        
        # 1. Метрики трекинга KlinLog (production-semantics)
        tracking_metrics = self._analyze_tracking_contract(df)
        metrics.extend(tracking_metrics)
        
        # 2. Метрики сырой ошибки (legacy / fallback)
        epsilon_raw_metrics = self._analyze_epsilon_raw(df)
        metrics.extend(epsilon_raw_metrics)
        
        # 3. Метрики фильтрованной ошибки (legacy / fallback)
        epsilon_filtered_metrics = self._analyze_epsilon_filtered(df)
        metrics.extend(epsilon_filtered_metrics)
        
        # 4. Метрики фильтра Калмана
        kalman_metrics = self._analyze_kalman_performance(df)
        metrics.extend(kalman_metrics)
        
        # 5. Метрики форсинга
        forcing_metrics = self._analyze_forcing_effectiveness(df)
        metrics.extend(forcing_metrics)
        
        # 6. Метрики PID-контроллера
        pid_metrics = self._analyze_pid_performance(df)
        metrics.extend(pid_metrics)
        
        # 7. Метрики управления (PWM, задержка, резонанс)
        control_metrics = self._analyze_control_performance(df)
        metrics.extend(control_metrics)
        
        # 8. Точечный перенос декларативных L1-метрик в runtime path.
        metrics.extend(self._append_declarative_metrics(df, metrics))
        
        # 9. Приведение всех метрик к градусам (если они в радианах)
        for metric in metrics:
            if metric.unit == "рад":
                metric.value = self._to_degrees(metric.value)
                metric.threshold = self._to_degrees(metric.threshold)
                metric.unit = "град"
        
        # Создаём результат уровня
        return self.create_level_result(metrics)
    
    def _get_fov_value(self, data: pd.DataFrame, axis: str) -> float:
        """Получает FOV из данных, hardware-конфига или дефолтного значения."""
        field = 'fov_h' if axis == 'h' else 'fov_v'
        default = DEFAULT_FOV_H_DEG if axis == 'h' else DEFAULT_FOV_V_DEG
        if field in data.columns:
            series = pd.to_numeric(data[field], errors='coerce').dropna()
            if not series.empty:
                try:
                    value = float(series.iloc[0])
                    if np.isfinite(value) and value > 0:
                        return value
                except Exception:
                    pass

        try:
            hardware_config = get_hardware_config()
            value = hardware_config.get_fov(axis)
            if np.isfinite(value) and value > 0:
                return float(value)
        except Exception:
            logger.debug("Не удалось получить FOV из hardware_config, используем fallback")

        return default

    def _analyze_tracking_contract(self, data: pd.DataFrame) -> List[MetricResult]:
        """Новые production-метрики L1 по реальным полям KlinLog."""
        metrics: List[MetricResult] = []

        tracker_x = pd.to_numeric(data['tracker_offset_x'], errors='coerce') if 'tracker_offset_x' in data.columns else pd.Series(dtype=float)
        tracker_y = pd.to_numeric(data['tracker_offset_y'], errors='coerce') if 'tracker_offset_y' in data.columns else pd.Series(dtype=float)
        trs_state = None
        if 'trs_state' in data.columns:
            trs_state = pd.to_numeric(data['trs_state'], errors='coerce').fillna(0.0)
        elif 'trs_status' in data.columns:
            trs_state = pd.to_numeric(data['trs_status'], errors='coerce').fillna(0.0)

        fov_h = self._get_fov_value(data, 'h')
        fov_v = self._get_fov_value(data, 'v')

        declarative_df = data.copy()
        declarative_variables = {'fov_h': fov_h, 'fov_v': fov_v}
        if not tracker_x.empty:
            declarative_df['error_yaw_raw'] = np.abs(tracker_x.astype(float) * fov_h / 2.0)
        if not tracker_y.empty:
            declarative_df['error_pitch_raw'] = np.abs(tracker_y.astype(float) * fov_v / 2.0)
        if trs_state is not None:
            declarative_df['trs_state'] = trs_state

        loss_rate_metric = self.metric_engine.compute_metric_result('l1_loss_rate', declarative_df, variables=declarative_variables)

        if not tracker_x.empty:
            yaw_error = np.abs(tracker_x.dropna().astype(float) * fov_h / 2.0)
            yaw_mean = float(np.mean(yaw_error)) if len(yaw_error) else 0.0
            yaw_std = float(np.std(yaw_error)) if len(yaw_error) else 0.0
            metrics.append(
                MetricResult(
                    name="Средняя ошибка наведения по рысканью",
                    metric_id="l1_tracking_error_yaw_mean",
                    value=yaw_mean,
                    threshold=2.0,
                    passed=yaw_mean <= 2.0,
                    unit="град",
                    description="Средняя ошибка наведения по рысканью, рассчитанная из tracker_offset_x и FOV",
                    provenance_type="derived",
                    source_fields=['tracker_offset_x', 'fov_h']
                )
            )
            metrics.append(
                MetricResult(
                    name="СКО ошибки наведения по рысканью",
                    metric_id="l1_tracking_error_yaw_std",
                    value=yaw_std,
                    threshold=2.0,
                    passed=yaw_std <= 2.0,
                    unit="град",
                    description="Волатильность ошибки наведения по рысканью",
                    provenance_type="derived",
                    source_fields=['tracker_offset_x', 'fov_h']
                )
            )

        if not tracker_y.empty:
            pitch_error = np.abs(tracker_y.dropna().astype(float) * fov_v / 2.0)
            pitch_mean = float(np.mean(pitch_error)) if len(pitch_error) else 0.0
            pitch_std = float(np.std(pitch_error)) if len(pitch_error) else 0.0
            metrics.append(
                MetricResult(
                    name="Средняя ошибка наведения по тангажу",
                    metric_id="l1_tracking_error_pitch_mean",
                    value=pitch_mean,
                    threshold=2.0,
                    passed=pitch_mean <= 2.0,
                    unit="град",
                    description="Средняя ошибка наведения по тангажу, рассчитанная из tracker_offset_y и FOV",
                    provenance_type="derived",
                    source_fields=['tracker_offset_y', 'fov_v']
                )
            )
            metrics.append(
                MetricResult(
                    name="СКО ошибки наведения по тангажу",
                    metric_id="l1_tracking_error_pitch_std",
                    value=pitch_std,
                    threshold=2.0,
                    passed=pitch_std <= 2.0,
                    unit="град",
                    description="Волатильность ошибки наведения по тангажу",
                    provenance_type="derived",
                    source_fields=['tracker_offset_y', 'fov_v']
                )
            )

        if len(tracker_x.dropna()) > 0 and len(tracker_y.dropna()) > 0:
            min_len = min(len(tracker_x.dropna()), len(tracker_y.dropna()))
            yaw_component = tracker_x.dropna().astype(float).iloc[:min_len] * fov_h / 2.0
            pitch_component = tracker_y.dropna().astype(float).iloc[:min_len] * fov_v / 2.0
            combined_error = np.sqrt(yaw_component**2 + pitch_component**2)
            combined_mean = float(np.mean(combined_error)) if len(combined_error) else 0.0
            combined_std = float(np.std(combined_error)) if len(combined_error) else 0.0
            metrics.append(
                MetricResult(
                    name="Полная ошибка наведения",
                    metric_id="l1_tracking_error_combined_mean",
                    value=combined_mean,
                    threshold=2.5,
                    passed=combined_mean <= 2.5,
                    unit="град",
                    description="Комбинированная ошибка наведения по рысканью и тангажу",
                    provenance_type="derived",
                    source_fields=['tracker_offset_x', 'tracker_offset_y', 'fov_h', 'fov_v']
                )
            )
            metrics.append(
                MetricResult(
                    name="СКО полной ошибки наведения",
                    metric_id="l1_tracking_error_combined_std",
                    value=combined_std,
                    threshold=2.0,
                    passed=combined_std <= 2.0,
                    unit="град",
                    description="Волатильность полной ошибки наведения",
                    provenance_type="derived",
                    source_fields=['tracker_offset_x', 'tracker_offset_y', 'fov_h', 'fov_v']
                )
            )
            stability_index = 1.0 - (combined_std / (np.mean(np.abs(combined_error)) + 1.0))
            metrics.append(
                MetricResult(
                    name="Индекс стабильности трекинга",
                    metric_id="l1_tracking_stability_index",
                    value=float(stability_index),
                    threshold=0.7,
                    passed=stability_index >= 0.7,
                    unit="",
                    description="Нормированный индекс стабильности трекинга по полной ошибке",
                    provenance_type="derived",
                    source_fields=['tracker_offset_x', 'tracker_offset_y', 'fov_h', 'fov_v']
                )
            )

        if trs_state is not None and len(trs_state) > 0 and np.isfinite(loss_rate_metric.value):
            loss_rate = float(loss_rate_metric.value)
            metrics.append(
                MetricResult(
                    name="Частота потерь цели",
                    metric_id="l1_loss_rate",
                    value=loss_rate,
                    threshold=5.0,
                    passed=loss_rate <= 5.0,
                    unit="%",
                    description="Процент времени без трекинга (trs_state == 0)",
                    provenance_type="native" if 'trs_state' in data.columns else "derived",
                    source_fields=['trs_state'] if 'trs_state' in data.columns else ['trs_status']
                )
            )

        return metrics

    def _analyze_epsilon_raw(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ сырой ошибки ε_raw."""
        epsilon_raw = data['epsilon_raw'].dropna()
        
        if len(epsilon_raw) == 0:
            return []
        
        # Вычисляем RMS
        rms = float(np.sqrt(np.mean(epsilon_raw**2)))
        
        # Вычисляем дополнительные статистики
        std = float(epsilon_raw.std())
        max_val = float(epsilon_raw.max())
        min_val = float(epsilon_raw.min())
        peak_to_peak = float(max_val - min_val)
        
        metrics = [
            self.create_metric(
                name="СКО сырой ошибки",
                value=self._to_degrees(std),
                threshold_key="epsilon_raw_rms_max",
                unit="град",
                description="Стандартное отклонение сырой ошибки"
            ),
            self.create_metric(
                name="Размах сырой ошибки",
                value=self._to_degrees(peak_to_peak),
                threshold_key="epsilon_raw_rms_max",
                unit="град",
                description="Размах (пик-пик) сырой ошибки"
            )
        ]
        
        # Частотный анализ (если есть временная информация)
        if 'timestamp' in data.columns and len(epsilon_raw) > 10:
            try:
                fs = 1.0 / np.mean(np.diff(data['timestamp'].dropna()))
                if fs > 0 and len(epsilon_raw) > 100:
                    f, Pxx = signal.welch(epsilon_raw, fs=fs, nperseg=min(256, len(epsilon_raw)//4))
                    
                    # Энергия в разных частотных диапазонах
                    for i, (f_low, f_high) in enumerate(self.frequency_analysis_bands):
                        mask = (f >= f_low) & (f <= f_high)
                        if np.any(mask):
                            energy = np.trapz(Pxx[mask], f[mask])
                            metrics.append(
                                MetricResult(
                                    name=f"Энергия ошибки {f_low:.1f}-{f_high:.1f} Гц",
                                    value=float(energy),
                                    threshold=float('inf'),
                                    passed=True,
                                    unit="град²/Гц",
                                    description=f"Энергия сырой ошибки в диапазоне {f_low:.1f}-{f_high:.1f} Гц"
                                )
                            )
            except ImportError:
                logger.warning("scipy не установлен, пропускаем частотный анализ")
            except Exception as e:
                logger.warning(f"Ошибка частотного анализа: {e}")
        
        return metrics
    
    def _analyze_epsilon_filtered(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ фильтрованной ошибки ε_filtered."""
        epsilon_filtered = data['epsilon_filtered'].dropna()
        
        if len(epsilon_filtered) == 0:
            return []
        
        # Вычисляем RMS
        rms = float(np.sqrt(np.mean(epsilon_filtered**2)))
        
        # Вычисляем коэффициент снижения ошибки после фильтрации
        reduction_ratio = 0.0
        if 'epsilon_raw' in data.columns:
            epsilon_raw = data['epsilon_raw'].dropna()
            if len(epsilon_raw) > 0 and rms > 0:
                raw_rms = np.sqrt(np.mean(epsilon_raw**2))
                if raw_rms > 0:
                    reduction_ratio = float(rms / raw_rms)
        
        metrics = [
            self.create_metric(
                name="Коэффициент снижения ошибки",
                value=reduction_ratio,
                threshold_key="epsilon_filtered_rms_max",
                unit="",
                description="Отношение RMS фильтрованной ошибки к RMS сырой ошибки"
            )
        ]
        
        return metrics
    
    def _analyze_kalman_performance(self, data: pd.DataFrame) -> List[MetricResult]:
        """Оценка работы фильтра Калмана."""
        if 'epsilon_raw' not in data.columns or 'epsilon_filtered' not in data.columns:
            return []
        
        epsilon_raw = data['epsilon_raw'].dropna()
        epsilon_filtered = data['epsilon_filtered'].dropna()
        
        if len(epsilon_raw) < 10 or len(epsilon_filtered) < 10:
            return []
        
        # Оцениваем коэффициент Калмана по корреляции
        min_len = min(len(epsilon_raw), len(epsilon_filtered))
        corr = np.corrcoef(epsilon_raw[:min_len], epsilon_filtered[:min_len])[0, 1]
        
        # Оцениваем запаздывание (лаг)
        lag_time = 0.0
        try:
            cross_corr = signal.correlate(epsilon_raw - epsilon_raw.mean(), 
                                         epsilon_filtered - epsilon_filtered.mean(),
                                         mode='full')
            lags = signal.correlation_lags(len(epsilon_raw), len(epsilon_filtered), mode='full')
            lag = lags[np.argmax(cross_corr)]
            
            if 'timestamp' in data.columns:
                timestamps = data['timestamp'].dropna()
                if len(timestamps) > 1:
                    dt = np.mean(np.diff(timestamps))
                    lag_time = abs(lag * dt)
        except:
            lag_time = 0.0
        
        metrics = [
            MetricResult(
                name="Корреляция сырой/фильтрованной ошибки",
                value=float(corr),
                threshold=0.7,
                passed=abs(corr) >= 0.7,
                unit="",
                description="Корреляция между сырой и фильтрованной ошибкой"
            ),
            MetricResult(
                name="Запаздывание фильтра",
                value=lag_time,
                threshold=0.05,
                passed=lag_time <= 0.05,
                unit="с",
                description="Запаздывание фильтра Калмана"
            )
        ]
        
        return metrics
    
    def _analyze_forcing_effectiveness(self, data: pd.DataFrame) -> List[MetricResult]:
        """Оценка эффективности форсинга."""
        if 'delta_yaw_speed' not in data.columns or 'epsilon_dot' not in data.columns:
            return []
        
        delta_yaw_speed = data['delta_yaw_speed'].dropna()
        epsilon_dot = data['epsilon_dot'].dropna()
        
        if len(delta_yaw_speed) < 10 or len(epsilon_dot) < 10:
            return []
        
        # Корреляция между производной ошибки и форсингом
        min_len = min(len(delta_yaw_speed), len(epsilon_dot))
        corr = np.corrcoef(delta_yaw_speed[:min_len], epsilon_dot[:min_len])[0, 1]
        
        return [
            MetricResult(
                name="Корреляция форсинг/производная ошибки",
                value=float(corr),
                threshold=0.7,
                passed=abs(corr) >= 0.7,
                unit="",
                description="Корреляция между форсингом и производной ошибки"
            )
        ]
    
    def _analyze_pid_performance(self, data: pd.DataFrame) -> List[MetricResult]:
        """Оценка работы PID-контроллера."""
        if 'epsilon_filtered' not in data.columns:
            return []
        
        epsilon_filtered = data['epsilon_filtered'].dropna()
        
        if len(epsilon_filtered) < 20:
            return []
        
        rms_values = []
        for i in range(len(epsilon_filtered) - self.window_size + 1):
            window = epsilon_filtered.iloc[i:i+self.window_size]
            rms = np.sqrt(np.mean(window**2))
            rms_values.append(rms)
        
        if len(rms_values) > 0:
            max_value = np.max(np.abs(epsilon_filtered))
            steady_state_value = np.mean(np.abs(epsilon_filtered[-self.window_size:])) if len(epsilon_filtered) >= self.window_size else 0
            overshoot = (max_value - steady_state_value) / steady_state_value if steady_state_value > 0 else 0
            steady_state_error = np.mean(np.abs(epsilon_filtered[-self.window_size:])) if len(epsilon_filtered) >= self.window_size else 0
        else:
            overshoot = 0.0
            steady_state_error = 0.0
        
        return [
            self.create_metric(
                name="Перерегулирование PID",
                value=overshoot,
                threshold_key="pid_overshoot_max",
                unit="",
                description="Перерегулирование PID-контроллера"
            ),
            self.create_metric(
                name="Стационарная ошибка PID",
                value=self._to_degrees(steady_state_error),
                threshold_key="steady_state_error_max",
                unit="град",
                description="Стационарная ошибка PID-контроллера"
            )
        ]
    
    def _analyze_control_performance(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ метрик управления: PWM, задержка, резонанс."""
        metrics = []
        
        # 1. Ошибка слежения по осям (tracking error)
        tracking_error_metrics = self._analyze_tracking_error(data)
        metrics.extend(tracking_error_metrics)
        
        # 2. Задержка контура
        latency_metrics = self._analyze_loop_delay(data)
        metrics.extend(latency_metrics)
        
        # 3. Обнаружение резонанса
        resonance_metrics = self._detect_resonance(data)
        metrics.extend(resonance_metrics)
        
        return metrics
    
    def _analyze_tracking_error(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ ошибки слежения по осям."""
        metrics = []

        # Для пользовательского списка оставляем только одну каноническую метрику на ось.
        # Приоритет: tracking_error_* как более явная каноническая ошибка, затем target_angle_*.
        axis_candidates = {
            'Крен': ['tracking_error_roll', 'target_angle_roll'],
            'Тангаж': ['tracking_error_pitch', 'target_angle_pitch'],
            'Рыскание': ['tracking_error_yaw', 'target_angle_yaw'],
        }

        axis_metric_ids = {
            'Рыскание': 'l1_tracking_error_yaw_mean',
            'Тангаж': 'l1_tracking_error_pitch_mean',
        }

        for axis, candidates in axis_candidates.items():
            selected_field = next((field for field in candidates if field in data.columns), None)
            if selected_field is None:
                continue

            error_vals = pd.to_numeric(data[selected_field], errors='coerce').dropna()
            if len(error_vals) == 0:
                continue

            rms = float(np.sqrt(np.mean(error_vals**2)))
            metric_kwargs = dict(
                name=f"Ошибка слежения ({axis})",
                value=rms,
                threshold_key="tracking_error_rms_max",
                unit="град",
                description=f"RMS ошибки слежения по оси {axis}"
            )
            if axis in axis_metric_ids:
                metric_kwargs['metric_id'] = axis_metric_ids[axis]
            metrics.append(self.create_metric(**metric_kwargs))
        
        return metrics
    
    def _analyze_loop_delay(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ задержки контура управления."""
        metrics = []
        
        # Поля для расчёта задержки
        cmd_fields = ['GIMBAL_CMD_ROLL', 'GIMBAL_CMD_PITCH', 'GIMBAL_CMD_YAW']
        gyro_fields = ['GYRO_ROLL', 'GYRO_PITCH', 'GYRO_YAW']
        
        for cmd_field, gyro_field in zip(cmd_fields, gyro_fields):
            if cmd_field not in data.columns or gyro_field not in data.columns:
                continue
            
            cmd_vals = data[cmd_field].dropna()
            gyro_vals = data[gyro_field].dropna()
            
            if len(cmd_vals) < 10 or len(gyro_vals) < 10:
                continue
            
            # Простой расчёт задержки через кросс-корреляцию
            try:
                # Нормализуем данные
                cmd_norm = cmd_vals - np.mean(cmd_vals)
                gyro_norm = gyro_vals - np.mean(gyro_vals)
                
                # Вычисляем кросс-корреляцию
                cross_corr = np.correlate(cmd_norm, gyro_norm, mode='full')
                lag = np.argmax(cross_corr) - (len(cmd_norm) - 1)
                
                # Преобразуем лаг во время (предполагаем 100 Гц)
                delay_ms = abs(lag) * 10
                
                # Определяем ось
                if 'ROLL' in cmd_field:
                    axis = "Крен"
                elif 'PITCH' in cmd_field:
                    axis = "Тангаж"
                else:
                    axis = "Рыскание"
                
                metrics.append(
                    MetricResult(
                        name=f"Задержка контура ({axis})",
                        value=float(delay_ms),
                        threshold=50.0,  # 50 мс
                        passed=delay_ms <= 50.0,
                        unit="мс",
                        description=f"Задержка контура управления по оси {axis}"
                    )
                )
            except Exception as e:
                logger.warning(f"Ошибка расчёта задержки для {cmd_field}: {e}")
        
        return metrics
    
    def _detect_resonance(self, data: pd.DataFrame) -> List[MetricResult]:
        """Обнаружение резонанса в сигнале гироскопа."""
        metrics = []
        
        # Проверяем наличие данных
        gyro_fields = ['GYRO_ROLL', 'GYRO_PITCH', 'GYRO_YAW']
        
        for gyro_field in gyro_fields:
            if gyro_field not in data.columns:
                continue
            
            gyro_vals = data[gyro_field].dropna()
            if len(gyro_vals) < 100:
                continue
            
            # Вычисляем спектр
            try:
                fs = 1.0 / np.mean(np.diff(data['timestamp'].dropna())) if 'timestamp' in data.columns else 100.0
                f, Pxx = signal.welch(gyro_vals, fs=fs, nperseg=min(256, len(gyro_vals)//4))
                
                # Ищем пики в диапазоне 5-30 Гц
                resonance_mask = (f >= 5.0) & (f <= 30.0)
                if np.any(resonance_mask):
                    peak_idx = np.argmax(Pxx[resonance_mask]) + np.where(resonance_mask)[0][0]
                    peak_freq = f[peak_idx]
                    peak_power = Pxx[peak_idx]
                    
                    # Определяем ось
                    if 'ROLL' in gyro_field:
                        axis = "Крен"
                    elif 'PITCH' in gyro_field:
                        axis = "Тангаж"
                    else:
                        axis = "Рыскание"
                    
                    metrics.append(
                        MetricResult(
                            name=f"Резонанс ({axis})",
                            value=float(peak_freq),
                            threshold=30.0,
                            passed=peak_freq <= 30.0,
                            unit="Гц",
                            description=f"Пик мощности на частоте {peak_freq:.1f} Гц по оси {axis}"
                        )
                    )
                else:
                    # Резонанса нет
                    if 'ROLL' in gyro_field:
                        axis = "Крен"
                    elif 'PITCH' in gyro_field:
                        axis = "Тангаж"
                    else:
                        axis = "Рыскание"
                    
                    metrics.append(
                        MetricResult(
                            name=f"Резонанс ({axis})",
                            value=0.0,
                            threshold=30.0,
                            passed=True,
                            unit="Гц",
                            description=f"Резонанс не обнаружен по оси {axis}"
                        )
                    )
            except Exception as e:
                logger.warning(f"Ошибка расчёта резонанса для {gyro_field}: {e}")
        
        return metrics
    
    def _append_declarative_metrics(self, data: pd.DataFrame, existing_metrics: List[MetricResult]) -> List[MetricResult]:
        """Добавляет точечно вычисленные declarative-метрики из MetricEngine.

        На этом этапе переносим только безопасные кандидаты уровня L1,
        которые уже описаны в YAML и не требуют дополнительной доменной логики.
        """
        candidate_metrics = [
            ('l1_tracking_error_yaw_mean', 'tracker_offset_x'),
            ('l1_tracking_error_yaw_std', 'tracker_offset_x'),
            ('l1_tracking_error_pitch_mean', 'tracker_offset_y'),
            ('l1_tracking_error_pitch_std', 'tracker_offset_y'),
            ('l1_tracking_error_combined_mean', 'tracker_offset_x'),
            ('l1_tracking_error_combined_std', 'tracker_offset_x'),
            ('l1_tracking_stability_index', 'tracker_offset_x'),
            ('l1_tracking_loss_rate', 'trs_state'),
            ('l1_loss_rate', 'trs_state'),
            ('l1_stability_index', 'error_yaw_raw'),
        ]
        return self.metric_engine.append_declarative_metric_results(
            data,
            existing_metrics,
            candidate_metrics,
            variables={'fov_h': self._get_fov_value(data, 'h'), 'fov_v': self._get_fov_value(data, 'v')},
        )

    def _to_degrees(self, value: float) -> float:
        """Приведение значения из радиан в градусы с использованием UnitConverter."""
        try:
            return UnitConverter.convert_angle(value, from_unit="rad", to_unit="deg")
        except Exception:
            return value

    def _to_radians(self, value: float) -> float:
        """Приведение значения из градусов в радианы с использованием UnitConverter."""
        try:
            return UnitConverter.convert_angle(value, from_unit="deg", to_unit="rad")
        except Exception:
            return value
    
    def generate_detailed_report(self, result: LevelResult) -> str:
        """Генерация детального текстового отчёта по результатам анализа."""
        report_lines = []
        
        report_lines.append("=" * 60)
        report_lines.append("ОТЧЁТ УРОВНЯ 1: АНАЛИЗ ВХОДОВ САУ")
        report_lines.append(f"Парадигма: {self.paradigm}")
        report_lines.append(f"Общий скор: {result.overall_score:.2%}")
        report_lines.append(f"Статус: {'ПРОЙДЕНО' if result.passed else 'НЕ ПРОЙДЕНО'}")
        report_lines.append("=" * 60)
        
        # Группируем метрики по категориям
        categories = {
            "Сырая ошибка": [],
            "Фильтрованная ошибка": [],
            "Фильтр Калмана": [],
            "Форсинг": [],
            "PID-контроллер": [],
            "Управление": []
        }
        
        for metric in result.metrics:
            name = metric.name.lower()
            if "сырой" in name or "raw" in name:
                categories["Сырая ошибка"].append(metric)
            elif "фильтрованной" in name or "filtered" in name:
                categories["Фильтрованная ошибка"].append(metric)
            elif "калман" in name or "kalman" in name or "фильтр" in name:
                categories["Фильтр Калмана"].append(metric)
            elif "форсинг" in name or "forcing" in name:
                categories["Форсинг"].append(metric)
            elif "pid" in name or "установление" in name or "перерегулирование" in name:
                categories["PID-контроллер"].append(metric)
            elif "ошибка слежения" in name or "tracking error" in name:
                categories["Управление"].append(metric)
            elif "насыщение pwm" in name or "pwm saturation" in name:
                categories["Управление"].append(metric)
            elif "задержка" in name or "latency" in name:
                categories["Управление"].append(metric)
            elif "резонанс" in name or "resonance" in name:
                categories["Управление"].append(metric)
            else:
                categories["Управление"].append(metric)
        
        # Выводим метрики по категориям
        for category_name, category_metrics in categories.items():
            if not category_metrics:
                continue
                
            report_lines.append(f"\n{category_name.upper()}:")
            report_lines.append("-" * 40)
            
            for metric in category_metrics:
                status = "✅" if metric.passed else "❌"
                report_lines.append(
                    f"  {status} {metric.name}: {metric.value:.4f} {metric.unit} "
                    f"(порог: {metric.threshold:.4f})"
                )
                if metric.description:
                    report_lines.append(f"     {metric.description}")
        
        # Сводка
        report_lines.append("\n" + "=" * 60)
        report_lines.append("СВОДКА:")
        passed_count = sum(1 for m in result.metrics if m.passed)
        total_count = len(result.metrics)
        report_lines.append(f"  Пройдено метрик: {passed_count}/{total_count} ({passed_count/total_count:.1%})")
        report_lines.append(f"  Общий скор уровня: {result.overall_score:.2%}")
        
        if result.passed:
            report_lines.append("  ✅ Уровень 1 пройден успешно")
        else:
            report_lines.append("  ❌ Уровень 1 не пройден")
            
            # Рекомендации по улучшению
            failed_metrics = [m for m in result.metrics if not m.passed]
            if failed_metrics:
                report_lines.append("\n  РЕКОМЕНДАЦИИ ПО УЛУЧШЕНИЮ:")
                for metric in failed_metrics[:3]:
                    report_lines.append(f"    • {metric.name}: {metric.value:.4f} > {metric.threshold:.4f}")
        
        report_lines.append("=" * 60)
        
        return "\n".join(report_lines)
