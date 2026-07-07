"""
Модуль обработки ошибок для GimbalAnalyze.

Предоставляет централизованную систему обработки ошибок с:
- Структурированными ошибками с кодами и уровнями
- Детализированными сообщениями
- Поддержкой graceful degradation
- Логированием и уведомлениями
"""

import logging
from enum import Enum, auto
from typing import Any, Dict, Optional, Tuple, Union
from dataclasses import dataclass, field


class ErrorSeverity(Enum):
    """Уровни серьезности ошибок."""
    CRITICAL = auto()  # Критические ошибки, блокирующие работу
    ERROR = auto()     # Ошибки, требующие внимания
    WARNING = auto()   # Предупреждения, не блокирующие
    INFO = auto()      # Информационные сообщения
    DEBUG = auto()     # Отладочные сообщения


class ErrorCategory(Enum):
    """Категории ошибок."""
    PARSING = auto()       # Ошибки парсинга данных
    VALIDATION = auto()    # Ошибки валидации
    COMPUTATION = auto()   # Ошибки вычислений
    CONFIGURATION = auto() # Ошибки конфигурации
    IO = auto()            # Ошибки ввода-вывода
    GUI = auto()           # Ошибки GUI
    NETWORK = auto()       # Сетевые ошибки
    UNKNOWN = auto()       # Неизвестные ошибки


@dataclass
class AnalysisError:
    """Структурированное представление ошибки анализа."""
    code: str
    message: str
    severity: ErrorSeverity
    category: ErrorCategory
    details: Dict[str, Any] = field(default_factory=dict)
    source: str = ""
    timestamp: float = field(default_factory=lambda: __import__('time').time())
    
    def to_dict(self) -> Dict[str, Any]:
        """Преобразовать ошибку в словарь."""
        return {
            'code': self.code,
            'message': self.message,
            'severity': self.severity.name,
            'category': self.category.name,
            'details': self.details,
            'source': self.source,
            'timestamp': self.timestamp
        }
    
    def __str__(self) -> str:
        """Строковое представление ошибки."""
        severity_str = f"[{self.severity.name}]"
        category_str = f"[{self.category.name}]"
        return f"{severity_str} {category_str} {self.code}: {self.message}"


