"""
Адаптивные анализаторы уровней для работы с reduced данными.

Предоставляет базовый класс и конкретные реализации анализаторов уровней L1-L6,
которые адаптируются к доступным данным и используют конфигурационную систему
для определения метрик и порогов.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Any, Optional, Set, Tuple
import logging
from abc import ABC, abstractmethod

from gimbal_analyze.analysis.base_analyzer import LevelResult, MetricResult
from gimbal_analyze.config import get_hardware_config, get_metric_config
from gimbal_analyze.preprocessing.angular_jump_corrector import AngularJumpCorrector

logger = logging.getLogger(__name__)


class AdaptiveAnalyzer(ABC):
    """Базовый класс адаптивного анализатора уровня."""
    
    def __init__(self, level: int, paradigm: str = "attack"):
        """
        Инициализация адаптивного анализатора.
        
        Args:
            level: Номер уровня (1-6)
            paradigm: Парадигма анализа ("tracking" или "attack")
        """
        self.level = level
        self.paradigm = paradigm
        self.level_name = f"L{level}"
        self.metric_config = get_metric_config()
        self._angular_jump_corrector = AngularJumpCorrector()
        
        # Кэш конфигурации метрик уровня
        self._level_metrics_cache = None
        self._level_config_cache = None
    
    def _filter_by_paradigm(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        Фильтрация данных по парадигме анализа.
        
        Для latch-like boolean полей используем нормализацию до фильтрации,
        чтобы атака/трекинг не ломались на разрозненных событиях и NaN.
        """
        if self.paradigm == "attack" and "att_state" in data.columns:
            att_state = self._normalize_latch_series(data["att_state"])
            if (att_state > 0).any():
                filtered = data.loc[att_state > 0].copy()
                logger.debug(f"Фильтрация att_state > 0: {len(filtered)} строк из {len(data)}")
                return filtered
            logger.debug(f"Все значения att_state <= 0, фильтрация не применяется для уровня {self.level}")
            return data
        elif self.paradigm == "tracking":
            filtered = data
            if "att_state" in filtered.columns:
                att_state = self._normalize_latch_series(filtered["att_state"])
                attack_mask = att_state <= 0
                filtered = filtered.loc[attack_mask].copy()
                logger.debug(
                    f"Фильтрация tracking по att_state <= 0: {len(filtered)} строк из {len(data)}"
                )

            tracking_field = None
            if "trs_status" in filtered.columns:
                tracking_field = "trs_status"
            elif "trs_state" in filtered.columns:
                tracking_field = "trs_state"

            if tracking_field is not None:
                trs_status = self._normalize_latch_series(filtered[tracking_field])
                if (trs_status > 0).any():
                    filtered = filtered.loc[trs_status > 0].copy()
                    logger.debug(f"Фильтрация {tracking_field} > 0: {len(filtered)} строк из {len(data)}")
                    return filtered
                logger.debug(f"Все значения {tracking_field} <= 0, фильтрация не применяется для уровня {self.level}")
                return filtered

            return filtered
        else:
            return data

    def _normalize_latch_series(self, series: pd.Series) -> pd.Series:
        """Нормализует latch-like boolean ряд к 0/1 с удержанием состояния до следующего 0."""
        numeric = pd.to_numeric(series, errors='coerce')
        if numeric.empty:
            return numeric

        state = pd.Series(np.nan, index=numeric.index, dtype=float)
        state[numeric > 0] = 1.0
        state[numeric <= 0] = 0.0
        state = state.ffill().fillna(0.0)
        return state.clip(0.0, 1.0)
    
    def get_level_metrics(self) -> List[str]:
        """
        Получение списка метрик для уровня из конфигурации.
        
        Returns:
            Список имён метрик уровня
        """
        if self._level_metrics_cache is None:
            self._level_metrics_cache = self.metric_config.get_all_metrics(self.level_name)
        return self._level_metrics_cache
    
    def _get_fov_value(self, data: pd.DataFrame, axis: str, default: float) -> float:
        """Получает FOV из данных, hardware-конфига или дефолтного значения."""
        field = 'fov_h' if axis == 'h' else 'fov_v'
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
        except Exception as exc:
            logger.debug("Не удалось получить FOV из hardware_config для axis=%s: %s", axis, exc)

        return default

    def get_level_config(self) -> Optional[Dict[str, Any]]:
        """
        Получение конфигурации уровня.
        
        Returns:
            Конфигурация уровня или None
        """
        if self._level_config_cache is None:
            self._level_config_cache = self.metric_config.get_level_configuration(self.level)
        return self._level_config_cache

    def _get_target_distance_meters(self, data: pd.DataFrame) -> float:
        """Возвращает оценку дальности до цели в метрах из доступных полей."""
        distance_fields = [
            'distance_filtered',
            'ground_distance_target',
            'distance_to_target',
            'target_distance',
        ]
        for distance_field in distance_fields:
            if distance_field in data.columns:
                distance_series = pd.to_numeric(data[distance_field], errors='coerce').dropna()
                if not distance_series.empty:
                    distance_value = float(distance_series.mean())
                    if np.isfinite(distance_value) and distance_value > 0:
                        return distance_value

        if 'uav_alt' in data.columns:
            alt_series = pd.to_numeric(data['uav_alt'], errors='coerce').dropna()
            if not alt_series.empty:
                distance_value = float(alt_series.mean())
                if np.isfinite(distance_value) and distance_value > 0:
                    return distance_value

        return float('nan')

    def get_available_metrics(self, data: pd.DataFrame) -> List[str]:
        """
        Определение доступных для расчёта метрик на основе данных.
        
        Args:
            data: DataFrame с данными
            
        Returns:
            Список доступных метрик
        """
        available_fields = set(data.columns)
        all_metrics = self.get_level_metrics()
        available_metrics = []
        
        for metric_name in all_metrics:
            metric_config = self.metric_config.get_metric_config(metric_name)
            if not metric_config:
                continue
                
            required_fields = metric_config.get('required_fields', [])
            if required_fields:
                field_aliases = self._get_metric_field_aliases(metric_config)
                resolved_required = []
                for field in required_fields:
                    if field in available_fields:
                        resolved_required.append(field)
                        continue
                    alias_candidates = field_aliases.get(field, [])
                    if isinstance(alias_candidates, str):
                        alias_candidates = [alias_candidates]
                    matched = next((alias for alias in alias_candidates if alias in available_fields), None)
                    if matched is not None:
                        resolved_required.append(matched)
                if len(resolved_required) == len(required_fields):
                    available_metrics.append(metric_name)
            else:
                available_metrics.append(metric_name)
        
        return available_metrics
    
    def get_metric_coverage(self, data: pd.DataFrame) -> float:
        """
        Вычисление покрытия данных для уровня.
        
        Args:
            data: DataFrame с данными
            
        Returns:
            Покрытие данных (0.0-1.0)
        """
        all_metrics = self.get_level_metrics()
        if not all_metrics:
            return 0.0
            
        available_metrics = self.get_available_metrics(data)
        return len(available_metrics) / len(all_metrics)
    
    def can_analyze(self, data: pd.DataFrame, min_coverage: float = 0.3) -> bool:
        """
        Проверка возможности анализа уровня.
        
        Args:
            data: DataFrame с данными
            min_coverage: Минимальное покрытие данных для анализа
            
        Returns:
            True если уровень можно анализировать
        """
        coverage = self.get_metric_coverage(data)
        return coverage >= min_coverage
    
    @abstractmethod
    def analyze(self, data: pd.DataFrame) -> LevelResult:
        """
        Анализ уровня с адаптацией к доступным данным.
        
        Args:
            data: DataFrame с данными
            
        Returns:
            Результат анализа уровня
        """
        pass
    
    def _get_metric_field_aliases(self, metric_config: Dict[str, Any]) -> Dict[str, List[str]]:
        """Возвращает карту алиасов required_field -> [aliases] из конфигурации метрики."""
        aliases = metric_config.get('field_aliases', {}) or {}
        if not isinstance(aliases, dict):
            return {}
        normalized: Dict[str, List[str]] = {}
        for key, value in aliases.items():
            if isinstance(value, str):
                normalized[key] = [value]
            elif isinstance(value, list):
                normalized[key] = [str(item) for item in value if item is not None]
            else:
                normalized[key] = [str(value)] if value is not None else []
        return normalized

    def _resolve_metric_source_fields(self, metric_name: str, metric_config: Dict[str, Any], available_fields: Optional[Set[str]] = None) -> List[str]:
        """Резолвит source_fields с учётом alias-ов и доступных колонок."""
        source_fields = list(metric_config.get('source_fields', []) or [])
        if not source_fields:
            source_fields = list(metric_config.get('required_fields', []) or [])
        if not source_fields:
            return []

        available = set(available_fields or [])
        aliases = self._get_metric_field_aliases(metric_config)
        resolved: List[str] = []
        for field in source_fields:
            if field in available or not available:
                resolved.append(field)
                continue
            alias_candidates = aliases.get(field, [])
            matched = next((alias for alias in alias_candidates if alias in available), None)
            resolved.append(matched or field)
        return resolved

    def create_metric_result(self, metric_name: str, value: float,
                           description: str = "") -> MetricResult:
        """
        Создание результата метрики с порогами из конфигурации.
        
        Args:
            metric_name: Имя метрики (YAML key)
            value: Значение метрики
            description: Описание метрики (если пусто — из конфига)
            
        Returns:
            MetricResult с порогами из конфигурации
        """
        metric_config = self.metric_config.get_metric_config(metric_name)
        if not metric_config:
            logger.warning(f"Конфигурация метрики {metric_name} не найдена")
            return MetricResult(
                name=description or metric_name,
                value=value,
                threshold=0.0,
                passed=False,
                unit="unknown",
                description=description or metric_name,
                provenance_type="fallback",
                source_fields=[],
                metric_id=metric_name,
            )
        
        thresholds = metric_config.get('thresholds', {})
        good_threshold = thresholds.get('good', 0.0)
        warning_threshold = thresholds.get('warning', 0.0)
        threshold = warning_threshold if warning_threshold != 0.0 else good_threshold
        units = metric_config.get('units', 'unknown')
        metric_description = description or metric_config.get('description', metric_name)
        provenance_type = metric_config.get('provenance_type', 'derived')
        source_fields = self._resolve_metric_source_fields(metric_name, metric_config)
        if np.isnan(value):
            provenance_type = metric_config.get('fallback_provenance_type', 'fallback')
            fallback_note = metric_config.get('fallback_note')
            if fallback_note and metric_description == metric_config.get('description', metric_name):
                metric_description = f"{metric_description} ({fallback_note})"
            if not source_fields:
                source_fields = list(metric_config.get('required_fields', []))
        passed = value <= threshold if threshold != 0.0 else True
        
        return MetricResult(
            name=metric_description,
            value=value,
            threshold=threshold,
            passed=passed,
            unit=units,
            description=metric_description,
            provenance_type=provenance_type,
            source_fields=source_fields,
            metric_id=metric_name,
        )
    
    def create_partial_result(self, available_metrics: List[str],
                            missing_fields: List[str]) -> LevelResult:
        """
        Создание частичного результата анализа при недостаточных данных.
        
        Args:
            available_metrics: Список доступных метрик
            missing_fields: Список отсутствующих полей
            
        Returns:
            Частичный результат анализа
        """
        metrics = []
        total_metrics = len(self.get_level_metrics()) if self.get_level_metrics() else 0
        coverage = len(available_metrics) / total_metrics if total_metrics else 0.0
        
        # Добавляем информационную метрику о покрытии данных
        metrics.append(
            MetricResult(
                name="Покрытие данных",
                value=coverage * 100,
                threshold=30.0,  # Минимальное покрытие 30%
                passed=coverage >= 0.3,
                unit="%",
                description=f"Покрытие данных для уровня {self.level_name}"
            )
        )
        
        # Добавляем информационную метрику об отсутствующих полях
        if missing_fields:
            metrics.append(
                MetricResult(
                    name="Отсутствующие поля",
                    value=len(missing_fields),
                    threshold=5.0,  # Максимум 5 отсутствующих полей
                    passed=len(missing_fields) <= 5,
                    unit="",
                    description=f"Отсутствуют поля: {', '.join(missing_fields[:5])}"
                )
            )
        
        result = LevelResult(
            level=self.level,
            name=self._get_level_name(),
            metrics=metrics,
            overall_score=coverage * 0.5,  # Частичный скор
            passed=coverage >= 0.3
        )
        
        result.metadata['analysis_status'] = 'partial'
        result.metadata['partial_analysis'] = True
        result.metadata['available_metrics'] = available_metrics
        result.metadata['missing_fields'] = missing_fields
        result.metadata['data_coverage'] = coverage
        result.metadata['total_metrics'] = total_metrics
        result.metadata['partial_reason'] = 'insufficient coverage'
        
        return result
    
    def _get_level_name(self) -> str:
        """Получение названия уровня."""
        level_config = self.get_level_config()
        if level_config:
            return level_config.get('name', f'Уровень {self.level}')
        return f'Уровень {self.level}'

    def _coerce_numeric_series(self, value: Any) -> pd.Series:
        """Приводит значение к одномерной числовой серии."""
        if value is None:
            return pd.Series(dtype=float)
        if isinstance(value, pd.DataFrame):
            if value.shape[1] == 0:
                return pd.Series(dtype=float)
            value = value.iloc[:, 0]
        if isinstance(value, pd.Series):
            series = value
        elif isinstance(value, (list, tuple, np.ndarray)):
            series = pd.Series(value)
        else:
            series = pd.Series([value])
        return pd.to_numeric(series, errors='coerce').astype(float)

    def _prepare_angle_series(self, series: pd.Series) -> pd.Series:
        """
        Circular-aware preprocessing для угловых серий.

        Обычный std()/diff() на циклических углах даёт ложные пики на wrap-around.
        Поэтому перед расчётом метрик нужно приводить углы к непрерывной траектории.
        """
        numeric = self._coerce_numeric_series(series).dropna()
        if numeric.empty:
            return numeric
        try:
            return self._angular_jump_corrector.unwrap_series(numeric)
        except Exception as exc:
            logger.debug("Не удалось применить unwrap_series, fallback на principal-angle: %s", exc)
            return self._principal_angle_series(numeric)

    def _angle_residual(self, target: pd.Series, actual: pd.Series) -> pd.Series:
        """Возвращает круговую ошибку между target и actual в непрерывном виде."""
        target_u = self._prepare_angle_series(target)
        actual_u = self._prepare_angle_series(actual)
        aligned = pd.concat([target_u, actual_u], axis=1).dropna()
        if aligned.empty:
            return pd.Series(dtype=float)
        diff = aligned.iloc[:, 0] - aligned.iloc[:, 1]
        return self._principal_angle_series(diff)

    def _evaluate_calculation(self, calculation: str, data: pd.DataFrame) -> float:
        """
        Вычисление значения метрики на основе формулы.

        Поддерживаемые функции: std, mean, sqrt, abs, sum, max, min.
        Поддерживаемые операторы: +, -, *, /, ** (степень), ^ (заменяется на **).
        Поля данных должны быть столбцами DataFrame.

        Для угловых полей используется circular-aware preprocessing только там,
        где это явно требуется формулой/метрикой.

        Args:
            calculation: Формула расчёта (например, "std(imu_angle_roll)")
            data: DataFrame с данными

        Returns:
            Вычисленное значение или NaN в случае ошибки
        """
        try:
            calculation = calculation.replace('^', '**')

            working_data = data.copy()
            if working_data.columns.duplicated().any():
                duplicated = list(working_data.columns[working_data.columns.duplicated()].unique())
                logger.warning(
                    "Найдены дублирующиеся столбцы в данных для расчёта метрики '%s': %s. "
                    "Оставляем первое вхождение.",
                    calculation,
                    duplicated,
                )
                working_data = working_data.loc[:, ~working_data.columns.duplicated(keep='first')].copy()

            def _safe_std(value: Any) -> float:
                series = self._coerce_numeric_series(value).dropna()
                if series.empty:
                    # Для production-метрик типа PWM variation пустой ряд должен давать
                    # детерминированный нулевой результат, а не NaN, чтобы не ломать
                    # итоговую агрегацию и GUI.
                    return 0.0
                if len(series) == 1:
                    return 0.0
                value = float(series.std(ddof=0))
                return 0.0 if np.isnan(value) else value

            def _safe_mean(value: Any) -> float:
                series = self._coerce_numeric_series(value).dropna()
                if series.empty:
                    return np.nan
                return float(series.mean())

            def _safe_sum(value: Any) -> float:
                series = self._coerce_numeric_series(value).dropna()
                if series.empty:
                    return np.nan
                return float(series.sum())

            def _safe_max(value: Any) -> float:
                series = self._coerce_numeric_series(value).dropna()
                if series.empty:
                    return np.nan
                return float(series.max())

            def _safe_min(value: Any) -> float:
                series = self._coerce_numeric_series(value).dropna()
                if series.empty:
                    return np.nan
                return float(series.min())

            def _circular_std_func(value: Any) -> float:
                series = self._coerce_numeric_series(value).dropna()
                if series.empty:
                    return 0.0
                prepared = self._prepare_angle_series(series)
                prepared = pd.to_numeric(prepared, errors='coerce').dropna()
                if prepared.empty:
                    return 0.0
                if len(prepared) == 1:
                    return 0.0
                value = float(prepared.std(ddof=0))
                return 0.0 if np.isnan(value) else value

            def _circular_rmse_func(value: Any) -> float:
                series = self._coerce_numeric_series(value).dropna()
                if series.empty:
                    return np.nan
                prepared = self._prepare_angle_series(series)
                prepared = pd.to_numeric(prepared, errors='coerce').dropna()
                if prepared.empty:
                    return np.nan
                return float(np.sqrt(np.mean(np.square(prepared))))

            def _count_transitions_func(value: Any) -> float:
                series = self._coerce_numeric_series(value).fillna(0)
                if series.empty:
                    return 0.0
                binary = (series > 0).astype(int)
                return float(((binary.shift(1, fill_value=0) == 0) & (binary == 1)).sum())

            def _weighted_score_func(*values: Any) -> float:
                flattened = []
                for value in values:
                    series = self._coerce_numeric_series(value).dropna()
                    if not series.empty:
                        flattened.append(float(series.mean()))
                if not flattened:
                    return np.nan
                return float(np.mean(flattened))

            context = {
                'std': _safe_std,
                'mean': _safe_mean,
                'sqrt': np.sqrt,
                'abs': np.abs,
                'sum': _safe_sum,
                'max': _safe_max,
                'min': _safe_min,
                'circular_std': _circular_std_func,
                'circular_rmse': _circular_rmse_func,
                'count_transitions': _count_transitions_func,
                'weighted_score': _weighted_score_func,
                'unwrap': self._prepare_angle_series,
                'angle_residual': self._angle_residual,
                'principal_angle': self._principal_angle_series,
                'np': np,
                'pd': pd,
                'data': working_data,
            }

            for col in working_data.columns:
                if col not in context:
                    value = working_data[col]
                    context[col] = value.iloc[:, 0] if isinstance(value, pd.DataFrame) else value

            result = eval(calculation, {"__builtins__": {}}, context)

            if hasattr(result, '__len__') and not np.isscalar(result):
                return float(np.mean(result))
            return float(result)
        except Exception as e:
            logger.warning(f"Ошибка вычисления формулы '{calculation}': {e}")
            return np.nan

    @staticmethod
    def _principal_angle_series(series: pd.Series) -> pd.Series:
        """Приводит угловой ряд к principal-angle диапазону [-180, 180).

        Это полезно для единичных угловых значений, когда нужен кратчайший
        signed угол относительно нуля.
        """
        values = pd.to_numeric(series, errors='coerce').astype(float)
        return ((values + 180.0) % 360.0) - 180.0

    @staticmethod
    def _circular_mean(series: pd.Series) -> float:
        """Вычисляет circular mean для углового ряда в градусах."""
        values = pd.to_numeric(series, errors='coerce').dropna().astype(float)
        if values.empty:
            return np.nan
        radians = np.deg2rad(values.values)
        sin_mean = np.mean(np.sin(radians))
        cos_mean = np.mean(np.cos(radians))
        if np.isclose(sin_mean, 0.0) and np.isclose(cos_mean, 0.0):
            return float(values.mean())
        return float(np.rad2deg(np.arctan2(sin_mean, cos_mean)))

    @classmethod
    def _circular_residual_series(cls, series: pd.Series) -> pd.Series:
        """Возвращает signed residual относительно circular mean.

        Такой residual нужен для std/RMSE по циклическим углам: он сохраняет
        малую разбросанность вокруг wrap-around границы вместо ложного пика.
        """
        values = pd.to_numeric(series, errors='coerce').astype(float)
        mean_angle = cls._circular_mean(values)
        if np.isnan(mean_angle):
            return values
        return ((values - mean_angle + 180.0) % 360.0) - 180.0

    def _principal_angle_difference(self, left: pd.Series, right: pd.Series) -> pd.Series:
        """Возвращает circular-aware signed angular difference между двумя рядами."""
        return self._angle_residual(left, right)


