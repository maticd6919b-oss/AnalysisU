"""
Калькулятор доверенности метрик (Confidence Calculator).

Реализует систему оценки доверенности результатов анализа согласно ТЗ v3.1 Part7.
Доверенность вычисляется на основе:
1. Наличия требуемых полей в логе
2. Качества данных (выбросы, пропуски)
3. Количества атак (N >= 30 для high, 10-29 для medium, <10 для low)
4. Реконструкции данных (если поля отсутствуют)

Поддерживает propagation доверенности через цепочку вычислений.
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Any, Optional, Union, Set, Tuple
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class ConfidenceLevel(Enum):
    """Уровни доверенности."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    VERY_LOW = "very_low"
    
    @classmethod
    def from_string(cls, level_str: str) -> 'ConfidenceLevel':
        """Преобразование строки в уровень доверенности."""
        level_str = level_str.lower().strip()
        for level in cls:
            if level.value == level_str:
                return level
        return cls.LOW
    
    def to_numeric(self) -> float:
        """Преобразование уровня доверенности в числовое значение (0-1)."""
        mapping = {
            ConfidenceLevel.HIGH: 1.0,
            ConfidenceLevel.MEDIUM: 0.7,
            ConfidenceLevel.LOW: 0.4,
            ConfidenceLevel.VERY_LOW: 0.1,
        }
        return mapping.get(self, 0.4)
    
    def __str__(self) -> str:
        return self.value


class ConfidenceComponent:
    """Компонент доверенности с весом и значением."""
    
    def __init__(self, name: str, value: ConfidenceLevel, weight: float = 1.0):
        """
        Args:
            name: Название компонента (например, 'field_presence', 'data_quality')
            value: Уровень доверенности компонента
            weight: Вес компонента в общей оценке (по умолчанию 1.0)
        """
        self.name = name
        self.value = value
        self.weight = weight
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'name': self.name,
            'value': self.value.value,
            'weight': self.weight,
            'numeric_value': self.value.to_numeric()
        }


class ConfidenceResult:
    """Результат вычисления доверенности для метрики или группы метрик."""
    
    def __init__(self, 
                 metric_name: str,
                 confidence_level: ConfidenceLevel,
                 components: List[ConfidenceComponent],
                 required_fields: List[str] = None,
                 missing_fields: List[str] = None,
                 data_quality_issues: List[str] = None):
        """
        Args:
            metric_name: Название метрики или группы
            confidence_level: Итоговый уровень доверенности
            components: Список компонентов доверенности
            required_fields: Список обязательных полей для вычисления метрики
            missing_fields: Список отсутствующих полей
            data_quality_issues: Список проблем с качеством данных
        """
        self.metric_name = metric_name
        self.confidence_level = confidence_level
        self.components = components
        self.required_fields = required_fields or []
        self.missing_fields = missing_fields or []
        self.data_quality_issues = data_quality_issues or []
    
    @property
    def numeric_confidence(self) -> float:
        """Числовое значение доверенности (0-1)."""
        return self.confidence_level.to_numeric()
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'metric_name': self.metric_name,
            'confidence_level': self.confidence_level.value,
            'numeric_confidence': self.numeric_confidence,
            'components': [c.to_dict() for c in self.components],
            'required_fields': self.required_fields,
            'missing_fields': self.missing_fields,
            'data_quality_issues': self.data_quality_issues
        }
    
    def __str__(self) -> str:
        return f"{self.metric_name}: {self.confidence_level.value} ({self.numeric_confidence:.1%})"


