"""
Уровень 6: Агрегация готовности к атаке.

L6 не дублирует семантику L1-L5, а агрегирует их результаты в итоговую
оценку боевой готовности. Это сохраняет совместимость с GUI и тестами,
при этом делает L6 верхнеуровневым слоем, а не отдельным источником метрик.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple, Union

import numpy as np
import pandas as pd

from gimbal_analyze.analysis.base_analyzer import BaseAnalyzer, LevelResult, MetricResult
from gimbal_analyze.analysis.level1 import Level1Analyzer
from gimbal_analyze.analysis.level2 import Level2ControlAnalyzer
from gimbal_analyze.analysis.level3 import Level3BoundaryAnalyzer
from gimbal_analyze.analysis.level4 import Level4TrackingAnalyzer
from gimbal_analyze.analysis.level5 import Level5BallisticAnalyzer
from gimbal_analyze.analysis.metric_engine import MetricEngine

logger = logging.getLogger(__name__)


@dataclass
class BallisticParameters:
    """Параметры итоговой агрегации уровня 6."""

    overall_score_min: float = 0.70
    worst_case_min: float = 0.55
    min_levels_passed: int = 4
    robust_trim_fraction: float = 0.2


class Level6AttackReadinessAnalyzer(BaseAnalyzer):
    """Анализатор уровня 6: верхнеуровневая готовность к атаке."""

    def __init__(self, paradigm: str = "attack"):
        super().__init__(level=6, name="Боевая готовность", paradigm=paradigm)
        self.ballistic_params = BallisticParameters()
        # Declarative-слой используется точечно для безопасной миграции L6-метрик.
        self.metric_engine = MetricEngine()
        self._load_attack_readiness_parameters()

    def _load_attack_readiness_parameters(self) -> None:
        """Загрузка порогов L6 из конфигурации, если они определены."""
        if "overall_score_min" in self.thresholds:
            self.ballistic_params.overall_score_min = float(self.thresholds["overall_score_min"])
        if "worst_case_min" in self.thresholds:
            self.ballistic_params.worst_case_min = float(self.thresholds["worst_case_min"])
        if "min_levels_passed" in self.thresholds:
            self.ballistic_params.min_levels_passed = int(self.thresholds["min_levels_passed"])
        if "robust_trim_fraction" in self.thresholds:
            self.ballistic_params.robust_trim_fraction = float(self.thresholds["robust_trim_fraction"])

    def analyze(self, data: Union[pd.DataFrame, Dict[str, Any]],
                level_results: Optional[List[LevelResult]] = None) -> LevelResult:
        """Выполнение анализа уровня 6 как агрегатора L1-L5.

        Принимает опциональный список уже вычисленных L1-L5 результатов.
        Если передан — использует их. Иначе создаёт свежие анализаторы.
        """
        logger.info("Запуск анализа уровня 6 (агрегация L1-L5)")

        if isinstance(data, dict):
            df = pd.DataFrame(data)
        else:
            df = data.copy()

        if level_results is not None:
            computed = [lr for lr in level_results if lr.level in range(1, 6)]
            computed.sort(key=lambda lr: lr.level)
            if len(computed) == 5:
                level_results = computed
            else:
                level_results = self._run_lower_levels(df)
        else:
            level_results = self._run_lower_levels(df)
        metrics = self._build_aggregate_metrics(level_results)
        metrics.extend(self._append_declarative_metrics(df, metrics))

        # CEP и P_hit по хвосту (финальная фаза атаки, R <= k * R_min)
        tail_metrics = self._compute_cep_from_tail(df)
        metrics.extend(tail_metrics)

        result = self.create_level_result(metrics, data=df)

        aggregation = self._compute_attack_readiness_aggregation(level_results)
        result.metadata["analysis_mode"] = "aggregate_l1_l5"
        result.metadata["source_levels"] = [lr.level for lr in level_results]
        result.metadata["level_overall_scores"] = {
            f"level{lr.level}": lr.overall_score for lr in level_results
        }
        result.metadata["attack_readiness_aggregation"] = aggregation
        result.metadata["attack_readiness_rule"] = {
            "min_levels_passed": self.ballistic_params.min_levels_passed,
            "overall_score_min": self.ballistic_params.overall_score_min,
            "worst_case_min": self.ballistic_params.worst_case_min,
            "robust_trim_fraction": self.ballistic_params.robust_trim_fraction,
        }

        result.overall_score = aggregation["robust_score"]
        result.passed = aggregation["attack_readiness"]
        result.metadata["overall_score"] = result.overall_score
        result.metadata["attack_readiness"] = result.passed
        return result

    def _run_lower_levels(self, data: pd.DataFrame) -> List[LevelResult]:
        """Запускает L1-L5 и возвращает их результаты без изменения их семантики."""
        analyzers = [
            Level1Analyzer(paradigm=self.paradigm),
            Level2ControlAnalyzer(paradigm=self.paradigm),
            Level3BoundaryAnalyzer(),
            Level4TrackingAnalyzer(paradigm=self.paradigm),
            Level5BallisticAnalyzer(paradigm=self.paradigm),
        ]

        results: List[LevelResult] = []
        for analyzer in analyzers:
            try:
                level_result = analyzer.analyze(data)
                results.append(level_result)
            except Exception:
                logger.exception("Ошибка при выполнении %s", analyzer.__class__.__name__)
                fallback = LevelResult(level=analyzer.level, name=analyzer.name)
                fallback.metrics = [
                    MetricResult(
                        name=f"Ошибка анализа L{analyzer.level}",
                        value=1.0,
                        threshold=0.0,
                        passed=False,
                        unit="",
                        description=f"Не удалось выполнить анализ {analyzer.__class__.__name__}",
                        provenance_type="fallback",
                        source_fields=[],
                    )
                ]
                fallback.calculate_overall_score()
                results.append(fallback)

        return results

    def _build_aggregate_metrics(self, level_results: List[LevelResult]) -> List[MetricResult]:
        """Формирует компактный набор метрик L6 на основе L1-L5."""
        metrics: List[MetricResult] = []
        for level_result in level_results:
            metrics.append(
                MetricResult(
                    name=f"Скор уровня {level_result.level}",
                    metric_id=f"l6_level_{level_result.level}_score",
                    value=float(level_result.overall_score),
                    threshold=0.8,
                    passed=level_result.passed,
                    unit="доля",
                    description=f"Агрегированный скор {level_result.name}",
                    provenance_type="derived",
                    source_fields=[f"level{level_result.level}"],
                )
            )

        source_fields = [f"level{lr.level}" for lr in level_results]
        aggregation = self._compute_attack_readiness_aggregation(level_results)
        metrics.extend([
            MetricResult(
                name="Робастный скор готовности",
                metric_id="l6_robust_aggregate_score",
                value=float(aggregation["robust_score"]),
                threshold=self.ballistic_params.overall_score_min,
                passed=aggregation["robust_score"] >= self.ballistic_params.overall_score_min,
                unit="доля",
                description="Робастная агрегация по скору уровней L1-L5",
                provenance_type="derived",
                source_fields=source_fields,
            ),
            MetricResult(
                name="Минимальный скор уровня",
                metric_id="l6_worst_level_score",
                value=float(aggregation["worst_case"]),
                threshold=self.ballistic_params.worst_case_min,
                passed=aggregation["worst_case"] >= self.ballistic_params.worst_case_min,
                unit="доля",
                description="Худший уровень в цепочке L1-L5",
                provenance_type="derived",
                source_fields=source_fields,
            ),
            MetricResult(
                name="Готовность к атаке",
                metric_id="l6_attack_readiness",
                value=float(1.0 if aggregation["attack_readiness"] else 0.0),
                threshold=1.0,
                passed=aggregation["attack_readiness"],
                unit="bool",
                description="Итоговая оценка боевой готовности на основе L1-L5",
                provenance_type="derived",
                source_fields=source_fields,
            ),
        ])
        return metrics

    def _append_declarative_metrics(self, data: pd.DataFrame, existing_metrics: List[MetricResult]) -> List[MetricResult]:
        """Добавляет безопасные declarative-метрики L6 через MetricEngine."""
        candidate_metrics = [
            ('l6_uav_stability_roll', 'uav_roll'),
            ('l6_uav_stability_pitch', 'uav_pitch'),
            ('l6_uav_stability_yaw', 'uav_yaw'),
            ('l6_airspeed_variation', 'uav_airspeed'),
            ('l6_altitude_variation', 'uav_alt'),
            ('l6_integrated_stability', 'imu_angle_roll'),
        ]
        return self.metric_engine.append_declarative_metric_results(
            data,
            existing_metrics,
            candidate_metrics,
        )

    def _compute_attack_readiness_aggregation(self, level_results: List[LevelResult]) -> Dict[str, Any]:
        """Робастная агрегация L1-L5 в итоговую готовность."""
        if not level_results:
            return {
                "robust_score": 0.0,
                "worst_case": 0.0,
                "success_rate": 0.0,
                "passed_levels": 0,
                "attack_readiness": False,
            }

        scores = np.array([float(lr.overall_score) for lr in level_results], dtype=float)
        passed_levels = sum(1 for lr in level_results if lr.passed)
        success_rate = passed_levels / len(level_results)
        worst_case = float(np.min(scores))
        robust_score = self._trimmed_mean(scores, self.ballistic_params.robust_trim_fraction)
        attack_readiness = (
            passed_levels >= self.ballistic_params.min_levels_passed
            and robust_score >= self.ballistic_params.overall_score_min
            and worst_case >= self.ballistic_params.worst_case_min
        )
        return {
            "robust_score": float(robust_score),
            "worst_case": worst_case,
            "success_rate": float(success_rate),
            "passed_levels": int(passed_levels),
            "attack_readiness": bool(attack_readiness),
        }

    @staticmethod
    def _trimmed_mean(values: np.ndarray, trim_fraction: float) -> float:
        """Простая робастная агрегация через усечённое среднее."""
        if values.size == 0:
            return 0.0
        if values.size == 1:
            return float(values[0])

        trim_fraction = float(np.clip(trim_fraction, 0.0, 0.45))
        cut = int(np.floor(values.size * trim_fraction))
        sorted_values = np.sort(values)
        if cut <= 0 or 2 * cut >= sorted_values.size:
            return float(np.mean(sorted_values))
        trimmed = sorted_values[cut:-cut]
        if trimmed.size == 0:
            return float(np.mean(sorted_values))
        return float(np.mean(trimmed))

    def generate_detailed_report(self, result: LevelResult) -> str:
        """Генерация детального текстового отчёта по агрегированным результатам."""
        report_lines = []
        report_lines.append("=" * 80)
        report_lines.append("ОТЧЁТ УРОВНЯ 6: АНАЛИЗ БОЕВОЙ ГОТОВНОСТИ")
        report_lines.append(f"Парадигма: {self.paradigm}")
        report_lines.append(f"Робастный скор: {result.overall_score:.2%}")
        report_lines.append(f"Статус: {'ПРОЙДЕНО' if result.passed else 'НЕ ПРОЙДЕНО'}")
        report_lines.append("=" * 80)

        source_scores = result.metadata.get("level_overall_scores", {})
        if source_scores:
            report_lines.append("Агрегированные уровни:")
            report_lines.append("-" * 40)
            for level_name, score in source_scores.items():
                report_lines.append(f"  • {level_name}: {float(score):.2%}")

        agg = result.metadata.get("attack_readiness_aggregation", {})
        if agg:
            report_lines.append("\nИтоговая агрегация:")
            report_lines.append("-" * 40)
            report_lines.append(f"  • Passed levels: {agg.get('passed_levels', 0)}")
            report_lines.append(f"  • Success rate: {float(agg.get('success_rate', 0.0)):.2%}")
            report_lines.append(f"  • Worst case: {float(agg.get('worst_case', 0.0)):.2%}")
            report_lines.append(f"  • Robust score: {float(agg.get('robust_score', 0.0)):.2%}")
            report_lines.append(f"  • Attack readiness: {'ДА' if agg.get('attack_readiness') else 'НЕТ'}")

        report_lines.append("\n" + "=" * 80)
        report_lines.append("ИНФОРМАЦИЯ ОБ АГРЕГАЦИИ:")
        report_lines.append("-" * 40)
        report_lines.append("  • L6 агрегирует результаты L1-L5")
        report_lines.append("  • Итог строится робастной агрегацией per-level результатов")
        report_lines.append("  • Сохранена обратная совместимость с GUI и отчётами")
        report_lines.append("  • Метрики уровня показывают скор каждого уровня и итоговую готовность")
        report_lines.append("\n" + "=" * 80)

        return "\n".join(report_lines)

    # Коэффициент хвоста для CEP (R_threshold = K_TAIL * R_min).
    # 1.3 = последние ~120м подлёта (финальное пикирование).
    K_TAIL = 1.3
    # Радиус поражения для P_hit (метры). Читается из hardware_config.yaml → warhead.r_kill_m
    R_KILL = 15.0

    @staticmethod
    def _get_r_kill() -> float:
        try:
            from gimbal_analyze.config.hardware_config import get_hardware_config
            return get_hardware_config().get_warhead_r_kill()
        except Exception:
            return 15.0

    def _compute_cep_from_tail(self, data: pd.DataFrame) -> List[MetricResult]:
        """Вычисление CEP и P_hit по хвосту через MetricEngine.

        Методика: task_docs/l6_cep_calc.md
        - Хвост: точки где R <= K_TAIL * R_min
        - Линейный промах: dx_i = R_i * tracker_offset_x * fov_h/2 * pi/180
        - Взвешенное СКО (w = 1/R): sigma_x = sqrt(sum(w*(dx - mean)^2)/sum(w))
        - CEP = 0.5887 * (sigma_x + sigma_y)
        - P_hit = 1 - exp(-r_kill² / (2 * sigma²)), sigma = CEP / 1.1774

        Формулы — в YAML (l6_cep_tail, l6_hit_probability_tail).
        Значения передаются через variables в MetricEngine.
        """
        if 'distance_target' not in data.columns and 'ground_distance_target' not in data.columns:
            return []

        R_col = 'distance_target' if 'distance_target' in data.columns else 'ground_distance_target'
        R = data[R_col].dropna()
        if len(R) < 20:
            return []

        R_min = float(R.min())
        if R_min <= 0:
            return []

        R_thr = self.K_TAIL * R_min
        tail = R <= R_thr
        tail_count = int(tail.sum())
        if tail_count < 10:
            return []

        fov_h = self.ballistic_params.fov_h if hasattr(self.ballistic_params, 'fov_h') else 30.0
        fov_v = self.ballistic_params.fov_v if hasattr(self.ballistic_params, 'fov_v') else 20.0

        if 'tracker_offset_x' not in data.columns or 'tracker_offset_y' not in data.columns:
            return []

        tx = pd.to_numeric(data['tracker_offset_x'], errors='coerce').fillna(0)
        ty = pd.to_numeric(data['tracker_offset_y'], errors='coerce').fillna(0)

        eps_x = np.abs(tx.values.astype(float)) * fov_h / 2.0 * np.pi / 180.0
        eps_y = np.abs(ty.values.astype(float)) * fov_v / 2.0 * np.pi / 180.0
        dx_m = R.values.astype(float) * eps_x
        dy_m = R.values.astype(float) * eps_y

        dx_tail = dx_m[tail.values]
        dy_tail = dy_m[tail.values]
        R_tail = R.values[tail.values]

        w = 1.0 / R_tail
        W = np.sum(w)
        dx_mean = np.sum(w * dx_tail) / W
        dy_mean = np.sum(w * dy_tail) / W
        sigma_x = np.sqrt(np.sum(w * (dx_tail - dx_mean) ** 2) / W)
        sigma_y = np.sqrt(np.sum(w * (dy_tail - dy_mean) ** 2) / W)

        cep = 0.5887 * (sigma_x + sigma_y)

        r_kill = self._get_r_kill()
        sigma_combined = cep / 1.1774
        if sigma_combined > 0:
            p_hit = 1.0 - np.exp(-(r_kill ** 2) / (2.0 * sigma_combined ** 2))
        else:
            p_hit = 1.0

        tail_df = data.loc[tail.values].copy()
        variables = {'cep': float(cep), 'sigma': float(sigma_combined), 'r_kill': float(r_kill)}

        result_cep = self.metric_engine.compute_metric_result('l6_cep_tail', tail_df, variables=variables)
        result_cep.description = (
            f"CEP по хвосту (k={self.K_TAIL}, R<={R_thr:.0f}м, {tail_count} точек): "
            f"{cep:.1f}м"
        )
        result_cep.value = float(cep)

        result_phit = self.metric_engine.compute_metric_result(
            'l6_hit_probability_tail', tail_df, variables=variables
        )
        result_phit.description = (
            f"P_hit = 1 - exp(-{r_kill:.0f}²/(2×({sigma_combined:.1f}м)²)) "
            f"по хвосту ({tail_count} точек): {p_hit:.1%}"
        )
        result_phit.value = float(p_hit)

        return [result_cep, result_phit]
