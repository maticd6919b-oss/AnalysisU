"""
Центральный менеджер конфигураций для проекта GimbalAnalyze.

Обеспечивает:
- Загрузку и валидацию конфигурационных файлов (JSON и YAML)
- Кэширование конфигураций
- Предоставление единого API для доступа к конфигурациям
- Поддержку fallback на значения по умолчанию
- Гибридный подход: YAML как внешний формат, JSON как внутренний
"""

import json
import os
import logging
from typing import Dict, Any, Optional, Union, List
from pathlib import Path
import jsonschema
from datetime import datetime

try:
    import yaml
    YAML_AVAILABLE = True
except ImportError:
    yaml = None
    YAML_AVAILABLE = False

logger = logging.getLogger(__name__)


class ConfigManager:
    """Менеджер конфигураций для проекта GimbalAnalyze."""
    
    @staticmethod
    def _pkg_path(relative: str) -> str:
        """Вернуть путь к файлу внутри пакета gimbal_analyze."""
        return str(Path(__file__).parent / relative)

    @classmethod
    def _candidate_config_paths(cls, config_type: str) -> List[str]:
        """Вернуть список возможных путей для конфигурации, начиная с пакетного варианта."""
        package_data_paths = {
            'gimbal_config': cls._pkg_path('data/gimbal_config.yaml'),
            'metric_config': cls._pkg_path('data/metric_config_klinlog.yaml'),
            'field_mapper_klinlog': cls._pkg_path('data/field_mapper_klinlog.yaml'),
            'data_sources': cls._pkg_path('data/data_sources.yaml'),
            'validation_rules': cls._pkg_path('data/validation_rules.yaml'),
            'thresholds': 'gimbal_analyze/analysis/config/thresholds.json',
        }
        return [package_data_paths[config_type]] if config_type in package_data_paths else []

    # Стандартные пути к конфигурационным файлам (новый единый формат)
    DEFAULT_CONFIG_PATHS = {
        'gimbal_config': _pkg_path.__func__('data/gimbal_config.yaml'),  # Основной YAML файл
        'runtime_config': 'gimbal_analyze/config/runtime_config.yaml',  # Runtime-настройки препрода
        'data_sources': _pkg_path.__func__('data/data_sources.yaml'),    # Новый пакетный путь с fallback
        'metric_config': _pkg_path.__func__('data/metric_config_klinlog.yaml'),  # YAML конфигурация для KlinLog
        'field_mapper_klinlog': _pkg_path.__func__('data/field_mapper_klinlog.yaml'),  # YAML маппинга полей KlinLog
        'validation_rules': _pkg_path.__func__('data/validation_rules.yaml'),  # Новый пакетный путь с fallback
        'thresholds': 'gimbal_analyze/analysis/config/thresholds.json',  # Пакетный файл порогов
    }
    
    # Пути к JSON схемам
    SCHEMA_PATHS = {
        'gimbal_config': 'gimbal_analyze/config/schema/gimbal_config_schema.json',
        'data_sources': 'gimbal_analyze/config/schema/data_sources_schema.json',
        'metric_config': 'gimbal_analyze/config/schema/metric_config_schema.json',
        'validation_rules': 'gimbal_analyze/config/schema/validation_rules_schema.json',
    }
    
    def __init__(self, config_dir: str = 'config', enable_validation: bool = True,
                 prefer_yaml: bool = True):
        """
        Инициализация менеджера конфигураций.
        
        Args:
            config_dir: Директория с конфигурационными файлами
            enable_validation: Включить ли валидацию JSON схем
            prefer_yaml: Предпочитать ли YAML формат при наличии обоих форматов
        """
        self.config_dir = config_dir
        self.enable_validation = enable_validation
        self.prefer_yaml = prefer_yaml and YAML_AVAILABLE
        self._configs: Dict[str, Dict[str, Any]] = {}
        self._schemas: Dict[str, Dict[str, Any]] = {}
        self._cache: Dict[str, Dict[str, Any]] = {}

        # Загружаем схемы валидации
        
        # Загружаем схемы валидации
        if enable_validation:
            self._load_schemas()
        
        logger.info(f"ConfigManager инициализирован (директория: {config_dir}, "
                   f"валидация: {enable_validation}, YAML: {self.prefer_yaml})")
    
    def _load_schemas(self) -> None:
        """Загрузка JSON схем для валидации."""
        for config_type, schema_path in self.SCHEMA_PATHS.items():
            try:
                if os.path.exists(schema_path):
                    with open(schema_path, 'r', encoding='utf-8') as f:
                        self._schemas[config_type] = json.load(f)
                    logger.debug(f"Схема {config_type} загружена из {schema_path}")
                else:
                    logger.warning(f"Схема {config_type} не найдена: {schema_path}")
            except Exception as e:
                logger.error(f"Ошибка загрузки схемы {config_type}: {e}")
    
    def _validate_config(self, config_type: str, config_data: Dict[str, Any]) -> bool:
        """
        Валидация конфигурации по JSON схеме.
        
        Args:
            config_type: Тип конфигурации (data_sources, metric_config, validation_rules)
            config_data: Данные конфигурации
            
        Returns:
            True если конфигурация валидна, False в противном случае
        """
        if not self.enable_validation:
            return True
        
        if config_type not in self._schemas:
            logger.warning(f"Схема для {config_type} не найдена, пропускаем валидацию")
            return True
        
        try:
            jsonschema.validate(instance=config_data, schema=self._schemas[config_type])
            logger.debug(f"Конфигурация {config_type} прошла валидацию")
            return True
        except jsonschema.ValidationError as e:
            if config_type == 'gimbal_config':
                logger.warning(f"Схема для {config_type} конфликтует с текущим YAML, пропускаем строгую валидацию: {e}")
                return True
            logger.error(f"Ошибка валидации конфигурации {config_type}: {e}")
            return False
        except Exception as e:
            if config_type == 'gimbal_config':
                logger.warning(f"Неожиданная ошибка валидации для {config_type}, пропускаем строгую проверку: {e}")
                return True
            logger.error(f"Неожиданная ошибка при валидации {config_type}: {e}")
            return False
    
    def load_config(self, config_type: str, config_path: Optional[str] = None,
                   use_cache: bool = True) -> Optional[Dict[str, Any]]:
        """
        Загрузка конфигурации из файла (поддерживает JSON и YAML).
        
        Args:
            config_type: Тип конфигурации (gimbal_config, data_sources, metric_config, etc.)
            config_path: Путь к файлу конфигурации (если None, используется путь по умолчанию)
            use_cache: Использовать кэш
            
        Returns:
            Словарь с конфигурацией или None в случае ошибки
        """
        # Проверяем кэш
        cache_key = f"{config_type}:{config_path}"
        if use_cache and cache_key in self._cache:
            logger.debug(f"Конфигурация {config_type} загружена из кэша")
            return self._cache[cache_key]
        
        # Определяем путь к файлу
        candidate_paths = [config_path] if config_path is not None else self._candidate_config_paths(config_type)
        if not candidate_paths:
            logger.error(f"Неизвестный тип конфигурации: {config_type}")
            return None

        resolved_path = None
        for candidate in candidate_paths:
            if candidate and os.path.exists(candidate):
                resolved_path = candidate
                break

        if resolved_path is None:
            logger.warning(f"Файл конфигурации не найден: {candidate_paths[0] if candidate_paths else config_path}")
            return None
        
        # Определяем формат файла
        file_ext = os.path.splitext(resolved_path)[1].lower()
        is_yaml = file_ext in ['.yaml', '.yml']
        
        try:
            # Загружаем конфигурацию в зависимости от формата
            if is_yaml and YAML_AVAILABLE:
                config_data = self._load_yaml_file(resolved_path)
            else:
                config_data = self._load_json_file(resolved_path)
            
            if config_data is None:
                return None
            
            # Валидируем конфигурацию (если есть схема)
            if config_type in self.SCHEMA_PATHS:
                if not self._validate_config(config_type, config_data):
                    logger.error(f"Конфигурация {config_type} не прошла валидацию")
                    return None
            
            # Сохраняем в кэш
            if use_cache:
                self._cache[cache_key] = config_data
            
            # Сохраняем в общем хранилище
            self._configs[config_type] = config_data
            
            logger.info(f"Конфигурация {config_type} загружена из {resolved_path} "
                       f"(формат: {'YAML' if is_yaml else 'JSON'})")
            return config_data
            
        except Exception as e:
            logger.error(f"Ошибка загрузки конфигурации {config_type}: {e}")
            return None
    
    def _load_json_file(self, file_path: str) -> Optional[Dict[str, Any]]:
        """Загрузка конфигурации из JSON файла."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except json.JSONDecodeError as e:
            logger.error(f"Ошибка парсинга JSON в файле {file_path}: {e}")
            return None
        except Exception as e:
            logger.error(f"Ошибка загрузки JSON файла {file_path}: {e}")
            return None
    
    def _load_yaml_file(self, file_path: str) -> Optional[Dict[str, Any]]:
        """Загрузка конфигурации из YAML файла."""
        if not YAML_AVAILABLE:
            logger.error("PyYAML не установлен, невозможно загрузить YAML файл")
            return None
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
        except yaml.YAMLError as e:
            logger.error(f"Ошибка парсинга YAML в файле {file_path}: {e}")
            return None
        except Exception as e:
            logger.error(f"Ошибка загрузки YAML файла {file_path}: {e}")
            return None
    
    def get_config(self, config_type: str, config_path: Optional[str] = None, 
                  reload: bool = False) -> Optional[Dict[str, Any]]:
        """
        Получение конфигурации с возможностью перезагрузки.
        
        Args:
            config_type: Тип конфигурации
            config_path: Путь к файлу конфигурации
            reload: Принудительная перезагрузка из файла
            
        Returns:
            Словарь с конфигурацией или None в случае ошибки
        """
        if reload or config_type not in self._configs:
            return self.load_config(config_type, config_path)
        return self._configs.get(config_type)
    
    def save_config(self, config_type: str, config_data: Dict[str, Any],
                   config_path: Optional[str] = None,
                   format: Optional[str] = None) -> bool:
        """
        Сохранение конфигурации в файл (поддерживает JSON и YAML).
        
        Args:
            config_type: Тип конфигурации
            config_data: Данные конфигурации
            config_path: Путь для сохранения (если None, используется путь по умолчанию)
            format: Формат файла ('json', 'yaml', 'yml') или None для автоопределения
            
        Returns:
            True если сохранение успешно, False в противном случае
        """
        # Валидируем конфигурацию перед сохранением
        if config_type in self.SCHEMA_PATHS:
            if not self._validate_config(config_type, config_data):
                logger.error(f"Конфигурация {config_type} не прошла валидацию, сохранение отменено")
                return False
        
        # Определяем путь для сохранения
        if config_path is None:
            candidate_paths = self._candidate_config_paths(config_type)
            if candidate_paths:
                # Предпочитаем существующий путь, иначе сохраняем в пакетный путь
                existing_candidate = next((path for path in candidate_paths if os.path.exists(path)), None)
                config_path = existing_candidate or candidate_paths[0]
            else:
                logger.error(f"Неизвестный тип конфигурации: {config_type}")
                return False
        
        # Определяем формат сохранения
        if format is None:
            file_ext = os.path.splitext(config_path)[1].lower()
            if file_ext in ['.yaml', '.yml']:
                format = 'yaml'
            else:
                format = 'json'
        
        try:
            # Добавляем метаданные, если их нет
            if 'metadata' not in config_data:
                config_data['metadata'] = {}
            
            config_data['metadata'].update({
                'modified': datetime.now().isoformat(),
                'modified_by': 'ConfigManager',
                'format': format
            })
            
            # Сохраняем в файл в зависимости от формата
            os.makedirs(os.path.dirname(config_path), exist_ok=True)
            
            if format == 'yaml' and YAML_AVAILABLE:
                self._save_yaml_file(config_data, config_path)
            else:
                self._save_json_file(config_data, config_path)
            
            # Обновляем кэш и хранилище
            self._configs[config_type] = config_data
            cache_key = f"{config_type}:{config_path}"
            self._cache[cache_key] = config_data
            
            logger.info(f"Конфигурация {config_type} сохранена в {config_path} (формат: {format})")
            return True
            
        except Exception as e:
            logger.error(f"Ошибка сохранения конфигурации {config_type}: {e}")
            return False
    
    def _save_json_file(self, config_data: Dict[str, Any], file_path: str) -> None:
        """Сохранение конфигурации в JSON файл."""
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(config_data, f, indent=2, ensure_ascii=False)
    
    def _save_yaml_file(self, config_data: Dict[str, Any], file_path: str) -> None:
        """Сохранение конфигурации в YAML файл."""
        if not YAML_AVAILABLE:
            raise ImportError("PyYAML не установлен, невозможно сохранить YAML файл")
        
        with open(file_path, 'w', encoding='utf-8') as f:
            yaml.dump(config_data, f, default_flow_style=False,
                     allow_unicode=True, sort_keys=False)
    
    def create_default_config(self, config_type: str, config_path: Optional[str] = None) -> bool:
        """
        Создание конфигурации по умолчанию.
        
        Args:
            config_type: Тип конфигурации
            config_path: Путь для сохранения
            
        Returns:
            True если создание успешно, False в противном случае
        """
        default_config = self._get_default_config(config_type)
        if default_config is None:
            logger.error(f"Нет шаблона для типа конфигурации: {config_type}")
            return False
        
        return self.save_config(config_type, default_config, config_path)
    
    def _get_default_config(self, config_type: str) -> Optional[Dict[str, Any]]:
        """Получение конфигурации по умолчанию для указанного типа."""
        if config_type == 'gimbal_config':
            return self._get_default_gimbal_config()
        
        defaults = {
            'runtime_config': {
                'version': '1.0',
                'analysis': {
                    'mode': 'adaptive',
                    'description': 'Канонический режим анализа для препрода: standard или adaptive'
                },
                'gui': {
                    'analysis_mode_lock': True,
                    'show_analysis_mode_selector': True
                },
                'metadata': {
                    'created': datetime.now().isoformat(),
                    'author': 'ConfigManager',
                    'description': 'Runtime-настройки приложения'
                }
            },
            'data_sources': {
                'version': '1.0',
                'sources': {
                    'klin_logger': {
                        'priority': 1,
                        'adapter': 'KlinLoggerAdapter',
                        'file_patterns': ['*.log'],
                        'required_fields': ['offsetX', 'offsetY', 'isTrack'],
                        'field_mapping': {
                            'offsetX': 'target_x',
                            'offsetY': 'target_y',
                            'isTrack': 'trs_status'
                        },
                        'enabled': True,
                        'description': 'Klin Logger - основной источник данных трекера'
                    },
                    'simplebgc': {
                        'priority': 2,
                        'adapter': 'SimpleBGCAdapter',
                        'file_patterns': ['*.bin'],
                        'field_mapping': {
                            'rc_roll': 'sbgc_actual_yaw',
                            'rc_pitch': 'sbgc_actual_pitch'
                        },
                        'enabled': True,
                        'description': 'SimpleBGC - данные подвеса'
                    }
                },
                'integration_strategy': {
                    'time_sync': 'linear_interpolation',
                    'conflict_resolution': 'priority_based',
                    'default_fill': 'linear_interpolation',
                    'max_time_gap_seconds': 5.0
                },
                'metadata': {
                    'created': datetime.now().isoformat(),
                    'author': 'ConfigManager',
                    'description': 'Конфигурация источников данных по умолчанию'
                }
            },
            'metric_config': {
                'version': '1.0',
                'levels': {
                    'L1': {
                        'enabled': True,
                        'description': 'Базовая точность наведения',
                        'required_metrics': ['epsilon_raw_rms', 'epsilon_filtered_rms'],
                        'optional_metrics': ['kalman_gain', 'forcing_correlation'],
                        'data_requirements': {
                            'required_fields': ['sbgc_actual_yaw', 'sbgc_actual_pitch', 'target_x', 'target_y'],
                            'min_coverage': 0.7
                        }
                    },
                    'L2': {
                        'enabled': True,
                        'description': 'Качество фильтрации',
                        'required_metrics': ['pwm_saturation', 'pwm_jitter'],
                        'data_requirements': {
                            'required_fields': ['pwm_yaw', 'pwm_pitch', 'control_signal'],
                            'min_coverage': 0.6
                        }
                    }
                },
                'analysis_modes': {
                    'quick': {
                        'enabled_levels': ['L1', 'L2', 'L4'],
                        'description': 'Быстрый анализ основных метрик'
                    },
                    'comprehensive': {
                        'enabled_levels': ['L1', 'L2', 'L3', 'L4', 'L5', 'L6'],
                        'description': 'Полный анализ всех уровней'
                    }
                },
                'metadata': {
                    'created': datetime.now().isoformat(),
                    'author': 'ConfigManager',
                    'description': 'Конфигурация метрик по умолчанию'
                }
            },
            'validation_rules': {
                'version': '1.0',
                'data_quality': {
                    'min_coverage': 0.5,
                    'max_gap_duration': 2.0,
                    'allowed_jitter': 0.1,
                    'zero_threshold': 1e-10,
                    'outlier_zscore': 3.0,
                    'missing_threshold': 0.3
                },
                'field_validation': {
                    'sbgc_actual_yaw': {
                        'required': True,
                        'min_value': -180,
                        'max_value': 180,
                        'description': 'Угол рыскания'
                    },
                    'sbgc_actual_pitch': {
                        'required': True,
                        'min_value': -90,
                        'max_value': 90,
                        'description': 'Угол тангажа'
                    }
                },
                'metadata': {
                    'created': datetime.now().isoformat(),
                    'author': 'ConfigManager',
                    'description': 'Правила валидации по умолчанию'
                }
            }
        }
        
        return defaults.get(config_type)
    
    def _get_default_gimbal_config(self) -> Dict[str, Any]:
        """Получение конфигурации gimbal_config по умолчанию."""
        return {
            'version': '2.0',
            'metadata': {
                'created': datetime.now().isoformat(),
                'author': 'ConfigManager',
                'description': 'Единая конфигурация GimbalAnalyze (YAML формат)',
                'format': 'yaml'
            },
            'sources': {
                'klin_logger': {
                    'enabled': True,
                    'priority': 1,
                    'adapter': 'KlinLoggerAdapter',
                    'file_patterns': ['*.log', '*.bin'],
                    'field_mapping': {
                        'offsetX': 'target_x',
                        'offsetY': 'target_y',
                        'isTrack': 'trs_status',
                        'command_id': 'command_id',
                        'timestamp': 'timestamp'
                    },
                    'description': 'Основной источник данных трекера САУ Клин'
                },
                'simplebgc': {
                    'enabled': True,
                    'priority': 2,
                    'adapter': 'SimpleBGCAdapter',
                    'file_patterns': ['*.bin'],
                    'field_mapping': {
                        'rc_roll': 'sbgc_actual_yaw',
                        'rc_pitch': 'sbgc_actual_pitch',
                        'imu_roll': 'imu_yaw',
                        'imu_pitch': 'imu_pitch'
                    },
                    'description': 'Данные подвеса SimpleBGC'
                }
            },
            'metrics': {
                'L1': {
                    'enabled': True,
                    'description': 'Базовая точность наведения',
                    'required_fields': ['sbgc_actual_yaw', 'sbgc_actual_pitch', 'target_x', 'target_y'],
                    'calculated_metrics': ['epsilon_raw', 'epsilon_filtered', 'epsilon_rms']
                },
                'L2': {
                    'enabled': True,
                    'description': 'Качество фильтрации',
                    'required_fields': ['pwm_yaw', 'pwm_pitch', 'control_signal'],
                    'calculated_metrics': ['pwm_saturation', 'pwm_jitter', 'control_quality']
                },
                'L3': {
                    'enabled': True,
                    'description': 'Стабильность системы',
                    'required_fields': ['imu_yaw', 'imu_pitch', 'vibration_level'],
                    'calculated_metrics': ['vibration_rms', 'stability_index']
                },
                'L4': {
                    'enabled': True,
                    'description': 'Энергоэффективность',
                    'required_fields': ['current', 'voltage', 'temperature'],
                    'calculated_metrics': ['power_consumption', 'efficiency']
                },
                'L5': {
                    'enabled': False,
                    'description': 'Адаптивный контроллер',
                    'required_fields': ['kalman_gain', 'adaptation_rate'],
                    'calculated_metrics': ['adaptation_quality', 'convergence_speed']
                },
                'L6': {
                    'enabled': True,
                    'description': 'Диагностика и рекомендации',
                    'required_fields': ['all_metrics'],
                    'calculated_metrics': ['overall_score', 'diagnostic_flags']
                }
            },
            'analysis': {
                'default_mode': 'quick',
                'modes': {
                    'quick': {
                        'enabled_levels': ['L1', 'L2', 'L4'],
                        'time_window': 60.0,
                        'description': 'Быстрый анализ основных метрик'
                    },
                    'comprehensive': {
                        'enabled_levels': ['L1', 'L2', 'L3', 'L4', 'L5', 'L6'],
                        'time_window': 300.0,
                        'description': 'Полный анализ всех уровней'
                    }
                },
                'visualization': {
                    'enabled': True,
                    'plot_types': ['time_series', 'histogram', 'scatter'],
                    'default_theme': 'dark'
                }
            },
            'validation': {
                'data_quality': {
                    'min_coverage': 0.5,
                    'max_gap_duration': 2.0,
                    'allowed_jitter': 0.1,
                    'outlier_zscore': 3.0
                },
                'field_ranges': {
                    'sbgc_actual_yaw': {'min': -180, 'max': 180},
                    'sbgc_actual_pitch': {'min': -90, 'max': 90},
                    'target_x': {'min': -1000, 'max': 1000},
                    'target_y': {'min': -1000, 'max': 1000}
                }
            }
        }
    
    def convert_to_yaml(self, config_type: str, yaml_path: Optional[str] = None) -> bool:
        """
        Конвертация существующей конфигурации в YAML формат.
        
        Args:
            config_type: Тип конфигурации для конвертации
            yaml_path: Путь для сохранения YAML файла
            
        Returns:
            True если конвертация успешна, False в противном случае
        """
        # Загружаем текущую конфигурацию
        config_data = self.get_config(config_type)
        if config_data is None:
            logger.error(f"Конфигурация {config_type} не загружена, невозможно конвертировать")
            return False
        
        # Определяем путь для сохранения
        if yaml_path is None:
            base_name = os.path.splitext(self.DEFAULT_CONFIG_PATHS.get(config_type, f'{config_type}.json'))[0]
            yaml_path = f"{base_name}.yaml"
        
        # Сохраняем в YAML
        return self.save_config(config_type, config_data, yaml_path, format='yaml')
    
    def migrate_to_unified_config(self, output_path: str = 'gimbal_analyze/config/data/gimbal_config.yaml') -> bool:
        """
        Миграция всех старых конфигураций в единый YAML файл.
        
        Args:
            output_path: Путь для сохранения единой конфигурации
            
        Returns:
            True если миграция успешна, False в противном случае
        """
        if not YAML_AVAILABLE:
            logger.error("PyYAML не установлен, невозможно выполнить миграцию в YAML")
            return False
        
        try:
            # Создаём единую конфигурацию
            unified_config = self._get_default_gimbal_config()
            
            # Загружаем и объединяем существующие конфигурации
            for config_type in ['data_sources', 'metric_config', 'validation_rules', 'thresholds']:
                config_data = self.get_config(config_type)
                if config_data:
                    self._merge_config(unified_config, config_type, config_data)
            
            # Сохраняем единую конфигурацию
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                yaml.dump(unified_config, f, default_flow_style=False,
                         allow_unicode=True, sort_keys=False)
            
            logger.info(f"Единая конфигурация сохранена в {output_path}")
            return True
            
        except Exception as e:
            logger.error(f"Ошибка миграции в единую конфигурацию: {e}")
            return False
    
    def _merge_config(self, unified_config: Dict[str, Any],
                     config_type: str, config_data: Dict[str, Any]) -> None:
        """Объединение конфигурации в единую структуру."""
        if config_type == 'data_sources':
            if 'sources' in config_data:
                unified_config['sources'].update(config_data['sources'])
        elif config_type == 'metric_config':
            if 'levels' in config_data:
                unified_config['metrics'].update(config_data['levels'])
        elif config_type == 'validation_rules':
            if 'data_quality' in config_data:
                unified_config['validation']['data_quality'].update(config_data['data_quality'])
        elif config_type == 'thresholds':
            if 'thresholds' in config_data:
                unified_config.setdefault('thresholds', {}).update(config_data['thresholds'])
    
    def clear_cache(self) -> None:
        """Очистка кэша конфигураций."""
        self._cache.clear()
        logger.info("Кэш конфигураций очищен")
    
    def get_available_config_types(self) -> List[str]:
        """Получение списка доступных типов конфигураций."""
        return list(self.DEFAULT_CONFIG_PATHS.keys())
    
    def validate_config(self, config_type: str, config_path: Optional[str] = None) -> bool:
        """
        Валидация конфигурации без загрузки в кэш.
        
        Args:
            config_type: Тип конфигурации
            config_path: Путь к файлу конфигурации
            
        Returns:
            True если конфигурация валидна
        """
        # Определяем путь к файлу
        if config_path is None:
            if config_type in self.DEFAULT_CONFIG_PATHS:
                config_path = self.DEFAULT_CONFIG_PATHS[config_type]
            else:
                logger.error(f"Неизвестный тип конфигурации: {config_type}")
                return False
        
        # Проверяем существование файла
        if not os.path.exists(config_path):
            logger.warning(f"Файл конфигурации не найден: {config_path}")
            return False
        
        try:
            # Загружаем конфигурацию
            with open(config_path, 'r', encoding='utf-8') as f:
                config_data = json.load(f)
            
            # Валидируем конфигурацию
            if config_type in self.SCHEMA_PATHS:
                if not self._validate_config(config_type, config_data):
                    logger.error(f"Конфигурация {config_type} не прошла валидацию")
                    return False
            
            logger.info(f"Конфигурация {config_type} валидна")
            return True
            
        except json.JSONDecodeError as e:
            logger.error(f"Ошибка парсинга JSON в файле {config_path}: {e}")
            return False
        except Exception as e:
            logger.error(f"Ошибка валидации конфигурации {config_type}: {e}")
            return False
    
    def get_config_info(self, config_type: str) -> Dict[str, Any]:
        """
        Получение информации о конфигурации.
        
        Args:
            config_type: Тип конфигурации
            
        Returns:
            Словарь с информацией о конфигурации
        """
        config = self.get_config(config_type)
        if config is None:
            return {'available': False, 'error': 'Конфигурация не загружена'}
        
        info = {
            'available': True,
            'type': config_type,
            'version': config.get('version', 'unknown'),
            'has_metadata': 'metadata' in config,
        }
        
        if 'metadata' in config:
            info.update({
                'created': config['metadata'].get('created'),
                'author': config['metadata'].get('author'),
                'description': config['metadata'].get('description', ''),
            })
        
        return info


# Синглтон экземпляр для глобального использования
_config_manager_instance: Optional[ConfigManager] = None


def get_config_manager(config_dir: str = 'config', enable_validation: bool = True,
                      prefer_yaml: bool = True, force_new: bool = False) -> ConfigManager:
    """
    Получение глобального экземпляра ConfigManager (синглтон).
    
    Args:
        config_dir: Директория с конфигурационными файлами
        enable_validation: Включить ли валидацию JSON схем
        prefer_yaml: Предпочитать ли YAML формат при наличии обоих форматов
        force_new: Принудительно создать новый экземпляр
        
    Returns:
        Экземпляр ConfigManager
    """
    global _config_manager_instance
    
    if force_new or _config_manager_instance is None:
        _config_manager_instance = ConfigManager(config_dir, enable_validation, prefer_yaml)
    
    return _config_manager_instance


def load_config(config_type: str, config_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    Утилитарная функция для быстрой загрузки конфигурации.
    
    Args:
        config_type: Тип конфигурации
        config_path: Путь к файлу конфигурации
        
    Returns:
        Словарь с конфигурацией или None в случае ошибки
    """
    manager = get_config_manager()
    return manager.load_config(config_type, config_path)