"""
Вкладка визуализации сырых данных лога Klin.
"""
import sys
import os
import logging
from typing import Optional, Dict, Any, List

import pandas as pd
import numpy as np
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                             QPushButton, QCheckBox, QGroupBox, QSpinBox, QDoubleSpinBox,
                             QTableWidget, QTableWidgetItem, QSplitter, QTabWidget,
                             QFileDialog, QMessageBox, QApplication, QHeaderView,
                             QLineEdit, QTreeWidget, QTreeWidgetItem, QSizePolicy, QDialog)
from PyQt5.QtGui import QFont, QColor
from PyQt5.QtCore import Qt, QTimer

# Matplotlib integration
import matplotlib
matplotlib.use('Qt5Agg')
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure

from gimbal_analyze.data.adapters.klin_log_adapter_v3.klin_log_adapter_v3_r import KlinLogAdapterV3R
from gimbal_analyze.data.synchronization.field_mapper_v3 import FieldMapperV3

logger = logging.getLogger('klinlog_gui')


class TimeSeriesPlotWindow(QDialog):
    """Отдельное окно для отображения временных рядов."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Графики временных рядов")
        # Не удаляем C++-объект при закрытии: окно переиспользуется после reset.
        self.setModal(False)
        self.setSizeGripEnabled(True)

        self.figure = Figure(figsize=(11, 6))
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.toolbar = NavigationToolbar(self.canvas, self)

        layout = QVBoxLayout()
        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas, 1)
        self.setLayout(layout)

        self.ax_time = None
        self.additional_axes = []

    def clear_plot(self):
        # Сохраняем один и тот же Figure/Canvas, чтобы не рвать связку
        # matplotlib toolbar <-> axes stack. Иначе zoom/pan могут перестать
        # работать после повторного построения графика.
        self.additional_axes.clear()
        self.ax_time = None
        self.figure.clear()
        self.canvas.draw_idle()
        self.toolbar.update()

    def _render_multi_axis_time_series(self,
                                      field_data: Dict[str, Dict[str, Any]],
                                      fields: List[str],
                                      time_column_present: bool,
                                      context_threshold: Optional[float],
                                      context_episode: Dict[str, Optional[float]],
                                      metric_name: Optional[str]):
        """Рисует несколько переменных на одном графике с разнесёнными осями Y."""
        colors = ['blue', 'green', 'red', 'orange', 'purple', 'brown', 'teal', 'magenta']
        n_fields = len(field_data)

        self.ax_time = self.figure.add_subplot(111)
        self.additional_axes = []

        main_ax = self.ax_time
        main_ax.grid(True, alpha=0.25)
        main_ax.set_xlabel("Время (с)" if time_column_present else "Индекс")

        title = f"Временные ряды: {', '.join(fields)}"
        if metric_name:
            title = f"{metric_name} | " + title
        main_ax.set_title(title)

        # Базовая ось слева, дополнительные оси — справа с выносом наружу.
        # Это сохраняет читаемость шкал и подписей при нескольких переменных.
        right_offset_step = 62
        for i, (field, data) in enumerate(field_data.items()):
            color = colors[i % len(colors)]
            if i == 0:
                ax = main_ax
            else:
                ax = main_ax.twinx()
                ax.spines['right'].set_position(('outward', right_offset_step * (i - 1)))
                ax.spines['right'].set_visible(True)
                ax.patch.set_visible(False)
                ax.yaxis.set_label_position('right')
                ax.yaxis.tick_right()
                self.additional_axes.append(ax)

            ax.plot(data['time'], data['values'], label=field, color=color, linewidth=1.2)
            ax.set_ylabel(f"{field}\n({data['unit']})", color=color, labelpad=10 if i == 0 else 12)
            ax.tick_params(axis='y', labelcolor=color, colors=color)
            ax.spines['left'].set_color(color) if i == 0 else None
            ax.spines['right'].set_color(color) if i > 0 else None
            ax.relim()
            ax.autoscale_view()
            if i > 0:
                ax.grid(False)

        if context_threshold is not None and n_fields == 1:
            main_ax.axhline(context_threshold, color='red', linestyle=':', linewidth=1.5,
                            label=f"Порог: {context_threshold}")
        if context_episode.get('start') is not None and context_episode.get('end') is not None:
            main_ax.axvspan(context_episode['start'], context_episode['end'], color='yellow', alpha=0.12,
                            label='Эпизод')

        lines = []
        labels = []
        for ax in [main_ax] + self.additional_axes:
            ax_lines, ax_labels = ax.get_legend_handles_labels()
            lines.extend(ax_lines)
            labels.extend(ax_labels)
        if lines:
            main_ax.legend(lines, labels, loc='upper left', fontsize=8, framealpha=0.88)

        # Подбираем правую границу так, чтобы выносные оси не обрезались.
        right_margin = max(0.55, 0.92 - 0.06 * max(0, n_fields - 1))
        self.figure.subplots_adjust(left=0.08, right=right_margin, bottom=0.10, top=0.90)
        self.resize(max(1200, 1080 + 90 * max(0, n_fields - 2)), 720)
        self.canvas.draw_idle()
        self.toolbar.update()

    def render_plot(self, plot_kind: str, field_data: Dict[str, Dict[str, Any]], fields: List[str],
                    time_column_present: bool, context_threshold: Optional[float],
                    context_episode: Dict[str, Optional[float]], metric_name: Optional[str],
                    single_graph: bool = False):
        """Рендерит выбранный тип графика в отдельном окне."""
        colors = ['blue', 'green', 'red', 'orange', 'purple', 'brown']
        n_fields = len(field_data)
        plot_kind = (plot_kind or "Временные ряды").strip()

        self.clear_plot()

        if plot_kind == "Временные ряды" and single_graph:
            self._render_multi_axis_time_series(
                field_data=field_data,
                fields=fields,
                time_column_present=time_column_present,
                context_threshold=context_threshold,
                context_episode=context_episode,
                metric_name=metric_name,
            )
            return

        if plot_kind == "Гистограмма":
            if n_fields <= 1:
                first_field = fields[0]
                data = field_data[first_field]
                self.ax_time = self.figure.add_subplot(111)
                self.ax_time.hist(data['values'][~np.isnan(data['values'])], bins=50, alpha=0.75, color=colors[0])
                self.ax_time.set_xlabel(f"{first_field} ({data['unit']})")
                self.ax_time.set_ylabel("Частота")
                title = f"Гистограмма: {first_field}"
                if metric_name:
                    title = f"{metric_name} | " + title
                self.ax_time.set_title(title)
                self.ax_time.grid(True, alpha=0.3)
            else:
                sub_axes = self.figure.subplots(n_fields, 1, sharex=False, gridspec_kw={'hspace': 0.28})
                if n_fields == 1:
                    sub_axes = [sub_axes]
                self.ax_time = sub_axes[0]
                self.additional_axes = list(sub_axes[1:])
                for i, (field, data) in enumerate(field_data.items()):
                    ax = sub_axes[i]
                    ax.hist(data['values'][~np.isnan(data['values'])], bins=50, alpha=0.75, color=colors[i % len(colors)])
                    ax.set_xlabel(f"{field} ({data['unit']})")
                    ax.set_ylabel("Частота")
                    ax.set_title(f"Гистограмма: {field}")
                    ax.grid(True, alpha=0.3)
                if metric_name:
                    self.figure.suptitle(f"{metric_name} | Гистограмма")
                    self.figure.subplots_adjust(left=0.08, right=0.97, bottom=0.08, top=0.92, hspace=0.40)
                else:
                    self.figure.tight_layout()
            self.resize(1100, max(650, 240 * n_fields))
            self.canvas.draw_idle()
            return

        if plot_kind == "Scatter plot":
            if n_fields <= 1:
                first_field = fields[0]
                data = field_data[first_field]
                self.ax_time = self.figure.add_subplot(111)
                self.ax_time.scatter(data['time'], data['values'], s=2, alpha=0.55, color=colors[0])
                self.ax_time.set_xlabel("Время (с)" if time_column_present else "Индекс")
                self.ax_time.set_ylabel(f"{first_field} ({data['unit']})")
                title = f"Scatter: {first_field} vs время"
                if metric_name:
                    title = f"{metric_name} | " + title
                self.ax_time.set_title(title)
                self.ax_time.grid(True, alpha=0.3)
            else:
                sub_axes = self.figure.subplots(n_fields, 1, sharex=True, gridspec_kw={'hspace': 0.28})
                if n_fields == 1:
                    sub_axes = [sub_axes]
                self.ax_time = sub_axes[0]
                self.additional_axes = list(sub_axes[1:])
                for i, (field, data) in enumerate(field_data.items()):
                    ax = sub_axes[i]
                    ax.scatter(data['time'], data['values'], s=2, alpha=0.55, color=colors[i % len(colors)])
                    ax.set_ylabel(f"{field} ({data['unit']})")
                    ax.set_title(f"Scatter: {field} vs время")
                    ax.grid(True, alpha=0.3)
                sub_axes[-1].set_xlabel("Время (с)" if time_column_present else "Индекс")
                if metric_name:
                    self.figure.suptitle(f"{metric_name} | Scatter plot")
                    self.figure.subplots_adjust(left=0.08, right=0.97, bottom=0.08, top=0.92, hspace=0.40)
                else:
                    self.figure.tight_layout()
            self.resize(1100, max(650, 240 * n_fields))
            self.canvas.draw_idle()
            return

        # Временные ряды
        if n_fields <= 2:
            self.ax_time = self.figure.add_subplot(111)
            axes = [self.ax_time]
            for i, (field, data) in enumerate(field_data.items()):
                ax = self.ax_time if i == 0 else axes[-1].twinx()
                color = colors[i % len(colors)]
                linestyle = '-' if i == 0 else '--'
                ax.plot(data['time'], data['values'], label=field, color=color, linewidth=1, linestyle=linestyle)
                ax.set_ylabel(f"{field} ({data['unit']})", color=color)
                ax.tick_params(axis='y', labelcolor=color)
                ax.relim()
                ax.autoscale_view()
                if i > 0:
                    axes.append(ax)
                    self.additional_axes.append(ax)

            if context_threshold is not None and n_fields == 1:
                self.ax_time.axhline(context_threshold, color='red', linestyle=':', linewidth=1.5,
                                     label=f"Порог: {context_threshold}")
            if context_episode.get('start') is not None and context_episode.get('end') is not None:
                self.ax_time.axvspan(context_episode['start'], context_episode['end'], color='yellow', alpha=0.12,
                                     label='Эпизод')

            self.ax_time.set_xlabel("Время (с)" if time_column_present else "Индекс")
            title = f"Временные ряды: {', '.join(fields)}"
            if metric_name:
                title = f"{metric_name} | " + title
            self.ax_time.set_title(title)
            lines = []
            labels = []
            for ax in axes:
                ax_lines, ax_labels = ax.get_legend_handles_labels()
                lines.extend(ax_lines)
                labels.extend(ax_labels)
            self.ax_time.legend(lines, labels, loc='upper left')
            self.ax_time.grid(True, alpha=0.3)
            self.figure.tight_layout()
            self.resize(1300, 720)
        else:
            sub_axes = self.figure.subplots(n_fields, 1, sharex=True, gridspec_kw={'hspace': 0.22})
            if n_fields == 1:
                sub_axes = [sub_axes]
            self.ax_time = sub_axes[0]
            self.additional_axes = list(sub_axes[1:])
            for i, (field, data) in enumerate(field_data.items()):
                ax = sub_axes[i]
                color = colors[i % len(colors)]
                ax.plot(data['time'], data['values'], label=field, color=color, linewidth=1)
                ax.set_ylabel(f"{field}\n({data['unit']})", color=color)
                ax.tick_params(axis='y', labelcolor=color)
                ax.relim()
                ax.autoscale_view()
                ax.grid(True, alpha=0.25)
                if context_episode.get('start') is not None and context_episode.get('end') is not None:
                    ax.axvspan(context_episode['start'], context_episode['end'], color='yellow', alpha=0.12)
                if context_threshold is not None and i == 0:
                    ax.axhline(context_threshold, color='red', linestyle=':', linewidth=1.5,
                               label=f"Порог: {context_threshold}")
                ax.legend(loc='upper right')
            sub_axes[-1].set_xlabel("Время (с)" if time_column_present else "Индекс")
            title = f"Временные ряды: {', '.join(fields)}"
            if metric_name:
                title = f"{metric_name} | " + title
            self.figure.suptitle(title)
            self.figure.subplots_adjust(left=0.08, right=0.97, bottom=0.08, top=0.92, hspace=0.30)
            self.resize(1300, max(780, 260 * n_fields))

        self.canvas.draw_idle()
        self.toolbar.update()

    def closeEvent(self, event):
        """Скрываем окно вместо удаления, чтобы его можно было переиспользовать."""
        self.hide()
        event.ignore()


class VisualizationTab(QWidget):
    """Вкладка визуализации сырых данных лога Klin."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent = parent
        self.df = None
        self._time_column = None  # автоопределение при загрузке данных
        self.field_categories = {}
        self.field_catalog: Dict[str, Dict[str, Any]] = self._build_field_catalog()
        self.anomalies = []
        self.additional_axes = []  # дополнительные оси (twinx) для временного ряда
        self.metric_context: Dict[str, Any] = {}
        self.episode_filter: Dict[str, Optional[float]] = {'start': None, 'end': None}
        self._field_mapper = FieldMapperV3()
        self.plot_window: Optional[TimeSeriesPlotWindow] = None
        self.init_ui()
        # Автоматическая загрузка лога отключена
        # self.load_default_log()

    def init_ui(self):
        layout = QVBoxLayout()
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        # Заголовок
        title = QLabel("Визуализация сырых данных лога Klin")
        title.setFont(QFont("Arial", 14, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        # Панель управления
        control_panel = self.create_control_panel()
        layout.addWidget(control_panel)

        # Визуальные графики строятся в отдельном окне; в основной вкладке
        # оставляем только таблицу аномалий.
        self.canvas_time_series = self.create_time_series_canvas()
        self.canvas_histogram = self.create_histogram_canvas()
        self.scatter_widget = self.create_scatter_canvas()

        #self.anomaly_table = QTableWidget()
        #self.anomaly_table.setColumnCount(6)
        #self.anomaly_table.setHorizontalHeaderLabels(["Поле", "Индекс", "Предыдущее", "Текущее", "Скачок", "Время"])
        #self.anomaly_table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        #self.anomaly_table.setMinimumHeight(0)
        #self.anomaly_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        #layout.addWidget(self.anomaly_table, 1)

        # Статус
        self.status_label = QLabel("Готов")
        layout.addWidget(self.status_label)

        self.setLayout(layout)

    def create_control_panel(self):
        panel = QGroupBox("Управление визуализацией")
        main_layout = QVBoxLayout()

        # Верхняя строка: фильтр и дерево полей с чекбоксами
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Категория:"))
        self.category_combo = QComboBox()
        self.category_combo.addItems(["Все", "Углы", "Гироскопы", "Акселерометры", "Управление", "Ошибки", "Целевые", "IMU", "Состояния", "Трекинг", "Прочее"])
        self.category_combo.currentTextChanged.connect(self.update_field_list)
        row1.addWidget(self.category_combo)

        row1.addWidget(QLabel("Поиск:"))
        self.field_filter_edit = QLineEdit()
        self.field_filter_edit.setPlaceholderText("Имя, описание, единица…")
        self.field_filter_edit.textChanged.connect(self.update_field_list)
        row1.addWidget(self.field_filter_edit)
        row1.addStretch()
        main_layout.addLayout(row1)

        row1b = QHBoxLayout()
        self.field_tree = QTreeWidget()
        self.field_tree.setHeaderLabels(["Поле", "Описание", "Ед."])
        self.field_tree.setMinimumHeight(120)
        self.field_tree.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.field_tree.itemChanged.connect(self._on_field_tree_item_changed)
        row1b.addWidget(self.field_tree)
        main_layout.addLayout(row1b)

        # Вторая строка: переключатели и фильтры
        row2 = QHBoxLayout()
        # Масштабирование
        self.scale_check = QCheckBox("Масштабировать миллиградусы")
        self.scale_check.setChecked(True)
        row2.addWidget(self.scale_check)

        # Фильтр NaN
        self.filter_nan_check = QCheckBox("Исключить NaN")
        self.filter_nan_check.setChecked(True)
        row2.addWidget(self.filter_nan_check)

        # Нормализация
        self.normalize_check = QCheckBox("Нормализовать (0-1)")
        self.normalize_check.setChecked(False)
        row2.addWidget(self.normalize_check)

        # Построение на одном графике
        self.single_graph_check = QCheckBox("Построить на одном графике")
        self.single_graph_check.setChecked(False)
        self.single_graph_check.setToolTip("Для временных рядов рисует несколько переменных на одной области с отдельными осями Y")
        row2.addWidget(self.single_graph_check)

        # Скользящее среднее
        row2.addWidget(QLabel("Сглаживание:"))
        self.smoothing_spin = QSpinBox()
        self.smoothing_spin.setRange(0, 100)
        self.smoothing_spin.setValue(0)
        self.smoothing_spin.setToolTip("Окно скользящего среднего (0 = нет)")
        row2.addWidget(self.smoothing_spin)

        row2.addStretch()
        main_layout.addLayout(row2)

        # Третья строка: временной диапазон
        row3 = QHBoxLayout()
        row3.addWidget(QLabel("Время от:"))
        self.time_start_spin = QDoubleSpinBox()
        self.time_start_spin.setRange(0, 10000)
        self.time_start_spin.setValue(0)
        self.time_start_spin.setSingleStep(1)
        row3.addWidget(self.time_start_spin)

        row3.addWidget(QLabel("до:"))
        self.time_end_spin = QDoubleSpinBox()
        self.time_end_spin.setRange(0, 10000)
        self.time_end_spin.setValue(1000)
        self.time_end_spin.setSingleStep(1)
        row3.addWidget(self.time_end_spin)

        row3.addWidget(QLabel("с"))
        row3.addStretch()
        main_layout.addLayout(row3)

        # Четвёртая строка: кнопки действий
        row4 = QHBoxLayout()
        self.plot_button = QPushButton("Построить график")
        self.plot_button.clicked.connect(self.plot_selected)
        row4.addWidget(self.plot_button)

        self.reset_button = QPushButton("Сброс графиков")
        self.reset_button.clicked.connect(self.reset_plots)
        self.reset_button.setToolTip("Очистить все графики и таблицу аномалий")
        row4.addWidget(self.reset_button)

        # row4.addWidget(QLabel("Порог (°):"))
        # self.threshold_spin = QDoubleSpinBox()
        # self.threshold_spin.setRange(10, 360)
        # self.threshold_spin.setValue(170)
        # self.threshold_spin.setSingleStep(10)
        # row4.addWidget(self.threshold_spin)

        row4.addWidget(QLabel("Тип графика:"))
        self.plot_kind_combo = QComboBox()
        self.plot_kind_combo.addItems(["Временные ряды", "Гистограмма", "Scatter plot"])
        row4.addWidget(self.plot_kind_combo)

        self.load_button = QPushButton("Загрузить лог")
        self.load_button.clicked.connect(self.load_log)
        row4.addWidget(self.load_button)

        self.save_button = QPushButton("Сохранить данные (CSV)")
        self.save_button.clicked.connect(self.save_plot_data)
        row4.addWidget(self.save_button)

        row4.addStretch()
        main_layout.addLayout(row4)

        panel.setLayout(main_layout)
        return panel

    def create_time_series_canvas(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.fig_time = Figure(figsize=(8, 4))
        self.ax_time = self.fig_time.add_subplot(111)
        self.canvas_time = FigureCanvas(self.fig_time)
        self.canvas_time.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.toolbar_time = NavigationToolbar(self.canvas_time, self)
        layout.addWidget(self.toolbar_time)
        layout.addWidget(self.canvas_time)
        layout.setStretch(0, 0)
        layout.setStretch(1, 1)
        widget.setLayout(layout)
        return widget

    def create_histogram_canvas(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.fig_hist = Figure(figsize=(8, 4))
        self.ax_hist = self.fig_hist.add_subplot(111)
        self.canvas_hist = FigureCanvas(self.fig_hist)
        self.canvas_hist.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.toolbar_hist = NavigationToolbar(self.canvas_hist, self)
        layout.addWidget(self.toolbar_hist)
        layout.addWidget(self.canvas_hist)
        layout.setStretch(0, 0)
        layout.setStretch(1, 1)
        widget.setLayout(layout)
        return widget

    def create_scatter_canvas(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.fig_scatter = Figure(figsize=(8, 4))
        self.ax_scatter = self.fig_scatter.add_subplot(111)
        canvas_scatter = FigureCanvas(self.fig_scatter)
        canvas_scatter.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.toolbar_scatter = NavigationToolbar(canvas_scatter, self)
        layout.addWidget(self.toolbar_scatter)
        layout.addWidget(canvas_scatter)
        layout.setStretch(0, 0)
        layout.setStretch(1, 1)
        widget.setLayout(layout)
        # Сохраняем ссылки на canvas и axes
        self.canvas_scatter = canvas_scatter
        return widget

    def load_default_log(self):
        """Загружает тестовый лог gimbal_bak_2.bin по умолчанию."""
        log_path = 'test_logs/full_test_logset/gimbal_bak_2.bin'
        if os.path.exists(log_path):
            self.load_log(log_path)
        else:
            self.status_label.setText("Тестовый лог не найден. Используйте 'Загрузить лог'.")

    def load_log(self, path=None):
        """Загружает лог Klin."""
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "Выберите файл лога", "", "Klin Logs (*.bin);;All Files (*)")
            if not path:
                return

        try:
            adapter = KlinLogAdapterV3R()
            raw_df = adapter.load(path)
            self.set_log_data(raw_df)
            logger.info(f"Лог загружен: {path}, колонка времени: {self.time_column}")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка загрузки", f"Не удалось загрузить лог:\n{str(e)}")
            logger.error(f"Ошибка загрузки лога: {e}")

    @property
    def time_column(self):
        """Автоопределение колонки времени."""
        if self._time_column is not None:
            return self._time_column
        if self.df is not None:
            for candidate in ('timestamp', 'time', 'datetime', 'CYCLE_TIME'):
                if candidate in self.df.columns:
                    self._time_column = candidate
                    return candidate
        return 'time'

    def set_log_data(self, df):
        """Устанавливает DataFrame лога (переданный из главного окна)."""
        if df is None or df.empty:
            self.df = df
            self._time_column = None
            self.clear_metric_context()
            self.status_label.setText("Данные установлены: 0 строк")
            return

        # Нормализуем входные данные к стандартной схеме, если это KlinLog/raw-лог.
        try:
            mapped_df = self._field_mapper.map_fields(df)
            self.df = mapped_df if mapped_df is not None and not mapped_df.empty else df
        except Exception as exc:
            logger.warning("Не удалось нормализовать данные для визуализации: %s", exc)
            self.df = df

        self._time_column = None  # сброс автоопределения
        self.clear_metric_context()
        self.status_label.setText(f"Данные установлены: {len(self.df)} строк, {len(self.df.columns)} колонок")
        self.prepare_field_categories()
        self.update_field_list()
        logger.info("Данные лога установлены во вкладке визуализации, колонка времени: %s", self.time_column)

    def prepare_field_categories(self):
        """Группирует поля по категориям."""
        if self.df is None:
            return

        self.field_categories = {
            "Все": list(self.df.columns),
            "Углы": [col for col in self.df.columns if any(kw in col.lower() for kw in ['angle', 'roll', 'pitch', 'yaw'])],
            "Гироскопы": [col for col in self.df.columns if 'gyro' in col.lower()],
            "Акселерометры": [col for col in self.df.columns if 'acc' in col.lower()],
            "Управление": [col for col in self.df.columns if any(kw in col.lower() for kw in ['pwm', 'rc', 'control', 'motor'])],
            "Ошибки": [col for col in self.df.columns if 'error' in col.lower()],
        }

    def update_field_list(self):
        """Обновляет дерево полей в зависимости от категории и поиска."""
        if self.df is None or not hasattr(self, 'field_tree'):
            return
        category = self.category_combo.currentText() if hasattr(self, 'category_combo') else "Все"
        query = self.field_filter_edit.text() if hasattr(self, 'field_filter_edit') else ""
        self._populate_field_tree(category_filter=category, query=query)

    def _build_field_catalog(self) -> Dict[str, Dict[str, Any]]:
        return {
            "imu_angle_roll": {"display_name": "Угол крена IMU", "description": "Угол крена подвеса", "unit": "градусы", "range": (-180, 180), "category": "Углы"},
            "imu_angle_pitch": {"display_name": "Угол тангажа IMU", "description": "Угол тангажа подвеса", "unit": "градусы", "range": (-90, 90), "category": "Углы"},
            "imu_angle_yaw": {"display_name": "Угол рысканья IMU", "description": "Угол рысканья подвеса", "unit": "градусы", "range": (-180, 180), "category": "Углы"},
            "target_angle_yaw": {"display_name": "Ошибка по рысканью", "description": "Целевая ошибка наведения по рысканью", "unit": "градусы", "range": (-180, 180), "category": "Целевые"},
            "target_angle_pitch": {"display_name": "Ошибка по тангажу", "description": "Целевая ошибка наведения по тангажу", "unit": "градусы", "range": (-90, 90), "category": "Целевые"},
            "tracker_offset_x": {"display_name": "Офсет X", "description": "Отклонение цели по горизонтали", "unit": "норм./px/deg", "range": (-1, 1), "category": "Трекинг"},
            "tracker_offset_y": {"display_name": "Офсет Y", "description": "Отклонение цели по вертикали", "unit": "норм./px/deg", "range": (-1, 1), "category": "Трекинг"},
            "attack_state": {"display_name": "Режим атаки", "description": "Latch-like сигнал: 1=атака, 0=сопровождение", "unit": "бинарный", "range": (0, 1), "category": "Состояния"},
            "tracker_state": {"display_name": "Состояние трекера", "description": "Дискретный флаг состояния трекера", "unit": "бинарный", "range": (0, 1), "category": "Состояния"},
            "pwm_yaw": {"display_name": "PWM рысканья", "description": "Управляющий PWM по рысканью", "unit": "мкс", "range": (1000, 2000), "category": "Управление"},
            "pwm_pitch": {"display_name": "PWM тангажа", "description": "Управляющий PWM по тангажу", "unit": "мкс", "range": (1000, 2000), "category": "Управление"},
            "pwm_roll": {"display_name": "PWM крена", "description": "Управляющий PWM по крену", "unit": "мкс", "range": (1000, 2000), "category": "Управление"},
            "gas_pwm": {"display_name": "PWM газа", "description": "PWM двигателя БПЛА", "unit": "мкс", "range": (1000, 2000), "category": "Управление"},
            "tracking_correlation_score": {"display_name": "Корреляция трекинга", "description": "Качество корреляции цели", "unit": "0..1", "range": (0, 1), "category": "Ошибки"},
            "tracking_status": {"display_name": "Статус трекинга", "description": "Статус обнаружения цели", "unit": "бинарный", "range": (0, 1), "category": "Состояния"},
            "uav_roll": {"display_name": "Крен БПЛА", "description": "Угол крена БПЛА", "unit": "градусы", "range": (-180, 180), "category": "IMU"},
            "uav_pitch": {"display_name": "Тангаж БПЛА", "description": "Угол тангажа БПЛА", "unit": "градусы", "range": (-90, 90), "category": "IMU"},
            "uav_yaw": {"display_name": "Рысканье БПЛА", "description": "Угол рысканья БПЛА", "unit": "градусы", "range": (-180, 180), "category": "IMU"},
        }

    def _field_meta(self, field: str) -> Dict[str, Any]:
        meta = self.field_catalog.get(field, {})
        if meta:
            return meta
        return {
            "display_name": field,
            "description": f"Техническое поле: {field}",
            "unit": self.get_field_unit(field)[0] if self.df is not None and field in self.df.columns else "",
            "category": self._guess_category(field),
        }

    def _guess_category(self, field: str) -> str:
        field_lower = field.lower()
        if any(kw in field_lower for kw in ["angle", "roll", "pitch", "yaw", "imu"]):
            return "Углы"
        if any(kw in field_lower for kw in ["pwm", "motor", "control"]):
            return "Управление"
        if any(kw in field_lower for kw in ["error", "correlation"]):
            return "Ошибки"
        if any(kw in field_lower for kw in ["attack_state", "tracker_state", "tracking_status"]):
            return "Состояния"
        if "offset" in field_lower:
            return "Трекинг"
        return "Прочее"

    def _populate_field_tree(self, category_filter: str = "Все", query: str = ""):
        self.field_tree.blockSignals(True)
        self.field_tree.clear()
        query = (query or "").strip().lower()
        category_filter = category_filter or "Все"

        categories: Dict[str, List[str]] = {}
        if self.df is not None:
            for field in self.df.columns:
                meta = self._field_meta(field)
                category = meta.get("category", "Прочее")
                if category_filter != "Все" and category != category_filter:
                    continue
                haystack = " ".join([
                    field,
                    str(meta.get("display_name", "")),
                    str(meta.get("description", "")),
                    str(meta.get("unit", "")),
                ]).lower()
                if query and query not in haystack:
                    continue
                categories.setdefault(category, []).append(field)

        for category in sorted(categories.keys()):
            cat_item = QTreeWidgetItem([category, "", ""])
            cat_item.setFlags(cat_item.flags() | Qt.ItemIsUserCheckable)
            cat_item.setCheckState(0, Qt.Unchecked)
            self.field_tree.addTopLevelItem(cat_item)
            for field in sorted(categories[category]):
                meta = self._field_meta(field)
                child = QTreeWidgetItem([
                    field,
                    str(meta.get("description", "")),
                    str(meta.get("unit", "")),
                ])
                child.setFlags(child.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable | Qt.ItemIsEnabled)
                child.setCheckState(0, Qt.Unchecked)
                child.setToolTip(0, str(meta.get("description", field)))
                child.setToolTip(1, str(meta.get("description", field)))
                child.setToolTip(2, f"Диапазон: {meta.get('range', '')}")
                cat_item.addChild(child)
            cat_item.setExpanded(True)
        self.field_tree.blockSignals(False)

    def _on_field_tree_item_changed(self, item: QTreeWidgetItem, column: int):
        if column != 0:
            return
        if item.childCount() > 0:
            state = item.checkState(0)
            for i in range(item.childCount()):
                child = item.child(i)
                child.setCheckState(0, state)

    def _get_selected_fields(self):
        """Вернуть поля, отмеченные чекбоксами."""
        if self.df is None or not hasattr(self, 'field_tree'):
            return []
        selected = []
        for i in range(self.field_tree.topLevelItemCount()):
            cat_item = self.field_tree.topLevelItem(i)
            for j in range(cat_item.childCount()):
                child = cat_item.child(j)
                if child.checkState(0) == Qt.Checked:
                    selected.append(child.text(0))
        return selected

    def set_episode_filter(self, start_time: Optional[float] = None, end_time: Optional[float] = None):
        """Установить фильтр по эпизоду для последующего контекстного построения графика."""
        self.episode_filter = {'start': start_time, 'end': end_time}
        if start_time is not None:
            self.time_start_spin.setValue(float(start_time))
        if end_time is not None:
            self.time_end_spin.setValue(float(end_time))
        self.status_label.setText(
            f"Фильтр эпизода: {start_time if start_time is not None else '—'} - {end_time if end_time is not None else '—'}"
        )

    def clear_metric_context(self):
        """Очистить контекст fail-метрики."""
        self.metric_context = {}
        if self.df is not None:
            self.status_label.setText("Контекст метрики очищен")

    def set_metric_context(self,
                           metric_name: str,
                           source_fields: Optional[List[str]] = None,
                           threshold: Optional[float] = None,
                           episode_range: Optional[Dict[str, float]] = None,
                           provenance: Optional[str] = None,
                           description: Optional[str] = None):
        """Запомнить контекст метрики и подготовить график исходных данных."""
        self.metric_context = {
            'metric_name': metric_name,
            'source_fields': list(source_fields or []),
            'threshold': threshold,
            'episode_range': episode_range or {},
            'provenance': provenance,
            'description': description,
        }
        if episode_range:
            self.set_episode_filter(episode_range.get('start'), episode_range.get('end'))
        self.status_label.setText(f"Контекст метрики: {metric_name}")

    def show_metric_context(self,
                            metric_name: str,
                            source_fields: Optional[List[str]] = None,
                            threshold: Optional[float] = None,
                            episode_range: Optional[Dict[str, float]] = None,
                            provenance: Optional[str] = None,
                            description: Optional[str] = None):
        """Открыть контекст метрики: выбрать поля, построить график и показать порог."""
        self.set_metric_context(
            metric_name=metric_name,
            source_fields=source_fields,
            threshold=threshold,
            episode_range=episode_range,
            provenance=provenance,
            description=description,
        )
        if self.df is None:
            return

        resolved_fields, unresolved_fields = self._resolve_context_fields(source_fields or [])

        # Для контекстного режима сначала показываем полный список полей,
        # чтобы source_fields гарантированно можно было выбрать по стандартному имени или alias.
        if resolved_fields:
            if self.category_combo.currentText() != "Все":
                self.category_combo.blockSignals(True)
                self.category_combo.setCurrentText("Все")
                self.category_combo.blockSignals(False)
                self.update_field_list()
            self.select_fields(resolved_fields)
            self.plot_selected()
            return

        if source_fields:
            unresolved_text = ", ".join(unresolved_fields or source_fields)
            self.status_label.setText(
                f"Невозможно построить график для {metric_name}: отсутствуют поля {unresolved_text} в загруженных данных"
            )
            QMessageBox.warning(
                self,
                "Невозможно построить график",
                f"Для метрики {metric_name} в текущих данных отсутствуют все source_fields:\n"
                f"{unresolved_text}"
            )
            return

        # Если source_fields не заданы, оставляем обычное поведение ручного построения
        self.plot_selected()

    def _resolve_context_fields(self, source_fields: List[str]):
        """Сопоставить source_fields с реальными колонками текущего DataFrame."""
        if self.df is None:
            return [], list(source_fields or [])

        available_set = set(self.df.columns)
        resolved = []
        unresolved = []
        for field in source_fields or []:
            candidate = self._resolve_single_context_field(field, available_set)
            if candidate is not None:
                resolved.append(candidate)
            else:
                unresolved.append(field)
        return resolved, unresolved

    def _resolve_single_context_field(self, field: str, available_set: set):
        """Найти реальный столбец для стандартного или raw имени поля.

        Важно: один стандартный показатель может иметь несколько raw-алиасов
        (например, forcing_sum может быть представлен как sum_output или SAU_SUM_OUTPUT).
        Поэтому проверяем все кандидаты, а не только один reverse-элемент.
        """
        if field in available_set:
            return field

        field_lower = field.lower()
        for candidate in available_set:
            if candidate.lower() == field_lower:
                return candidate

        # 1) Если field — стандартное имя, ищем все raw-ключи, которые маппятся в него.
        try:
            for raw_key, std_name in self._field_mapper.klin_log_mapping.items():
                if std_name == field:
                    for candidate in available_set:
                        if candidate.lower() == raw_key.lower():
                            return candidate
        except Exception:
            pass

        # 2) Если field — raw-имя, ищем его стандартный эквивалент и проверяем его наличие.
        try:
            std_name = self._field_mapper.klin_log_mapping.get(field)
            if std_name:
                for candidate in available_set:
                    if candidate.lower() == std_name.lower():
                        return candidate
        except Exception:
            pass

        # 3) На случай, если DataFrame уже содержит стандартное имя, а source_fields пришли raw-именем.
        try:
            for raw_key, std_name in self._field_mapper.klin_log_mapping.items():
                if raw_key.lower() == field_lower:
                    for candidate in available_set:
                        if candidate.lower() == std_name.lower():
                            return candidate
        except Exception:
            pass

        return None

    def select_fields(self, fields: List[str]):
        """Выбрать в дереве поля по именам."""
        wanted = set(fields or [])
        if not hasattr(self, 'field_tree'):
            return
        for i in range(self.field_tree.topLevelItemCount()):
            cat_item = self.field_tree.topLevelItem(i)
            for j in range(cat_item.childCount()):
                item = cat_item.child(j)
                item.setCheckState(0, Qt.Checked if item.text(0) in wanted else Qt.Unchecked)

    def _configure_time_canvas_geometry(self, n_fields: int):
        """Подстраивает размер figure под число отображаемых полей.

        Важно: не задаём жёсткий minimumHeight для canvas и не фиксируем размеры
        сплиттера, чтобы основное окно оставалось нормально растягиваемым.
        """
        if n_fields <= 1:
            fig_height = 4.8
        elif n_fields == 2:
            fig_height = 5.6
        else:
            # Для 3+ рядов отдаём фигуре заметно больше высоты,
            # чтобы каждый subplot оставался читаемым.
            fig_height = max(7.2, 3.15 * n_fields)

        self.fig_time.set_size_inches(10.5, fig_height, forward=True)
        self.canvas_time.updateGeometry()
        self.canvas_time.draw_idle()

    def _clear_time_figure(self):
        """Полностью сбрасывает временной график, включая дополнительные оси."""
        for ax in list(self.additional_axes):
            try:
                ax.remove()
            except Exception:
                pass
        self.additional_axes.clear()
        self.fig_time.clear()
        self.ax_time = None

    def plot_selected(self):
        """Строит временные ряды в отдельном окне и обновляет вспомогательные графики."""
        if self.df is None:
            QMessageBox.warning(self, "Нет данных", "Сначала загрузите лог.")
            return

        fields = self._get_selected_fields()
        if not fields:
            QMessageBox.warning(self, "Нет выбора", "Отметьте хотя бы одно поле чекбоксом.")
            return

        # Получаем данные с учётом временного диапазона
        if self.time_column in self.df.columns:
            time_series = self.df[self.time_column]
            start_time = self.time_start_spin.value()
            end_time = self.time_end_spin.value()
            mask = (time_series >= start_time) & (time_series <= end_time)
            time = time_series[mask].values
        else:
            time = np.arange(len(self.df))
            mask = slice(None)

        context_threshold = self.metric_context.get('threshold')
        context_episode = self.metric_context.get('episode_range') or {}

        # Подготовка данных для каждого поля
        field_data = {}
        for field in fields:
            values = self.df.loc[mask, field].values

            if self.filter_nan_check.isChecked():
                valid = ~np.isnan(values)
                values = values[valid]
                time_field = time[valid] if self.time_column in self.df.columns else np.arange(len(values))
            else:
                time_field = time

            unit, scale_factor = self.get_field_unit(field)
            if scale_factor != 1.0:
                values = values * scale_factor

            if self.normalize_check.isChecked() and len(values) > 0:
                min_val = np.nanmin(values)
                max_val = np.nanmax(values)
                if max_val > min_val:
                    values = (values - min_val) / (max_val - min_val)
                    unit = "норм."

            window = self.smoothing_spin.value()
            if window > 1 and len(values) > window:
                values_smooth = np.convolve(values, np.ones(window) / window, mode='same')
            else:
                values_smooth = values

            field_data[field] = {
                'time': time_field,
                'values': values_smooth,
                'unit': unit,
            }

        if self.plot_window is None:
            self.plot_window = TimeSeriesPlotWindow(self)
        self.plot_window.render_plot(
            plot_kind=self.plot_kind_combo.currentText() if hasattr(self, 'plot_kind_combo') else "Временные ряды",
            field_data=field_data,
            fields=fields,
            time_column_present=(self.time_column in self.df.columns),
            context_threshold=context_threshold,
            context_episode=context_episode,
            metric_name=self.metric_context.get('metric_name'),
            single_graph=self.single_graph_check.isChecked() if hasattr(self, 'single_graph_check') else False,
        )
        self.plot_window.show()
        self.plot_window.raise_()
        self.plot_window.activateWindow()

        # Вспомогательные графики в основной вкладке оставляем, но они всегда строятся заново
        colors = ['blue', 'green', 'red', 'orange', 'purple', 'brown']
        first_field = fields[0]
        data = field_data[first_field]

        self.ax_hist.clear()
        self.ax_hist.hist(data['values'][~np.isnan(data['values'])], bins=50, alpha=0.7, color=colors[0])
        self.ax_hist.set_xlabel(f"{first_field} ({data['unit']})")
        self.ax_hist.set_ylabel("Частота")
        self.ax_hist.set_title(f"Распределение: {first_field}")
        self.ax_hist.grid(True, alpha=0.3)
        self.canvas_hist.draw_idle()

        self.ax_scatter.clear()
        self.ax_scatter.scatter(data['time'], data['values'], s=1, alpha=0.5, color=colors[0])
        self.ax_scatter.set_xlabel("Время (с)")
        self.ax_scatter.set_ylabel(f"{first_field} ({data['unit']})")
        self.ax_scatter.set_title(f"Scatter: {first_field} vs время")
        self.ax_scatter.grid(True, alpha=0.3)
        self.canvas_scatter.draw_idle()

        status_msg = f"Построены графики для {len(fields)} полей (точек: {len(data['values'])})"
        if self.metric_context.get('metric_name'):
            status_msg = f"{self.metric_context['metric_name']}: " + status_msg
        self.status_label.setText(status_msg)

    # Поля, которые точно НЕ являются угловыми (миллиградусами)
    _NON_ANGULAR_KEYWORDS = [
        'pwm', 'motor', 'power', 'output', 'rc_', 'rc_roll', 'rc_pitch',
        'rc_yaw', 'rc_cmd', 'speed', 'distance', 'voltage', 'current',
        'temperature', 'state', 'tracker_state', 'attack_state',
        'gas', 'forcing', 'pid', 'balance_error',
    ]

    def get_field_unit(self, field):
        """Определяет единицу измерения поля и возвращает (unit_label, scale_factor)."""
        if field is None or field not in self.df.columns:
            return ("ед.", 1.0)

        field_lower = field.lower()

        # PWM / RC / Motor — микросекунды, без масштабирования
        if any(kw in field_lower for kw in ['pwm', 'motor_out', 'motor_power']):
            return ("мкс", 1.0)

        # RC команды — безразмерные (обычно -10000..10000)
        if field_lower.startswith('rc_'):
            return ("RC", 1.0)

        # Скорость (control_speed, gyro speed)
        if 'speed' in field_lower:
            return ("ед./с", 1.0)

        # Расстояние
        if 'distance' in field_lower:
            return ("ед.", 1.0)

        # Состояния (целочисленные)
        if 'state' in field_lower:
            return ("", 1.0)

        # Угловые поля: проверяем, нужно ли масштабирование
        if any(kw in field_lower for kw in ['angle', 'roll', 'pitch', 'yaw', 'imu', 'gyro', 'acc']):
            if self.scale_check.isChecked():
                series = self.df[field].dropna()
                if len(series) > 0:
                    max_abs = max(abs(series.max()), abs(series.min()))
                    if max_abs > 1000:
                        # Сырые значения > 1000 — миллиградусы или сырые 16-битные
                        return ("градусы", 0.001)
                    else:
                        return ("градусы", 1.0)
            return ("градусы", 1.0)

        # tracker_offset — может быть в пикселях или градусах
        if 'offset' in field_lower:
            return ("ед.", 1.0)

        return ("ед.", 1.0)

    def is_millidegrees_field(self, field):
        """Определяет, является ли поле миллиградусами (эвристика)."""
        if field is None or field not in self.df.columns:
            return False

        field_lower = field.lower()

        # Исключаем PWM, RC, моторные и другие не-угловые поля
        if any(kw in field_lower for kw in self._NON_ANGULAR_KEYWORDS):
            return False

        if any(kw in field_lower for kw in ['angle', 'roll', 'pitch', 'yaw']):
            series = self.df[field].dropna()
            if len(series) > 0:
                max_val = series.max()
                min_val = series.min()
                if max_val > 1000 or min_val < -1000:
                    return True
        return False

    def detect_anomalies(self):
        """Обнаруживает аномалии скачков 180→0."""
        if self.df is None:
            QMessageBox.warning(self, "Нет данных", "Сначала загрузите лог.")
            return

        threshold = self.threshold_spin.value()
        self.anomalies = []

        # Исключаем PWM, RC, motor и другие не-угловые поля
        angular_fields = [
            col for col in self.df.columns
            if any(kw in col.lower() for kw in ['angle', 'roll', 'pitch', 'yaw'])
            and not any(kw in col.lower() for kw in self._NON_ANGULAR_KEYWORDS)
        ]

        for field in angular_fields:
            series = self.df[field].dropna()
            if len(series) < 2:
                continue
            diff = series.diff().abs()
            # Определяем порог в единицах поля (градусы или миллиградусы)
            # Если значения большие (>1000), считаем что это миллиградусы, порог умножаем на 1000
            if series.max() > 1000:
                field_threshold = threshold * 1000
            else:
                field_threshold = threshold

            jump_indices = diff[diff > field_threshold].index
            for idx in jump_indices:
                prev = series.loc[idx - 1] if idx - 1 in series.index else None
                curr = series.loc[idx]
                time_val = self.df.loc[idx, self.time_column] if self.time_column in self.df.columns else idx
                self.anomalies.append({
                    'field': field,
                    'index': idx,
                    'previous': prev,
                    'current': curr,
                    'jump': diff.loc[idx],
                    'time': time_val
                })

        self.update_anomaly_table()
        self.highlight_anomalies_on_plot()
        self.status_label.setText(f"Обнаружено {len(self.anomalies)} аномалий")

    def update_anomaly_table(self):
        """Обновляет таблицу аномалий."""
        self.anomaly_table.setRowCount(len(self.anomalies))
        for i, anomaly in enumerate(self.anomalies):
            self.anomaly_table.setItem(i, 0, QTableWidgetItem(anomaly['field']))
            self.anomaly_table.setItem(i, 1, QTableWidgetItem(str(anomaly['index'])))
            self.anomaly_table.setItem(i, 2, QTableWidgetItem(f"{anomaly['previous']:.2f}" if anomaly['previous'] is not None else ""))
            self.anomaly_table.setItem(i, 3, QTableWidgetItem(f"{anomaly['current']:.2f}"))
            self.anomaly_table.setItem(i, 4, QTableWidgetItem(f"{anomaly['jump']:.2f}"))
            self.anomaly_table.setItem(i, 5, QTableWidgetItem(f"{anomaly['time']:.2f}"))

    def highlight_anomalies_on_plot(self):
        """Выделяет аномалии на графике временного ряда."""
        if not self.anomalies:
            return

        # Получаем первое отмеченное поле
        selected_fields = self._get_selected_fields()
        if not selected_fields:
            field = self.anomalies[0]['field'] if self.anomalies else None
            if not field:
                return
        else:
            field = selected_fields[0]

        # Фильтруем аномалии по текущему полю
        field_anomalies = [a for a in self.anomalies if a['field'] == field]
        if not field_anomalies:
            return

        # Добавляем маркеры на график
        self.ax_time.clear()
        if self.time_column in self.df.columns:
            time = self.df[self.time_column]
        else:
            time = np.arange(len(self.df))

        values = self.df[field].values
        _, scale_factor = self.get_field_unit(field)
        if scale_factor != 1.0:
            values = values * scale_factor

        self.ax_time.plot(time, values, label=field, linewidth=1, color='blue')

        # Отмечаем аномалии красными точками
        anomaly_times = [a['time'] for a in field_anomalies]
        anomaly_values = [self.df.loc[a['index'], field] for a in field_anomalies]
        if scale_factor != 1.0:
            anomaly_values = [v * scale_factor for v in anomaly_values]

        self.ax_time.scatter(anomaly_times, anomaly_values, color='red', s=30, zorder=5, label='Аномалии')

        self.ax_time.set_xlabel("Время (с)")
        _, unit = self.get_field_unit(field)
        self.ax_time.set_ylabel(f"{field} ({unit})")
        self.ax_time.set_title(f"Временной ряд с аномалиями: {field}")
        self.ax_time.legend()
        self.ax_time.grid(True, alpha=0.3)
        self.canvas_time.draw()

    def get_current_plot_data(self):
        """
        Возвращает DataFrame с данными, которые отображаются на графике временного ряда.
        Для нескольких выбранных полей возвращает общую временную ось и все столбцы.
        Учитывает временной диапазон, фильтрацию NaN, масштабирование, нормализацию
        и сглаживание.
        """
        if self.df is None:
            return None

        selected_fields = self._get_selected_fields()
        if not selected_fields:
            if self.anomalies:
                selected_fields = [self.anomalies[0]['field']]
            else:
                angular_fields = [
                    col for col in self.df.columns
                    if any(kw in col.lower() for kw in ['angle', 'roll', 'pitch', 'yaw'])
                ]
                fallback_field = angular_fields[0] if angular_fields else (self.df.columns[0] if len(self.df.columns) > 0 else None)
                if not fallback_field:
                    return None
                selected_fields = [fallback_field]

        if self.time_column in self.df.columns:
            time_series = self.df[self.time_column]
            start_time = self.time_start_spin.value()
            end_time = self.time_end_spin.value()
            base_mask = (time_series >= start_time) & (time_series <= end_time)
            time = time_series[base_mask].values
        else:
            base_mask = slice(None)
            time = np.arange(len(self.df))

        df_out = pd.DataFrame({'time': time})
        kept_any_values = False

        for field in selected_fields:
            if field not in self.df.columns:
                logger.warning("Поле %s отсутствует в DataFrame при подготовке CSV-экспорта", field)
                continue

            values = self.df.loc[base_mask, field].values if self.time_column in self.df.columns else self.df[field].values
            if self.filter_nan_check.isChecked():
                valid = ~np.isnan(values)
                # Сохраняем общую временную ось: вместо удаления строк по одному полю
                # оставляем NaN в колонке, чтобы CSV корректно экспортировал несколько серий.
                if np.any(~valid):
                    values = values.astype(float, copy=True)
                    values[~valid] = np.nan

            _, scale_factor = self.get_field_unit(field)
            if scale_factor != 1.0:
                values = values * scale_factor

            if self.normalize_check.isChecked() and len(values) > 0:
                finite_values = values[~np.isnan(values)]
                if len(finite_values) > 0:
                    min_val = np.nanmin(finite_values)
                    max_val = np.nanmax(finite_values)
                    if max_val > min_val:
                        values = (values - min_val) / (max_val - min_val)

            window = self.smoothing_spin.value()
            if window > 1 and len(values) > window:
                values_smooth = np.convolve(values, np.ones(window) / window, mode='same')
            else:
                values_smooth = values

            df_out[field] = values_smooth
            kept_any_values = True

        if not kept_any_values:
            return None

        return df_out

    def save_plot_data(self):
        """Сохраняет текущие данные графика в CSV файл."""
        if self.df is None:
            QMessageBox.warning(self, "Нет данных", "Сначала загрузите лог.")
            return

        df_out = self.get_current_plot_data()
        if df_out is None or len(df_out) == 0:
            QMessageBox.warning(self, "Нет данных", "Нет данных для сохранения.")
            return

        path, _ = QFileDialog.getSaveFileName(self, "Сохранить данные графика", "", "CSV файлы (*.csv);;Все файлы (*)")
        if not path:
            return

        try:
            df_out.to_csv(path, index=False, encoding='utf-8')
            self.status_label.setText(f"Данные сохранены в {os.path.basename(path)}")
            logger.info(f"Данные графика сохранены в {path}")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка сохранения", f"Не удалось сохранить файл:\n{str(e)}")
            logger.error(f"Ошибка сохранения CSV: {e}")

    def reset_plots(self):
        """Очищает все графики, таблицу аномалий, выбор полей и окно графиков."""
        if self.plot_window is not None:
            try:
                self.plot_window.close()
            except Exception:
                pass
            self.plot_window = None

        self._clear_time_figure()
        self._configure_time_canvas_geometry(1)
        self.ax_time = self.fig_time.add_subplot(111)

        # Определяем, есть ли данные для корректной подписи оси X
        has_time_column = False
        if self.df is not None and self.time_column in self.df.columns:
            has_time_column = True

        # Очищаем оси графиков и сбрасываем настройки
        self.ax_time.clear()
        self.ax_time.set_xlabel("Время (с)" if has_time_column else "Индекс")
        self.ax_time.set_ylabel("Значение")
        self.ax_time.set_title("Временные ряды")
        self.ax_time.tick_params(axis='y', labelcolor='black')
        legend = self.ax_time.get_legend()
        if legend is not None:
            legend.remove()
        self.ax_time.grid(True, alpha=0.3)
        self.canvas_time.draw_idle()

        self.ax_hist.clear()
        self.ax_hist.set_xlabel("Значение")
        self.ax_hist.set_ylabel("Частота")
        self.ax_hist.set_title("Распределение")
        self.ax_hist.grid(True, alpha=0.3)
        self.canvas_hist.draw_idle()

        self.ax_scatter.clear()
        self.ax_scatter.set_xlabel("Время (с)" if has_time_column else "Индекс")
        self.ax_scatter.set_ylabel("Значение")
        self.ax_scatter.set_title("Scatter plot")
        self.ax_scatter.grid(True, alpha=0.3)
        self.canvas_scatter.draw_idle()

        # Очищаем таблицу аномалий, если она есть в текущей сборке UI
        if hasattr(self, 'anomaly_table') and self.anomaly_table is not None:
            self.anomaly_table.setRowCount(0)
        self.anomalies.clear()

        # Сбрасываем выбор полей
        if hasattr(self, 'field_tree'):
            for i in range(self.field_tree.topLevelItemCount()):
                cat_item = self.field_tree.topLevelItem(i)
                cat_item.setCheckState(0, Qt.Unchecked)
                for j in range(cat_item.childCount()):
                    cat_item.child(j).setCheckState(0, Qt.Unchecked)

        # Сбрасываем статус
        self.status_label.setText("Графики сброшены")
        logger.info("Графики, окно, выбор полей и таблица аномалий очищены")

    def contextMenuEvent(self, event):
        """Контекстное меню для дополнительных действий."""
        pass

if __name__ == "__main__":
    # Тестовый запуск вкладки
    app = QApplication(sys.argv)
    window = VisualizationTab()
    window.show()
    sys.exit(app.exec_())