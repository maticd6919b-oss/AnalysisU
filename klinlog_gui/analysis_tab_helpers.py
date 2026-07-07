"""
Вспомогательные методы для вкладки анализа.
"""
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml
from PyQt5.QtWidgets import QTableWidgetItem, QPushButton, QMessageBox
from PyQt5.QtGui import QColor
from PyQt5.QtCore import Qt

from gimbal_analyze.data.adapters.base_adapter import DataAdapterFactory
from gimbal_analyze.data.adapters.klin_log_adapter_v3.klin_log_adapter_v3_r import KlinLogAdapterV3R
from gimbal_analyze.data.synchronization.data_integrator import DataIntegrator
from klinlog_gui.file_loader_worker import FileLoaderWorker

logger = logging.getLogger(__name__)


def add_file_to_list(loaded_files, file_path):
    """Добавить файл в список загруженных, если его ещё нет."""
    # Проверка на дубликат
    for f in loaded_files:
        if f['path'] == file_path:
            return False, loaded_files
    
    # Определение типа адаптера
    try:
        adapter = DataAdapterFactory.create_adapter(file_path)
        # Используем KlinLogAdapterV3R для логов Klin
        if adapter.__class__.__name__ == 'KlinLogAdapter':
            adapter = KlinLogAdapterV3R()
            logger.info("Используется KlinLogAdapterV3R вместо устаревшего KlinLogAdapter")
            
        file_type = adapter.__class__.__name__.replace('Adapter', '')
        # Для файлов .tlog отображаем как Telemetry, а не Ardupilot
        if file_path.lower().endswith('.tlog'):
            file_type = 'Telemetry'
    except Exception:
        adapter = None
        file_type = 'Unknown'
    
    loaded_files.append({
        'path': file_path,
        'type': file_type,
        'adapter': adapter
    })
    
    return True, loaded_files


def remove_file_from_list(loaded_files, file_path):
    """Удалить файл из списка загруженных."""
    return [f for f in loaded_files if f['path'] != file_path]


def update_files_table(files_table, loaded_files, remove_callback):
    """Обновить таблицу загруженных файлов."""
    count = len(loaded_files)
    
    if count == 0:
        files_table.setVisible(False)
        return files_table
    
    files_table.setVisible(True)
    files_table.setRowCount(count)
    
    for i, file_info in enumerate(loaded_files):
        # Имя файла
        file_name = file_info['path'].split('/')[-1]
        files_table.setItem(i, 0, QTableWidgetItem(file_name))
        
        # Тип файла
        files_table.setItem(i, 1, QTableWidgetItem(file_info['type']))
        
        # Количество строк (если есть данные)
        if 'rows' in file_info and file_info['rows'] is not None:
            row_count = str(file_info['rows'])
        else:
            row_count = "Загрузка..."
        files_table.setItem(i, 2, QTableWidgetItem(row_count))
        
        # Временной диапазон
        if 'time_range' in file_info and file_info['time_range'] is not None:
            time_range = file_info['time_range']
        else:
            time_range = "Загрузка..."
        files_table.setItem(i, 3, QTableWidgetItem(time_range))
        
        # Кнопка удаления
        delete_button = QPushButton("Удалить")
        delete_button.clicked.connect(lambda _, path=file_info['path']: remove_callback(path))
        files_table.setCellWidget(i, 4, delete_button)
        
        # Запускаем загрузку в потоке только если есть адаптер и нет флага skip_loading
        skip_loading = file_info.get('skip_loading', False)
        if (file_info['adapter'] is not None and
            'loader' not in file_info and
            not skip_loading):
            loader = FileLoaderWorker(file_info['path'], file_info['adapter'])
            loader.finished.connect(lambda path, df, row=i: _on_file_loaded(files_table, row, df))
            loader.start()
            file_info['loader'] = loader

