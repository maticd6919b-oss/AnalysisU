"""
Генератор отчетов в формате Markdown для новой архитектуры анализа.
Поддерживает все уровни (1-6) и парадигмы (tracking/attack).
"""
import numpy as np
from typing import Dict, Any, Optional, List
from datetime import datetime
import logging
import pandas as pd

from gimbal_analyze.analysis.base_analyzer import AnalysisResult, LevelResult, MetricResult

logger = logging.getLogger(__name__)


def generate_report_from_result(result: AnalysisResult, log_filename: str = "unknown.log") -> str:
    """
    Генерация отчёта в формате Markdown из AnalysisResult.
    Поддерживает ReducedAnalyze: отображает пропущенные уровни и частичный анализ.
    
    Args:
        result: Результат комплексного анализа
        log_filename: Имя файла лога
        
    Returns:
        str: Отчёт в формате Markdown
    """
    lines = []
    
    # Заголовок
    lines.append(f"# Отчёт анализа гиростабилизатора\n")
    lines.append(f"**Файл лога:** `{log_filename}`  \n")
    lines.append(f"**Дата анализа:** {result.timestamp.strftime('%Y-%m-%d %H:%M:%S')}\n")
    lines.append(f"**Парадигма:** {result.paradigm}\n")
    
    # Проверяем, используется ли reduced режим
    is_reduced_mode = result.metadata.get('reduced_analyze', False)
    if is_reduced_mode:
        lines.append(f"**Режим анализа:** 🔄 ReducedAnalyze (адаптивный анализ при неполных данных)\n")
        lines.append(f"**Доступные уровни:** {len(result.levels)} из 6\n")
    else:
        lines.append(f"**Режим анализа:** ✅ Полный анализ\n")
    
    lines.append(f"**Общий скор:** {result.overall_score:.2%}\n")
    lines.append(f"**Готовность к атаке:** {'✅ ДА' if result.attack_readiness else '❌ НЕТ'}\n")

    data_suitability = result.metadata.get('data_suitability', {})
    if data_suitability:
        lines.append(f"**Пригодность данных:** {data_suitability.get('suitability_label', 'unknown')}\n")
        lines.append(f"**Сводная пригодность:** {float(data_suitability.get('average_suitability', 0.0)):.2%}\n")
        recommendation = data_suitability.get('analysis_recommendation')
        if recommendation:
            lines.append(f"**Рекомендация анализа:** {recommendation}\n")

    data_lineage = result.metadata.get('data_lineage', {})
    if data_lineage:
        lines.append("**Контракт пути данных:**\n")
        lines.append(f"- Нормализация: `{data_lineage.get('normalization_contract', 'n/a')}`  ")
        lines.append(f"- Сегментация атак: `{data_lineage.get('attack_segmentation_order', 'n/a')}`  ")
        latch_fields = data_lineage.get('latch_like_fields', []) or []
        if latch_fields:
            lines.append(f"- Latch-like поля: {', '.join(f'`{field}`' for field in latch_fields)}  ")

    lines.append("\n")
    
    # Сводная таблица результатов
    lines.append("## Сводка результатов\n")
    lines.append("| Уровень | Название | Скор | Статус | Примечание |")
    lines.append("|---------|----------|------|--------|------------|")
    
    # Добавляем проанализированные уровни
    for level in result.levels:
        status = "✅ PASS" if level.passed else "❌ FAIL"
        note = ""
        
        # Проверяем, является ли анализ частичным
        if level.metadata.get('partial_analysis', False):
            coverage = level.metadata.get('data_coverage', 0)
            note = f"🔄 Частичный ({coverage:.1%} данных)"
        
        lines.append(f"| Уровень {level.level} | {level.name} | {level.overall_score:.2%} | {status} | {note} |")
    
    # Добавляем пропущенные уровни (если есть)
    skipped_levels = result.metadata.get('skipped_levels', [])
    for skipped in skipped_levels:
        lines.append(f"| Уровень {skipped['level']} | {skipped['name']} | — | ⏸️ ПРОПУЩЕН | {skipped['reason']} |")
    
    lines.append("\n")
    
    # Информация о reduced режиме
    if is_reduced_mode:
        lines.append(_generate_reduced_mode_info(result))
    
    # Детальные таблицы по уровням
    for level in result.levels:
        lines.append(_generate_level_section(level))
    
    # Анализ готовности к атаке (с учётом reduced режима)
    lines.append(_generate_attack_readiness_analysis(result))
    
    # Рекомендации (с учётом reduced режима)
    lines.append(_generate_recommendations(result))
    
    return "\n".join(lines)


