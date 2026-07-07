"""
Улучшенный процессор коррекции скачков с поддержкой масштабирования.
"""
import pandas as pd
import numpy as np
import logging
from typing import Dict, List, Optional, Tuple

from ..analysis.jump_detector import JumpDetector, detect_and_correct_jumps
from .scaling_utils import scale_dataframe, unscale_dataframe, get_scaled_wrap_value

logger = logging.getLogger(__name__)

class JumpCorrectionProcessorV2:
    """
    Улучшенный процессор для коррекции скачков с масштабированием данных.
    """
    
    def __init__(self, threshold_factor: float = 10.0, min_jump_ratio: float = 0.01,
                 apply_scaling: bool = True):
        """
        Args:
            threshold_factor: множитель медианной разности для определения скачка.
            min_jump_ratio: минимальная доля скачков для классификации поля как подверженного переполнению.
            apply_scaling: применять ли масштабирование перед анализом.
        """
        self.detector = JumpDetector(threshold_factor=threshold_factor, min_jump_ratio=min_jump_ratio)
        self.results = {}
        self.apply_scaling = apply_scaling
    
    def process_dataframe(self, df: pd.DataFrame, fields: Optional[List[str]] = None) -> pd.DataFrame:
        """
        Обработка DataFrame с коррекцией скачков с поддержкой масштабирования.
        
        Args:
            df: исходный DataFrame
            fields: список полей для обработки (если None, обрабатываются все числовые поля)
        
        Returns:
            Обработанный DataFrame с компенсированными скачками.
        """
        if df is None or df.empty:
            logger.warning("Пустой DataFrame, пропускаем обработку")
            return df
        
        logger.info(f"Начало обработки скачков: {len(df)} записей, {len(df.columns)} полей")
        
        # Шаг 1: Масштабирование данных (если включено)
        df_scaled = df.copy()
        scaling_factors = {}
        
        if self.apply_scaling:
            logger.info("Применение масштабирования перед анализом скачков")
            df_scaled = scale_dataframe(df, fields)
            # Сохраняем информацию о масштабировании для каждого поля
            for field in df_scaled.columns:
                from .scaling_utils import get_scaling_factor
                factor = get_scaling_factor(field)
                if factor is not None and factor != 1.0:
                    scaling_factors[field] = factor
        
        # Шаг 2: Обнаружение и коррекция скачков в масштабированных данных
        df_corrected_scaled, results = detect_and_correct_jumps(df_scaled, fields)
        
        # Шаг 3: Обратное масштабирование скорректированных данных
        df_corrected = df_corrected_scaled.copy()
        if self.apply_scaling and scaling_factors:
            logger.info("Обратное масштабирование скорректированных данных")
            df_corrected = unscale_dataframe(df_corrected_scaled, list(scaling_factors.keys()))
        
        self.results = results
        
        # Логируем статистику
        num_corrected = sum(1 for r in results.values() if r.get('wrap') is not None)
        logger.info(f"Обработка завершена: скорректировано {num_corrected} полей из {len(results)}")
        
        # Дополнительная диагностика
        self._log_correction_details(df, df_corrected, results)
        
        return df_corrected
    
    def _log_correction_details(self, df_orig: pd.DataFrame, df_corr: pd.DataFrame, results: Dict):
        """Логирование деталей коррекции."""
        for field, res in results.items():
            if res.get('wrap') is not None:
                orig_std = df_orig[field].std() if field in df_orig.columns else 0
                corr_std = df_corr[field].std() if field in df_corr.columns else 0
                wrap_candidate = res['classification']['wrap_candidate']
                num_wraps = len(res['wrap']['wrap_indices']) if res['wrap'] else 0
                
                logger.info(
                    f"Поле {field}: wrap={wrap_candidate}, скачков={num_wraps}, "
                    f"std до={orig_std:.2f}, после={corr_std:.2f}, изменение={corr_std - orig_std:.2f}"
                )
    
    def get_correction_report(self) -> Dict:
        """
        Получение отчёта о коррекции.
        
        Returns:
            Словарь с детальной информацией по каждому полю.
        """
        report = {
            'total_fields': len(self.results),
            'corrected_fields': 0,
            'fields': {}
        }
        
        for field, res in self.results.items():
            wrap_detected = res.get('wrap') is not None
            if wrap_detected:
                report['corrected_fields'] += 1
            
            report['fields'][field] = {
                'type': res['classification']['type'],
                'wrap_candidate': res['classification']['wrap_candidate'],
                'wrap_detected': wrap_detected,
                'jump_count': res['jumps']['stats'].get('num_jumps', 0) if 'jumps' in res else 0,
                'jump_ratio': res['jumps']['stats'].get('jump_ratio', 0) if 'jumps' in res else 0,
            }
        
        return report
    
    def get_correction_summary(self) -> str:
        """
        Получение текстового сводного отчёта.
        
        Returns:
            Строка с кратким отчётом.
        """
        report = self.get_correction_report()
        
        summary_lines = [
            "=== Отчёт по коррекции скачков (V2 с масштабированием) ===",
            f"Всего полей: {report['total_fields']}",
            f"Скорректировано полей: {report['corrected_fields']}",
            f"Масштабирование: {'включено' if self.apply_scaling else 'выключено'}",
            "",
            "Детали по ключевым полям:"
        ]
        
        # Выбираем ключевые поля
        key_fields = ['IMU_ANGLE_YAW', 'IMU_ANGLE_PITCH', 'IMU_ANGLE_ROLL',
                     'TARGET_ANGLE_YAW', 'TARGET_ANGLE_PITCH', 'TARGET_ANGLE_ROLL',
                     'uav_yaw', 'uav_pitch', 'uav_roll',
                     'yaw_control_angle', 'pitch_control_angle']
        
        for field in key_fields:
            if field in report['fields']:
                info = report['fields'][field]
                wrap_info = f", wrap={info['wrap_candidate']}" if info['wrap_detected'] else ""
                summary_lines.append(
                    f"  {field}: тип={info['type']}, скачки={info['jump_count']}{wrap_info}"
                )
        
        return "\n".join(summary_lines)


