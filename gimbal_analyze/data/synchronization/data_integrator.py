"""
Интегратор нескольких источников данных для синхронизации и объединения логов.
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Any, Optional, Tuple
import logging
from datetime import datetime

from .time_normalizer import TimeNormalizer
from .field_mapper_v3 import FieldMapperV3 as FieldMapper

logger = logging.getLogger(__name__)


class DataIntegrator:
    """Интегратор для синхронизации и объединения данных из нескольких источников."""
    
    def __init__(self, 
                 time_alignment_method: str = "intersection",
                 target_frequency: float = 10.0,
                 interpolation_method: str = "linear"):
        """
        Инициализация интегратора.
        
        Args:
            time_alignment_method: Метод выравнивания времени ("intersection", "union")
            target_frequency: Целевая частота дискретизации (Гц)
            interpolation_method: Метод интерполяции ("linear", "nearest", "cubic")
        """
        self.time_normalizer = TimeNormalizer()
        self.field_mapper = FieldMapper()
        
        self.time_alignment_method = time_alignment_method
        self.target_frequency = target_frequency
        self.interpolation_method = interpolation_method
        
        self.processed_sources = {}
        self.integration_statistics = {}
        
    def integrate_sources(self,
                         dataframes: Dict[str, pd.DataFrame],
                         source_priority: Optional[List[str]] = None,
                         source_reference_times: Optional[Dict[str, float]] = None) -> pd.DataFrame:
        """
        Интеграция данных из нескольких источников.
        
        Args:
            dataframes: Словарь {имя_источника: DataFrame}
            source_priority: Порядок приоритета источников
            source_reference_times: Опорные времена для каждого источника (секунды с 1970).
                Если не задано, будет использовано автоматическое определение.
            
        Returns:
            Объединённый и синхронизированный DataFrame
        """
        if not dataframes:
            logger.warning("Нет данных для интеграции")
            return pd.DataFrame()
        
        logger.info(f"Начало интеграции {len(dataframes)} источников")
        
        # Сохраняем исходные данные
        self.original_dataframes = dataframes.copy()
        
        # 1. Нормализация временных меток
        logger.info("1. Нормализация временных меток...")
        normalized_dfs = {}
        for name, df in dataframes.items():
            if len(df) == 0:
                logger.warning(f"Пустой DataFrame для {name}")
                continue
            
            # Получаем опорное время для этого источника (если задано)
            reference_time = None
            if source_reference_times and name in source_reference_times:
                reference_time = source_reference_times[name]
                logger.info(f"  Используется заданное опорное время для {name}: {reference_time}")
            
            normalized_df = self.time_normalizer.normalize_timestamps(
                df, target_format="relative", reference_time=reference_time
            )
            normalized_dfs[name] = normalized_df
            logger.info(f"  {name}: нормализовано {len(normalized_df)} записей")
        
        if not normalized_dfs:
            logger.error("Нет данных после нормализации времени")
            return pd.DataFrame()
        
        # 2. Выравнивание временных диапазонов
        logger.info("2. Выравнивание временных диапазонов...")
        aligned_dfs = self.time_normalizer.align_time_ranges(
            normalized_dfs, method=self.time_alignment_method
        )
        
        for name, df in aligned_dfs.items():
            logger.info(f"  {name}: выровнено {len(df)} записей")
        
        if not aligned_dfs:
            logger.error("Нет данных после выравнивания времени")
            return pd.DataFrame()
        
        # 3. Ресемплинг к общей частоте
        logger.info(f"3. Ресемплинг к частоте {self.target_frequency} Гц...")
        resampled_dfs = self.time_normalizer.resample_to_common_frequency(
            aligned_dfs,
            target_frequency=self.target_frequency,
            method=self.interpolation_method
        )
        
        for name, df in resampled_dfs.items():
            logger.info(f"  {name}: ресемплировано {len(df)} записей")
        
        # 4. Маппинг полей к стандартным именам
        logger.info("4. Маппинг полей к стандартным именам...")
        mapped_dfs = {}
        for name, df in resampled_dfs.items():
            mapped_df = self.field_mapper.map_fields(df)
            mapped_dfs[name] = mapped_df
            logger.info(f"  {name}: {len(df.columns)} -> {len(mapped_df.columns)} полей")
        
        # 5. Объединение данных
        logger.info("5. Объединение данных...")
        if source_priority is None:
            source_priority = list(mapped_dfs.keys())
        
        unified_df = self.field_mapper.create_unified_dataframe(
            mapped_dfs, priority_order=source_priority, already_mapped=True
        )
        
        # 6. Сохранение статистики
        self._save_integration_statistics(dataframes, normalized_dfs,
                                         aligned_dfs, resampled_dfs,
                                         mapped_dfs, unified_df)
        
        logger.info(f"Интеграция завершена: {len(unified_df)} записей, "
                   f"{len(unified_df.columns)} полей")
        
        return unified_df
    
    def _save_integration_statistics(self, 
                                    original_dfs: Dict[str, pd.DataFrame],
                                    normalized_dfs: Dict[str, pd.DataFrame],
                                    aligned_dfs: Dict[str, pd.DataFrame],
                                    resampled_dfs: Dict[str, pd.DataFrame],
                                    mapped_dfs: Dict[str, pd.DataFrame],
                                    unified_df: pd.DataFrame):
        """Сохранение статистики интеграции."""
        self.integration_statistics = {
            'timestamp': datetime.now().isoformat(),
            'sources_count': len(original_dfs),
            'time_normalization': self.time_normalizer.get_statistics(),
            'final_result': {
                'records_count': len(unified_df),
                'fields_count': len(unified_df.columns),
                'time_range': {
                    'min': float(unified_df['timestamp'].min()) if len(unified_df) > 0 else 0,
                    'max': float(unified_df['timestamp'].max()) if len(unified_df) > 0 else 0,
                    'duration': float(unified_df['timestamp'].max() - unified_df['timestamp'].min()) 
                               if len(unified_df) > 1 else 0
                }
            },
            'source_details': {}
        }
        
        # Детали по каждому источнику
        for name in original_dfs.keys():
            source_stats = {
                'original_records': len(original_dfs.get(name, pd.DataFrame())),
                'original_fields': len(original_dfs.get(name, pd.DataFrame()).columns),
                'normalized_records': len(normalized_dfs.get(name, pd.DataFrame())),
                'aligned_records': len(aligned_dfs.get(name, pd.DataFrame())),
                'resampled_records': len(resampled_dfs.get(name, pd.DataFrame())),
                'mapped_fields': len(mapped_dfs.get(name, pd.DataFrame()).columns),
                'source_type': self.field_mapper.detect_source_type(
                    list(original_dfs.get(name, pd.DataFrame()).columns)
                )
            }
            self.integration_statistics['source_details'][name] = source_stats
    
    def get_integration_report(self) -> str:
        """Генерация отчёта об интеграции."""
        report_lines = []
        
        report_lines.append("=" * 80)
        report_lines.append("ОТЧЁТ ОБ ИНТЕГРАЦИИ ДАННЫХ")
        report_lines.append(f"Время: {self.integration_statistics.get('timestamp', 'N/A')}")
        report_lines.append(f"Источников: {self.integration_statistics.get('sources_count', 0)}")
        report_lines.append("=" * 80)
        
        # Сводка
        final_result = self.integration_statistics.get('final_result', {})
        report_lines.append("\n📊 СВОДКА РЕЗУЛЬТАТОВ:")
        report_lines.append("-" * 40)
        report_lines.append(f"Записей: {final_result.get('records_count', 0)}")
        report_lines.append(f"Полей: {final_result.get('fields_count', 0)}")
        
        time_range = final_result.get('time_range', {})
        if time_range:
            report_lines.append(f"Диапазон времени: {time_range.get('min', 0):.1f} - "
                              f"{time_range.get('max', 0):.1f} сек")
            report_lines.append(f"Длительность: {time_range.get('duration', 0):.1f} сек")
            if time_range.get('duration', 0) > 0:
                report_lines.append(f"Частота: {final_result.get('records_count', 0) / time_range.get('duration', 1):.1f} Гц")
        
        # Детали по источникам
        report_lines.append("\n📈 ДЕТАЛИ ПО ИСТОЧНИКАМ:")
        report_lines.append("-" * 40)
        
        source_details = self.integration_statistics.get('source_details', {})
        for name, stats in source_details.items():
            report_lines.append(f"\n{name.upper()}:")
            report_lines.append(f"  Тип: {stats.get('source_type', 'unknown')}")
            report_lines.append(f"  Исходные данные: {stats.get('original_records', 0)} зап., "
                              f"{stats.get('original_fields', 0)} пол.")
            report_lines.append(f"  После нормализации: {stats.get('normalized_records', 0)} зап.")
            report_lines.append(f"  После выравнивания: {stats.get('aligned_records', 0)} зап.")
            report_lines.append(f"  После ресемплинга: {stats.get('resampled_records', 0)} зап.")
            report_lines.append(f"  Стандартных полей: {stats.get('mapped_fields', 0)}")
        
        # Форматы времени
        time_stats = self.integration_statistics.get('time_normalization', {})
        if time_stats.get('detected_formats'):
            report_lines.append("\n⏰ ФОРМАТЫ ВРЕМЕНИ:")
            report_lines.append("-" * 40)
            for fmt, count in time_stats['detected_formats'].items():
                report_lines.append(f"  {fmt}: {count} источник(ов)")
        
        # Доступные поля
        if hasattr(self, 'original_dataframes'):
            report_lines.append("\n" + "=" * 80)
            report_lines.append("МАППИНГ ПОЛЕЙ:")
            report_lines.append("-" * 40)
            
            mapping_report = self.field_mapper.generate_mapping_report(self.original_dataframes)
            # Добавляем только часть отчёта о маппинге
            mapping_lines = mapping_report.split('\n')
            report_lines.extend(mapping_lines[:min(20, len(mapping_lines))])
            if len(mapping_lines) > 20:
                report_lines.append("  ... (полный отчёт доступен через field_mapper)")
        
        # Рекомендации
        report_lines.append("\n" + "=" * 80)
        report_lines.append("РЕКОМЕНДАЦИИ:")
        report_lines.append("-" * 40)
        
        total_records = final_result.get('records_count', 0)
        if total_records == 0:
            report_lines.append("⚠️  Нет данных после интеграции")
            report_lines.append("   Проверьте исходные данные и временные диапазоны")
        elif total_records < 100:
            report_lines.append("⚠️  Мало данных для анализа")
            report_lines.append("   Рекомендуется использовать более длинные записи")
        else:
            report_lines.append("✅ Данные готовы для анализа")
            report_lines.append("   Можно использовать AnalysisIntegrator для комплексного анализа")
        
        report_lines.append("\n" + "=" * 80)
        report_lines.append("КОНЕЦ ОТЧЁТА")
        report_lines.append("=" * 80)
        
        return "\n".join(report_lines)
    
    def export_integrated_data(self, 
                              unified_df: pd.DataFrame,
                              format: str = "dataframe") -> Any:
        """
        Экспорт интегрированных данных в различных форматах.
        
        Args:
            unified_df: Объединённый DataFrame
            format: Формат экспорта ("dataframe", "dict", "csv", "json")
            
        Returns:
            Данные в запрошенном формате
        """
        if format == "dataframe":
            return unified_df
        elif format == "dict":
            return {
                'data': unified_df.to_dict('records'),
                'columns': list(unified_df.columns),
                'statistics': self.integration_statistics
            }
        elif format == "csv":
            return unified_df.to_csv(index=False)
        elif format == "json":
            return unified_df.to_json(orient='records', date_format='iso')
        else:
            raise ValueError(f"Неизвестный формат: {format}")
    
    def analyze_data_quality(self, unified_df: pd.DataFrame) -> Dict[str, Any]:
        """
        Анализ качества интегрированных данных.
        
        Args:
            unified_df: Объединённый DataFrame
            
        Returns:
            Словарь с метриками качества
        """
        if len(unified_df) == 0:
            return {"error": "Нет данных для анализа"}
        
        quality_metrics = {
            'total_records': len(unified_df),
            'total_fields': len(unified_df.columns),
            'timestamp_stats': {},
            'field_coverage': {},
            'data_completeness': {}
        }
        
        # Статистика по времени
        if 'timestamp' in unified_df.columns:
            timestamps = unified_df['timestamp']
            quality_metrics['timestamp_stats'] = {
                'min': float(timestamps.min()),
                'max': float(timestamps.max()),
                'duration': float(timestamps.max() - timestamps.min()),
                'mean_interval': float(np.mean(np.diff(timestamps.values))) if len(timestamps) > 1 else 0,
                'std_interval': float(np.std(np.diff(timestamps.values))) if len(timestamps) > 1 else 0
            }
        
        # Покрытие полей
        for column in unified_df.columns:
            if column == 'timestamp':
                continue
            
            non_null_count = unified_df[column].notna().sum()
            total_count = len(unified_df)
            coverage = non_null_count / total_count if total_count > 0 else 0
            
            quality_metrics['field_coverage'][column] = {
                'non_null_count': int(non_null_count),
                'total_count': total_count,
                'coverage': float(coverage),
                'data_type': str(unified_df[column].dtype)
            }
        
        # Общая полнота данных
        total_cells = len(unified_df) * (len(unified_df.columns) - 1)  # исключаем timestamp
        non_null_cells = sum(metrics['non_null_count'] 
                           for metrics in quality_metrics['field_coverage'].values())
        
        quality_metrics['data_completeness'] = {
            'total_cells': total_cells,
            'non_null_cells': non_null_cells,
            'completeness_rate': non_null_cells / total_cells if total_cells > 0 else 0
        }
        
        return quality_metrics


# Утилитарные функции для удобства использования

def integrate_multiple_logs(filepaths: Dict[str, str],
                          time_alignment_method: str = "intersection",
                          target_frequency: float = 10.0) -> pd.DataFrame:
    """
    Интеграция нескольких логов из файлов.
    
    Args:
        filepaths: Словарь {имя: путь_к_файлу}
        time_alignment_method: Метод выравнивания времени
        target_frequency: Целевая частота дискретизации
        
    Returns:
        Объединённый DataFrame
    """
    from gimbal_analyze.data.adapters.base_adapter import DataAdapterFactory
    import os
    
    logger.info(f"Интеграция {len(filepaths)} логов из файлов")
    
    # Загружаем данные из файлов
    dataframes = {}
    for name, filepath in filepaths.items():
        if not os.path.exists(filepath):
            logger.warning(f"Файл не найден: {filepath}")
            continue
        
        try:
            adapter = DataAdapterFactory.create_adapter(filepath)
            df = adapter.load(filepath)
            dataframes[name] = df
            logger.info(f"Загружен {name}: {len(df)} записей")
        except Exception as e:
            logger.error(f"Ошибка загрузки {filepath}: {e}")
    
    if not dataframes:
        logger.error("Не удалось загрузить ни один файл")
        return pd.DataFrame()
    
    # Интегрируем данные
    integrator = DataIntegrator(
        time_alignment_method=time_alignment_method,
        target_frequency=target_frequency
    )
    
    unified_df = integrator.integrate_sources(dataframes)
    
    # Генерируем отчёт
    report = integrator.get_integration_report()
    logger.info(f"Отчёт об интеграции:\n{report}")
    
    return unified_df


if __name__ == "__main__":
    # Пример использования
    import sys
    sys.path.insert(0, '.')
    
    print("Тестирование интегратора данных")
    print("=" * 60)
    
    # Тестовые данные
    test_files = {
        'simplebgc': 'test_logs/GimbalStatus_29.log',
        'ardupilot_bin': 'test_logs/4 01.08.2025 12-10-48.bin',
        'ardupilot_tlog': 'test_logs/2025-08-01 12-10-15.tlog'
    }
    
    try:
        unified_df = integrate_multiple_logs(
            test_files,
            time_alignment_method="intersection",
            target_frequency=10.0
        )
        
        print(f"\nРезультат интеграции:")
        print(f"  Записей: {len(unified_df)}")
        print(f"  Полей: {len(unified_df.columns)}")
        
        if len(unified_df) > 0:
            print(f"\nПервые 5 записей:")
            print(unified_df.head())
            
            print(f"\nДоступные поля:")
            for col in unified_df.columns:
                non_null = unified_df[col].notna().sum()
                print(f"  {col}: {non_null}/{len(unified_df)} заполнено")
        
        print("\n✅ Тестирование завершено успешно")
        
    except Exception as e:
        print(f"\n❌ Ошибка при тестировании: {e}")
        import traceback
        traceback.print_exc()