def _generate_reduced_mode_info(result: AnalysisResult) -> str:
    """Генерация информации о reduced режиме."""
    lines = []
    
    lines.append("## 🔄 ReducedAnalyze: Информация о режиме\n")
    
    # Информация о доступности данных
    data_availability = result.metadata.get('data_availability', {})
    if data_availability:
        lines.append("### Доступность данных по уровням\n")
        lines.append("| Уровень | Доступно | Покрытие | Отсутствующие поля |")
        lines.append("|---------|----------|----------|-------------------|")
        
        for level_key, info in data_availability.items():
            available = "✅" if info.get('available', False) else "❌"
            coverage = info.get('coverage', 0)
            missing_fields = info.get('missing_fields', [])
            
            # Форматируем отсутствующие поля
            if missing_fields:
                missing_str = ", ".join(missing_fields[:3])
                if len(missing_fields) > 3:
                    missing_str += f" ... (+{len(missing_fields) - 3})"
            else:
                missing_str = "—"
            
            lines.append(f"| {level_key} | {available} | {coverage:.1%} | {missing_str} |")
        
        lines.append("")
    
    # Информация о качестве данных
    data_quality = result.metadata.get('data_quality', {})
    if data_quality:
        overall_quality = data_quality.get('overall_quality', 'unknown')
        quality_score = data_quality.get('quality_score', 0)
        
        lines.append(f"### Качество данных\n")
        lines.append(f"**Общая оценка:** {overall_quality} ({quality_score:.2f}/1.00)\n")
        
        issues = data_quality.get('issues', [])
        if issues:
            lines.append("**Обнаруженные проблемы:**")
            for i, issue in enumerate(issues[:3], 1):
                lines.append(f"{i}. {issue}")
            if len(issues) > 3:
                lines.append(f"... и ещё {len(issues) - 3} проблем")
            lines.append("")

    data_suitability = result.metadata.get('data_suitability', {})
    if data_suitability:
        lines.append("### Пригодность данных\n")
        lines.append(f"**Категория:** {data_suitability.get('suitability_label', 'unknown')}  ")
        lines.append(f"**Сводная пригодность:** {float(data_suitability.get('average_suitability', 0.0)):.2f}/1.00  ")
        if data_suitability.get('analysis_recommendation'):
            lines.append(f"**Рекомендация:** {data_suitability.get('analysis_recommendation')}  ")
        critical_missing = data_suitability.get('critical_missing_fields', []) or []
        if critical_missing:
            lines.append(f"**Критически отсутствуют:** {', '.join(critical_missing[:8])}")
        lines.append("")

    data_lineage = result.metadata.get('data_lineage', {})
    if data_lineage:
        lines.append("### Контракт пути данных\n")
        lines.append(f"**Нормализация:** `{data_lineage.get('normalization_contract', 'n/a')}`  ")
        lines.append(f"**Порядок сегментации:** `{data_lineage.get('attack_segmentation_order', 'n/a')}`  ")
        latch_like_fields = data_lineage.get('latch_like_fields', []) or []
        if latch_like_fields:
            lines.append(f"**Latch-like поля:** {', '.join(f'`{field}`' for field in latch_like_fields)}")
        lines.append("")
    
    # Рекомендации по сбору данных
    lines.append("### Рекомендации по сбору данных\n")
    lines.append("Для полного анализа рекомендуется обеспечить:")
    
    recommendations = []
    skipped_levels = result.metadata.get('skipped_levels', [])
    
    for skipped in skipped_levels:
        missing_fields = skipped.get('missing_fields', [])
        if missing_fields:
            recommendations.append(f"**Уровень {skipped['level']}:** {', '.join(missing_fields[:3])}")
    
    if recommendations:
        for rec in recommendations[:5]:
            lines.append(f"- {rec}")
    else:
        lines.append("- Все необходимые данные доступны")
    
    lines.append("")
    
    return "\n".join(lines)


