gimbal\_analyze.analysis.level5 module
=======================================

.. automodule:: gimbal_analyze.analysis.level5
   :members:
   :undoc-members:
   :show-inheritance:

Уровень 5: Баллистическая коррекция
------------------------------------

Анализатор уровня 5 выполняет анализ баллистической коррекции (Ballistic Correction) согласно методике KLIN v1.3.

Основные классы
^^^^^^^^^^^^^^^

.. autoclass:: Level5BallisticAnalyzer
   :members:
   :special-members: __init__
   :undoc-members:
   :show-inheritance:

.. autoclass:: BallisticCorrectionParameters
   :members:
   :undoc-members:
   :show-inheritance:

Метрики уровня 5
^^^^^^^^^^^^^^^^

1. **Применение баллистической коррекции**
   - Доля времени с применённой коррекцией
   - Частота переключений коррекции

2. **Компенсация внешних факторов**
   - Средняя компенсация ветра
   - Стабильность компенсации ветра
   - Средняя компенсация температуры
   - Средняя компенсация высоты

3. **Угол упреждения**
   - Средний угол упреждения
   - Стабильность угла упреждения
   - Максимальный угол упреждения

4. **Точность коррекции**
   - Точность баллистической коррекции
   - Минимальная точность коррекции
   - Доля времени с высокой точностью (>90%)

5. **Стабильность коррекции**
   - Средняя корреляция компенсаций
   - Скорость изменения угла упреждения

Пример использования
^^^^^^^^^^^^^^^^^^^^

.. code-block:: python

   from gimbal_analyze.analysis.level5 import Level5BallisticAnalyzer
   import pandas as pd
   
   # Создание анализатора
   analyzer = Level5BallisticAnalyzer(paradigm="attack")
   
   # Подготовка данных
   data = pd.DataFrame({
       'ballistic_correction_applied': [...],
       'wind_compensation': [...],
       'temperature_compensation': [...],
       'altitude_compensation': [...],
       'lead_angle': [...],
       'correction_accuracy': [...]
   })
   
   # Выполнение анализа
   result = analyzer.analyze(data)
   
   print(f"Уровень 5: {result.name}")
   print(f"Общий скор: {result.overall_score:.2%}")
   print(f"Статус: {'ПРОЙДЕНО' if result.passed else 'НЕ ПРОЙДЕНО'}")

Поля данных
^^^^^^^^^^^

Для корректного анализа уровня 5 требуются следующие поля:

- ``ballistic_correction_applied`` - применена ли баллистическая коррекция (0/1)
- ``wind_compensation`` - компенсация ветра (м/с)
- ``temperature_compensation`` - компенсация температуры (°C)
- ``altitude_compensation`` - компенсация высоты (м)
- ``lead_angle`` - угол упреждения (град)
- ``correction_accuracy`` - точность коррекции (%)

Параметры баллистической коррекции
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. autodata:: BallisticCorrectionParameters.ballistic_time
   :annotation: = 3.0

.. autodata:: BallisticCorrectionParameters.wind_speed_max
   :annotation: = 10.0

.. autodata:: BallisticCorrectionParameters.temperature_range
   :annotation: = (-20.0, 40.0)

.. autodata:: BallisticCorrectionParameters.altitude_range
   :annotation: = (0.0, 3000.0)

.. autodata:: BallisticCorrectionParameters.correction_accuracy_min
   :annotation: = 85.0

Пороги
^^^^^^

Пороги настраиваются в файле ``thresholds.json``:

.. code-block:: json

   {
     "level5": {
       "ballistic_time": 3.0,
       "wind_speed_max": 10.0,
       "correction_accuracy_min": 85.0,
       "correction_application_min": 95.0
     }
   }

Особенности анализа
^^^^^^^^^^^^^^^^^^^

1. **Зависимость от парадигмы**:
   - В парадигме "attack" требуются более высокие показатели точности
   - В парадигме "tracking" допускаются более частые переключения коррекции

2. **Компенсация внешних факторов**:
   - Анализируется независимость различных видов компенсации
   - Низкая корреляция между компенсациями указывает на хорошую независимость

3. **Стабильность коррекции**:
   - Оценивается скорость изменения угла упреждения
   - Высокая скорость может указывать на нестабильность системы