def _on_file_loaded(files_table, row, df):
    """Обновить ячейки таблицы после загрузки данных."""
    if df is not None:
        row_count = str(len(df))
        files_table.setItem(row, 2, QTableWidgetItem(row_count))
        
        if 'timestamp' in df.columns:
            min_time = df['timestamp'].min()
            max_time = df['timestamp'].max()
            duration = max_time - min_time
            time_range = f"{min_time:.1f} - {max_time:.1f} ({duration:.1f} с)"
            files_table.setItem(row, 3, QTableWidgetItem(time_range))
        else:
            files_table.setItem(row, 3, QTableWidgetItem("Нет данных о времени"))
    else:
        files_table.setItem(row, 2, QTableWidgetItem("Ошибка"))
        files_table.setItem(row, 3, QTableWidgetItem("Ошибка"))
    
    # Автоматическое изменение высоты таблицы
    count = files_table.rowCount()
    files_table.setMaximumHeight(min(200, count * 30 + 40))


def update_coverage_visualization(level_indicators, availability):
    """Обновить визуализацию покрытия данных с информацией о недостающих данных."""
    if not level_indicators:
        return
    
    for level, info in availability.items():
        if level in level_indicators:
            coverage = info['coverage'] * 100
            quality = info.get('quality', 1.0) * 100  # качество данных в процентах
            missing_percent = 100 - quality  # процент недостающих данных
            can_analyze = info['can_analyze']
            
            # Обновляем прогресс-бар
            progress_bar = level_indicators[level]['progress_bar']
            progress_bar.setValue(int(coverage))
            
            # Обновляем стиль в зависимости от покрытия
            if coverage >= 80:
                color = "#4CAF50"  # Зелёный
                coverage_status = "Отлично"
            elif coverage >= 50:
                color = "#FFC107"  # Жёлтый
                coverage_status = "Средне"
            elif coverage >= 20:
                color = "#FF9800"  # Оранжевый
                coverage_status = "Слабо"
            else:
                color = "#F44336"  # Красный
                coverage_status = "Очень слабо"
            
            # Определяем статус качества данных
            if missing_percent >= 70:
                quality_status = "Критически низкое"
                quality_color = "#F44336"
            elif missing_percent >= 50:
                quality_status = "Низкое"
                quality_color = "#FF9800"
            elif missing_percent >= 30:
                quality_status = "Среднее"
                quality_color = "#FFC107"
            elif missing_percent >= 10:
                quality_status = "Хорошее"
                quality_color = "#8BC34A"
            else:
                quality_status = "Отличное"
                quality_color = "#4CAF50"
            
            # Если уровень можно анализировать, добавляем отметку
            if can_analyze:
                status_prefix = "✅ "
            else:
                status_prefix = "❌ "
            
            progress_bar.setStyleSheet(f"""
                QProgressBar {{
                    border: 1px solid #ccc;
                    border-radius: 3px;
                    text-align: center;
                }}
                QProgressBar::chunk {{
                    background-color: {color};
                    border-radius: 3px;
                }}
            """)
            
            # Формируем текст статуса с информацией о недостающих данных
            if missing_percent > 30:
                status_text = f"{coverage:.0f}% полей, {missing_percent:.1f}% пропущено ({quality_status})"
            else:
                status_text = f"{coverage:.0f}% полей, {missing_percent:.1f}% пропущено"
            
            # Обновляем статус
            level_indicators[level]['status_label'].setText(f"{status_prefix}{status_text}")


