"""
Базовые классы тестов для проекта GimbalAnalyze.

Эти классы предоставляют общую функциональность для всех тестов:
- Настройка и очистка тестовой среды
- Вспомогательные методы для проверок
- Стандартные тестовые сценарии
"""

import unittest
import pytest
import pandas as pd
import numpy as np
from pathlib import Path
import tempfile
import json


# ============================================================================
# Базовый класс для всех тестов
# ============================================================================

class BaseTest(unittest.TestCase):
    """Базовый класс для всех тестов проекта."""
    
    @classmethod
    def setUpClass(cls):
        """Настройка перед всеми тестами класса."""
        cls.test_dir = Path(tempfile.mkdtemp(prefix="gimbal_test_"))
        cls._create_test_data()
    
    @classmethod
    def tearDownClass(cls):
        """Очистка после всех тестов класса."""
        import shutil
        if cls.test_dir.exists():
            shutil.rmtree(cls.test_dir)
    
    @classmethod
    def _create_test_data(cls):
        """Создает тестовые данные для всех тестов класса."""
        # Создаем тестовые CSV файлы
        cls.csv_file = cls.test_dir / "test_data.csv"
        cls._create_csv_file(cls.csv_file, num_samples=100)
        
        # Создаем тестовый JSON файл
        cls.json_file = cls.test_dir / "test_data.json"
        cls._create_json_file(cls.json_file, num_samples=50)
        
        # Создаем тестовый лог файл
        cls.log_file = cls.test_dir / "test_data.log"
        cls._create_log_file(cls.log_file, num_samples=30)
    
    @staticmethod
    def _create_csv_file(file_path, num_samples=100):
        """Создает CSV файл с тестовыми данными."""
        data = {
            'timestamp': np.arange(num_samples) * 0.01 + 1000.0,
            'roll': 5.0 * np.sin(np.arange(num_samples) * 0.1),
            'pitch': 3.0 * np.cos(np.arange(num_samples) * 0.08),
            'yaw': 2.0 * np.sin(np.arange(num_samples) * 0.05 + 0.5),
            'roll_rate': 0.5 * np.cos(np.arange(num_samples) * 0.1),
            'pitch_rate': 0.3 * np.sin(np.arange(num_samples) * 0.08),
            'yaw_rate': 0.2 * np.cos(np.arange(num_samples) * 0.05),
            'status': np.ones(num_samples)
        }
        df = pd.DataFrame(data)
        df.to_csv(file_path, index=False)
    
    @staticmethod
    def _create_json_file(file_path, num_samples=50):
        """Создает JSON файл с тестовыми данными."""
        data = {
            'timestamps': (np.arange(num_samples) * 0.01 + 1000.0).tolist(),
            'angles': {
                'roll': (5.0 * np.sin(np.arange(num_samples) * 0.1)).tolist(),
                'pitch': (3.0 * np.cos(np.arange(num_samples) * 0.08)).tolist(),
                'yaw': (2.0 * np.sin(np.arange(num_samples) * 0.05 + 0.5)).tolist()
            },
            'rates': {
                'roll': (0.5 * np.cos(np.arange(num_samples) * 0.1)).tolist(),
                'pitch': (0.3 * np.sin(np.arange(num_samples) * 0.08)).tolist(),
                'yaw': (0.2 * np.cos(np.arange(num_samples) * 0.05)).tolist()
            }
        }
        with open(file_path, 'w') as f:
            json.dump(data, f, indent=2)
    
    @staticmethod
    def _create_log_file(file_path, num_samples=30):
        """Создает лог файл с тестовыми данными."""
        with open(file_path, 'w') as f:
            f.write("# Gimbal Test Log\n")
            f.write("# Time, Roll, Pitch, Yaw\n")
            for i in range(num_samples):
                t = 1000.0 + i * 0.01
                roll = 5.0 * np.sin(i * 0.1)
                pitch = 3.0 * np.cos(i * 0.08)
                yaw = 2.0 * np.sin(i * 0.05 + 0.5)
                f.write(f"{t:.3f}, {roll:.3f}, {pitch:.3f}, {yaw:.3f}\n")
    
    def setUp(self):
        """Настройка перед каждым тестом."""
        self._test_start_time = pd.Timestamp.now()
    
    def tearDown(self):
        """Очистка после каждого теста."""
        test_duration = (pd.Timestamp.now() - self._test_start_time).total_seconds()
        if test_duration > 1.0:
            self._log_warning(f"Тест выполнялся {test_duration:.2f} секунд")
    
    def _log_warning(self, message):
        """Логирует предупреждение."""
        import warnings
        warnings.warn(message)
    
    # ============================================================================
    # Вспомогательные методы для проверок
    # ============================================================================
    
    def assertDataFrameEqual(self, df1, df2, msg=None):
        """Проверяет равенство двух DataFrame."""
        try:
            pd.testing.assert_frame_equal(df1, df2)
        except AssertionError as e:
            if msg:
                raise AssertionError(f"{msg}: {e}")
            else:
                raise
    
    def assertSeriesEqual(self, s1, s2, msg=None):
        """Проверяет равенство двух Series."""
        try:
            pd.testing.assert_series_equal(s1, s2)
        except AssertionError as e:
            if msg:
                raise AssertionError(f"{msg}: {e}")
            else:
                raise
    
    def assertDictEqual(self, d1, d2, msg=None, ignore_keys=None):
        """Проверяет равенство двух словарей с возможностью игнорирования ключей."""
        if ignore_keys:
            d1_filtered = {k: v for k, v in d1.items() if k not in ignore_keys}
            d2_filtered = {k: v for k, v in d2.items() if k not in ignore_keys}
            super().assertDictEqual(d1_filtered, d2_filtered, msg)
        else:
            super().assertDictEqual(d1, d2, msg)
    
    def assertListAlmostEqual(self, list1, list2, places=7, msg=None):
        """Проверяет равенство двух списков с плавающей точкой."""
        self.assertEqual(len(list1), len(list2), 
                        msg=f"Длины списков не равны: {len(list1)} != {len(list2)}")
        
        for i, (val1, val2) in enumerate(zip(list1, list2)):
            self.assertAlmostEqual(val1, val2, places=places,
                                 msg=f"Элемент {i} не равен: {val1} != {val2}")
    
    def assertArrayEqual(self, arr1, arr2, msg=None):
        """Проверяет равенство двух массивов numpy."""
        np.testing.assert_array_equal(arr1, arr2, err_msg=msg)
    
    def assertArrayAlmostEqual(self, arr1, arr2, decimal=7, msg=None):
        """Проверяет равенство двух массивов numpy с заданной точностью."""
        np.testing.assert_array_almost_equal(arr1, arr2, decimal=decimal, err_msg=msg)
    
    def assertInRange(self, value, min_val, max_val, msg=None):
        """Проверяет, что значение находится в заданном диапазоне."""
        if not (min_val <= value <= max_val):
            if msg is None:
                msg = f"Значение {value} не в диапазоне [{min_val}, {max_val}]"
            raise AssertionError(msg)
    
    def assertFileExists(self, file_path, msg=None):
        """Проверяет существование файла."""
        path = Path(file_path)
        if not path.exists():
            if msg is None:
                msg = f"Файл не существует: {file_path}"
            raise AssertionError(msg)
    
    def assertFileNotEmpty(self, file_path, msg=None):
        """Проверяет, что файл не пустой."""
        self.assertFileExists(file_path)
        if Path(file_path).stat().st_size == 0:
            if msg is None:
                msg = f"Файл пустой: {file_path}"
            raise AssertionError(msg)
    
    # ============================================================================
    # Методы для создания тестовых данных
    # ============================================================================
    
    def create_test_dataframe(self, num_samples=100, include_errors=False):
        """Создает тестовый DataFrame."""
        t = np.arange(num_samples) * 0.01
        data = {
            'timestamp': 1000.0 + t,
            'roll': 5.0 * np.sin(2 * np.pi * 0.5 * t),
            'pitch': 3.0 * np.cos(2 * np.pi * 0.3 * t),
            'yaw': 2.0 * np.sin(2 * np.pi * 0.2 * t + 0.5),
            'roll_rate': 5.0 * 2 * np.pi * 0.5 * np.cos(2 * np.pi * 0.5 * t),
            'pitch_rate': -3.0 * 2 * np.pi * 0.3 * np.sin(2 * np.pi * 0.3 * t),
            'yaw_rate': 2.0 * 2 * np.pi * 0.2 * np.cos(2 * np.pi * 0.2 * t + 0.5),
            'status': np.ones(num_samples)
        }
        
        if include_errors:
            # Добавляем ошибки
            error_start = num_samples // 2
            data['roll'][error_start:] += 10.0  # Ступенчатая ошибка
            data['status'][error_start:] = 0    # Статус ошибки
        
        return pd.DataFrame(data)
    
    def create_test_dict(self, num_samples=50):
        """Создает тестовый словарь с данными."""
        t = np.arange(num_samples) * 0.01
        return {
            'timestamps': (1000.0 + t).tolist(),
            'angles': {
                'roll': (5.0 * np.sin(2 * np.pi * 0.5 * t)).tolist(),
                'pitch': (3.0 * np.cos(2 * np.pi * 0.3 * t)).tolist(),
                'yaw': (2.0 * np.sin(2 * np.pi * 0.2 * t + 0.5)).tolist()
            },
            'rates': {
                'roll': (5.0 * 2 * np.pi * 0.5 * np.cos(2 * np.pi * 0.5 * t)).tolist(),
                'pitch': (-3.0 * 2 * np.pi * 0.3 * np.sin(2 * np.pi * 0.3 * t)).tolist(),
                'yaw': (2.0 * 2 * np.pi * 0.2 * np.cos(2 * np.pi * 0.2 * t + 0.5)).tolist()
            }
        }