def _generate_level_section(level: LevelResult) -> str:
    """Генерация секции для одного уровня."""
    lines = []
    
    lines.append(f"## Уровень {level.level}: {level.name}\n")
    lines.append(f"**Общий скор:** {level.overall_score:.2%}  \n")
    lines.append(f"**Статус:** {'✅ ПРОЙДЕНО' if level.passed else '❌ НЕ ПРОЙДЕНО'}\n")
    
    # Информация о частичном анализе
    is_partial = level.metadata.get('partial_analysis', False)
    if is_partial:
        coverage = level.metadata.get('data_coverage', 0)
        available_metrics = level.metadata.get('available_metrics', [])
        missing_fields = level.metadata.get('missing_fields', [])
        
        lines.append(f"**Режим анализа:** 🔄 Частичный ({coverage:.1%} данных)\n")
        lines.append(f"**Доступно метрик:** {len(available_metrics)}\n")
        
        if missing_fields:
            lines.append(f"**Отсутствующие поля:** {', '.join(missing_fields[:5])}")
            if len(missing_fields) > 5:
                lines.append(f"  ... и ещё {len(missing_fields) - 5} полей")
        lines.append("")
    
    if not level.metrics:
        lines.append("Нет данных для анализа.\n")
        return "\n".join(lines)
    
    # Таблица метрик
    lines.append("| Метрика | Значение | Порог | Результат | Provenance | Источники | Описание |")
    lines.append("|---------|----------|-------|-----------|------------|----------|----------|")
    
    passed_count = sum(1 for m in level.metrics if m.passed)
    total_count = len(level.metrics)
    
    for metric in level.metrics:
        status = "✅ PASS" if metric.passed else "❌ FAIL"
        provenance = getattr(metric, 'provenance_type', 'derived')
        source_fields = getattr(metric, 'source_fields', []) or []
        source_text = ", ".join(source_fields) if source_fields else "—"
        lines.append(f"| {metric.name} | {metric.value:.4f} {metric.unit} | {metric.threshold:.4f} | {status} | {provenance} | {source_text} | {metric.description or ''} |")
    
    lines.append(f"\n**Пройдено метрик:** {passed_count}/{total_count} ({passed_count/total_count:.1%})\n")
    
    # Критические проблемы
    failed_metrics = [m for m in level.metrics if not m.passed]
    if failed_metrics:
        lines.append("**Критические проблемы:**")
        for metric in failed_metrics[:3]:  # первые 3 самые важные
            lines.append(f"- {metric.name}: {metric.value:.4f} {metric.unit} > {metric.threshold:.4f}")
        lines.append("")
    
    return "\n".join(lines)


