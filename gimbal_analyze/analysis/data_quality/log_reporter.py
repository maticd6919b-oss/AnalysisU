"""
Репортер для вывода анализа данных в лог.

Объединяет результаты анализа недостающих полей, метрик качества и проверки порогов
в единый отчет, который выводится в лог.
"""

import pandas as pd
from typing import Dict, List, Any, Optional
import logging
from datetime import datetime

from .missing_fields_analyzer import MissingFieldsAnalyzer, analyze_missing_fields
from .quality_metrics import DataQualityMetrics, calculate_data_quality
from .threshold_checker import ThresholdChecker, check_thresholds

logger = logging.getLogger(__name__)


class DataQualityReporter:
    """Репортер для вывода комплексного анализа качества данных."""
    
    def __init__(self, logger_instance: Optional[logging.Logger] = None):
        """
        Инициализация репортера.
        
        Args:
            logger_instance: Экземпляр логгера.
        """
        self.logger = logger_instance or logger
        self.missing_analyzer = MissingFieldsAnalyzer(logger_instance)
        self.quality_metrics = DataQualityMetrics()
        self.threshold_checker = ThresholdChecker()
    
    def generate_comprehensive_report(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Генерация комплексного отчета о качестве данных.
        
        Args:
            df: DataFrame с данными.
        
        Returns:
            Комплексный отчет.
        """
        if df is None or df.empty:
            self.logger.warning("DataFrame пуст или None, отчет не может быть сгенерирован")
            return self._empty_report()
        
        report = {
            'timestamp': datetime.now().isoformat(),
            'data_summary': self._get_data_summary(df),
            'missing_fields_analysis': self.missing_analyzer.analyze(df, log_level="debug"),
            'quality_metrics': self.quality_metrics.calculate_all(df),
            'threshold_check': self.threshold_checker.check_all(df),
            'recommendations': []
        }
        
        # Генерация рекомендаций на основе анализа
        report['recommendations'] = self._generate_recommendations(report)
        
        # Вывод отчета в лог
        self._log_comprehensive_report(report)
        
        return report
    
    def _get_data_summary(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Получение сводной информации о данных."""
        if df is None or df.empty:
            return {
                'record_count': 0,
                'field_count': 0,
                'time_range': None,
                'data_types': {}
            }
        
        record_count = len(df)
        field_count = len(df.columns)
        
        # Временной диапазон
        time_range = None
        if 'timestamp' in df.columns and pd.api.types.is_numeric_dtype(df['timestamp']):
            timestamps = df['timestamp'].dropna()
            if not timestamps.empty:
                min_time = timestamps.min()
                max_time = timestamps.max()
                duration = max_time - min_time
                time_range = {
                    'min': float(min_time),
                    'max': float(max_time),
                    'duration': float(duration)
                }
        
        # Типы данных
        data_types = {}
        for column in df.columns:
            if df[column].notna().any():
                sample = df[column].dropna().iloc[0]
                data_types[column] = type(sample).__name__
            else:
                data_types[column] = 'unknown'
        
        return {
            'record_count': record_count,
            'field_count': field_count,
            'time_range': time_range,
            'data_types': data_types
        }
    
    def _generate_recommendations(self, report: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Генерация рекомендаций на основе анализа."""
        recommendations = []
        
        # Анализ недостающих полей
        missing_analysis = report.get('missing_fields_analysis', {})
        if missing_analysis:
            missing_fields = missing_analysis.get('missing_fields', [])
            if missing_fields:
                critical_fields = ['timestamp', 'actual_roll', 'actual_pitch', 'actual_yaw']
                missing_critical = [f for f in missing_fields if f in critical_fields]
                
                if missing_critical:
                    recommendations.append({
                        'type': 'critical',
                        'title': 'Отсутствуют критические поля',
                        'description': f'Отсутствуют следующие критические поля: {", ".join(missing_critical)}',
                        'action': 'Проверьте источник данных или настройки парсера'
                    })
                elif len(missing_fields) > 10:
                    recommendations.append({
                        'type': 'warning',
                        'title': 'Много отсутствующих полей',
                        'description': f'Отсутствует {len(missing_fields)} полей из ожидаемых',
                        'action': 'Рассмотрите возможность использования другого источника данных'
                    })
        
        # Анализ качества данных
        quality_metrics = report.get('quality_metrics', {})
        if quality_metrics:
            overall_score = quality_metrics.get('overall_score', 0)
            
            if overall_score < 40:
                recommendations.append({
                    'type': 'critical',
                    'title': 'Критически низкое качество данных',
                    'description': f'Общая оценка качества данных: {overall_score}/100',
                    'action': 'Требуется серьезная проверка и очистка данных'
                })
            elif overall_score < 60:
                recommendations.append({
                    'type': 'warning',
                    'title': 'Низкое качество данных',
                    'description': f'Общая оценка качества данных: {overall_score}/100',
                    'action': 'Рекомендуется провести очистку данных перед анализом'
                })
            
            # Проверка полноты данных
            completeness = quality_metrics.get('completeness', {})
            null_percentage = completeness.get('null_percentage', 0)
            if null_percentage > 50:
                recommendations.append({
                    'type': 'warning',
                    'title': 'Высокий процент пропущенных значений',
                    'description': f'{null_percentage}% значений отсутствует',
                    'action': 'Рассмотрите интерполяцию или заполнение пропущенных значений'
                })
        
        # Проверка порогов
        threshold_check = report.get('threshold_check', {})
        if threshold_check:
            violations = threshold_check.get('threshold_violations', [])
            critical_violations = [v for v in violations if v.get('severity') == 'critical']
            
            if critical_violations:
                recommendations.append({
                    'type': 'critical',
                    'title': 'Критические нарушения порогов',
                    'description': f'Обнаружено {len(critical_violations)} критических нарушений порогов',
                    'action': 'Проверьте калибровку датчиков и корректность данных'
                })
            
            # Проверка напряжения батареи
            battery_violations = [v for v in violations if v.get('field') == 'battery_voltage']
            if battery_violations:
                low_battery = [v for v in battery_violations if v.get('threshold_type') == 'min']
                if low_battery:
                    recommendations.append({
                        'type': 'warning',
                        'title': 'Низкое напряжение батареи',
                        'description': 'Напряжение батареи ниже минимального порога',
                        'action': 'Проверьте состояние батареи'
                    })
        
        return recommendations
    
    def _log_comprehensive_report(self, report: Dict[str, Any]) -> None:
        """Вывод комплексного отчета в лог."""
        self.logger.info("=" * 100)
        self.logger.info("КОМПЛЕКСНЫЙ ОТЧЕТ О КАЧЕСТВЕ ДАННЫХ")
        self.logger.info("=" * 100)
        
        # Сводная информация
        summary = report.get('data_summary', {})
        self.logger.info(f"ВРЕМЯ АНАЛИЗА: {report.get('timestamp', 'неизвестно')}")
        self.logger.info(f"ЗАПИСЕЙ: {summary.get('record_count', 0)}")
        self.logger.info(f"ПОЛЕЙ: {summary.get('field_count', 0)}")
        
        time_range = summary.get('time_range')
        if time_range:
            self.logger.info(f"ВРЕМЕННОЙ ДИАПАЗОН: {time_range['min']:.1f} - {time_range['max']:.1f} "
                           f"({time_range['duration']:.1f} с)")
        
        # Качество данных
        quality_metrics = report.get('quality_metrics', {})
        overall_score = quality_metrics.get('overall_score', 0)
        
        self.logger.info("")
        self.logger.info("ОЦЕНКА КАЧЕСТВА ДАННЫХ:")
        
        # Цветовая индикация оценки
        if overall_score >= 90:
            score_str = f"✅ {overall_score}/100 (ОТЛИЧНО)"
        elif overall_score >= 75:
            score_str = f"🟢 {overall_score}/100 (ХОРОШО)"
        elif overall_score >= 60:
            score_str = f"🟡 {overall_score}/100 (УДОВЛЕТВОРИТЕЛЬНО)"
        elif overall_score >= 40:
            score_str = f"🟠 {overall_score}/100 (НИЗКО)"
        else:
            score_str = f"🔴 {overall_score}/100 (КРИТИЧЕСКИ НИЗКО)"
        
        self.logger.info(f"  Общая оценка: {score_str}")
        
        # Детальные метрики
        for metric_name, metric_data in quality_metrics.items():
            if metric_name != 'overall_score' and isinstance(metric_data, dict):
                score = metric_data.get('score', 0)
                if score > 0:
                    self.logger.info(f"  {metric_name.capitalize()}: {score}/100")
        
        # Недостающие поля
        missing_analysis = report.get('missing_fields_analysis', {})
        if missing_analysis:
            missing_fields = missing_analysis.get('missing_fields', [])
            if missing_fields:
                self.logger.info("")
                self.logger.info(f"ОТСУТСТВУЮЩИЕ ПОЛЯ: {len(missing_fields)}")
                for i, field in enumerate(missing_fields[:5], 1):
                    self.logger.info(f"  {i}. {field}")
                if len(missing_fields) > 5:
                    self.logger.info(f"  ... и еще {len(missing_fields) - 5} полей")
        
        # Нарушения порогов
        threshold_check = report.get('threshold_check', {})
        if threshold_check:
            violations = threshold_check.get('threshold_violations', [])
            if violations:
                self.logger.info("")
                self.logger.info(f"НАРУШЕНИЯ ПОРОГОВ: {len(violations)}")
                
                # Группировка по серьезности
                severity_groups = {'critical': [], 'high': [], 'medium': [], 'low': []}
                for violation in violations:
                    severity = violation.get('severity', 'medium')
                    if severity in severity_groups:
                        severity_groups[severity].append(violation)
                
                for severity, group in severity_groups.items():
                    if group:
                        self.logger.info(f"  {severity.upper()}: {len(group)} нарушений")
        
        # Рекомендации
        recommendations = report.get('recommendations', [])
        if recommendations:
            self.logger.info("")
            self.logger.info("РЕКОМЕНДАЦИИ:")
            
            critical_recs = [r for r in recommendations if r.get('type') == 'critical']
            warning_recs = [r for r in recommendations if r.get('type') == 'warning']
            
            if critical_recs:
                self.logger.info("  🔴 КРИТИЧЕСКИЕ:")
                for rec in critical_recs:
                    self.logger.info(f"    • {rec.get('title')}: {rec.get('description')}")
                    self.logger.info(f"      Действие: {rec.get('action')}")
            
            if warning_recs:
                self.logger.info("  🟡 ПРЕДУПРЕЖДЕНИЯ:")
                for rec in warning_recs:
                    self.logger.info(f"    • {rec.get('title')}: {rec.get('description')}")
                    if rec.get('action'):
                        self.logger.info(f"      Рекомендация: {rec.get('action')}")
        
        self.logger.info("=" * 100)
        self.logger.info("ОТЧЕТ ЗАВЕРШЕН")
        self.logger.info("=" * 100)
    
    def _empty_report(self) -> Dict[str, Any]:
        """Возвращает пустой отчет."""
        return {
            'timestamp': datetime.now().isoformat(),
            'data_summary': {
                'record_count': 0,
                'field_count': 0,
                'time_range': None,
                'data_types': {}
            },
            'missing_fields_analysis': {},
            'quality_metrics': {},
            'threshold_check': {},
            'recommendations': [
                {
                    'type': 'critical',
                    'title': 'Нет данных для анализа',
                    'description': 'DataFrame пуст или None',
                    'action': 'Загрузите данные перед выполнением анализа'
                }
            ]
        }


# Утилитарные функции
def generate_data_quality_report(df: pd.DataFrame, 
                                logger_instance: Optional[logging.Logger] = None) -> Dict[str, Any]:
    """
    Генерация комплексного отчета о качестве данных.
    
    Args:
        df: DataFrame с данными.
        logger_instance: Экземпляр логгера.
    
    Returns:
        Комплексный отчет.
    """
    reporter = DataQualityReporter(logger_instance)
    return reporter.generate_comprehensive_report(df)


def log_data_quality_summary(df: pd.DataFrame) -> None:
    """
    Вывод сводного отчета о качестве данных в лог.
    
    Args:
        df: DataFrame с данными.
    """
    reporter = DataQualityReporter()
    reporter.generate_comprehensive_report(df)


def quick_data_quality_check(df: pd.DataFrame) -> str:
    """
    Быстрая проверка качества данных с текстовым выводом.
    
    Args:
        df: DataFrame с данными.
    
    Returns:
        Текстовое описание качества данных.
    """
    if df is None or df.empty:
        return "❌ Нет данных для анализа"
    
    # Быстрый анализ
    missing_result = analyze_missing_fields(df)
    quality_result = calculate_data_quality(df)
    
    missing_count = len(missing_result.get('missing_fields', []))
    quality_score = quality_result.get('overall_score', 0)
    
    if quality_score >= 80 and missing_count == 0:
        return "✅ Отличное качество данных"
    elif quality_score >= 60:
        return f"🟢 Удовлетворительное качество ({quality_score}/100)"
    elif missing_count > 10:
        return f"🟠 Низкое качество: отсутствует {missing_count} полей"
    else:
        return f"🔴 Критическое качество: {quality_score}/100"


# Основная функция для использования в других модулях
def analyze_and_log_data_quality(df: pd.DataFrame, 
                                source_name: str = "неизвестный источник") -> None:
    """
    Анализ и логирование качества данных.
    
    Args:
        df: DataFrame с данными.
        source_name: Имя источника данных для логирования.
    """
    logger.info(f"Начинаю анализ качества данных из источника: {source_name}")
    
    try:
        report = generate_data_quality_report(df)
        
        # Дополнительное логирование
        quality_score = report.get('quality_metrics', {}).get('overall_score', 0)
        missing_count = len(report.get('missing_fields_analysis', {}).get('missing_fields', []))
        
        logger.info(f"Анализ завершен для {source_name}:")
        logger.info(f"  • Оценка качества: {quality_score}/100")
        logger.info(f"  • Отсутствующих полей: {missing_count}")
        logger.info(f"  • Записей: {report.get('data_summary', {}).get('record_count', 0)}")
        
    except Exception as e:
        logger.error(f"Ошибка при анализе качества данных из {source_name}: {e}")
        logger.exception("Детали ошибки:")


# Инициализация модуля
if __name__ == "__main__":
    # Пример использования
    print("Модуль анализа качества данных загружен")
    print("Используйте функции:")
    print("  - generate_data_quality_report(df) для комплексного анализа")
    print("  - log_data_quality_summary(df) для вывода отчета в лог")
    print("  - quick_data_quality_check(df) для быстрой проверки")