def populate_metrics_table(metrics_table, analysis_result, level_filter=None, on_fail_metric_action=None):
    """Заполнить таблицу метрик результатами анализа с единицами измерения.
    
    Также сохраняет расширенные данные в metrics_table._extended_rows для технического CSV-экспорта.
    """
    if not analysis_result:
        return
    
    has_action_column = on_fail_metric_action is not None
    headers = ["Уровень", "Метрика", "Значение (ед.)", "Порог (ед.)", "Результат"]
    if has_action_column:
        headers.append("Действие")
    if metrics_table.columnCount() != len(headers):
        metrics_table.setColumnCount(len(headers))
    metrics_table.setHorizontalHeaderLabels(headers)
    
    metrics_table.setRowCount(0)
    
    row_index = 0
    # analysis_result — это объект AnalysisResult
    for level_result in analysis_result.levels:
        if not level_result or not level_result.metrics:
            continue
        if level_filter is not None and getattr(level_result, 'level', None) != level_filter:
            continue
        
        analysis_status = getattr(level_result, 'metadata', {}).get('analysis_status')
        if not analysis_status:
            analysis_status = 'partial' if getattr(level_result, 'metadata', {}).get('partial_analysis') else 'full'
        status_label = {
            'full': 'FULL',
            'partial': 'PARTIAL',
            'error': 'ERROR'
        }.get(analysis_status, 'FULL')
        
        for metric in level_result.metrics:
            metrics_table.insertRow(row_index)

            # Уровень
            level_item = QTableWidgetItem(f"L{level_result.level}")
            level_item.setTextAlignment(Qt.AlignCenter)
            metrics_table.setItem(row_index, 0, level_item)

            provenance = getattr(metric, 'provenance_type', 'derived')
            source_fields = list(getattr(metric, 'source_fields', []) or [])
            display_name = getattr(metric, 'name', '—')
            metric_id = getattr(metric, 'metric_id', getattr(metric, 'name', '—'))
            metric_description = getattr(metric, 'description', '') or display_name
            source_text = ", ".join(source_fields) if source_fields else _resolve_metric_source_text(metric_id)
            is_score = getattr(metric, 'score_metric', True)

            # Метрика: [S]/[D] префикс + description\nmetric_id
            prefix = "" if is_score else "[D] "
            metric_item = QTableWidgetItem(f"{prefix}{display_name}\n{metric_id}")
            metric_item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            metric_item.setToolTip(
                f"{'[SCORE]' if is_score else '[DIAGNOSTIC]'} {display_name}\n"
                f"metric_id: {metric_id}\n"
                f"Provenance: {provenance}\n"
                f"Источники: {source_text}\n"
                f"{'Участвует в overall_score' if is_score else 'Не влияет на overall_score (только диагностика)'}"
            )
            metrics_table.setItem(row_index, 1, metric_item)
            
            # Значение с единицей измерения
            value = metric.value
            unit = metric.unit if metric.unit else ""
            if isinstance(value, float):
                # Форматируем в зависимости от величины
                if abs(value) < 0.001:
                    value_str = f"{value:.2e}"
                elif abs(value) < 0.01:
                    value_str = f"{value:.6f}"
                elif abs(value) < 1:
                    value_str = f"{value:.4f}"
                elif abs(value) < 100:
                    value_str = f"{value:.2f}"
                else:
                    value_str = f"{value:.1f}"
                value_item = QTableWidgetItem(f"{value_str} {unit}".strip())
            else:
                value_item = QTableWidgetItem(f"{value} {unit}".strip())
            value_item.setToolTip(f"Значение: {value}\nProvenance: {provenance}\nИсточники: {source_text}")
            metrics_table.setItem(row_index, 2, value_item)
            
            # Порог с единицей измерения
            threshold = metric.threshold
            if isinstance(threshold, float):
                # Форматируем в зависимости от величины
                if abs(threshold) < 0.001:
                    threshold_str = f"{threshold:.2e}"
                elif abs(threshold) < 0.01:
                    threshold_str = f"{threshold:.6f}"
                elif abs(threshold) < 1:
                    threshold_str = f"{threshold:.4f}"
                elif abs(threshold) < 100:
                    threshold_str = f"{threshold:.2f}"
                else:
                    threshold_str = f"{threshold:.1f}"
                threshold_item = QTableWidgetItem(f"{threshold_str} {unit}".strip())
            else:
                threshold_item = QTableWidgetItem(f"{threshold} {unit}".strip())
            threshold_item.setToolTip(f"Порог: {threshold}\nProvenance: {provenance}\nИсточники: {source_text}")
            metrics_table.setItem(row_index, 3, threshold_item)
            
            # Результат
            result_text = '✅ PASS' if metric.passed else '❌ FAIL'
            result_item = QTableWidgetItem(result_text)
            result_item.setToolTip(
                f"{result_text}\n"
                f"Provenance: {provenance}\n"
                f"Источники: {source_text}"
            )
            
            # Цвет в зависимости от результата и типа метрики
            if metric.passed:
                result_item.setBackground(QColor('#4CAF50'))
                result_item.setForeground(QColor('white'))
            else:
                if not is_score:
                    result_item.setBackground(QColor('#9E9E9E'))  # Серый для diagnostic FAIL
                    result_item.setForeground(QColor('white'))
                else:
                    result_item.setBackground(QColor('#F44336'))  # Красный для score FAIL
                    result_item.setForeground(QColor('white'))

            metrics_table.setItem(row_index, 4, result_item)
            
            if has_action_column:
                action_button = QPushButton("📊")
                action_button.setToolTip("Показать исходные данные и контекст на графике")
                action_button.clicked.connect(
                    lambda _checked=False, m=metric, lr=level_result: on_fail_metric_action(m, lr)
                )
                metrics_table.setCellWidget(row_index, 5, action_button)
            
            row_index += 1
    
    # Храним расширенные данные для технического CSV-экспорта
    extended_rows = []
    for level_result in analysis_result.levels:
        if not level_result or not level_result.metrics:
            continue
        if level_filter is not None and getattr(level_result, 'level', None) != level_filter:
            continue
        for metric in level_result.metrics:
            extended_rows.append({
                'level': f"L{level_result.level}",
                'name': getattr(metric, 'name', ''),
                'value': getattr(metric, 'value', None),
                'threshold': getattr(metric, 'threshold', None),
                'passed': getattr(metric, 'passed', False),
                'unit': getattr(metric, 'unit', ''),
                'description': getattr(metric, 'description', ''),
                'metric_id': getattr(metric, 'metric_id', ''),
                'provenance_type': getattr(metric, 'provenance_type', 'derived'),
                'source_fields': ', '.join(getattr(metric, 'source_fields', []) or []),
                'score_metric': getattr(metric, 'score_metric', True),
            })
    metrics_table._extended_rows = extended_rows

    metrics_table.resizeColumnsToContents()
    metrics_table.resizeRowsToContents()


