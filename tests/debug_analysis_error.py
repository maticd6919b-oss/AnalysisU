#!/usr/bin/env python3
"""
Отладка ошибки анализа в main.py.
"""
import sys
import traceback
sys.path.insert(0, '.')

from gimbal_analyze.gui.analysis_tab import AnalysisWorker
from PyQt5.QtCore import QCoreApplication

app = QCoreApplication(sys.argv)

def test_analysis():
    # Используем реальный лог Klin Logger
    log_path = "test_logs/custom_logger_logs/gimbal.bin"
    worker = AnalysisWorker(file_path=log_path, paradigm="attack")
    
    def on_finished(result, report):
        print("Анализ завершён")
        if result is None:
            print("Результат None, анализ не удался")
        else:
            print(f"Успех, общий скор: {result.overall_score:.2%}")
        app.quit()
    
    def on_progress(percent, message):
        print(f"Прогресс {percent}%: {message}")
    
    worker.finished.connect(on_finished)
    worker.progress.connect(on_progress)
    
    print("Запуск анализа...")
    worker.run()  # Запускаем синхронно (не в потоке) для отладки
    # Но run() запускает в отдельном потоке, поэтому нужно дождаться
    # Вместо этого вызовем run напрямую, но это заблокирует
    # Лучше запустить worker.start() и войти в цикл событий
    # Однако для простоты переопределим run в этом экземпляре
    # Сделаем monkey patch

if __name__ == "__main__":
    # Переопределим метод run у worker для отладки
    import types
    from gimbal_analyze.gui.analysis_tab import AnalysisWorker as OrigWorker
    def debug_run(self):
        try:
            if self.df is not None:
                df = self.df
                self.progress.emit(10, "Анализ объединённых данных...")
            else:
                self.progress.emit(10, "Определение формата лога...")
                from gimbal_analyze.data.adapters.base_adapter import DataAdapterFactory
                adapter = DataAdapterFactory.create_adapter(self.file_path)
                self.progress.emit(20, "Загрузка данных...")
                df = adapter.load(self.file_path)
            
            if df is None or df.empty:
                self.progress.emit(100, "Ошибка: не удалось загрузить данные")
                self.finished.emit(None, "")
                return

            # Применяем маппинг полей
            self.progress.emit(25, "Маппинг полей...")
            from gimbal_analyze.data.synchronization.field_mapper import FieldMapper
            field_mapper = FieldMapper()
            df = field_mapper.map_fields(df)
            
            self.progress.emit(30, "Выполнение комплексного анализа...")
            from gimbal_analyze.analysis.integrator import AnalysisIntegrator
            integrator = AnalysisIntegrator(paradigm=self.paradigm)
            result = integrator.analyze_all(df)

            self.progress.emit(90, "Генерация отчёта...")
            report = integrator.generate_comprehensive_report(result)

            self.progress.emit(100, "Анализ завершён")
            self.finished.emit(result, report)
        except Exception as e:
            print("ИСКЛЮЧЕНИЕ В AnalysisWorker.run:")
            traceback.print_exc()
            self.progress.emit(100, f"Ошибка: {e}")
            self.finished.emit(None, "")
    
    worker = OrigWorker(file_path="test_logs/custom_logger_logs/gimbal.bin")
    worker.run = types.MethodType(debug_run, worker)
    
    def on_finished(result, report):
        print("finished сигнал получен")
        if result is None:
            print("Анализ не удался")
        else:
            print(f"Анализ успешен, скор: {result.overall_score:.2%}")
        app.quit()
    
    worker.finished.connect(on_finished)
    worker.progress.connect(lambda p, m: print(f"Прогресс: {p}% {m}"))
    
    print("Запуск анализа...")
    worker.start()
    app.exec_()