class ConfidenceCalculator:
    """Калькулятор доверенности метрик."""
    
    def __init__(self, 
                 paradigm: str = "attack",
                 field_weights: Optional[Dict[str, float]] = None,
                 min_attacks_for_high: int = 30,
                 min_attacks_for_medium: int = 10):
        """
        Args:
            paradigm: Парадигма анализа ("tracking" или "attack")
            field_weights: Веса полей для вычисления доверенности наличия полей
            min_attacks_for_high: Минимальное количество атак для high confidence
            min_attacks_for_medium: Минимальное количество атак для medium confidence
        """
        self.paradigm = paradigm
        self.field_weights = field_weights or self._get_default_field_weights()
        self.min_attacks_for_high = min_attacks_for_high
        self.min_attacks_for_medium = min_attacks_for_medium
        
        # Конфигурация обязательных полей для каждого уровня анализа
        self.required_fields_by_level = self._get_required_fields_by_level()
        
        # Конфигурация метрик и их зависимостей от полей
        self.metric_dependencies = self._get_metric_dependencies()
    
    def _get_default_field_weights(self) -> Dict[str, float]:
        """Получение весов по умолчанию для полей."""
        # Критические поля имеют вес 2.0, важные - 1.5, остальные - 1.0
        return {
            # Критические поля для L1/L2
            'timestamp': 2.0,
            'tracker_offset_x': 2.0,
            'tracker_offset_y': 2.0,
            'tracker_state': 2.0,
            'target_angle_yaw': 2.0,
            'target_angle_pitch': 2.0,
            'IMU_ANGLE_ROLL': 2.0,
            'IMU_ANGLE_PITCH': 2.0,
            'IMU_ANGLE_YAW': 2.0,
            'GYRO_DATA_ROLL': 2.0,
            'GYRO_DATA_PITCH': 2.0,
            'GYRO_DATA_YAW': 2.0,
            # Важные поля для ПИД
            'u_p': 1.5,
            'u_i': 1.5,
            'u_d': 1.5,
            # Поля форсинга
            'forcing_feedforward': 1.5,
            'forcing_disturbance': 1.5,
            'forcing_adaptation': 1.5,
            # Остальные поля
            'default': 1.0
        }
    
    def _get_required_fields_by_level(self) -> Dict[int, List[str]]:
        """Получение обязательных полей для каждого уровня анализа."""
        # Базовые обязательные поля согласно ТЗ v3.1 Part4
        base_fields = [
            'timestamp',
            'tracker_offset_x', 'tracker_offset_y',
            'tracker_state', 'isTrack',
            'target_angle_yaw', 'target_angle_pitch',
            'IMU_ANGLE_ROLL', 'IMU_ANGLE_PITCH', 'IMU_ANGLE_YAW',
            'GYRO_DATA_ROLL', 'GYRO_DATA_PITCH', 'GYRO_DATA_YAW'
        ]
        
        return {
            1: base_fields + ['u_p', 'u_i', 'u_d'],  # L1: САУ + ПИД компоненты
            2: base_fields + ['PWM_ROLL', 'PWM_PITCH', 'PWM_YAW'],  # L2: Управление
            3: base_fields + ['u_p', 'u_i', 'u_d', 'forcing_feedforward', 'forcing_disturbance', 'forcing_adaptation'],  # L3: Граничные режимы
            4: base_fields + ['tracking_status', 'target_x', 'target_y'],  # L4: Терминальное наведение
            5: base_fields + ['ballistic_correction_x', 'ballistic_correction_y'],  # L5: Баллистическая коррекция
            6: base_fields + ['CEP', 'P_hit', 'attack_score']  # L6: Боевая готовность
        }
    
    def _get_metric_dependencies(self) -> Dict[str, List[str]]:
        """Получение зависимостей метрик от полей."""
        # Пример зависимостей для ключевых метрик
        return {
            # L1 метрики
            'error_yaw_rms': ['target_angle_yaw', 'IMU_ANGLE_YAW'],
            'error_pitch_rms': ['target_angle_pitch', 'IMU_ANGLE_PITCH'],
            'forcing_balance': ['forcing_feedforward', 'forcing_disturbance', 'forcing_adaptation'],
            
            # L2 метрики
            'pwm_saturation_events': ['PWM_ROLL', 'PWM_PITCH', 'PWM_YAW'],
            'control_bandwidth': ['GYRO_DATA_ROLL', 'GYRO_DATA_PITCH', 'GYRO_DATA_YAW'],
            
            # L3 метрики
            'max_los_rate': ['target_angle_yaw', 'target_angle_pitch', 'timestamp'],
            'gimbal_saturation_events': ['IMU_ANGLE_ROLL', 'IMU_ANGLE_PITCH', 'IMU_ANGLE_YAW'],
            
            # L4 метрики
            'terminal_accuracy': ['target_x', 'target_y', 'tracking_status'],
            
            # L5 метрики
            'ballistic_correction_efficiency': ['ballistic_correction_x', 'ballistic_correction_y'],
            
            # L6 метрики
            'CEP': ['target_x', 'target_y', 'tracking_status'],
            'P_hit': ['CEP', 'target_x', 'target_y'],
            'attack_score': ['CEP', 'P_hit', 'error_yaw_rms', 'error_pitch_rms']
        }
    
    def calculate_field_presence_confidence(self, 
                                          available_fields: Set[str], 
                                          required_fields: List[str]) -> ConfidenceComponent:
        """
        Вычисление доверенности на основе наличия обязательных полей.
        
        Args:
            available_fields: Множество доступных полей в данных
            required_fields: Список обязательных полей
            
        Returns:
            Компонент доверенности для наличия полей
        """
        if not required_fields:
            return ConfidenceComponent('field_presence', ConfidenceLevel.HIGH, weight=0.3)
        
        # Проверяем наличие каждого обязательного поля
        missing_fields = [field for field in required_fields if field not in available_fields]
        present_fields = [field for field in required_fields if field in available_fields]
        
        # Вычисляем взвешенный скор наличия полей
        total_weight = 0.0
        present_weight = 0.0
        
        for field in required_fields:
            weight = self.field_weights.get(field, self.field_weights.get('default', 1.0))
            total_weight += weight
            if field in available_fields:
                present_weight += weight
        
        if total_weight == 0:
            presence_score = 1.0
        else:
            presence_score = present_weight / total_weight
        
        # Определяем уровень доверенности на основе скора
        if presence_score >= 0.9:
            level = ConfidenceLevel.HIGH
        elif presence_score >= 0.7:
            level = ConfidenceLevel.MEDIUM
        elif presence_score >= 0.5:
            level = ConfidenceLevel.LOW
        else:
            level = ConfidenceLevel.VERY_LOW
        
        component = ConfidenceComponent('field_presence', level, weight=0.3)
        # Сохраняем дополнительную информацию в атрибутах
        component.missing_fields = missing_fields
        component.present_fields = present_fields
        component.presence_score = presence_score
        
        return component
    
    def calculate_data_quality_confidence(self, 
                                        data: pd.DataFrame, 
                                        fields: List[str]) -> ConfidenceComponent:
        """
        Вычисление доверенности на основе качества данных.
        
        Args:
            data: DataFrame с данными
            fields: Список полей для проверки качества
            
        Returns:
            Компонент доверенности для качества данных
        """
        if data.empty or not fields:
            return ConfidenceComponent('data_quality', ConfidenceLevel.LOW, weight=0.3)
        
        quality_issues = []
        quality_scores = []
        
        for field in fields:
            if field not in data.columns:
                quality_issues.append(f"Поле {field} отсутствует")
                quality_scores.append(0.0)
                continue
            
            series = data[field]
            
            # Проверка на пропуски
            missing_ratio = series.isna().sum() / len(series)
            if missing_ratio > 0.3:
                quality_issues.append(f"Высокий процент пропусков в {field}: {missing_ratio:.1%}")
            
            # Проверка на выбросы (используем межквартильный размах)
            if series.dtype in [np.float64, np.int64]:
                Q1 = series.quantile(0.25)
                Q3 = series.quantile(0.75)
                IQR = Q3 - Q1
                if IQR > 0:
                    outliers = ((series < (Q1 - 1.5 * IQR)) | (series > (Q3 + 1.5 * IQR))).sum()
                    outlier_ratio = outliers / len(series)
                    if outlier_ratio > 0.1:
                        quality_issues.append(f"Высокий процент выбросов в {field}: {outlier_ratio:.1%}")
            
            # Оценка качества поля (1.0 - идеально, 0.0 - плохо)
            field_score = 1.0 - missing_ratio * 0.5  # Штраф за пропуски
            quality_scores.append(field_score)
        
        if not quality_scores:
            overall_quality = 0.5
        else:
            overall_quality = np.mean(quality_scores)
        
        # Определяем уровень доверенности на основе качества
        if overall_quality >= 0.9:
            level = ConfidenceLevel.HIGH
        elif overall_quality >= 0.7:
            level = ConfidenceLevel.MEDIUM
        elif overall_quality >= 0.5:
            level = ConfidenceLevel.LOW
        else:
            level = ConfidenceLevel.VERY_LOW
        
        component = ConfidenceComponent('data_quality', level, weight=0.3)
        component.quality_issues = quality_issues
        component.overall_quality = overall_quality
        
        return component
    
    def calculate_attack_count_confidence(self, 
                                        attack_count: int) -> ConfidenceComponent:
        """
        Вычисление доверенности на основе количества атак.
        
        Args:
            attack_count: Количество атак в данных
            
        Returns:
            Компонент доверенности для количества атак
        """
        if attack_count >= self.min_attacks_for_high:
            level = ConfidenceLevel.HIGH
        elif attack_count >= self.min_attacks_for_medium:
            level = ConfidenceLevel.MEDIUM
        elif attack_count > 0:
            level = ConfidenceLevel.LOW
        else:
            level = ConfidenceLevel.VERY_LOW
        
        component = ConfidenceComponent('attack_count', level, weight=0.2)
        component.attack_count = attack_count
        
        return component
    
    def calculate_reconstruction_confidence(self, 
                                         reconstructed_fields: List[str]) -> ConfidenceComponent:
        """
        Вычисление доверенности на основе реконструкции данных.
        
        Args:
            reconstructed_fields: Список реконструированных полей
            
        Returns:
            Компонент доверенности для реконструкции
        """
        if not reconstructed_fields:
            return ConfidenceComponent('reconstruction', ConfidenceLevel.HIGH, weight=0.2)
        
        # Чем больше реконструированных полей, тем ниже доверенность
        num_reconstructed = len(reconstructed_fields)
        
        if num_reconstructed == 0:
            level = ConfidenceLevel.HIGH
        elif num_reconstructed <= 2:
            level = ConfidenceLevel.MEDIUM
        elif num_reconstructed <= 5:
            level = ConfidenceLevel.LOW
        else:
            level = ConfidenceLevel.VERY_LOW
        
        component = ConfidenceComponent('reconstruction', level, weight=0.2)
        component.reconstructed_fields = reconstructed_fields
        component.num_reconstructed = num_reconstructed
        
        return component
    
    def calculate_metric_confidence(self,
                                  metric_name: str,
                                  data: pd.DataFrame,
                                  attack_count: int = 0,
                                  reconstructed_fields: List[str] = None) -> ConfidenceResult:
        """
        Вычисление доверенности для конкретной метрики.
        
        Args:
            metric_name: Название метрики
            data: DataFrame с данными
            attack_count: Количество атак в данных
            reconstructed_fields: Список реконструированных полей
            
        Returns:
            Результат вычисления доверенности
        """
        available_fields = set(data.columns)
        required_fields = self.metric_dependencies.get(metric_name, [])
        
        # Вычисляем компоненты доверенности
        components = []
        
        # 1. Доверенность наличия полей
        field_component = self.calculate_field_presence_confidence(available_fields, required_fields)
        components.append(field_component)
        
        # 2. Доверенность качества данных (только для присутствующих полей)
        present_fields = [f for f in required_fields if f in available_fields]
        quality_component = self.calculate_data_quality_confidence(data, present_fields)
        components.append(quality_component)
        
        # 3. Доверенность количества атак
        attack_component = self.calculate_attack_count_confidence(attack_count)
        components.append(attack_component)
        
        # 4. Доверенность реконструкции данных
        reconstruction_component = self.calculate_reconstruction_confidence(reconstructed_fields or [])
        components.append(reconstruction_component)
        
        # Вычисляем итоговый уровень доверенности как взвешенное среднее
        total_weight = sum(c.weight for c in components)
        if total_weight > 0:
            weighted_sum = sum(c.value.to_numeric() * c.weight for c in components)
            numeric_confidence = weighted_sum / total_weight
        else:
            numeric_confidence = 0.5
        
        # Преобразуем числовое значение в уровень доверенности
        if numeric_confidence >= 0.85:
            confidence_level = ConfidenceLevel.HIGH
        elif numeric_confidence >= 0.65:
            confidence_level = ConfidenceLevel.MEDIUM
        elif numeric_confidence >= 0.35:
            confidence_level = ConfidenceLevel.LOW
        else:
            confidence_level = ConfidenceLevel.VERY_LOW
        
        # Определяем отсутствующие поля
        missing_fields = [f for f in required_fields if f not in available_fields]
        
        # Собираем проблемы с качеством данных
        data_quality_issues = []
        if hasattr(quality_component, 'quality_issues'):
            data_quality_issues.extend(quality_component.quality_issues)
        
        return ConfidenceResult(
            metric_name=metric_name,
            confidence_level=confidence_level,
            components=components,
            required_fields=required_fields,
            missing_fields=missing_fields,
            data_quality_issues=data_quality_issues
        )
    
    def calculate_level_confidence(self,
                                 level: int,
                                 data: pd.DataFrame,
                                 attack_count: int = 0,
                                 reconstructed_fields: List[str] = None) -> Dict[str, ConfidenceResult]:
        """
        Вычисление доверенности для всех метрик уровня.
        
        Args:
            level: Номер уровня (1-6)
            data: DataFrame с данными
            attack_count: Количество атак в данных
            reconstructed_fields: Список реконструированных полей
            
        Returns:
            Словарь {metric_name: ConfidenceResult} для всех метрик уровня
        """
        # Получаем метрики для уровня
        level_metrics = self._get_metrics_for_level(level)
        
        results = {}
        for metric_name in level_metrics:
            result = self.calculate_metric_confidence(
                metric_name=metric_name,
                data=data,
                attack_count=attack_count,
                reconstructed_fields=reconstructed_fields
            )
            results[metric_name] = result
        
        return results
    
    def _get_metrics_for_level(self, level: int) -> List[str]:
        """Получение списка метрик для указанного уровня."""
        # Это упрощённая реализация; в реальной системе метрики должны браться из конфигурации
        level_metrics = {
            1: ['error_yaw_rms', 'error_pitch_rms', 'forcing_balance', 'tracking_stability'],
            2: ['pwm_saturation_events', 'control_bandwidth', 'pid_performance'],
            3: ['max_los_rate', 'gimbal_saturation_events', 'vibration_peaks'],
            4: ['terminal_accuracy', 'tracking_latency', 'forcing_contribution'],
            5: ['ballistic_correction_efficiency', 'adaptation_rate', 'correction_accuracy'],
            6: ['CEP', 'P_hit', 'attack_score', 'readiness_index']
        }
        return level_metrics.get(level, [])
    
    def propagate_confidence(self,
                           parent_metric: str,
                           child_metrics: List[str],
                           child_confidences: Dict[str, ConfidenceResult]) -> ConfidenceResult:
        """
        Propagation доверенности через цепочку вычислений.
        
        Args:
            parent_metric: Название родительской метрики
            child_metrics: Список дочерних метрик
            child_confidences: Словарь с доверенностями дочерних метрик
            
        Returns:
            Результат доверенности для родительской метрики
        """
        if not child_metrics:
            return ConfidenceResult(
                metric_name=parent_metric,
                confidence_level=ConfidenceLevel.MEDIUM,
                components=[]
            )
        
        # Собираем компоненты доверенности от дочерних метрик
        all_components = []
        missing_fields = []
        data_quality_issues = []
        
        for child_metric in child_metrics:
            if child_metric in child_confidences:
                child_result = child_confidences[child_metric]
                all_components.extend(child_result.components)
                missing_fields.extend(child_result.missing_fields)
                data_quality_issues.extend(child_result.data_quality_issues)
        
        # Уникализируем списки
        missing_fields = list(set(missing_fields))
        data_quality_issues = list(set(data_quality_issues))
        
        # Вычисляем среднюю числовую доверенность
        child_numeric_confidences = [
            child_confidences[cm].numeric_confidence
            for cm in child_metrics
            if cm in child_confidences
        ]
        
        if child_numeric_confidences:
            avg_confidence = np.mean(child_numeric_confidences)
        else:
            avg_confidence = 0.5
        
        # Определяем уровень доверенности
        if avg_confidence >= 0.85:
            confidence_level = ConfidenceLevel.HIGH
        elif avg_confidence >= 0.65:
            confidence_level = ConfidenceLevel.MEDIUM
        elif avg_confidence >= 0.35:
            confidence_level = ConfidenceLevel.LOW
        else:
            confidence_level = ConfidenceLevel.VERY_LOW
        
        # Создаём компонент для propagation
        propagation_component = ConfidenceComponent(
            name='propagation',
            value=confidence_level,
            weight=0.5
        )
        
        all_components.append(propagation_component)
        
        return ConfidenceResult(
            metric_name=parent_metric,
            confidence_level=confidence_level,
            components=all_components,
            missing_fields=missing_fields,
            data_quality_issues=data_quality_issues
        )
    
    def get_overall_confidence(self,
                              level_confidences: Dict[int, Dict[str, ConfidenceResult]]) -> ConfidenceLevel:
        """
        Получение общей доверенности для всего анализа.
        
        Args:
            level_confidences: Словарь с доверенностями по уровням
            
        Returns:
            Общий уровень доверенности
        """
        if not level_confidences:
            return ConfidenceLevel.LOW
        
        # Собираем все числовые доверенности
        all_numeric_confidences = []
        for level_dict in level_confidences.values():
            for result in level_dict.values():
                all_numeric_confidences.append(result.numeric_confidence)
        
        if not all_numeric_confidences:
            return ConfidenceLevel.LOW
        
        # Вычисляем среднее значение
        avg_confidence = np.mean(all_numeric_confidences)
        
        # Определяем уровень
        if avg_confidence >= 0.85:
            return ConfidenceLevel.HIGH
        elif avg_confidence >= 0.65:
            return ConfidenceLevel.MEDIUM
        elif avg_confidence >= 0.35:
            return ConfidenceLevel.LOW
        else:
            return ConfidenceLevel.VERY_LOW
    
    def generate_confidence_report(self,
                                 level_confidences: Dict[int, Dict[str, ConfidenceResult]]) -> str:
        """
        Генерация отчёта о доверенности.
        
        Args:
            level_confidences: Словарь с доверенностями по уровням
            
        Returns:
            Текстовый отчёт
        """
        report_lines = []
        report_lines.append("=" * 80)
        report_lines.append("ОТЧЁТ О ДОВЕРЕННОСТИ РЕЗУЛЬТАТОВ АНАЛИЗА")
        report_lines.append("=" * 80)
        
        overall_confidence = self.get_overall_confidence(level_confidences)
        report_lines.append(f"\nОбщая доверенность: {overall_confidence.value.upper()} ({overall_confidence.to_numeric():.1%})")
        
        for level in sorted(level_confidences.keys()):
            report_lines.append(f"\nУровень {level}:")
            report_lines.append("-" * 40)
            
            level_results = level_confidences[level]
            for metric_name, result in level_results.items():
                report_lines.append(f"  {metric_name}: {result.confidence_level.value} ({result.numeric_confidence:.1%})")
                
                if result.missing_fields:
                    report_lines.append(f"    Отсутствующие поля: {', '.join(result.missing_fields)}")
                
                if result.data_quality_issues:
                    report_lines.append(f"    Проблемы качества: {result.data_quality_issues[0]}")
                    if len(result.data_quality_issues) > 1:
                        report_lines.append(f"    ... и ещё {len(result.data_quality_issues)-1} проблем")
        
        # Рекомендации по улучшению доверенности
        report_lines.append("\n" + "=" * 80)
        report_lines.append("РЕКОМЕНДАЦИИ ПО УЛУЧШЕНИЮ ДОВЕРЕННОСТИ:")
        report_lines.append("-" * 40)
        
        all_missing_fields = set()
        for level_dict in level_confidences.values():
            for result in level_dict.values():
                all_missing_fields.update(result.missing_fields)
        
        if all_missing_fields:
            report_lines.append("1. Добавьте логирование следующих полей:")
            for field in sorted(all_missing_fields)[:5]:  # Показываем первые 5
                report_lines.append(f"   - {field}")
            if len(all_missing_fields) > 5:
                report_lines.append(f"   ... и ещё {len(all_missing_fields)-5} полей")
        
        report_lines.append("2. Увеличьте количество атак для статистической значимости")
        report_lines.append("3. Проверьте качество данных (выбросы, пропуски)")
        
        report_lines.append("\n" + "=" * 80)
        report_lines.append("КОНЕЦ ОТЧЁТА")
        report_lines.append("=" * 80)
        
        return "\n".join(report_lines)
