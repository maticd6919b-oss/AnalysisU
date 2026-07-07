"""
UI логика для вкладки анализа.
"""
import logging
from PyQt5.QtWidgets import QMessageBox
from PyQt5.QtCore import Qt

from .analysis_tab_helpers import (
    update_files_table, update_coverage_visualization
)

try:
    from gimbal_analyze.analysis.availability_detector import DataAvailabilityDetector
    from gimbal_analyze.data.synchronization.field_mapper_v3 import FieldMapperV3 as FieldMapper
    REDUCED_ANALYZE_AVAILABLE = True
except ImportError:
    REDUCED_ANALYZE_AVAILABLE = False

logger = logging.getLogger(__name__)


def update_file_status_display(analysis_tab):
    """Обновить отображение статуса загруженных файлов."""
    count = len(analysis_tab.loaded_files)
    analysis_tab.loaded_files_count = count
    
    if count == 0:
        text = "0 файлов"
        tooltip = "Нет загруженных файлов"
        # Обновляем информацию о доступности данных
        if analysis_tab.availability_info_label:
            analysis_tab.availability_info_label.setText("Доступные уровни анализа: не определены (файлы не загружены)")
    else:
        # Собираем статистику
        types = set(f['type'] for f in analysis_tab.loaded_files)
        type_str = ', '.join(sorted(types))
        
        # Формируем детальный tooltip
        tooltip_lines = ["Загруженные файлы:"]
        for f in analysis_tab.loaded_files:
            tooltip_lines.append(f"  • {f['type']}: {f['path']}")
        
        # Добавляем информацию о доступности данных, если есть объединённые данные
        if analysis_tab.unified_data is not None:
            try:
                # Применяем маппинг полей
                field_mapper = FieldMapper()
                df_mapped = field_mapper.map_fields(analysis_tab.unified_data)
                
                # Проверяем доступность данных
                detector = DataAvailabilityDetector()
                availability = detector.detect(df_mapped)
                summary = detector.get_summary(df_mapped)
                
                available_levels = [level for level, info in availability.items() if info['can_analyze']]
                available_count = summary['available_levels']
                total_levels = summary['total_levels']
                field_coverage = summary['field_coverage_percent']
                
                # Вычисляем средний процент недостающих данных
                missing_percentages = []
                for level, info in availability.items():
                    quality = info.get('quality', 1.0)
                    missing_percent = (1.0 - quality) * 100
                    missing_percentages.append(missing_percent)
                
                avg_missing_percent = sum(missing_percentages) / len(missing_percentages) if missing_percentages else 0.0
                
                # Определяем уровень проблемы с недостающими данными
                if avg_missing_percent >= 70:
                    missing_status = "Критически высокая доля пропущенных значений"
                elif avg_missing_percent >= 50:
                    missing_status = "Высокая доля пропущенных значений"
                elif avg_missing_percent >= 30:
                    missing_status = "Средняя доля пропущенных значений"
                elif avg_missing_percent >= 10:
                    missing_status = "Низкая доля пропущенных значений"
                else:
                    missing_status = "Минимальная доля пропущенных значений"
                
                tooltip_lines.append("")
                tooltip_lines.append("Доступность данных:")
                tooltip_lines.append(f"  • Доступно уровней: {available_count}/{total_levels}")
                tooltip_lines.append(f"  • Покрытие полей: {field_coverage:.1f}%")
                tooltip_lines.append(f"  • Недостающие данные: {missing_status} ({avg_missing_percent:.1f}%)")
                
                if available_levels:
                    tooltip_lines.append(f"  • Доступные уровни: {', '.join(available_levels)}")
                else:
                    tooltip_lines.append("  • Доступные уровни: нет")
                
                # Добавляем детальную информацию по каждому уровню
                tooltip_lines.append("")
                tooltip_lines.append("Детали по уровням:")
                for level, info in availability.items():
                    coverage = info.get('coverage', 0.0) * 100
                    quality = info.get('quality', 1.0) * 100
                    missing = 100 - quality
                    can_analyze = info.get('can_analyze', False)
                    status = "✅" if can_analyze else "❌"
                    tooltip_lines.append(f"  • {level}: {status} покрытие {coverage:.1f}%, недостающие {missing:.1f}%")
                
                # Обновляем информацию о доступности данных в label
                if analysis_tab.availability_info_label:
                    if available_levels:
                        analysis_tab.availability_info_label.setText(
                            f"Доступные уровни анализа: {', '.join(available_levels)} ({available_count}/{total_levels}, покрытие: {field_coverage:.1f}%)\n"
                            f"Недостающие данные: {missing_status}: {avg_missing_percent:.1f}%"
                        )
                    else:
                        analysis_tab.availability_info_label.setText(
                            f"Доступные уровни анализа: нет ({available_count}/{total_levels}, покрытие: {field_coverage:.1f}%)\n"
                            f"Недостающие данные: {missing_status}: {avg_missing_percent:.1f}%"
                        )
                    
                    # Устанавливаем цвет текста в зависимости от уровня проблемы
                    if avg_missing_percent >= 50:
                        analysis_tab.availability_info_label.setStyleSheet("color: #F44336; font-weight: bold;")
                    elif avg_missing_percent >= 30:
                        analysis_tab.availability_info_label.setStyleSheet("color: #FF9800; font-weight: bold;")
                    else:
                        analysis_tab.availability_info_label.setStyleSheet("")
                
                # Обновляем визуализацию покрытия данных
                update_coverage_visualization(analysis_tab.level_indicators, availability)
                
            except Exception as e:
                tooltip_lines.append("")
                tooltip_lines.append(f"Ошибка проверки доступности данных: {e}")
                if analysis_tab.availability_info_label:
                    analysis_tab.availability_info_label.setText("Доступные уровни анализа: ошибка проверки")
        
        tooltip = '\n'.join(tooltip_lines)
        
        # Формируем текст для label
        if len(type_str) < 30:
            text = f"{count} файлов ({type_str})"
        else:
            text = f"{count} файлов"
    
    analysis_tab.file_count_label.setText(text)
    analysis_tab.file_count_label.setToolTip(tooltip)
    
    # Таблица файлов в вкладке анализа больше не показывается как отдельный виджет.
    # Данные о загруженных файлах отражаются только в label, tooltip и логах.
    if hasattr(analysis_tab, 'files_table') and analysis_tab.files_table is not None:
        analysis_tab.files_table.setRowCount(0)
        analysis_tab.files_table.setVisible(False)
    
    # Вывод информации в лог
    if count > 0:
        logger.info(f"📁 Загружено файлов: {count}")
        for f in analysis_tab.loaded_files:
            logger.info(f"   • {f['type']}: {f['path']}")

