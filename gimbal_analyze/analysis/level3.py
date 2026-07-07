"""
Модуль вычисления метрик Уровня 3 (Граничные режимы).
Реализован как класс Level3BoundaryAnalyzer с наследованием от BaseAnalyzer.
"""
import numpy as np
import pandas as pd
from typing import Dict, Any, List, Optional, Union
import logging

from gimbal_analyze.analysis.base_analyzer import BaseAnalyzer, LevelResult, MetricResult
from gimbal_analyze.analysis.config import get_level_thresholds
from gimbal_analyze.analysis.confidence_calculator import ConfidenceResult
from gimbal_analyze.analysis.metric_engine import MetricEngine

logger = logging.getLogger(__name__)




def compute_level3_metrics(rt_data: Dict[str, Dict[str, np.ndarray]]) -> Dict[str, Any]:
    """
    Вычисление метрик Уровня 3.
    Обертка над Level3BoundaryAnalyzer для обратной совместимости.
    """
    analyzer = Level3BoundaryAnalyzer()
    return analyzer.analyze(rt_data).metadata


class Level3BoundaryAnalyzer(BaseAnalyzer):
    """
    Анализатор Уровня 3 - Граничные режимы.
    
    Метрики:
    - max_los_rate: максимальный LOS-rate, при котором система ещё работает
    - gimbal_vs_planes_transition: точка перехода "подвес против плоскостей"
    - vibration_peaks: наличие пиков вибрации в спектре gyro
    - forcing_analysis: анализ форсинга
    """
    
    def __init__(self, confidence_calculator=None):
        """
        Инициализация анализатора L3.
        
        Args:
            confidence_calculator: Экземпляр ConfidenceCalculator для вычисления доверенности
        """
        super().__init__(
            level=3,
            name="Boundary Modes",
            paradigm="attack",
            confidence_calculator=confidence_calculator
        )
        # Declarative-слой используется точечно для безопасной миграции L3-метрик.
        self.metric_engine = MetricEngine()
    
    def analyze(self, data: Union[pd.DataFrame, Dict[str, Any]]) -> LevelResult:
        """
        Основной метод анализа.
        
        Args:
            data: Данные для анализа (DataFrame или словарь)
            
        Returns:
            LevelResult: Результат анализа уровня
        """
        # Преобразуем данные в словарь, если это DataFrame
        if isinstance(data, pd.DataFrame):
            rt_data = self._dataframe_to_dict(data)
        else:
            rt_data = data
        
        # Вычисляем все метрики
        max_los_rate = self._compute_max_los_rate(rt_data)
        gimbal_vs_planes = self._compute_gimbal_vs_planes(rt_data)
        vibration_peaks = self._detect_vibration_peaks(rt_data)
        forcing_analysis = self._analyze_forcing(rt_data)
        
        # Создаём метрики результата
        metrics = []
        
        # max_los_rate — только если данные доступны
        if not np.isnan(max_los_rate):
            metrics.append(MetricResult(
                name="max_los_rate",
                metric_id="l3_max_los_rate",
                value=max_los_rate,
                threshold=10.0,
                passed=max_los_rate <= 10.0,
                unit="deg/s",
                description="Максимальный LOS-rate, при котором система ещё работает",
                score_metric=False,
            ))
        
        # gimbal_vs_planes — только если есть данные моторов в rt_data
        motor_keys = [k for k in rt_data.keys() if 'motor' in k.lower()]
        if motor_keys and not all(len(rt_data[k].get('values',[])) == 0 for k in motor_keys[:1]):
            gimbal_vs_planes_passed = (
                gimbal_vs_planes["gimbal_saturation_events"] < 5 and
                gimbal_vs_planes["plane_saturation_events"] < 5 and
                gimbal_vs_planes["combined_events"] == 0
            )
            metrics.append(MetricResult(
                name="gimbal_vs_planes",
                metric_id="l3_gimbal_vs_planes",
                value=1.0 if gimbal_vs_planes_passed else 0.0,
                threshold=1.0,
                passed=gimbal_vs_planes_passed,
                unit="binary",
                description="Отсутствие конфликтов насыщения подвеса и плоскостей",
                score_metric=False,
            ))
        
        # vibration_peaks — только если есть данные гироскопа в rt_data
        gyro_keys = [k for k in rt_data.keys() if 'gyro' in k.lower()]
        if gyro_keys and not all(len(rt_data[k].get('values',[])) == 0 for k in gyro_keys[:1]):
            total_peaks = sum(len(v) for v in vibration_peaks.values())
            vibration_passed = total_peaks == 0
            metrics.append(MetricResult(
                name="vibration_peaks",
                metric_id="l3_vibration_peaks",
                value=1.0 if vibration_passed else 0.0,
                threshold=1.0,
                passed=vibration_passed,
                unit="binary",
                description="Отсутствие пиков вибрации в диапазоне 10-100 Гц",
                score_metric=False,
            ))
        
        # forcing_analysis
        forcing_passed = not forcing_analysis.get("forcing_present", False)
        metrics.append(MetricResult(
            name="forcing_analysis",
            metric_id="l3_forcing_analysis",
            value=1.0 if forcing_passed else 0.0,
            threshold=1.0,
            passed=forcing_passed,
            unit="binary",
            description="Отсутствие форсинга",
            score_metric=False,
        ))

        # 5. Точечный перенос декларативных L3-метрик в runtime path.
        metrics.extend(self._append_declarative_metrics(rt_data, metrics))
        
        # Создаём результат уровня
        result = LevelResult(
            level=self.level,
            name=self.name,
            metrics=metrics
        )
        result.calculate_overall_score()
        
        # Добавляем метаданные
        result.metadata = {
            "max_los_rate": max_los_rate,
            "gimbal_vs_planes": gimbal_vs_planes,
            "vibration_peaks": vibration_peaks,
            "forcing_analysis": forcing_analysis
        }
        
        return result
    
    def _dataframe_to_dict(self, df: pd.DataFrame) -> Dict[str, Dict[str, np.ndarray]]:
        """
        Преобразование DataFrame в словарь формата rt_data.
        
        Args:
            df: DataFrame с данными
            
        Returns:
            Словарь с ключами 'timestamps' и 'values'
        """
        rt_data = {}
        for col in df.columns:
            if col == 'timestamp':
                rt_data['timestamps'] = df[col].values
            else:
                rt_data[col] = {
                    'timestamps': df['timestamp'].values,
                    'values': df[col].values
                }
        return rt_data

    def _rt_data_to_dataframe(self, rt_data: Dict[str, Dict[str, np.ndarray]]) -> pd.DataFrame:
        """Преобразует rt_data в DataFrame для MetricEngine."""
        frame: Dict[str, Any] = {}
        for key, payload in rt_data.items():
            if key == 'timestamps':
                frame['timestamp'] = np.asarray(payload)
                continue
            if isinstance(payload, dict) and 'values' in payload:
                frame[key] = np.asarray(payload['values'])
        return pd.DataFrame(frame)

    def _append_declarative_metrics(self, rt_data: Dict[str, Dict[str, np.ndarray]], existing_metrics: List[MetricResult]) -> List[MetricResult]:
        """Добавляет безопасные declarative-метрики уровня L3 через MetricEngine."""
        data = self._rt_data_to_dataframe(rt_data)
        candidate_metrics = [
            ('l3_gyro_stability_roll', 'gyro_roll'),
            ('l3_gyro_stability_pitch', 'gyro_pitch'),
            ('l3_gyro_stability_yaw', 'gyro_yaw'),
            ('l3_accel_vibration_roll', 'acc_roll'),
            ('l3_accel_vibration_pitch', 'acc_pitch'),
            ('l3_accel_vibration_yaw', 'acc_yaw'),
        ]
        return self.metric_engine.append_declarative_metric_results(
            data,
            existing_metrics,
            candidate_metrics,
        )
    
    def _compute_max_los_rate(self, rt_data: Dict) -> float:
        """
        Определение максимального LOS-rate, при котором система ещё не теряет цель.
        """
        tracking_fields = {
            "detected": ["tracking_detected", "TRACKING_DETECTED"],
            "offset_x": ["tracker_offset_x", "TRACKING_TARGET_X"],
            "offset_y": ["tracker_offset_y", "TRACKING_TARGET_Y"],
            "correlation": ["tracking_correlation_score", "TRACKING_CORRELATION_SCORE"]
        }
        
        available_fields = {}
        for key, field_options in tracking_fields.items():
            for field in field_options:
                if field in rt_data:
                    available_fields[key] = field
                    break
        
        required = ["detected", "offset_x", "offset_y"]
        if not all(key in available_fields for key in required):
            return np.nan
        
        detected_field = available_fields["detected"]
        offset_x_field = available_fields["offset_x"]
        offset_y_field = available_fields["offset_y"]
        
        detected = rt_data[detected_field]["values"]
        target_x = rt_data[offset_x_field]["values"]
        target_y = rt_data[offset_y_field]["values"]
        timestamps = rt_data[offset_x_field]["timestamps"]
        
        if len(detected) < 2:
            return np.nan
        
        angle = np.sqrt(target_x**2 + target_y**2)
        dt = np.diff(timestamps)
        dangle = np.diff(angle)
        with np.errstate(divide='ignore', invalid='ignore'):
            los_rate = np.abs(dangle / dt)
        
        valid = (detected[:-1] == 1)
        if "correlation" in available_fields:
            correlation_field = available_fields["correlation"]
            score = rt_data[correlation_field]["values"][:-1]
            valid = valid & (score > 0.5)
        
        if not np.any(valid):
            return np.nan
        
        return float(np.max(los_rate[valid]))
    
    def _compute_gimbal_vs_planes(self, rt_data: Dict) -> Dict[str, Any]:
        """
        Анализ переходной точки: когда motor_power > 90%, а PWM ещё имеет запас.
        """
        result = {
            "gimbal_saturation_events": 0,
            "plane_saturation_events": 0,
            "combined_events": 0,
            "transition_points": [],
        }
        
        motor_fields = ["motor_power_roll", "motor_power_pitch", "motor_power_yaw",
                       "MOTOR_POWER_ROLL", "MOTOR_POWER_PITCH", "MOTOR_POWER_YAW"]
        pwm_fields = ["roll_pwm", "pitch_pwm", "yaw_pwm",
                     "PWM_AILERON", "PWM_ELEVATOR", "PWM_RUDDER"]
        
        motor_key = None
        pwm_key = None
        
        for field in motor_fields:
            if field in rt_data:
                motor_key = field
                break
        
        for field in pwm_fields:
            if field in rt_data:
                pwm_key = field
                break
        
        if not motor_key or not pwm_key:
            return result
        
        motor_vals = rt_data[motor_key]["values"]
        pwm_vals = rt_data[pwm_key]["values"]
        timestamps = rt_data[motor_key]["timestamps"]
        
        if len(motor_vals) == 0 or len(pwm_vals) == 0:
            return result
        
        motor_norm = motor_vals / 100.0 if np.max(motor_vals) > 1 else motor_vals

        # PWM saturation: сравниваем с пределами ШИМ-диапазона (1000-2000 мкс).
        # Насыщение — когда PWM в пределах 5% от верхней или нижней границы.
        pwm_min, pwm_max = 1000.0, 2000.0
        pwm_range = pwm_max - pwm_min
        pwm_lower_saturated = pwm_vals < (pwm_min + 0.05 * pwm_range)  # < 1050
        pwm_upper_saturated = pwm_vals > (pwm_max - 0.05 * pwm_range)  # > 1950
        pwm_saturated = pwm_lower_saturated | pwm_upper_saturated

        # Motor saturation: значения > 90% от максимума (uint8: > 229 из 255)
        saturation_threshold = 0.9
        motor_saturated = motor_norm > saturation_threshold
        
        result["gimbal_saturation_events"] = int(np.sum(motor_saturated))
        result["plane_saturation_events"] = int(np.sum(pwm_saturated))
        result["combined_events"] = int(np.sum(motor_saturated & pwm_saturated))
        
        if len(motor_saturated) > 1:
            transitions = np.where(np.diff(motor_saturated.astype(int)) == 1)[0]
            result["transition_points"] = timestamps[transitions].tolist()
        
        return result
    
    def _detect_vibration_peaks(self, rt_data: Dict, freq_range=(10, 100)) -> Dict[str, Any]:
        """
        Обнаружение пиков вибрации в спектре gyro.
        """
        gyro_axes = ["gyro_roll", "gyro_pitch", "gyro_yaw",
                    "GYRO_X", "GYRO_Y", "GYRO_Z",
                    "GYRO_ROLL", "GYRO_PITCH", "GYRO_YAW"]
        
        peaks = {}
        
        for axis in gyro_axes:
            if axis not in rt_data:
                continue
            
            vals = rt_data[axis]["values"]
            timestamps = rt_data[axis]["timestamps"]
            
            if len(vals) < 100:
                continue
            
            dt = np.mean(np.diff(timestamps))
            if dt <= 0:
                continue
            fs = 1.0 / dt
            
            n = len(vals)
            freqs = np.fft.rfftfreq(n, dt)
            fft_vals = np.abs(np.fft.rfft(vals))
            
            mask = (freqs >= freq_range[0]) & (freqs <= freq_range[1])
            if not np.any(mask):
                continue
            
            freqs_sub = freqs[mask]
            fft_sub = fft_vals[mask]
            
            threshold = np.median(fft_sub) + 3 * np.std(fft_sub)
            
            peak_indices = []
            for i in range(1, len(fft_sub) - 1):
                if fft_sub[i] > fft_sub[i-1] and fft_sub[i] > fft_sub[i+1] and fft_sub[i] > threshold:
                    if not peak_indices or (i - peak_indices[-1]) >= 10:
                        peak_indices.append(i)
            
            peak_freqs = freqs_sub[peak_indices].tolist()
            peaks[axis] = peak_freqs
        
        return peaks
    
    def _analyze_forcing(self, rt_data: Dict) -> Dict[str, Any]:
        """
        Анализ форсинга (forcing) - компонентов форсирующего воздействия.
        """
        result = {
            "forcing_present": False,
            "forcing_components": [],
            "max_forcing_values": {},
            "forcing_correlation_with_error": {},
            "forcing_statistics": {}
        }
        
        forcing_fields = [
            "frc_stretcher",
            "frc_integral",
            "frc_sum",
            "frc_prop",
            "frc_diff"
        ]
        
        forcing_alt_fields = {
            "KLIN_FORSING_STRETCHER": "frc_stretcher",
            "KLIN_FORSING_INTEGRAL": "frc_integral",
            "KLIN_FORSING_SUM": "frc_sum",
            "KLIN_FORSING_PROP": "frc_prop",
            "KLIN_FORSING_DIFF": "frc_diff"
        }
        
        available_forcing_fields = []
        
        for field in forcing_fields:
            if field in rt_data:
                available_forcing_fields.append(field)
        
        for old_name, new_name in forcing_alt_fields.items():
            if old_name in rt_data and new_name not in rt_data:
                available_forcing_fields.append(new_name)
        
        if not available_forcing_fields:
            return result

        # Форсинг считается активным, если значения реально меняются (не константы)
        # и амплитуда значима (> 0.01).
        forcing_active = False
        for field in available_forcing_fields:
            actual_field = field
            if field in forcing_alt_fields.values():
                for old_name, new_name in forcing_alt_fields.items():
                    if new_name == field and old_name in rt_data:
                        actual_field = old_name
                        break

            if actual_field not in rt_data:
                continue

            values = np.asarray(rt_data[actual_field]["values"], dtype=float)
            if len(values) == 0:
                continue

            if np.std(values) > 0.01 and np.max(np.abs(values)) > 0.01:
                forcing_active = True
                break

        if not forcing_active:
            return result

        result["forcing_present"] = True
        result["forcing_components"] = available_forcing_fields

        for field in available_forcing_fields:
            actual_field = field
            if field in forcing_alt_fields.values():
                for old_name, new_name in forcing_alt_fields.items():
                    if new_name == field and old_name in rt_data:
                        actual_field = old_name
                        break

            if actual_field not in rt_data:
                continue

            values = rt_data[actual_field]["values"]
            if len(values) == 0:
                continue

            max_val = float(np.max(np.abs(values)))
            result["max_forcing_values"][field] = max_val
            
            result["forcing_statistics"][field] = {
                "mean": float(np.mean(values)),
                "std": float(np.std(values)),
                "min": float(np.min(values)),
                "max": float(np.max(values)),
                "rms": float(np.sqrt(np.mean(values**2)))
            }
            
            error_fields = ["target_angle_yaw", "target_angle_pitch", "target_angle_roll",
                           "tracking_error_yaw", "tracking_error_pitch", "tracking_error_roll"]
            
            for error_field in error_fields:
                if error_field in rt_data:
                    error_values = rt_data[error_field]["values"]
                    if len(error_values) >= 10 and len(values) >= 10:
                        min_len = min(len(values), len(error_values))
                        corr = np.corrcoef(values[:min_len], error_values[:min_len])[0, 1]
                        if not np.isnan(corr):
                            result["forcing_correlation_with_error"][f"{field}_{error_field}"] = float(corr)
                            break
        
        return result