class AdaptiveLevel1Analyzer(AdaptiveAnalyzer):
    """Адаптивный анализатор уровня 1: САУ."""
    
    def __init__(self, paradigm: str = "attack"):
        super().__init__(level=1, paradigm=paradigm)
    
    def analyze(self, data: pd.DataFrame) -> LevelResult:
        """Анализ уровня 1 с адаптацией к доступным данным."""
        # Фильтрация данных по парадигме
        filtered_data = self._filter_by_paradigm(data)
        
        # Если после фильтрации данных нет, возвращаем частичный результат
        if len(filtered_data) == 0:
            logger.warning(f"Нет данных после фильтрации по парадигме {self.paradigm} для уровня {self.level}")
            return self.create_partial_result([], ["Нет данных после фильтрации"])
        
        available_metrics = self.get_available_metrics(filtered_data)
        
        if not available_metrics:
            return self.create_partial_result([], ["Все поля уровня 1"])
        
        metrics = []
        
        # Вычисление доступных метрик
        for metric_name in available_metrics:
            metric_config = self.metric_config.get_metric_config(metric_name)
            if not metric_config:
                continue
                
            # Получение формулы расчёта
            calculation = metric_config.get('calculation', '')
            required_fields = metric_config.get('required_fields', [])
            
            # Вычисление значения метрики
            value = self._calculate_metric(metric_name, calculation, required_fields, filtered_data)
            
            # Создание результата метрики
            metric_result = self.create_metric_result(metric_name, value)
            metrics.append(metric_result)
        
        # Сохраняем контракт новых производственных L1-метрик, даже если конфиг ещё
        # не отдает их через adaptive config path.
        for metric_name, value, description in self._calculate_production_l1_metrics(filtered_data):
            metric_result = self.create_metric_result(metric_name, value, description=description)
            if metric_result not in metrics:
                metrics.append(metric_result)
        
        # Определение отсутствующих полей
        all_required_fields = set()
        for metric_name in self.get_level_metrics():
            metric_config = self.metric_config.get_metric_config(metric_name)
            if metric_config:
                all_required_fields.update(metric_config.get('required_fields', []))
        
        available_fields = set(filtered_data.columns)
        missing_fields = list(all_required_fields - available_fields)
        
        # Создание результата уровня
        result = LevelResult(
            level=self.level,
            name=self._get_level_name(),
            metrics=metrics
        )
        
        # Добавление метаданных
        result.metadata['available_metrics'] = available_metrics
        result.metadata['missing_fields'] = missing_fields
        result.metadata['data_coverage'] = self.get_metric_coverage(filtered_data)
        result.metadata['paradigm'] = self.paradigm
        result.metadata['filtered_rows'] = len(filtered_data)
        result.metadata['total_rows'] = len(data)
        result.metadata['analysis_contract'] = 'standard_l1_with_adaptive_fallback'
        result.metadata['production_l1_metrics'] = [
            'l1_error_yaw_raw',
            'l1_error_pitch_raw',
            'l1_loss_rate',
            'l1_stability_index',
        ]
        
        # Расчёт общего скора
        result.calculate_overall_score()
        
        return result

    def _calculate_production_l1_metrics(self, data: pd.DataFrame):
        """Возвращает новые production-метрики L1 для GUI/отчётов."""
        metrics = []

        fov_h = self._get_fov_value(data, 'h', 50.0)
        fov_v = self._get_fov_value(data, 'v', 40.0)

        tracker_x = pd.to_numeric(data['tracker_offset_x'], errors='coerce') if 'tracker_offset_x' in data.columns else pd.Series(dtype=float)
        tracker_y = pd.to_numeric(data['tracker_offset_y'], errors='coerce') if 'tracker_offset_y' in data.columns else pd.Series(dtype=float)

        if 'trs_state' in data.columns:
            trs_state = self._normalize_latch_series(data['trs_state'])
        elif 'trs_status' in data.columns:
            trs_state = self._normalize_latch_series(data['trs_status'])
        else:
            trs_state = pd.Series(dtype=float)

        if not tracker_x.empty:
            error_yaw_raw = tracker_x.abs() * fov_h / 2.0
            metrics.append(
                (
                    'l1_error_yaw_raw',
                    float(error_yaw_raw.mean()),
                    'Сырая ошибка наведения по рысканью',
                )
            )

        if not tracker_y.empty:
            error_pitch_raw = tracker_y.abs() * fov_v / 2.0
            metrics.append(
                (
                    'l1_error_pitch_raw',
                    float(error_pitch_raw.mean()),
                    'Сырая ошибка наведения по тангажу',
                )
            )

        if not trs_state.empty:
            loss_rate = float((1.0 - trs_state).mean() * 100.0)
            metrics.append(
                (
                    'l1_loss_rate',
                    loss_rate,
                    'Доля потери цели',
                )
            )

        if not tracker_x.empty:
            error_yaw_raw = tracker_x.abs() * fov_h / 2.0
            mean_raw = float(error_yaw_raw.mean())
            std_raw = float(error_yaw_raw.std(ddof=0)) if len(error_yaw_raw) > 1 else 0.0
            stability_index = 1.0 - (std_raw / (mean_raw + 1.0))
            metrics.append(
                (
                    'l1_stability_index',
                    float(stability_index),
                    'Индекс стабильности трекинга',
                )
            )

        return metrics

    def _calculate_metric(self, metric_name: str, calculation: str,
                         required_fields: List[str], data: pd.DataFrame) -> float:
        """
        Вычисление значения метрики с поддержкой полей KlinLog.
        
        Args:
            metric_name: Имя метрики
            calculation: Формула расчёта
            required_fields: Требуемые поля
            data: DataFrame с данными
            
        Returns:
            Значение метрики
        """
        try:
            # Для метрик уровня L1 с поддержкой KlinLog полей
            if metric_name == 'l1_tracking_error':
                # Ошибка трекинга - используем поля KlinLog если стандартные отсутствуют
                if 'target_x' in data.columns and 'actual_x' in data.columns:
                    error_x = data['target_x'] - data['actual_x']
                    if 'target_y' in data.columns and 'actual_y' in data.columns:
                        error_y = data['target_y'] - data['actual_y']
                        error = np.sqrt(error_x**2 + error_y**2)
                        return float(error.mean())
                # Поля KlinLog: error_yaw_raw, error_pitch_raw
                elif 'error_yaw_raw' in data.columns and 'error_pitch_raw' in data.columns:
                    error = np.sqrt(data['error_yaw_raw']**2 + data['error_pitch_raw']**2)
                    return float(error.mean())
                return np.nan
                
            elif metric_name == 'l1_trs_status':
                # Статус трекинга
                if 'trs_status' in data.columns:
                    return float(data['trs_status'].mean())
                return np.nan
                
            # Новые метрики для KlinLog
            elif metric_name == 'l1_tracking_error_yaw':
                if 'error_yaw_raw' in data.columns:
                    return float(np.abs(data['error_yaw_raw']).mean())
                return np.nan
                
            elif metric_name == 'l1_tracking_error_pitch':
                if 'error_pitch_raw' in data.columns:
                    return float(np.abs(data['error_pitch_raw']).mean())
                return np.nan
                
            elif metric_name == 'l1_gimbal_angles':
                # Углы подвеса
                if 'sbgc_actual_roll' in data.columns and 'sbgc_actual_pitch' in data.columns and 'sbgc_actual_yaw' in data.columns:
                    angles = np.sqrt(data['sbgc_actual_roll']**2 + data['sbgc_actual_pitch']**2 + data['sbgc_actual_yaw']**2)
                    return float(angles.mean())
                return np.nan
                
            else:
                # Попробуем вычислить метрику по формуле из конфигурации
                if calculation:
                    value = self._evaluate_calculation(calculation, data)
                    if not np.isnan(value):
                        return value
                logger.warning(f"Неизвестная метрика или ошибка вычисления: {metric_name}")
                return np.nan
        except Exception as e:
            logger.warning(f"Ошибка вычисления метрики {metric_name}: {e}")
            return np.nan


