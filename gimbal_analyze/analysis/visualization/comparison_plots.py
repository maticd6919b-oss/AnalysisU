"""
Модуль графиков для сравнения парадигм анализа (tracking vs attack).
Согласно методике KLIN v1.3, часть 4 плана рефакторинга.
"""
import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Any
import pyqtgraph as pg
from pyqtgraph import PlotWidget, BarGraphItem, ErrorBarItem
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QBrush, QPen

from gimbal_analyze.analysis.base_analyzer import AnalysisResult


class ComparisonPlots:
    """Генерация графиков для сравнения парадигм анализа."""
    
    def __init__(self):
        """Инициализация модуля графиков сравнения."""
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
        plot_widget.showGrid(x=True, y=True, alpha=0.3)
        plot_widget.setMinimumSize(width, height)
        plot_widget.addLegend()
        
        return plot_widget
    
    def plot_paradigm_comparison_bar(self, 
                                    tracking_results: Dict[str, AnalysisResult],
                                    attack_results: Dict[str, AnalysisResult],
                                    metric_names: List[str]) -> PlotWidget:
        """
        Bar chart сравнения метрик между парадигмами.
        
        Args:
            tracking_results: Результаты анализа для парадигмы "tracking"
            attack_results: Результаты анализа для парадигмы "attack"
            metric_names: Список имён метрик для сравнения
            
        Returns:
            PlotWidget: Виджет графика
        """
        plot = self.create_plot_widget('Сравнение метрик: tracking vs attack')
        
        # Извлекаем значения метрик
        tracking_values = []
        attack_values = []
        valid_metrics = []
        
        for metric_name in metric_names:
            # Ищем метрику в результатах
            tracking_val = self._find_metric_value(tracking_results, metric_name)
            attack_val = self._find_metric_value(attack_results, metric_name)
            
            if tracking_val is not None and attack_val is not None:
                tracking_values.append(tracking_val)
                attack_values.append(attack_val)
                valid_metrics.append(metric_name)
        
        if not valid_metrics:
            return plot
        
        # Создаём grouped bar chart
        x = np.arange(len(valid_metrics))
        width = 0.35
        
        # Bar для tracking
        bars_tracking = BarGraphItem(x=x - width/2, height=tracking_values, width=width, 
                                    brush='b', name='Tracking')
        plot.addItem(bars_tracking)
        
        # Bar для attack
        bars_attack = BarGraphItem(x=x + width/2, height=attack_values, width=width,
                                  brush='r', name='Attack')
        plot.addItem(bars_attack)
        
        # Настройка осей
        plot.setLabel('left', 'Значение метрики')
        plot.setLabel('bottom', 'Метрика')
        plot.getAxis('bottom').setTicks([[(i, valid_metrics[i]) for i in range(len(valid_metrics))]])
        
        # Поворачиваем подписи для лучшей читаемости
        plot.getAxis('bottom').tickFont().setPointSize(8)
        
        return plot
    
    def plot_paradigm_radar_comparison(self,
                                      tracking_results: Dict[str, AnalysisResult],
                                      attack_results: Dict[str, AnalysisResult]) -> PlotWidget:
        """
        Radar chart сравнения Score по уровням между парадигмами.
        
        Args:
            tracking_results: Результаты анализа для парадигмы "tracking"
            attack_results: Результаты анализа для парадигмы "attack"
            
        Returns:
            PlotWidget: Виджет графика
        """
        plot = self.create_plot_widget('Radar chart: tracking vs attack')
        
        # Извлекаем Score по уровням
        tracking_scores = self._extract_level_scores(tracking_results)
        attack_scores = self._extract_level_scores(attack_results)
        
        if not tracking_scores and not attack_scores:
            return plot
        
        # Создаём radar chart
        levels = list(set(list(tracking_scores.keys()) + list(attack_scores.keys())))
        n_levels = len(levels)
        
        if n_levels == 0:
            return plot
        
        # Углы для radar chart
        angles = np.linspace(0, 2*np.pi, n_levels, endpoint=False)
        
        # Значения для tracking
        tracking_values = [tracking_scores.get(level, 0) for level in levels]
        tracking_angles = np.concatenate((angles, [angles[0]]))
        tracking_values_closed = np.concatenate((tracking_values, [tracking_values[0]]))
        
        # Значения для attack
        attack_values = [attack_scores.get(level, 0) for level in levels]
        attack_angles = np.concatenate((angles, [angles[0]]))
        attack_values_closed = np.concatenate((attack_values, [attack_values[0]]))
        
        # Преобразуем в декартовы координаты
        tracking_x = tracking_values_closed * np.cos(tracking_angles)
        tracking_y = tracking_values_closed * np.sin(tracking_angles)
        
        attack_x = attack_values_closed * np.cos(attack_angles)
        attack_y = attack_values_closed * np.sin(attack_angles)
        
        # Рисуем полигоны
        plot.plot(tracking_x, tracking_y, pen=pg.mkPen(color='b', width=2), 
                 fillLevel=0, brush=(0, 0, 255, 50), name='Tracking')
        plot.plot(attack_x, attack_y, pen=pg.mkPen(color='r', width=2),
                 fillLevel=0, brush=(255, 0, 0, 50), name='Attack')
        
        # Оси (лучи)
        for i, level in enumerate(levels):
            angle = angles[i]
            x_end = 1.1 * np.cos(angle)
            y_end = 1.1 * np.sin(angle)
            plot.plot([0, x_end], [0, y_end], pen=pg.mkPen(color='gray', width=1))
            
            # Подписи уровней
            label_x = 1.2 * np.cos(angle)
            label_y = 1.2 * np.sin(angle)
            text = pg.TextItem(level, anchor=(0.5, 0.5))
            text.setPos(label_x, label_y)
            plot.addItem(text)
        
        # Окружность порога (Score = 0.6)
        threshold_circle = pg.QtGui.QGraphicsEllipseItem(-0.6, -0.6, 1.2, 1.2)
        threshold_circle.setPen(pg.mkPen(color='gray', width=1, style=Qt.DashLine))
        plot.addItem(threshold_circle)
        
        return plot
    
    def plot_pass_fail_comparison(self, 
                                 tracking_results: Dict[str, AnalysisResult],
                                 attack_results: Dict[str, AnalysisResult]) -> PlotWidget:
        """
        График сравнения количества PASS/FAIL между парадигмами.
        
        Args:
            tracking_results: Результаты для парадигмы "tracking"
            attack_results: Результаты для парадигмы "attack"
            
        Returns:
            PlotWidget: Виджет графика
        """
        plot = self.create_plot_widget('Сравнение PASS/FAIL по уровням')
        
        # Считаем PASS/FAIL для каждого уровня
        levels = ['L1', 'L2', 'L3', 'L4', 'L5', 'L6']
        
        tracking_pass_counts = []
        tracking_fail_counts = []
        attack_pass_counts = []
        attack_fail_counts = []
        
        for level in levels:
            # Для tracking
            track_pass, track_fail = self._count_pass_fail(tracking_results, level)
            tracking_pass_counts.append(track_pass)
            tracking_fail_counts.append(track_fail)
            
            # Для attack
            attack_pass, attack_fail = self._count_pass_fail(attack_results, level)
            attack_pass_counts.append(attack_pass)
            attack_fail_counts.append(attack_fail)
        
        # Создаём stacked bar chart
        x = np.arange(len(levels))
        width = 0.35
        
        # Tracking bars (stacked)
        track_bottom = np.zeros(len(levels))
        track_pass_bars = BarGraphItem(x=x - width/2, height=tracking_pass_counts, width=width,
                                      brush='g', name='Tracking PASS')
        plot.addItem(track_pass_bars)
        
        track_bottom += tracking_pass_counts
        track_fail_bars = BarGraphItem(x=x - width/2, height=tracking_fail_counts, width=width,
                                      bottom=track_bottom, brush='r', name='Tracking FAIL')
        plot.addItem(track_fail_bars)
        
        # Attack bars (stacked)
        attack_bottom = np.zeros(len(levels))
        attack_pass_bars = BarGraphItem(x=x + width/2, height=attack_pass_counts, width=width,
                                       brush='lightgreen', name='Attack PASS')
        plot.addItem(attack_pass_bars)
        
        attack_bottom += attack_pass_counts
        attack_fail_bars = BarGraphItem(x=x + width/2, height=attack_fail_counts, width=width,
                                       bottom=attack_bottom, brush='orange', name='Attack FAIL')
        plot.addItem(attack_fail_bars)
        
        # Настройка осей
        plot.setLabel('left', 'Количество метрик')
        plot.setLabel('bottom', 'Уровень анализа')
        plot.getAxis('bottom').setTicks([[(i, level) for i, level in enumerate(levels)]])
        
        # Добавляем общее количество над столбцами
        for i, level in enumerate(levels):
            track_total = tracking_pass_counts[i] + tracking_fail_counts[i]
            attack_total = attack_pass_counts[i] + attack_fail_counts[i]
            
            # Tracking total
            text_track = pg.TextItem(text=str(track_total), anchor=(0.5, 1))
            text_track.setPos(i - width/2, track_total)
            plot.addItem(text_track)
            
            # Attack total
            text_attack = pg.TextItem(text=str(attack_total), anchor=(0.5, 1))
            text_attack.setPos(i + width/2, attack_total)
            plot.addItem(text_attack)
        
        return plot
    
    def _find_metric_value(self, results: Dict[str, AnalysisResult], metric_name: str) -> Optional[float]:
        """Поиск значения метрики в результатах анализа."""
        for result in results.values():
            for level in result.levels:
                for metric in level.metrics:
                    if metric.name == metric_name:
                        return metric.value
        return None
    
    def _extract_level_scores(self, results: Dict[str, AnalysisResult]) -> Dict[str, float]:
        """Извлечение Score по уровням из результатов анализа."""
        scores = {}
        for result in results.values():
            for level in result.levels:
                scores[f'L{level.level}'] = level.overall_score
        return scores
    
    def _count_pass_fail(self, results: Dict[str, AnalysisResult], level: str) -> Tuple[int, int]:
        """Подсчёт PASS/FAIL метрик для указанного уровня."""
        pass_count = 0
        fail_count = 0
        
        for result in results.values():
            for lvl in result.levels:
                if f'L{lvl.level}' == level:
                    for metric in lvl.metrics:
                        if metric.passed:
                            pass_count += 1
                        else:
                            fail_count += 1
        
        return pass_count, fail_count