if __name__ == "__main__":
    # Простой тест
    import sys
    sys.path.insert(0, '.')
    
    # Mock данные с исправленными полями
    n = 500
    timestamps = np.linspace(0, 5, n)
    rt_data = {
        "tracking_detected": {
            "timestamps": timestamps,
            "values": np.ones(n, dtype=int)
        },
        "tracker_offset_x": {
            "timestamps": timestamps,
            "values": np.sin(2 * np.pi * 0.5 * timestamps) * 5.0
        },
        "tracker_offset_y": {
            "timestamps": timestamps,
            "values": np.cos(2 * np.pi * 0.5 * timestamps) * 5.0
        },
        "motor_power_roll": {
            "timestamps": timestamps,
            "values": np.random.uniform(0, 100, n)
        },
        "roll_pwm": {
            "timestamps": timestamps,
            "values": np.random.uniform(0, 100, n)
        },
        "gyro_roll": {
            "timestamps": timestamps,
            "values": np.sin(2 * np.pi * 25 * timestamps) + 0.1 * np.random.randn(n)
        },
        "frc_stretcher": {
            "timestamps": timestamps,
            "values": np.random.uniform(-10, 10, n)
        },
        "frc_integral": {
            "timestamps": timestamps,
            "values": np.random.uniform(-5, 5, n)
        },
        "target_angle_yaw": {
            "timestamps": timestamps,
            "values": np.random.uniform(-2, 2, n)
        }
    }
    
    analyzer = Level3BoundaryAnalyzer()
    result = analyzer.analyze(rt_data)
    
    print("Метрики Уровня 3:")
    print(f"  Overall score: {result.overall_score}")
    print(f"  Passed: {result.passed}")
    print(f"  Metrics:")
    for metric in result.metrics:
        print(f"    {metric.name}: {metric.value} ({metric.unit}) - {'PASS' if metric.passed else 'FAIL'}")
