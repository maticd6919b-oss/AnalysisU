"""
Вкладка диагностики и визуализации результатов RCA.
"""
import sys
import datetime
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                             QLabel, QGroupBox, QTabWidget, QTextEdit,
                             QMessageBox, QFileDialog, QSplitter)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QFont

from gimbal_analyze.analysis.diagnostics.diagnostic_integrator import DiagnosticIntegrator
from gimbal_analyze.analysis.visualization.diagnostic_plots import DiagnosticPlots
import pyqtgraph as pg


class DiagnosticWorker(QThread):
    """Поток для выполнения диагностики в фоне."""
    progress = pyqtSignal(int, str)
    finished = pyqtSignal(object)  # DiagnosticResult

    def __init__(self, analysis_result):
        super().__init__()
        self.analysis_result = analysis_result

    def run(self):
        try:
            self.progress.emit(20, "Запуск диагностической системы...")
            integrator = DiagnosticIntegrator()
            
            self.progress.emit(40, "Выполнение анализа первопричин...")
            diagnostic_result = integrator.run_diagnosis(self.analysis_result)
            
            self.progress.emit(80, "Генерация рекомендаций...")
            diagnostic_result = integrator.generate_recommendations(diagnostic_result)
            
            self.progress.emit(100, "Диагностика завершена")
            self.finished.emit(diagnostic_result)
        except Exception as e:
            self.progress.emit(100, f"Ошибка: {e}")
            import traceback
            traceback.print_exc()
            self.finished.emit(None)