class AdaptiveLevel2Analyzer(AdaptiveAnalyzer):
    """Адаптивный анализатор уровня 2: Управление."""
    
    def __init__(self, paradigm: str = "attack"):
        super().__init__(level=2, paradigm=paradigm)
    
    def analyze(self, data: pd.DataFrame) -> LevelResult:
        """Анализ уровня 2 с адаптацией к доступным данным."""
        # Фильтрация данных по парадигме
        filtered_data = self._filter_by_paradigm(data)
        
        # Если после фильтрации данных нет, возвращаем частичный результат
        if len(filtered_data) == 0:
            logger.warning(f"Нет данных после фильтрации по парадигме {self.paradigm} для уровня {self.level}")
            return self.create_partial_result([], ["Нет данных после фильтрации"])
        
        available_metrics = self.get_available_metrics(filtered_data)
        
        if not available_metrics:
            return self.create_partial_result([], ["Все поля уровня 2"])
        
        metrics = []
        
        # Вычисление доступных метрик
        for metric_name in available_metrics:
            metric_config = self.metric_config.get_metric_config(metric_name)
            if not metric_config:
                continue
                
            # Получение формулы расчёта
            calculation = metric_config.get('calculation', '')
            required_fields = metric_config.get('required_fields', [])
            
            # Вычисление значения метрики
            value = self._calculate_metric(metric_name, calculation, required_fields, filtered_data)
            
            # Создание результата метрики
            metric_result = self.create_metric_result(metric_name, value)
            metrics.append(metric_result)
        
        # Определение отсутствующих полей
        all_required_fields = set()
        for metric_name in self.get_level_metrics():
            metric_config = self.metric_config.get_metric_config(metric_name)
            if metric_config:
                all_required_fields.update(metric_config.get('required_fields', []))
        
        available_fields = set(filtered_data.columns)
        missing_fields = list(all_required_fields - available_fields)
        
        # Создание результата уровня
        result = LevelResult(
            level=self.level,
            name=self._get_level_name(),
            metrics=metrics
        )
        
        # Добавление метаданных
        result.metadata['available_metrics'] = available_metrics
        result.metadata['missing_fields'] = missing_fields
        result.metadata['data_coverage'] = self.get_metric_coverage(filtered_data)
        result.metadata['paradigm'] = self.paradigm
        result.metadata['filtered_rows'] = len(filtered_data)
        result.metadata['total_rows'] = len(data)
        
        # Расчёт общего скора
        result.calculate_overall_score()
        
        return result
    
    def _calculate_metric(self, metric_name: str, calculation: str,
                         required_fields: List[str], data: pd.DataFrame) -> float:
        """
        Вычисление значения метрики с поддержкой полей KlinLog.
        
        Args:
            metric_name: Имя метрики
            calculation: Формула расчёта
            required_fields: Требуемые поля
            data: DataFrame с данными
            
        Returns:
            Значение метрики
        """
        try:
            # Для метрик уровня L2 с поддержкой KlinLog полей
            if metric_name == 'l2_control_error':
                # Ошибка управления - используем поля KlinLog если стандартные отсутствуют
                if 'target_angle' in data.columns and 'actual_angle' in data.columns:
                    error = self._angle_residual(data['target_angle'], data['actual_angle']).abs()
                    return float(error.mean())
                # Поля KlinLog: target_yaw, sbgc_actual_yaw, target_pitch, sbgc_actual_pitch, target_roll, sbgc_actual_roll
                elif 'target_yaw' in data.columns and 'sbgc_actual_yaw' in data.columns:
                    error_yaw = self._angle_residual(data['target_yaw'], data['sbgc_actual_yaw']).abs()
                    error_pitch = self._angle_residual(data['target_pitch'], data['sbgc_actual_pitch']).abs() if 'target_pitch' in data.columns and 'sbgc_actual_pitch' in data.columns else 0
                    error_roll = self._angle_residual(data['target_roll'], data['sbgc_actual_roll']).abs() if 'target_roll' in data.columns and 'sbgc_actual_roll' in data.columns else 0
                    error = (error_yaw + error_pitch + error_roll) / 3.0
                    return float(error.mean())
                return np.nan
                
            elif metric_name == 'l2_control_signal':
                # Сигнал управления - используем поля PWM KlinLog
                if 'control_signal' in data.columns:
                    return float(data['control_signal'].mean())
                # Поля KlinLog: pwm_yaw, pwm_pitch, pwm_roll
                elif 'pwm_yaw' in data.columns:
                    pwm_yaw = data['pwm_yaw'].mean()
                    pwm_pitch = data['pwm_pitch'].mean() if 'pwm_pitch' in data.columns else pwm_yaw
                    pwm_roll = data['pwm_roll'].mean() if 'pwm_roll' in data.columns else pwm_yaw
                    return float((pwm_yaw + pwm_pitch + pwm_roll) / 3.0)
                return np.nan
                
            # Новые метрики для KlinLog
            elif metric_name == 'l2_control_error_yaw':
                # Используем формулу из конфигурации или альтернативные поля
                if 'target_angle_yaw' in data.columns and 'sbgc_actual_yaw' in data.columns:
                    error = self._angle_residual(data['target_angle_yaw'], data['sbgc_actual_yaw']).abs()
                    return float(error.mean())
                if 'target_yaw' in data.columns and 'sbgc_actual_yaw' in data.columns:
                    error = self._angle_residual(data['target_yaw'], data['sbgc_actual_yaw']).abs()
                    return float(error.mean())
                if calculation:
                    value = self._evaluate_calculation(calculation, data)
                    if not np.isnan(value):
                        return value
                return np.nan
                
            elif metric_name == 'l2_control_error_pitch':
                # Используем формулу из конфигурации или альтернативные поля
                if 'target_angle_pitch' in data.columns and 'sbgc_actual_pitch' in data.columns:
                    error = self._angle_residual(data['target_angle_pitch'], data['sbgc_actual_pitch']).abs()
                    return float(error.mean())
                if 'target_pitch' in data.columns and 'sbgc_actual_pitch' in data.columns:
                    error = self._angle_residual(data['target_pitch'], data['sbgc_actual_pitch']).abs()
                    return float(error.mean())
                if calculation:
                    value = self._evaluate_calculation(calculation, data)
                    if not np.isnan(value):
                        return value
                return np.nan
                
            elif metric_name == 'l2_control_error_roll':
                # Используем формулу из конфигурации или альтернативные поля
                if 'target_angle_roll' in data.columns and 'sbgc_actual_roll' in data.columns:
                    error = self._angle_residual(data['target_angle_roll'], data['sbgc_actual_roll']).abs()
                    return float(error.mean())
                if 'target_roll' in data.columns and 'sbgc_actual_roll' in data.columns:
                    error = self._angle_residual(data['target_roll'], data['sbgc_actual_roll']).abs()
                    return float(error.mean())
                if 'yaw_control_angle' in data.columns and 'sbgc_actual_roll' in data.columns:
                    error = self._angle_residual(data['yaw_control_angle'], data['sbgc_actual_roll']).abs()
                    return float(error.mean())
                if calculation:
                    value = self._evaluate_calculation(calculation, data)
                    if not np.isnan(value):
                        return value
                return np.nan
                
            elif metric_name == 'l2_control_signal_yaw':
                if 'pwm_yaw' in data.columns:
                    return float(data['pwm_yaw'].mean())
                return np.nan
                
            elif metric_name == 'l2_control_signal_pitch':
                if 'pwm_pitch' in data.columns:
                    return float(data['pwm_pitch'].mean())
                return np.nan
                
            elif metric_name == 'l2_control_signal_roll':
                if 'pwm_roll' in data.columns:
                    return float(data['pwm_roll'].mean())
                return np.nan
                
            elif metric_name in {'l2_tracking_error_yaw', 'l2_tracking_error_pitch', 'l2_tracking_error_combined'}:
                yaw_series = data['target_angle_yaw'] if 'target_angle_yaw' in data.columns else data.get('tracking_error_yaw')
                pitch_series = data['target_angle_pitch'] if 'target_angle_pitch' in data.columns else data.get('tracking_error_pitch')

                if yaw_series is None:
                    return np.nan

                if metric_name == 'l2_tracking_error_yaw':
                    yaw_error = self._circular_residual_series(yaw_series)
                    yaw_error = yaw_error.dropna()
                    return float(np.sqrt(np.mean(np.square(yaw_error)))) if len(yaw_error) else np.nan

                if metric_name == 'l2_tracking_error_pitch':
                    if pitch_series is None:
                        return np.nan
                    pitch_error = self._circular_residual_series(pitch_series)
                    pitch_error = pitch_error.dropna()
                    return float(np.sqrt(np.mean(np.square(pitch_error)))) if len(pitch_error) else np.nan

                if pitch_series is None:
                    return np.nan
                yaw_error = self._circular_residual_series(yaw_series)
                pitch_error = self._circular_residual_series(pitch_series)
                aligned = pd.concat([yaw_error, pitch_error], axis=1).dropna()
                if aligned.empty:
                    return np.nan
                combined = np.sqrt(np.square(aligned.iloc[:, 0]) + np.square(aligned.iloc[:, 1]))
                return float(np.sqrt(np.mean(np.square(combined))))
                
            else:
                # Попробуем вычислить метрику по формуле из конфигурации
                if calculation:
                    value = self._evaluate_calculation(calculation, data)
                    if not np.isnan(value):
                        return value
                logger.warning(f"Неизвестная метрика или ошибка вычисления: {metric_name}")
                return np.nan
        except Exception as e:
            logger.warning(f"Ошибка вычисления метрики {metric_name}: {e}")
            return np.nan