def integrate_with_gui_preprocessing_v2(df: pd.DataFrame) -> Tuple[pd.DataFrame, str]:
    """
    Функция для интеграции с GUI предобработкой (улучшенная версия).
    
    Args:
        df: исходный DataFrame из адаптера
    
    Returns:
        Корректированный DataFrame и текстовый отчёт.
    """
    processor = JumpCorrectionProcessorV2(apply_scaling=True)
    df_corrected = processor.process_dataframe(df)
    report = processor.get_correction_summary()
    
    return df_corrected, report


if __name__ == "__main__":
    # Пример использования
    import sys
    sys.path.insert(0, '.')
    
    # Создаём тестовые данные
    test_df = pd.DataFrame({
        'timestamp': np.arange(0, 1000, 1),
        'IMU_ANGLE_YAW': np.sin(np.arange(0, 1000, 1) * 0.1) * 30000,  # сырые значения
        'TARGET_ANGLE_YAW': np.mod(np.arange(0, 1000, 1), 360),  # градусы
        'normal': np.random.randn(1000),
    })
    
    # Добавляем скачки
    test_df.loc[500:, 'IMU_ANGLE_YAW'] += 32768  # Скачок на 32768 (wrap-around в сырых единицах)
    
    print("Исходные данные:")
    print(test_df[['IMU_ANGLE_YAW', 'TARGET_ANGLE_YAW']].head())
    
    # Обработка без масштабирования
    processor1 = JumpCorrectionProcessorV2(apply_scaling=False)
    df_corrected1 = processor1.process_dataframe(test_df)
    print("\nБез масштабирования:")
    print(df_corrected1[['IMU_ANGLE_YAW', 'TARGET_ANGLE_YAW']].head())
    
    # Обработка с масштабированием
    processor2 = JumpCorrectionProcessorV2(apply_scaling=True)
    df_corrected2 = processor2.process_dataframe(test_df)
    print("\nС масштабированием:")
    print(df_corrected2[['IMU_ANGLE_YAW', 'TARGET_ANGLE_YAW']].head())
    
    # Отчёт
    report = processor2.get_correction_summary()
    print("\n" + report)