class DiagnosticTab(QWidget):
    """Вкладка диагностики."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.diagnostic_result = None
        self.worker = None
        self.plots = DiagnosticPlots()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        # Заголовок
        title = QLabel("Диагностика и анализ первопричин (RCA)")
        title.setFont(QFont("Arial", 14, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        # Управление
        control_group = QGroupBox("Управление диагностикой")
        control_layout = QHBoxLayout()
        
        self.btn_run_diagnostic = QPushButton("Запустить диагностику")
        self.btn_run_diagnostic.clicked.connect(self.run_diagnostic)
        self.btn_run_diagnostic.setEnabled(False)
        
        self.btn_export = QPushButton("Экспорт результатов")
        self.btn_export.clicked.connect(self.export_results)
        self.btn_export.setEnabled(False)
        
        control_layout.addWidget(self.btn_run_diagnostic)
        control_layout.addWidget(self.btn_export)
        control_layout.addStretch()
        control_group.setLayout(control_layout)
        layout.addWidget(control_group)

        # Разделитель для графиков и текста
        splitter = QSplitter(Qt.Vertical)

        # Вкладки с графиками
        self.plot_tabs = QTabWidget()
        splitter.addWidget(self.plot_tabs)

        # Текстовая информация
        text_group = QGroupBox("Диагностическая информация")
        text_layout = QVBoxLayout()
        self.diagnostic_text = QTextEdit()
        self.diagnostic_text.setReadOnly(True)
        self.diagnostic_text.setFont(QFont("Monospace", 9))
        text_layout.addWidget(self.diagnostic_text)
        text_group.setLayout(text_layout)
        splitter.addWidget(text_group)

        # Настройка пропорций
        splitter.setSizes([400, 200])
        layout.addWidget(splitter)

        # Статус
        self.status_label = QLabel("Готов к диагностике")
        layout.addWidget(self.status_label)

        self.setLayout(layout)

    def set_analysis_result(self, analysis_result):
        """Установить результат анализа для диагностики."""
        self.analysis_result = analysis_result
        self.btn_run_diagnostic.setEnabled(analysis_result is not None)
        if analysis_result:
            self.status_label.setText("Результат анализа загружен. Готов к диагностике.")

    def run_diagnostic(self):
        """Запуск диагностического анализа."""
        if not hasattr(self, 'analysis_result') or self.analysis_result is None:
            QMessageBox.warning(self, "Ошибка", "Сначала выполните анализ гиростабилизатора.")
            return

        # Очистка предыдущих результатов
        self.plot_tabs.clear()
        self.diagnostic_text.clear()

        # Запуск потока диагностики
        self.worker = DiagnosticWorker(self.analysis_result)
        self.worker.progress.connect(self.update_progress)
        self.worker.finished.connect(self.on_diagnostic_finished)
        self.worker.start()

        self.btn_run_diagnostic.setEnabled(False)
        self.btn_export.setEnabled(False)
        self.status_label.setText("Выполняется диагностика...")

    def update_progress(self, percent, message):
        """Обновление прогресса."""
        self.status_label.setText(f"{message} ({percent}%)")

    def on_diagnostic_finished(self, diagnostic_result):
        """Обработка завершения диагностики."""
        self.btn_run_diagnostic.setEnabled(True)
        self.btn_export.setEnabled(True)

        self.diagnostic_result = diagnostic_result

        if diagnostic_result is None:
            self.status_label.setText("Диагностика не удалась")
            QMessageBox.critical(self, "Ошибка", "Не удалось выполнить диагностику.")
            return

        # Отображение графиков
        self.display_diagnostic_plots(diagnostic_result)
        
        # Отображение текстовой информации
        self.display_diagnostic_text(diagnostic_result)
        
        self.status_label.setText(f"Диагностика завершена. Найдено {len(diagnostic_result.diagnoses)} проблем.")

    def display_diagnostic_plots(self, diagnostic_result):
        """Отображение диагностических графиков."""
        try:
            # График распределения проблем по критичности
            if diagnostic_result.diagnoses:
                plot1 = self.plots.plot_problem_severity(diagnostic_result.diagnoses)
                self.plot_tabs.addTab(plot1, "Критичность проблем")
                
                # График распределения по уровням
                plot2 = self.plots.plot_problem_by_level(diagnostic_result.diagnoses)
                self.plot_tabs.addTab(plot2, "Проблемы по уровням")
            
            # График приоритетов рекомендаций
            if diagnostic_result.recommendations:
                plot3 = self.plots.plot_recommendation_priority(diagnostic_result.recommendations)
                self.plot_tabs.addTab(plot3, "Приоритеты рекомендаций")
                
                # График потенциала улучшения
                plot4 = self.plots.plot_improvement_potential(diagnostic_result.recommendations)
                self.plot_tabs.addTab(plot4, "Потенциал улучшения")
            
            # Граф анализа первопричин
            plot5 = self.plots.plot_root_cause_analysis(diagnostic_result)
            self.plot_tabs.addTab(plot5, "Анализ первопричин")
            
        except Exception as e:
            self.status_label.setText(f"Ошибка при создании графиков: {e}")

    def display_diagnostic_text(self, diagnostic_result):
        """Отображение текстовой диагностической информации."""
        text = "=== ДИАГНОСТИЧЕСКИЙ ОТЧЁТ ===\n\n"
        
        # Сводка
        text += f"Всего проблем: {len(diagnostic_result.diagnoses)}\n"
        text += f"Всего рекомендаций: {len(diagnostic_result.recommendations)}\n"
        text += f"Общая критичность: {diagnostic_result.overall_severity.value}\n\n"
        
        # Проблемы
        if diagnostic_result.diagnoses:
            text += "=== ВЫЯВЛЕННЫЕ ПРОБЛЕМЫ ===\n"
            for i, diagnosis in enumerate(diagnostic_result.diagnoses, 1):
                text += f"\n{i}. {diagnosis.type.value} (Уровень L{diagnosis.level})\n"
                text += f"   Критичность: {diagnosis.severity.value}\n"
                text += f"   Описание: {diagnosis.description}\n"
                if diagnosis.root_causes:
                    text += f"   Первопричины: {', '.join(diagnosis.root_causes)}\n"
                if diagnosis.confidence > 0.5:
                    text += f"   Достоверность: {diagnosis.confidence:.1%}\n"
        
        # Рекомендации
        if diagnostic_result.recommendations:
            text += "\n\n=== РЕКОМЕНДАЦИИ ===\n"
            for i, rec in enumerate(diagnostic_result.recommendations, 1):
                text += f"\n{i}. {rec.title}\n"
                text += f"   Приоритет: {rec.priority.value}\n"
                text += f"   Ожидаемый эффект: {rec.estimated_impact:.1%}\n"
                text += f"   Действия: {rec.actions}\n"
                if rec.related_level:
                    text += f"   Уровень: L{rec.related_level}\n"
        
        self.diagnostic_text.setPlainText(text)

    def export_results(self):
        """Экспорт диагностических результатов."""
        if self.diagnostic_result is None:
            return
            
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Экспорт результатов", "gimbal_diagnostic_report.md",
            "Markdown (*.md);;Все файлы (*)"
        )
        if not file_path:
            return
            
        try:
            # Создаём текстовый отчёт
            report = self.generate_diagnostic_report()
            
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(report)
                
            self.status_label.setText(f"Результаты экспортированы в {file_path}")
            QMessageBox.information(self, "Успех", "Результаты успешно экспортированы.")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось экспортировать: {e}")

    def generate_diagnostic_report(self):
        """Генерация полного диагностического отчёта."""
        if self.diagnostic_result is None:
            return ""
            
        report = "# Диагностический отчёт гиростабилизатора\n\n"
        report += f"**Дата генерации:** {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        report += f"**Общая критичность:** {self.diagnostic_result.overall_severity.value}\n\n"
        
        # Статистика
        report += "## Статистика\n"
        report += f"- Всего проблем: {len(self.diagnostic_result.diagnoses)}\n"
        report += f"- Всего рекомендаций: {len(self.diagnostic_result.recommendations)}\n"
        
        # Детальные проблемы
        if self.diagnostic_result.diagnoses:
            report += "\n## Детальный анализ проблем\n"
            for diagnosis in self.diagnostic_result.diagnoses:
                report += f"\n### {diagnosis.type.value}\n"
                report += f"- **Уровень:** L{diagnosis.level}\n"
                report += f"- **Критичность:** {diagnosis.severity.value}\n"
                report += f"- **Описание:** {diagnosis.description}\n"
                if diagnosis.root_causes:
                    report += f"- **Первопричины:** {', '.join(diagnosis.root_causes)}\n"
                report += f"- **Достоверность:** {diagnosis.confidence:.1%}\n"
        
        # Рекомендации
        if self.diagnostic_result.recommendations:
            report += "\n## Рекомендации по улучшению\n"
            for rec in self.diagnostic_result.recommendations:
                report += f"\n### {rec.title}\n"
                report += f"- **Приоритет:** {rec.priority.value}\n"
                report += f"- **Ожидаемый эффект:** {rec.estimated_impact:.1%}\n"
                report += f"- **Действия:** {rec.actions}\n"
                if rec.related_level:
                    report += f"- **Уровень:** L{rec.related_level}\n"
        
        return report


if __name__ == "__main__":
    # Тестирование вкладки
    from PyQt5.QtWidgets import QApplication
    app = QApplication(sys.argv)
    tab = DiagnosticTab()
    tab.show()
    sys.exit(app.exec_())
