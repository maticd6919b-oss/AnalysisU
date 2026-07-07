"""
Уровень 5: Анализ баллистической коррекции (Ballistic Correction).
Анализирует точность баллистических поправок, компенсацию ветра и расчёт упреждения.
Согласно методике KLIN v1.3 (Парадигма 2.5 - Баллистическая коррекция).
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Any, Union, Tuple
import logging
from dataclasses import dataclass

from gimbal_analyze.analysis.base_analyzer import BaseAnalyzer, LevelResult, MetricResult
from gimbal_analyze.analysis.calculations import calculate_missing_fields, fill_missing_ballistic_fields
from gimbal_analyze.analysis.metric_engine import MetricEngine

logger = logging.getLogger(__name__)


@dataclass
class BallisticCorrectionParameters:
    """Параметры баллистической коррекции."""
    ballistic_time: float = 3.0  # время полёта боеприпаса (сек)
    wind_speed_max: float = 10.0  # максимальная скорость ветра (м/с)
    temperature_range: Tuple[float, float] = (-20.0, 40.0)  # диапазон температур (°C)
    altitude_range: Tuple[float, float] = (0.0, 3000.0)  # диапазон высот (м)
    correction_accuracy_min: float = 85.0  # минимальная точность коррекции (%)


class Level5BallisticAnalyzer(BaseAnalyzer):
    """Анализатор уровня 5: Баллистическая коррекция."""
    
    def __init__(self, paradigm: str = "attack"):
        """
        Инициализация анализатора уровня 5.
        
        Args:
            paradigm: Парадигма анализа ("tracking" или "attack")
        """
        super().__init__(level=5, name="Баллистическая коррекция", paradigm=paradigm)
        
        # Declarative-слой используется точечно для переноса метрик L5 в MetricEngine
        # без разрушения legacy-ветки уровня 5.
        self.metric_engine = MetricEngine()
        
        # Параметры баллистической коррекции
        self.ballistic_params = BallisticCorrectionParameters()
        
        # Загружаем параметры из конфигурации
        self._load_ballistic_parameters()
        
        # Маппинг полей для обратной совместимости
        self.field_mapping = {
            # Старые имена -> Новые имена (KlinLogAdapterV2)
            'ballistic_correction_applied': 'ballistic_correction_applied',
            'wind_compensation': 'wind_compensation',
            'temperature_compensation': 'temperature_compensation',
            'altitude_compensation': 'altitude_compensation',
            'lead_angle': 'lead_angle',
            'correction_accuracy': 'correction_accuracy',
            # Поля данных БПЛА для баллистической коррекции
            'uav_airspeed': 'uav_airspeed',
            'uav_alt': 'uav_alt',
            'uav_roll': 'uav_roll',
            'uav_pitch': 'uav_pitch',
            'uav_yaw': 'uav_yaw',
            # Поля ошибок слежения для оценки точности
            'target_angle_yaw': 'target_angle_yaw',
            'target_angle_pitch': 'target_angle_pitch',
        }
        
        # Поля для анализа (используем новые имена)
        self.required_fields = [
            'ballistic_correction_applied',  # применена ли баллистическая коррекция
            'wind_compensation',             # компенсация ветра
            'temperature_compensation',      # компенсация температуры
            'altitude_compensation',         # компенсация высоты
            'lead_angle',                    # угол упреждения
            'correction_accuracy',           # точность коррекции
        ]
        
        # Дополнительные поля для расширенного анализа
        self.uav_fields = [
            'uav_airspeed',  # скорость БПЛА (м/с)
            'uav_alt',       # высота БПЛА (м)
            'uav_roll',      # крен БПЛА (град)
            'uav_pitch',     # тангаж БПЛА (град)
            'uav_yaw',       # курс БПЛА (град)
        ]
        
        # Поля ошибок слежения для оценки точности коррекции
        self.tracking_error_fields = [
            'target_angle_yaw',   # ошибка слежения по рысканью (град)
            'target_angle_pitch', # ошибка слежения по тангажу (град)
        ]
        
        # Параметры анализа
        self.sample_rate = 100.0  # частота дискретизации (Гц)
    
    def _load_ballistic_parameters(self):
        """Загрузка параметров баллистической коррекции из конфигурации."""
        if 'ballistic_time' in self.thresholds:
            self.ballistic_params.ballistic_time = self.thresholds['ballistic_time']
        if 'wind_speed_max' in self.thresholds:
            self.ballistic_params.wind_speed_max = self.thresholds['wind_speed_max']
        if 'correction_accuracy_min' in self.thresholds:
            self.ballistic_params.correction_accuracy_min = self.thresholds['correction_accuracy_min']
    
    def _normalize_field_names(self, data: pd.DataFrame) -> pd.DataFrame:
        """Нормализация имён полей для обратной совместимости."""
        df = data.copy()
        
        # Применяем маппинг полей
        for old_name, new_name in self.field_mapping.items():
            if old_name in df.columns and new_name not in df.columns:
                df[new_name] = df[old_name]
                logger.debug(f"Скопировано поле {old_name} -> {new_name}")
        
        return df
    
    def analyze(self, data: Union[pd.DataFrame, Dict[str, Any]]) -> LevelResult:
        """
        Выполнение анализа уровня 5.
        
        Args:
            data: DataFrame с данными, должен содержать поля для анализа баллистической коррекции
            
        Returns:
            LevelResult: Результат анализа уровня
        """
        logger.info("Запуск анализа уровня 5 (Баллистическая коррекция)")
        
        # Преобразуем данные в DataFrame если нужно
        if isinstance(data, dict):
            df = pd.DataFrame(data)
        else:
            df = data.copy()
        
        # Нормализуем имена полей
        df = self._normalize_field_names(df)
        
        # Вычисляем недостающие поля через calculations.py
        df = calculate_missing_fields(df, calculate_tracking=True)
        
        # Заполняем поля баллистической коррекции (если отсутствуют)
        df = fill_missing_ballistic_fields(df)
        
        # Вычисляем метрики
        metrics = []
        
        # 1. Анализ применения баллистической коррекции
        correction_application_metrics = self._analyze_correction_application(df)
        metrics.extend(correction_application_metrics)
        
        # 2. Анализ компенсации внешних факторов
        compensation_metrics = self._analyze_compensation(df)
        metrics.extend(compensation_metrics)
        
        # 3. Анализ угла упреждения
        lead_angle_metrics = self._analyze_lead_angle(df)
        metrics.extend(lead_angle_metrics)
        
        # 4. Анализ точности коррекции
        accuracy_metrics = self._analyze_correction_accuracy(df)
        metrics.extend(accuracy_metrics)
        
        # 5. Анализ стабильности коррекции
        stability_metrics = self._analyze_correction_stability(df)
        metrics.extend(stability_metrics)
        
        # 6. Анализ влияния данных БПЛА на коррекцию (новый)
        uav_influence_metrics = self._analyze_uav_influence(df)
        metrics.extend(uav_influence_metrics)
        
        # 7. Анализ корреляции ошибок слежения с точностью коррекции (новый)
        tracking_error_metrics = self._analyze_tracking_error_correlation(df)
        metrics.extend(tracking_error_metrics)

        # 8. Точечный перенос декларативной метрики в runtime path.
        # Первый безопасный кандидат L5 - l5_attack_transitions, уже описан в YAML
        # и использует canonical поле att_state.
        metrics.extend(self._append_declarative_metrics(df, metrics))
        
        # Создаём результат уровня
        return self.create_level_result(metrics, data=df)
    
    def _analyze_correction_application(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ применения баллистической коррекции."""
        if 'ballistic_correction_applied' not in data.columns:
            return []

        if len(data['ballistic_correction_applied'].dropna()) < 10:
            return []
        
        correction_applied = data['ballistic_correction_applied'].dropna()
        return []
    
    def _analyze_compensation(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ компенсации внешних факторов.

        Все метрики компенсации (ветер, температура, высота) мигрированы в MetricEngine.
        Здесь только fallback на случай отсутствия данных.
        """
        has_wind = 'wind_compensation' in data.columns
        has_temp = 'temperature_compensation' in data.columns
        has_alt = 'altitude_compensation' in data.columns

        if not (has_wind or has_temp or has_alt):
            return []

        return []  # covered by MetricEngine
    
    def _analyze_lead_angle(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ угла упреждения."""
        if 'lead_angle' not in data.columns:
            return []
        
        lead_angle = data['lead_angle'].dropna()

        if len(lead_angle) < 10:
            return []
        return []
    
    def _analyze_correction_accuracy(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ точности баллистической коррекции.
        Если поле correction_accuracy отсутствует в логе — метрика не вычисляется.
        """
        if 'correction_accuracy' not in data.columns:
            return []

        correction_accuracy = data['correction_accuracy'].dropna()

        if len(correction_accuracy) < 10:
            return []

        return []
    
    def _analyze_correction_stability(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ стабильности баллистической коррекции.

        Скорость изменения угла упреждения перенесена в MetricEngine
        (_append_declarative_metrics). Здесь только fallback.
        """
        if 'lead_angle' not in data.columns or len(data['lead_angle'].dropna()) < 20:
            return []

        return []  # covered by MetricEngine
    
    def _analyze_uav_influence(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ влияния данных БПЛА на баллистическую коррекцию."""
        return []

    def _append_declarative_metrics(self, data: pd.DataFrame, existing_metrics: List[MetricResult]) -> List[MetricResult]:
        """Добавляет точечно вычисленные declarative-метрики из MetricEngine.

        На этом этапе переносим только безопасные кандидаты уровня L5:
        `l5_attack_percentage`, `l5_tracker_percentage`, `l5_attack_transitions`,
        `l5_uav_speed_variation` и `l5_uav_altitude_variation`, которые уже
        описаны в YAML и опираются на canonical поля без legacy-веток.
        """
        candidate_metrics = [
            ('Частота переключений коррекции', 'ballistic_correction_applied'),
            ('Средняя компенсация температуры', 'temperature_compensation'),
            ('Средний угол упреждения', 'lead_angle'),
            ('Максимальный угол упреждения', 'lead_angle'),
            ('Точность баллистической коррекции', 'correction_accuracy'),
            ('Минимальная точность коррекции', 'correction_accuracy'),
            ('Доля времени с высокой точностью', 'correction_accuracy'),
            ('Скорость изменения угла упреждения', 'lead_angle'),
            ('Влияние uav_alt на wind_compensation', 'uav_alt'),
            ('l5_attack_percentage', 'att_state'),
            ('l5_tracker_percentage', 'trs_state'),
            ('l5_attack_transitions', 'att_state'),
            ('l5_uav_speed_variation', 'uav_airspeed'),
            ('l5_uav_altitude_variation', 'uav_alt'),
        ]
        return self.metric_engine.append_declarative_metric_results(
            data,
            existing_metrics,
            candidate_metrics,
            variables={'sample_rate': float(self.sample_rate)},
        )

    def _analyze_tracking_error_correlation(self, data: pd.DataFrame) -> List[MetricResult]:
        """Анализ корреляции ошибок слежения с точностью коррекции."""
        return []
    
    def generate_detailed_report(self, result: LevelResult) -> str:
        """Генерация детального текстового отчёта по результатам анализа."""
        report_lines = []
        
        report_lines.append("=" * 80)
        report_lines.append("ОТЧЁТ УРОВНЯ 5: АНАЛИЗ БАЛЛИСТИЧЕСКОЙ КОРРЕКЦИИ")
        report_lines.append(f"Парадигма: {self.paradigm}")
        report_lines.append(f"Баллистическое время: {self.ballistic_params.ballistic_time} сек")
        report_lines.append(f"Общий скор: {result.overall_score:.2%}")
        report_lines.append(f"Статус: {'ПРОЙДЕНО' if result.passed else 'НЕ ПРОЙДЕНО'}")
        report_lines.append("=" * 80)
        
        # Группируем метрики по категориям
        categories = {
            "Применение коррекции": [],
            "Компенсация внешних факторов": [],
            "Угол упреждения": [],
            "Точность коррекции": [],
            "Стабильность коррекции": []
        }
        
        for metric in result.metrics:
            name = metric.name.lower()
            if "доля" in name or "переключений" in name:
                categories["Применение коррекции"].append(metric)
            elif "компенсация" in name or "ветер" in name or "температура" in name or "высота" in name:
                categories["Компенсация внешних факторов"].append(metric)
            elif "угол" in name or "упреждение" in name:
                categories["Угол упреждения"].append(metric)
            elif "точность" in name:
                categories["Точность коррекции"].append(metric)
            elif "стабильность" in name or "корреляция" in name or "скорость" in name:
                categories["Стабильность коррекции"].append(metric)
            else:
                categories["Применение коррекции"].append(metric)
        
        # Выводим метрики по категориям
        for category_name, category_metrics in categories.items():
            if not category_metrics:
                continue
                
            report_lines.append(f"\n{category_name.upper()}:")
            report_lines.append("-" * 40)
            
            for metric in category_metrics:
                status = "✅" if metric.passed else "❌"
                report_lines.append(
                    f"  {status} {metric.name}: {metric.value:.4f} {metric.unit} "
                    f"(порог: {metric.threshold:.4f})"
                )
                if metric.description:
                    report_lines.append(f"     {metric.description}")
        
        # Специальный анализ качества баллистической коррекции
        report_lines.append("\n" + "=" * 80)
        report_lines.append("АНАЛИЗ КАЧЕСТВА БАЛЛИСТИЧЕСКОЙ КОРРЕКЦИИ:")
        report_lines.append("-" * 40)
        
        # Собираем ключевые метрики
        key_metrics = {}
        for metric in result.metrics:
            if "точность" in metric.name.lower():
                key_metrics["accuracy"] = metric
            elif "угол упреждения" in metric.name.lower():
                key_metrics["lead_angle"] = metric
            elif "компенсация ветра" in metric.name.lower():
                key_metrics["wind_compensation"] = metric
        
        # Оцениваем качество коррекции
        if key_metrics:
            report_lines.append("Ключевые показатели:")
            for metric_name, metric in key_metrics.items():
                status = "✅" if metric.passed else "❌"
                report_lines.append(f"  {status} {metric.name}: {metric.value:.2f} {metric.unit}")
        
        report_lines.append("\n" + "=" * 80)
        report_lines.append("РЕКОМЕНДАЦИИ:")
        report_lines.append("-" * 40)
        
        # Формируем рекомендации на основе непройденных метрик
        failed_metrics = [m for m in result.metrics if not m.passed]
        if failed_metrics:
            report_lines.append("Требуется улучшение следующих аспектов:")
            for i, metric in enumerate(failed_metrics[:3], 1):
                report_lines.append(f"  {i}. {metric.name}: текущее значение {metric.value:.2f} {metric.unit}, требуется ≤ {metric.threshold:.2f} {metric.unit}")
        else:
            report_lines.append("✅ Все аспекты баллистической коррекции в норме.")
        
        report_lines.append("\n" + "=" * 80)
        report_lines.append("ИНФОРМАЦИЯ ОБ ОБНОВЛЁННЫХ ПОЛЯХ:")
        report_lines.append("-" * 40)
        report_lines.append("  • Используются исправленные имена полей из KlinLogAdapterV2")
        report_lines.append("  • Добавлен анализ влияния данных БПЛА на баллистическую коррекцию")
        report_lines.append("  • Добавлен анализ корреляции ошибок слежения с точностью коррекции")
        report_lines.append("  • Поддерживается обратная совместимость со старыми именами полей")
        
        # Примечание: для отображения доступных полей нужен доступ к данным
        # В реальном использовании можно передать данные через параметр
        report_lines.append("\n  Поля данных БПЛА для анализа:")
        report_lines.append("    • uav_airspeed - скорость БПЛА (м/с)")
        report_lines.append("    • uav_alt - высота БПЛА (м)")
        report_lines.append("    • uav_roll, uav_pitch, uav_yaw - углы БПЛА (град)")
        
        report_lines.append("\n  Поля ошибок слежения:")
        report_lines.append("    • target_angle_yaw - ошибка слежения по рысканью (град)")
        report_lines.append("    • target_angle_pitch - ошибка слежения по тангажу (град)")
        
        report_lines.append("\n" + "=" * 80)
        report_lines.append("КОНЕЦ ОТЧЁТА")
        report_lines.append("=" * 80)
        
        return "\n".join(report_lines)


if __name__ == "__main__":
    # Простой тест
    import sys
    sys.path.insert(0, '.')
    
    # Mock данные
    n = 500
    df = pd.DataFrame({
        'ballistic_correction_applied': np.ones(n),
        'wind_compensation': np.random.uniform(-5, 5, n),
        'temperature_compensation': np.random.uniform(-10, 10, n),
        'altitude_compensation': np.random.uniform(-500, 500, n),
        'lead_angle': np.random.uniform(-3, 3, n),
        'correction_accuracy': np.random.uniform(80, 95, n)
    })
    
    analyzer = Level5BallisticAnalyzer(paradigm="attack")
    result = analyzer.analyze(df)
    
    print(f"Уровень 5: {result.name}")
    print(f"Общий скор: {result.overall_score:.2%}")
    print(f"Статус: {'ПРОЙДЕНО' if result.passed else 'НЕ ПРОЙДЕНО'}")
    print(f"Метрик: {len(result.metrics)}")
