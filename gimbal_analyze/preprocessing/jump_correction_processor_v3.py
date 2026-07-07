#!/usr/bin/env python3
"""
Улучшенный процессор коррекции скачков с поддержкой угловых мер.
"""
import pandas as pd
import numpy as np
import logging
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass

from gimbal_analyze.analysis.jump_detector_v2 import JumpDetectorV2, FieldClassification
from gimbal_analyze.preprocessing.scaling_utils import scale_dataframe, unscale_dataframe

logger = logging.getLogger(__name__)

@dataclass
class CorrectionResult:
    """Результат коррекции для одного поля."""
    field: str
    classification: FieldClassification
    num_jumps: int
    num_wraps: int
    correction_applied: bool
    improvement_ratio: float  # отношение улучшения непрерывности
    error: Optional[str] = None

class JumpCorrectionProcessorV3:
    """
    Улучшенный процессор коррекции скачков.
    """
    
    def __init__(self,
                 apply_scaling: bool = True,
                 min_improvement_ratio: float = 0.05,
                 max_corrected_range_deg: float = 10000.0,
                 min_wraps_for_force_correction: int = 10):
        """
        Args:
            apply_scaling: применять масштабирование перед анализом
            min_improvement_ratio: минимальное улучшение непрерывности для применения коррекции (по умолчанию 5%)
            max_corrected_range_deg: максимальный допустимый диапазон в градусах после коррекции
            min_wraps_for_force_correction: минимальное количество переполнений для принудительной коррекции
        """
        self.apply_scaling = apply_scaling
        self.min_improvement_ratio = min_improvement_ratio
        self.max_corrected_range_deg = max_corrected_range_deg
        self.min_wraps_for_force_correction = min_wraps_for_force_correction
        
        self.detector = JumpDetectorV2(
            jump_threshold_multiplier=5.0,
            wrap_tolerance=0.1,
            min_jump_magnitude_ratio=0.2
        )
    
    def _compute_continuity_metric(self, series: pd.Series) -> float:
        """Метрика непрерывности: средняя абсолютная разность."""
        diff = np.abs(np.diff(series.dropna().values))
        if len(diff) == 0:
            return 0.0
        return np.mean(diff)
    
    def _evaluate_correction(self, original: pd.Series, corrected: pd.Series, classification: FieldClassification) -> Dict:
        """Оценка коррекции."""
        orig_metric = self._compute_continuity_metric(original)
        corr_metric = self._compute_continuity_metric(corrected)
        
        if orig_metric == 0:
            improvement_ratio = 0.0
        else:
            improvement_ratio = (orig_metric - corr_metric) / orig_metric
        
        # Проверка физических пределов
        if classification.type.startswith('angle'):
            if classification.type == 'angle_millidegrees':
                corrected_deg = corrected.dropna().values * 0.001
            else:
                corrected_deg = corrected.dropna().values
        else:
            # Сырые значения: преобразуем в градусы
            corrected_deg = corrected.dropna().values * classification.scaling_factor
        
        if len(corrected_deg) > 0:
            range_deg = np.max(corrected_deg) - np.min(corrected_deg)
            within_limits = range_deg <= self.max_corrected_range_deg
        else:
            within_limits = True
        
        is_acceptable = improvement_ratio >= self.min_improvement_ratio and within_limits
        
        return {
            'improvement_ratio': improvement_ratio,
            'within_limits': within_limits,
            'is_acceptable': is_acceptable,
            'orig_metric': orig_metric,
            'corr_metric': corr_metric
        }
    
    def _correct_field(self, series: pd.Series) -> Tuple[pd.Series, CorrectionResult]:
        """Коррекция одного поля."""
        result = CorrectionResult(
            field=series.name,
            classification=None,
            num_jumps=0,
            num_wraps=0,
            correction_applied=False,
            improvement_ratio=0.0
        )
        
        try:
            # Анализ поля
            analysis = self.detector.analyze_field(series)
            classification = analysis['classification']
            result.classification = classification
            result.num_jumps = analysis['jumps']['num_jumps']
            result.num_wraps = analysis['wrap']['count']
            wrap_valid = analysis['wrap'].get('valid', True)
            
            # Если переполнение обнаружено и коррекция применена детектором
            if analysis['correction_applied']:
                corrected_series = analysis['corrected_series']
                
                # Оценка коррекции
                evaluation = self._evaluate_correction(series, corrected_series, classification)
                result.improvement_ratio = evaluation['improvement_ratio']
                
                # Принудительная коррекция, если много переполнений И переполнения валидны
                force_correction = (result.num_wraps >= self.min_wraps_for_force_correction) and wrap_valid
                
                if evaluation['is_acceptable'] or force_correction:
                    if force_correction and not evaluation['is_acceptable']:
                        logger.info(f"Поле {series.name}: принудительная коррекция из-за {result.num_wraps} переполнений (улучшение {result.improvement_ratio:.2%})")
                    result.correction_applied = True
                    return corrected_series, result
                else:
                    # Коррекция не улучшила данные
                    logger.debug(f"Коррекция поля {series.name} не улучшила непрерывность (improvement={result.improvement_ratio:.2%})")
                    return series, result
            else:
                # Нет переполнения или детектор не применил коррекцию
                # Проверим, можно ли применить принудительную коррекцию (если переполнения валидны)
                if result.num_wraps >= self.min_wraps_for_force_correction and wrap_valid:
                    # Попробуем применить коррекцию вручную
                    logger.info(f"Поле {series.name}: попытка принудительной коррекции (детектор не применил)")
                    # Используем детектор для коррекции вручную
                    corrected_series = self.detector.correct_wrap_around(series, classification, analysis['wrap'])
                    evaluation = self._evaluate_correction(series, corrected_series, classification)
                    result.improvement_ratio = evaluation['improvement_ratio']
                    if evaluation['is_acceptable']:
                        result.correction_applied = True
                        return corrected_series, result
                
                return series, result
                
        except Exception as e:
            logger.error(f"Ошибка коррекции поля {series.name}: {e}")
            result.error = str(e)
            return series, result
    
    def process(self, df: pd.DataFrame, fields: Optional[List[str]] = None) -> Tuple[pd.DataFrame, Dict]:
        """
        Обработка DataFrame.
        
        Returns:
            (скорректированный_DataFrame, отчёт)
        """
        df_processed = df.copy()
        
        # Применяем масштабирование, если требуется
        if self.apply_scaling:
            logger.info("Применение масштабирования к данным")
            df_scaled = scale_dataframe(df_processed)
        else:
            df_scaled = df_processed
        
        if fields is None:
            fields = df_scaled.columns.tolist()
        
        # Коррекция каждого поля
        correction_results = []
        corrected_fields = []
        
        for field in fields:
            if field not in df_scaled.columns:
                continue
            
            series = df_scaled[field]
            corrected_series, result = self._correct_field(series)
            
            correction_results.append(result)
            
            if result.correction_applied:
                df_processed[field] = corrected_series
                corrected_fields.append(field)
                logger.info(f"Поле {field}: коррекция применена, улучшение {result.improvement_ratio:.2%}")
            else:
                if result.num_wraps > 0:
                    logger.debug(f"Поле {field}: обнаружено {result.num_wraps} переполнений, но коррекция не применена")
        
        # Обратное масштабирование, если применяли
        if self.apply_scaling:
            df_processed = unscale_dataframe(df_processed)
        
        # Формируем сводный отчёт
        summary = {
            'total_fields': len(fields),
            'corrected_fields': len(corrected_fields),
            'corrected_field_names': corrected_fields,
            'total_wraps_detected': sum(r.num_wraps for r in correction_results),
            'total_jumps_detected': sum(r.num_jumps for r in correction_results),
            'field_results': [r.__dict__ for r in correction_results]
        }
        
        logger.info(f"Коррекция завершена. Скорректировано полей: {summary['corrected_fields']}")
        
        return df_processed, summary
    
    def process_with_detailed_report(self, df: pd.DataFrame, fields: Optional[List[str]] = None) -> Dict:
        """
        Обработка с детальным отчётом, включающим графики.
        """
        import matplotlib.pyplot as plt
        import os
        
        df_corrected, summary = self.process(df, fields)
        
        # Создаём директорию для графиков
        plot_dir = 'jump_correction_plots'
        os.makedirs(plot_dir, exist_ok=True)
        
        # Генерируем графики для скорректированных полей
        for field in summary['corrected_field_names']:
            if field not in df.columns:
                continue
            
            fig, axes = plt.subplots(2, 1, figsize=(10, 6))
            
            # Исходный и скорректированный ряд
            axes[0].plot(df.index, df[field].values, label='Исходный', alpha=0.7, linewidth=0.5)
            axes[0].plot(df_corrected.index, df_corrected[field].values, label='Скорректированный', alpha=0.7, linewidth=0.5)
            axes[0].set_title(f'Поле: {field}')
            axes[0].legend()
            axes[0].grid(True, alpha=0.3)
            
            # Разности
            diff_orig = np.abs(np.diff(df[field].dropna().values, prepend=df[field].dropna().values[0]))
            diff_corr = np.abs(np.diff(df_corrected[field].dropna().values, prepend=df_corrected[field].dropna().values[0]))
            
            axes[1].plot(range(len(diff_orig)), diff_orig, label='|Δ| исходный', alpha=0.7, linewidth=0.5)
            axes[1].plot(range(len(diff_corr)), diff_corr, label='|Δ| скорректированный', alpha=0.7, linewidth=0.5)
            axes[1].set_title('Абсолютные разности')
            axes[1].legend()
            axes[1].grid(True, alpha=0.3)
            
            plt.tight_layout()
            plot_path = os.path.join(plot_dir, f'{field.replace("/", "_")}.png')
            plt.savefig(plot_path, dpi=150)
            plt.close()
        
        summary['plot_directory'] = plot_dir
        return {
            'corrected_dataframe': df_corrected,
            'summary': summary
        }


