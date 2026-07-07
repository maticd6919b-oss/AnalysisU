gimbal\_analyze.analysis.level6 module
=======================================

.. automodule:: gimbal_analyze.analysis.level6
   :members:
   :undoc-members:
   :show-inheritance:

Уровень 6: Боевая готовность (Attack Readiness)
------------------------------------------------

Анализатор уровня 6 выполняет оценку боевой готовности системы (Attack Readiness) согласно методике KLIN v1.3.

Основные классы
^^^^^^^^^^^^^^^

.. autoclass:: Level6AttackReadinessAnalyzer
   :members:
   :special-members: __init__
   :undoc-members:
   :show-inheritance:

.. autoclass:: AttackReadinessParameters
   :members:
   :undoc-members:
   :show-inheritance:

Метрики уровня 6
^^^^^^^^^^^^^^^

1. **Режим атаки**
   - Доля времени в режиме атаки
   - Стабильность режима атаки

2. **Вооружение**
   - Доля времени с вооружённым оружием
   - Частота изменений статуса вооружения

3. **Захват цели**
   - Доля времени с захваченной целью
   - Качество захвата цели

4. **Авторизация стрельбы**
   - Доля времени с авторизацией стрельбы
   - Стабильность авторизации

5. **Здоровье системы**
   - Среднее здоровье системы
   - Минимальное здоровье системы
   - Доля времени с хорошим здоровьем (>90%)

6. **Коммуникации**
   - Доля времени с устойчивой связью
   - Частота потерь связи

Пример использования
^^^^^^^^^^^^^^^^^^^

.. code-block:: python

   from gimbal_analyze.analysis.level6 import Level6AttackReadinessAnalyzer
   import pandas as pd
   
   # Создание анализатора
   analyzer = Level6AttackReadinessAnalyzer(paradigm="attack")
   
   # Подготовка данных
   data = pd.DataFrame({
       'attack_mode': [...],
       'weapon_armed': [...],
       'target_locked': [...],
       'firing_authorized': [...],
       'system_health': [...],
       'communication_status': [...]
   })
   
   # Выполнение анализа
   result = analyzer.analyze(data)
   
   print(f"Уровень 6: {result.name}")
   print(f"Общий скор: {result.overall_score:.2%}")
   print(f"Статус: {'ПРОЙДЕНО' if result.passed else 'НЕ ПРОЙДЕНО'}")
   print(f"Готовность к атаке: {analyzer.is_ready_for_attack(result)}")

Поля данных
^^^^^^^^^^^

Для корректного анализа уровня 6 требуются следующие поля:

- ``attack_mode`` - активен ли режим атаки (0/1)
- ``weapon_armed`` - вооружено ли оружие (0/1)
- ``target_locked`` - захвачена ли цель (0/1)
- ``firing_authorized`` - есть ли авторизация стрельбы (0/1)
- ``system_health`` - здоровье системы (0.0-1.0)
- ``communication_status`` - статус связи (0/1)

Параметры боевой готовности
^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. autodata:: AttackReadinessParameters.attack_mode_min
   :annotation: = 0.95

.. autodata:: AttackReadinessParameters.weapon_armed_min
   :annotation: = 0.98

.. autodata:: AttackReadinessParameters.target_lock_min
   :annotation: = 0.95

.. autodata:: AttackReadinessParameters.firing_auth_min
   :annotation: = 0.99

.. autodata:: AttackReadinessParameters.system_health_min
   :annotation: = 0.9

.. autodata:: AttackReadinessParameters.communication_min
   :annotation: = 0.98

Пороги
^^^^^^

Пороги настраиваются в файле ``thresholds.json``:

.. code-block:: json

   {
     "level6": {
       "attack_mode_min": 0.95,
       "weapon_armed_min": 0.98,
       "target_lock_min": 0.95,
       "firing_auth_min": 0.99,
       "system_health_min": 0.9,
       "communication_min": 0.98
     }
   }

Критерии готовности к атаке
^^^^^^^^^^^^^^^^^^^^^^^^^^^

Система считается готовой к атаке, если выполнены **все** следующие условия:

1. **Режим атаки активен** не менее 95% времени
2. **Оружие вооружено** не менее 98% времени
3. **Цель захвачена** не менее 95% времени
4. **Авторизация стрельбы** присутствует не менее 99% времени
5. **Здоровье системы** не ниже 90%
6. **Связь устойчива** не менее 98% времени

Особенности анализа
^^^^^^^^^^^^^^^^^^^

1. **Жёсткие требования**:
   - Уровень 6 имеет самые строгие пороги среди всех уровней
   - Все метрики должны быть пройдены для признания системы готовой к атаке

2. **Интеграция с другими уровнями**:
   - Результат уровня 6 зависит от успешности предыдущих уровней
   - Даже при хороших показателях уровня 6, система может быть не готова к атаке из-за проблем на других уровнях

3. **Парадигма "attack"**:
   - Уровень 6 ориентирован на боевую готовность и оценивается в контексте эпизодного анализа
   - В режиме `tracking` этот уровень может отображаться, но интерпретация результатов остаётся более нейтральной и зависит от доступных полей

Функции оценки готовности
^^^^^^^^^^^^^^^^^^^^^^^^^

.. autofunction:: Level6AttackReadinessAnalyzer.is_ready_for_attack

.. autofunction:: Level6AttackReadinessAnalyzer.calculate_attack_probability

.. autofunction:: Level6AttackReadinessAnalyzer.generate_attack_recommendations

