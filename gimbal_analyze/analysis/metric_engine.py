"""
MetricEngine: безопасный движок вычисления метрик на основе конфигурации YAML.

Цель модуля:
- вычислять метрики из декларативного конфига без eval();
- поддерживать deterministic fallback-ветки и явный provenance;
- быть совместимым с текущими MetricResult/LevelResult-структурами;
- служить базой для постепенной миграции metric_config_klinlog.yaml в единый
  конфигурируемый движок метрик.
"""

from __future__ import annotations

import ast
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple, Union

import numpy as np
import pandas as pd

from gimbal_analyze.analysis.base_analyzer import MetricResult
from gimbal_analyze.config import get_metric_config

logger = logging.getLogger(__name__)

Numeric = Union[int, float, np.number]
ScalarOrSeries = Union[Numeric, pd.Series, np.ndarray]


@dataclass(frozen=True)
class MetricDefinition:
    """Нормализованное описание метрики из конфигурации."""

    name: str
    level: int
    calculation: str
    description: str
    required_fields: Tuple[str, ...] = field(default_factory=tuple)
    source_fields: Tuple[str, ...] = field(default_factory=tuple)
    units: str = ""
    provenance_type: str = "derived"
    fallback_provenance_type: str = "fallback"
    fallback_note: Optional[str] = None
    thresholds: Dict[str, Any] = field(default_factory=dict)
    enabled: bool = True
    display_name: str = ""           # отображаемое имя (если не задано = description)
    score_metric: bool = True        # участвует в overall_score
    raw_config: Dict[str, Any] = field(default_factory=dict)

    def get_display_name(self) -> str:
        return self.display_name or self.description or self.name


@dataclass
class MetricComputation:
    """Результат вычисления одной метрики."""

    metric_name: str
    level: int
    value: float
    passed: bool
    threshold: float
    comparison: str
    provenance_type: str
    source_fields: List[str]
    description: str
    fallback_note: Optional[str] = None
    raw_thresholds: Dict[str, Any] = field(default_factory=dict)
    raw_expression: str = ""
    is_fallback: bool = False
    score_metric: bool = True
    borderline: bool = False

    def to_metric_result(self) -> MetricResult:
        """Преобразование в совместимый [`MetricResult`](gimbal_analyze/analysis/base_analyzer.py:16)."""
        description = self.description
        if self.is_fallback and self.fallback_note and self.fallback_note not in description:
            description = f"{description} ({self.fallback_note})"

        units = str(self.raw_thresholds.get("units", "")) if self.raw_thresholds else ""
        return MetricResult(
            name=self.description or self.metric_name,
            value=self.value,
            threshold=self.threshold,
            passed=self.passed,
            unit=units,
            description=description,
            provenance_type=self.provenance_type,
            source_fields=self.source_fields,
            metric_id=self.metric_name,
            score_metric=self.score_metric,
            borderline=self.borderline,
        )


