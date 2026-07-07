"""
Интегратор диагностической системы.
Координирует работу RCA Engine, Recommendation Generator и интеграцию с AnalysisIntegrator.
"""
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime

from gimbal_analyze.analysis.base_analyzer import AnalysisResult, LevelResult
from .rca_engine import RCAEngine
from .recommendations import RecommendationGenerator
from .diagnostic_result import DiagnosticResult, Diagnosis, Recommendation, SeverityLevel, DiagnosisType

logger = logging.getLogger(__name__)


class DiagnosticIntegrator:
    """Интегратор диагностической системы."""
    
    def __init__(self, paradigm: str = "attack"):
        """
        Инициализация интегратора диагностики.
        
        Args:
            paradigm: Парадигма анализа ("tracking" или "attack")
        """
        self.paradigm = paradigm
        self.rca_engine = RCAEngine()
        self.recommendation_generator = RecommendationGenerator()
        
    def run_diagnostics(self, analysis_result: AnalysisResult) -> DiagnosticResult:
        """
        Запуск полной диагностики на основе результатов анализа.
        Поддерживает ReducedAnalyze: учитывает пропущенные уровни и частичный анализ.
        
        Args:
            analysis_result: Результат комплексного анализа
            
        Returns:
            DiagnosticResult: Результат диагностики
        """
        logger.info(f"Запуск диагностики (парадигма: {self.paradigm})")
        
        # Проверяем, используется ли reduced режим
        is_reduced_mode = analysis_result.metadata.get('reduced_analyze', False)
        skipped_levels = analysis_result.metadata.get('skipped_levels', [])
        
        if is_reduced_mode and skipped_levels:
            logger.info(f"Диагностика в reduced режиме. Пропущено уровней: {len(skipped_levels)}")
        
        # 1. Преобразуем результаты анализа в формат для RCA
        analysis_results_dict = self._convert_to_rca_format(analysis_result)
        
        # 2. Запускаем анализ первопричин с учётом reduced режима
        rca_findings = self.rca_engine.analyze(analysis_results_dict)
        
        # 3. Преобразуем находки RCA в диагнозы
        diagnoses = self.rca_engine.convert_to_diagnoses(rca_findings)
        
        # 4. Добавляем специальные диагнозы для пропущенных уровней (если есть)
        if is_reduced_mode and skipped_levels:
            missing_data_diagnoses = self._create_missing_data_diagnoses(skipped_levels)
            diagnoses.extend(missing_data_diagnoses)
        
        # 5. Генерируем рекомендации с учётом reduced режима
        recommendations = self.recommendation_generator.generate(rca_findings)
        
        # 6. Добавляем рекомендации по сбору данных (если есть пропущенные уровни)
        if is_reduced_mode and skipped_levels:
            data_collection_recommendations = self._create_data_collection_recommendations(skipped_levels)
            recommendations.extend(data_collection_recommendations)
        
        # 7. Создаём результат диагностики
        diagnostic_result = DiagnosticResult(
            diagnoses=diagnoses,
            recommendations=recommendations
        )
        
        # 8. Добавляем метаданные о reduced режиме
        if is_reduced_mode:
            diagnostic_result.metadata['reduced_mode'] = True
            diagnostic_result.metadata['skipped_levels'] = skipped_levels
            diagnostic_result.metadata['available_levels'] = [level.level for level in analysis_result.levels]
        
        # 9. Рассчитываем общий статус с учётом reduced режима
        diagnostic_result.calculate_overall_status()
        
        logger.info(f"Диагностика завершена. Найдено проблем: {len(diagnoses)}")
        
        return diagnostic_result
    
    def _convert_to_rca_format(self, analysis_result: AnalysisResult) -> Dict[str, LevelResult]:
        """
        Преобразование AnalysisResult в формат для RCA Engine.
        
        Args:
            analysis_result: Результат комплексного анализа
            
        Returns:
            Dict[str, LevelResult]: Словарь результатов по уровням
        """
        results_dict = {}
        
        for level_result in analysis_result.levels:
            level_key = f"level{level_result.level}"
            results_dict[level_key] = level_result
            
        return results_dict
    
    def _create_missing_data_diagnoses(self, skipped_levels: List[Dict[str, Any]]) -> List[Diagnosis]:
        """
        Создание диагнозов для пропущенных уровней из-за недостатка данных.
        
        Args:
            skipped_levels: Список пропущенных уровней
            
        Returns:
            List[Diagnosis]: Список диагнозов
        """
        from .diagnostic_result import Diagnosis, SeverityLevel, DiagnosisType
        
        diagnoses = []
        
        for skipped in skipped_levels:
            level = skipped.get('level', 0)
            name = skipped.get('name', f'Уровень {level}')
            reason = skipped.get('reason', 'Неизвестная причина')
            missing_fields = skipped.get('missing_fields', [])
            
            # Создаём диагноз для пропущенного уровня
            diagnosis = Diagnosis(
                type=DiagnosisType.DATA_QUALITY,
                level=level,
                metric=f"Отсутствие данных для уровня {level}",
                value=0.0,
                threshold=1.0,  # Требуется хотя бы одно поле
                severity=SeverityLevel.MEDIUM,
                root_causes=[f"Отсутствуют поля: {', '.join(missing_fields[:3])}" if missing_fields else reason],
                description=f"Уровень {level} ({name}) пропущен из-за недостатка данных: {reason}"
            )
            
            diagnoses.append(diagnosis)
        
        return diagnoses
    
    def _create_data_collection_recommendations(self, skipped_levels: List[Dict[str, Any]]) -> List[Recommendation]:
        """
        Создание рекомендаций по сбору данных для пропущенных уровней.
        
        Args:
            skipped_levels: Список пропущенных уровней
            
        Returns:
            List[Recommendation]: Список рекомендаций
        """
        from .diagnostic_result import Recommendation, SeverityLevel
        
        recommendations = []
        
        for skipped in skipped_levels:
            level = skipped.get('level', 0)
            name = skipped.get('name', f'Уровень {level}')
            missing_fields = skipped.get('missing_fields', [])
            
            if missing_fields:
                # Создаём рекомендацию по сбору данных
                fields_str = ", ".join(missing_fields[:3])
                if len(missing_fields) > 3:
                    fields_str += f" ... (+{len(missing_fields) - 3})"
                
                recommendation = Recommendation(
                    title=f"Сбор данных для уровня {level} ({name})",
                    description=f"Для полного анализа уровня {level} необходимо обеспечить сбор следующих полей: {fields_str}",
                    priority=SeverityLevel.MEDIUM,
                    estimated_impact=0.7,  # Высокое влияние на качество анализа
                    implementation_effort="Средняя",
                    actions=[
                        f"Настроить сбор данных для полей уровня {level}",
                        f"Проверить конфигурацию источников данных",
                        f"Валидировать формат данных для {name}"
                    ],
                    related_diagnoses=[]
                )
                
                recommendations.append(recommendation)
        
        return recommendations
    
    def generate_diagnostic_report(self, diagnostic_result: DiagnosticResult) -> str:
        """
        Генерация детального диагностического отчёта.
        
        Args:
            diagnostic_result: Результат диагностики
            
        Returns:
            str: Текстовый отчёт
        """
        report_lines = []
        
        report_lines.append("=" * 80)
        report_lines.append("ДИАГНОСТИЧЕСКИЙ ОТЧЁТ")
        report_lines.append(f"Парадигма: {self.paradigm}")
        report_lines.append(f"Время диагностики: {diagnostic_result.timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
        
        # Проверяем, используется ли reduced режим
        is_reduced_mode = diagnostic_result.metadata.get('reduced_mode', False)
        if is_reduced_mode:
            report_lines.append(f"Режим анализа: 🔄 ReducedAnalyze (диагностика на основе частичных данных)")
            skipped_levels = diagnostic_result.metadata.get('skipped_levels', [])
            available_levels = diagnostic_result.metadata.get('available_levels', [])
            report_lines.append(f"Доступно уровней: {len(available_levels)} из 6, Пропущено: {len(skipped_levels)}")
        
        report_lines.append(f"Общий статус: {'✅ ПРОЙДЕНО' if diagnostic_result.overall_status else '❌ НЕ ПРОЙДЕНО'}")
        report_lines.append("=" * 80)
        
        # Вспомогательные функции для получения атрибутов
        def get_level(d):
            if hasattr(d, 'level'):
                return d.level
            elif isinstance(d, dict):
                return d.get('level', 0)
            else:
                return 0
        
        def get_severity(d):
            if hasattr(d, 'severity'):
                return d.severity
            elif isinstance(d, dict):
                return d.get('severity', SeverityLevel.LOW)
            else:
                return SeverityLevel.LOW
        
        # Сводка
        report_lines.append("\n📊 СВОДКА ДИАГНОСТИКИ:")
        report_lines.append("-" * 40)
        
        critical_count = sum(1 for d in diagnostic_result.diagnoses if get_severity(d) == SeverityLevel.CRITICAL)
        high_count = sum(1 for d in diagnostic_result.diagnoses if get_severity(d) == SeverityLevel.HIGH)
        medium_count = sum(1 for d in diagnostic_result.diagnoses if get_severity(d) == SeverityLevel.MEDIUM)
        low_count = sum(1 for d in diagnostic_result.diagnoses if get_severity(d) == SeverityLevel.LOW)
        
        report_lines.append(f"Всего проблем: {len(diagnostic_result.diagnoses)}")
        report_lines.append(f"  • Критические: {critical_count}")
        report_lines.append(f"  • Высокие: {high_count}")
        report_lines.append(f"  • Средние: {medium_count}")
        report_lines.append(f"  • Низкие: {low_count}")
        report_lines.append(f"Рекомендаций: {len(diagnostic_result.recommendations)}")
        
        # Критические проблемы
        if critical_count > 0 or high_count > 0:
            report_lines.append("\n🚨 КРИТИЧЕСКИЕ ПРОБЛЕМЫ:")
            report_lines.append("-" * 40)
            
            critical_issues = [d for d in diagnostic_result.diagnoses
                              if get_severity(d) in [SeverityLevel.CRITICAL, SeverityLevel.HIGH]]
            
            for i, diagnosis in enumerate(critical_issues[:5], 1):
                # Обработка как объекта Diagnosis или словаря
                if hasattr(diagnosis, 'metric'):
                    metric = diagnosis.metric
                    level = diagnosis.level
                    value = diagnosis.value
                    threshold = diagnosis.threshold
                    root_causes = diagnosis.root_causes
                elif isinstance(diagnosis, dict):
                    metric = diagnosis.get('metric', 'Неизвестная метрика')
                    level = diagnosis.get('level', 0)
                    value = diagnosis.get('value', 0.0)
                    threshold = diagnosis.get('threshold', 0.0)
                    root_causes = diagnosis.get('root_causes', [])
                else:
                    metric = str(diagnosis)
                    level = 0
                    value = 0.0
                    threshold = 0.0
                    root_causes = []
                
                report_lines.append(f"{i}. {metric}")
                report_lines.append(f"   Уровень: {level}, Значение: {value:.4f}, Порог: {threshold:.4f}")
                if root_causes:
                    report_lines.append(f"   Причины: {', '.join(root_causes[:2])}")
                if i < len(critical_issues):
                    report_lines.append("")
        
        # Информация о пропущенных уровнях (если reduced режим)
        is_reduced_mode = diagnostic_result.metadata.get('reduced_mode', False)
        skipped_levels = diagnostic_result.metadata.get('skipped_levels', [])
        
        if is_reduced_mode and skipped_levels:
            report_lines.append("\n🔄 ПРОПУЩЕННЫЕ УРОВНИ (REDUCED РЕЖИМ):")
            report_lines.append("-" * 40)
            
            for skipped in skipped_levels:
                level = skipped.get('level', 0)
                name = skipped.get('name', f'Уровень {level}')
                reason = skipped.get('reason', 'Неизвестная причина')
                missing_fields = skipped.get('missing_fields', [])
                
                report_lines.append(f"• Уровень {level} ({name}): {reason}")
                if missing_fields:
                    fields_str = ", ".join(missing_fields[:3])
                    if len(missing_fields) > 3:
                        fields_str += f" ... (+{len(missing_fields) - 3})"
                    report_lines.append(f"  Отсутствуют поля: {fields_str}")
        
        # Детали по уровням
        report_lines.append("\n📈 ДЕТАЛИ ПО УРОВНЯМ:")
        report_lines.append("-" * 40)
        
        # Вспомогательные функции для получения атрибутов
        def get_level(d):
            if hasattr(d, 'level'):
                return d.level
            elif isinstance(d, dict):
                return d.get('level', 0)
            else:
                return 0
        
        def get_severity(d):
            if hasattr(d, 'severity'):
                return d.severity
            elif isinstance(d, dict):
                return d.get('severity', SeverityLevel.LOW)
            else:
                return SeverityLevel.LOW
        
        # Группируем диагнозы по уровням
        level_groups = {}
        for diagnosis in diagnostic_result.diagnoses:
            level = get_level(diagnosis)
            if level not in level_groups:
                level_groups[level] = []
            level_groups[level].append(diagnosis)
        
        for level in sorted(level_groups.keys()):
            level_diagnoses = level_groups[level]
            critical_in_level = sum(1 for d in level_diagnoses
                                   if get_severity(d) in [SeverityLevel.CRITICAL, SeverityLevel.HIGH])
            
            report_lines.append(f"Уровень {level}: {len(level_diagnoses)} проблем ({critical_in_level} критических)")
        
        # Рекомендации
        if diagnostic_result.recommendations:
            report_lines.append("\n💡 РЕКОМЕНДАЦИИ:")
            report_lines.append("-" * 40)
            
            for i, recommendation in enumerate(diagnostic_result.recommendations[:10], 1):
                priority_icon = "🔴" if recommendation.priority == SeverityLevel.CRITICAL else \
                               "🟠" if recommendation.priority == SeverityLevel.HIGH else \
                               "🟡" if recommendation.priority == SeverityLevel.MEDIUM else "🟢"
                
                report_lines.append(f"{priority_icon} {i}. {recommendation.title}")
                report_lines.append(f"   {recommendation.description}")
                report_lines.append(f"   Влияние: {recommendation.estimated_impact:.0%}, Сложность: {recommendation.implementation_effort}")
                
                if recommendation.actions:
                    report_lines.append(f"   Действия:")
                    for action in recommendation.actions[:3]:
                        report_lines.append(f"     • {action}")
                
                if i < len(diagnostic_result.recommendations[:10]):
                    report_lines.append("")
        
        # Заключение
        report_lines.append("\n" + "=" * 80)
        report_lines.append("ЗАКЛЮЧЕНИЕ:")
        report_lines.append("-" * 40)
        
        if diagnostic_result.overall_status:
            report_lines.append("✅ Система в целом работоспособна.")
            if diagnostic_result.diagnoses:
                report_lines.append("⚠️  Имеются незначительные проблемы, требующие внимания.")
        else:
            report_lines.append("❌ Система имеет критические проблемы, требующие немедленного вмешательства.")
            report_lines.append("   Рекомендуется начать с выполнения рекомендаций с высоким приоритетом.")
        
        report_lines.append("\n" + "=" * 80)
        report_lines.append("КОНЕЦ ОТЧЁТА")
        report_lines.append("=" * 80)
        
        return "\n".join(report_lines)
    
    def get_diagnostic_summary(self, diagnostic_result: DiagnosticResult) -> Dict[str, Any]:
        """
        Получение сводки диагностики в формате словаря.
        
        Args:
            diagnostic_result: Результат диагностики
            
        Returns:
            Dict[str, Any]: Сводка диагностики
        """
        # Вспомогательные функции для получения атрибутов
        def get_level(d):
            if hasattr(d, 'level'):
                return d.level
            elif isinstance(d, dict):
                return d.get('level', 0)
            else:
                return 0
        
        def get_severity(d):
            if hasattr(d, 'severity'):
                return d.severity
            elif isinstance(d, dict):
                return d.get('severity', SeverityLevel.LOW)
            else:
                return SeverityLevel.LOW
        
        critical_count = sum(1 for d in diagnostic_result.diagnoses if get_severity(d) == SeverityLevel.CRITICAL)
        high_count = sum(1 for d in diagnostic_result.diagnoses if get_severity(d) == SeverityLevel.HIGH)
        medium_count = sum(1 for d in diagnostic_result.diagnoses if get_severity(d) == SeverityLevel.MEDIUM)
        low_count = sum(1 for d in diagnostic_result.diagnoses if get_severity(d) == SeverityLevel.LOW)
        
        # Группируем по уровням
        level_stats = {}
        for diagnosis in diagnostic_result.diagnoses:
            level = get_level(diagnosis)
            severity = get_severity(diagnosis)
            
            if level not in level_stats:
                level_stats[level] = {
                    "total": 0,
                    "critical": 0,
                    "high": 0,
                    "medium": 0,
                    "low": 0
                }
            
            level_stats[level]["total"] += 1
            if severity == SeverityLevel.CRITICAL:
                level_stats[level]["critical"] += 1
            elif severity == SeverityLevel.HIGH:
                level_stats[level]["high"] += 1
            elif severity == SeverityLevel.MEDIUM:
                level_stats[level]["medium"] += 1
            elif severity == SeverityLevel.LOW:
                level_stats[level]["low"] += 1
        
        # Топ рекомендаций
        top_recommendations = []
        for rec in diagnostic_result.recommendations[:5]:
            top_recommendations.append({
                "title": rec.title,
                "priority": rec.priority.value,
                "impact": rec.estimated_impact,
                "effort": rec.implementation_effort
            })
        
        return {
            "overall_status": diagnostic_result.overall_status,
            "total_problems": len(diagnostic_result.diagnoses),
            "critical_problems": critical_count,
            "high_problems": high_count,
            "medium_problems": medium_count,
            "low_problems": low_count,
            "recommendations_count": len(diagnostic_result.recommendations),
            "level_stats": level_stats,
            "top_recommendations": top_recommendations,
            "timestamp": diagnostic_result.timestamp.isoformat()
        }
    
    def export_diagnostic_data(self, diagnostic_result: DiagnosticResult, 
                              format: str = "json") -> Dict[str, Any]:
        """
        Экспорт данных диагностики в различных форматах.
        
        Args:
            diagnostic_result: Результат диагностики
            format: Формат экспорта ("json", "dict", "summary")
            
        Returns:
            Данные в запрошенном формате
        """
        if format == "json":
            return diagnostic_result.to_dict()
        elif format == "dict":
            return {
                "diagnostic_result": diagnostic_result.to_dict(),
                "summary": self.get_diagnostic_summary(diagnostic_result)
            }
        elif format == "summary":
            return self.get_diagnostic_summary(diagnostic_result)
        else:
            raise ValueError(f"Неизвестный формат: {format}")


# Утилитарные функции для удобства использования

def run_comprehensive_diagnostics(analysis_result: AnalysisResult, 
                                 paradigm: str = "attack") -> DiagnosticResult:
    """
    Запуск комплексной диагностики.
    
    Args:
        analysis_result: Результат комплексного анализа
        paradigm: Парадигма анализа
        
    Returns:
        DiagnosticResult: Результат диагностики
    """
    integrator = DiagnosticIntegrator(paradigm=paradigm)
    return integrator.run_diagnostics(analysis_result)


def generate_diagnostic_report_from_analysis(analysis_result: AnalysisResult,
                                            paradigm: str = "attack") -> str:
    """
    Генерация диагностического отчёта из результатов анализа.
    
    Args:
        analysis_result: Результат комплексного анализа
        paradigm: Парадигма анализа
        
    Returns:
        str: Текстовый отчёт
    """
    integrator = DiagnosticIntegrator(paradigm=paradigm)
    diagnostic_result = integrator.run_diagnostics(analysis_result)
    return integrator.generate_diagnostic_report(diagnostic_result)


if __name__ == "__main__":
    # Пример использования
    import sys
    sys.path.insert(0, '.')
    
    from gimbal_analyze.data.mock_generator import MockDataGenerator
    from gimbal_analyze.analysis.integrator import AnalysisIntegrator
    
    print("Тестирование интегратора диагностики")
    print("=" * 60)
    
    # Генерируем тестовые данные
    generator = MockDataGenerator(seed=42)
    df = generator.generate_comprehensive_data(duration_sec=10.0)
    
    # Анализируем
    analysis_integrator = AnalysisIntegrator(paradigm="attack")
    analysis_result = analysis_integrator.analyze_all(df)
    
    # Запускаем диагностику
    diagnostic_integrator = DiagnosticIntegrator(paradigm="attack")
    diagnostic_result = diagnostic_integrator.run_diagnostics(analysis_result)
    
    # Генерируем отчёт
    report = diagnostic_integrator.generate_diagnostic_report(diagnostic_result)
    print(report)
    
    # Получаем сводку
    summary = diagnostic_integrator.get_diagnostic_summary(diagnostic_result)
    print(f"\nСводка диагностики:")
    print(f"  Всего проблем: {summary['total_problems']}")
    print(f"  Критических: {summary['critical_problems']}")
    print(f"  Высоких: {summary['high_problems']}")
    print(f"  Общий статус: {'✅' if summary['overall_status'] else '❌'}")