@lru_cache(maxsize=1)
def _load_metric_config() -> Dict[str, Any]:
    """Загрузить YAML-конфиг метрик один раз."""
    config_path = Path(__file__).resolve().parents[1] / 'gimbal_analyze' / 'config' / 'data' / 'metric_config_klinlog.yaml'
    if not config_path.exists():
        return {}
    try:
        with config_path.open('r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except Exception as exc:
        logger.warning("Не удалось загрузить metric_config_klinlog.yaml: %s", exc)
        return {}


def _resolve_metric_source_text(metric_id: str) -> str:
    """Найти source_fields для метрики с fallback на required_fields."""
    config = _load_metric_config()
    metrics = config.get('metrics', {}) if isinstance(config, dict) else {}
    metric_config = metrics.get(metric_id, {}) if isinstance(metrics, dict) else {}
    source_fields = list(metric_config.get('source_fields', []) or [])
    if not source_fields:
        source_fields = list(metric_config.get('required_fields', []) or [])
    return ", ".join(source_fields) if source_fields else "—"


def load_multiple_logs(loaded_files, file_paths, progress_bar, progress_label):
    """Загрузка и синхронизация нескольких логов."""
    try:
        # Загрузка адаптеров и данных
        adapters = []
        for i, path in enumerate(file_paths):
            progress_bar.setValue(int((i / len(file_paths)) * 50))
            # Используем адаптер из загруженных файлов, если есть
            adapter = None
            for f in loaded_files:
                if f['path'] == path:
                    adapter = f['adapter']
                    break
            if adapter is None:
                adapter = DataAdapterFactory.create_adapter(path)
                # Используем KlinLogAdapterV3R для логов Klin
                if adapter.__class__.__name__ == 'KlinLogAdapter':
                    adapter = KlinLogAdapterV3R()
                    logger.info("Используется KlinLogAdapterV3R вместо устаревшего KlinLogAdapter")
            df = adapter.load(path)
            adapters.append((adapter, df))
        
        # Синхронизация
        progress_label.setText("Интеграция данных...")
        integrator = DataIntegrator()
        unified_df = integrator.integrate([df for _, df in adapters])
        
        return unified_df, True
        
    except Exception as e:
        return None, str(e)