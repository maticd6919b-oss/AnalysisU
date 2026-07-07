"""
Генератор автоматических рекомендаций.
Согласно методике KLIN v1.3, часть 4 плана рефакторинга.
"""

from typing import Dict, List, Any
from dataclasses import dataclass
import logging

from .diagnostic_result import Recommendation as Rec, SeverityLevel
from .rca_engine import RCAFinding

logger = logging.getLogger(__name__)


@dataclass
class RecommendationTemplate:
    """Шаблон рекомендации."""
    title: str
    description_template: str
    actions: List[str]
    impact: float  # 0.0-1.0
    effort: str  # "LOW", "MEDIUM", "HIGH"


class RecommendationGenerator:
    """Генератор автоматических рекомендаций."""
    
    def __init__(self):
        """Инициализация генератора рекомендаций."""
        self.templates = self._load_templates()
    
    def _load_templates(self) -> Dict[str, RecommendationTemplate]:
        """Загрузка шаблонов рекомендаций."""
        return {
            "los_error_std": RecommendationTemplate(
                title="Улучшение стабильности ошибки LOS",
                description_template="Стандартное отклонение ошибки LOS ({value:.2f}°) превышает порог ({threshold:.2f}°)",
                actions=[
                    "Проверить вибрационную изоляцию подвеса",
                    "Настроить параметры фильтра Калмана",
                    "Улучшить алгоритм трекинга"
                ],
                impact=0.8,
                effort="MEDIUM"
            ),
            "pwm_saturation_ratio": RecommendationTemplate(
                title="Снижение насыщения PWM",
                description_template="Насыщение PWM ({value:.1%}) превышает порог ({threshold:.1%})",
                actions=[
                    "Уменьшить усиление контроллера",
                    "Увеличить пределы PWM",
                    "Добавить anti-windup защиту"
                ],
                impact=0.6,
                effort="LOW"
            ),
            "gimbal_settling_time_ms": RecommendationTemplate(
                title="Ускорение реакции подвеса",
                description_template="Время установления подвеса ({value:.0f}мс) превышает порог ({threshold:.0f}мс)",
                actions=[
                    "Увеличить коэффициент Kp PID контроллера",
                    "Уменьшить механический люфт",
                    "Оптимизировать задержки обработки"
                ],
                impact=0.7,
                effort="MEDIUM"
            ),
            "los_error_rms": RecommendationTemplate(
                title="Снижение ошибки LOS",
                description_template="RMS ошибки LOS ({value:.2f}°) превышает порог ({threshold:.2f}°)",
                actions=[
                    "Улучшить алгоритм стабилизации",
                    "Настроить параметры трекера",
                    "Проверить калибровку камеры"
                ],
                impact=0.9,
                effort="HIGH"
            ),
            "target_loss_ratio": RecommendationTemplate(
                title="Уменьшение потерь цели",
                description_template="Доля потерь цели ({value:.1%}) превышает порог ({threshold:.1%})",
                actions=[
                    "Улучшить алгоритм повторного захвата цели",
                    "Оптимизировать параметры трекинга",
                    "Проверить условия освещения"
                ],
                impact=0.7,
                effort="MEDIUM"
            ),
            "miss_distance": RecommendationTemplate(
                title="Улучшение точности поражения",
                description_template="Прогнозируемый промах ({value:.2f}°) превышает порог ({threshold:.2f}°)",
                actions=[
                    "Улучшить стабильность трекинга",
                    "Скорректировать баллистические параметры",
                    "Оптимизировать момент открытия огня"
                ],
                impact=1.0,
                effort="HIGH"
            )
        }
    
    def generate(self, rca_findings: List[RCAFinding]) -> List[Rec]:
        """
        Генерация рекомендаций на основе анализа RCA.
        
        Args:
            rca_findings: Находки анализа первопричин
            
        Returns:
            List[Rec]: Список рекомендаций
        """
        recommendations = []
        
        # 1. Рекомендации на основе нарушений порогов
        threshold_findings = [f for f in rca_findings if f.type == "THRESHOLD_VIOLATION"]
        recommendations.extend(self._generate_threshold_recommendations(threshold_findings))
        
        # 2. Рекомендации на основе корреляций
        correlation_findings = [f for f in rca_findings if f.type == "CROSS_LEVEL_CORRELATION"]
        recommendations.extend(self._generate_correlation_recommendations(correlation_findings))
        
        # 3. Сортировка по приоритету и влиянию
        sorted_recommendations = self._sort_recommendations(recommendations)
        
        return sorted_recommendations
    
    def _generate_threshold_recommendations(self, findings: List[RCAFinding]) -> List[Rec]:
        """Генерация рекомендаций для нарушений порогов."""
        recommendations = []
        
        for finding in findings:
            template = self._get_template_for_metric(finding.metric)
            
            # Форматируем описание
            try:
                description = template.description_template.format(
                    metric=finding.metric,
                    value=finding.value,
                    threshold=finding.threshold
                )
            except KeyError as e:
                # Если в шаблоне отсутствует какой-то ключ, используем упрощённое описание
                logger.warning(f"Ошибка форматирования шаблона: {e}, шаблон: {template.description_template}")
                description = f"Метрика {finding.metric} ({finding.value}) превышает порог ({finding.threshold})"
            
            # Определяем приоритет
            severity_map = {
                "CRITICAL": SeverityLevel.CRITICAL,
                "HIGH": SeverityLevel.HIGH,
                "MEDIUM": SeverityLevel.MEDIUM,
                "LOW": SeverityLevel.LOW
            }
            
            priority = severity_map.get(finding.severity, SeverityLevel.MEDIUM)
            
            recommendation = Rec(
                title=template.title,
                description=description,
                actions=template.actions,
                priority=priority,
                estimated_impact=template.impact,
                implementation_effort=template.effort
            )
            recommendations.append(recommendation)
        
        return recommendations
    
    def _get_template_for_metric(self, metric: str) -> RecommendationTemplate:
        """Получение шаблона рекомендации для метрики."""
        # Нормализуем имя метрики
        normalized_metric = metric.lower().replace(' ', '_')
        
        # Пытаемся найти точное совпадение
        if normalized_metric in self.templates:
            return self.templates[normalized_metric]
        
        # Ищем частичное совпадение
        for key, template in self.templates.items():
            if key in normalized_metric or normalized_metric in key:
                return template
        
        # Шаблон по умолчанию
        return RecommendationTemplate(
            title=f"Улучшение метрики {metric}",
            description_template="Метрика {metric} ({value}) превышает порог ({threshold})",
            actions=[
                "Проверить настройки системы",
                "Проанализировать данные измерений",
                "Консультироваться с экспертом"
            ],
            impact=0.5,
            effort="UNKNOWN"
        )
    
    def _generate_correlation_recommendations(self, findings: List[RCAFinding]) -> List[Rec]:
        """Генерация рекомендаций для корреляционных находок."""
        recommendations = []
        
        for finding in findings:
            # Специальные рекомендации для известных корреляций
            if "pwm_saturation_vs_los_error" in finding.metric:
                recommendation = Rec(
                    title="Оптимизация управления для снижения ошибки LOS",
                    description=f"Выявлена корреляция между насыщением PWM и ошибкой LOS (коэффициент: {finding.correlation_score:.2f})",
                    actions=[
                        "Уменьшить усиление контроллера по каналу рысканья",
                        "Внедрить адаптивное ограничение PWM",
                        "Оптимизировать переходные процессы"
                    ],
                    priority=SeverityLevel.HIGH,
                    estimated_impact=0.8,
                    implementation_effort="MEDIUM"
                )
                recommendations.append(recommendation)
            
            elif "gimbal_settling_vs_los_error" in finding.metric:
                recommendation = Rec(
                    title="Ускорение реакции подвеса для улучшения трекинга",
                    description=f"Медленная реакция подвеса влияет на ошибку LOS (коэффициент: {finding.correlation_score:.2f})",
                    actions=[
                        "Увеличить коэффициент Kp PID контроллера подвеса",
                        "Оптимизировать механическую конструкцию",
                        "Уменьшить задержки в контуре управления"
                    ],
                    priority=SeverityLevel.MEDIUM,
                    estimated_impact=0.7,
                    implementation_effort="HIGH"
                )
                recommendations.append(recommendation)
        
        return recommendations
    
    def _sort_recommendations(self, recommendations: List[Rec]) -> List[Rec]:
        """Сортировка рекомендаций по приоритету и влиянию."""
        if not recommendations:
            return []
        
        # Присваиваем числовые значения приоритетам
        priority_values = {
            SeverityLevel.CRITICAL: 4,
            SeverityLevel.HIGH: 3,
            SeverityLevel.MEDIUM: 2,
            SeverityLevel.LOW: 1
        }
        
        # Сортируем по приоритету (убывание), затем по влиянию (убывание)
        return sorted(
            recommendations,
            key=lambda r: (
                priority_values.get(r.priority, 0),
                r.estimated_impact
            ),
            reverse=True
        )
    
    def generate_from_diagnoses(self, diagnoses: List[Any]) -> List[Rec]:
        """
        Генерация рекомендаций на основе диагнозов.
        Альтернативный метод для совместимости.
        
        Args:
            diagnoses: Список диагнозов
            
        Returns:
            List[Rec]: Список рекомендаций
        """
        # Преобразуем диагнозы в находки RCA
        rca_findings = []
        
        for diagnosis in diagnoses:
            finding = RCAFinding(
                type=diagnosis.type.value if hasattr(diagnosis.type, 'value') else diagnosis.type,
                level=diagnosis.level,
                metric=diagnosis.metric,
                value=diagnosis.value,
                threshold=diagnosis.threshold,
                severity=diagnosis.severity.value if hasattr(diagnosis.severity, 'value') else diagnosis.severity,
                root_causes=diagnosis.root_causes,
                description=diagnosis.description
            )
            rca_findings.append(finding)
        
        return self.generate(rca_findings)