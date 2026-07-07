gimbal\_analyze.analysis.level4 module
=======================================

.. automodule:: gimbal_analyze.analysis.level4
   :members:
   :undoc-members:
   :show-inheritance:

Уровень 4: Терминальное наведение
----------------------------------

Анализатор уровня 4 выполняет анализ терминального наведения (Terminal Guidance) согласно методике KLIN v1.3.

Основные классы
^^^^^^^^^^^^^^^

.. autoclass:: Level4TrackingAnalyzer
   :members:
   :special-members: __init__
   :undoc-members:
   :show-inheritance:

Метрики уровня 4
^^^^^^^^^^^^^^^

1. **Ошибка LOS (Line of Sight)**
   - RMS ошибки LOS
   - Максимальная ошибка LOS
   - Стандартное отклонение ошибки LOS

2. **Скорость LOS**
   - Максимальная скорость LOS
   - Средняя скорость LOS
   - RMS скорости LOS

3. **Корреляционный score**
   - Средний корреляционный score
   - Минимальный корреляционный score
   - Доля времени с хорошей корреляцией (>0.7)

4. **Стабильность трекинга**
   - Доля обнаружения цели
   - Частота потерь цели
   - Средняя длительность трекинга

5. **Геометрические параметры**
   - Максимальное отклонение от центра
   - Среднее отклонение от центра
   - Амплитуда колебаний цели

Circular-aware preprocessing
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Для угловых серий уровень 4 использует circular-aware preprocessing до расчёта статистик, чтобы избежать ложных пиков на wrap-around.

.. code-block:: python

   def _prepare_angle_series(self, series: pd.Series) -> pd.Series:
       """
       Circular-aware preprocessing для угловых серий.

       Обычный std()/diff() на циклических углах даёт ложные пики на wrap-around.
       Поэтому перед расчётом метрик нужно приводить углы к непрерывной траектории.
       """
       return self._angular_jump_corrector.unwrap_series(series)


   def _angle_residual(self, target: pd.Series, actual: pd.Series) -> pd.Series:
       """
       Возвращает круговую ошибку между target и actual в непрерывном виде.
       """
       target_u = self._prepare_angle_series(target)
       actual_u = self._prepare_angle_series(actual)
       return self._circular_residual_series(target_u, actual_u)

Пример использования
^^^^^^^^^^^^^^^^^^^^

.. code-block:: python

   from gimbal_analyze.analysis.level4 import Level4TrackingAnalyzer
   import pandas as pd
   
   # Создание анализатора
   analyzer = Level4TrackingAnalyzer(paradigm="attack")
   
   # Подготовка данных
   data = pd.DataFrame({
       'los_error_deg': [...],
       'los_rate': [...],
       'target_detected': [...],
       'correlation_score': [...],
       'target_x': [...],
       'target_y': [...]
   })
   
   # Выполнение анализа
   result = analyzer.analyze(data)
   
   print(f"Уровень 4: {result.name}")
   print(f"Общий скор: {result.overall_score:.2%}")
   print(f"Статус: {'ПРОЙДЕНО' if result.passed else 'НЕ ПРОЙДЕНО'}")

Поля данных
^^^^^^^^^^^

Для корректного анализа уровня 4 требуются следующие поля:

- ``los_error_deg`` - ошибка LOS в градусах
- ``los_rate`` - скорость LOS
- ``target_detected`` - обнаружение цели (0/1)
- ``correlation_score`` - корреляционный score (0-1)
- ``target_x``, ``target_y`` - координаты цели

Пороги
^^^^^^

Пороги настраиваются в файле ``thresholds.json``:

.. code-block:: json

   {
     "level4": {
       "los_error_rms_max": 1.0,
       "los_rate_max": 5.0,
       "correlation_score_min": 0.8
     }
   }

Пороги зависят от выбранной парадигмы, но circular-aware preprocessing применяется всегда:
- **tracking**: мягче требования к устойчивости;
- **attack**: строже требования к точности.

