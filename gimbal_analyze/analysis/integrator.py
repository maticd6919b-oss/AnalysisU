"""
Интегратор анализаторов - координация всех уровней анализа с поддержкой диагностики.
Поддержка ReducedAnalyze: адаптивный анализ при неполных данных.
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Any, Optional, Tuple
import logging
from datetime import datetime

from gimbal_analyze.analysis.base_analyzer import AnalysisResult, LevelResult, MetricResult
from gimbal_analyze.analysis.level1 import Level1Analyzer
from gimbal_analyze.analysis.level2 import Level2ControlAnalyzer
from gimbal_analyze.analysis.level3 import Level3BoundaryAnalyzer
from gimbal_analyze.analysis.level4 import Level4TrackingAnalyzer
from gimbal_analyze.analysis.level5 import Level5BallisticAnalyzer
from gimbal_analyze.analysis.level6 import Level6AttackReadinessAnalyzer
from gimbal_analyze.analysis.metric_engine import MetricEngine
from gimbal_analyze.analysis.attack_segmenter import AttackSegmenter
from gimbal_analyze.analysis.tracking_segmenter import TrackingSegmenter

# Импорт процессора KlinLog
try:
    from gimbal_analyze.data.adapters.klin_log_data_processor import KlinLogDataProcessor
    KLINLOG_PROCESSOR_AVAILABLE = True
except ImportError as e:
    KLINLOG_PROCESSOR_AVAILABLE = False
    logger = logging.getLogger(__name__)
    logger.warning(f"KlinLogDataProcessor недоступен: {e}. Будет использована стандартная обработка данных.")

# Импорт мапперов полей
try:
    from gimbal_analyze.data.synchronization.field_mapper_v3 import FieldMapperV3
    FIELD_MAPPER_V3_AVAILABLE = True
except ImportError:
    FIELD_MAPPER_V3_AVAILABLE = False

try:
    from gimbal_analyze.config.runtime_config import get_runtime_config
    RUNTIME_CONFIG_AVAILABLE = True
except ImportError:
    RUNTIME_CONFIG_AVAILABLE = False

# KlinLogFieldMapper удалён — используется только FieldMapperV3
KLINLOG_FIELD_MAPPER_AVAILABLE = False

# Импорт адаптивных анализаторов
try:
    from gimbal_analyze.analysis.adaptive_analyzer import (
        create_adaptive_analyzer,
        create_all_adaptive_analyzers
    )
    ADAPTIVE_ANALYZERS_AVAILABLE = True
except ImportError as e:
    ADAPTIVE_ANALYZERS_AVAILABLE = False
    logger = logging.getLogger(__name__)
    logger.warning(f"Адаптивные анализаторы недоступны: {e}. Будет использован стандартный анализ.")

# Импорт компонентов ReducedAnalyze
try:
    from gimbal_analyze.analysis.availability_detector import DataAvailabilityDetector
    from gimbal_analyze.data.synchronization.time_validator import TimeSynchronizationValidator
    from gimbal_analyze.analysis.quality_validator import DataQualityValidator
    REDUCED_ANALYZE_AVAILABLE = True
except ImportError as e:
    REDUCED_ANALYZE_AVAILABLE = False
    logger = logging.getLogger(__name__)
    logger.warning(f"Компоненты ReducedAnalyze недоступны: {e}. Будет использован стандартный анализ.")

# Импорт диагностической системы
try:
    from gimbal_analyze.analysis.diagnostics.diagnostic_integrator import (
        DiagnosticIntegrator, 
        DiagnosticResult,
        run_comprehensive_diagnostics,
        generate_diagnostic_report_from_analysis
    )
    DIAGNOSTICS_AVAILABLE = True
except ImportError:
    DIAGNOSTICS_AVAILABLE = False
    logger = logging.getLogger(__name__)
    logger.warning("Диагностическая система недоступна. Установите все зависимости.")

logger = logging.getLogger(__name__)


class AnalysisIntegrator:
    """Интегратор всех уровней анализа с поддержкой диагностики."""
    
    def __init__(self, paradigm: str = "attack", enable_diagnostics: bool = True,
                 enable_reduced_analyze: bool = True, use_adaptive_analyzers: bool = True,
                 use_klinlog_processor: bool = False,
                 enable_attack_filtering: bool = True, analysis_mode: Optional[str] = None):
        """
        Инициализация интегратора.
        
        Args:
            paradigm: Парадигма анализа ("tracking" или "attack")
            enable_diagnostics: Включить ли диагностическую систему
            enable_reduced_analyze: Включить ли режим ReducedAnalyze (адаптивный анализ при неполных данных)
            use_adaptive_analyzers: Использовать ли адаптивные анализаторы (рекомендуется для reduced режима)
            use_klinlog_processor: Использовать ли KlinLogDataProcessor для улучшения качества данных
            enable_attack_filtering: Включить ли фильтрацию данных по режиму атаки (att_state > 0)
            analysis_mode: Явно зафиксированный режим анализа ('standard' или 'adaptive'), если задан
        """
        self.paradigm = paradigm
        self.enable_diagnostics = enable_diagnostics and DIAGNOSTICS_AVAILABLE
        self.enable_reduced_analyze = enable_reduced_analyze and REDUCED_ANALYZE_AVAILABLE
        self.use_adaptive_analyzers = use_adaptive_analyzers and ADAPTIVE_ANALYZERS_AVAILABLE
        self.use_klinlog_processor = use_klinlog_processor and KLINLOG_PROCESSOR_AVAILABLE
        self.enable_attack_filtering = enable_attack_filtering
        self.attack_segmenter = AttackSegmenter()
        self.tracking_segmenter = TrackingSegmenter()
        self.analysis_mode = self._resolve_analysis_mode(analysis_mode)
        self.metric_engine = MetricEngine()
        
        # Инициализация анализаторов
        self.analyzers = self._initialize_analyzers()
        
        # Инициализация адаптивных анализаторов (если включены и выбран режим adaptive)
        # Freeze: adaptive analyzers сохранены только для availability detection.
        # Основной вычислительный путь — MetricEngine через _enrich_with_metric_engine().
        if self._should_use_adaptive_analyzers():
            self.adaptive_analyzers = create_all_adaptive_analyzers(paradigm)
        else:
            self.adaptive_analyzers = {}
        
        # Инициализация диагностической системы
        if self.enable_diagnostics:
            self.diagnostic_integrator = DiagnosticIntegrator(paradigm=paradigm)
        else:
            self.diagnostic_integrator = None
        
        # Инициализация компонентов ReducedAnalyze
        if self.enable_reduced_analyze:
            self.availability_detector = DataAvailabilityDetector()
            self.time_validator = TimeSynchronizationValidator()
            self.quality_validator = DataQualityValidator()
        else:
            self.availability_detector = None
            self.time_validator = None
            self.quality_validator = None
    
    def _initialize_analyzers(self) -> Dict[str, Any]:
        """
        Инициализация анализаторов.
        
        Returns:
            Словарь анализаторов
        """
        analyzers = {
            'level1': Level1Analyzer(paradigm=self.paradigm),
            'level2': Level2ControlAnalyzer(paradigm=self.paradigm),
            'level3': Level3BoundaryAnalyzer(),
            'level4': Level4TrackingAnalyzer(paradigm=self.paradigm),
            'level5': Level5BallisticAnalyzer(paradigm=self.paradigm),
            'level6': Level6AttackReadinessAnalyzer(paradigm=self.paradigm),
        }
        return analyzers
        
    def detect_available_levels(self, data: pd.DataFrame, force_analyze: bool = False) -> Dict[str, Any]:
        """
        Определение доступных уровней анализа на основе данных.
        
        Args:
            data: DataFrame с данными.
            force_analyze: Если True, игнорировать порог покрытия и включать уровни с любыми доступными данными.
        
        Returns:
            Словарь с информацией о доступности уровней и качестве данных.
        """
        logger.info(f"Определение доступных уровней анализа (force_analyze={force_analyze})")
        logger.debug(f"Размер данных: {len(data)} строк, {len(data.columns)} столбцов")
        
        if not self.enable_reduced_analyze or self.availability_detector is None:
            # Если ReducedAnalyze отключен, считаем все уровни доступными
            logger.info("ReducedAnalyze отключен, все уровни считаются доступными")
            return {
                'available_levels': ['L1', 'L2', 'L3', 'L4', 'L5', 'L6'],
                'data_availability': {},
                'time_synchronization': {'synchronized': True},
                'data_quality': {'overall_quality': 'good'},
                'reduced_mode': False,
            }
        
        # Adaptive analyzers используются только для availability detection,
        # но не для вычисления метрик (унифицировано через MetricEngine в Phase F).
        if self._should_use_adaptive_analyzers() and self.adaptive_analyzers:
            logger.info("Использование адаптивных анализаторов для определения доступности уровней")
            availability = {}
            available_levels = []
            
            # Обновляем конфигурацию анализаторов на основе данных
            try:
                from gimbal_analyze.config.metric_config_selector import update_adaptive_analyzers_with_data
                self.adaptive_analyzers = update_adaptive_analyzers_with_data(self.adaptive_analyzers, data)
                logger.debug("Конфигурация адаптивных анализаторов обновлена")
            except ImportError as e:
                logger.warning(f"Не удалось обновить конфигурацию анализаторов: {e}")
            
            for level, analyzer in self.adaptive_analyzers.items():
                try:
                    can_analyze = analyzer.can_analyze(data, min_coverage=0.3 if not force_analyze else 0.0)
                    coverage = analyzer.get_metric_coverage(data)
                    available_metrics = analyzer.get_available_metrics(data)
                    
                    # Определяем отсутствующие поля
                    all_required_fields = set()
                    for metric_name in analyzer.get_level_metrics():
                        metric_config = analyzer.metric_config.get_metric_config(metric_name)
                        if metric_config:
                            all_required_fields.update(metric_config.get('required_fields', []))
                    
                    available_fields = set(data.columns)
                    missing_fields = list(all_required_fields - available_fields)
                    
                    availability[f'L{level}'] = {
                        'available': len(available_metrics) > 0,
                        'can_analyze': can_analyze,
                        'coverage': coverage,
                        'available_metrics': available_metrics,
                        'missing_fields': missing_fields,
                        'total_metrics': len(analyzer.get_level_metrics())
                    }
                    
                    if can_analyze or force_analyze:
                        available_levels.append(f'L{level}')
                        logger.debug(f"Уровень L{level}: can_analyze={can_analyze}, coverage={coverage:.2%}, доступно метрик: {len(available_metrics)}/{len(analyzer.get_level_metrics())}")
                    else:
                        logger.debug(f"Уровень L{level} недоступен: can_analyze={can_analyze}, coverage={coverage:.2%}, отсутствующие поля: {missing_fields}")
                        
                except Exception as e:
                    logger.warning(f"Ошибка при проверке доступности уровня {level}: {e}")
                    availability[f'L{level}'] = {
                        'available': False,
                        'can_analyze': False,
                        'coverage': 0.0,
                        'available_metrics': [],
                        'missing_fields': [],
                        'total_metrics': 0,
                        'error': str(e)
                    }
            
            # При принудительном анализе включаем ВСЕ уровни, независимо от can_analyze
            if force_analyze:
                available_levels = ['L1', 'L2', 'L3', 'L4', 'L5', 'L6']
                logger.info("Принудительный анализ: все уровни включены")
        else:
            # Используем старый детектор доступности
            logger.info("Использование стандартного детектора доступности")
            # При force_analyze используем нулевые пороги для качества и покрытия
            if force_analyze:
                # Создаем детектор с нулевыми порогами
                detector = DataAvailabilityDetector(coverage_threshold=0.0, quality_threshold=0.0)
                availability = detector.detect(data)
                # При принудительном анализе включаем ВСЕ уровни, независимо от доступности
                available_levels = ['L1', 'L2', 'L3', 'L4', 'L5', 'L6']
                logger.info("Принудительный анализ: все уровни включены (нулевые пороги)")
            else:
                availability = self.availability_detector.detect(data)
                available_levels = [level for level, info in availability.items() if info['can_analyze']]
                logger.debug(f"Доступные уровни по детектору: {available_levels}")
        
        # Проверка временной синхронизации (если несколько источников данных)
        time_sync = {'synchronized': True, 'warnings': []}
        # Здесь можно добавить логику проверки синхронизации, если есть несколько источников
        
        # Проверка качества данных
        quality = self.quality_validator.validate(data)
        availability_summary = self.availability_detector.get_summary(data) if self.availability_detector is not None else {}
        average_suitability = availability_summary.get('average_suitability', 0.0)
        suitability_label = availability_summary.get('suitability_label', 'poor')
        critical_missing_fields = availability_summary.get('critical_missing_fields', [])
        
        if suitability_label == 'poor':
            logger.warning(
                "Сводная пригодность данных низкая: average_suitability=%s, critical_missing=%s",
                f"{average_suitability:.3f}",
                critical_missing_fields[:6],
            )
        elif suitability_label == 'warning':
            logger.info(
                "Сводная пригодность данных требует внимания: average_suitability=%s",
                f"{average_suitability:.3f}",
            )

        if average_suitability >= 0.8:
            analysis_recommendation = 'full'
        elif average_suitability >= 0.5:
            analysis_recommendation = 'restricted'
        else:
            analysis_recommendation = 'reduced'
        
        reduced_mode = len(available_levels) < 6 or analysis_recommendation == 'reduced'
        result = {
            'available_levels': available_levels,
            'data_availability': availability,
            'availability_summary': availability_summary,
            'time_synchronization': time_sync,
            'data_quality': quality,
            'data_suitability': {
                'average_suitability': average_suitability,
                'suitability_label': suitability_label,
                'critical_missing_fields': critical_missing_fields,
                'analysis_recommendation': analysis_recommendation,
            },
            'reduced_mode': reduced_mode,
            'force_analyze': force_analyze,
            'using_adaptive_analyzers': self._should_use_adaptive_analyzers(),
            'analysis_mode': self.analysis_mode,
        }
        
        logger.info(f"Определение доступных уровней завершено. Доступно уровней: {len(available_levels)} из 6")
        logger.debug(f"Результат доступности: {result}")
        
        return result
    
    def _preprocess_data(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        Предварительная обработка данных с разделением ответственности:
        - парсер/адаптер отвечает за нормализацию сырых полей и latch-like сигналов;
        - FieldMapperV3 отвечает за детерминированный маппинг к каноническим именам;
        - интегратор не должен повторно преобразовывать уже канонизированные данные.

        Args:
            data: Исходный DataFrame

        Returns:
            Обработанный DataFrame
        """
        logger.info(f"Начало предобработки данных: {len(data)} строк, {len(data.columns)} столбцов")
        logger.debug(f"Исходные колонки: {list(data.columns)[:20]}")

        processed_data = data.copy()

        def _drop_duplicate_columns(df: pd.DataFrame, stage: str) -> pd.DataFrame:
            """Стабилизирует канонический контракт колонок после маппинга/очистки."""
            if df.columns.duplicated().any():
                duplicated = list(df.columns[df.columns.duplicated()].unique())
                logger.warning(
                    "На этапе %s найдены дублирующиеся столбцы: %s. Оставляем первое вхождение.",
                    stage,
                    duplicated,
                )
                return df.loc[:, ~df.columns.duplicated(keep='first')].copy()
            return df

        def _looks_like_standardized_klinlog(df: pd.DataFrame) -> bool:
            """Определяет, что данные уже приведены к каноническому виду KlinLog."""
            if df.empty:
                return False

            columns = {str(col) for col in df.columns}
            columns_lower = {col.lower() for col in columns}

            raw_markers = (
                'imu_angle_', 'target_angle_', 'gyro_data_', 'acc_data_', 'mag_data_',
                'sau_', '_raw_clean', '_scaled_clean'
            )
            if any(any(marker in col.lower() for marker in raw_markers) for col in columns):
                return False

            canonical_markers = {
                'timestamp', 'att_state', 'trs_status',
                'error_yaw_raw', 'error_pitch_raw', 'target_angle_yaw', 'target_angle_pitch',
                'sbgc_actual_roll', 'sbgc_actual_pitch', 'sbgc_actual_yaw',
                'pwm_roll', 'pwm_pitch', 'pwm_yaw',
                'uav_roll', 'uav_pitch', 'uav_yaw', 'uav_airspeed', 'uav_alt',
                'forcing_sum', 'forcing_proportional', 'forcing_derivative',
                'yaw_control_angle', 'pitch_control_angle', 'roll_control_angle',
            }
            canonical_hits = len(columns_lower.intersection(canonical_markers))
            if 'message_id' in columns_lower:
                return False
            return canonical_hits >= 5

        def _has_klinlog_signals(df: pd.DataFrame) -> bool:
            """Определяет, есть ли в данных признаки KlinLog до нормализации."""
            signal_markers = (
                'imu_angle_', 'target_angle_', 'gyro_data_', 'acc_data_', 'mag_data_',
                'tracker_offset_', 'att_state', 'trs_state', 'message_id', 'message_name',
                'sau_'
            )
            return any(
                any(marker in str(col).lower() for marker in signal_markers)
                for col in df.columns
            )

        # 1. Обработка через KlinLogDataProcessor (если включено)
        if self.use_klinlog_processor:
            try:
                logger.info("Применение KlinLogDataProcessor...")
                processor = KlinLogDataProcessor(processed_data)
                processed_data = processor.get_combined_clean(interpolate=True, fillna_zero=False)
                processed_data = processor.calculate_fields_with_filter(
                    calculate_correlation=True,
                    calculate_los_rate=True,
                    calculate_tracking=True,
                    fill_ballistic=False
                )
                logger.info(
                    "Данные обработаны KlinLogDataProcessor: %s строк, %s столбцов",
                    len(processed_data),
                    len(processed_data.columns),
                )
                processed_data = _drop_duplicate_columns(processed_data, 'KlinLogDataProcessor')
                logger.debug(f"Колонки после KlinLogDataProcessor: {list(processed_data.columns)[:20]}")
            except Exception as e:
                logger.warning(f"Ошибка обработки данных KlinLogDataProcessor: {e}. Используются исходные данные.")

        # 2. Преобразование полей через FieldMapperV3
        try:
            already_standardized = _looks_like_standardized_klinlog(processed_data)
            is_klinlog = _has_klinlog_signals(processed_data)

            if already_standardized:
                logger.info("Данные уже стандартизированы; повторный маппинг не применяется.")
            elif is_klinlog and FIELD_MAPPER_V3_AVAILABLE:
                logger.info("FieldMapperV3 (rename+scale+unmapped)")
                field_mapper = FieldMapperV3()
                processed_data = field_mapper.map_fields(processed_data)
                processed_data = _drop_duplicate_columns(processed_data, 'FieldMapperV3')

            logger.info(f"После маппинга: {len(processed_data)} строк, {len(processed_data.columns)} столбцов")
            logger.debug(f"Колонки: {list(processed_data.columns)[:20]}")

            # Инжекция fov_h/fov_v из hardware_config, если их нет в данных
            self._inject_hardware_fov(processed_data)
        except Exception as e:
            logger.warning(f"Ошибка маппинга при предобработке: {e}. Используются исходные данные.")

        # 3. Семантическая фильтрация по latch-like полям здесь не выполняется.
        # Нормализация att_state / trs_status должна быть сделана на уровне парсера.
        # Для tracking-режима сегментация будет выполняться отдельно по trs_status.
        att_state_cols = [col for col in processed_data.columns if col.lower() == 'att_state']

        if self.paradigm == "tracking":
            logger.info(
                "Режим сопровождения: семантическая фильтрация на этапе preprocess не применяется; "
                "сегментация будет выполнена по trs_status после нормализации."
            )
        elif not self.enable_attack_filtering:
            if att_state_cols:
                for col in att_state_cols:
                    processed_data[col] = 0
                logger.info(
                    "Фильтрация по режиму атаки отключена. "
                    "Установлены нулевые значения в столбцах: %s",
                    att_state_cols
                )
            else:
                logger.info("Фильтрация по режиму атаки отключена. Столбец att_state не найден.")
        else:
            logger.info("Фильтрация по режиму атаки включена (att_state > 0).")

        # 4. Вычисление недостающих полей (трекинг, форсинг, ошибки)
        try:
            logger.info("Вычисление недостающих полей (трекинг, форсинг, ошибки)...")
            from gimbal_analyze.analysis.calculations import calculate_missing_fields
            processed_data = calculate_missing_fields(
                processed_data,
                calculate_correlation=True,
                calculate_los_rate=True,
                calculate_tracking=True,
                fill_ballistic=False,
                calculate_forcing=True,
                add_tracking_fields=True
            )
            processed_data = _drop_duplicate_columns(processed_data, 'calculate_missing_fields')
            logger.info(f"После calculate_missing_fields: {len(processed_data)} строк, {len(processed_data.columns)} столбцов")
            logger.debug(f"Колонки после calculate_missing_fields: {list(processed_data.columns)[:20]}")
        except Exception as e:
            logger.warning(f"Ошибка вычисления недостающих полей: {e}. Используются исходные данные.")

        logger.info(f"Завершение предобработки данных. Итоговый размер: {len(processed_data)} строк, {len(processed_data.columns)} столбцов")
        return processed_data
    
    def analyze_all(self, data: pd.DataFrame, run_diagnostics: bool = True,
                   use_reduced_mode: Optional[bool] = None,
                   force_analyze: bool = False,
                   skip_attack_segmentation: bool = False,
                   skip_preprocessing: bool = False) -> AnalysisResult:
        """
        Выполнение анализа всех уровней с опциональной диагностикой.
        Поддерживает ReducedAnalyze: пропускает уровни, для которых недостаточно данных.
        
        Args:
            data: DataFrame с данными для анализа
            run_diagnostics: Запускать ли диагностику после анализа
            use_reduced_mode: Использовать ли режим ReducedAnalyze (None = автоопределение)
            force_analyze: Принудительно анализировать уровни с недостаточными данными (игнорировать порог покрытия)
            
        Returns:
            AnalysisResult: Результат комплексного анализа
        """
        logger.info(f"Запуск комплексного анализа (парадигма: {self.paradigm}, force_analyze={force_analyze})")
        logger.debug(f"Размер входных данных: {len(data)} строк, {len(data.columns)} столбцов")
        
        # Предварительная обработка данных
        if skip_preprocessing:
            logger.info(
                "Пропускаем повторную предобработку: входной DataFrame уже нормализован и подготовлен для per-episode анализа"
            )
            processed_data = data.copy()
        else:
            processed_data = self._preprocess_data(data)
        data_lineage = self._build_data_lineage(data, processed_data)
        availability_summary: Dict[str, Any] = {}
        data_suitability: Dict[str, Any] = {}
        result = AnalysisResult(paradigm=self.paradigm)
        result.metadata['data_lineage'] = data_lineage
        result.metadata['availability_summary'] = availability_summary
        result.metadata['data_suitability'] = data_suitability
        result.metadata['metric_engine'] = {
            'enabled': True,
            'config_source': 'gimbal_analyze/config/data/metric_config_klinlog.yaml',
            'function_registry': 'safe_ast',
        }
        
        segmenter = None
        episodes = []
        episode_meta_key = None
        aggregation_meta_key = None
        readiness_meta_key = None
        configured_metrics: Dict[int, List[Dict[str, Any]]] = {}
        if self.paradigm == "attack":
            segmenter = self.attack_segmenter
            episode_meta_key = "attack_episodes"
            aggregation_meta_key = "attack_aggregation"
            readiness_meta_key = "attack_readiness"
        elif self.paradigm == "tracking":
            segmenter = self.tracking_segmenter
            episode_meta_key = "tracking_episodes"
            aggregation_meta_key = "tracking_aggregation"
            readiness_meta_key = "tracking_readiness"

        if not skip_attack_segmentation and segmenter is not None:
            episodes = segmenter.segment(processed_data)
            logger.info(
                "%s segmentation completed: %s episodes",
                self.paradigm.capitalize(),
                len(episodes),
            )
            result.metadata[episode_meta_key] = [episode.__dict__ for episode in episodes]

            if len(episodes) > 0:
                logger.info(
                    "Найдено %s эпизодов режима %s, запускаем per-episode анализ",
                    len(episodes),
                    self.paradigm,
                )
                if self.paradigm == "attack":
                    result = self._analyze_attack_episodes(
                        data=processed_data,
                        attack_episodes=episodes,
                        run_diagnostics=run_diagnostics,
                        use_reduced_mode=use_reduced_mode,
                        force_analyze=force_analyze,
                    )
                else:
                    result = self._analyze_episodes(
                        data=processed_data,
                        episodes=episodes,
                        run_diagnostics=run_diagnostics,
                        use_reduced_mode=use_reduced_mode,
                        force_analyze=force_analyze,
                        episode_meta_key=episode_meta_key,
                        aggregation_meta_key=aggregation_meta_key,
                        readiness_meta_key=readiness_meta_key,
                    )
                result.metadata['configured_metrics'] = self.compute_configured_metrics(processed_data)
                return result

            logger.warning(
                "Эпизоды режима %s не найдены, выполняем обычный анализ по полному набору данных",
                self.paradigm,
            )
        
        # Определение режима ReducedAnalyze
        if use_reduced_mode is None:
            use_reduced_mode = self.enable_reduced_analyze
        
        if use_reduced_mode and self.enable_reduced_analyze:
            logger.info(f"Запуск комплексного анализа с ReducedAnalyze (парадигма: {self.paradigm})")
            # Определяем доступные уровни
            detection = self.detect_available_levels(processed_data, force_analyze=force_analyze)
            available_levels = detection['available_levels']
            availability_summary = detection.get('availability_summary', availability_summary)
            data_suitability = detection.get('data_suitability', data_suitability)
            logger.info(f"Доступные уровни анализа: {available_levels}")
            
            # Логируем причины пропуска уровней
            all_levels = ['L1', 'L2', 'L3', 'L4', 'L5', 'L6']
            for level in all_levels:
                if level not in available_levels:
                    info = detection['data_availability'].get(level, {})
                    logger.warning(f"Уровень {level} пропущен детектором. Покрытие: {info.get('coverage', 0.0)}. Отсутствующие поля: {info.get('missing_fields', [])}")

            #available_levels = ['L1', 'L2', 'L3', 'L4', 'L5', 'L6'] # STAN: ПРИНУДИТЕЛЬНО ВКЛЮЧАЕМ ВСЕ уровни для отладки
            
            # Добавляем информацию о reduced режиме в результат
            result = AnalysisResult(paradigm=self.paradigm)
            result.metadata['reduced_analyze'] = True
            result.metadata['data_lineage'] = data_lineage
            result.metadata['availability_summary'] = availability_summary
            result.metadata['data_suitability'] = data_suitability
            result.metadata['available_levels'] = available_levels
            result.metadata['availability_summary'] = availability_summary
            result.metadata['data_suitability'] = data_suitability
            result.metadata['data_availability'] = detection['data_availability']
            result.metadata['data_quality'] = detection['data_quality']
            result.metadata['force_analyze'] = force_analyze
            result.metadata['klinlog_processor_used'] = self.use_klinlog_processor
            result.metadata['analyzed_levels'] = []
            result.metadata['partial_levels'] = []
            result.metadata['full_levels'] = []
            result.metadata['error_levels'] = []
            result.metadata['skipped_levels'] = []
            result.metadata['partial_candidate_levels'] = [
                level for level, info in detection['data_availability'].items()
                if info.get('available') and not info.get('can_analyze')
            ]
        else:
            logger.info(f"Запуск комплексного анализа (парадигма: {self.paradigm})")
            result = AnalysisResult(paradigm=self.paradigm)
            available_levels = ['L1', 'L2', 'L3', 'L4', 'L5', 'L6']  # Все уровни
            if self.availability_detector is not None:
                availability_summary = self.availability_detector.get_summary(processed_data)
                data_suitability = {
                    'average_suitability': availability_summary.get('average_suitability', 0.0),
                    'suitability_label': availability_summary.get('suitability_label', 'poor'),
                    'critical_missing_fields': availability_summary.get('critical_missing_fields', []),
                    'analysis_recommendation': (
                        'full' if availability_summary.get('average_suitability', 0.0) >= 0.8
                        else 'restricted' if availability_summary.get('average_suitability', 0.0) >= 0.5
                        else 'reduced'
                    ),
                }
            result.metadata['data_lineage'] = data_lineage
            result.metadata['availability_summary'] = availability_summary
            result.metadata['data_suitability'] = data_suitability
            result.metadata['klinlog_processor_used'] = self.use_klinlog_processor
            result.metadata['analyzed_levels'] = []
            result.metadata['partial_levels'] = []
            result.metadata['full_levels'] = []
            result.metadata['error_levels'] = []
            result.metadata['skipped_levels'] = []
            result.metadata['partial_candidate_levels'] = []
        
        # Определяем, использовать ли адаптивные анализаторы
        use_adaptive = self._should_use_adaptive_analyzers() and self.adaptive_analyzers
        logger.info(f"Использование адаптивных анализаторов: {use_adaptive} (analysis_mode={self.analysis_mode})")
        
        # Выполнение анализа для каждого доступного уровня и частично доступных уровней
        analyze_levels = list(available_levels)
        if use_reduced_mode and self.enable_reduced_analyze:
            for level in result.metadata.get('partial_candidate_levels', []):
                if level not in analyze_levels:
                    analyze_levels.append(level)
        logger.info(
            f"Начинаем анализ {len(analyze_levels)} уровней "
            f"(full={len(available_levels)}, partial={len(result.metadata.get('partial_candidate_levels', []))})"
        )
        level_results_1_5: List[LevelResult] = []
        for level in analyze_levels:
            try:
                level_num = int(level[1])
                logger.info(f"Анализ уровня {level}...")
                if level_num == 6 and level_results_1_5:
                    level_result = self._analyze_level(6, processed_data,
                                                       level_results=level_results_1_5,
                                                       enrich_me=(self.analysis_mode != "legacy"))
                else:
                    level_result = self._analyze_level(level_num, processed_data,
                                                       enrich_me=(self.analysis_mode != "legacy"))
                    if level_num in range(1, 6):
                        level_results_1_5.append(level_result)
                logger.info(f"Уровень {level} завершён: {level_result.overall_score:.2%}")

                analysis_status = level_result.metadata.get('analysis_status')
                if not analysis_status:
                    analysis_status = 'partial' if level_result.metadata.get('partial_analysis') else 'full'
                result.metadata.setdefault('analyzed_levels', []).append(level)
                if analysis_status == 'partial':
                    result.metadata.setdefault('partial_levels', []).append(level)
                elif analysis_status == 'error':
                    result.metadata.setdefault('error_levels', []).append(level)
                else:
                    result.metadata.setdefault('full_levels', []).append(level)

                result.add_level(level_result)
                
            except Exception as e:
                logger.error(f"Ошибка анализа уровня {level}: {e}")
                error_result = self._create_error_level(int(level[1]), level, str(e))
                result.metadata.setdefault('analyzed_levels', []).append(level)
                result.metadata.setdefault('error_levels', []).append(level)
                result.add_level(error_result)
        
        # Добавление пропущенных уровней (если reduced режим)
        if use_reduced_mode and self.enable_reduced_analyze:
            all_levels = ['L1', 'L2', 'L3', 'L4', 'L5', 'L6']
            skipped_levels = [l for l in all_levels if l not in analyze_levels]
            for level in skipped_levels:
                result.add_skipped_level(
                    level=int(level[1]),
                    name=self._get_level_name(level),
                    reason="Недостаточно данных",
                    missing_fields=detection['data_availability'].get(level, {}).get('missing_fields', [])
                )
                logger.warning(f"Уровень {level} пропущен: недостаточно данных")

        # Протаскиваем L6-контракт в верхний результат, чтобы GUI/отчёт видел
        # именно агрегированный режим и связанные метаданные.
        level6_result = next((level for level in result.levels if level.level == 6), None)
        if level6_result is not None:
            for key in (
                'analysis_mode',
                'attack_aggregation',
                'attack_readiness_aggregation',
                'attack_readiness_rule',
                'l6_episode_aggregation',
                'source_levels',
                'level_overall_scores',
                'overall_score',
                'attack_readiness',
            ):
                if key in level6_result.metadata:
                    result.metadata[key] = level6_result.metadata[key]
            result.metadata['l6_overall_score'] = level6_result.overall_score
            result.metadata['l6_passed'] = level6_result.passed

        # Нормализуем итоговые метаданные перед финализацией результата
        result.metadata.setdefault('data_lineage', data_lineage)
        result.metadata.setdefault('availability_summary', availability_summary)
        result.metadata.setdefault('data_suitability', data_suitability)
        result.metadata.setdefault('metric_engine', {
            'enabled': True,
            'config_source': 'gimbal_analyze/config/data/metric_config_klinlog.yaml',
            'function_registry': 'safe_ast',
        })
        configured_metrics = self.compute_configured_metrics(processed_data)
        result.metadata['configured_metrics'] = configured_metrics
        if self.analysis_mode == 'shadow_compare':
            shadow_compare = self._build_shadow_compare_metadata(result, configured_metrics)
            result.metadata['shadow_compare'] = shadow_compare
            if shadow_compare.get('summary', {}).get('migration_candidates_total', 0) > 0:
                result.metadata['migration_candidates'] = {
                    level_name: level_stats.get('migration_candidates', [])
                    for level_name, level_stats in (shadow_compare.get('levels', {}) or {}).items()
                    if level_stats.get('migration_candidates')
                }

        # Рассчитываем общие метрики
        result.calculate_overall_score()
        result.calculate_attack_readiness()
        
        # Запуск диагностики, если включено
        if run_diagnostics and self.enable_diagnostics:
            try:
                logger.info("Запуск диагностики...")
                diagnostic_result = self.diagnostic_integrator.run_diagnostics(result)
                result.diagnostic_result = diagnostic_result
                logger.info(f"Диагностика завершена. Найдено проблем: {len(diagnostic_result.diagnoses)}")
            except Exception as e:
                logger.error(f"Ошибка диагностики: {e}")
                result.diagnostic_result = None
        
        logger.info(f"Комплексный анализ завершён. Общий скор: {result.overall_score:.2%}, Готовность к атаке: {result.attack_readiness}")
        
        return result

    @staticmethod
    def _inject_hardware_fov(df: pd.DataFrame) -> None:
        """Добавляет fov_h/fov_v из hardware_config, если их нет в данных."""
        if 'fov_h' in df.columns and 'fov_v' in df.columns:
            return
        try:
            from gimbal_analyze.config.hardware_config import get_hardware_config
            hw = get_hardware_config()
            camera = hw.get('hardware', {}).get('camera', {}).get('default', {})
            if 'fov_h' not in df.columns:
                df['fov_h'] = float(camera.get('hfov_deg', 50.0))
            if 'fov_v' not in df.columns:
                df['fov_v'] = float(camera.get('vfov_deg', 40.0))
        except Exception:
            if 'fov_h' not in df.columns:
                df['fov_h'] = 50.0
            if 'fov_v' not in df.columns:
                df['fov_v'] = 40.0

    def _analyze_level(self, level: int, data: pd.DataFrame,
                       enrich_me: bool = True,
                       level_results: Optional[List[LevelResult]] = None) -> LevelResult:
        """
        Анализ указанного уровня с MetricEngine enrichment.

        Args:
            level: Номер уровня (1-6)
            data: DataFrame с данными
            enrich_me: Включить обогащение MetricEngine
            level_results: Для L6 — предвычисленные L1-L5 результаты
        """
        logger.debug(f"Анализ уровня {level}: входные данные {len(data)} строк, {len(data.columns)} столбцов")

        mapped_data = data

        if FIELD_MAPPER_V3_AVAILABLE:
            try:
                if 'message_id' in data.columns:
                    field_mapper = FieldMapperV3()
                    level_str = f'L{level}'
                    mapped_data = field_mapper.map_for_level(level_str, data)
                    logger.debug("Уровень %d: фильтрация V3, строк: %d", level, len(mapped_data))
            except Exception as e:
                logger.warning("Уровень %d: ошибка фильтрации V3: %s", level, e)

        try:
            if level == 1:
                result = self.analyzers['level1'].analyze(mapped_data)
            elif level == 2:
                result = self.analyzers['level2'].analyze(mapped_data)
            elif level == 3:
                result = self.analyzers['level3'].analyze(mapped_data)
            elif level == 4:
                result = self.analyzers['level4'].analyze(mapped_data)
            elif level == 5:
                result = self.analyzers['level5'].analyze(mapped_data)
            elif level == 6:
                result = self.analyzers['level6'].analyze(mapped_data,
                                                          level_results=level_results)
            else:
                raise ValueError(f"Неподдерживаемый уровень: {level}")

            # MetricEngine enrichment: ME primary, legacy fallback
            if enrich_me:
                result = self._enrich_with_metric_engine(level, mapped_data, result)

            logger.debug(f"Уровень {level}: анализ завершён, скор: {result.overall_score:.2%}, метрик: {len(result.metrics)}")
            return result
        except Exception as e:
            logger.error(f"Уровень {level}: ошибка анализа: {e}")
            raise

    def _enrich_with_metric_engine(self, level: int, data: pd.DataFrame,
                                    level_result: LevelResult) -> LevelResult:
        """Обогащает результат уровня метриками MetricEngine (ME primary, legacy fallback).

        ТОЛЬКО заменяет legacy-метрики с тем же metric_id на ME-версии.
        НЕ добавляет новые current-only метрики — они появятся после Phase F полной унификации.
        """
        try:
            me_metrics = self.metric_engine.compute_level(level, data)
        except Exception:
            logger.debug(f"Уровень {level}: MetricEngine enrichment skipped")
            return level_result

        if not me_metrics:
            return level_result

        existing_ids = {getattr(m, 'metric_id', '') for m in level_result.metrics if getattr(m, 'metric_id', '')}
        me_replaced = 0

        for mc in me_metrics:
            if np.isnan(mc.value):
                continue
            mr = mc.to_metric_result()
            mid = mr.metric_id
            if not mid:
                continue

            if mid in existing_ids:
                new_metrics = []
                for m in level_result.metrics:
                    if getattr(m, 'metric_id', '') == mid:
                        new_metrics.append(mr)
                        me_replaced += 1
                    else:
                        new_metrics.append(m)
                level_result.metrics = new_metrics

        if me_replaced:
            level_result.calculate_overall_score()

        return level_result
    
    def _get_level_name(self, level: str) -> str:
        """Возвращает название уровня по его идентификатору."""
        level_names = {
            'L1': 'САУ',
            'L2': 'Управление',
            'L3': 'Динамика',
            'L4': 'Терминальное наведение',
            'L5': 'Баллистическая коррекция',
            'L6': 'Боевая готовность',
        }
        return level_names.get(level, f'Уровень {level}')
    
    def run_diagnostics(self, analysis_result: AnalysisResult):
        """
        Запуск диагностики на основе результатов анализа.
        
        Args:
            analysis_result: Результат комплексного анализа
            
        Returns:
            Результат диагностики или None, если диагностика недоступна
        """
        if not self.enable_diagnostics:
            logger.warning("Диагностическая система отключена или недоступна")
            return None
        
        try:
            return self.diagnostic_integrator.run_diagnostics(analysis_result)
        except Exception as e:
            logger.error(f"Ошибка запуска диагностики: {e}")
            return None
    
    def _dataframe_to_rt_data(self, df: pd.DataFrame) -> Dict[str, Dict[str, np.ndarray]]:
        """Преобразование DataFrame в формат rt_data для совместимости."""
        rt_data = {}
        
        if 'timestamp' not in df.columns:
            # Создаём искусственные временные метки
            timestamps = np.arange(len(df)) * 0.01  # 100 Гц по умолчанию
        else:
            timestamps = df['timestamp'].values
        
        for column in df.columns:
            if column == 'timestamp':
                continue
                
            rt_data[column] = {
                'timestamps': timestamps,
                'values': df[column].values
            }
        
        return rt_data

    def export_results(self, analysis_result: AnalysisResult, format: str = "json"):
        """Экспорт результатов анализа в JSON- или DataFrame-формат."""
        if format == "json":
            return analysis_result.to_dict()
        if format == "dataframe":
            return analysis_result.to_dataframe()
        raise ValueError(f"Unsupported export format: {format}")
    
    def _analyze_episodes(
        self,
        data: pd.DataFrame,
        episodes,
        run_diagnostics: bool = True,
        use_reduced_mode: Optional[bool] = None,
        force_analyze: bool = False,
        episode_meta_key: str = "attack_episodes",
        aggregation_meta_key: str = "attack_aggregation",
        readiness_meta_key: str = "attack_readiness",
    ) -> AnalysisResult:
        """Анализ по отдельным эпизодам с робастной агрегацией."""
        result = AnalysisResult(paradigm=self.paradigm)
        result.metadata[episode_meta_key] = [episode.__dict__ for episode in episodes]
        result.metadata['episode_results'] = []
        result.metadata['analysis_mode'] = 'per_episode'
        result.metadata['data_lineage'] = self._build_data_lineage(data, data)
        if self.availability_detector is not None:
            availability_summary = self.availability_detector.get_summary(data)
            result.metadata['availability_summary'] = availability_summary
            result.metadata['data_suitability'] = {
                'average_suitability': availability_summary.get('average_suitability', 0.0),
                'suitability_label': availability_summary.get('suitability_label', 'poor'),
                'critical_missing_fields': availability_summary.get('critical_missing_fields', []),
                'analysis_recommendation': availability_summary.get('analysis_recommendation', 'reduced'),
            }
        else:
            result.metadata['availability_summary'] = {}
            result.metadata['data_suitability'] = {}

        episode_results: List[Dict[str, Any]] = []
        for episode in episodes:
            episode_df = data.iloc[episode.start_idx:episode.end_idx + 1].copy()
            episode_result = self.analyze_all(
                episode_df,
                run_diagnostics=False,
                use_reduced_mode=use_reduced_mode,
                force_analyze=force_analyze,
                skip_attack_segmentation=True,
                skip_preprocessing=True,
            )
            episode_configured_metrics = self.compute_configured_metrics(episode_df)
            episode_result_dict = {
                'episode': episode.__dict__,
                'overall_score': episode_result.overall_score,
                'attack_readiness': episode_result.attack_readiness,
                'duration': episode.duration,
                'levels': [level.to_dict() for level in episode_result.levels],
                'configured_metrics': episode_configured_metrics,
            }
            if self.analysis_mode == 'shadow_compare':
                episode_result_dict['shadow_compare'] = self._build_shadow_compare_metadata(episode_result, episode_configured_metrics)
            episode_results.append(episode_result_dict)
            result.metadata['episode_results'].append(episode_results[-1])

        aggregation = AttackSegmenter.aggregate_episode_results(result.metadata['episode_results'])
        result.metadata[aggregation_meta_key] = {
            'episode_count': aggregation.episode_count,
            'episode_scores': aggregation.episode_scores,
            'worst_case': aggregation.worst_case,
            'median': aggregation.median,
            'mean': aggregation.mean,
            'success_rate': aggregation.success_rate,
            'duration_weighted': aggregation.duration_weighted,
            'robust_score': aggregation.robust_score,
        }

        l6_episode_results: List[Dict[str, Any]] = []
        for episode_result in result.metadata.get('episode_results', []):
            if not isinstance(episode_result, dict):
                continue
            episode_levels = episode_result.get('levels', []) or []
            level6_result = next(
                (
                    level for level in episode_levels
                    if isinstance(level, dict) and int(level.get('level', 0) or 0) == 6
                ),
                None,
            )
            if level6_result is None:
                continue
            l6_episode_results.append({
                'overall_score': float(level6_result.get('overall_score', episode_result.get('overall_score', 0.0)) or 0.0),
                'duration': max(float(episode_result.get('duration', 0.0) or 0.0), 0.0),
                'attack_readiness': bool(level6_result.get('passed', episode_result.get('attack_readiness', False))),
                'episode': episode_result.get('episode', {}),
            })

        if l6_episode_results:
            l6_aggregation = AttackSegmenter.aggregate_episode_results(l6_episode_results)
            result.metadata['l6_episode_aggregation'] = {
                'episode_count': l6_aggregation.episode_count,
                'episode_scores': l6_aggregation.episode_scores,
                'worst_case': l6_aggregation.worst_case,
                'median': l6_aggregation.median,
                'mean': l6_aggregation.mean,
                'success_rate': l6_aggregation.success_rate,
                'duration_weighted': l6_aggregation.duration_weighted,
                'robust_score': l6_aggregation.robust_score,
            }
            result.metadata['l6_episode_results'] = l6_episode_results

        result.overall_score = aggregation.robust_score
        result.attack_readiness = aggregation.success_rate >= 0.8 and aggregation.worst_case >= 0.7
        result.levels = []
        result.metadata[readiness_meta_key] = result.attack_readiness
        result.metadata['overall_score'] = result.overall_score
        result.metadata['attack_readiness'] = result.attack_readiness
        result.metadata[f'{readiness_meta_key}_rule'] = {
            'success_rate_threshold': 0.8,
            'worst_case_threshold': 0.7,
        }
        if readiness_meta_key != 'attack_readiness':
            result.metadata['attack_readiness_rule'] = result.metadata[f'{readiness_meta_key}_rule']
        if self.analysis_mode == 'shadow_compare':
            episode_shadow = [ep.get('shadow_compare', {}) for ep in result.metadata.get('episode_results', []) if isinstance(ep, dict)]
            episode_summary = {
                'episode_count': len(result.metadata.get('episode_results', [])),
                'metric_count': 0,
                'passed_count': 0,
                'fallback_count': 0,
                'deterministic_count': 0,
                'migration_candidates_total': 0,
                'blocked_metrics_total': 0,
                'mean_delta_vs_legacy': None,
                'fallback_rate': None,
                'deterministic_rate': None,
            }
            delta_values: List[float] = []
            aggregated_levels: Dict[str, Dict[str, Any]] = {}
            for shadow in episode_shadow:
                summary = shadow.get('summary', {}) if isinstance(shadow, dict) else {}
                episode_summary['metric_count'] += int(summary.get('metric_count', 0) or 0)
                episode_summary['passed_count'] += int(summary.get('passed_count', 0) or 0)
                episode_summary['fallback_count'] += int(summary.get('fallback_count', 0) or 0)
                episode_summary['deterministic_count'] += int(summary.get('deterministic_count', 0) or 0)
                episode_summary['migration_candidates_total'] += int(summary.get('migration_candidates_total', 0) or 0)
                episode_summary['blocked_metrics_total'] += int(summary.get('blocked_metrics_total', 0) or 0)
                delta = summary.get('mean_delta_vs_legacy')
                if delta is not None and np.isfinite(float(delta)):
                    delta_values.append(float(delta))

                for level_name, level_stats in (shadow.get('levels', {}) or {}).items():
                    aggregate = aggregated_levels.setdefault(
                        level_name,
                        {
                            'metric_count': 0,
                            'passed_count': 0,
                            'fallback_count': 0,
                            'deterministic_count': 0,
                            'pass_rate_sum': 0.0,
                            'fallback_rate_sum': 0.0,
                            'delta_values': [],
                            'provenance_counts': {},
                            'migration_candidates': [],
                            'blocked_metrics': [],
                        },
                    )
                    aggregate['metric_count'] += int(level_stats.get('metric_count', 0) or 0)
                    aggregate['passed_count'] += int(level_stats.get('passed_count', 0) or 0)
                    aggregate['fallback_count'] += int(level_stats.get('fallback_count', 0) or 0)
                    aggregate['deterministic_count'] += int(level_stats.get('deterministic_count', 0) or 0)
                    aggregate['pass_rate_sum'] += float(level_stats.get('pass_rate', 0.0) or 0.0)
                    aggregate['fallback_rate_sum'] += float(level_stats.get('fallback_rate', 0.0) or 0.0)
                    delta_value = level_stats.get('delta_vs_legacy')
                    if delta_value is not None and np.isfinite(float(delta_value)):
                        aggregate['delta_values'].append(float(delta_value))
                    for provenance, count in (level_stats.get('provenance_counts', {}) or {}).items():
                        aggregate['provenance_counts'][provenance] = aggregate['provenance_counts'].get(provenance, 0) + int(count or 0)
                    aggregate['migration_candidates'].extend(list(level_stats.get('migration_candidates', []) or []))
                    aggregate['blocked_metrics'].extend(list(level_stats.get('blocked_metrics', []) or []))

            if episode_summary['metric_count']:
                episode_summary['fallback_rate'] = episode_summary['fallback_count'] / episode_summary['metric_count']
                episode_summary['deterministic_rate'] = episode_summary['deterministic_count'] / episode_summary['metric_count']
            if delta_values:
                episode_summary['mean_delta_vs_legacy'] = float(np.mean(delta_values))

            for level_name, aggregate in aggregated_levels.items():
                metric_count = aggregate['metric_count']
                aggregate['pass_rate'] = aggregate['passed_count'] / metric_count if metric_count else 0.0
                aggregate['fallback_rate'] = aggregate['fallback_count'] / metric_count if metric_count else 0.0
                aggregate['mean_delta_vs_legacy'] = float(np.mean(aggregate['delta_values'])) if aggregate['delta_values'] else None
                aggregate['migration_candidates'] = sorted(set(aggregate['migration_candidates']))
                aggregate['blocked_metrics'] = sorted(set(aggregate['blocked_metrics']))
                aggregate.pop('delta_values', None)
                aggregate.pop('pass_rate_sum', None)
                aggregate.pop('fallback_rate_sum', None)

            result.metadata['shadow_compare'] = {
                'enabled': True,
                'strategy': 'shadow_compare',
                'legacy_pipeline': 'active',
                'metric_engine_pipeline': 'active',
                'scope': 'per_episode',
                'episodes': [
                    {
                        'episode': ep.get('episode', {}),
                        'shadow_compare': ep.get('shadow_compare', {}),
                    }
                    for ep in result.metadata.get('episode_results', [])
                ],
                'summary': episode_summary,
                'levels': aggregated_levels,
            }
        return result

    def _analyze_attack_episodes(
        self,
        data: pd.DataFrame,
        attack_episodes,
        run_diagnostics: bool = True,
        use_reduced_mode: Optional[bool] = None,
        force_analyze: bool = False,
    ) -> AnalysisResult:
        """Совместимый алиас для attack-paradigm per-episode пути."""
        return self._analyze_episodes(
            data=data,
            episodes=attack_episodes,
            run_diagnostics=run_diagnostics,
            use_reduced_mode=use_reduced_mode,
            force_analyze=force_analyze,
            episode_meta_key="attack_episodes",
            aggregation_meta_key="attack_aggregation",
            readiness_meta_key="attack_readiness",
        )

    def _analyze_full_dataset(
        self,
        data: pd.DataFrame,
        run_diagnostics: bool = True,
        use_reduced_mode: Optional[bool] = None,
        force_analyze: bool = False,
    ) -> AnalysisResult:
        """Текущий полный путь анализа без разбиения на эпизоды."""
        return self.analyze_all(
            data,
            run_diagnostics=run_diagnostics,
            use_reduced_mode=use_reduced_mode,
            force_analyze=force_analyze,
            skip_attack_segmentation=True,
        )

    def compute_configured_metrics(
        self,
        data: pd.DataFrame,
        levels: Optional[List[int]] = None,
    ) -> Dict[int, List[Dict[str, Any]]]:
        """Вычисляет декларативные метрики через MetricEngine без изменения основного pipeline."""
        selected_levels = list(levels) if levels is not None else None
        computed: Dict[int, List[Any]] = {}
        for level in (selected_levels if selected_levels is not None else sorted({int(cfg.get("level", 0) or 0) for cfg in self.metric_engine.metric_config.get_metrics().values()})):
            variables: Dict[str, Any] = {}
            if level == 1:
                try:
                    level1_analyzer = self.analyzers.get('level1')
                    if level1_analyzer is not None and hasattr(level1_analyzer, '_get_fov_value'):
                        variables = {
                            'fov_h': level1_analyzer._get_fov_value(data, 'h'),
                            'fov_v': level1_analyzer._get_fov_value(data, 'v'),
                        }
                except Exception as exc:
                    logger.debug("Не удалось собрать переменные L1 для MetricEngine: %s", exc)
            elif level == 2:
                try:
                    level2_analyzer = self.analyzers.get('level2')
                    if level2_analyzer is not None and hasattr(level2_analyzer, '_control_error_series'):
                        influence_error = pd.Series(dtype=float)
                        for candidate in (
                            'target_angle_yaw', 'target_angle_pitch', 'target_angle_roll',
                            'tracking_error_yaw', 'tracking_error_pitch', 'tracking_error_roll',
                            'error_yaw_raw', 'error_pitch_raw', 'error_roll_raw',
                        ):
                            if candidate in data.columns:
                                influence_error = level2_analyzer._control_error_series(data[candidate])
                                break
                        variables = {'influence_error': influence_error}
                except Exception as exc:
                    logger.debug("Не удалось собрать переменные L2 для MetricEngine: %s", exc)
            elif level == 4:
                try:
                    level4_analyzer = self.analyzers.get('level4')
                    if level4_analyzer is not None and hasattr(level4_analyzer, '_prepare_angle_series'):
                        influence_error = pd.Series(dtype=float)
                        for candidate in ('target_angle_yaw', 'target_angle_pitch', 'target_angle_roll'):
                            if candidate in data.columns:
                                influence_error = level4_analyzer._prepare_angle_series(data[candidate])
                                break
                        variables = {'influence_error': influence_error}
                except Exception as exc:
                    logger.debug("Не удалось собрать переменные L4 для MetricEngine: %s", exc)
            elif level == 5:
                try:
                    level5_analyzer = self.analyzers.get('level5')
                    sample_rate = getattr(level5_analyzer, 'sample_rate', None) if level5_analyzer is not None else None
                    if sample_rate is not None:
                        variables = {'sample_rate': float(sample_rate)}
                except Exception as exc:
                    logger.debug("Не удалось собрать переменные L5 для MetricEngine: %s", exc)
            computed[level] = self.metric_engine.compute_level(level, data, variables=variables)
        normalized: Dict[int, List[Dict[str, Any]]] = {}
        for level, computations in computed.items():
            normalized[level] = [
                {
                    'metric_name': item.metric_name,
                    'value': item.value,
                    'passed': item.passed,
                    'threshold': item.threshold,
                    'comparison': item.comparison,
                    'provenance_type': item.provenance_type,
                    'source_fields': item.source_fields,
                    'description': item.description,
                    'fallback_note': item.fallback_note,
                    'is_fallback': item.is_fallback,
                }
                for item in computations
            ]
        return normalized

    def _resolve_analysis_mode(self, analysis_mode: Optional[str]) -> str:
        """Определяет канонический режим анализа.

        Принимает: metric_engine, legacy, shadow_compare.
        Обратная совместимость: standard→metric_engine, adaptive→metric_engine.
        """
        candidate = analysis_mode
        if candidate is None and RUNTIME_CONFIG_AVAILABLE:
            try:
                runtime_cfg = get_runtime_config()
                candidate = runtime_cfg.get_analysis_mode()
            except Exception as exc:
                logger.warning("Не удалось загрузить runtime analysis mode: %s", exc)
        normalized = str(candidate).strip().lower() if candidate else "metric_engine"
        # Обратная совместимость
        compat = {"standard": "metric_engine", "adaptive": "metric_engine"}
        normalized = compat.get(normalized, normalized)
        if normalized not in {"metric_engine", "legacy", "shadow_compare"}:
            logger.warning("Некорректный analysis_mode=%s, используем metric_engine", candidate)
            return "metric_engine"
        return normalized

    def _should_use_adaptive_analyzers(self) -> bool:
        """Фиксирует один путь выполнения анализа для препрода."""
        return self.analysis_mode == "adaptive" and self.use_adaptive_analyzers

    def _build_data_lineage(self, input_df: pd.DataFrame, processed_df: pd.DataFrame) -> Dict[str, Any]:
        """Формирует машинно-читаемый контракт пути данных от raw до метрик."""
        input_columns = [str(col) for col in input_df.columns]
        processed_columns = [str(col) for col in processed_df.columns]
        canonical_columns = sorted(set(processed_columns))

        def _detect_stage(columns: List[str]) -> str:
            lowered = [col.lower() for col in columns]
            if any(marker in col for col in lowered for marker in ('imu_angle_', 'target_angle_', 'gyro_data_', 'acc_data_', 'mag_data_', 'sau_')):
                return 'raw'
            if any(col in lowered for col in ('att_state', 'trs_status', 'target_yaw', 'target_pitch', 'sbgc_actual_yaw', 'sbgc_actual_pitch', 'sbgc_actual_roll')):
                return 'canonical'
            return 'normalized'

        return {
            'stages': [
                {'name': 'raw_input', 'stage': _detect_stage(input_columns), 'columns': input_columns},
                {'name': 'normalized_output', 'stage': _detect_stage(processed_columns), 'columns': processed_columns},
                {'name': 'canonical_contract', 'stage': 'canonical', 'columns': canonical_columns},
                {'name': 'features', 'stage': 'derived', 'columns': []},
                {'name': 'episodes', 'stage': 'segment', 'columns': ['att_state', 'trs_status']},
                {'name': 'metrics', 'stage': 'metric', 'columns': []},
            ],
            'canonical_fields': canonical_columns,
            'latch_like_fields': ['att_state', 'trs_status', 'trs_state'],
            'normalization_contract': 'parser_level_normalization_before_segmentation',
            'attack_segmentation_order': 'after_normalization',
            'tracking_segmentation_order': 'after_normalization',
            'episode_segmentation_order': 'after_normalization',
        }

    def _build_shadow_compare_metadata(self, result: AnalysisResult, configured_metrics: Dict[int, List[Dict[str, Any]]]) -> Dict[str, Any]:
        """Собирает сравнение legacy-результатов и MetricEngine для переходного режима.

        Контракт intentionally diagnostic-only:
        - legacy pipeline остаётся источником итогового score;
        - MetricEngine даёт параллельную оценку и provenance;
        - fallback-ветки должны быть видимы явно, чтобы можно было мигрировать
          метрики по одной на основании real-log shadow compare.
        """
        legacy_levels = {level.level: level for level in result.levels}
        level_summaries: Dict[str, Any] = {}
        total_metrics = 0
        total_passed = 0
        total_fallback = 0
        total_deterministic = 0
        total_delta = 0.0
        delta_count = 0

        for level_num, metrics in sorted(configured_metrics.items()):
            metric_count = len(metrics)
            passed_count = sum(1 for item in metrics if item.get('passed'))
            fallback_count = sum(1 for item in metrics if item.get('is_fallback'))
            deterministic_count = metric_count - fallback_count
            pass_rate = passed_count / metric_count if metric_count else 0.0
            fallback_rate = fallback_count / metric_count if metric_count else 0.0
            provenance_counts: Dict[str, int] = {}
            migration_candidates: List[str] = []
            blocked_metrics: List[str] = []
            for item in metrics:
                provenance = str(item.get('provenance_type', 'derived'))
                provenance_counts[provenance] = provenance_counts.get(provenance, 0) + 1
                metric_name = str(item.get('metric_name', 'n/a'))
                if item.get('is_fallback'):
                    blocked_metrics.append(metric_name)
                elif item.get('passed'):
                    migration_candidates.append(metric_name)
                else:
                    blocked_metrics.append(metric_name)

            legacy_level = legacy_levels.get(level_num)
            legacy_score = legacy_level.overall_score if legacy_level is not None else None
            delta = pass_rate - legacy_score if legacy_score is not None else None

            level_summaries[f'L{level_num}'] = {
                'metric_count': metric_count,
                'passed_count': passed_count,
                'fallback_count': fallback_count,
                'deterministic_count': deterministic_count,
                'pass_rate': pass_rate,
                'fallback_rate': fallback_rate,
                'legacy_overall_score': legacy_score,
                'delta_vs_legacy': delta,
                'provenance_counts': provenance_counts,
                'migration_candidates': migration_candidates,
                'blocked_metrics': blocked_metrics,
                'metrics': metrics,
            }

            if migration_candidates:
                logger.info(
                    "Shadow compare level L%s migration candidates: %s",
                    level_num,
                    migration_candidates[:8],
                )

            total_metrics += metric_count
            total_passed += passed_count
            total_fallback += fallback_count
            total_deterministic += deterministic_count
            if delta is not None:
                total_delta += delta
                delta_count += 1

        summary_pass_rate = total_passed / total_metrics if total_metrics else 0.0
        summary_fallback_rate = total_fallback / total_metrics if total_metrics else 0.0
        summary_deterministic_rate = total_deterministic / total_metrics if total_metrics else 0.0
        legacy_level_count = len([level for level in result.levels if level.level in legacy_levels])
        migration_candidates_total = sum(len(level.get('migration_candidates', [])) for level in level_summaries.values())
        blocked_metrics_total = sum(len(level.get('blocked_metrics', [])) for level in level_summaries.values())
        return {
            'enabled': True,
            'strategy': 'shadow_compare',
            'legacy_pipeline': 'active',
            'metric_engine_pipeline': 'active',
            'summary': {
                'metric_count': total_metrics,
                'passed_count': total_passed,
                'fallback_count': total_fallback,
                'deterministic_count': total_deterministic,
                'migration_candidates_total': migration_candidates_total,
                'blocked_metrics_total': blocked_metrics_total,
                'pass_rate': summary_pass_rate,
                'fallback_rate': summary_fallback_rate,
                'deterministic_rate': summary_deterministic_rate,
                'mean_delta_vs_legacy': (total_delta / delta_count) if delta_count else None,
                'legacy_level_count': legacy_level_count,
            },
            'levels': level_summaries,
        }

    def generate_comprehensive_report(self, result: AnalysisResult,
                                    include_diagnostics: bool = True) -> str:
        """
        Генерация комплексного отчёта с опциональной диагностикой.

        Отчёт строится как:
        executive summary -> доверие к анализу -> робастная сводка -> эпизоды -> уровни -> диагностика -> рекомендации.
        Для режима attack центральным источником вывода являются эпизоды атаки и L6-интегральные метрики.

        Args:
            result: Результат анализа
            include_diagnostics: Включить ли раздел диагностики

        Returns:
            str: Текстовый отчёт
        """
        report_lines = []
        metadata = getattr(result, 'metadata', {}) or {}
        analysis_mode = metadata.get('analysis_mode', result.paradigm)
        episode_key = 'tracking_episodes' if result.paradigm == 'tracking' else 'attack_episodes'
        aggregation_key = 'tracking_aggregation' if result.paradigm == 'tracking' else 'attack_aggregation'
        readiness_key = 'tracking_readiness' if result.paradigm == 'tracking' else 'attack_readiness'
        attack_episodes = metadata.get(episode_key, []) or []
        episode_results = metadata.get('episode_results', []) or []
        attack_aggregation = metadata.get(aggregation_key, {}) or {}
        analyzed_levels = metadata.get('analyzed_levels', []) or []
        partial_levels = metadata.get('partial_levels', []) or []
        skipped_levels = metadata.get('skipped_levels', []) or []
        error_levels = metadata.get('error_levels', []) or []
        full_levels = metadata.get('full_levels', []) or []

        def _fmt_percent(value: Any, default: str = 'n/a') -> str:
            try:
                if value is None:
                    return default
                numeric = float(value)
                if np.isnan(numeric):
                    return default
                return f'{numeric:.2%}'
            except Exception:
                return default

        def _fmt_float(value: Any, digits: int = 4, default: str = 'n/a') -> str:
            try:
                if value is None:
                    return default
                numeric = float(value)
                if np.isnan(numeric):
                    return default
                return f'{numeric:.{digits}f}'
            except Exception:
                return default

        def _is_nan(value: Any) -> bool:
            try:
                return value is None or (isinstance(value, (float, np.floating)) and np.isnan(float(value)))
            except Exception:
                return False

        def _episode_index(episode_dict: Dict[str, Any], fallback: int) -> Any:
            episode_info = episode_dict.get('episode', {}) if isinstance(episode_dict, dict) else {}
            return episode_info.get('idx', fallback)

        def _episode_score(episode_dict: Dict[str, Any]) -> float:
            if not isinstance(episode_dict, dict):
                return float('nan')
            value = episode_dict.get('overall_score', episode_dict.get('score', float('nan')))
            try:
                return float(value)
            except Exception:
                return float('nan')

        def _get_metric_dict(level_entry: Any, metric_name: str) -> Optional[Any]:
            if level_entry is None:
                return None
            metrics = level_entry.get('metrics', []) if isinstance(level_entry, dict) else getattr(level_entry, 'metrics', []) or []
            for metric in metrics:
                name = metric.get('name') if isinstance(metric, dict) else getattr(metric, 'name', None)
                if name == metric_name:
                    return metric
            return None

        def _configured_metric_stats(configured_metrics: Any) -> Dict[str, Any]:
            stats: Dict[str, Any] = {
                'level_count': 0,
                'metric_count': 0,
                'passed_count': 0,
                'fallback_count': 0,
                'levels': {},
            }
            if not isinstance(configured_metrics, dict):
                return stats

            for level_key, metrics in configured_metrics.items():
                if not isinstance(metrics, list):
                    continue
                level_label = f"L{level_key}"
                level_passed = 0
                level_fallback = 0
                for item in metrics:
                    if not isinstance(item, dict):
                        continue
                    stats['metric_count'] += 1
                    if item.get('passed'):
                        stats['passed_count'] += 1
                        level_passed += 1
                    if item.get('is_fallback'):
                        stats['fallback_count'] += 1
                        level_fallback += 1
                stats['levels'][level_label] = {
                    'metric_count': len(metrics),
                    'passed_count': level_passed,
                    'fallback_count': level_fallback,
                }
            stats['level_count'] = len(stats['levels'])
            return stats

        def _metric_value(metric: Any) -> Any:
            if metric is None:
                return None
            if isinstance(metric, dict):
                return metric.get('value')
            return getattr(metric, 'value', None)

        def _metric_provenance(metric: Any) -> str:
            if metric is None:
                return 'n/a'
            if isinstance(metric, dict):
                return str(metric.get('provenance_type', 'derived'))
            return str(getattr(metric, 'provenance_type', 'derived'))

        def _metric_source_fields(metric: Any) -> List[str]:
            if metric is None:
                return []
            if isinstance(metric, dict):
                return list(metric.get('source_fields', []) or [])
            return list(getattr(metric, 'source_fields', []) or [])

        report_lines.append('=' * 100)
        report_title = 'ИТОГОВЫЙ ОТЧЁТ АНАЛИЗА ГОТОВНОСТИ К АТАКЕ' if result.paradigm == 'attack' else 'ИТОГОВЫЙ ОТЧЁТ АНАЛИЗА ГОТОВНОСТИ СОПРОВОЖДЕНИЯ'
        report_lines.append(report_title)
        report_lines.append('=' * 100)
        analysis_mode_label = {
            'standard': 'стандартный',
            'adaptive': 'адаптивный',
            'per_episode': 'эпизодный',
        }.get(analysis_mode, str(analysis_mode))

        valid_episode_scores = [score for score in (_episode_score(ep) for ep in episode_results) if not _is_nan(score)]
        score_spread = (max(valid_episode_scores) - min(valid_episode_scores)) if len(valid_episode_scores) >= 2 else float('nan')
        attack_readiness_text = 'ДА' if result.attack_readiness else 'НЕТ'
        robust_score = attack_aggregation.get('robust_score', result.overall_score)

        report_lines.append(f'Парадигма: {result.paradigm}')
        report_lines.append(f'Режим выполнения: {analysis_mode_label}')
        report_lines.append(f'Время анализа: {result.timestamp.strftime("%Y-%m-%d %H:%M:%S")}')
        report_lines.append(f'Общий скор: {_fmt_percent(result.overall_score)}')
        readiness_text_label = 'Готовность к атаке' if result.paradigm == 'attack' else 'Готовность сопровождения'
        episodes_text_label = 'Эпизодов атаки' if result.paradigm == 'attack' else 'Эпизодов сопровождения'
        report_lines.append(f'{readiness_text_label}: {attack_readiness_text}')
        report_lines.append(f'{episodes_text_label}: {len(attack_episodes)}')
        report_lines.append(f'Эпизодов с оценкой: {len(episode_results)}')
        report_lines.append(f'Робастная оценка по эпизодам: {_fmt_percent(robust_score)}')
        report_lines.append(f'Источник эпизодов: {episode_key}')
        if metadata.get(f'{readiness_key}_rule'):
            rule = metadata[f'{readiness_key}_rule']
            rule_label = 'Правило готовности к атаке' if result.paradigm == 'attack' else 'Правило готовности сопровождения'
            report_lines.append(
                f'{rule_label}: '
                f"success_rate>={rule.get('success_rate_threshold', 'n/a')}, "
                f"worst_case>={rule.get('worst_case_threshold', 'n/a')}"
            )
        report_lines.append(
            f'Уровни: проанализировано={len(analyzed_levels)}, полных={len(full_levels)}, '
            f'частичных={len(partial_levels)}, с_ошибкой={len(error_levels)}, пропущенных={len(skipped_levels)}'
        )
        report_lines.append('')

        report_lines.append('EXECUTIVE SUMMARY')
        report_lines.append('-' * 100)
        if episode_results:
            ranked = sorted(episode_results, key=_episode_score, reverse=True)
            best_episode = ranked[0]
            worst_episode = ranked[-1]
            readiness_phrase = 'готовность подтверждена' if result.attack_readiness else 'готовность не подтверждена'
            summary_noun = 'по эпизодам атаки' if result.paradigm == 'attack' else 'по эпизодам сопровождения'
            report_lines.append(
                'Краткий вывод: '
                f'{readiness_phrase}, '
                f'доминирующая оценка {summary_noun} = {_fmt_percent(robust_score)}, '
                f'разброс = {_fmt_percent(score_spread)}'
            )
            report_lines.append(
                f"Лучший эпизод: #{_episode_index(best_episode, 1)} ({_fmt_percent(_episode_score(best_episode))}); "
                f"худший эпизод: #{_episode_index(worst_episode, len(ranked))} ({_fmt_percent(_episode_score(worst_episode))})"
            )
        else:
            report_lines.append('Краткий вывод: эпизодный анализ недоступен, используется сводка по полному набору данных.')
        report_lines.append('')

        report_lines.append('ДОВЕРИЕ К АНАЛИЗУ')
        report_lines.append('-' * 100)
        data_quality = metadata.get('data_quality') or {}
        data_suitability = metadata.get('data_suitability') or {}
        if data_quality:
            report_lines.append(f"общая_оценка_качества: {data_quality.get('overall_quality', 'n/a')}")
            if data_quality.get('quality_score') is not None:
                report_lines.append(f"оценка_качества: {_fmt_percent(data_quality.get('quality_score'))}")
        if data_suitability:
            report_lines.append(f"пригодность_данных: {data_suitability.get('suitability_label', 'n/a')}")
            report_lines.append(f"сводная_пригодность: {_fmt_percent(data_suitability.get('average_suitability'))}")
            if data_suitability.get('analysis_recommendation'):
                report_lines.append(f"рекомендация_анализа: {data_suitability.get('analysis_recommendation')}")
            critical_missing = data_suitability.get('critical_missing_fields', []) or []
            if critical_missing:
                report_lines.append(f"критически_отсутствуют: {', '.join(critical_missing[:8])}")
        report_lines.append(f"отсутствующие_поля: {', '.join(metadata.get('missing_fields', [])[:12]) if metadata.get('missing_fields') else 'нет'}")
        if skipped_levels:
            report_lines.append(f"пропущенные_уровни: {', '.join(str(item.get('level')) for item in skipped_levels)}")
        if partial_levels:
            report_lines.append(f"частичные_уровни: {', '.join(str(level) for level in partial_levels)}")
        if metadata.get('data_availability'):
            low_cov = []
            for level_name, info in metadata['data_availability'].items():
                if info.get('available') and not info.get('can_analyze'):
                    low_cov.append(f"{level_name}({_fmt_percent(info.get('coverage', 0.0))})")
            if low_cov:
                report_lines.append(f"уровни_с_ограничениями: {', '.join(low_cov)}")
        configured_metrics = metadata.get('configured_metrics') or {}
        configured_stats = _configured_metric_stats(configured_metrics)
        if configured_stats['metric_count'] > 0:
            report_lines.append('ДЕКЛАРАТИВНЫЕ МЕТРИКИ (MetricEngine)')
            report_lines.append('-' * 100)
            report_lines.append(
                f"уровней: {configured_stats['level_count']}, метрик: {configured_stats['metric_count']}, "
                f"passed: {configured_stats['passed_count']}, fallback: {configured_stats['fallback_count']}"
            )
            for level_name, level_stats in sorted(configured_stats['levels'].items()):
                report_lines.append(
                    f"{level_name}: метрик={level_stats['metric_count']}, passed={level_stats['passed_count']}, fallback={level_stats['fallback_count']}"
                )
            report_lines.append('интерпретация: MetricEngine показывает декларативный слой поверх основного pipeline и должен мигрировать legacy-метрики поэтапно')
            report_lines.append('')
        shadow_compare = metadata.get('shadow_compare') or {}
        if shadow_compare.get('enabled'):
            shadow_summary = shadow_compare.get('summary', {}) or {}
            report_lines.append('SHADOW_COMPARE')
            report_lines.append('-' * 100)
            report_lines.append(
                f"режим: {shadow_compare.get('strategy', 'n/a')}, "
                f"сравнение: legacy={shadow_compare.get('legacy_pipeline', 'n/a')} / metric_engine={shadow_compare.get('metric_engine_pipeline', 'n/a')}"
            )
            report_lines.append(
                f"метрик={shadow_summary.get('metric_count', 0)}, passed={shadow_summary.get('passed_count', 0)}, "
                f"fallback={shadow_summary.get('fallback_count', 0)}, deterministic={shadow_summary.get('deterministic_count', 0)}"
            )
            report_lines.append(
                f"fallback_rate={_fmt_percent(shadow_summary.get('fallback_rate'))}, "
                f"deterministic_rate={_fmt_percent(shadow_summary.get('deterministic_rate'))}, "
                f"mean_delta_vs_legacy={_fmt_percent(shadow_summary.get('mean_delta_vs_legacy'))}"
            )
            if shadow_summary.get('migration_candidates_total') or shadow_summary.get('blocked_metrics_total'):
                report_lines.append(
                    f"migration_candidates={shadow_summary.get('migration_candidates_total', 0)}, "
                    f"blocked_metrics={shadow_summary.get('blocked_metrics_total', 0)}"
                )
            report_lines.append('интерпретация: shadow_compare фиксирует переходный контракт без изменения legacy verdict')
            report_lines.append('')
            shadow_levels = shadow_compare.get('levels', {}) or {}
            if shadow_levels:
                report_lines.append('КАНДИДАТЫ НА МИГРАЦИЮ')
                report_lines.append('-' * 100)
                for level_name, level_stats in sorted(shadow_levels.items()):
                    candidates = level_stats.get('migration_candidates', []) or []
                    blocked = level_stats.get('blocked_metrics', []) or []
                    if candidates:
                        report_lines.append(f"{level_name}: {', '.join(candidates[:8])}")
                    elif blocked:
                        report_lines.append(f"{level_name}: кандидаты отсутствуют, blocked={len(blocked)}")
                report_lines.append('')
        report_lines.append('интерпретация: чем больше partial/fallback веток и чем ниже покрытие данных, тем ниже уверенность в итоговом verdict')
        report_lines.append('')

        if attack_aggregation:
            summary_title = 'РОБАСТНАЯ СВОДКА ПО ЭПИЗОДАМ АТАКИ' if result.paradigm == 'attack' else 'РОБАСТНАЯ СВОДКА ПО ЭПИЗОДАМ СОПРОВОЖДЕНИЯ'
            episode_title = 'ЭПИЗОДЫ АТАКИ' if result.paradigm == 'attack' else 'ЭПИЗОДЫ СОПРОВОЖДЕНИЯ'
            report_lines.append(summary_title)
            report_lines.append('-' * 100)
            report_lines.append(f"медиана: {_fmt_percent(attack_aggregation.get('median'))}")
            report_lines.append(f"худший_эпизод: {_fmt_percent(attack_aggregation.get('worst_case'))}")
            report_lines.append(f"среднее: {_fmt_percent(attack_aggregation.get('mean'))}")
            report_lines.append(f"взвешено_по_длительности: {_fmt_percent(attack_aggregation.get('duration_weighted'))}")
            report_lines.append(f"доля_успешных: {_fmt_percent(attack_aggregation.get('success_rate'))}")
            report_lines.append(f"robust_score: {_fmt_percent(attack_aggregation.get('robust_score'))}")
            if valid_episode_scores:
                report_lines.append(f'разброс_между_эпизодами: {_fmt_percent(score_spread)}')
            report_lines.append('')

        if result.metadata.get('analysis_mode') == 'per_episode' and episode_results:
            report_lines.append(episode_title)
            report_lines.append('-' * 100)
            ranked = sorted(episode_results, key=_episode_score, reverse=True)
            for idx, ep in enumerate(ranked, 1):
                episode = ep.get('episode', {}) if isinstance(ep, dict) else {}
                episode_levels = ep.get('levels', []) if isinstance(ep, dict) else []
                weakest_level = None
                if episode_levels:
                    weakest_level = min(
                        episode_levels,
                        key=lambda item: float(item.get('overall_score', 0.0)) if isinstance(item, dict) and item.get('overall_score') is not None else 0.0,
                    )
                level6 = next((lvl for lvl in episode_levels if isinstance(lvl, dict) and int(lvl.get('level', 0) or 0) == 6), None)
                l6_cep = _metric_value(_get_metric_dict(level6, 'l6_cep_tail')) or _metric_value(_get_metric_dict(level6, 'l6_cep'))
                l6_p_hit = _metric_value(_get_metric_dict(level6, 'l6_hit_probability_tail')) or _metric_value(_get_metric_dict(level6, 'l6_hit_probability'))
                l6_stability = _metric_value(_get_metric_dict(level6, 'l6_integrated_stability'))
                report_lines.append(
                    f"{idx:02d}. Эпизод #{_episode_index(ep, idx)} | "
                    f"начало={episode.get('start_time', episode.get('start_idx', '?'))} | "
                    f"конец={episode.get('end_time', episode.get('end_idx', '?'))} | "
                    f"длительность={_fmt_float(ep.get('duration', episode.get('duration', float('nan'))), digits=2)} с | "
                    f"оценка={_fmt_percent(_episode_score(ep))} | "
                    f"готовность={'ДА' if ep.get('attack_readiness') else 'НЕТ'}"
                )
                detection_method = str(episode.get('detection_method', '') or '')
                if detection_method.startswith('fallback:'):
                    report_lines.append(f"    источник_сегментации=fallback ({detection_method.split(':', 1)[1]})")
                else:
                    report_lines.append(f"    источник_сегментации={detection_method or 'trs_status'}")
                if weakest_level:
                    weakest_level_name = weakest_level.get('name') or f"L{weakest_level.get('level', '?')}"
                    report_lines.append(f"    слабый_уровень={weakest_level_name} ({_fmt_percent(weakest_level.get('overall_score'))})")
                l6_bits = []
                if not _is_nan(l6_cep):
                    l6_bits.append(f'CEP={_fmt_float(l6_cep)}')
                if not _is_nan(l6_p_hit):
                    l6_bits.append(f'P_hit={_fmt_percent(l6_p_hit)}')
                if not _is_nan(l6_stability):
                    l6_bits.append(f'integrated_stability={_fmt_float(l6_stability)}')
                if l6_bits:
                    report_lines.append(f"    L6: {', '.join(l6_bits)}")
                report_lines.append(f"    эпизод_группы: {'пригоден' if ep.get('attack_readiness') else 'требует_проверки'}")

                episode_configured = ep.get('configured_metrics') or {}
                episode_stats = _configured_metric_stats(episode_configured)
                if episode_stats['metric_count'] > 0:
                    report_lines.append(
                        f"    MetricEngine: метрик={episode_stats['metric_count']}, passed={episode_stats['passed_count']}, fallback={episode_stats['fallback_count']}"
                    )
            report_lines.append('')

        report_lines.append('ОБЗОР УРОВНЕЙ')
        report_lines.append('-' * 100)
        # Собираем агрегированные данные уровней из первого эпизода как репрезентативный срез
        source_levels = result.levels
        if not source_levels and episode_results:
            first_ep = episode_results[0]
            ep_levels = first_ep.get('levels', []) if isinstance(first_ep, dict) else getattr(first_ep, 'levels', [])
            if ep_levels:
                source_levels = []
                for lr_dict in ep_levels:
                    if isinstance(lr_dict, dict):
                        lr = LevelResult(
                            level=int(lr_dict.get('level', 0) or 0),
                            name=str(lr_dict.get('name', '')),
                        )
                        for m_dict in lr_dict.get('metrics', []):
                            if isinstance(m_dict, dict):
                                lr.add_metric(MetricResult(
                                    name=str(m_dict.get('name', '')),
                                    value=float(m_dict.get('value', 0.0) or 0.0),
                                    threshold=float(m_dict.get('threshold', 0.0) or 0.0),
                                    passed=bool(m_dict.get('passed', False)),
                                    unit=str(m_dict.get('unit', '') or ''),
                                    description=str(m_dict.get('description', '') or ''),
                                    provenance_type=str(m_dict.get('provenance_type', 'derived') or 'derived'),
                                    source_fields=list(m_dict.get('source_fields', []) or []),
                                    metric_id=str(m_dict.get('metric_id', '') or ''),
                                    score_metric=bool(m_dict.get('score_metric', True)),
                                ))
                        lr.calculate_overall_score()
                        source_levels.append(lr)
        for level in source_levels:
            analysis_status = level.metadata.get('analysis_status') or ('partial' if level.metadata.get('partial_analysis') else 'full')
            status_icon = {'partial': '🟡', 'error': '🔴'}.get(analysis_status, '✅')
            score_metrics = [m for m in level.metrics if getattr(m, 'score_metric', True)]
            diag_metrics = [m for m in level.metrics if not getattr(m, 'score_metric', True)]
            score_passed = sum(1 for m in score_metrics if getattr(m, 'passed', False))
            diag_passed = sum(1 for m in diag_metrics if getattr(m, 'passed', False))

            score_part = f'{score_passed}/{len(score_metrics)}'
            if diag_metrics:
                score_part += f' + {diag_passed}/{len(diag_metrics)} diagnostic'

            report_lines.append(
                f"L{level.level} {level.name} | {status_icon} {analysis_status.upper()} | "
                f"оценка={_fmt_percent(level.overall_score)} | метрик={score_part}"
            )
            provenance_counts: Dict[str, int] = {}
            for metric in level.metrics:
                provenance = getattr(metric, 'provenance_type', 'derived')
                provenance_counts[provenance] = provenance_counts.get(provenance, 0) + 1
            if provenance_counts:
                provenance_text = ', '.join(f'{key}={value}' for key, value in sorted(provenance_counts.items()))
                report_lines.append(f'  происхождение: {provenance_text}')

            if level.level == 6:
                key_metrics = ['l6_cep_tail', 'l6_hit_probability_tail', 'l6_integrated_stability']
                for metric_name in key_metrics:
                    metric = next((m for m in level.metrics if getattr(m, 'metric_id', None) == metric_name), None)
                    if metric is None:
                        continue
                    report_lines.append(
                        f"  {getattr(metric, 'name', metric_name)}: значение={_fmt_float(getattr(metric, 'value', None))} {getattr(metric, 'unit', '')}, "
                        f"порог={_fmt_float(getattr(metric, 'threshold', None))} {getattr(metric, 'unit', '')}, "
                        f"происхождение={getattr(metric, 'provenance_type', 'derived')}"
                    )
                    source_fields = getattr(metric, 'source_fields', []) or []
                    if source_fields:
                        report_lines.append(f"    источники_полей: {', '.join(map(str, source_fields))}")
                    if not getattr(metric, 'passed', False):
                        if metric_name == 'l6_cep_tail':
                            report_lines.append('    ⚠ интерпретация: круговая ошибка наведения выше допустимой — точность недостаточна для поражения цели')
                        elif metric_name == 'l6_hit_probability_tail':
                            report_lines.append('    ⚠ интерпретация: вероятность поражения ниже порога — требует улучшения точности наведения или увеличения радиуса поражения')
                        elif metric_name == 'l6_integrated_stability':
                            report_lines.append('    ⚠ интерпретация: интегральная устойчивость системы ниже порога')

            failed_metrics = [m for m in level.metrics if not getattr(m, 'passed', False)]
            if failed_metrics:
                report_lines.append('  проблемные метрики:')
                for metric in failed_metrics[:8]:
                    is_score = getattr(metric, 'score_metric', True)
                    tag = '[S]' if is_score else '[D]'
                    provenance = getattr(metric, 'provenance_type', 'derived')
                    source_fields = getattr(metric, 'source_fields', []) or []
                    metric_id = getattr(metric, 'metric_id', '')
                    report_lines.append(
                        f"    {tag} {metric.name}: значение={_fmt_float(metric.value)} {metric.unit}, "
                        f"порог={_fmt_float(metric.threshold)} {metric.unit}, происхождение={provenance}"
                    )
                    if metric_id:
                        report_lines.append(f"      metric_id={metric_id}")
                    if source_fields:
                        report_lines.append(f"      источники_полей: {', '.join(map(str, source_fields))}")
                    if metric_id in {'l6_cep_tail', 'l6_hit_probability_tail'}:
                        report_lines.append('      интерпретация: проблема связана с разбросом ошибки наведения и итоговым риском поражения')
        report_lines.append('')

        if skipped_levels:
            report_lines.append('ПРОПУЩЕННЫЕ УРОВНИ')
            report_lines.append('-' * 100)
            for skipped in skipped_levels:
                report_lines.append(
                    f"L{skipped.get('level')}: {skipped.get('name')} | причина={skipped.get('reason')} | "
                    f"отсутствующие_поля={', '.join(skipped.get('missing_fields', [])[:6]) if skipped.get('missing_fields') else 'нет'}"
                )
            report_lines.append('')

        report_lines.append('КАЧЕСТВО ДАННЫХ И ОГРАНИЧЕНИЯ')
        report_lines.append('-' * 100)
        if data_quality:
            report_lines.append(f"общая_оценка_качества: {data_quality.get('overall_quality', 'n/a')}")
            if data_quality.get('quality_score') is not None:
                report_lines.append(f"оценка_качества: {_fmt_percent(data_quality.get('quality_score'))}")
        report_lines.append(f"отсутствующие_поля: {', '.join(metadata.get('missing_fields', [])[:12]) if metadata.get('missing_fields') else 'нет'}")
        report_lines.append('ограничения: частичные уровни, fallback-ветки и цикло-осведомлённую предобработку следует учитывать при интерпретации отчёта')
        report_lines.append('')

        if include_diagnostics and hasattr(result, 'diagnostic_result') and result.diagnostic_result:
            report_lines.append('ДИАГНОСТИКА')
            report_lines.append('-' * 100)
            diagnostic_result = result.diagnostic_result
            critical_count = sum(1 for d in diagnostic_result.diagnoses if d.severity.value == 'CRITICAL')
            high_count = sum(1 for d in diagnostic_result.diagnoses if d.severity.value == 'HIGH')
            report_lines.append(f'всего_диагнозов: {len(diagnostic_result.diagnoses)}')
            report_lines.append(f'критических: {critical_count}, высоких: {high_count}')
            for i, diagnosis in enumerate(diagnostic_result.diagnoses[:5], 1):
                severity_icon = '🔴' if diagnosis.severity.value == 'CRITICAL' else \
                              '🟠' if diagnosis.severity.value == 'HIGH' else \
                              '🟡' if diagnosis.severity.value == 'MEDIUM' else '🟢'
                report_lines.append(
                    f"{i}. {severity_icon} {diagnosis.metric} (L{diagnosis.level}) "
                    f"значение={_fmt_float(diagnosis.value)} порог={_fmt_float(diagnosis.threshold)}"
                )
            if hasattr(diagnostic_result, 'recommendations') and diagnostic_result.recommendations:
                report_lines.append('рекомендации:')
                for i, rec in enumerate(diagnostic_result.recommendations[:5], 1):
                    report_lines.append(f'  {i}. {rec}')
        else:
            report_lines.append('ДИАГНОСТИКА')
            report_lines.append('-' * 100)
            report_lines.append('диагностика: недоступна или отключена')
        report_lines.append('')

        report_lines.append('РЕКОМЕНДАЦИИ')
        report_lines.append('-' * 100)
        recommendations = []

        weak_score_levels = sorted(
            [level for level in source_levels if not level.passed and any(getattr(m, 'score_metric', True) for m in level.metrics)],
            key=lambda l: l.overall_score
        )
        weakest_levels_str = ', '.join(f'L{l.level}({_fmt_percent(l.overall_score)})' for l in weak_score_levels[:3])

        if result.attack_readiness:
            recommendations.append('✅ Готовность к атаке подтверждена — использовать отчёт как базовую точку для сравнения будущих эпизодов.')
        else:
            recommendations.append(f'❌ Готовность к атаке НЕ подтверждена — проблемные уровни: {weakest_levels_str}.')
            if weak_score_levels:
                recommendations.append(f'Приоритет: улучшить показатели {weakest_levels_str} перед повторным анализом.')

        if episode_results:
            ranked = sorted(episode_results, key=_episode_score)
            failed_episodes = [ep for ep in ranked if not ep.get('attack_readiness', False)]
            if failed_episodes:
                recommendations.append(f'{len(failed_episodes)}/{len(ranked)} эпизодов не прошли проверку готовности — проверить условия в худших эпизодах.')

        if any(getattr(m, 'metric_id', '') in ('l6_cep_tail', 'l6_cep') and not getattr(m, 'passed', False) for level in source_levels for m in level.metrics):
            recommendations.append('CEP превышает порог — проверить сырые поля ошибок (error_yaw_raw, error_pitch_raw) и circular-aware обработку углов.')
        if any(getattr(m, 'metric_id', '') in ('l6_hit_probability_tail', 'l6_hit_probability') and not getattr(m, 'passed', False) for level in source_levels for m in level.metrics):
            recommendations.append('P_hit ниже порога — увеличить точность наведения или радиус поражения (r_kill).')

        score_fails = sum(1 for level in source_levels for m in level.metrics if not getattr(m, 'passed', False) and getattr(m, 'score_metric', True))
        diag_fails = sum(1 for level in source_levels for m in level.metrics if not getattr(m, 'passed', False) and not getattr(m, 'score_metric', True))
        if diag_fails:
            recommendations.append(f'{diag_fails} диагностических метрик в FAIL [D] — не влияют на overall_score, но могут указывать на проблемы с данными.')

        if score_fails > 0:
            recommendations.append(f'{score_fails} score-метрик в FAIL [S] — влияют на итоговую оценку. Смотреть проблемные метрики в разрезе уровней.')

        if skipped_levels:
            recommendations.append(f'Пропущено {len(skipped_levels)} уровней из-за недостатка данных — проверить конфигурацию сбора логов.')

        recommendations.append('Проверить parser-level нормализацию latch-сигналов (att_state, trs_status) перед сегментацией.')
        for idx, rec in enumerate(recommendations[:8], 1):
            report_lines.append(f'{idx}. {rec}')
        report_lines.append('')

        report_lines.append('=' * 100)
        report_lines.append('КОНЕЦ ОТЧЁТА')
        report_lines.append('=' * 100)
        return '\n'.join(report_lines)


if __name__ == "__main__":
    # Пример использования
    import sys
    sys.path.insert(0, '.')
    
    from gimbal_analyze.data.mock_generator import MockDataGenerator
    
    print("Тестирование интегратора анализаторов")
    print("=" * 60)
    
    # Генерируем тестовые данные
    generator = MockDataGenerator(seed=42)
    df = generator.generate_comprehensive_data(duration_sec=10.0)
    
    # Анализируем
    integrator = AnalysisIntegrator(paradigm="attack")
    result = integrator.analyze_all(df)
    
    # Генерируем отчёт
    report = integrator.generate_comprehensive_report(result)
    print(report)
    
    # Экспортируем результаты (удалено, так как метод не определен)
    # results_dict = integrator.export_results(result, format="dict")
    # print(f"\nОбщий скор: {results_dict['overall']['score']:.2%}")
    # print(f"Готовность к атаке: {results_dict['overall']['attack_readiness']}")
