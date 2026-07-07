Примеры использования
=====================

Загрузка лога и запуск анализа через API
----------------------------------------

.. code-block:: python

   from gimbal_analyze.analysis.integrator import AnalysisIntegrator
   from gimbal_analyze.data.adapters.klin_log_adapter_v3.klin_log_adapter_v3_r import KlinLogAdapterV3R

   adapter = KlinLogAdapterV3R()
   df = adapter.load("test_logs/full_test_logset/gimbal_bak_2.bin")

   integrator = AnalysisIntegrator(paradigm="attack", computation_mode="metric_engine")
   result = integrator.analyze_all(df)

   for level in result.levels:
       print(f"{level.level}: {level.overall_score:.0%}")

Запуск анализа в трёх режимах
-----------------------------

.. code-block:: python

   # Основной режим (MetricEngine primary, legacy fallback)
   integrator = AnalysisIntegrator(paradigm="attack", computation_mode="metric_engine")

   # Только legacy (для сравнения с историческими данными)
   integrator = AnalysisIntegrator(paradigm="attack", computation_mode="legacy")

   # Диагностика миграции (оба контура + дельта)
   integrator = AnalysisIntegrator(paradigm="attack", computation_mode="shadow_compare")

Генерация текстового отчёта
---------------------------

.. code-block:: python

   from gimbal_analyze.report.report_generator import generate_report

   report_text = generate_report(result)
   print(report_text)

Проверка эталонного лога
------------------------

.. code-block:: bash

   python -m pytest tests/test_full_logset_pipeline.py -v