# Фабрика для создания адаптивных анализаторов
def create_adaptive_analyzer(level: int, paradigm: str = "attack") -> AdaptiveAnalyzer:
    """
    Создание адаптивного анализатора для указанного уровня.
    
    Args:
        level: Номер уровня (1-6)
        paradigm: Парадигма анализа
        
    Returns:
        Экземпляр адаптивного анализатора
    """
    if level == 1:
        return AdaptiveLevel1Analyzer(paradigm)
    elif level == 2:
        return AdaptiveLevel2Analyzer(paradigm)
    elif level == 3:
        # Создаём анализатор уровня 3
        return AdaptiveLevel3Analyzer(paradigm)
    elif level == 4:
        # Создаём анализатор уровня 4
        return AdaptiveLevel4Analyzer(paradigm)
    elif level == 5:
        # Создаём анализатор уровня 5
        return AdaptiveLevel5Analyzer(paradigm)
    elif level == 6:
        # Создаём анализатор уровня 6
        return AdaptiveLevel6Analyzer(paradigm)
    else:
        raise ValueError(f"Неподдерживаемый уровень: {level}")


class AdaptiveLevel3Analyzer(AdaptiveAnalyzer):
    """Адаптивный анализатор уровня 3: Стабильность и вибрации."""
    
    def __init__(self, paradigm: str = "attack"):
        super().__init__(level=3, paradigm=paradigm)
    
    def analyze(self, data: pd.DataFrame) -> LevelResult:
        """Анализ уровня 3 с адаптацией к доступным данным."""
        # Фильтрация данных по парадигме
        filtered_data = self._filter_by_paradigm(data)
        
        # Если после фильтрации данных нет, возвращаем частичный результат
        if len(filtered_data) == 0:
            logger.warning(f"Нет данных после фильтрации по парадигме {self.paradigm} для уровня {self.level}")
            return self.create_partial_result([], ["Нет данных после фильтрации"])
        
        available_metrics = self.get_available_metrics(filtered_data)
        
        if not available_metrics:
            return self.create_partial_result([], ["Все поля уровня 3"])
        
        metrics = []
        
        # Вычисление доступных метрик
        for metric_name in available_metrics:
            metric_config = self.metric_config.get_metric_config(metric_name)
            if not metric_config:
                continue
                
            # Получение формулы расчёта
            calculation = metric_config.get('calculation', '')
            required_fields = metric_config.get('required_fields', [])
            
            # Вычисление значения метрики
            value = self._calculate_metric(metric_name, calculation, required_fields, filtered_data)
            
            # Создание результата метрики
            metric_result = self.create_metric_result(metric_name, value)
            metrics.append(metric_result)
        
        # Определение отсутствующих полей
        all_required_fields = set()
        for metric_name in self.get_level_metrics():
            metric_config = self.metric_config.get_metric_config(metric_name)
            if metric_config:
                all_required_fields.update(metric_config.get('required_fields', []))
        
        available_fields = set(filtered_data.columns)
        missing_fields = list(all_required_fields - available_fields)
        
        # Создание результата уровня
        result = LevelResult(
            level=self.level,
            name=self._get_level_name(),
            metrics=metrics
        )
        
        # Добавление метаданных
        result.metadata['available_metrics'] = available_metrics
        result.metadata['missing_fields'] = missing_fields
        result.metadata['data_coverage'] = self.get_metric_coverage(filtered_data)
        result.metadata['paradigm'] = self.paradigm
        result.metadata['filtered_rows'] = len(filtered_data)
        result.metadata['total_rows'] = len(data)
        
        # Расчёт общего скора
        result.calculate_overall_score()
        
        return result
    
    def _calculate_metric(self, metric_name: str, calculation: str,
                         required_fields: List[str], data: pd.DataFrame) -> float:
        """
        Вычисление значения метрики с поддержкой полей KlinLog.
        
        Args:
            metric_name: Имя метрики
            calculation: Формула расчёта
            required_fields: Требуемые поля
            data: DataFrame с данными
            
        Returns:
            Значение метрики
        """
        try:
            # Для метрик уровня L3 с поддержкой KlinLog полей
            if metric_name == 'l3_gyro_stability':
                # Стабильность гироскопа - стандартное отклонение угловой скорости
                if 'gyro_x' in data.columns and 'gyro_y' in data.columns and 'gyro_z' in data.columns:
                    std_x = data['gyro_x'].std()
                    std_y = data['gyro_y'].std()
                    std_z = data['gyro_z'].std()
                    return float(std_x + std_y + std_z)
                return np.nan
                
            elif metric_name == 'l3_accel_vibration':
                # Вибрация акселерометра - RMS ускорения
                if 'acc_x' in data.columns and 'acc_y' in data.columns and 'acc_z' in data.columns:
                    rms = np.sqrt(np.mean(data['acc_x']**2 + data['acc_y']**2 + data['acc_z']**2))
                    return float(rms)
                return np.nan
                
            else:
                # Попробуем вычислить метрику по формуле из конфигурации
                if calculation:
                    value = self._evaluate_calculation(calculation, data)
                    if not np.isnan(value):
                        return value
                logger.warning(f"Неизвестная метрика или ошибка вычисления: {metric_name}")
                return np.nan
        except Exception as e:
            logger.warning(f"Ошибка вычисления метрики {metric_name}: {e}")
            return np.nan


