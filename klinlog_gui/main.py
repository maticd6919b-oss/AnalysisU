"""
Точка входа для модульного KlinLog GUI.
"""
import sys
import os
import logging
from PyQt5.QtWidgets import QApplication

# Настройка корневого логгера для всего приложения
log_file_path = os.path.join(os.getcwd(), "gui_output.log")
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file_path, mode='w', encoding='utf-8'),
        logging.StreamHandler(sys.stdout) # Оставляем вывод в консоль для основного логгера
    ]
)
logger = logging.getLogger(__name__)

# Настройка логгера для analysis_tab.py
analysis_tab_logger = logging.getLogger('gimbal_analyze.gui.analysis_tab')
analysis_tab_logger.setLevel(logging.DEBUG)
analysis_tab_logger.propagate = True  # Включаем передачу логов родительским логгерам (чтобы попадали в gui_output.log)
# Дополнительный файловый обработчик для детального отладки (опционально)
analysis_tab_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
analysis_tab_file_handler = logging.FileHandler(os.path.join(os.getcwd(), 'analysis_tab_debug.log'), mode='a', encoding='utf-8')
analysis_tab_file_handler.setFormatter(analysis_tab_formatter)
analysis_tab_file_handler.setLevel(logging.DEBUG)
analysis_tab_logger.addHandler(analysis_tab_file_handler)

from .main_window import KlinLogGUI

def main():
    """Основная функция запуска приложения."""
    app = QApplication(sys.argv)
    app.setApplicationName("KlinLog GUI")
    app.setOrganizationName("GimbalAnalyze")

    # Создание и отображение главного окна
    window = KlinLogGUI()
    window.show()

    # Запуск основного цикла приложения
    exit_code = app.exec_()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()