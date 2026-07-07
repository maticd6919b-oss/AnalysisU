.. GimbalAnalyze documentation master file, created by
   sphinx-quickstart on Fri Dec 19 2025.
   You can adapt this file completely to your liking, but it should at least
   contain the root `toctree` directive.

Документация GimbalAnalyze
==========================

**GimbalAnalyze** — система анализа производительности гиростабилизатора (gimbal) БПЛА на основе логов KlinLog и связанных форматов данных.

Система предоставляет:

- Парсинг и нормализацию логов;
- Формирование контрактов [`data_lineage`](../gimbal_analyze/analysis/integrator.py:859) и [`data_suitability`](../gimbal_analyze/analysis/integrator.py:292);
- Вычисление метрик производительности по **шести уровням** анализа;
- Унифицированный эпизодный pipeline для `tracking` и `attack` с parser-level нормализацией latch-like полей;
- Генерацию отчётов в формате Markdown и HTML;
- Графический интерфейс для анализа.

.. toctree::
   :maxdepth: 2
   :caption: Содержание:

   overview
   installation
   usage
   api/modules
   metrics
   examples
   user_guide

Быстрый старт
-------------

.. code-block:: text

   1. Откройте лог в GUI или через адаптер.
   2. Выполните нормализацию полей и сигналов.
   3. Запустите анализ через [`AnalysisIntegrator`](../gimbal_analyze/analysis/integrator.py).
   4. Просмотрите отчёт по эпизодам в вкладке отчётов.

Основные возможности
--------------------

1. **Парсинг и подготовка данных**
   - Нормализация полей с учётом семантики сигналов
   - Поддержка клинлог-подобных и совместимых форматов
   - Формирование машинно-читаемого пути данных и пригодности
   - Подготовка данных к эпизодному анализу

2. **Шестиуровневый анализ**
   - **Уровень 1**: устойчивость и ошибки трекинга
   - **Уровень 2**: точность наведения и управление
   - **Уровень 3**: гироскоп и акселерометр
   - **Уровень 4**: управляющие сигналы и форсинг
   - **Уровень 5**: состояние системы
   - **Уровень 6**: интегральная оценка готовности

   **Единый pipeline анализа:**
   - parser-level normalization для latch-like булевых полей
   - сегментация эпизодов по уже нормализованным данным
   - per-episode расчёт метрик L1-L6 для `tracking` и `attack`
   - робастная агрегация по эпизодам

3. **Генерация отчётов**
   - Эпизодный разбор и робастная агрегация
   - Таблицы PASS/FAIL с интерпретацией
   - Отражение [`data_lineage`](../gimbal_analyze/analysis/integrator.py:859), [`availability_summary`](../gimbal_analyze/analysis/integrator.py:268) и [`data_suitability`](../gimbal_analyze/analysis/integrator.py:292)
   - Экспорт в Markdown и HTML

4. **Графический интерфейс**
   - Вкладка анализа и вкладка отчётов в `klinlog_gui`
   - Визуализация метрик в таблицах
   - Фоновый анализ без блокировки интерфейса
   - Отдельная пользовательская инструкция в [`docs/user_guide.rst`](user_guide.rst)

Индексы и таблицы
==================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`