class ErrorHandler:
    """
    Централизованный обработчик ошибок.
    
    Предоставляет методы для создания и обработки ошибок с логированием
    и поддержкой graceful degradation.
    """
    
    _instance = None
    _logger = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._initialized = True
        self._errors: list[AnalysisError] = []
        self._error_handlers: Dict[ErrorSeverity, list] = {
            ErrorSeverity.CRITICAL: [],
            ErrorSeverity.ERROR: [],
            ErrorSeverity.WARNING: [],
            ErrorSeverity.INFO: [],
            ErrorSeverity.DEBUG: [],
        }
        self._setup_logger()
    
    def _setup_logger(self):
        """Настроить логгер."""
        self._logger = logging.getLogger('gimbal_analyze.error_handler')
        self._logger.setLevel(logging.DEBUG)
        
        # Создать обработчик консоли
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        
        # Формат логов
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        console_handler.setFormatter(formatter)
        
        self._logger.addHandler(console_handler)
    
    def create_error(
        self,
        code: str,
        message: str,
        severity: ErrorSeverity = ErrorSeverity.ERROR,
        category: ErrorCategory = ErrorCategory.UNKNOWN,
        details: Optional[Dict[str, Any]] = None,
        source: str = ""
    ) -> AnalysisError:
        """
        Создать структурированную ошибку.
        
        Args:
            code: Уникальный код ошибки
            message: Сообщение об ошибке
            severity: Уровень серьезности
            category: Категория ошибки
            details: Дополнительные детали
            source: Источник ошибки
            
        Returns:
            Объект AnalysisError
        """
        error = AnalysisError(
            code=code,
            message=message,
            severity=severity,
            category=category,
            details=details or {},
            source=source
        )
        
        self._errors.append(error)
        self._log_error(error)
        self._trigger_error_handlers(error)
        
        return error
    
    def _log_error(self, error: AnalysisError):
        """Залогировать ошибку."""
        log_func = getattr(self._logger, error.severity.name.lower(), self._logger.warning)
        log_func(f"{error.code}: {error.message}")
        
        if error.details:
            log_func(f"Details: {error.details}")
    
    def _trigger_error_handlers(self, error: AnalysisError):
        """Запустить обработчики для данной ошибки."""
        for handler in self._error_handlers.get(error.severity, []):
            try:
                handler(error)
            except Exception as e:
                self._logger.error(f"Error in error handler: {e}")
    
    def register_handler(self, severity: ErrorSeverity, handler):
        """
        Зарегистрировать обработчик ошибок для уровня серьезности.
        
        Args:
            severity: Уровень серьезности
            handler: Функция-обработчик (принимает AnalysisError)
        """
        if severity in self._error_handlers:
            self._error_handlers[severity].append(handler)
    
    def get_errors(self, severity: Optional[ErrorSeverity] = None) -> list[AnalysisError]:
        """
        Получить список ошибок.
        
        Args:
            severity: Фильтр по уровню серьезности (если None - все)
            
        Returns:
            Список ошибок
        """
        if severity is None:
            return self._errors.copy()
        return [e for e in self._errors if e.severity == severity]
    
    def clear_errors(self):
        """Очистить список зарегистрированных ошибок."""
        self._errors.clear()
    
    def has_errors(self, severity: Optional[ErrorSeverity] = None) -> bool:
        """
        Проверить наличие ошибок.
        
        Args:
            severity: Фильтр по уровню серьезности
            
        Returns:
            True если есть ошибки
        """
        errors = self.get_errors(severity)
        return len(errors) > 0
    
    def get_summary(self) -> Dict[str, int]:
        """
        Получить сводку по ошибкам.
        
        Returns:
            Словарь с количеством ошибок по уровням
        """
        summary = {severity.name: 0 for severity in ErrorSeverity}
        for error in self._errors:
            summary[error.severity.name] += 1
        return summary
    
    def handle_exception(
        self,
        exception: Exception,
        code: str,
        message: str,
        severity: ErrorSeverity = ErrorSeverity.ERROR,
        category: ErrorCategory = ErrorCategory.UNKNOWN,
        details: Optional[Dict[str, Any]] = None,
        source: str = ""
    ) -> AnalysisError:
        """
        Обработать исключение и создать ошибку.
        
        Args:
            exception: Исключение для обработки
            code: Код ошибки
            message: Сообщение об ошибке
            severity: Уровень серьезности
            category: Категория ошибки
            details: Дополнительные детали
            source: Источник ошибки
            
        Returns:
            Объект AnalysisError
        """
        error_details = {
            'exception_type': type(exception).__name__,
            'exception_message': str(exception),
            'exception_traceback': None
        }
        
        # Добавить трассировку только для DEBUG уровня
        if severity == ErrorSeverity.DEBUG:
            import traceback
            error_details['exception_traceback'] = traceback.format_exc()
        
        if details:
            error_details.update(details)
        
        return self.create_error(
            code=code,
            message=message,
            severity=severity,
            category=category,
            details=error_details,
            source=source
        )
    
    def safe_execute(
        self,
        func,
        error_code: str,
        error_message: str,
        severity: ErrorSeverity = ErrorSeverity.ERROR,
        category: ErrorCategory = ErrorCategory.UNKNOWN,
        default_return: Any = None,
        source: str = ""
    ):
        """
        Безопасное выполнение функции с обработкой ошибок.
        
        Args:
            func: Функция для выполнения
            error_code: Код ошибки
            error_message: Сообщение об ошибке
            severity: Уровень серьезности
            category: Категория ошибки
            default_return: Значение по умолчанию при ошибке
            source: Источник ошибки
            
        Returns:
            Результат функции или default_return при ошибке
        """
        try:
            return func()
        except Exception as e:
            self.handle_exception(
                exception=e,
                code=error_code,
                message=error_message,
                severity=severity,
                category=category,
                source=source
            )
            return default_return
    
    def graceful_fallback(
        self,
        primary_func,
        fallback_func,
        error_code: str,
        error_message: str,
        severity: ErrorSeverity = ErrorSeverity.WARNING,
        category: ErrorCategory = ErrorCategory.PARSING,
        source: str = ""
    ):
        """
        Graceful fallback - попытка основной функции, при ошибке - альтернатива.
        
        Args:
            primary_func: Основная функция
            fallback_func: Функция-альтернатива
            error_code: Код ошибки
            error_message: Сообщение об ошибке
            severity: Уровень серьезности
            category: Категория ошибки
            source: Источник ошибки
            
        Returns:
            Результат выполнения (первой успешной функции)
        """
        try:
            return primary_func()
        except Exception as e:
            self.handle_exception(
                exception=e,
                code=error_code,
                message=f"{error_message}. Используется fallback.",
                severity=severity,
                category=category,
                source=source
            )
            try:
                return fallback_func()
            except Exception as fallback_e:
                self.handle_exception(
                    exception=fallback_e,
                    code=f"{error_code}_FALLBACK",
                    message=f"Fallback также не удался: {fallback_e}",
                    severity=ErrorSeverity.ERROR,
                    category=category,
                    source=source
                )
                return None