class FunctionRegistry:
    """Реестр безопасных функций для выражений метрик."""

    def __init__(self) -> None:
        self._functions: Dict[str, Callable[..., Any]] = {}

    def register(self, name: str, func: Callable[..., Any], *, aliases: Sequence[str] = ()) -> None:
        if not name:
            raise ValueError("Function name must be non-empty")
        self._functions[name] = func
        for alias in aliases:
            self._functions[alias] = func

    def contains(self, name: str) -> bool:
        return name in self._functions

    def get(self, name: str) -> Callable[..., Any]:
        if name not in self._functions:
            raise KeyError(f"Function '{name}' is not registered")
        return self._functions[name]

    def evaluate(self, name: str, *args: Any) -> Any:
        return self.get(name)(*args)

    @classmethod
    def create_default(cls) -> "FunctionRegistry":
        registry = cls()

        def _coerce_series(value: Any) -> pd.Series:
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
            return pd.to_numeric(series, errors="coerce").astype(float)

        def _elementwise(value: Any, op: Callable[[np.ndarray], np.ndarray]) -> Any:
            if isinstance(value, pd.Series):
                numeric = pd.to_numeric(value, errors="coerce").astype(float)
                return pd.Series(op(numeric.to_numpy()), index=value.index, name=value.name)
            if isinstance(value, np.ndarray):
                return op(value.astype(float))
            if value is None:
                return np.nan
            return op(np.asarray(value, dtype=float)).item()

        def _unwrap_series(series: Any) -> pd.Series:
            numeric = _coerce_series(series).dropna()
            if numeric.empty:
                return numeric
            radians = np.deg2rad(numeric.to_numpy())
            unwrapped = np.rad2deg(np.unwrap(radians))
            return pd.Series(unwrapped, index=numeric.index, name=getattr(series, "name", None))

        def _principal_angle(series: Any) -> pd.Series:
            numeric = _coerce_series(series)
            if numeric.empty:
                return numeric
            return pd.Series(((numeric + 180.0) % 360.0) - 180.0, index=numeric.index, name=getattr(series, "name", None))

        def _circular_mean(series: Any) -> float:
            values = _coerce_series(series).dropna()
            if values.empty:
                return np.nan
            radians = np.deg2rad(values.to_numpy())
            sin_mean = float(np.mean(np.sin(radians)))
            cos_mean = float(np.mean(np.cos(radians)))
            if np.isclose(sin_mean, 0.0) and np.isclose(cos_mean, 0.0):
                return float(values.mean())
            return float(np.rad2deg(np.arctan2(sin_mean, cos_mean)))

        def _circular_residual(series: Any) -> pd.Series:
            values = _coerce_series(series)
            if values.empty:
                return values
            mean_angle = _circular_mean(values)
            if np.isnan(mean_angle):
                return values
            return pd.Series(((values - mean_angle + 180.0) % 360.0) - 180.0, index=values.index, name=getattr(series, "name", None))

        def _circular_std(series: Any) -> float:
            residual = _circular_residual(series).dropna()
            if residual.empty or len(residual) == 1:
                return 0.0
            value = float(residual.std(ddof=0))
            return 0.0 if np.isnan(value) else value

        def _circular_rmse(series: Any) -> float:
            residual = _circular_residual(series).dropna()
            if residual.empty:
                return np.nan
            return float(np.sqrt(np.mean(np.square(residual.to_numpy(dtype=float)))))

        def _count_transitions(series: Any) -> float:
            values = _coerce_series(series).fillna(0.0)
            if values.empty:
                return 0.0
            binary = (values > 0).astype(int)
            return float(((binary.shift(1, fill_value=0) == 0) & (binary == 1)).sum())

        def _weighted_score(*values: Any) -> float:
            flattened: List[float] = []
            for value in values:
                series = _coerce_series(value).dropna()
                if series.empty:
                    continue
                flattened.append(float(series.mean()))
            if not flattened:
                return np.nan
            return float(np.mean(flattened))

        def _mean_abs_diff(series: Any) -> float:
            values = _coerce_series(series).dropna()
            if len(values) < 2:
                return np.nan
            return float(np.mean(np.abs(np.diff(values.to_numpy(dtype=float)))))

        def _saturation_ratio(series: Any, low: Any, high: Any) -> float:
            values = _coerce_series(series).dropna()
            if values.empty:
                return np.nan
            try:
                low_value = float(low)
                high_value = float(high)
            except Exception:
                return np.nan
            saturated = (values <= low_value) | (values >= high_value)
            return float(np.mean(saturated)) if len(saturated) else np.nan

        def _rolling_std_mean(series: Any, window: Any) -> float:
            values = _coerce_series(series).dropna()
            if values.empty:
                return np.nan
            try:
                window_size = int(window)
            except Exception:
                return np.nan
            if window_size <= 1 or len(values) < window_size:
                return np.nan
            rolling_std = values.rolling(window=window_size, min_periods=max(1, window_size // 2)).std().dropna()
            if rolling_std.empty:
                return np.nan
            return float(rolling_std.mean())

        def _derivative_std(series: Any, timestamps: Any = None) -> float:
            values = _coerce_series(series).dropna()
            if len(values) < 2:
                return np.nan
            if timestamps is None:
                diff = np.diff(values.to_numpy(dtype=float))
                return float(np.std(diff)) if len(diff) else np.nan

            time_values = _coerce_series(timestamps).dropna()
            if len(time_values) < 2:
                return np.nan

            aligned = pd.concat([values, time_values], axis=1).dropna()
            if len(aligned) < 2:
                return np.nan

            signal_values = aligned.iloc[:, 0].to_numpy(dtype=float)
            time_values = aligned.iloc[:, 1].to_numpy(dtype=float)
            dt = np.diff(time_values)
            dpwm = np.diff(signal_values)
            min_len = min(len(dpwm), len(dt))
            if min_len <= 0:
                return np.nan
            valid = (dt[:min_len] > 0) & np.isfinite(dt[:min_len])
            if not np.any(valid):
                return np.nan
            with np.errstate(divide='ignore', invalid='ignore'):
                deriv = dpwm[:min_len][valid] / dt[:min_len][valid]
            deriv = deriv[np.isfinite(deriv)]
            if deriv.size == 0:
                return np.nan
            return float(np.std(deriv))

        def _diff(series: Any) -> np.ndarray:
            values = _coerce_series(series).dropna()
            if len(values) < 2:
                return np.array([])
            return np.diff(values.to_numpy(dtype=float))

        def _residual_std(series: Any, timestamps: Any) -> float:
            """СКО остатков от линейного тренда (отклонение от профиля)."""
            values = _coerce_series(series).dropna()
            time_values = _coerce_series(timestamps).dropna()
            aligned = pd.concat([values, time_values], axis=1).dropna()
            if len(aligned) < 5:
                return np.nan
            y = aligned.iloc[:, 0].to_numpy(dtype=float)
            t = aligned.iloc[:, 1].to_numpy(dtype=float)
            t_norm = t - t[0]
            if np.std(t_norm) < 1e-10:
                return float(np.std(y))
            coeffs = np.polyfit(t_norm, y, 1)
            predicted = np.polyval(coeffs, t_norm)
            residuals = y - predicted
            return float(np.std(residuals))

        def _transition_rate(series: Any, sample_rate: Any) -> float:
            values = _coerce_series(series).fillna(0.0)
            if len(values) < 2:
                return np.nan
            try:
                rate = float(sample_rate)
            except Exception:
                rate = np.nan
            if not np.isfinite(rate) or rate <= 0:
                return np.nan
            transitions = float(_count_transitions(values))
            duration_sec = max((len(values) - 1) / rate, 1e-9)
            return float(transitions / duration_sec)

        def _pairwise_abs_correlation(left: Any, right: Any) -> float:
            left_series = _coerce_series(left).dropna()
            right_series = _coerce_series(right).dropna()
            min_len = min(len(left_series), len(right_series))
            if min_len < 2:
                return np.nan
            left_slice = left_series.iloc[:min_len].to_numpy(dtype=float)
            right_slice = right_series.iloc[:min_len].to_numpy(dtype=float)
            corr = np.corrcoef(left_slice, right_slice)[0, 1]
            if np.isnan(corr):
                return np.nan
            return float(abs(corr))

        def _mean_pairwise_abs_correlation(*series: Any) -> float:
            flattened: List[Any] = [item for item in series if item is not None]
            if len(flattened) < 2:
                return np.nan
            correlations: List[float] = []
            for i in range(len(flattened)):
                for j in range(i + 1, len(flattened)):
                    corr = _pairwise_abs_correlation(flattened[i], flattened[j])
                    if np.isfinite(corr):
                        correlations.append(float(corr))
            if not correlations:
                return np.nan
            return float(np.mean(correlations))

        def _pairwise_abs_value_correlation(left: Any, right: Any) -> float:
            left_series = _coerce_series(left).dropna()
            right_series = _coerce_series(right).dropna()
            min_len = min(len(left_series), len(right_series))
            if min_len < 2:
                return np.nan
            left_slice = np.abs(left_series.iloc[:min_len].to_numpy(dtype=float))
            right_slice = np.abs(right_series.iloc[:min_len].to_numpy(dtype=float))
            corr = np.corrcoef(left_slice, right_slice)[0, 1]
            if np.isnan(corr):
                return np.nan
            return float(abs(corr))

        def _ratio_above(series: Any, threshold: Any) -> float:
            values = _coerce_series(series).dropna()
            if values.empty:
                return np.nan
            try:
                threshold_value = float(threshold)
            except Exception:
                return np.nan
            return float(np.mean(values > threshold_value))

        def _binary_abs(value: Any) -> Any:
            return _elementwise(value, np.abs)

        def _safe_mean(value: Any) -> float:
            series = _coerce_series(value).dropna()
            if series.empty:
                return np.nan
            return float(series.mean())

        def _safe_std(value: Any) -> float:
            series = _coerce_series(value).dropna()
            if series.empty or len(series) == 1:
                return 0.0 if len(series) == 1 else np.nan
            value = float(series.std(ddof=0))
            return 0.0 if np.isnan(value) else value

        def _safe_sum(value: Any) -> float:
            series = _coerce_series(value).dropna()
            if series.empty:
                return np.nan
            return float(series.sum())

        def _safe_max(value: Any) -> float:
            series = _coerce_series(value).dropna()
            if series.empty:
                return np.nan
            return float(series.max())

        def _safe_min(value: Any) -> float:
            series = _coerce_series(value).dropna()
            if series.empty:
                return np.nan
            return float(series.min())

        registry.register("abs", _binary_abs)
        registry.register("sqrt", lambda value: _elementwise(value, np.sqrt))
        registry.register("exp", lambda value: _elementwise(value, np.exp))
        registry.register("tan", lambda value: _elementwise(value, np.tan))
        registry.register("deg2rad", lambda value: _elementwise(value, np.deg2rad))
        registry.register("rad2deg", lambda value: _elementwise(value, np.rad2deg))
        registry.register("clip", lambda value, low=None, high=None: np.clip(value, low, high))
        registry.register("mean", _safe_mean)
        registry.register("std", _safe_std)
        registry.register("sum", _safe_sum)
        registry.register("max", _safe_max)
        registry.register("min", _safe_min)
        registry.register("circular_std", _circular_std)
        registry.register("circular_rmse", _circular_rmse)
        registry.register("count_transitions", _count_transitions)
        registry.register("weighted_score", _weighted_score)
        registry.register("mean_abs_diff", _mean_abs_diff)
        registry.register("transition_rate", _transition_rate)
        registry.register("pairwise_abs_correlation", _pairwise_abs_correlation)
        registry.register("mean_pairwise_abs_correlation", _mean_pairwise_abs_correlation)
        registry.register("pairwise_abs_value_correlation", _pairwise_abs_value_correlation)
        registry.register("ratio_above", _ratio_above)
        registry.register("saturation_ratio", _saturation_ratio)
        registry.register("rolling_std_mean", _rolling_std_mean)
        registry.register("derivative_std", _derivative_std)
        registry.register("diff", _diff)
        registry.register("residual_std", _residual_std)
        registry.register("unwrap", _unwrap_series)
        registry.register("principal_angle", _principal_angle)
        registry.register("angle_residual", lambda left, right: _principal_angle(_unwrap_series(left) - _unwrap_series(right)))
        registry.register("circular_mean", _circular_mean)
        return registry


class _SafeExpressionEvaluator(ast.NodeVisitor):
    """Безопасный интерпретатор выражений для формул метрик."""

    def __init__(
        self,
        data: pd.DataFrame,
        registry: FunctionRegistry,
        variables: Optional[Mapping[str, Any]] = None,
    ) -> None:
        self.data = self._dedupe_columns(data)
        self.registry = registry
        self.variables = dict(variables or {})

    @staticmethod
    def _dedupe_columns(data: pd.DataFrame) -> pd.DataFrame:
        if data.columns.duplicated().any():
            duplicated = list(data.columns[data.columns.duplicated()].unique())
            logger.warning("Найдены дублирующиеся столбцы в данных для MetricEngine: %s. Оставляем первое вхождение.", duplicated)
            return data.loc[:, ~data.columns.duplicated(keep="first")].copy()
        return data.copy()

    def evaluate(self, expression: str) -> Any:
        tree = ast.parse(expression.replace("^", "**"), mode="eval")
        return self.visit(tree.body)

    def visit_Name(self, node: ast.Name) -> Any:
        if node.id in self.variables:
            return self.variables[node.id]
        if node.id in self.data.columns:
            return self.data[node.id]
        if node.id == "True":
            return True
        if node.id == "False":
            return False
        if node.id == "None":
            return None
        raise KeyError(f"Неизвестный символ в выражении метрики: {node.id}")

    def visit_Constant(self, node: ast.Constant) -> Any:
        return node.value

    def visit_Num(self, node: ast.Num) -> Any:  # pragma: no cover - compatibility for old Python AST nodes
        return node.n

    def visit_BinOp(self, node: ast.BinOp) -> Any:
        left = self.visit(node.left)
        right = self.visit(node.right)
        op = node.op
        if isinstance(op, ast.Add):
            return left + right
        if isinstance(op, ast.Sub):
            return left - right
        if isinstance(op, ast.Mult):
            return left * right
        if isinstance(op, ast.Div):
            return left / right
        if isinstance(op, ast.FloorDiv):
            return left // right
        if isinstance(op, ast.Mod):
            return left % right
        if isinstance(op, ast.Pow):
            return left ** right
        raise ValueError(f"Недопустимая операция в выражении метрики: {type(op).__name__}")

    def visit_UnaryOp(self, node: ast.UnaryOp) -> Any:
        operand = self.visit(node.operand)
        if isinstance(node.op, ast.UAdd):
            return +operand
        if isinstance(node.op, ast.USub):
            return -operand
        if isinstance(node.op, ast.Not):
            return not operand
        raise ValueError(f"Недопустимая унарная операция: {type(node.op).__name__}")

    def visit_Call(self, node: ast.Call) -> Any:
        if not isinstance(node.func, ast.Name):
            raise ValueError("Вызовы только через простое имя функции разрешены")

        func_name = node.func.id
        if not self.registry.contains(func_name):
            raise KeyError(f"Функция '{func_name}' не зарегистрирована")

        args = [self.visit(arg) for arg in node.args]
        kwargs = {kw.arg: self.visit(kw.value) for kw in node.keywords if kw.arg is not None}
        if kwargs:
            return self.registry.get(func_name)(*args, **kwargs)
        return self.registry.evaluate(func_name, *args)

    def visit_Compare(self, node: ast.Compare) -> Any:
        left = self.visit(node.left)
        result = True
        current = left
        for op, comparator in zip(node.ops, node.comparators):
            right = self.visit(comparator)
            if isinstance(op, ast.Gt):
                result = result and bool(current > right)
            elif isinstance(op, ast.GtE):
                result = result and bool(current >= right)
            elif isinstance(op, ast.Lt):
                result = result and bool(current < right)
            elif isinstance(op, ast.LtE):
                result = result and bool(current <= right)
            elif isinstance(op, ast.Eq):
                result = result and bool(current == right)
            elif isinstance(op, ast.NotEq):
                result = result and bool(current != right)
            else:
                raise ValueError(f"Недопустимая операция сравнения: {type(op).__name__}")
            current = right
        return result

    def generic_visit(self, node: ast.AST) -> Any:
        raise ValueError(f"Недопустимый узел выражения: {type(node).__name__}")


class MetricEngine:
    """Движок вычисления метрик по декларативному YAML-конфигу."""

    def __init__(
        self,
        metric_config: Optional[Any] = None,
        function_registry: Optional[FunctionRegistry] = None,
    ) -> None:
        self._metric_config = metric_config or get_metric_config()
        self._function_registry = function_registry or FunctionRegistry.create_default()

    @property
    def metric_config(self) -> Any:
        return self._metric_config

    @property
    def function_registry(self) -> FunctionRegistry:
        return self._function_registry

    def get_metric_definition(self, metric_name: str) -> Optional[MetricDefinition]:
        config = self._metric_config.get_metric_config(metric_name)
        if not config:
            return None

        thresholds = dict(config.get("thresholds", {}) or {})
        required_fields = tuple(config.get("required_fields", []) or [])
        source_fields = tuple(config.get("source_fields", []) or [])

        return MetricDefinition(
            name=metric_name,
            level=int(config.get("level", 0) or 0),
            calculation=str(config.get("calculation", "") or ""),
            description=str(config.get("description", metric_name) or metric_name),
            required_fields=required_fields,
            source_fields=source_fields,
            units=str(config.get("units", "") or ""),
            provenance_type=str(config.get("provenance_type", "derived") or "derived"),
            fallback_provenance_type=str(config.get("fallback_provenance_type", "fallback") or "fallback"),
            fallback_note=config.get("fallback_note"),
            thresholds=thresholds,
            enabled=bool(config.get("enabled", True)),
            display_name=str(config.get("display_name", "") or ""),
            score_metric=bool(config.get("score_metric", True)),
            raw_config=dict(config),
        )

    def get_metrics_for_level(self, level: int) -> List[MetricDefinition]:
        definitions: List[MetricDefinition] = []
        for metric_name, config in self._metric_config.get_metrics().items():
            if int(config.get("level", 0) or 0) != level:
                continue
            definition = self.get_metric_definition(metric_name)
            if definition and definition.enabled:
                definitions.append(definition)
        return definitions

    def compute_metric(
        self,
        metric_name: str,
        data: pd.DataFrame,
        variables: Optional[Mapping[str, Any]] = None,
    ) -> MetricComputation:
        definition = self.get_metric_definition(metric_name)
        if definition is None:
            logger.warning("Метрика %s не найдена в конфигурации", metric_name)
            return MetricComputation(
                metric_name=metric_name,
                level=0,
                value=np.nan,
                passed=False,
                threshold=np.nan,
                comparison="unknown",
                provenance_type="fallback",
                source_fields=[],
                description=metric_name,
                raw_thresholds={},
                raw_expression="",
                is_fallback=True,
            )

        runtime_variables: Dict[str, Any] = {}
        if variables:
            runtime_variables.update(dict(variables))
        params = definition.raw_config.get("params", {}) if isinstance(definition.raw_config, dict) else {}
        if isinstance(params, dict):
            runtime_variables.update(params)

        if definition.name == "l6_hit_probability" and "sigma" not in runtime_variables:
            runtime_variables["sigma"] = self._derive_hit_probability_sigma(data)

        aliased_data = self._apply_field_aliases(definition, data)
        min_points = int((definition.raw_config.get("min_points", 0) if isinstance(definition.raw_config, dict) else 0) or 0)
        if min_points > 0 and definition.required_fields:
            available_required = [field for field in definition.required_fields if field in aliased_data.columns]
            if len(available_required) == len(definition.required_fields):
                aligned = aliased_data[list(definition.required_fields)].apply(pd.to_numeric, errors="coerce").dropna()
                if len(aligned) < min_points:
                    logger.debug(
                        "Метрика %s пропущена: недостаточно точек (%s < %s)",
                        definition.name,
                        len(aligned),
                        min_points,
                    )
                    return MetricComputation(
                        metric_name=definition.name,
                        level=definition.level,
                        value=np.nan,
                        passed=False,
                        threshold=np.nan,
                        comparison=self._infer_comparison(definition.thresholds),
                        provenance_type=definition.fallback_provenance_type,
                        source_fields=list(definition.required_fields),
                        description=definition.description,
                        fallback_note=definition.fallback_note,
                        raw_thresholds=dict(definition.thresholds),
                        raw_expression=definition.calculation,
                        is_fallback=True,
                        score_metric=definition.score_metric,
                    )

        evaluator = _SafeExpressionEvaluator(data=aliased_data, registry=self._function_registry, variables=runtime_variables)
        value = self._evaluate_metric(definition, evaluator)

        comparison = self._infer_comparison(definition.thresholds)
        threshold = self._select_threshold(definition.thresholds, comparison)
        source_fields = self._resolve_source_fields(definition, aliased_data)
        provenance_type = definition.provenance_type
        is_fallback = False

        if np.isnan(value):
            provenance_type = definition.fallback_provenance_type
            is_fallback = True
            source_fields = list(source_fields or definition.required_fields)

        passed, borderline = self._evaluate_pass(value, threshold, comparison)
        if np.isnan(value):
            passed = False
            borderline = False

        description = definition.description
        if is_fallback and definition.fallback_note:
            description = f"{description} ({definition.fallback_note})"

        raw_thresholds = dict(definition.thresholds)
        if definition.units:
            raw_thresholds.setdefault("units", definition.units)

        return MetricComputation(
            metric_name=definition.name,
            level=definition.level,
            value=float(value) if np.isfinite(value) else np.nan,
            passed=passed,
            threshold=float(threshold) if np.isfinite(threshold) else np.nan,
            comparison=comparison,
            provenance_type=provenance_type,
            source_fields=source_fields,
            description=description,
            fallback_note=definition.fallback_note,
            raw_thresholds=raw_thresholds,
            raw_expression=definition.calculation,
            is_fallback=is_fallback,
            score_metric=definition.score_metric,
            borderline=borderline,
        )

    def compute_level(
        self,
        level: int,
        data: pd.DataFrame,
        variables: Optional[Mapping[str, Any]] = None,
    ) -> List[MetricComputation]:
        return [self.compute_metric(defn.name, data, variables=variables) for defn in self.get_metrics_for_level(level)]

    def compute_all(
        self,
        data: pd.DataFrame,
        levels: Optional[Iterable[int]] = None,
        variables: Optional[Mapping[str, Any]] = None,
    ) -> Dict[int, List[MetricComputation]]:
        selected_levels = list(levels) if levels is not None else sorted({int(cfg.get("level", 0) or 0) for cfg in self._metric_config.get_metrics().values()})
        result: Dict[int, List[MetricComputation]] = {}
        for level in selected_levels:
            result[level] = self.compute_level(level, data, variables=variables)
        return result

    def compute_metric_result(
        self,
        metric_name: str,
        data: pd.DataFrame,
        variables: Optional[Mapping[str, Any]] = None,
    ) -> MetricResult:
        return self.compute_metric(metric_name, data, variables=variables).to_metric_result()

    def append_declarative_metric_results(
        self,
        data: pd.DataFrame,
        existing_metrics: Sequence[MetricResult],
        candidate_metrics: Sequence[Tuple[str, str]],
        *,
        variables: Optional[Mapping[str, Any]] = None,
        description_suffix: str = "runtime declarative path via MetricEngine",
    ) -> List[MetricResult]:
        """Вычисляет и добавляет безопасные declarative-метрики без дублирования boilerplate.

        Parameters
        ----------
        data:
            Таблица с данными для расчёта метрик.
        existing_metrics:
            Уже вычисленные метрики, чтобы не добавлять дубликаты.
        candidate_metrics:
            Пары ``(metric_name, required_field)`` для последовательной проверки.
        description_suffix:
            Добавка к описанию метрики, если оно уже есть. Пустая строка отключает
            модификацию описания.
        """
        existing_names = {metric.name for metric in existing_metrics}
        appended: List[MetricResult] = []
        appended_names: Set[str] = set()

        for metric_name, required_field in candidate_metrics:
            if metric_name in existing_names or metric_name in appended_names:
                continue
            if required_field not in data.columns:
                continue

            metric_result = self.compute_metric_result(metric_name, data, variables=variables)
            if np.isnan(metric_result.value):
                continue

            if description_suffix:
                metric_result.description = (
                    f"{metric_result.description} ({description_suffix})"
                    if metric_result.description
                    else description_suffix
                )
            appended.append(metric_result)
            appended_names.add(metric_name)

        return appended

    def _derive_hit_probability_sigma(self, data: pd.DataFrame) -> float:
        """Оценивает sigma для Rayleigh-модели hit probability по raw error полям."""
        required = ["error_yaw_raw", "error_pitch_raw"]
        if not all(field in data.columns for field in required):
            return np.nan

        aligned = data[required].apply(pd.to_numeric, errors="coerce").dropna()
        if aligned.empty:
            return np.nan

        # Используем RMS двух компонент ошибки как приближение sigma.
        values = aligned.to_numpy(dtype=float)
        sigma = np.sqrt(np.mean(np.square(values[:, 0]) + np.square(values[:, 1])) / 2.0)
        return float(sigma) if np.isfinite(sigma) else np.nan

    def _apply_field_aliases(self, definition: MetricDefinition, data: pd.DataFrame) -> pd.DataFrame:
        """Создаёт канонические алиасы столбцов на основе field_aliases из конфига."""
        if not isinstance(definition.raw_config, dict):
            return data.copy()

        field_aliases = definition.raw_config.get("field_aliases", {}) or {}
        if not isinstance(field_aliases, dict) or not field_aliases:
            return data.copy()

        aliased = data.copy()
        for canonical_name, aliases in field_aliases.items():
            if canonical_name in aliased.columns:
                continue
            if isinstance(aliases, str):
                aliases = [aliases]
            elif not isinstance(aliases, (list, tuple, set)):
                aliases = [aliases]

            for alias_name in aliases:
                if alias_name in aliased.columns:
                    aliased[canonical_name] = aliased[alias_name]
                    break
        return aliased

    def _evaluate_metric(self, definition: MetricDefinition, evaluator: _SafeExpressionEvaluator) -> float:
        if not definition.calculation:
            return np.nan

        missing_fields = [field for field in definition.required_fields if field not in evaluator.data.columns]
        if missing_fields:
            logger.debug("Метрика %s пропущена: отсутствуют поля %s", definition.name, missing_fields)
            return np.nan

        try:
            value = evaluator.evaluate(definition.calculation)
            if isinstance(value, pd.Series):
                numeric = pd.to_numeric(value, errors="coerce").dropna()
                if numeric.empty:
                    return np.nan
                return float(numeric.mean())
            if isinstance(value, np.ndarray):
                numeric = pd.to_numeric(pd.Series(value.ravel()), errors="coerce").dropna()
                if numeric.empty:
                    return np.nan
                return float(numeric.mean())
            if value is None:
                return np.nan
            return float(value)
        except Exception as exc:
            logger.warning("Ошибка вычисления метрики %s: %s", definition.name, exc)
            return np.nan

    def _resolve_source_fields(self, definition: MetricDefinition, data: pd.DataFrame) -> List[str]:
        if definition.source_fields:
            return [field for field in definition.source_fields if field in data.columns or field in definition.required_fields]

        inferred = self._infer_fields_from_expression(definition.calculation)
        return [field for field in inferred if field in data.columns or field in definition.required_fields]

    @staticmethod
    def _infer_fields_from_expression(expression: str) -> List[str]:
        if not expression:
            return []

        try:
            tree = ast.parse(expression.replace("^", "**"), mode="eval")
        except SyntaxError:
            return []

        names: Set[str] = set()
        function_names = {
            "abs",
            "sqrt",
            "exp",
            "tan",
            "deg2rad",
            "rad2deg",
            "clip",
            "mean",
            "std",
            "sum",
            "max",
            "min",
            "circular_std",
            "circular_rmse",
            "count_transitions",
            "weighted_score",
            "unwrap",
            "principal_angle",
            "angle_residual",
            "circular_mean",
            "mean_abs_diff",
            "transition_rate",
            "pairwise_abs_correlation",
            "mean_pairwise_abs_correlation",
            "pairwise_abs_value_correlation",
            "ratio_above",
            "saturation_ratio",
            "rolling_std_mean",
            "derivative_std",
        }

        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id not in function_names:
                names.add(node.id)
        return sorted(names)

    @staticmethod
    def _infer_comparison(thresholds: Mapping[str, Any]) -> str:
        good = thresholds.get("good")
        warning = thresholds.get("warning")
        critical = thresholds.get("critical")
        if all(isinstance(v, (int, float, np.number)) for v in (good, warning, critical) if v is not None):
            if good is not None and critical is not None and good <= critical:
                return "lower_is_better"
            if good is not None and critical is not None and good >= critical:
                return "higher_is_better"
        if good is not None and warning is not None:
            return "lower_is_better" if good <= warning else "higher_is_better"
        return "lower_is_better"

    @staticmethod
    def _select_threshold(thresholds: Mapping[str, Any], comparison: str) -> float:
        good = thresholds.get("good")
        warning = thresholds.get("warning")

        candidates = [warning, good]
        for candidate in candidates:
            if isinstance(candidate, (int, float, np.number)) and np.isfinite(candidate):
                return float(candidate)
        return float("nan")

    @staticmethod
    def _evaluate_pass(value: float, threshold: float, comparison: str) -> Tuple[bool, bool]:
        """Оценка PASS/FAIL с зоной гистерезиса ±5%.

        Returns:
            (passed, borderline) — borderline=True если значение в зоне ±5% от порога.
        """
        if np.isnan(value) or np.isnan(threshold):
            return False, False
        hysteresis = 0.05
        if comparison == "higher_is_better":
            if value >= threshold * (1.0 + hysteresis):
                return True, False
            if value < threshold * (1.0 - hysteresis):
                return False, False
            return value >= threshold, True  # borderline: формально passed по жёсткому порогу, но в зоне гистерезиса
        # lower_is_better (default)
        if value <= threshold * (1.0 - hysteresis):
            return True, False
        if value > threshold * (1.0 + hysteresis):
            return False, False
        return value <= threshold, True  # borderline

    def to_metric_result(self, computation: MetricComputation) -> MetricResult:
        return computation.to_metric_result()


__all__ = [
    "MetricDefinition",
    "MetricComputation",
    "FunctionRegistry",
    "MetricEngine",
]
