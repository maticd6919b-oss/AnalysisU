"""
Детектор доступности и пригодности данных для анализа ReducedAnalyze.

Определяет, какие поля данных доступны для каждого уровня анализа L1-L6,
вычисляет коэффициент полноты, качество, сводную пригодность и рекомендацию
по выбору режима анализа.
"""

import pandas as pd
from typing import Dict, List, Set, Any
import logging

logger = logging.getLogger(__name__)


class DataAvailabilityDetector:
    """Детектор доступных данных для анализа."""
    
    # Поля, которые особенно важны для оценки пригодности данных
    CRITICAL_CONTRACT_FIELDS = ['timestamp', 'att_state', 'trs_state']
    
    # Стандартные поля, требуемые для каждого уровня анализа
    # Обновлено для соответствия метрикам KlinLog и канонической схеме
    REQUIRED_FIELDS = {
        'L1': [
            'imu_angle_roll', 'imu_angle_pitch', 'imu_angle_yaw',
            'sbgc_actual_roll', 'sbgc_actual_pitch', 'sbgc_actual_yaw'
        ],
        'L2': [
            'target_angle_roll', 'target_angle_pitch', 'target_angle_yaw',
            'sbgc_actual_roll', 'sbgc_actual_pitch', 'sbgc_actual_yaw'
        ],
        'L3': [
            'gyro_roll', 'gyro_pitch', 'gyro_yaw',
            'acc_roll', 'acc_pitch', 'acc_yaw'
        ],
        'L4': [
            'pwm_roll', 'pwm_pitch', 'pwm_yaw',
            'forcing_sum', 'forcing_prop', 'forcing_diff'
        ],
        'L5': [
            'att_state', 'trs_state',
            'uav_airspeed', 'uav_alt'
        ],
        'L6': [
            'uav_roll', 'uav_pitch', 'uav_yaw',
            'uav_airspeed', 'uav_alt'
        ]
    }
    
    # Опциональные поля, которые улучшают анализ, но не обязательны
    OPTIONAL_FIELDS = {
        'L1': ['timestamp', 'flight_mode', 'battery_voltage'],
        'L2': ['timestamp', 'flight_mode', 'airspeed'],
        'L3': ['timestamp', 'temperature', 'humidity'],
        'L4': ['timestamp', 'camera_fps', 'exposure_time'],
        'L5': ['timestamp', 'altitude', 'wind_speed'],
        'L6': ['timestamp', 'gps_lat', 'gps_lon']
    }
    
    def __init__(self, coverage_threshold: float = 0.7, quality_threshold: float = 0.3):
        """
        Инициализация детектора.
        
        Args:
            coverage_threshold: Порог полноты полей для возможности анализа (0.0-1.0).
                                По умолчанию 0.7 (70%).
            quality_threshold: Порог качества данных (процент не-NaN значений) для возможности анализа (0.0-1.0).
                               По умолчанию 0.3 (30%).
        """
        self.coverage_threshold = coverage_threshold
        self.quality_threshold = quality_threshold
        self.logger = logger
    
    def detect(self, df: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
        """
        Определение доступных уровней анализа на основе данных в DataFrame.
        
        Args:
            df: DataFrame с данными (уже должны быть стандартные имена полей).
        
        Returns:
            Словарь с информацией о доступности для каждого уровня:
            {
                'L1': {
                    'available': bool,          # Есть ли какие-либо поля уровня
                    'coverage': float,          # Коэффициент полноты (0.0-1.0)
                    'can_analyze': bool,        # Можно ли выполнить анализ (порог покрытия)
                    'available_fields': List[str],  # Доступные поля
                    'missing_fields': List[str],    # Отсутствующие поля
                    'optional_available': List[str], # Доступные опциональные поля
                    'optional_missing': List[str],   # Отсутствующие опциональные поля
                },
                ...
            }
        """
        if df is None or df.empty:
            self.logger.warning("DataFrame пуст или None")
            return self._empty_result()
        
        working_df = df.copy()
        if working_df.columns.duplicated().any():
            duplicated = list(working_df.columns[working_df.columns.duplicated()].unique())
            self.logger.warning(
                "Найдены дублирующиеся столбцы при оценке доступности данных: %s. Оставляем первое вхождение.",
                duplicated,
            )
            working_df = working_df.loc[:, ~working_df.columns.duplicated(keep='first')].copy()
        
        available_fields = set(working_df.columns)
        result = {}
        
        for level, required_fields in self.REQUIRED_FIELDS.items():
            optional_fields = self.OPTIONAL_FIELDS.get(level, [])
            
            # Определение доступных обязательных полей
            available_required = [f for f in required_fields if f in available_fields]
            missing_required = [f for f in required_fields if f not in available_fields]
            
            # Определение доступных опциональных полей
            available_optional = [f for f in optional_fields if f in available_fields]
            missing_optional = [f for f in optional_fields if f not in available_fields]

            def _column_quality(frame: pd.DataFrame, column_name: str) -> float:
                column = frame.loc[:, column_name]
                if isinstance(column, pd.DataFrame):
                    column = column.iloc[:, 0]
                total = len(frame)
                if total <= 0:
                    return 0.0
                not_null = column.notna().sum()
                quality = not_null / total
                try:
                    return float(quality)
                except Exception:
                    return 0.0

            # Анализ качества данных (процент заполненности)
            field_quality = {}
            all_fields_to_check = available_required + available_optional
            for field in all_fields_to_check:
                if field in working_df.columns:
                    field_quality[field] = round(_column_quality(working_df, field), 3)

            # Среднее качество по обязательным полям
            required_field_quality = {}
            for field in available_required:
                if field in working_df.columns:
                    required_field_quality[field] = round(_column_quality(working_df, field), 3)
            
            average_quality = sum(required_field_quality.values()) / len(required_field_quality) if required_field_quality else 0.0

            # Вычисление коэффициента полноты (наличие полей)
            coverage = len(available_required) / len(required_fields) if required_fields else 0.0

            critical_available = [f for f in self.CRITICAL_CONTRACT_FIELDS if f in available_fields]
            critical_missing = [f for f in self.CRITICAL_CONTRACT_FIELDS if f not in available_fields]

            # Определение возможности анализа
            # Уровень можно анализировать, если:
            # 1. Есть достаточное количество полей (coverage >= threshold)
            # 2. Качество данных достаточно (average_quality >= quality_threshold)
            # 3. Есть хотя бы одно поле (available_required не пуст)
            
            # Для KlinLog мы делаем проверку более гибкой:
            # если есть хотя бы 20% полей и качество > 10%, считаем уровень частично доступным
            has_sufficient_coverage = coverage >= self.coverage_threshold
            has_sufficient_quality = average_quality >= self.quality_threshold
            has_any_fields = len(available_required) > 0
            
            can_analyze = (has_sufficient_coverage and has_sufficient_quality) or (coverage >= 0.2 and average_quality >= 0.1)

            suitability_score = self._calculate_suitability_score(
                coverage=coverage,
                quality=average_quality,
                critical_available_count=len(critical_available),
                critical_total=len(self.CRITICAL_CONTRACT_FIELDS),
                has_any_fields=has_any_fields,
            )

            suitability_label = self._classify_suitability(suitability_score)
            result[level] = {
                'available': has_any_fields,
                'coverage': round(coverage, 3),
                'quality': round(average_quality, 3),
                'can_analyze': can_analyze,
                'suitability_score': round(suitability_score, 3),
                'suitability_label': suitability_label,
                'analysis_recommendation': suitability_label,
                'available_fields': available_required,
                'missing_fields': missing_required,
                'critical_available': critical_available,
                'critical_missing': critical_missing,
                'optional_available': available_optional,
                'optional_missing': missing_optional,
                'total_required': len(required_fields),
                'total_optional': len(optional_fields),
                'field_quality': required_field_quality,
            }
        
        self._log_detection_result(result)
        return result
    
    def _empty_result(self) -> Dict[str, Dict[str, Any]]:
        """Возвращает пустой результат для всех уровней."""
        result = {}
        for level in self.REQUIRED_FIELDS.keys():
            result[level] = {
                'available': False,
                'coverage': 0.0,
                'quality': 0.0,
                'can_analyze': False,
                'available_fields': [],
                'missing_fields': self.REQUIRED_FIELDS[level],
                'optional_available': [],
                'optional_missing': self.OPTIONAL_FIELDS.get(level, []),
                'total_required': len(self.REQUIRED_FIELDS[level]),
                'total_optional': len(self.OPTIONAL_FIELDS.get(level, [])),
                'field_quality': {},
            }
        return result
    
    def _calculate_suitability_score(
        self,
        coverage: float,
        quality: float,
        critical_available_count: int,
        critical_total: int,
        has_any_fields: bool,
    ) -> float:
        """Вычисляет сводную пригодность уровня к анализу."""
        if not has_any_fields:
            return 0.0

        coverage_weight = 0.35
        quality_weight = 0.35
        critical_weight = 0.30
        critical_ratio = critical_available_count / critical_total if critical_total > 0 else 0.0
        score = (
            max(0.0, min(1.0, coverage)) * coverage_weight
            + max(0.0, min(1.0, quality)) * quality_weight
            + max(0.0, min(1.0, critical_ratio)) * critical_weight
        )
        return max(0.0, min(1.0, score))

    def _classify_suitability(self, score: float) -> str:
        """Присваивает текстовую категорию пригодности."""
        if score >= 0.8:
            return 'good'
        if score >= 0.5:
            return 'warning'
        return 'poor'

    def _log_detection_result(self, result: Dict[str, Dict[str, Any]]) -> None:
        """Логирование результатов детекции."""
        for level, info in result.items():
            if info['can_analyze']:
                self.logger.info(
                    f"Уровень {level}: доступен для анализа (покрытие {info['coverage']*100:.1f}%, качество {info['quality']*100:.1f}%). "
                    f"Доступно полей: {len(info['available_fields'])}/{info['total_required']}"
                )
            elif info['available']:
                # Определяем причину недоступности
                reasons = []
                if info['coverage'] < self.coverage_threshold:
                    reasons.append(f"покрытие {info['coverage']*100:.1f}% < {self.coverage_threshold*100:.0f}%")
                if info['quality'] < self.quality_threshold:
                    reasons.append(f"качество {info['quality']*100:.1f}% < {self.quality_threshold*100:.0f}%")
                
                reason_str = ", ".join(reasons) if reasons else "неизвестная причина"
                
                self.logger.warning(
                    f"Уровень {level}: недостаточно данных для анализа ({reason_str}). "
                    f"Отсутствуют поля: {info['missing_fields'][:3]}{'...' if len(info['missing_fields']) > 3 else ''}"
                )
            else:
                self.logger.warning(
                    f"Уровень {level}: данные отсутствуют полностью"
                )
    
    def get_available_levels(self, df: pd.DataFrame) -> List[str]:
        """
        Возвращает список уровней, доступных для анализа.
        
        Args:
            df: DataFrame с данными.
        
        Returns:
            Список идентификаторов уровней (например, ['L1', 'L2', 'L3']).
        """
        detection = self.detect(df)
        return [level for level, info in detection.items() if info['can_analyze']]
    
    def get_summary(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Возвращает сводную информацию о доступности данных.
        
        Args:
            df: DataFrame с данными.
        
        Returns:
            Словарь со сводной информацией.
        """
        detection = self.detect(df)
        
        total_levels = len(detection)
        available_levels = sum(1 for info in detection.values() if info['can_analyze'])
        partially_available = sum(1 for info in detection.values() if info['available'] and not info['can_analyze'])
        unavailable_levels = total_levels - available_levels - partially_available
        
        # Среднее покрытие по уровням
        avg_coverage = sum(info['coverage'] for info in detection.values()) / total_levels if total_levels > 0 else 0.0
        avg_quality = sum(info['quality'] for info in detection.values()) / total_levels if total_levels > 0 else 0.0
        avg_suitability = sum(info.get('suitability_score', 0.0) for info in detection.values()) / total_levels if total_levels > 0 else 0.0
        
        # Общее количество доступных полей
        total_required_fields = sum(info['total_required'] for info in detection.values())
        total_available_fields = sum(len(info['available_fields']) for info in detection.values())
        critical_missing = sorted({field for info in detection.values() for field in info.get('critical_missing', [])})
        
        suitability_label = self._classify_suitability(avg_suitability)
        critical_available = sorted({field for info in detection.values() for field in info.get('critical_available', [])})
        analysis_recommendation = (
            'full' if avg_suitability >= 0.8
            else 'restricted' if avg_suitability >= 0.5
            else 'reduced'
        )

        return {
            'total_levels': total_levels,
            'available_levels': available_levels,
            'partially_available_levels': partially_available,
            'unavailable_levels': unavailable_levels,
            'average_coverage': round(avg_coverage, 3),
            'average_quality': round(avg_quality, 3),
            'average_suitability': round(avg_suitability, 3),
            'suitability_label': suitability_label,
            'analysis_recommendation': analysis_recommendation,
            'critical_missing_fields': critical_missing,
            'critical_available_fields': critical_available,
            'total_required_fields': total_required_fields,
            'total_available_fields': total_available_fields,
            'field_coverage_percent': round(total_available_fields / total_required_fields * 100, 1) if total_required_fields > 0 else 0.0,
            'detection_details': detection,
        }


# Утилитарная функция для быстрого использования
def detect_data_availability(df: pd.DataFrame, coverage_threshold: float = 0.7, quality_threshold: float = 0.3) -> Dict[str, Dict[str, Any]]:
    """
    Быстрое определение доступности данных.
    
    Args:
        df: DataFrame с данными.
        coverage_threshold: Порог полноты полей.
        quality_threshold: Порог качества данных.
    
    Returns:
        Результат детекции.
    """
    detector = DataAvailabilityDetector(coverage_threshold=coverage_threshold, quality_threshold=quality_threshold)
    return detector.detect(df)