# ============================================================================
# Базовый класс для тестов адаптеров
# ============================================================================

class BaseAdapterTest(BaseTest):
    """Базовый класс для тестов адаптеров данных."""
    
    def setUp(self):
        """Настройка перед каждым тестом."""
        super().setUp()
        self.adapter = None  # Должен быть установлен в подклассах
    
    def test_adapter_initialization(self):
        """Тест инициализации адаптера."""
        self.assertIsNotNone(self.adapter, "Адаптер не инициализирован")
        self.assertTrue(hasattr(self.adapter, 'load_data'), 
                       "Адаптер должен иметь метод load_data")
        self.assertTrue(hasattr(self.adapter, 'get_data'), 
                       "Адаптер должен иметь метод get_data")
    
    def test_load_data(self):
        """Тест загрузки данных."""
        if hasattr(self.adapter, 'file_path'):
            self.adapter.load_data()
            data = self.adapter.get_data()
            self.assertIsNotNone(data, "Данные не загружены")
            self.assertGreater(len(data), 0, "Данные пустые")
    
    def test_get_data_format(self):
        """Тест формата возвращаемых данных."""
        data = self.adapter.get_data()
        self.assertIsInstance(data, (list, dict, pd.DataFrame), 
                            "Данные должны быть list, dict или DataFrame")
    
    def test_data_consistency(self):
        """Тест согласованности данных."""
        data1 = self.adapter.get_data()
        data2 = self.adapter.get_data()
        
        if isinstance(data1, pd.DataFrame):
            self.assertDataFrameEqual(data1, data2)
        elif isinstance(data1, list):
            self.assertEqual(data1, data2)
        elif isinstance(data1, dict):
            self.assertDictEqual(data1, data2)
    
    def test_error_handling(self):
        """Тест обработки ошибок."""
        # Тест с несуществующим файлом (если применимо)
        if hasattr(self.adapter, 'file_path'):
            original_path = self.adapter.file_path
            self.adapter.file_path = "/nonexistent/file/path"
            
            with self.assertRaises(Exception):
                self.adapter.load_data()
            
            # Восстанавливаем оригинальный путь
            self.adapter.file_path = original_path