def _generate_attack_readiness_analysis(result: AnalysisResult) -> str:
    """Генерация анализа готовности к атаке с учётом reduced режима."""
    lines = []
    
    lines.append("## Анализ готовности к атаке\n")
    
    # Проверяем, используется ли reduced режим
    is_reduced_mode = result.metadata.get('reduced_analyze', False)
    skipped_levels = result.metadata.get('skipped_levels', [])
    attack_aggregation = result.metadata.get('attack_aggregation', {})
    attack_readiness_rule = result.metadata.get('attack_readiness_rule', {})
    analysis_mode = result.metadata.get('analysis_mode')
    
    if is_reduced_mode and skipped_levels:
        lines.append("🔄 **АНАЛИЗ В REDUCED РЕЖИМЕ**\n")
        lines.append(f"Пропущено уровней: {len(skipped_levels)} из 6\n")
        lines.append("**Ограниченная оценка готовности:**\n")

    if analysis_mode == 'per_episode' and attack_aggregation:
        lines.append("📌 **ЭПИЗОДНЫЙ L6-АНАЛИЗ**\n")
        lines.append(f"- Эпизодов атак: {attack_aggregation.get('episode_count', 0)}")
        lines.append(f"- Robust score: {attack_aggregation.get('robust_score', 0.0):.2%}")
        lines.append(f"- Worst case: {attack_aggregation.get('worst_case', 0.0):.2%}")
        lines.append(f"- Success rate: {attack_aggregation.get('success_rate', 0.0):.2%}\n")
    elif analysis_mode == 'aggregate_l1_l5':
        lines.append("📌 **АГРЕГИРОВАННЫЙ L6-АНАЛИЗ**\n")
        lines.append(f"- Source levels: {result.metadata.get('source_levels', [])}")
        if attack_readiness_rule:
            lines.append(
                f"- Rule: min_levels_passed={attack_readiness_rule.get('min_levels_passed')}, "
                f"overall_score_min={attack_readiness_rule.get('overall_score_min')}, "
                f"worst_case_min={attack_readiness_rule.get('worst_case_min')}\n"
            )
        
        # Перечисляем пропущенные уровни
        for skipped in skipped_levels:
            lines.append(f"- Уровень {skipped['level']} ({skipped['name']}): {skipped['reason']}")
            if skipped.get('missing_fields'):
                fields = skipped['missing_fields'][:3]
                lines.append(f"  Отсутствуют поля: {', '.join(fields)}")
        
        lines.append("\n**Примечание:** Оценка готовности к атаке может быть неполной из-за недостатка данных.\n")
    
    if result.attack_readiness:
        if is_reduced_mode:
            lines.append("✅ **СИСТЕМА ГОТОВА К АТАКЕ (по доступным данным)**\n")
            lines.append("На основе доступных данных система демонстрирует:")
        else:
            lines.append("✅ **СИСТЕМА ГОТОВА К АТАКЕ**\n")
            lines.append("Все уровни анализа пройдены успешно. Система демонстрирует:")

        if analysis_mode == 'aggregate_l1_l5' and attack_aggregation:
            lines.append(f"- Робастная агрегация по уровням: {attack_aggregation.get('robust_score', 0.0):.2%}")
        elif analysis_mode == 'per_episode' and attack_aggregation:
            lines.append(f"- Робастная агрегация по эпизодам: {attack_aggregation.get('robust_score', 0.0):.2%}")
        
        lines.append("- Стабильное сопровождение цели")
        lines.append("- Эффективное управление подвесом")
        lines.append("- Отсутствие критических проблем")
        
        if not is_reduced_mode:
            lines.append("- Достаточную вероятность поражения цели")
        
        lines.append("")
    else:
        if is_reduced_mode:
            lines.append("❌ **СИСТЕМА НЕ ГОТОВА К АТАКЕ (по доступным данным)**\n")
        else:
            lines.append("❌ **СИСТЕМА НЕ ГОТОВА К АТАКЕ**\n")
        
        lines.append("Требуется улучшение следующих аспектов:")
        
        # Собираем проблемы по уровням
        problems_by_level = {}
        for level in result.levels:
            if not level.passed:
                failed_metrics = [m for m in level.metrics if not m.passed]
                if failed_metrics:
                    problems_by_level[level.level] = {
                        'name': level.name,
                        'problems': [m.name for m in failed_metrics[:2]]  # первые 2 проблемы
                    }
        
        for level_num, data in problems_by_level.items():
            lines.append(f"**Уровень {level_num} ({data['name']}):**")
            for problem in data['problems']:
                lines.append(f"  - {problem}")
        
        # Специальные рекомендации для уровня 6
        level6 = next((l for l in result.levels if l.level == 6), None)
        if level6 and not level6.passed:
            lines.append("\n**Рекомендации для боевой готовности:**")
            # Анализируем метрики уровня 6
            for metric in level6.metrics:
                if not metric.passed:
                    if "промах" in metric.name.lower():
                        lines.append(f"- Уменьшить прогнозируемый промах (сейчас {metric.value:.2f}°, требуется ≤ {metric.threshold:.2f}°)")
                    elif "вероятность" in metric.name.lower():
                        lines.append(f"- Увеличить вероятность поражения (сейчас {metric.value:.1f}%, требуется ≥ {metric.threshold:.1f}%)")
                    elif "волатильность" in metric.name.lower():
                        lines.append(f"- Уменьшить волатильность ошибки LOS (сейчас {metric.value:.2f}°, требуется ≤ {metric.threshold:.2f}°)")
        
        lines.append("")
    
    return "\n".join(lines)