# Глобальный экземпляр обработчика ошибок
_error_handler = ErrorHandler()


def get_error_handler() -> ErrorHandler:
    """Получить глобальный экземпляр обработчика ошибок."""
    return _error_handler


# Удобные функции-обёртки для создания ошибок
def create_error(
    code: str,
    message: str,
    severity: ErrorSeverity = ErrorSeverity.ERROR,
    category: ErrorCategory = ErrorCategory.UNKNOWN,
    details: Optional[Dict[str, Any]] = None,
    source: str = ""
) -> AnalysisError:
    """Создать ошибку через глобальный обработчик."""
    return get_error_handler().create_error(
        code=code,
        message=message,
        severity=severity,
        category=category,
        details=details,
        source=source
    )


def handle_exception(
    exception: Exception,
    code: str,
    message: str,
    severity: ErrorSeverity = ErrorSeverity.ERROR,
    category: ErrorCategory = ErrorCategory.UNKNOWN,
    details: Optional[Dict[str, Any]] = None,
    source: str = ""
) -> AnalysisError:
    """Обработать исключение через глобальный обработчик."""
    return get_error_handler().handle_exception(
        exception=exception,
        code=code,
        message=message,
        severity=severity,
        category=category,
        details=details,
        source=source
    )


def safe_execute(
    func,
    error_code: str,
    error_message: str,
    severity: ErrorSeverity = ErrorSeverity.ERROR,
    category: ErrorCategory = ErrorCategory.UNKNOWN,
    default_return: Any = None,
    source: str = ""
):
    """Безопасное выполнение через глобальный обработчик."""
    return get_error_handler().safe_execute(
        func=func,
        error_code=error_code,
        error_message=error_message,
        severity=severity,
        category=category,
        default_return=default_return,
        source=source
    )


def graceful_fallback(
    primary_func,
    fallback_func,
    error_code: str,
    error_message: str,
    severity: ErrorSeverity = ErrorSeverity.WARNING,
    category: ErrorCategory = ErrorCategory.PARSING,
    source: str = ""
):
    """Graceful fallback через глобальный обработчик."""
    return get_error_handler().graceful_fallback(
        primary_func=primary_func,
        fallback_func=fallback_func,
        error_code=error_code,
        error_message=error_message,
        severity=severity,
        category=category,
        source=source
    )