class AdaptiveLevel4Analyzer(AdaptiveAnalyzer):
    """Адаптивный анализатор уровня 4: Форсинг и компенсация."""
    
    def __init__(self, paradigm: str = "attack"):
        super().__init__(level=4, paradigm=paradigm)
    
    def analyze(self, data: pd.DataFrame) -> LevelResult:
        """Анализ уровня 4 с адаптацией к доступным данным."""
        # Фильтрация данных по парадигме
        filtered_data = self._filter_by_paradigm(data)
        
        # Если после фильтрации данных нет, возвращаем частичный результат
        if len(filtered_data) == 0:
            logger.warning(f"Нет данных после фильтрации по парадигме {self.paradigm} для уровня {self.level}")
            return self.create_partial_result([], ["Нет данных после фильтрации"])
        
        available_metrics = self.get_available_metrics(filtered_data)
        
        if not available_metrics:
            return self.create_partial_result([], ["Все поля уровня 4"])
        
        metrics = []
        
        # Вычисление доступных метрик
        for metric_name in available_metrics:
            metric_config = self.metric_config.get_metric_config(metric_name)
            if not metric_config:
                continue
                
            # Получение формулы расчёта
            calculation = metric_config.get('calculation', '')
            required_fields = metric_config.get('required_fields', [])
            
            # Вычисление значения метрики
            value = self._calculate_metric(metric_name, calculation, required_fields, filtered_data)
            
            # Создание результата метрики
            metric_result = self.create_metric_result(metric_name, value)
            metrics.append(metric_result)
        
        # Определение отсутствующих полей
        all_required_fields = set()
        for metric_name in self.get_level_metrics():
            metric_config = self.metric_config.get_metric_config(metric_name)
            if metric_config:
                all_required_fields.update(metric_config.get('required_fields', []))
        
        available_fields = set(filtered_data.columns)
        missing_fields = list(all_required_fields - available_fields)
        
        # Создание результата уровня
        result = LevelResult(
            level=self.level,
            name=self._get_level_name(),
            metrics=metrics
        )
        
        # Добавление метаданных
        result.metadata['available_metrics'] = available_metrics
        result.metadata['missing_fields'] = missing_fields
        result.metadata['data_coverage'] = self.get_metric_coverage(filtered_data)
        result.metadata['paradigm'] = self.paradigm
        result.metadata['filtered_rows'] = len(filtered_data)
        result.metadata['total_rows'] = len(data)
        
        # Расчёт общего скора
        result.calculate_overall_score()
        
        return result
    
    def _calculate_metric(self, metric_name: str, calculation: str,
                         required_fields: List[str], data: pd.DataFrame) -> float:
        """
        Вычисление значения метрики с поддержкой полей KlinLog.
        
        Args:
            metric_name: Имя метрики
            calculation: Формула расчёта
            required_fields: Требуемые поля
            data: DataFrame с данными
            
        Returns:
            Значение метрики
        """
        try:
            # Для метрик уровня L4 с поддержкой KlinLog полей
            if metric_name == 'l4_forcing_ratio_yaw':
                # Отношение форсинга к ПИД по рысканью
                if 'forcing_ratio_yaw' in data.columns:
                    return float(data['forcing_ratio_yaw'].mean())
                return np.nan
                
            elif metric_name == 'l4_forcing_ratio_pitch':
                # Отношение форсинга к ПИД по тангажу
                if 'forcing_ratio_pitch' in data.columns:
                    return float(data['forcing_ratio_pitch'].mean())
                return np.nan
                
            else:
                # Попробуем вычислить метрику по формуле из конфигурации
                if calculation:
                    value = self._evaluate_calculation(calculation, data)
                    if not np.isnan(value):
                        return value
                logger.warning(f"Неизвестная метрика или ошибка вычисления: {metric_name}")
                return np.nan
        except Exception as e:
            logger.warning(f"Ошибка вычисления метрики {metric_name}: {e}")
            return np.nan


