"""
Поток для выполнения анализа в фоне с улучшенным прогресс-баром.
"""
import traceback
import logging
from typing import Optional, Dict, Any

from PyQt5.QtCore import QThread, pyqtSignal

from gimbal_analyze.analysis.integrator import AnalysisIntegrator
from gimbal_analyze.data.adapters.base_adapter import DataAdapterFactory
from gimbal_analyze.data.synchronization.field_mapper_v3 import FieldMapperV3
from gimbal_analyze.config.runtime_config import get_runtime_config
from gimbal_analyze.utils.error_handler import ErrorSeverity, ErrorCategory, handle_exception

logger = logging.getLogger(__name__)


class AnalysisWorker(QThread):
    """Поток для выполнения анализа в фоне с детализированным прогресс-баром."""
    
    # Сигналы
    progress = pyqtSignal(int, str)  # процент, сообщение
    stage_started = pyqtSignal(str)  # название этапа
    stage_completed = pyqtSignal(str, bool)  # название этапа, успешно ли
    error_occurred = pyqtSignal(str, str, dict)  # код ошибки, сообщение, детали
    finished = pyqtSignal(object, str)  # AnalysisResult, отчёт
    
    def __init__(self, file_path=None, df=None, paradigm="attack",
                 use_reduced_analyze=True, force_analyze=False,
                 enable_attack_filtering=False,
                 use_adaptive_analyzers=None, analysis_mode: Optional[str] = None):
        super().__init__()
        self.file_path = file_path
        self.df = df  # Опционально: готовый DataFrame
        self.paradigm = paradigm
        self.use_reduced_analyze = use_reduced_analyze
        self.force_analyze = force_analyze
        self.enable_attack_filtering = enable_attack_filtering
        runtime_cfg = get_runtime_config()
        runtime_mode = runtime_cfg.get_analysis_mode()
        if analysis_mode is not None:
            self.analysis_mode = str(analysis_mode).strip().lower()
        elif use_adaptive_analyzers is None:
            self.analysis_mode = runtime_mode
        else:
            self.analysis_mode = "adaptive" if use_adaptive_analyzers else "standard"
        self.use_adaptive_analyzers = self.analysis_mode == "adaptive"
        
        # Статистика прогресса
        self.current_stage = ""
        self.total_rows = 0
        self.processed_rows = 0
    
    def _update_progress(self, percent: int, message: str):
        """Обновить прогресс и залогировать."""
        self.progress.emit(percent, message)
        logger.debug(f"Прогресс анализа: {percent}% - {message}")
    
    def _start_stage(self, stage_name: str):
        """Начать новый этап анализа."""
        self.current_stage = stage_name
        self.stage_started.emit(stage_name)
        logger.info(f"Начало этапа: {stage_name}")
    
    def _complete_stage(self, success: bool = True, message: str = ""):
        """Завершить текущий этап."""
        if self.current_stage:
            self.stage_completed.emit(self.current_stage, success)
            status = "успешно" if success else "с ошибкой"
            log_msg = f"Завершение этапа {self.current_stage}: {status}"
            if message:
                log_msg += f" - {message}"
            logger.info(log_msg)
            self.current_stage = ""
    
    def _handle_error(self, error_code: str, error_message: str,
                     exception: Optional[Exception] = None,
                     details: Optional[Dict[str, Any]] = None):
        """Обработать ошибку."""
        error_details = details or {}
        error_details.update({
            "stage": self.current_stage,
            "file_path": self.file_path,
            "paradigm": self.paradigm,
            "force_analyze": self.force_analyze
        })
        
        # Определяем уровень серьезности ошибки
        severity = ErrorSeverity.ERROR
        
        # Если включен принудительный анализ, понижаем серьезность некоторых ошибок
        if self.force_analyze:
            if error_code in ["DATA_VALIDATION_ERROR", "FIELD_MAPPING_ERROR",
                             "ANALYSIS_FAILED", "DATA_QUALITY_ERROR", "NO_DATA_ERROR",
                             "ANALYSIS_EXECUTION_ERROR", "PARADIGM_ERROR"]:
                severity = ErrorSeverity.WARNING
                error_message = f"{error_message} (игнорировано из-за принудительного анализа)"
        
        # Логируем ошибку
        log_level = "error" if severity in [ErrorSeverity.CRITICAL, ErrorSeverity.ERROR] else "warning"
        getattr(logger, log_level)(f"Ошибка анализа ({error_code}): {error_message}")
        if exception:
            getattr(logger, log_level)(f"Исключение: {exception}")
        
        # Создаем структурированную ошибку
        if exception:
            handle_exception(
                exception=exception,
                code=error_code,
                message=error_message,
                severity=severity,
                category=ErrorCategory.COMPUTATION,
                details=error_details,
                source="analysis_worker"
            )
        
        # Отправляем сигнал
        self.error_occurred.emit(error_code, error_message, error_details)
        
        # Завершаем текущий этап с ошибкой (но продолжаем анализ если это предупреждение)
        self._complete_stage(success=(severity == ErrorSeverity.WARNING), message=error_message)
        
        return severity
    
    def _update_row_progress(self, processed: int, total: int):
        """Обновить прогресс по строкам данных."""
        if total > 0:
            self.processed_rows = processed
            self.total_rows = total
            
            # Вычисляем процент прогресса для текущего этапа
            # (предполагаем, что обработка строк занимает 40% от общего времени)
            base_percent = 50  # Начало обработки строк
            max_percent = 90   # Конец обработки строк
            stage_percent = int(base_percent + (processed / total) * (max_percent - base_percent))
            
            message = f"Обработка данных: {processed}/{total} строк ({processed/total*100:.1f}%)"
            self._update_progress(stage_percent, message)
    
    def run(self):
        """Основной метод выполнения анализа."""
        try:
            # Этап 1: Инициализация
            self._start_stage("Инициализация анализа")
            self._update_progress(5, "Подготовка к анализу...")
            logger.info(f"Начало анализа. Параметры: парадигма={self.paradigm}, force_analyze={self.force_analyze}, enable_attack_filtering={self.enable_attack_filtering}, analysis_mode={self.analysis_mode}")
            
            # Этап 2: Загрузка данных
            self._start_stage("Загрузка данных")
            if self.df is not None:
                # Используем готовый DataFrame
                df = self.df
                self._update_progress(15, "Использование готовых данных...")
                logger.info(f"Анализ готовых данных, размер: {len(df)} строк, колонок: {len(df.columns)}")
                logger.debug(f"Колонки готовых данных: {list(df.columns)[:20]}")
            else:
                # Загружаем данные из файла
                self._update_progress(10, "Определение формата лога...")
                logger.info(f"Загрузка данных из файла: {self.file_path}")
                
                try:
                    adapter = DataAdapterFactory.create_adapter(self.file_path)
                    logger.info(f"Создан адаптер: {adapter.__class__.__name__}")
                    
                    # Используем стандартный KlinLogAdapter (V3) для логов Klin
                    if adapter.__class__.__name__ == 'KlinLogAdapter':
                        # Адаптер уже создан фабрикой как V3, ничего не меняем
                        logger.info(f"Используется {adapter.__class__.__name__} версия {adapter.metadata.get('version', 'unknown')}")
                    
                    self._update_progress(20, "Загрузка данных...")
                    df = adapter.load(self.file_path)
                    
                    if df is None or df.empty:
                        raise ValueError("Не удалось загрузить данные или DataFrame пуст")
                    
                    logger.info(f"Данные загружены, размер: {len(df)} строк, колонок: {len(df.columns)}")
                    logger.debug(f"Первые колонки загруженных данных: {list(df.columns)[:20]}")
                    
                except Exception as e:
                    severity = self._handle_error(
                        error_code="DATA_LOAD_ERROR",
                        error_message=f"Не удалось загрузить данные из файла: {self.file_path}",
                        exception=e
                    )
                    
                    # Если это критическая ошибка, прерываем анализ
                    if severity in [ErrorSeverity.CRITICAL, ErrorSeverity.ERROR]:
                        self._update_progress(100, "Ошибка загрузки данных")
                        self.finished.emit(None, "")
                        return
                    else:
                        # Если это предупреждение (принудительный анализ), продолжаем с пустыми данными
                        logger.warning("Продолжаем анализ с пустыми данными из-за принудительного анализа")
                        import pandas as pd
                        df = pd.DataFrame()
            
            self._complete_stage()
            
            # Этап 3: Маппинг полей (выполняется интегратором)
            self._start_stage("Маппинг полей")
            self._update_progress(25, "Применение маппинга полей...")
            logger.info("Маппинг полей: выполнит AnalysisIntegrator (FieldMapperV3)")
            
            self._complete_stage()
            
            # Этап 4: Анализ данных
            self._start_stage("Выполнение анализа")
            self._update_progress(30, "Инициализация анализатора...")
            logger.info(f"Инициализация интегратора анализа с параметрами: paradigm={self.paradigm}, use_adaptive_analyzers={self.use_adaptive_analyzers}, enable_attack_filtering={self.enable_attack_filtering}, analysis_mode={self.analysis_mode}")
            
            try:
                # Используем интегратор для анализа всех уровней
                integrator = AnalysisIntegrator(
                    paradigm=self.paradigm,
                    enable_reduced_analyze=self.use_reduced_analyze,
                    use_adaptive_analyzers=self.use_adaptive_analyzers,
                    enable_attack_filtering=self.enable_attack_filtering,
                    use_klinlog_processor=False,  # отключаем проблемный процессор
                    analysis_mode=self.analysis_mode,
                )
                
                # Выполняем анализ
                self._update_progress(40, "Запуск комплексного анализа...")
                logger.info(f"Запуск анализа всех уровней (use_reduced_mode={self.use_reduced_analyze}, force_analyze={self.force_analyze})")
                result = integrator.analyze_all(
                    df,
                    use_reduced_mode=self.use_reduced_analyze,
                    force_analyze=self.force_analyze
                )
                
                if result is None:
                    raise ValueError("Анализ не вернул результатов")
                
                logger.info(f"Анализ завершен, получено {len(result.levels) if hasattr(result, 'levels') else 'неизвестно'} уровней, общий скор: {result.overall_score:.2%}")
                
            except Exception as e:
                severity = self._handle_error(
                    error_code="ANALYSIS_EXECUTION_ERROR",
                    error_message="Ошибка при выполнении анализа",
                    exception=e
                )
                
                # Если это критическая ошибка, прерываем анализ
                if severity in [ErrorSeverity.CRITICAL, ErrorSeverity.ERROR]:
                    self._update_progress(100, "Ошибка анализа")
                    self.finished.emit(None, "")
                    return
                else:
                    # Если это предупреждение (принудительный анализ), продолжаем с пустым результатом
                    logger.warning("Продолжаем анализ с пустым результатом из-за принудительного анализа")
                    from gimbal_analyze.analysis.base_analyzer import AnalysisResult
                    result = AnalysisResult()
            
            self._complete_stage()
            
            # Этап 5: Генерация отчета
            self._start_stage("Генерация отчета")
            self._update_progress(90, "Формирование отчета...")
            logger.info("Генерация отчета анализа")
            
            try:
                report = integrator.generate_comprehensive_report(result)
                
                if not report:
                    raise ValueError("Не удалось сгенерировать отчет")
                
                logger.info(f"Отчет сгенерирован, длина: {len(report)} символов")
                
            except Exception as e:
                severity = self._handle_error(
                    error_code="REPORT_GENERATION_ERROR",
                    error_message="Ошибка при генерации отчета",
                    exception=e
                )
                
                # Создаем минимальный отчет в любом случае
                report = f"# Отчет анализа\n\n"
                if severity == ErrorSeverity.WARNING:
                    report += f"Анализ выполнен в режиме принудительного анализа. Возникли предупреждения:\n\n"
                else:
                    report += f"Анализ выполнен, но возникли ошибки при генерации полного отчета.\n\n"
                
                report += f"Ошибка: {str(e)}\n\n"
                report += f"Параметры анализа: парадигма={self.paradigm}, принудительный анализ={self.force_analyze}"
            
            self._complete_stage()
            
            # Завершение
            self._update_progress(100, "Анализ успешно завершен")
            logger.info(f"Анализ успешно завершен. Общий скор: {result.overall_score:.2%}, Готовность к атаке: {result.attack_readiness}")
            
            # Отправляем результаты
            self.finished.emit(result, report)
            
        except Exception as e:
            # Непредвиденная ошибка
            self._handle_error(
                error_code="UNEXPECTED_ERROR",
                error_message="Непредвиденная ошибка при выполнении анализа",
                exception=e
            )
            self._update_progress(100, "Критическая ошибка анализа")
            self.finished.emit(None, "")