def _generate_recommendations(result: AnalysisResult) -> str:
    """Генерация рекомендаций по улучшению с учётом reduced режима."""
    lines = []
    
    lines.append("## Рекомендации по улучшению\n")
    
    # Проверяем, используется ли reduced режим
    is_reduced_mode = result.metadata.get('reduced_analyze', False)
    skipped_levels = result.metadata.get('skipped_levels', [])
    
    if is_reduced_mode and skipped_levels:
        lines.append("### Рекомендации по сбору данных\n")
        lines.append("Для полного анализа рекомендуется обеспечить сбор следующих данных:\n")
        
        data_recommendations = []
        for skipped in skipped_levels:
            missing_fields = skipped.get('missing_fields', [])
            if missing_fields:
                fields_str = ", ".join(missing_fields[:3])
                if len(missing_fields) > 3:
                    fields_str += f" ... (+{len(missing_fields) - 3})"
                data_recommendations.append(f"**Уровень {skipped['level']}:** {fields_str}")
        
        if data_recommendations:
            for rec in data_recommendations[:5]:
                lines.append(f"- {rec}")
            lines.append("")
        else:
            lines.append("- Все необходимые данные доступны\n")
    
    if result.attack_readiness:
        if is_reduced_mode:
            lines.append("### Рекомендации по системе (на основе доступных данных)\n")
            lines.append("Система работает оптимально по доступным данным. Рекомендуется:")
        else:
            lines.append("### Рекомендации по системе\n")
            lines.append("Система работает оптимально. Рекомендуется:")
        
        lines.append("- Продолжить мониторинг ключевых метрик")
        lines.append("- Проводить регулярные тесты в различных сценариях")
        
        if is_reduced_mode:
            lines.append("- Собрать недостающие данные для полного анализа")
        else:
            lines.append("- Обновлять пороговые значения по мере накопления статистики")
        
        lines.append("")
    else:
        lines.append("### Рекомендации по улучшению системы\n")
        lines.append("Для достижения готовности к атаке рекомендуется:")
        
        # Приоритетные рекомендации
        recommendations = []
        
        # Уровень 1: САУ
        level1 = next((l for l in result.levels if l.level == 1), None)
        if level1 and not level1.passed:
            failed_metrics = [m for m in level1.metrics if not m.passed]
            for metric in failed_metrics:
                if "ошибка" in metric.name.lower():
                    recommendations.append("Настроить ПИД-регуляторы для уменьшения ошибки слежения")
                elif "насыщение" in metric.name.lower():
                    recommendations.append("Увеличить пределы PWM или снизить нагрузку на моторы")
        
        # Уровень 2: Управление
        level2 = next((l for l in result.levels if l.level == 2), None)
        if level2 and not level2.passed:
            failed_metrics = [m for m in level2.metrics if not m.passed]
            for metric in failed_metrics:
                if "потеря" in metric.name.lower():
                    recommendations.append("Улучшить алгоритм трекинга для уменьшения потерь цели")
                elif "корреляция" in metric.name.lower():
                    recommendations.append("Настроить параметры корреляционного трекера")
        
        # Уровень 6: Боевая готовность
        level6 = next((l for l in result.levels if l.level == 6), None)
        if level6 and not level6.passed:
            recommendations.append("Провести тренировочные стрельбы для калибровки баллистических параметров")
            recommendations.append("Увеличить стабильность трекинга перед атакой")
        
        # Убираем дубликаты
        unique_recommendations = list(dict.fromkeys(recommendations))
        
        if unique_recommendations:
            for i, rec in enumerate(unique_recommendations[:5], 1):
                lines.append(f"{i}. {rec}")
            
            if len(unique_recommendations) > 5:
                lines.append(f"... и ещё {len(unique_recommendations) - 5} рекомендаций")
        else:
            lines.append("1. Провести детальный анализ причин низкого скора")
        
        lines.append("")
    
    lines.append("---\n")
    lines.append("*Отчёт сгенерирован автоматически системой анализа гиростабилизатора*\n")
    
    if is_reduced_mode:
        lines.append("*⚠️ Внимание: Отчёт сгенерирован в reduced режиме на основе частичных данных*\n")
    
    return "\n".join(lines)