class AdaptiveLevel5Analyzer(AdaptiveAnalyzer):
    """Адаптивный анализатор уровня 5: Адаптивное управление."""
    
    def __init__(self, paradigm: str = "attack"):
        super().__init__(level=5, paradigm=paradigm)
    
    def analyze(self, data: pd.DataFrame) -> LevelResult:
        """Анализ уровня 5 с адаптацией к доступным данным."""
        # Фильтрация данных по парадигме
        filtered_data = self._filter_by_paradigm(data)
        
        # Если после фильтрации данных нет, возвращаем частичный результат
        if len(filtered_data) == 0:
            logger.warning(f"Нет данных после фильтрации по парадигме {self.paradigm} для уровня {self.level}")
            return self.create_partial_result([], ["Нет данных после фильтрации"])
        
        available_metrics = self.get_available_metrics(filtered_data)
        
        if not available_metrics:
            return self.create_partial_result([], ["Все поля уровня 5"])
        
        metrics = []
        
        # Вычисление доступных метрик
        for metric_name in available_metrics:
            metric_config = self.metric_config.get_metric_config(metric_name)
            if not metric_config:
                continue
                
            # Получение формулы расчёта
            calculation = metric_config.get('calculation', '')
            required_fields = metric_config.get('required_fields', [])
            
            # Вычисление значения метрики
            value = self._calculate_metric(metric_name, calculation, required_fields, filtered_data)
            
            # Создание результата метрики
            metric_result = self.create_metric_result(metric_name, value)
            metrics.append(metric_result)
        
        # Определение отсутствующих полей
        all_required_fields = set()
        for metric_name in self.get_level_metrics():
            metric_config = self.metric_config.get_metric_config(metric_name)
            if metric_config:
                all_required_fields.update(metric_config.get('required_fields', []))
        
        available_fields = set(filtered_data.columns)
        missing_fields = list(all_required_fields - available_fields)
        
        # Создание результата уровня
        result = LevelResult(
            level=self.level,
            name=self._get_level_name(),
            metrics=metrics
        )
        
        # Добавление метаданных
        result.metadata['available_metrics'] = available_metrics
        result.metadata['missing_fields'] = missing_fields
        result.metadata['data_coverage'] = self.get_metric_coverage(filtered_data)
        result.metadata['paradigm'] = self.paradigm
        result.metadata['filtered_rows'] = len(filtered_data)
        result.metadata['total_rows'] = len(data)
        
        # Расчёт общего скора
        result.calculate_overall_score()
        
        return result
    
    def _calculate_metric(self, metric_name: str, calculation: str,
                         required_fields: List[str], data: pd.DataFrame) -> float:
        """
        Вычисление значения метрики с поддержкой полей KlinLog.
        
        Args:
            metric_name: Имя метрики
            calculation: Формула расчёта
            required_fields: Требуемые поля
            data: DataFrame с данными
            
        Returns:
            Значение метрики
        """
        try:
            # Для метрик уровня L5 с поддержкой KlinLog полей
            if metric_name == 'l5_adaptive_coeff_kp':
                # Коэффициент Kp адаптивного контроллера
                if 'forcing_kp' in data.columns:
                    return float(data['forcing_kp'].mean())
                return np.nan
                
            elif metric_name == 'l5_adaptive_coeff_ki':
                # Коэффициент Ki адаптивного контроллера
                if 'forcing_ki' in data.columns:
                    return float(data['forcing_ki'].mean())
                return np.nan
                
            elif metric_name == 'l5_adaptive_coeff_kd':
                # Коэффициент Kd адаптивного контроллера
                if 'forcing_kd' in data.columns:
                    return float(data['forcing_kd'].mean())
                return np.nan
                
            elif metric_name == 'l5_attack_percentage':
                # Процент времени в режиме атаки
                if 'att_state' in data.columns:
                    att_state = self._normalize_latch_series(data['att_state'])
                    attack_count = (att_state > 0).sum()
                    total_count = len(att_state)
                    return float(attack_count / total_count * 100) if total_count > 0 else 0.0
                return np.nan
                
            elif metric_name == 'l5_tracker_percentage':
                # Процент времени в режиме трекинга
                tracking_field = None
                if 'trs_status' in data.columns:
                    tracking_field = 'trs_status'
                elif 'trs_state' in data.columns:
                    tracking_field = 'trs_state'

                if tracking_field is not None:
                    trs_status = self._normalize_latch_series(data[tracking_field])
                    tracking_count = (trs_status > 0).sum()
                    total_count = len(trs_status)
                    return float(tracking_count / total_count * 100) if total_count > 0 else 0.0
                return np.nan
                
            elif metric_name == 'l5_uav_altitude_variation':
                # Вариация высоты БПЛА
                if 'uav_alt' in data.columns:
                    series = pd.to_numeric(data['uav_alt'], errors='coerce').dropna()
                    if series.empty:
                        return np.nan
                    return float(series.std(ddof=0)) if len(series) > 1 else 0.0
                return np.nan
                
            else:
                # Попробуем вычислить метрику по формуле из конфигурации
                if calculation:
                    value = self._evaluate_calculation(calculation, data)
                    if not np.isnan(value):
                        return value
                logger.warning(f"Неизвестная метрика или ошибка вычисления: {metric_name}")
                return np.nan
        except Exception as e:
            logger.warning(f"Ошибка вычисления метрики {metric_name}: {e}")
            return np.nan


