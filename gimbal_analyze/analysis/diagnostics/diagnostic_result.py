"""
Результаты диагностики.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any
from datetime import datetime
from enum import Enum


class SeverityLevel(Enum):
    """Уровень серьёзности проблемы."""
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class DiagnosisType(Enum):
    """Тип диагноза."""
    THRESHOLD_VIOLATION = "THRESHOLD_VIOLATION"
    CROSS_LEVEL_CORRELATION = "CROSS_LEVEL_CORRELATION"
    TEMPORAL_PATTERN = "TEMPORAL_PATTERN"
    SYSTEMIC_ISSUE = "SYSTEMIC_ISSUE"
    DATA_QUALITY = "DATA_QUALITY"


@dataclass
class Diagnosis:
    """Диагностическое заключение."""
    type: DiagnosisType
    level: int  # Уровень анализа (0 для общих)
    metric: str
    value: float
    threshold: float
    severity: SeverityLevel
    root_causes: List[str]
    description: str = ""
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """Преобразование в словарь."""
        return {
            "type": self.type.value,
            "level": self.level,
            "metric": self.metric,
            "value": self.value,
            "threshold": self.threshold,
            "severity": self.severity.value,
            "root_causes": self.root_causes,
            "description": self.description,
            "timestamp": self.timestamp.isoformat()
        }


@dataclass
class Recommendation:
    """Рекомендация по улучшению."""
    title: str
    description: str
    actions: List[str]
    priority: SeverityLevel
    estimated_impact: float  # 0.0-1.0
    implementation_effort: str  # "LOW", "MEDIUM", "HIGH"
    related_diagnoses: List[int] = field(default_factory=list)  # Индексы связанных диагнозов
    
    def to_dict(self) -> Dict[str, Any]:
        """Преобразование в словарь."""
        return {
            "title": self.title,
            "description": self.description,
            "actions": self.actions,
            "priority": self.priority.value,
            "estimated_impact": self.estimated_impact,
            "implementation_effort": self.implementation_effort,
            "related_diagnoses": self.related_diagnoses
        }


@dataclass
class DiagnosticResult:
    """Результат диагностики."""
    diagnoses: List[Diagnosis] = field(default_factory=list)
    recommendations: List[Recommendation] = field(default_factory=list)
    overall_status: bool = False
    timestamp: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def add_diagnosis(self, diagnosis: Diagnosis) -> None:
        """Добавление диагноза."""
        self.diagnoses.append(diagnosis)
    
    def add_recommendation(self, recommendation: Recommendation) -> None:
        """Добавление рекомендации."""
        self.recommendations.append(recommendation)
    
    def calculate_overall_status(self) -> bool:
        """Расчёт общего статуса."""
        # Если есть критические проблемы, статус отрицательный
        critical_issues = any(
            d.severity in [SeverityLevel.HIGH, SeverityLevel.CRITICAL] 
            for d in self.diagnoses
        )
        self.overall_status = not critical_issues
        return self.overall_status
    
    def to_dict(self) -> Dict[str, Any]:
        """Преобразование в словарь."""
        return {
            "overall_status": self.overall_status,
            "timestamp": self.timestamp.isoformat(),
            "diagnoses": [d.to_dict() for d in self.diagnoses],
            "recommendations": [r.to_dict() for r in self.recommendations],
            "metadata": self.metadata
        }
    
    def get_summary(self) -> str:
        """Получение текстовой сводки."""
        if not self.diagnoses:
            return "✅ Диагностика не выявила проблем"
        
        critical_count = sum(1 for d in self.diagnoses if d.severity == SeverityLevel.CRITICAL)
        high_count = sum(1 for d in self.diagnoses if d.severity == SeverityLevel.HIGH)
        medium_count = sum(1 for d in self.diagnoses if d.severity == SeverityLevel.MEDIUM)
        low_count = sum(1 for d in self.diagnoses if d.severity == SeverityLevel.LOW)
        
        summary = [
            f"📊 Сводка диагностики:",
            f"  Всего проблем: {len(self.diagnoses)}",
            f"  Критических: {critical_count}",
            f"  Высоких: {high_count}",
            f"  Средних: {medium_count}",
            f"  Низких: {low_count}",
            f"  Общий статус: {'✅ ПРОЙДЕНО' if self.overall_status else '❌ НЕ ПРОЙДЕНО'}"
        ]
        
        return "\n".join(summary)