"""
Класс для генерации рекомендаций по улучшению качества данных.
"""

from typing import List, Dict


class RecommendationGenerator:
    """Генератор рекомендаций по улучшению качества данных."""
    
    def generate_recommendations(self, issues: List[Dict], quality_score: float) -> List[str]:
        """Генерация рекомендаций по улучшению качества данных."""
        recommendations = []
        
        if quality_score < 0.5:
            recommendations.append("Качество данных низкое. Рекомендуется проверить источники данных.")
        
        # Анализ типов проблем
        issue_types = [issue['type'] for issue in issues]
        
        if 'high_missing' in issue_types:
            recommendations.append("Обнаружены поля с высокой долей пропущенных значений. "
                                  "Рассмотрите интерполяцию или исключение этих полей из анализа.")
        
        if 'high_zero_values' in issue_types:
            recommendations.append("Обнаружены поля с высокой долей нулевых значений. "
                                  "Проверьте корректность работы датчиков.")
        
        if 'high_outliers' in issue_types:
            recommendations.append("Обнаружены выбросы в данных. "
                                  "Рассмотрите применение фильтрации или методов обработки выбросов.")
        
        if 'non_monotonic_timestamps' in issue_types:
            recommendations.append("Нарушена монотонность временных меток. "
                                  "Рассмотрите сортировку данных по времени.")
        
        if not recommendations:
            if quality_score > 0.8:
                recommendations.append("Качество данных хорошее. Анализ может быть выполнен с высокой достоверностью.")
            else:
                recommendations.append("Качество данных удовлетворительное. Анализ возможен, но с ограничениями.")
        
        return recommendations