class AdaptiveLevel6Analyzer(AdaptiveAnalyzer):
    """Адаптивный анализатор уровня 6: Диагностика и интегральная оценка."""
    
    def __init__(self, paradigm: str = "attack"):
        super().__init__(level=6, paradigm=paradigm)
    
    def analyze(self, data: pd.DataFrame) -> LevelResult:
        """Анализ уровня 6 с адаптацией к доступным данным."""
        # Фильтрация данных по парадигме
        filtered_data = self._filter_by_paradigm(data)
        
        # Если после фильтрации данных нет, возвращаем частичный результат
        if len(filtered_data) == 0:
            logger.warning(f"Нет данных после фильтрации по парадигме {self.paradigm} для уровня {self.level}")
            return self.create_partial_result([], ["Нет данных после фильтрации"])
        
        available_metrics = self.get_available_metrics(filtered_data)
        
        if not available_metrics:
            return self.create_partial_result([], ["Все поля уровня 6"])
        
        metrics = []
        
        # Вычисление доступных метрик
        for metric_name in available_metrics:
            metric_config = self.metric_config.get_metric_config(metric_name)
            if not metric_config:
                continue
                
            # Получение формулы расчёта
            calculation = metric_config.get('calculation', '')
            required_fields = metric_config.get('required_fields', [])
            
            # Вычисление значения метрики
            value = self._calculate_metric(metric_name, calculation, required_fields, filtered_data)
            
            # Создание результата метрики
            metric_result = self.create_metric_result(metric_name, value)
            metrics.append(metric_result)
        
        # Определение отсутствующих полей
        all_required_fields = set()
        for metric_name in self.get_level_metrics():
            metric_config = self.metric_config.get_metric_config(metric_name)
            if metric_config:
                all_required_fields.update(metric_config.get('required_fields', []))
        
        available_fields = set(filtered_data.columns)
        missing_fields = list(all_required_fields - available_fields)
        
        # Создание результата уровня
        result = LevelResult(
            level=self.level,
            name=self._get_level_name(),
            metrics=metrics
        )
        
        # Добавление метаданных
        result.metadata['available_metrics'] = available_metrics
        result.metadata['missing_fields'] = missing_fields
        result.metadata['data_coverage'] = self.get_metric_coverage(filtered_data)
        result.metadata['paradigm'] = self.paradigm
        result.metadata['filtered_rows'] = len(filtered_data)
        result.metadata['total_rows'] = len(data)
        
        # Расчёт общего скора
        result.calculate_overall_score()
        
        return result
    
    def _calculate_metric(self, metric_name: str, calculation: str,
                         required_fields: List[str], data: pd.DataFrame) -> float:
        """
        Вычисление значения метрики с поддержкой полей KlinLog.
        
        Args:
            metric_name: Имя метрики
            calculation: Формула расчёта
            required_fields: Требуемые поля
            data: DataFrame с данными
            
        Returns:
            Значение метрики
        """
        try:
            # Для метрик уровня L6 с поддержкой KlinLog полей
            if metric_name == 'l6_att_state':
                # Состояние атаки
                if 'att_state' in data.columns:
                    att_state = self._normalize_latch_series(data['att_state'])
                    if att_state.empty:
                        return np.nan
                    return float(att_state.iloc[-1])
                return np.nan

            elif metric_name == 'l6_cep':
                if 'error_yaw_raw' in data.columns and 'error_pitch_raw' in data.columns:
                    sigma_x_deg = pd.to_numeric(data['error_yaw_raw'], errors='coerce').std(ddof=0)
                    sigma_y_deg = pd.to_numeric(data['error_pitch_raw'], errors='coerce').std(ddof=0)
                    if pd.notna(sigma_x_deg) and pd.notna(sigma_y_deg):
                        # CEP — это линейная метрика промаха в метрах.
                        # Угловые ошибки переводим через оценку дальности до цели.
                        distance_value = self._get_target_distance_meters(data)
                        if not (pd.notna(distance_value) and distance_value > 0):
                            distance_value = 100.0
                        sigma_comb_deg = float(np.sqrt((float(sigma_x_deg) ** 2 + float(sigma_y_deg) ** 2) / 2.0))
                        cep_deg = 0.59 * (float(sigma_x_deg) + float(sigma_y_deg))
                        # Для метрик в метрах используем более устойчивую оценку через sigma_comb.
                        cep_m = float(distance_value * np.tan(np.deg2rad(sigma_comb_deg)) * 1.177)
                        if np.isfinite(cep_m) and cep_m > 0:
                            return cep_m
                        # Фallback на традиционную формулу с переводом в метры.
                        return float(distance_value * np.tan(np.deg2rad(cep_deg)))
                return np.nan

            elif metric_name == 'l6_hit_probability':
                if 'error_yaw_raw' in data.columns and 'error_pitch_raw' in data.columns:
                    sigma_x_deg = pd.to_numeric(data['error_yaw_raw'], errors='coerce').std(ddof=0)
                    sigma_y_deg = pd.to_numeric(data['error_pitch_raw'], errors='coerce').std(ddof=0)
                    if pd.notna(sigma_x_deg) and pd.notna(sigma_y_deg):
                        # Если ошибки по x и y близки к нормальным и независимы,
                        # модуль промаха моделируют как распределение Рэлея.
                        sigma_deg = float(np.sqrt((float(sigma_x_deg) ** 2 + float(sigma_y_deg) ** 2) / 2.0))
                        distance_value = self._get_target_distance_meters(data)
                        if not (pd.notna(distance_value) and distance_value > 0):
                            distance_value = 100.0
                        sigma_m = float(distance_value * np.tan(np.deg2rad(sigma_deg)))
                        sigma_m = float(max(sigma_m, 1e-6))

                        metric_config = self.metric_config.get_metric_config(metric_name) or {}
                        params = metric_config.get('params', {}) or {}
                        r_kill = float(params.get('r_kill', 1.0))
                        if r_kill > 0:
                            probability = float(1.0 - np.exp(-(r_kill ** 2) / (2.0 * sigma_m ** 2)))
                            return float(np.clip(probability, 0.0, 0.999))
                return np.nan

            elif metric_name == 'l6_tracking_error_final':
                # Конечная ошибка трекинга
                if 'tracking_error_roll' in data.columns and 'tracking_error_pitch' in data.columns and 'tracking_error_yaw' in data.columns:
                    error = np.sqrt(data['tracking_error_roll']**2 + data['tracking_error_pitch']**2 + data['tracking_error_yaw']**2)
                    return float(error.mean())
                return np.nan

            elif metric_name == 'l6_uav_stability_roll':
                # Стабильность БПЛА по крену
                if 'uav_roll' in data.columns:
                    series = pd.to_numeric(data['uav_roll'], errors='coerce').dropna()
                    if series.empty:
                        return np.nan
                    return float(series.std(ddof=0)) if len(series) > 1 else 0.0
                return np.nan

            elif metric_name == 'l6_uav_stability_pitch':
                # Стабильность БПЛА по тангажу
                if 'uav_pitch' in data.columns:
                    series = pd.to_numeric(data['uav_pitch'], errors='coerce').dropna()
                    if series.empty:
                        return np.nan
                    return float(series.std(ddof=0)) if len(series) > 1 else 0.0
                return np.nan

            elif metric_name == 'l6_uav_stability_yaw':
                # Стабильность БПЛА по рысканью
                if 'uav_yaw' in data.columns:
                    series = pd.to_numeric(data['uav_yaw'], errors='coerce').dropna()
                    if series.empty:
                        return np.nan
                    return float(series.std(ddof=0)) if len(series) > 1 else 0.0
                return np.nan

            elif metric_name == 'l6_airspeed_variation':
                # Вариация воздушной скорости
                if 'uav_airspeed' in data.columns:
                    series = pd.to_numeric(data['uav_airspeed'], errors='coerce').dropna()
                    if series.empty:
                        return np.nan
                    return float(series.std(ddof=0)) if len(series) > 1 else 0.0
                return np.nan

            elif metric_name == 'l6_altitude_variation':
                # Вариация высоты
                if 'uav_alt' in data.columns:
                    series = pd.to_numeric(data['uav_alt'], errors='coerce').dropna()
                    if series.empty:
                        return np.nan
                    return float(series.std(ddof=0)) if len(series) > 1 else 0.0
                return np.nan

            elif metric_name == 'l6_integrated_stability':
                # Интегральная стабильность (среднее по трём осям)
                if 'uav_roll' in data.columns and 'uav_pitch' in data.columns and 'uav_yaw' in data.columns:
                    roll = pd.to_numeric(data['uav_roll'], errors='coerce').dropna()
                    pitch = pd.to_numeric(data['uav_pitch'], errors='coerce').dropna()
                    yaw = pd.to_numeric(data['uav_yaw'], errors='coerce').dropna()
                    if roll.empty or pitch.empty or yaw.empty:
                        return np.nan
                    roll_std = float(roll.std(ddof=0)) if len(roll) > 1 else 0.0
                    pitch_std = float(pitch.std(ddof=0)) if len(pitch) > 1 else 0.0
                    yaw_std = float(yaw.std(ddof=0)) if len(yaw) > 1 else 0.0
                    stability = (roll_std + pitch_std + yaw_std) / 3.0
                    return float(stability)
                return np.nan

            else:
                # Попробуем вычислить метрику по формуле из конфигурации
                if calculation:
                    value = self._evaluate_calculation(calculation, data)
                    if not np.isnan(value):
                        return value
                logger.warning(f"Неизвестная метрика или ошибка вычисления: {metric_name}")
                return np.nan
        except Exception as e:
            logger.warning(f"Ошибка вычисления метрики {metric_name}: {e}")
            return np.nan


# Утилитарная функция для быстрого создания всех адаптивных анализаторов
def create_all_adaptive_analyzers(paradigm: str = "attack") -> Dict[int, AdaptiveAnalyzer]:
    """
    Создание всех адаптивных анализаторов уровней 1-6.
    
    Args:
        paradigm: Парадигма анализа
        
    Returns:
        Словарь {уровень: анализатор}
    """
    analyzers = {}
    for level in range(1, 7):
        try:
            analyzer = create_adaptive_analyzer(level, paradigm)
            if analyzer:
                analyzers[level] = analyzer
        except Exception as e:
            logger.warning(f"Не удалось создать анализатор уровня {level}: {e}")
    
    return analyzers