"""
Процессор предобработки данных с компенсацией скачков.
Интегрируется в GUI и анализ.
"""
import pandas as pd
import numpy as np
import logging
from typing import Dict, List, Optional, Tuple

from ..analysis.jump_detector import JumpDetector, detect_and_correct_jumps

logger = logging.getLogger(__name__)

class JumpCorrectionProcessor:
    """
    Процессор для коррекции скачков в данных лога Klin.
    """
    
    def __init__(self, threshold_factor: float = 10.0, min_jump_ratio: float = 0.01):
        """
        Args:
            threshold_factor: множитель медианной разности для определения скачка.
            min_jump_ratio: минимальная доля скачков для классификации поля как подверженного переполнению.
        """
        self.detector = JumpDetector(threshold_factor=threshold_factor, min_jump_ratio=min_jump_ratio)
        self.results = {}
    
    def process_dataframe(self, df: pd.DataFrame, fields: Optional[List[str]] = None) -> pd.DataFrame:
        """
        Обработка DataFrame с коррекцией скачков.
        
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
        
        # Применяем детектор и коррекцию
        df_corrected, results = detect_and_correct_jumps(df, fields)
        
        self.results = results
        
        # Логируем статистику
        num_corrected = sum(1 for r in results.values() if r.get('wrap') is not None)
        logger.info(f"Обработка завершена: скорректировано {num_corrected} полей из {len(results)}")
        
        return df_corrected
    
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
            "=== Отчёт по коррекции скачков ===",
            f"Всего полей: {report['total_fields']}",
            f"Скорректировано полей: {report['corrected_fields']}",
            "",
            "Детали по ключевым полям:"
        ]
        
        # Выбираем ключевые поля
        key_fields = ['uav_yaw', 'TARGET_ANGLE_YAW', 'yaw_control_angle', 
                     'pitch_control_angle', 'ground_distance_target', 'tracker_offset_x']
        
        for field in key_fields:
            if field in report['fields']:
                info = report['fields'][field]
                wrap_info = f", wrap={info['wrap_candidate']}" if info['wrap_detected'] else ""
                summary_lines.append(
                    f"  {field}: тип={info['type']}, скачки={info['jump_count']}{wrap_info}"
                )
        
        return "\n".join(summary_lines)


def integrate_with_gui_preprocessing(df: pd.DataFrame) -> Tuple[pd.DataFrame, str]:
    """
    Функция для интеграции с GUI предобработкой.
    
    Args:
        df: исходный DataFrame из адаптера
    
    Returns:
        Корректированный DataFrame и текстовый отчёт.
    """
    processor = JumpCorrectionProcessor()
    df_corrected = processor.process_dataframe(df)
    report = processor.get_correction_summary()
    
    return df_corrected, report


def create_preprocessing_pipeline(df: pd.DataFrame, steps: List[str] = None) -> pd.DataFrame:
    """
    Создание конвейера предобработки с коррекцией скачков.
    
    Args:
        df: исходный DataFrame
        steps: список шагов предобработки (по умолчанию: ['jump_correction'])
    
    Returns:
        Обработанный DataFrame.
    """
    if steps is None:
        steps = ['jump_correction']
    
    df_processed = df.copy()
    
    for step in steps:
        if step == 'jump_correction':
            logger.info("Применение коррекции скачков")
            processor = JumpCorrectionProcessor()
            df_processed = processor.process_dataframe(df_processed)
        elif step == 'normalize':
            # Пример другого шага предобработки
            logger.info("Нормализация данных")
            # Реализация нормализации
        else:
            logger.warning(f"Неизвестный шаг предобработки: {step}")
    
    return df_processed


if __name__ == "__main__":
    # Пример использования
    import sys
    sys.path.insert(0, '.')
    
    # Создаём тестовые данные
    test_df = pd.DataFrame({
        'timestamp': np.arange(0, 1000, 1),
        'angle': np.sin(np.arange(0, 1000, 1) * 0.1) * 180,
        'raw_16bit': np.mod(np.arange(0, 1000, 1), 65536),
        'normal': np.random.randn(1000),
    })
    
    # Добавляем скачки
    test_df.loc[500:, 'angle'] += 360  # Скачок на 360 градусов
    test_df.loc[700:, 'raw_16bit'] += 32768  # Скачок на 32768
    
    print("Исходные данные:")
    print(test_df.head())
    
    # Обработка
    processor = JumpCorrectionProcessor()
    df_corrected = processor.process_dataframe(test_df)
    
    print("\nОбработанные данные:")
    print(df_corrected.head())
    
    # Отчёт
    report = processor.get_correction_summary()
    print("\n" + report)