class AvailabilityWorker(QThread):
    """Поток для проверки доступности данных в фоне."""
    
    # Сигналы
    progress = pyqtSignal(int, str)  # процент, сообщение
    finished = pyqtSignal(dict, dict)  # availability, summary
    
    def __init__(self, df):
        super().__init__()
        self.df = df
    
    def run(self):
        """Проверка доступности данных."""
        try:
            self.progress.emit(10, "Инициализация проверки доступности...")
            
            from gimbal_analyze.analysis.availability_detector import DataAvailabilityDetector
            from gimbal_analyze.data.synchronization.field_mapper_v3 import FieldMapperV3

            # Единственный маппер — FieldMapperV3
            field_mapper = FieldMapperV3()
            if hasattr(field_mapper, 'map_for_level'):
                df_mapped = field_mapper.map_for_level('L1', self.df)
            elif hasattr(field_mapper, 'map_fields'):
                df_mapped = field_mapper.map_fields(self.df)
            else:
                df_mapped = self.df
            
            logger.info(f"Маппинг полей завершен, колонок после маппинга: {len(df_mapped.columns)}")
            
            self.progress.emit(60, "Проверка доступности данных...")
            # Проверяем доступность данных
            detector = DataAvailabilityDetector()
            availability = detector.detect(df_mapped)
            
            self.progress.emit(90, "Формирование сводки...")
            summary = detector.get_summary(df_mapped)
            
            self.progress.emit(100, "Проверка доступности завершена")
            self.finished.emit(availability, summary)
            
        except Exception as e:
            logger.error(f"Ошибка проверки доступности: {e}")
            self.progress.emit(100, f"Ошибка: {e}")
            self.finished.emit({}, {})
