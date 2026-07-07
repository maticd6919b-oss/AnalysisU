Установка и запуск
==================

Требования
----------

- Python >= 3.8
- Окружение: ``/home/stan/.venv`` (или собственный venv)
- Зависимости из ``requirements.txt``

.. code-block:: bash

   pip install -r requirements.txt

Проверка окружения
------------------

.. code-block:: bash

   python check_environment.py

Запуск GUI
----------

.. code-block:: bash

   python run_klinlog_gui.py

Запуск тестов
-------------

.. code-block:: bash

   # Ключевые тесты
   python -m pytest tests/test_metric_contract.py tests/test_architecture_contracts.py tests/test_shadow_compare_migration.py -v

   # Все тесты
   python -m pytest tests/ -q

Сборка Sphinx-документации
---------------------------

.. code-block:: bash

   docs/build_sphinx.sh
