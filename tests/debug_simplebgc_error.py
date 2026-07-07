#!/usr/bin/env python3
"""
Отладка ошибки анализа с SimpleBGC логом.
"""
import sys
import traceback
sys.path.insert(0, '.')

from gimbal_analyze.gui.analysis_tab import AnalysisWorker
from PyQt5.QtCore import QCoreApplication

app = QCoreApplication(sys.argv)

def test_simplebgc():
    log_path = "GimbalStatus_24.log"
    worker = AnalysisWorker(file_path=log_path, paradigm="attack")
    
    def on_finished(result, report):
        print("Анализ завершён")
        if result is None:
            print("Результат None, анализ не удался")
        else:
            print(f"Успех, общий скор: {result.overall_score:.2%}")
            print(f"Длина отчёта: {len(report) if report else 0}")
        app.quit()
    
    def on_progress(percent, message):
        print(f"Прогресс {percent}%: {message}")
    
    worker.finished.connect(on_finished)
    worker.progress.connect(on_progress)
    
    print("Запуск анализа...")
    worker.start()
    app.exec_()

if __name__ == "__main__":
    test_simplebgc()