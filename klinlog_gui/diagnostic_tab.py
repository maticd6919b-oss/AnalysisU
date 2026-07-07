"""
Вкладка диагностики данных и покрытия полей.
"""
import logging
from typing import Optional, Dict, Any

import pandas as pd
from PyQt5.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QGroupBox,
    QProgressBar,
    QTextEdit,
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont

from .analysis_tab_helpers import update_coverage_visualization

try:
    from gimbal_analyze.analysis.availability_detector import DataAvailabilityDetector
    REDUCED_ANALYZE_AVAILABLE = True
except ImportError:
    DataAvailabilityDetector = None
    REDUCED_ANALYZE_AVAILABLE = False

try:
    from gimbal_analyze.data.synchronization.field_mapper_v3 import FieldMapperV3 as FieldMapper
except ImportError:
    FieldMapper = None

logger = logging.getLogger(__name__)


class DiagnosticTab(QWidget):
    """Вкладка диагностики."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_df: Optional[pd.DataFrame] = None
        self.level_indicators: Dict[str, Dict[str, Any]] = {}
        self.availability_info_label: Optional[QLabel] = None
        self.summary_label: Optional[QLabel] = None
        self.btn_check_availability: Optional[QPushButton] = None
        self.coverage_widget: Optional[QWidget] = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        title = QLabel("Диагностика")
        title.setFont(QFont("Arial", 14, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        info_group = QGroupBox("Состояние данных")
        info_layout = QVBoxLayout()

        self.availability_info_label = QLabel("Данные не загружены")
        self.availability_info_label.setWordWrap(True)
        info_layout.addWidget(self.availability_info_label)

        self.summary_label = QLabel("Покрытие: нет данных")
        self.summary_label.setWordWrap(True)
        info_layout.addWidget(self.summary_label)

        info_group.setLayout(info_layout)
        layout.addWidget(info_group)

        coverage_group = QGroupBox("Покрытие уровней")
        coverage_layout = QVBoxLayout()

        self.coverage_widget = QWidget()
        levels_layout = QVBoxLayout()
        levels_layout.setContentsMargins(5, 5, 5, 5)

        self.level_indicators = {}
        for level in ['L1', 'L2', 'L3', 'L4', 'L5', 'L6']:
            row_widget = QWidget()
            row_layout = QHBoxLayout()
            row_layout.setContentsMargins(0, 2, 0, 2)

            level_label = QLabel(f"{level}:")
            level_label.setFixedWidth(30)
            row_layout.addWidget(level_label)

            progress_bar = QProgressBar()
            progress_bar.setRange(0, 100)
            progress_bar.setValue(0)
            progress_bar.setTextVisible(True)
            progress_bar.setFormat("%p%")
            progress_bar.setStyleSheet("""
                QProgressBar {
                    border: 1px solid #ccc;
                    border-radius: 3px;
                    text-align: center;
                }
                QProgressBar::chunk {
                    background-color: #4CAF50;
                    border-radius: 3px;
                }
            """)
            row_layout.addWidget(progress_bar)

            status_label = QLabel("Нет данных")
            status_label.setFixedWidth(120)
            row_layout.addWidget(status_label)

            row_widget.setLayout(row_layout)
            levels_layout.addWidget(row_widget)

            self.level_indicators[level] = {
                'progress_bar': progress_bar,
                'status_label': status_label,
            }

        self.coverage_widget.setLayout(levels_layout)
        coverage_layout.addWidget(self.coverage_widget)

        self.btn_check_availability = QPushButton("Проверить доступность данных")
        self.btn_check_availability.clicked.connect(self.check_data_availability)
        coverage_layout.addWidget(self.btn_check_availability)

        coverage_group.setLayout(coverage_layout)
        layout.addWidget(coverage_group)

        self.details_edit = QTextEdit()
        self.details_edit.setReadOnly(True)
        self.details_edit.setFont(QFont("Monospace", 9))
        self.details_edit.setPlaceholderText("Подробности проверки появятся здесь")
        layout.addWidget(self.details_edit)

        self.setLayout(layout)

    def set_log_data(self, df: pd.DataFrame):
        """Установить данные и автоматически обновить диагностику."""
        self.current_df = df.copy() if hasattr(df, 'copy') else df
        if self.current_df is None:
            self.availability_info_label.setText("Данные не загружены")
            self.summary_label.setText("Покрытие: нет данных")
            self.details_edit.setPlainText("Нет данных для диагностики.")
            return

        self.availability_info_label.setText(
            f"Данные загружены: {len(self.current_df)} строк, {len(self.current_df.columns)} колонок"
        )
        self.check_data_availability()

    def _map_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Нормализует поля перед диагностикой, если mapper доступен."""
        if FieldMapper is None:
            return df

        try:
            mapper = FieldMapper()
            if hasattr(mapper, 'map_fields'):
                return mapper.map_fields(df)
            if hasattr(mapper, 'apply'):
                return mapper.apply(df)
        except Exception as exc:
            logger.debug("FieldMapperV3 недоступен или не сработал: %s", exc)
        return df

    def check_data_availability(self):
        """Проверить доступность данных для анализа."""
        if self.current_df is None:
            self.availability_info_label.setText("Данные не загружены")
            self.summary_label.setText("Покрытие: нет данных")
            self.details_edit.setPlainText("Сначала загрузите лог.")
            return

        df = self._map_dataframe(self.current_df)

        if not REDUCED_ANALYZE_AVAILABLE or DataAvailabilityDetector is None:
            self.availability_info_label.setText("ReducedAnalyze недоступен")
            self.summary_label.setText("Проверка покрытия недоступна")
            self.details_edit.setPlainText(
                "Модуль DataAvailabilityDetector не найден.\n"
                "Проверьте установку/доступность анализа доступности данных."
            )
            return

        try:
            detector = DataAvailabilityDetector()
            availability = detector.detect(df)
            summary = detector.get_summary(df)

            update_coverage_visualization(self.level_indicators, availability)

            available_levels = [level for level, info in availability.items() if info.get('can_analyze')]
            available_count = summary.get('available_levels', len(available_levels))
            total_levels = summary.get('total_levels', len(self.level_indicators))
            field_coverage = summary.get('field_coverage_percent', 0.0)

            missing_percentages = []
            for level, info in availability.items():
                quality = info.get('quality', 1.0)
                missing_percentages.append((1.0 - quality) * 100)
            avg_missing_percent = sum(missing_percentages) / len(missing_percentages) if missing_percentages else 0.0

            if avg_missing_percent >= 70:
                missing_status = "Критически высокая доля пропущенных значений"
                missing_color = "#F44336"
            elif avg_missing_percent >= 50:
                missing_status = "Высокая доля пропущенных значений"
                missing_color = "#FF9800"
            elif avg_missing_percent >= 30:
                missing_status = "Средняя доля пропущенных значений"
                missing_color = "#FFC107"
            elif avg_missing_percent >= 10:
                missing_status = "Низкая доля пропущенных значений"
                missing_color = "#8BC34A"
            else:
                missing_status = "Минимальная доля пропущенных значений"
                missing_color = "#4CAF50"

            missing_info = f"{missing_status}: {avg_missing_percent:.1f}%"
            if available_levels:
                self.availability_info_label.setText(
                    f"Доступные уровни анализа: {', '.join(available_levels)} "
                    f"({available_count}/{total_levels}, покрытие: {field_coverage:.1f}%)"
                )
            else:
                self.availability_info_label.setText(
                    f"Доступные уровни анализа: нет ({available_count}/{total_levels}, покрытие: {field_coverage:.1f}%)"
                )

            if avg_missing_percent >= 50:
                self.availability_info_label.setStyleSheet(f"color: {missing_color}; font-weight: bold;")
            else:
                self.availability_info_label.setStyleSheet("")

            self.summary_label.setText(
                f"Покрытие: {field_coverage:.1f}%, доступно уровней: {available_count}/{total_levels}, "
                f"недостающие данные: {avg_missing_percent:.1f}%"
            )

            details_lines = [
                f"Проверка доступности завершена: {missing_info}",
                f"Доступные уровни: {', '.join(available_levels) if available_levels else 'нет'}",
                "",
                "Детали по уровням:",
            ]
            for level, info in availability.items():
                coverage = info.get('coverage', 0.0) * 100
                quality = info.get('quality', 1.0) * 100
                can_analyze = info.get('can_analyze', False)
                details_lines.append(
                    f"{level}: coverage={coverage:.1f}%, quality={quality:.1f}%, can_analyze={can_analyze}"
                )
            self.details_edit.setPlainText("\n".join(details_lines))
            logger.info("Проверка доступности данных завершена. %s", missing_info)

        except Exception as exc:
            logger.exception("Ошибка проверки доступности данных")
            self.availability_info_label.setText("Доступные уровни анализа: ошибка проверки")
            self.summary_label.setText("Покрытие: ошибка")
            self.details_edit.setPlainText(f"Ошибка проверки доступности данных: {exc}")