def generate_compact_report(result: AnalysisResult, log_filename: str = "unknown.log") -> str:
    """
    Генерация компактного отчёта (только сводка).
    
    Args:
        result: Результат комплексного анализа
        log_filename: Имя файла лога
        
    Returns:
        str: Компактный отчёт
    """
    lines = []
    
    lines.append(f"# Краткий отчёт анализа\n")
    lines.append(f"Файл: {log_filename}\n")
    lines.append(f"Время: {result.timestamp.strftime('%Y-%m-%d %H:%M:%S')}\n")
    lines.append(f"Парадигма: {result.paradigm}\n")
    lines.append(f"Общий скор: {result.overall_score:.2%}\n")
    lines.append(f"Готовность к атаке: {'✅ ДА' if result.attack_readiness else '❌ НЕТ'}\n")
    
    lines.append("\n## Результаты по уровням\n")
    for level in result.levels:
        status = "✅" if level.passed else "❌"
        lines.append(f"{status} Уровень {level.level}: {level.name} ({level.overall_score:.2%})")
    
    return "\n".join(lines)


def export_results_to_dataframe(result: AnalysisResult) -> pd.DataFrame:
    """
    Экспорт результатов в DataFrame.
    
    Args:
        result: Результат комплексного анализа
        
    Returns:
        pd.DataFrame: DataFrame с результатами
    """
    data = []
    
    for level in result.levels:
        for metric in level.metrics:
            data.append({
                'level': level.level,
                'level_name': level.name,
                'metric_name': metric.name,
                'value': metric.value,
                'threshold': metric.threshold,
                'unit': metric.unit,
                'passed': metric.passed,
                'description': metric.description or ''
            })
    
    return pd.DataFrame(data)


def write_report_to_file(report: str, output_path: str):
    """Запись отчёта в файл."""
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(report)
    logger.info(f"Отчёт сохранён в {output_path}")


# Функции для обратной совместимости
def generate_report(metrics_l1: Dict[str, Any],
                    metrics_l2: Dict[str, Any],
                    metrics_l3: Dict[str, Any],
                    log_filename: str = "unknown.log") -> str:
    """
    Старая функция для обратной совместимости.
    Генерирует отчёт только для уровней 1-3.
    """
    from gimbal_analyze.analysis.base_analyzer import AnalysisResult, LevelResult, MetricResult
    
    # Создаём фиктивный AnalysisResult для совместимости
    result = AnalysisResult(paradigm="tracking")
    
    # Добавляем фиктивные уровни
    # (Эта функция устарела, рекомендуется использовать новую архитектуру)
    
    lines = []
    lines.append(f"# Отчёт анализа гиростабилизатора (старая версия)\n")
    lines.append(f"**Файл лога:** `{log_filename}`\n")
    lines.append(f"**Внимание:** Используется устаревший формат отчёта. Рекомендуется перейти на новую архитектуру.\n")
    
    return "\n".join(lines)


if __name__ == "__main__":
    # Пример использования новой версии
    from gimbal_analyze.analysis.base_analyzer import AnalysisResult, LevelResult, MetricResult
    from gimbal_analyze.analysis.integrator import AnalysisIntegrator
    from gimbal_analyze.data.mock_generator import MockDataGenerator
    
    print("Тестирование нового генератора отчётов")
    print("=" * 60)
    
    # Генерируем тестовые данные
    generator = MockDataGenerator(seed=42)
    df = generator.generate_comprehensive_data(duration_sec=10.0)
    
    # Анализируем
    integrator = AnalysisIntegrator(paradigm="attack")
    result = integrator.analyze_all(df)
    
    # Генерируем отчёт
    report = generate_report_from_result(result, "test.log")
    print(report[:500] + "...")  # Выводим только начало
    
    # Экспортируем в DataFrame
    df_results = export_results_to_dataframe(result)
    print(f"\nРезультаты экспортированы в DataFrame: {len(df_results)} строк")
    
    # Сохраняем отчёт
    write_report_to_file(report, "example_report_new.md")
    print("Отчёт сохранён в example_report_new.md")