# ============================================================================
# Базовый класс для тестов анализаторов
# ============================================================================

class BaseAnalyzerTest(BaseTest):
    """Базовый класс для тестов анализаторов."""
    
    def setUp(self):
        """Настройка перед каждым тестом."""
        super().setUp()
        self.analyzer = None  # Должен быть установлен в подклассах
        self.test_data = self.create_test_dataframe(num_samples=200)
    
    def test_analyzer_initialization(self):
        """Тест инициализации анализатора."""
        self.assertIsNotNone(self.analyzer, "Анализатор не инициализирован")
        self.assertTrue(hasattr(self.analyzer, 'analyze'), 
                       "Анализатор должен иметь метод analyze")
        self.assertTrue(hasattr(self.analyzer, 'get_results'), 
                       "Анализатор должен иметь метод get_results")
    
    def test_analyze_method(self):
        """Тест метода analyze."""
        results = self.analyzer.analyze(self.test_data)
        self.assertIsNotNone(results, "Метод analyze не вернул результаты")
    
    def test_results_format(self):
        """Тест формата результатов."""
        results = self.analyzer.analyze(self.test_data)
        self.assertIsInstance(results, dict, "Результаты должны быть словарем")
        
        # Проверяем обязательные поля
        self.assertIn('status', results, "Результаты должны содержать поле 'status'")
        self.assertIn('metrics', results, "Результаты должны содержать поле 'metrics'")
        
        # Проверяем допустимые значения статуса
        valid_statuses = ['success', 'warning', 'error', 'critical']
        self.assertIn(results['status'], valid_statuses, 
                     f"Статус должен быть одним из: {valid_statuses}")
    
    def test_empty_data(self):
        """Тест с пустыми данными."""
        empty_data = pd.DataFrame()
        with self.assertRaises(ValueError):
            self.analyzer.analyze(empty_data)
    
    def test_invalid_data(self):
        """Тест с невалидными данными."""
        invalid_data = "not a dataframe"
        with self.assertRaises(TypeError):
            self.analyzer.analyze(invalid_data)
    
    def test_threshold_validation(self):
        """Тест валидации пороговых значений."""
        if hasattr(self.analyzer, 'thresholds'):
            thresholds = self.analyzer.thresholds
            self.assertIsInstance(thresholds, dict, "Пороги должны быть словарем")
            
            # Проверяем, что все значения порогов числовые
            for key, value in thresholds.items():
                if isinstance(value, (list, tuple)):
                    for item in value:
                        self.assertIsInstance(item, (int, float), 
                                            f"Элемент порога {key} должен быть числом")
                else:
                    self.assertIsInstance(value, (int, float), 
                                        f"Порог {key} должен быть числом")


# ============================================================================
# Базовый класс для интеграционных тестов
# ============================================================================

class BaseIntegrationTest(BaseTest):
    """Базовый класс для интеграционных тестов."""
    
    @classmethod
    def setUpClass(cls):
        """Настройка перед всеми тестами класса."""
        super().setUpClass()
        cls.components = {}  # Словарь для хранения компонентов системы
    
    def test_component_interaction(self):
        """Тест взаимодействия компонентов."""
        # Этот метод должен быть переопределен в подклассах
        pass
    
    def test_data_flow(self):
        """Тест потока данных между компонентами."""
        # Этот метод должен быть переопределен в подклассах
        pass
    
    def test_error_propagation(self):
        """Те