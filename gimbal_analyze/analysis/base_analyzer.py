"""
Базовый класс для всех анализаторов.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional, Tuple, Union
import pandas as pd
import numpy as np
from datetime import datetime

from gimbal_analyze.analysis.config import get_level_thresholds
from gimbal_analyze.analysis.confidence_calculator import ConfidenceResult, ConfidenceLevel


@dataclass
class MetricResult:
    """Результат вычисления одной метрики."""
    name: str
    value: float
    threshold: float
    passed: bool
    unit: str = ""
    description: str = ""
    confidence: Optional[ConfidenceResult] = None
    provenance_type: str = "derived"  # native / derived / fallback
    source_fields: List[str] = field(default_factory=list)
    metric_id: str = ""               # канонический технический идентификатор (напр. l1_error_yaw_raw)
    score_metric: bool = True         # участвует в overall_score (False = diagnostic only)
    borderline: bool = False          # значение в зоне гистерезиса ±5% от порога

    def to_dict(self) -> Dict[str, Any]:
        """Преобразование в словарь."""
        result = {
            "name": self.name,
            "value": self.value,
            "threshold": self.threshold,
            "passed": self.passed,
            "unit": self.unit,
            "description": self.description,
            "provenance_type": self.provenance_type,
            "source_fields": self.source_fields,
        }
        if self.metric_id:
            result["metric_id"] = self.metric_id
        if not self.score_metric:
            result["score_metric"] = self.score_metric
        if self.borderline:
            result["borderline"] = self.borderline
        if self.confidence:
            result["confidence"] = self.confidence.to_dict()
        return result


@dataclass
class LevelResult:
    """Результат анализа одного уровня."""
    level: int
    name: str
    metrics: List[MetricResult] = field(default_factory=list)
    overall_score: float = 0.0
    passed: bool = False
    timestamp: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)  # Дополнительные метаданные
    confidence: Optional[ConfidenceResult] = None  # Доверенность уровня
    
    def add_metric(self, metric: MetricResult) -> None:
        """Добавление метрики."""
        self.metrics.append(metric)
    
    def calculate_overall_score(self) -> float:
        """Расчёт общего скора уровня (только по score-метрикам)."""
        score_metrics = [m for m in self.metrics if getattr(m, 'score_metric', True)]
        if not score_metrics:
            self.overall_score = 1.0
            self.passed = True
            return self.overall_score

        passed_count = sum(1 for m in score_metrics if m.passed)
        self.overall_score = passed_count / len(score_metrics)
        self.passed = self.overall_score >= 0.8  # 80% score-метрик должны быть пройдены
        return self.overall_score
    
    def calculate_confidence(self, confidence_calculator=None, data=None, attack_count=0) -> Optional[ConfidenceResult]:
        """Расчёт доверенности уровня."""
        if not confidence_calculator or data is None:
            return None
        
        # Вычисляем доверенность для всех метрик уровня
        level_confidences = confidence_calculator.calculate_level_confidence(
            level=self.level,
            data=data,
            attack_count=attack_count
        )
        
        # Вычисляем среднюю доверенность уровня
        if level_confidences:
            numeric_confidences = [result.numeric_confidence for result in level_confidences.values()]
            avg_confidence = np.mean(numeric_confidences)
            
            # Определяем уровень доверенности
            if avg_confidence >= 0.85:
                confidence_level = ConfidenceLevel.HIGH
            elif avg_confidence >= 0.65:
                confidence_level = ConfidenceLevel.MEDIUM
            elif avg_confidence >= 0.35:
                confidence_level = ConfidenceLevel.LOW
            else:
                confidence_level = ConfidenceLevel.VERY_LOW
            
            # Создаём результат доверенности уровня
            self.confidence = ConfidenceResult(
                metric_name=f"Level {self.level}",
                confidence_level=confidence_level,
                components=[],  # Можно собрать компоненты из метрик
                required_fields=confidence_calculator.required_fields_by_level.get(self.level, []),
                missing_fields=[],  # Можно вычислить
                data_quality_issues=[]  # Можно собрать
            )
        
        return self.confidence
    
    def to_dict(self) -> Dict[str, Any]:
        """Преобразование в словарь."""
        result = {
            "level": self.level,
            "name": self.name,
            "overall_score": self.overall_score,
            "passed": self.passed,
            "timestamp": self.timestamp.isoformat(),
            "metrics": [m.to_dict() for m in self.metrics],
            "metadata": self.metadata
        }
        if self.confidence:
            result["confidence"] = self.confidence.to_dict()
        return result


@dataclass
class AnalysisResult:
    """Результат комплексного анализа."""
    levels: List[LevelResult] = field(default_factory=list)
    overall_score: float = 0.0
    attack_readiness: bool = False
    paradigm: str = "attack"
    timestamp: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)  # Дополнительные метаданные
    
    def add_level(self, level_result: LevelResult) -> None:
        """Добавление результата уровня."""
        self.levels.append(level_result)
    
    def add_skipped_level(self, level: int, name: str, reason: str, missing_fields: List[str] = None):
        """
        Добавление информации о пропущенном уровне (ReducedAnalyze).
        
        Args:
            level: Номер уровня (1-6)
            name: Название уровня
            reason: Причина пропуска
            missing_fields: Список отсутствующих полей (опционально)
        """
        if 'skipped_levels' not in self.metadata:
            self.metadata['skipped_levels'] = []
        
        skipped_info = {
            'level': level,
            'name': name,
            'reason': reason,
            'missing_fields': missing_fields or [],
            'timestamp': datetime.now().isoformat()
        }
        self.metadata['skipped_levels'].append(skipped_info)
    
    def calculate_overall_score(self) -> float:
        """Расчёт общего скора анализа."""
        if not self.levels:
            return 0.0
        
        # Взвешенная сумма: более высокие уровни имеют больший вес
        weights = [1.0, 1.2, 1.4, 1.6, 1.8, 2.0]  # Веса для уровней 1-6
        total_weighted_score = 0.0
        total_weight = 0.0
        
        for i, level in enumerate(self.levels):
            if i < len(weights):
                weight = weights[i]
            else:
                weight = 1.0
            
            total_weighted_score += level.overall_score * weight
            total_weight += weight
        
        self.overall_score = total_weighted_score / total_weight if total_weight > 0 else 0.0
        return self.overall_score
    
    def calculate_attack_readiness(self) -> bool:
        """Расчёт готовности к атаке."""
        if not self.levels:
            return False
        
        # Все уровни должны быть пройдены
        all_passed = all(level.passed for level in self.levels)
        
        # Дополнительные условия для уровня 6
        level6_result = next((level for level in self.levels if level.level == 6), None)
        if level6_result:
            # Если есть уровень 6, используем его результат
            self.attack_readiness = level6_result.passed
        else:
            # Иначе используем общее правило
            self.attack_readiness = all_passed and self.overall_score >= 0.9
        
        return self.attack_readiness
    
    def to_dict(self) -> Dict[str, Any]:
        """Преобразование в словарь."""
        return {
            "overall_score": self.overall_score,
            "attack_readiness": self.attack_readiness,
            "paradigm": self.paradigm,
            "timestamp": self.timestamp.isoformat(),
            "levels": [level.to_dict() for level in self.levels],
            "metadata": self.metadata
        }
    
    def to_dataframe(self) -> pd.DataFrame:
        """Преобразование в DataFrame."""
        rows = []
        for level in self.levels:
            for metric in level.metrics:
                rows.append({
                    "level": level.level,
                    "level_name": level.name,
                    "metric_name": metric.name,
                    "value": metric.value,
                    "threshold": metric.threshold,
                    "passed": metric.passed,
                    "unit": metric.unit,
                    "description": metric.description
                })
        
        return pd.DataFrame(rows)


class BaseAnalyzer(ABC):
    """Абстрактный базовый класс для анализаторов."""
    
    def __init__(self, level: int, name: str, paradigm: str = "attack", confidence_calculator=None):
        """
        Инициализация анализатора.
        
        Args:
            level: Номер уровня (1-6)
            name: Название уровня
            paradigm: Парадигма анализа ("tracking" или "attack")
            confidence_calculator: Экземпляр ConfidenceCalculator для вычисления доверенности
        """
        self.level = level
        self.name = name
        self.paradigm = paradigm
        self.thresholds = get_level_thresholds(level, paradigm)
        self.confidence_calculator = confidence_calculator
    
    @abstractmethod
    def analyze(self, data: Union[pd.DataFrame, Dict[str, Any]]) -> LevelResult:
        """
        Основной метод анализа.
        
        Args:
            data: Данные для анализа (DataFrame или словарь)
            
        Returns:
            LevelResult: Результат анализа уровня
        """
        pass
    
    def create_metric(self, name: str, value: float, threshold_key: str,
                      unit: str = "", description: str = "",
                      confidence: Optional[ConfidenceResult] = None,
                      provenance_type: str = "derived",
                      source_fields: Optional[List[str]] = None,
                      metric_id: str = "",
                      score_metric: bool = True) -> MetricResult:
        """
        Создание результата метрики.
        
        Args:
            name: Отображаемое название метрики
            value: Значение метрики
            threshold_key: Ключ порога в конфигурации
            unit: Единица измерения
            description: Описание метрики
            confidence: Результат доверенности метрики (опционально)
            provenance_type: Тип происхождения метрики (native/derived/fallback)
            source_fields: Список исходных полей, участвовавших в расчёте
            metric_id: Канонический технический идентификатор (напр. l1_error_yaw_raw)
            score_metric: Участвует ли метрика в overall_score (False = diagnostic)
            
        Returns:
            MetricResult: Результат метрики
        """
        threshold = self.thresholds.get(threshold_key, float('inf'))
        if threshold >= 0:
            passed, borderline = _hysteresis_pass(value, threshold, lower_is_better=True)
        else:
            passed, borderline = _hysteresis_pass(value, abs(threshold), lower_is_better=False)
        
        return MetricResult(
            name=name,
            value=value,
            threshold=threshold,
            passed=passed,
            unit=unit,
            description=description,
            confidence=confidence,
            provenance_type=provenance_type,
            source_fields=source_fields or [],
            metric_id=metric_id,
            score_metric=score_metric,
            borderline=borderline,
        )
    
    def create_metric_with_confidence(self, name: str, value: float, threshold_key: str,
                                      data: pd.DataFrame, attack_count: int = 0,
                                      unit: str = "", description: str = "",
                                      provenance_type: str = "derived",
                                      source_fields: Optional[List[str]] = None,
                                      metric_id: str = "",
                                      score_metric: bool = True) -> MetricResult:
        """
        Создание результата метрики с автоматическим вычислением доверенности.
        
        Args:
            name: Название метрики
            value: Значение метрики
            threshold_key: Ключ порога в конфигурации
            data: DataFrame с данными для вычисления доверенности
            attack_count: Количество атак в данных
            unit: Единица измерения
            description: Описание метрики
            provenance_type: Тип происхождения метрики (native/derived/fallback)
            source_fields: Список исходных полей, участвовавших в расчёте
            
        Returns:
            MetricResult: Результат метрики с доверенностью
        """
        threshold = self.thresholds.get(threshold_key, float('inf'))
        if threshold >= 0:
            passed, borderline = _hysteresis_pass(value, threshold, lower_is_better=True)
        else:
            passed, borderline = _hysteresis_pass(value, abs(threshold), lower_is_better=False)
        
        confidence = None
        if self.confidence_calculator and data is not None:
            confidence = self.confidence_calculator.calculate_metric_confidence(
                metric_name=name,
                data=data,
                attack_count=attack_count
            )
        
        return MetricResult(
            name=name,
            value=value,
            threshold=threshold,
            passed=passed,
            unit=unit,
            description=description,
            confidence=confidence,
            provenance_type=provenance_type,
            source_fields=source_fields or [],
            metric_id=metric_id,
            score_metric=score_metric,
            borderline=borderline,
        )
    
    def create_level_result(self, metrics: List[MetricResult],
                           data: pd.DataFrame = None,
                           attack_count: int = 0) -> LevelResult:
        """
        Создание результата уровня.
        
        Args:
            metrics: Список метрик
            data: DataFrame с данными для вычисления доверенности уровня
            attack_count: Количество атак в данных
            
        Returns:
            LevelResult: Результат уровня
        """
        deduplicated_metrics = self._deduplicate_metrics(metrics)

        result = LevelResult(
            level=self.level,
            name=self.name,
            metrics=deduplicated_metrics
        )
        result.calculate_overall_score()
        
        # Вычисляем доверенность уровня, если есть калькулятор и данные
        if self.confidence_calculator and data is not None:
            result.calculate_confidence(
                confidence_calculator=self.confidence_calculator,
                data=data,
                attack_count=attack_count
            )
        
        return result

    def _deduplicate_metrics(self, metrics: List[MetricResult]) -> List[MetricResult]:
        """Убирает дубли метрик: сначала по metric_id, затем по display name.

        Приоритеты при конфликте:
        1. non-fallback метрика лучше fallback;
        2. native лучше derived;
        3. при равенстве сохраняется первое вхождение как более legacy-совместимое.

        Два прохода:
        - Первый проход: дедупликация по metric_id (если поле непустое).
        - Второй проход: дедупликация по name для метрик без metric_id
          и для обратной совместимости.
        """
        if not metrics:
            return metrics

        def metric_priority(metric: MetricResult) -> tuple:
            provenance = (metric.provenance_type or "derived").lower()
            is_fallback = 1 if provenance == "fallback" else 0
            is_derived = 1 if provenance == "derived" else 0
            is_native = 0 if provenance == "native" else 1
            return (is_fallback, is_derived, is_native)

        # Pass 1: deduplicate by metric_id (stricter, canonical)
        best_by_id: Dict[str, MetricResult] = {}
        id_order: List[str] = []
        remaining: List[MetricResult] = []

        for metric in metrics:
            mid = metric.metric_id.strip() if metric.metric_id else ""
            if mid:
                if mid not in best_by_id:
                    best_by_id[mid] = metric
                    id_order.append(mid)
                elif metric_priority(metric) < metric_priority(best_by_id[mid]):
                    best_by_id[mid] = metric
            else:
                remaining.append(metric)

        # Pass 2: deduplicate remaining by name
        best_by_name: Dict[str, MetricResult] = {}
        name_order: List[str] = []

        for metric in remaining:
            key = metric.name.strip() if isinstance(metric.name, str) else str(metric.name)
            if key not in best_by_name:
                best_by_name[key] = metric
                name_order.append(key)
            elif metric_priority(metric) < metric_priority(best_by_name[key]):
                best_by_name[key] = metric

        result = [best_by_id[mid] for mid in id_order]
        result.extend(best_by_name[name] for name in name_order)
        return result


def _hysteresis_pass(value: float, threshold: float, *, lower_is_better: bool = True) -> "Tuple[bool, bool]":
    """Оценка PASS/FAIL с зоной гистерезиса ±5% от порога.

    Args:
        value: Значение метрики.
        threshold: Пороговое значение (положительное).
        lower_is_better: True если value ≤ threshold — хорошо.

    Returns:
        (passed, borderline) — borderline=True если значение в зоне ±5% от порога.
    """
    if np.isnan(value) or np.isnan(threshold):
        return False, False
    hysteresis = 0.05
    if lower_is_better:
        if value <= threshold * (1.0 - hysteresis):
            return True, False
        if value > threshold * (1.0 + hysteresis):
            return False, False
        return value <= threshold, True
    else:
        if value >= threshold * (1.0 + hysteresis):
            return True, False
        if value < threshold * (1.0 - hysteresis):
            return False, False
        return value >= threshold, True
