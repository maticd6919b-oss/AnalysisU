"""
Двигатель анализа первопричин (Root Cause Analysis).
Согласно методике KLIN v1.3, часть 4 плана рефакторинга.
"""

import numpy as np
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
import logging

from gimbal_analyze.analysis.base_analyzer import LevelResult
from .diagnostic_result import Diagnosis, DiagnosisType, SeverityLevel

logger = logging.getLogger(__name__)


@dataclass
class RCAFinding:
    """Находка анализа первопричин."""
    type: str
    level: int
    metric: str
    value: float
    threshold: float
    severity: str
    root_causes: List[str]
    description: str = ""
    correlation_score: float = 0.0


class RCAEngine:
    """Двигатель анализа первопричин (Root Cause Analysis)."""
    
    def __init__(self):
        """Инициализация двигателя RCA."""
        self.correlation_matrix = self._build_correlation_matrix()
    
    def _build_correlation_matrix(self) -> Dict[str, Dict[str, float]]:
        """Построение матрицы корреляций между метриками."""
        # Эмпирические корреляции между метриками разных уровней
        return {
            "level2.pwm_saturation_ratio": {
                "level4.los_error_rms": 0.7,
                "level4.los_error_std": 0.6,
                "level3.gimbal_settling_time_ms": 0.5
            },
            "level3.gimbal_settling_time_ms": {
                "level4.los_error_rms": 0.8,
                "level4.target_loss_ratio": 0.6
            },
            "level1.epsilon_raw_rms": {
                "level4.los_error_rms": 0.9,
                "level4.los_error_std": 0.8
            },
            "level4.los_error_std": {
                "level6.miss_distance": 0.9,
                "level6.intercept_probability": -0.8  # отрицательная корреляция
            }
        }
    
    def analyze(self, analysis_results: Dict[str, LevelResult]) -> List[RCAFinding]:
        """
        Анализ первопричин проблем.
        
        Args:
            analysis_results: Словарь с результатами анализа уровней
            
        Returns:
            List[RCAFinding]: Находки анализа первопричин
        """
        findings = []
        
        # 1. Анализ отдельных нарушений порогов
        findings.extend(self._analyze_threshold_violations(analysis_results))
        
        # 2. Анализ корреляций между уровнями
        findings.extend(self._analyze_cross_level_correlations(analysis_results))
        
        # 3. Анализ временных паттернов
        findings.extend(self._analyze_temporal_patterns(analysis_results))
        
        # 4. Приоритизация находок
        prioritized_findings = self._prioritize_findings(findings)
        
        return prioritized_findings
    
    def _analyze_threshold_violations(self, results: Dict[str, LevelResult]) -> List[RCAFinding]:
        """Анализ нарушений порогов."""
        findings = []
        
        for level_name, result in results.items():
            for metric in result.metrics:
                if not metric.passed:
                    # Определяем уровень серьёзности
                    violation_ratio = metric.value / metric.threshold if metric.threshold > 0 else 0
                    
                    if violation_ratio > 2.0:
                        severity = "CRITICAL"
                    elif violation_ratio > 1.5:
                        severity = "HIGH"
                    elif violation_ratio > 1.2:
                        severity = "MEDIUM"
                    else:
                        severity = "LOW"
                    
                    # Предлагаем возможные первопричины
                    root_causes = self._suggest_root_causes(
                        level_name, metric.name, metric.value, metric.threshold
                    )
                    
                    finding = RCAFinding(
                        type="THRESHOLD_VIOLATION",
                        level=result.level,
                        metric=metric.name,
                        value=metric.value,
                        threshold=metric.threshold,
                        severity=severity,
                        root_causes=root_causes,
                        description=f"Нарушение порога: {metric.name} = {metric.value:.4f} > {metric.threshold:.4f} {metric.unit}"
                    )
                    findings.append(finding)
        
        return findings
    
    def _suggest_root_causes(self, level_name: str, metric_name: str, 
                            value: float, threshold: float) -> List[str]:
        """Предложение возможных первопричин."""
        causes = []
        
        # Общие первопричины
        if "error" in metric_name.lower() or "rms" in metric_name.lower():
            causes.extend([
                "Высокий уровень шума датчиков",
                "Недостаточная фильтрация сигналов",
                "Механические вибрации"
            ])
        
        if "saturation" in metric_name.lower():
            causes.extend([
                "Недостаточный запас по управлению",
                "Слишком агрессивный контроллер",
                "Ограничения аппаратной части"
            ])
        
        if "settling" in metric_name.lower() or "time" in metric_name.lower():
            causes.extend([
                "Низкое усиление контроллера",
                "Механический люфт",
                "Задержки обработки сигналов"
            ])
        
        if "jitter" in metric_name.lower():
            causes.extend([
                "Шум в цепи управления",
                "Нестабильность источника питания",
                "Проблемы с оцифровкой сигналов"
            ])
        
        # Специфичные для уровней
        if level_name == "level1":
            causes.extend([
                "Плохая настройка фильтра Калмана",
                "Неверные параметры PID-контроллера",
                "Низкое качество измерений IMU"
            ])
        
        elif level_name == "level2":
            causes.extend([
                "Ограничения драйверов двигателей",
                "Проблемы с ШИМ-модуляцией",
                "Перегрузка силовой части"
            ])
        
        elif level_name == "level4":
            causes.extend([
                "Проблемы с алгоритмом трекинга",
                "Низкое качество видео",
                "Окклюзия цели"
            ])
        
        # Удаляем дубликаты
        return list(dict.fromkeys(causes))
    
    def _analyze_cross_level_correlations(self, results: Dict[str, LevelResult]) -> List[RCAFinding]:
        """Анализ корреляций между метриками разных уровней."""
        findings = []
        
        # Проверяем известные корреляции из матрицы
        for source_metric, correlations in self.correlation_matrix.items():
            source_level, source_name = source_metric.split('.')
            
            if source_level not in results:
                continue
            
            source_value = self._get_metric_value(results[source_level], source_name)
            if source_value is None:
                continue
            
            for target_metric, expected_correlation in correlations.items():
                target_level, target_name = target_metric.split('.')
                
                if target_level not in results:
                    continue
                
                target_value = self._get_metric_value(results[target_level], target_name)
                if target_value is None:
                    continue
                
                # Проверяем, оба ли значения проблемные
                source_problem = self._is_problematic(results[source_level], source_name, source_value)
                target_problem = self._is_problematic(results[target_level], target_name, target_value)
                
                if source_problem and target_problem:
                    # Вычисляем фактическую корреляцию (упрощённо)
                    actual_correlation = min(1.0, abs(source_value / target_value) if target_value != 0 else 0)
                    
                    if actual_correlation > 0.5:  # значимая корреляция
                        finding = RCAFinding(
                            type="CROSS_LEVEL_CORRELATION",
                            level=0,  # общий уровень
                            metric=f"{source_metric}_vs_{target_metric}",
                            value=actual_correlation,
                            threshold=0.5,
                            severity="HIGH" if actual_correlation > 0.7 else "MEDIUM",
                            root_causes=[f"Корреляция между {source_metric} и {target_metric}"],
                            description=f"Выявлена корреляция ({actual_correlation:.2f}) между {source_metric} и {target_metric}",
                            correlation_score=actual_correlation
                        )
                        findings.append(finding)
        
        # Пример: корреляция между насыщением PWM (L2) и ошибкой LOS (L4)
        if 'level2' in results and 'level4' in results:
            pwm_saturation = self._get_metric_value(results['level2'], 'pwm_saturation_ratio')
            los_error = self._get_metric_value(results['level4'], 'los_error_rms')
            
            if pwm_saturation is not None and los_error is not None:
                if pwm_saturation > 0.03 and los_error > 1.0:
                    finding = RCAFinding(
                        type="CROSS_LEVEL_CORRELATION",
                        level=0,
                        metric="pwm_saturation_vs_los_error",
                        value=pwm_saturation / los_error if los_error > 0 else 0,
                        threshold=0.03,
                        severity="HIGH",
                        root_causes=["Недостаточный запас по управлению", "Агрессивный контроллер"],
                        description=f"Высокое насыщение PWM ({pwm_saturation:.2%}) коррелирует с высокой ошибкой LOS ({los_error:.2f}°)",
                        correlation_score=0.8
                    )
                    findings.append(finding)
        
        return findings
    
    def _get_metric_value(self, level_result: LevelResult, metric_name: str) -> Optional[float]:
        """Получение значения метрики из результата уровня."""
        for metric in level_result.metrics:
            normalized_name = metric.name.lower().replace(' ', '_')
            target_name = metric_name.lower().replace(' ', '_')
            
            if normalized_name == target_name or target_name in normalized_name:
                return metric.value
        
        return None
    
    def _is_problematic(self, level_result: LevelResult, metric_name: str, value: float) -> bool:
        """Проверка, является ли значение метрики проблемным."""
        for metric in level_result.metrics:
            normalized_name = metric.name.lower().replace(' ', '_')
            target_name = metric_name.lower().replace(' ', '_')
            
            if normalized_name == target_name or target_name in normalized_name:
                return not metric.passed
        
        # Если метрика не найдена, проверяем по абсолютному значению
        if "error" in metric_name.lower():
            return value > 1.0
        elif "saturation" in metric_name.lower():
            return value > 0.05
        elif "jitter" in metric_name.lower():
            return value > 10.0
        
        return False
    
    def _analyze_temporal_patterns(self, results: Dict[str, LevelResult]) -> List[RCAFinding]:
        """Анализ временных паттернов."""
        findings = []
        
        # В реальной системе здесь был бы анализ временных рядов
        # Для демонстрации возвращаем пустой список
        return findings
    
    def _prioritize_findings(self, findings: List[RCAFinding]) -> List[RCAFinding]:
        """Приоритизация находок."""
        if not findings:
            return []
        
        # Присваиваем вес каждому типу находки
        type_weights = {
            "THRESHOLD_VIOLATION": 1.0,
            "CROSS_LEVEL_CORRELATION": 1.5,
            "TEMPORAL_PATTERN": 1.2
        }
        
        # Присваиваем вес уровню серьёзности
        severity_weights = {
            "CRITICAL": 4.0,
            "HIGH": 3.0,
            "MEDIUM": 2.0,
            "LOW": 1.0
        }
        
        # Вычисляем приоритет для каждой находки
        for finding in findings:
            type_weight = type_weights.get(finding.type, 1.0)
            severity_weight = severity_weights.get(finding.severity, 1.0)
            
            # Базовый приоритет
            base_priority = type_weight * severity_weight
            
            # Учитываем уровень (более высокие уровни важнее)
            level_weight = 1.0 + (finding.level * 0.1)
            
            # Учитываем величину нарушения
            violation_ratio = finding.value / finding.threshold if finding.threshold > 0 else 1.0
            violation_weight = min(2.0, violation_ratio)
            
            # Итоговый приоритет (не используется напрямую, но можно добавить поле)
            finding.priority_score = base_priority * level_weight * violation_weight
        
        # Сортируем по приоритету (сначала самые важные)
        return sorted(
            findings,
            key=lambda f: (
                severity_weights.get(f.severity, 0),
                f.level,
                f.value / f.threshold if f.threshold > 0 else 0
            ),
            reverse=True
        )
    
    def convert_to_diagnoses(self, findings: List[RCAFinding]) -> List[Diagnosis]:
        """Преобразование находок RCA в диагнозы."""
        diagnoses = []
        
        severity_map = {
            "CRITICAL": SeverityLevel.CRITICAL,
            "HIGH": SeverityLevel.HIGH,
            "MEDIUM": SeverityLevel.MEDIUM,
            "LOW": SeverityLevel.LOW
        }
        
        type_map = {
            "THRESHOLD_VIOLATION": DiagnosisType.THRESHOLD_VIOLATION,
            "CROSS_LEVEL_CORRELATION": DiagnosisType.CROSS_LEVEL_CORRELATION,
            "TEMPORAL_PATTERN": DiagnosisType.TEMPORAL_PATTERN
        }
        
        for finding in findings:
            diagnosis = Diagnosis(
                type=type_map.get(finding.type, DiagnosisType.SYSTEMIC_ISSUE),
                level=finding.level,
                metric=finding.metric,
                value=finding.value,
                threshold=finding.threshold,
                severity=severity_map.get(finding.severity, SeverityLevel.MEDIUM),
                root_causes=finding.root_causes,
                description=finding.description
            )
            diagnoses.append(diagnosis)
        
        return diagnoses