if __name__ == "__main__":
    # Тестирование
    import sys
    logging.basicConfig(level=logging.INFO)
    
    # Создаём тестовые данные
    np.random.seed(42)
    n = 1000
    df_test = pd.DataFrame({
        'time': np.linspace(0, 10, n),
        'IMU_ANGLE_YAW': np.sin(np.linspace(0, 20, n)) * 10000 + np.random.normal(0, 100, n),
        'GYRO_DATA_ROLL': np.cos(np.linspace(0, 15, n)) * 5000 + np.random.normal(0, 50, n),
        'TARGET_ANGLE_PITCH': np.sin(np.linspace(0, 25, n)) * 20000 + np.random.normal(0, 200, n),
        'some_other_field': np.random.randn(n) * 100
    })
    
    # Добавляем переполнения
    df_test.loc[300:, 'IMU_ANGLE_YAW'] += 65536
    df_test.loc[600:, 'IMU_ANGLE_YAW'] += 65536
    df_test.loc[400:, 'TARGET_ANGLE_PITCH'] += 360000
    
    # Обработка
    processor = JumpCorrectionProcessorV3(apply_scaling=True)
    df_corrected, summary = processor.process(df_test)
    
    print(f"Обработано полей: {summary['total_fields']}")
    print(f"Скорректировано полей: {summary['corrected_fields']}")
    print(f"Обнаружено переполнений: {summary['total_wraps_detected']}")
    print(f"Скорректированные поля: {summary['corrected_field_names']}")
    
    # Детальный отчёт с графиками
    if len(summary['corrected_field_names']) > 0:
        print("\nГенерация детального отчёта...")
        result = processor.process_with_detailed_report(df_test)
        print(f"Графики сохранены в {result['summary']['plot_directory']}")