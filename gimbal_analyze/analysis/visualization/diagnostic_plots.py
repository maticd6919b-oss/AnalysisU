"""
Модуль диагностических графиков для визуализации результатов RCA и рекомендаций.
Согласно методике KLIN v1.3, часть 4 плана рефакторинга.
"""
import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Any
import pyqtgraph as pg
from pyqtgraph import PlotWidget, BarGraphItem, TextItem
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QBrush, QPen

from gimbal_analyze.analysis.diagnostics.diagnostic_result import (
    Diagnosis, Recommendation, DiagnosticResult, SeverityLevel
)


class DiagnosticPlots:
    """Генерация диагностических графиков для визуализации RCA и рекомендаций."""
    
    def __init__(self):
        """Инициализация модуля диагностических графиков."""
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
    
    def plot_problem_severity(self, diagnoses: List[Diagnosis]) -> PlotWidget:
        """
        График распределения проблем по уровням критичности.
        
        Args:
            diagnoses: Список диагнозов
            
        Returns:
            PlotWidget: Виджет графика
        """
        plot = self.create_plot_widget('Распределение проблем по критичности')
        
        # Группируем диагнозы по уровню критичности
        severity_counts = {
            SeverityLevel.CRITICAL: 0,
            SeverityLevel.HIGH: 0,
            SeverityLevel.MEDIUM: 0,
            SeverityLevel.LOW: 0
        }
        
        for diagnosis in diagnoses:
            severity_counts[diagnosis.severity] += 1
        
        # Данные для bar chart
        severities = list(severity_counts.keys())
        counts = list(severity_counts.values())
        colors = ['#FF0000', '#FFA500', '#FFFF00', '#00FF00']  # Красный, оранжевый, жёлтый, зелёный
        
        # Создаём bar chart
        x = np.arange(len(severities))
        bars = BarGraphItem(x=x, height=counts, width=0.6, brushes=colors)
        plot.addItem(bars)
        
        # Настройка осей
        plot.setLabel('left', 'Количество проблем')
        plot.setLabel('bottom', 'Уровень критичности')
        plot.getAxis('bottom').setTicks([[(i, str(severity)) for i, severity in enumerate(severities)]])
        
        # Добавляем значения над столбцами
        for i, count in enumerate(counts):
            if count > 0:
                text = TextItem(text=str(count), anchor=(0.5, 1))
                text.setPos(i, count)
                plot.addItem(text)
        
        return plot
    
    def plot_problem_by_level(self, diagnoses: List[Diagnosis]) -> PlotWidget:
        """
        График распределения проблем по уровням анализа (L1-L6).
        
        Args:
            diagnoses: Список диагнозов
            
        Returns:
            PlotWidget: Виджет графика
        """
        plot = self.create_plot_widget('Распределение проблем по уровням анализа')
        
        # Группируем диагнозы по уровню
        level_counts = {f'L{i}': 0 for i in range(1, 7)}
        
        for diagnosis in diagnoses:
            if diagnosis.level:
                level_key = f'L{diagnosis.level}'
                if level_key in level_counts:
                    level_counts[level_key] += 1
        
        # Данные для bar chart
        levels = list(level_counts.keys())
        counts = list(level_counts.values())
        
        # Создаём bar chart
        x = np.arange(len(levels))
        bars = BarGraphItem(x=x, height=counts, width=0.6, brush='b')
        plot.addItem(bars)
        
        # Настройка осей
        plot.setLabel('left', 'Количество проблем')
        plot.setLabel('bottom', 'Уровень анализа')
        plot.getAxis('bottom').setTicks([[(i, level) for i, level in enumerate(levels)]])
        
        # Добавляем значения над столбцами
        for i, count in enumerate(counts):
            if count > 0:
                text = TextItem(text=str(count), anchor=(0.5, 1))
                text.setPos(i, count)
                plot.addItem(text)
        
        return plot
    
    def plot_recommendation_priority(self, recommendations: List[Recommendation]) -> PlotWidget:
        """
        График приоритетов рекомендаций.
        
        Args:
            recommendations: Список рекомендаций
            
        Returns:
            PlotWidget: Виджет графика
        """
        plot = self.create_plot_widget('Приоритеты рекомендаций')
        
        if not recommendations:
            return plot
        
        # Сортируем рекомендации по приоритету
        sorted_recs = sorted(recommendations, key=lambda r: r.priority.value, reverse=True)
        
        # Данные для bar chart
        titles = [rec.title[:30] + '...' if len(rec.title) > 30 else rec.title 
                 for rec in sorted_recs]
        priorities = [rec.priority.value for rec in sorted_recs]
        impacts = [rec.estimated_impact * 100 for rec in sorted_recs]  # в процентах
        
        # Цвета по приоритету
        colors = []
        for rec in sorted_recs:
            if rec.priority == SeverityLevel.CRITICAL:
                colors.append('#FF0000')  # Красный
            elif rec.priority == SeverityLevel.HIGH:
                colors.append('#FFA500')  # Оранжевый
            elif rec.priority == SeverityLevel.MEDIUM:
                colors.append('#FFFF00')  # Жёлтый
            else:
                colors.append('#00FF00')  # Зелёный
        
        # Создаём bar chart для приоритетов
        x = np.arange(len(titles))
        bars = BarGraphItem(x=x, height=priorities, width=0.6, brushes=colors)
        plot.addItem(bars)
        
        # Добавляем scatter plot для ожидаемого эффекта
        scatter = pg.ScatterPlotItem(size=10, brush=pg.mkBrush(0, 0, 255, 150))
        scatter.setData(x, impacts)
        plot.addItem(scatter)
        
        # Настройка осей
        plot.setLabel('left', 'Приоритет (выше = важнее)')
        plot.setLabel('bottom', 'Рекомендация')
        plot.getAxis('bottom').setTicks([[(i, titles[i]) for i in range(len(titles))]])
        
        # Добавляем вторую ось для ожидаемого эффекта
        plot.setLabel('right', 'Ожидаемый эффект, %')
        
        return plot
    
    def plot_correlation_matrix(self, correlation_data: Dict[str, Dict[str, float]]) -> PlotWidget:
        """
        Heatmap матрицы корреляций между метриками.
        
        Args:
            correlation_data: Словарь с матрицей корреляций
            
        Returns:
            PlotWidget: Виджет графика
        """
        plot = self.create_plot_widget('Матрица корреляций между метриками')
        
        if not correlation_data:
            return plot
        
        # Преобразуем в матрицу
        metrics = list(correlation_data.keys())
        n = len(metrics)
        
        if n == 0:
            return plot
        
        # Создаём матрицу
        matrix = np.zeros((n, n))
        for i, metric1 in enumerate(metrics):
            for j, metric2 in enumerate(metrics):
                if metric2 in correlation_data[metric1]:
                    matrix[i, j] = correlation_data[metric1][metric2]
                elif metric1 == metric2:
                    matrix[i, j] = 1.0
        
        # Создаём heatmap
        img = pg.ImageItem(matrix)
        plot.addItem(img)
        
        # Настройка цветовой карты
        img.setLookupTable(pg.colormap.get('viridis').getLookupTable())
        
        # Добавляем color bar
        color_bar = pg.ColorBarItem(values=(0, 1), colorMap=pg.colormap.get('viridis'))
        color_bar.setImageItem(img)
        
        # Настройка осей
        plot.setLabel('left', 'Метрика')
        plot.setLabel('bottom', 'Метрика')
        plot.getAxis('left').setTicks([[(i, metrics[i]) for i in range(n)]])
        plot.getAxis('bottom').setTicks([[(i, metrics[i]) for i in range(n)]])
        
        # Поворачиваем подписи на оси X для лучшей читаемости
        plot.getAxis('bottom').tickFont().setPointSize(8)
        
        return plot
    
    def plot_root_cause_analysis(self, diagnostic_result: DiagnosticResult) -> PlotWidget:
        """
        График анализа первопричин (RCA) с цепочкой проблем.
        
        Args:
            diagnostic_result: Результат диагностики
            
        Returns:
            PlotWidget: Виджет графика
        """
        plot = self.create_plot_widget('Анализ первопричин (RCA)')
        
        if not diagnostic_result.diagnoses:
            return plot
        
        # Создаём граф проблем
        import pyqtgraph as pg
        
        # Упрощённый граф: проблемы -> первопричины
        nodes = []
        edges = []
        
        # Добавляем узлы для диагнозов
        for i, diagnosis in enumerate(diagnostic_result.diagnoses):
            nodes.append({
                'pos': (i * 2, 0),
                'text': f"{diagnosis.type.value}\nL{diagnosis.level}",
                'color': self._get_severity_color(diagnosis.severity)
            })
        
        # Добавляем узлы для первопричин
        all_root_causes = set()
        for diagnosis in diagnostic_result.diagnoses:
            for cause in diagnosis.root_causes:
                all_root_causes.add(cause)
        
        for j, cause in enumerate(all_root_causes):
            nodes.append({
                'pos': (j * 2, -2),
                'text': cause[:20] + '...' if len(cause) > 20 else cause,
                'color': '#808080'  # Серый
            })
        
        # Добавляем рёбра
        for i, diagnosis in enumerate(diagnostic_result.diagnoses):
            for cause in diagnosis.root_causes:
                cause_idx = list(all_root_causes).index(cause) + len(diagnostic_result.diagnoses)
                edges.append((i, cause_idx))
        
        # Рисуем узлы
        for node in nodes:
            ellipse = pg.QtGui.QGraphicsEllipseItem(-0.5, -0.5, 1, 1)
            ellipse.setPos(*node['pos'])
            ellipse.setBrush(pg.mkBrush(node['color']))
            ellipse.setPen(pg.mkPen('k', width=1))
            plot.addItem(ellipse)
            
            # Добавляем текст
            text = TextItem(text=node['text'], anchor=(0.5, 0.5))
            text.setPos(node['pos'][0], node['pos'][1])
            text.setFont(pg.QtGui.QFont('Arial', 8))
            plot.addItem(text)
        
        # Рисуем рёбра
        for edge in edges:
            start_pos = nodes[edge[0]]['pos']
            end_pos = nodes[edge[1]]['pos']
            
            line = pg.PlotCurveItem(x=[start_pos[0], end_pos[0]], 
                                   y=[start_pos[1], end_pos[1]],
                                   pen=pg.mkPen('k', width=1, style=Qt.DashLine))
            plot.addItem(line)
        
        # Настраиваем вид
        plot.setAspectLocked(True)
        plot.hideAxis('left')
        plot.hideAxis('bottom')
        
        return plot
    
    def plot_improvement_potential(self, recommendations: List[Recommendation]) -> PlotWidget:
        """
        График потенциала улучшения по уровням.
        
        Args:
            recommendations: Список рекомендаций
            
        Returns:
            PlotWidget: Виджет графика
        """
        plot = self.create_plot_widget('Потенциал улучшения по уровням')
        
        if not recommendations:
            return plot
        
        # Группируем рекомендации по уровням
        level_improvements = {f'L{i}': 0.0 for i in range(1, 7)}
        
        for rec in recommendations:
            if rec.related_level:
                level_key = f'L{rec.related_level}'
                if level_key in level_improvements:
                    level_improvements[level_key] += rec.estimated_impact
        
        # Данные для bar chart
        levels = list(level_improvements.keys())
        improvements = [level_improvements[level] * 100 for level in levels]  # в процентах
        
        # Создаём bar chart
        x = np.arange(len(levels))
        bars = BarGraphItem(x=x, height=improvements, width=0.6, brush='g')
        plot.addItem(bars)
        
        # Настройка осей
        plot.setLabel('left', 'Потенциал улучшения, %')
        plot.setLabel('bottom', 'Уровень анализа')
        plot.getAxis('bottom').setTicks([[(i, level) for i, level in enumerate(levels)]])
        
        # Добавляем значения над столбцами
        for i, improvement in enumerate(improvements):
            if improvement > 0:
                text = TextItem(text=f'{improvement:.1f}%', anchor=(0.5, 1))
                text.setPos(i, improvement)
                plot.addItem(text)
        
        return plot
    
    def _get_severity_color(self, severity: SeverityLevel) -> str:
        """
        Получение цвета для уровня критичности.
        
        Args:
            severity: Уровень критичности
            
        Returns:
            str: Цвет в формате HEX
        """
        color_map = {
            SeverityLevel.CRITICAL: '#FF0000',  # Красный
            SeverityLevel.HIGH: '#FFA500',      # Оранжевый
            SeverityLevel.MEDIUM: '#FFFF00',    # Жёлтый
            SeverityLevel.LOW: '#00FF00',       # Зелёный
        }
        return color_map.get(severity, '#808080')  # Серый по умолчанию
    
    def create_diagnostic_dashboard(self, diagnostic_result: DiagnosticResult) -> pg.GraphicsLayoutWidget:
        """
        Создание дашборда с диагностическими графиками.
        
        Args:
            diagnostic_result: Результат диагностики
            
        Returns:
            pg.GraphicsLayoutWidget: Виджет дашборда
        """
        dashboard = pg.GraphicsLayoutWidget()
        dashboard.setWindowTitle('Диагностический дашборд')
        
        # Добавляем графики
        if diagnostic_result.diagnoses:
            dashboard.addItem(self.plot_problem_severity(diagnostic_result.diagnoses), 0, 0)
            dashboard.addItem(self.plot_problem_by_level(diagnostic_result.diagnoses), 0, 1)
        
        if diagnostic_result.recommendations:
            dashboard.addItem(self.plot_recommendation_priority(diagnostic_result.recommendations), 1, 0)
            dashboard.addItem(self.plot_improvement_potential(diagnostic_result.recommendations), 1, 1)
        
        # Добавляем RCA граф
        dashboard.addItem(self.plot_root_cause_analysis(diagnostic_result), 2, 0, colspan=2)
        
        return dashboard