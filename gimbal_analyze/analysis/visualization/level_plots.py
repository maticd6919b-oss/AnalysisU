"""
Модуль визуализации для анализа метрик и диагностики с использованием pyqtgraph.
Согласно методике KLIN v1.3, часть 4 плана рефакторинга и Part 9 документации.
Использует PyQt5 + pyqtgraph для интерактивной визуализации.
"""
import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Any
import pyqtgraph as pg
from pyqtgraph import PlotWidget, PlotItem, GraphicsLayoutWidget
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGroupBox
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QPen, QBrush

from gimbal_analyze.analysis.base_analyzer import AnalysisResult


class LevelPlots:
    """Генерация графиков для каждого уровня анализа с использованием pyqtgraph."""
    
    def __init__(self, parent_widget: Optional[QWidget] = None):
        """
        Инициализация модуля визуализации.
        
        Args:
            parent_widget: Родительский виджет PyQt5 для встраивания графиков
        """
        self.parent_widget = parent_widget
        self.plot_widgets = {}
        
        # Настройка стилей pyqtgraph
        pg.setConfigOptions(antialias=True)
        pg.setConfigOption('background', 'w')
        pg.setConfigOption('foreground', 'k')
    
    def create_plot_widget(self, title: str, width: int = 600, height: int = 400) -> PlotWidget:
        """
        Создание виджета графика pyqtgraph.
        
        Args:
            title: Заголовок графика
            width: Ширина виджета
            height: Высота виджета
            
        Returns:
            PlotWidget: Виджет графика pyqtgraph
        """
        plot_widget = PlotWidget()
        plot_widget.setTitle(title, color='k', size='12pt')
        plot_widget.setLabel('left', 'Значение')
        plot_widget.setLabel('bottom', 'Время, с')
        plot_widget.showGrid(x=True, y=True, alpha=0.3)
        plot_widget.setMinimumSize(width, height)
        
        # Добавляем легенду
        plot_widget.addLegend()
        
        return plot_widget
    
    def plot_level1_sau(self, data: pd.DataFrame, result: AnalysisResult) -> Dict[str, PlotWidget]:
        """
        Графики уровня 1: САУ (система автоматического управления).
        
        Согласно Part 9A:
        1. Временной ряд сырой ошибки ε_raw(t)
        2. Гистограмма распределения ошибок
        3. Heatmap потерь цели
        4. Scatter plot позиции bbox
        
        Args:
            data: DataFrame с сырыми данными
            result: Результаты анализа уровня 1
            
        Returns:
            Dict[str, PlotWidget]: Словарь с виджетами графиков
        """
        plots = {}
        
        # 1. Временной ряд сырой ошибки
        if 'timestamp' in data.columns and 'epsilon_raw' in data.columns:
            plot1 = self.create_plot_widget('L1: Сырая ошибка САУ во времени')
            
            # Сырая ошибка
            plot1.plot(data['timestamp'], data['epsilon_raw'], 
                      pen=pg.mkPen(color='b', width=2), 
                      name='Сырая ошибка ε_raw')
            
            # Пороги ±2° (если данные в градусах)
            threshold = result.thresholds.get('epsilon_raw_rms_max', 0.05)
            plot1.plot([data['timestamp'].min(), data['timestamp'].max()], 
                      [threshold, threshold], 
                      pen=pg.mkPen(color='r', width=1, style=Qt.DashLine),
                      name=f'Порог (+{threshold:.2f})')
            plot1.plot([data['timestamp'].min(), data['timestamp'].max()], 
                      [-threshold, -threshold], 
                      pen=pg.mkPen(color='r', width=1, style=Qt.DashLine),
                      name=f'Порог (-{threshold:.2f})')
            
            plots['l1_raw_error'] = plot1
        
        # 2. Гистограмма распределения ошибок
        if 'epsilon_filtered' in data.columns:
            plot2 = self.create_plot_widget('L1: Распределение фильтрованной ошибки')
            
            # Преобразуем в гистограмму
            filtered_error = data['epsilon_filtered'].dropna()
            if len(filtered_error) > 0:
                y, x = np.histogram(filtered_error, bins=50)
                plot2.plot(x, y, stepMode=True, fillLevel=0, 
                          brush=(0, 0, 255, 150), pen=pg.mkPen(color='b', width=1),
                          name='Распределение ошибки')
                
                # Среднее значение
                mean_val = filtered_error.mean()
                plot2.plot([mean_val, mean_val], [0, max(y)], 
                          pen=pg.mkPen(color='g', width=2, style=Qt.DashLine),
                          name=f'Среднее: {mean_val:.3f}')
                
                # Порог
                threshold = result.thresholds.get('epsilon_filtered_rms_max', 0.05)
                plot2.plot([threshold, threshold], [0, max(y)], 
                          pen=pg.mkPen(color='r', width=2, style=Qt.DashLine),
                          name=f'Порог: {threshold:.3f}')
            
            plots['l1_error_distribution'] = plot2
        
        # 3. Коэффициент Калмана во времени
        if 'timestamp' in data.columns and 'kalman_gain' in data.columns:
            plot3 = self.create_plot_widget('L1: Коэффициент фильтра Калмана')
            
            plot3.plot(data['timestamp'], data['kalman_gain'], 
                      pen=pg.mkPen(color='g', width=2),
                      name='Коэффициент Калмана')
            
            # Минимальный порог
            threshold = result.thresholds.get('kalman_gain_min', 0.6)
            plot3.plot([data['timestamp'].min(), data['timestamp'].max()], 
                      [threshold, threshold], 
                      pen=pg.mkPen(color='r', width=1, style=Qt.DashLine),
                      name=f'Минимальный порог: {threshold:.2f}')
            
            plots['l1_kalman_gain'] = plot3
        
        return plots
    
    def plot_level2_filtering(self, data: pd.DataFrame, result: AnalysisResult) -> Dict[str, PlotWidget]:
        """
        Графики уровня 2: Фильтрация.
        
        Согласно Part 9A:
        1. Сравнение raw vs filtered
        2. SNR(t) - отношение сигнал/шум
        3. Задержка фильтра T_lag(t)
        4. Спектральный анализ (FFT)
        
        Args:
            data: DataFrame с данными уровня 2
            result: Результаты анализа уровня 2
            
        Returns:
            Dict[str, PlotWidget]: Словарь с виджетами графиков
        """
        plots = {}
        
        # 1. Сравнение raw vs filtered
        if all(col in data.columns for col in ['timestamp', 'epsilon_raw', 'epsilon_filtered']):
            plot1 = self.create_plot_widget('L2: Сравнение raw vs filtered')
            
            # Сырая ошибка (тонкая серая линия)
            plot1.plot(data['timestamp'], data['epsilon_raw'], 
                      pen=pg.mkPen(color=(128, 128, 128), width=1, alpha=0.7),
                      name='Сырая ошибка')
            
            # Отфильтрованная ошибка (жирная синяя линия)
            plot1.plot(data['timestamp'], data['epsilon_filtered'], 
                      pen=pg.mkPen(color='b', width=2),
                      name='Отфильтрованная ошибка')
            
            plots['l2_raw_vs_filtered'] = plot1
        
        # 2. SNR(t) - если есть данные SNR
        if 'timestamp' in data.columns and 'snr' in data.columns:
            plot2 = self.create_plot_widget('L2: Отношение сигнал/шум (SNR)')
            
            plot2.plot(data['timestamp'], data['snr'], 
                      pen=pg.mkPen(color='g', width=2),
                      name='SNR')
            
            # Порог 15 дБ
            plot2.plot([data['timestamp'].min(), data['timestamp'].max()], 
                      [15, 15], 
                      pen=pg.mkPen(color='r', width=1, style=Qt.DashLine),
                      name='Порог (15 дБ)')
            
            plots['l2_snr'] = plot2
        
        # 3. Задержка фильтра - если есть данные
        if 'timestamp' in data.columns and 'filter_lag' in data.columns:
            plot3 = self.create_plot_widget('L2: Задержка фильтра')
            
            plot3.plot(data['timestamp'], data['filter_lag'] * 1000,  # в мс
                      pen=pg.mkPen(color='m', width=2),
                      name='Задержка фильтра')
            
            # Порог 30 мс
            plot3.plot([data['timestamp'].min(), data['timestamp'].max()], 
                      [30, 30], 
                      pen=pg.mkPen(color='r', width=1, style=Qt.DashLine),
                      name='Порог (30 мс)')
            
            plots['l2_filter_lag'] = plot3
        
        return plots
    
    def plot_level3_pid(self, data: pd.DataFrame, result: AnalysisResult) -> Dict[str, PlotWidget]:
        """
        Графики уровня 3: ПИД-регулятор.
        
        Согласно Part 9B:
        1. Step response (переходная характеристика)
        2. Компоненты ПИД (P, I, D)
        3. Phase portrait (фазовый портрет)
        4. Ошибка vs время установления
        
        Args:
            data: DataFrame с данными уровня 3
            result: Результаты анализа уровня 3
            
        Returns:
            Dict[str, PlotWidget]: Словарь с виджетами графиков
        """
        plots = {}
        
        # 1. Step response - если есть данные ошибки
        if 'timestamp' in data.columns and 'error' in data.columns:
            plot1 = self.create_plot_widget('L3: Переходная характеристика (Step Response)')
            
            plot1.plot(data['timestamp'], data['error'], 
                      pen=pg.mkPen(color='b', width=2),
                      name='Ошибка ε(t)')
            
            # Порог установления ±5%
            if 'setpoint' in data.columns:
                setpoint = data['setpoint'].iloc[-1] if not data['setpoint'].empty else 0
                threshold_5pct = abs(setpoint) * 0.05
                plot1.plot([data['timestamp'].min(), data['timestamp'].max()], 
                          [threshold_5pct, threshold_5pct], 
                          pen=pg.mkPen(color='g', width=1, style=Qt.DashLine),
                          name='±5% от уставки')
                plot1.plot([data['timestamp'].min(), data['timestamp'].max()], 
                          [-threshold_5pct, -threshold_5pct], 
                          pen=pg.mkPen(color='g', width=1, style=Qt.DashLine))
            
            plots['l3_step_response'] = plot1
        
        # 2. Компоненты ПИД - если есть данные
        pid_components = ['u_p', 'u_i', 'u_d', 'u_total']
        if 'timestamp' in data.columns and any(comp in data.columns for comp in pid_components):
            plot2 = self.create_plot_widget('L3: Компоненты ПИД-регулятора')
            
            colors = ['b', 'g', 'r', 'k']
            names = ['P-компонента', 'I-компонента', 'D-компонента', 'Суммарное управление']
            
            for i, comp in enumerate(pid_components):
                if comp in data.columns:
                    plot2.plot(data['timestamp'], data[comp], 
                              pen=pg.mkPen(color=colors[i], width=2),
                              name=names[i])
            
            plots['l3_pid_components'] = plot2
        
        # 3. Phase portrait - если есть ошибка и её производная
        if all(col in data.columns for col in ['error', 'error_derivative']):
            plot3 = self.create_plot_widget('L3: Фазовый портрет (ε vs dε/dt)')
            
            # Scatter plot
            scatter = pg.ScatterPlotItem(size=5, brush=pg.mkBrush(255, 0, 0, 150))
            scatter.setData(data['error'], data['error_derivative'])
            plot3.addItem(scatter)
            
            plot3.setLabel('left', 'dε/dt (град/с)')
            plot3.setLabel('bottom', 'ε (град)')
            plot3.setTitle('L3: Фазовый портрет')
            
            # Цель (0, 0)
            plot3.plot([0], [0], symbol='o', symbolSize=10, symbolBrush='g',
                      name='Цель (0, 0)')
            
            plots['l3_phase_portrait'] = plot3
        
        return plots
    
    def plot_level4_forcing(self, data: pd.DataFrame, result: AnalysisResult) -> Dict[str, PlotWidget]:
        """
        Графики уровня 4: Форсинг.
        
        Согласно Part 9B:
        1. Компоненты форсинга (PROP, DIFF, SUM)
        2. Rejection Ratio vs дальность
        3. Баланс компонентов форсинга
        4. Waterfall plot (3D)
        
        Args:
            data: DataFrame с данными уровня 4
            result: Результаты анализа уровня 4
            
        Returns:
            Dict[str, PlotWidget]: Словарь с виджетами графиков
        """
        plots = {}
        
        # 1. Компоненты форсинга
        forcing_components = ['u_PROP', 'u_DIFF', 'u_SUM']
        if 'timestamp' in data.columns and any(comp in data.columns for comp in forcing_components):
            plot1 = self.create_plot_widget('L4: Компоненты форсинга')
            
            colors = ['b', 'r', 'k']
            names = ['PROP форсинг', 'DIFF форсинг', 'Суммарный форсинг']
            
            for i, comp in enumerate(forcing_components):
                if comp in data.columns:
                    plot1.plot(data['timestamp'], data[comp], 
                              pen=pg.mkPen(color=colors[i], width=2),
                              name=names[i])
            
            # Базовое ПИД управление (если есть)
            if 'u_pid' in data.columns:
                plot1.plot(data['timestamp'], data['u_pid'], 
                          pen=pg.mkPen(color='gray', width=1, style=Qt.DashLine),
                          name='Базовое ПИД')
            
            plots['l4_forcing_components'] = plot1
        
        # 2. Rejection Ratio vs дальность
        if all(col in data.columns for col in ['range', 'RR_SUM']):
            plot2 = self.create_plot_widget('L4: Rejection Ratio vs Дальность')
            
            # Scatter plot
            scatter = pg.ScatterPlotItem(size=8, brush=pg.mkBrush(0, 0, 255, 150))
            scatter.setData(data['range'], data['RR_SUM'])
            plot2.addItem(scatter)
            
            plot2.setLabel('left', 'RR_SUM')
            plot2.setLabel('bottom', 'Дальность, м')
            
            # Порог RR = 2.0
            plot2.plot([data['range'].min(), data['range'].max()], 
                      [2.0, 2.0], 
                      pen=pg.mkPen(color='r', width=1, style=Qt.DashLine),
                      name='Порог RR = 2.0')
            
            # Линия регрессии
            if len(data) > 1:
                z = np.polyfit(data['range'], data['RR_SUM'], 1)
                p = np.poly1d(z)
                x_fit = np.linspace(data['range'].min(), data['range'].max(), 100)
                y_fit = p(x_fit)
                plot2.plot(x_fit, y_fit, pen=pg.mkPen(color='g', width=2),
                          name='Тренд')
            
            plots['l4_rr_vs_range'] = plot2
        
        # 3. Баланс компонентов форсинга
        if 'timestamp' in data.columns and 'B_total' in data.columns:
            plot3 = self.create_plot_widget('L4: Баланс компонентов форсинга')
            
            plot3.plot(data['timestamp'], data['B_total'],
                      pen=pg.mkPen(color='purple', width=2),
                      name='Баланс B_total')
            
            # Оптимальная зона 0.4-0.8
            plot3.plot([data['timestamp'].min(), data['timestamp'].max()],
                      [0.8, 0.8],
                      pen=pg.mkPen(color='g', width=1, style=Qt.DashLine),
                      name='Верхний порог (0.8)')
            plot3.plot([data['timestamp'].min(), data['timestamp'].max()],
                      [0.4, 0.4],
                      pen=pg.mkPen(color='g', width=1, style=Qt.DashLine),
                      name='Нижний порог (0.4)')
            
            # Зона оптимального баланса (заливка)
            import pyqtgraph as pg
            optimal_zone = pg.LinearRegionItem(values=[0.4, 0.8], brush=(0, 255, 0, 50))
            plot3.addItem(optimal_zone)
            
            plots['l4_balance'] = plot3
        
        return plots
    
    def plot_level5_adaptation(self, data: pd.DataFrame, result: AnalysisResult) -> Dict[str, PlotWidget]:
        """
        Графики уровня 5: Адаптация.
        
        Согласно Part 9B:
        1. Динамика адаптации коэффициентов
        2. Корреляция K_i с условиями
        3. Heatmap адаптации
        4. Эффективность адаптации
        
        Args:
            data: DataFrame с данными уровня 5
            result: Результаты анализа уровня 5
            
        Returns:
            Dict[str, PlotWidget]: Словарь с виджетами графиков
        """
        plots = {}
        
        # 1. Динамика адаптации коэффициентов
        adaptation_coeffs = ['K_i_adapted', 'K_p_adapted', 'K_d_adapted']
        if 'timestamp' in data.columns and any(comp in data.columns for comp in adaptation_coeffs):
            plot1 = self.create_plot_widget('L5: Динамика адаптации коэффициентов')
            
            colors = ['b', 'g', 'r']
            names = ['K_i адаптированный', 'K_p адаптированный', 'K_d адаптированный']
            
            for i, coeff in enumerate(adaptation_coeffs):
                if coeff in data.columns:
                    plot1.plot(data['timestamp'], data[coeff],
                              pen=pg.mkPen(color=colors[i], width=2),
                              name=names[i])
            
            # Базовые значения (если есть)
            if 'K_i_base' in data.columns:
                plot1.plot(data['timestamp'], data['K_i_base'],
                          pen=pg.mkPen(color='gray', width=1, style=Qt.DashLine),
                          name='K_i базовый')
            
            plots['l5_adaptation_dynamics'] = plot1
        
        # 2. Корреляция K_i с дальностью
        if all(col in data.columns for col in ['range', 'K_i_adapted']):
            plot2 = self.create_plot_widget('L5: Корреляция K_i с дальностью')
            
            # Scatter plot
            scatter = pg.ScatterPlotItem(size=8, brush=pg.mkBrush(0, 0, 255, 150))
            scatter.setData(data['range'], data['K_i_adapted'])
            plot2.addItem(scatter)
            
            plot2.setLabel('left', 'K_i адаптированный')
            plot2.setLabel('bottom', 'Дальность, м')
            
            # Линия регрессии
            if len(data) > 1:
                z = np.polyfit(data['range'], data['K_i_adapted'], 1)
                p = np.poly1d(z)
                x_fit = np.linspace(data['range'].min(), data['range'].max(), 100)
                y_fit = p(x_fit)
                plot2.plot(x_fit, y_fit, pen=pg.mkPen(color='r', width=2),
                          name=f'Тренд (ρ={np.corrcoef(data["range"], data["K_i_adapted"])[0,1]:.2f})')
            
            plots['l5_ki_vs_range'] = plot2
        
        # 3. Эффективность адаптации
        if 'timestamp' in data.columns and 'adaptation_factor' in data.columns:
            plot3 = self.create_plot_widget('L5: Эффективность адаптации')
            
            plot3.plot(data['timestamp'], data['adaptation_factor'],
                      pen=pg.mkPen(color='orange', width=2),
                      name='Фактор адаптации')
            
            # Порог эффективности
            plot3.plot([data['timestamp'].min(), data['timestamp'].max()],
                      [1.0, 1.0],
                      pen=pg.mkPen(color='r', width=1, style=Qt.DashLine),
                      name='Порог эффективности (1.0)')
            
            plots['l5_adaptation_efficiency'] = plot3
        
        return plots
    
    def plot_level6_integral(self, data: pd.DataFrame, result: AnalysisResult) -> Dict[str, PlotWidget]:
        """
        Графики уровня 6: Интегральная оценка.
        
        Согласно Part 9C:
        1. Scatter plot промахов
        2. CEP visualization
        3. Radar chart L1-L6
        4. Временной ряд ошибки LOS
        
        Args:
            data: DataFrame с данными уровня 6
            result: Результаты анализа уровня 6
            
        Returns:
            Dict[str, PlotWidget]: Словарь с виджетами графиков
        """
        plots = {}
        
        # 1. Scatter plot промахов
        if all(col in data.columns for col in ['miss_x', 'miss_y']):
            plot1 = self.create_plot_widget('L6: Scatter plot промахов')
            
            # Scatter plot
            scatter = pg.ScatterPlotItem(size=10, brush=pg.mkBrush(255, 0, 0, 150))
            scatter.setData(data['miss_x'], data['miss_y'])
            plot1.addItem(scatter)
            
            plot1.setLabel('left', 'Отклонение Y, м')
            plot1.setLabel('bottom', 'Отклонение X, м')
            
            # Цель (0, 0)
            plot1.plot([0], [0], symbol='o', symbolSize=15, symbolBrush='g',
                      name='Цель (0, 0)')
            
            # Окружность CEP (если есть значение CEP)
            cep_value = result.metrics.get('CEP', 3.0)
            import pyqtgraph as pg
            cep_circle = pg.QtGui.QGraphicsEllipseItem(-cep_value, -cep_value,
                                                      2*cep_value, 2*cep_value)
            cep_circle.setPen(pg.mkPen(color='b', width=2, style=Qt.DashLine))
            plot1.addItem(cep_circle)
            
            plots['l6_miss_scatter'] = plot1
        
        # 2. Временной ряд ошибки LOS
        if 'timestamp' in data.columns and 'los_error' in data.columns:
            plot2 = self.create_plot_widget('L6: Ошибка LOS во времени')
            
            plot2.plot(data['timestamp'], data['los_error'],
                      pen=pg.mkPen(color='b', width=2),
                      name='Ошибка LOS')
            
            # Порог 2°
            plot2.plot([data['timestamp'].min(), data['timestamp'].max()],
                      [2.0, 2.0],
                      pen=pg.mkPen(color='r', width=1, style=Qt.DashLine),
                      name='Порог (2°)')
            plot2.plot([data['timestamp'].min(), data['timestamp'].max()],
                      [-2.0, -2.0],
                      pen=pg.mkPen(color='r', width=1, style=Qt.DashLine))
            
            # Момент удара (если есть)
            if 'impact_time' in data.columns and not data['impact_time'].isna().all():
                impact_time = data['impact_time'].dropna().iloc[0] if not data['impact_time'].dropna().empty else None
                if impact_time:
                    plot2.plot([impact_time, impact_time],
                              [data['los_error'].min(), data['los_error'].max()],
                              pen=pg.mkPen(color='orange', width=2, style=Qt.DashLine),
                              name='Момент удара')
            
            plots['l6_los_error'] = plot2
        
        # 3. Radar chart L1-L6 (упрощённая версия)
        # Для radar chart нужен отдельный виджет, создадим упрощённую версию
        plot3 = self.create_plot_widget('L6: Radar chart уровней L1-L6')
        
        # Получаем Score для каждого уровня из результатов
        level_scores = {}
        for level_name, level_result in result.levels.items():
            if hasattr(level_result, 'score'):
                level_scores[level_name] = level_result.score
        
        if level_scores:
            # Создаём упрощённый radar chart
            angles = np.linspace(0, 2*np.pi, len(level_scores), endpoint=False)
            values = list(level_scores.values())
            
            # Замыкаем полигон
            angles = np.concatenate((angles, [angles[0]]))
            values = np.concatenate((values, [values[0]]))
            
            # Преобразуем в декартовы координаты
            x = values * np.cos(angles)
            y = values * np.sin(angles)
            
            plot3.plot(x, y, pen=pg.mkPen(color='b', width=2), fillLevel=0,
                      brush=(0, 0, 255, 50), name='Профиль системы')
            
            # Оси (лучи)
            for i, (level_name, score) in enumerate(level_scores.items()):
                angle = angles[i]
                x_end = 1.1 * np.cos(angle)
                y_end = 1.1 * np.sin(angle)
                plot3.plot([0, x_end], [0, y_end], pen=pg.mkPen(color='gray', width=1))
                
                # Подписи уровней
                label_x = 1.2 * np.cos(angle)
                label_y = 1.2 * np.sin(angle)
                text = pg.TextItem(f"{level_name}\n{score:.2f}", anchor=(0.5, 0.5))
                text.setPos(label_x, label_y)
                plot3.addItem(text)
            
            # Окружность порога (Score = 0.6)
            threshold_circle = pg.QtGui.QGraphicsEllipseItem(-0.6, -0.6, 1.2, 1.2)
            threshold_circle.setPen(pg.mkPen(color='g', width=1, style=Qt.DashLine))
            plot3.addItem(threshold_circle)
            
            plot3.setAspectLocked(True)
            plot3.hideAxis('left')
            plot3.hideAxis('bottom')
            
            plots['l6_radar_chart'] = plot3
        
        return plots
    
    def create_dashboard(self, all_plots: Dict[str, Dict[str, PlotWidget]]) -> GraphicsLayoutWidget:
        """
        Создание дашборда со всеми графиками.
        
        Args:
            all_plots: Словарь с графиками всех уровней
            
        Returns:
            GraphicsLayoutWidget: Виджет с компоновкой всех графиков
        """
        dashboard = GraphicsLayoutWidget()
        dashboard.setWindowTitle('Дашборд анализа гиростабилизатора')
        
        row = 0
        col = 0
        
        # Добавляем графики в сетку
        for level_name, level_plots in all_plots.items():
            for plot_name, plot_widget in level_plots.items():
                dashboard.addItem(plot_widget, row, col)
                col += 1
                if col >= 2:  # 2 колонки в строке
                    col = 0
                    row += 1
        
        return dashboard
    
    def plot_all_levels(self, data_dict: Dict[str, pd.DataFrame],
                       results_dict: Dict[str, AnalysisResult]) -> Dict[str, Dict[str, PlotWidget]]:
        """
        Генерация всех графиков для всех уровней.
        
        Args:
            data_dict: Словарь с данными для каждого уровня
            results_dict: Словарь с результатами анализа для каждого уровня
            
        Returns:
            Dict[str, Dict[str, PlotWidget]]: Вложенный словарь с графиками всех уровней
        """
        all_plots = {}
        
        # Графики для каждого уровня
        if 'level1' in data_dict and 'level1' in results_dict:
            all_plots['level1'] = self.plot_level1_sau(data_dict['level1'], results_dict['level1'])
        
        if 'level2' in data_dict and 'level2' in results_dict:
            all_plots['level2'] = self.plot_level2_filtering(data_dict['level2'], results_dict['level2'])
        
        if 'level3' in data_dict and 'level3' in results_dict:
            all_plots['level3'] = self.plot_level3_pid(data_dict['level3'], results_dict['level3'])
        
        if 'level4' in data_dict and 'level4' in results_dict:
            all_plots['level4'] = self.plot_level4_forcing(data_dict['level4'], results_dict['level4'])
        
        if 'level5' in data_dict and 'level5' in results_dict:
            all_plots['level5'] = self.plot_level5_adaptation(data_dict['level5'], results_dict['level5'])
        
        if 'level6' in data_dict and 'level6' in results_dict:
            all_plots['level6'] = self.plot_level6_integral(data_dict['level6'], results_dict['level6'])
        
        return all_plots