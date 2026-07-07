"""
Быстрый редактор конфигураций для вкладки «Настройки».

MVP: поддержка просмотра/редактирования YAML/JSON конфигов, сохранения,
резервного копирования и сброса к дефолтным файловым значениям.
"""
from __future__ import annotations

import json
import logging
import shutil
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import yaml
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QComboBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QMessageBox,
    QSplitter,
    QTextEdit,
)

from gimbal_analyze.config.config_manager import get_config_manager
from gimbal_analyze.config.hardware_config import get_hardware_config
from gimbal_analyze.config.metric_config import MetricConfig, get_metric_config
from gimbal_analyze.config.runtime_config import get_runtime_config, RuntimeConfig

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ConfigTarget:
    key: str
    label: str
    path: Path
    config_type: str
    format: str
    default_factory: Optional[str] = None


class ConfigEditorWidget(QWidget):
    """Простой редактор конфигураций для вкладки настроек."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.manager = get_config_manager()
        self.current_target: Optional[ConfigTarget] = None
        self.current_data: Dict[str, Any] = {}
        self.original_data: Dict[str, Any] = {}
        self.display_mode = "all"
        self.targets = self._build_targets()
        self.init_ui()
        self._populate_targets()
        if self.target_combo.count() > 0:
            self.target_combo.setCurrentIndex(0)
            self._load_selected_target()

    def _build_targets(self):
        base_dir = Path(__file__).resolve().parents[1]
        return [
            ConfigTarget(
                key="runtime",
                label="Runtime config",
                path=base_dir / "gimbal_analyze" / "config" / "runtime_config.yaml",
                config_type="runtime_config",
                format="yaml",
                default_factory="runtime",
            ),
            ConfigTarget(
                key="hardware",
                label="Hardware config",
                path=base_dir / "gimbal_analyze" / "config" / "hardware_config.yaml",
                config_type="hardware_config",
                format="yaml",
                default_factory="hardware",
            ),
            ConfigTarget(
                key="metric_klinlog",
                label="Metric config (KlinLog)",
                path=base_dir / "gimbal_analyze" / "config" / "data" / "metric_config_klinlog.yaml",
                config_type="metric_config",
                format="yaml",
                default_factory="metric",
            ),
            ConfigTarget(
                key="field_mapper_klinlog",
                label="Field mapper config (KlinLog)",
                path=base_dir / "gimbal_analyze" / "config" / "data" / "field_mapper_klinlog.yaml",
                config_type="field_mapper_klinlog",
                format="yaml",
                default_factory="field_mapper",
            ),
        ]

    def init_ui(self):
        layout = QVBoxLayout(self)

        title = QLabel("Редактор конфигураций")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 14px; font-weight: bold;")
        layout.addWidget(title)

        top_row = QHBoxLayout()
        top_row.addWidget(QLabel("Конфиг:"))
        self.target_combo = QComboBox()
        self.target_combo.currentIndexChanged.connect(self._on_target_changed)
        top_row.addWidget(self.target_combo, 1)

        self.btn_reload = QPushButton("Обновить")
        self.btn_reload.clicked.connect(self._reload_current)
        top_row.addWidget(self.btn_reload)

        self.btn_save = QPushButton("Сохранить")
        self.btn_save.clicked.connect(self._save_current)
        top_row.addWidget(self.btn_save)

        self.btn_reset = QPushButton("Сброс настроек")
        self.btn_reset.clicked.connect(self._reset_to_defaults)
        top_row.addWidget(self.btn_reset)
        layout.addLayout(top_row)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Режим отображения:"))
        self.display_mode_combo = QComboBox()
        self.display_mode_combo.addItem("Все", "all")
        self.display_mode_combo.addItem("Пороги", "thresholds")
        self.display_mode_combo.addItem("Численные", "numeric")
        self.display_mode_combo.addItem("Описания", "descriptions")
        self.display_mode_combo.currentIndexChanged.connect(self._on_display_mode_changed)
        mode_row.addWidget(self.display_mode_combo)

        self.btn_apply = QPushButton("Применить")
        self.btn_apply.clicked.connect(self._apply_preview_changes)
        mode_row.addWidget(self.btn_apply)

        mode_row.addStretch()
        layout.addLayout(mode_row)

        self.path_label = QLabel("")
        self.path_label.setWordWrap(True)
        layout.addWidget(self.path_label)

        splitter = QSplitter(Qt.Vertical)

        self.editor_table = QTableWidget(0, 2)
        self.editor_table.setHorizontalHeaderLabels(["Ключ", "Значение"])
        self.editor_table.horizontalHeader().setStretchLastSection(True)
        splitter.addWidget(self.editor_table)

        self.preview_text = QTextEdit()
        self.preview_text.setReadOnly(False)
        self.preview_text.setPlaceholderText("Редактируйте YAML/JSON конфигурацию здесь")
        splitter.addWidget(self.preview_text)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter)

    def _populate_targets(self):
        self.target_combo.clear()
        for target in self.targets:
            self.target_combo.addItem(target.label, target.key)

    def _get_target_by_key(self, key: str) -> Optional[ConfigTarget]:
        for target in self.targets:
            if target.key == key:
                return target
        return None

    def _on_target_changed(self, index: int):
        if index < 0:
            return
        self._load_selected_target()

    def _on_display_mode_changed(self, index: int):
        if index < 0:
            return
        self.display_mode = self.display_mode_combo.currentData() or "all"
        self._render_data()

    def _load_selected_target(self):
        key = self.target_combo.currentData()
        target = self._get_target_by_key(key)
        if target is None:
            return
        self.current_target = target
        self.path_label.setText(f"Файл: {target.path}")
        data = self._read_config(target)
        self.original_data = deepcopy(data)
        self.current_data = deepcopy(data)
        self._render_data()

    def _read_config(self, target: ConfigTarget) -> Dict[str, Any]:
        if not target.path.exists():
            return self._default_config(target)
        try:
            with target.path.open("r", encoding="utf-8") as fh:
                if target.format == "json":
                    return json.load(fh) or {}
                return yaml.safe_load(fh) or {}
        except Exception as exc:
            logger.error("Не удалось прочитать конфиг %s: %s", target.path, exc)
            QMessageBox.critical(self, "Ошибка", f"Не удалось прочитать конфиг:\n{exc}")
            return self._default_config(target)

    def _default_config(self, target: ConfigTarget) -> Dict[str, Any]:
        if target.default_factory == "runtime":
            runtime_cfg = get_runtime_config(force_new=True)
            return deepcopy(runtime_cfg.get_config())
        if target.default_factory == "hardware":
            return deepcopy(get_hardware_config(force_new=True).get_config())
        if target.default_factory == "metric":
            metric_cfg = MetricConfig(str(target.path))
            return deepcopy(metric_cfg._config or metric_cfg.get_config())
        if target.default_factory == "field_mapper":
            try:
                data = self.manager.load_config("field_mapper_klinlog", str(target.path), use_cache=False)
                return deepcopy(data or {})
            except Exception as exc:
                logger.warning("Не удалось получить дефолтный field mapper config: %s", exc)
                return {}
        return {}

    def _render_data(self):
        self.editor_table.blockSignals(True)
        self.editor_table.setRowCount(0)
        rows = self._build_display_rows(self.current_data)
        headers = self._table_headers_for_mode()
        self.editor_table.setColumnCount(len(headers))
        self.editor_table.setHorizontalHeaderLabels(headers)
        self.editor_table.setRowCount(len(rows))

        editable_mode = self.display_mode in {"all", "thresholds"}
        for row_idx, row_values in enumerate(rows):
            for col_idx, value in enumerate(row_values):
                item = QTableWidgetItem(self._stringify(value))
                if self.display_mode == "thresholds" and col_idx in {1, 2, 3}:
                    item.setFlags(item.flags() | Qt.ItemIsEditable)
                elif not editable_mode or col_idx == 0:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.editor_table.setItem(row_idx, col_idx, item)
        self.editor_table.blockSignals(False)
        self.preview_text.setPlainText(self._dump_current_data())

    def _table_headers_for_mode(self):
        if self.display_mode == "thresholds":
            return ["Метрика", "Good", "Warning", "Critical", "Ед.", "Описание"]
        if self.display_mode == "numeric":
            return ["Путь", "Числовое значение", "Тип", "Родитель"]
        if self.display_mode == "descriptions":
            return ["Путь", "Описание", "Display name", "Категория"]
        return ["Ключ", "Значение"]

    def _build_display_rows(self, data: Any):
        if self.display_mode == "thresholds":
            return self._threshold_rows(data)
        if self.display_mode == "numeric":
            return self._numeric_rows(data)
        if self.display_mode == "descriptions":
            return self._description_rows(data)
        return self._flatten_items(data)

    def _threshold_rows(self, data: Any):
        metrics = (data or {}).get("metrics", {}) if isinstance(data, dict) else {}
        rows = []
        for metric_name, metric_cfg in metrics.items():
            if not isinstance(metric_cfg, dict):
                continue
            thresholds = metric_cfg.get("thresholds", {}) or {}
            rows.append([
                metric_name,
                thresholds.get("good", ""),
                thresholds.get("warning", ""),
                thresholds.get("critical", ""),
                metric_cfg.get("units", metric_cfg.get("unit", "")),
                metric_cfg.get("description", ""),
            ])
        return rows

    def _numeric_rows(self, data: Any):
        rows = []
        for path, value in self._flatten_items(data):
            if isinstance(value, (int, float, bool)):
                parent = path.rsplit(".", 1)[0] if "." in path else ""
                rows.append([path, value, type(value).__name__, parent])
        return rows

    def _description_rows(self, data: Any):
        metrics = (data or {}).get("metrics", {}) if isinstance(data, dict) else {}
        rows = []
        for metric_name, metric_cfg in metrics.items():
            if not isinstance(metric_cfg, dict):
                continue
            rows.append([
                metric_name,
                metric_cfg.get("description", ""),
                metric_cfg.get("display_name", metric_name),
                metric_cfg.get("category", ""),
            ])
        return rows

    def _flatten_items(self, data: Any, prefix: str = ""):
        items = []
        if isinstance(data, dict):
            for key, value in data.items():
                path = f"{prefix}.{key}" if prefix else str(key)
                if isinstance(value, dict):
                    items.extend(self._flatten_items(value, path))
                elif isinstance(value, list):
                    items.extend(self._flatten_items(value, path))
                else:
                    items.append((path, value))
        elif isinstance(data, list):
            for idx, value in enumerate(data):
                path = f"{prefix}[{idx}]" if prefix else f"[{idx}]"
                if isinstance(value, (dict, list)):
                    items.extend(self._flatten_items(value, path))
                else:
                    items.append((path, value))
        return items

    def _collect_table_values(self) -> Dict[str, Any]:
        """Собрать текущие значения из таблицы для сохранения."""
        result: Dict[str, Any] = deepcopy(self.current_data)

        if self.display_mode == "all":
            for row in range(self.editor_table.rowCount()):
                path_item = self.editor_table.item(row, 0)
                value_item = self.editor_table.item(row, 1)
                if path_item is None or value_item is None:
                    continue
                path = path_item.text().strip()
                if not path:
                    continue
                parsed_value = self._parse_scalar(value_item.text())
                self._set_nested_value(result, path, parsed_value)
            return result

        if self.display_mode == "thresholds":
            metrics = result.get("metrics", {}) if isinstance(result.get("metrics"), dict) else {}
            for row in range(self.editor_table.rowCount()):
                metric_item = self.editor_table.item(row, 0)
                if metric_item is None:
                    continue
                metric_name = metric_item.text().strip()
                if not metric_name or metric_name not in metrics or not isinstance(metrics[metric_name], dict):
                    continue

                metric_cfg = metrics[metric_name]
                thresholds = metric_cfg.get("thresholds", {})
                if not isinstance(thresholds, dict):
                    thresholds = {}
                for col_idx, threshold_name in [(1, "good"), (2, "warning"), (3, "critical")]:
                    item = self.editor_table.item(row, col_idx)
                    if item is None:
                        continue
                    thresholds[threshold_name] = self._parse_scalar(item.text())
                metric_cfg["thresholds"] = thresholds
                metrics[metric_name] = metric_cfg
            result["metrics"] = metrics
            return result

        return result

    def _set_nested_value(self, data: Dict[str, Any], path: str, value: Any) -> None:
        """Записать значение по dot-path в словарь."""
        parts = [part for part in path.split('.') if part]
        if not parts:
            return

        cursor: Any = data
        for part in parts[:-1]:
            if isinstance(cursor, dict):
                cursor = cursor.setdefault(part, {})
            else:
                return
        if isinstance(cursor, dict):
            cursor[parts[-1]] = value

    def _parse_scalar(self, text: str) -> Any:
        """Преобразовать строковое значение таблицы в число/bool/null где возможно."""
        raw = text.strip()
        if raw.lower() in {"true", "false"}:
            return raw.lower() == "true"
        if raw.lower() in {"null", "none", ""}:
            return None
        try:
            if "." in raw or "e" in raw.lower():
                return float(raw)
            return int(raw)
        except ValueError:
            return raw

    def _stringify(self, value: Any) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if value is None:
            return "null"
        return str(value)

    def _dump_current_data(self) -> str:
        if self.current_target and self.current_target.format == "json":
            return json.dumps(self.current_data, indent=2, ensure_ascii=False)
        return yaml.safe_dump(self.current_data, allow_unicode=True, sort_keys=False)

    def _parse_edited_text(self) -> Dict[str, Any]:
        text = self.preview_text.toPlainText().strip()
        if not text:
            return {}
        try:
            if self.current_target and self.current_target.format == "json":
                return json.loads(text) or {}
            return yaml.safe_load(text) or {}
        except Exception as exc:
            raise ValueError(f"Не удалось разобрать содержимое конфига: {exc}")

    def _apply_preview_changes(self):
        if self.current_target is None:
            return

        try:
            data = self._parse_edited_text()
        except ValueError as exc:
            QMessageBox.warning(self, "Ошибка разбора", str(exc))
            return

        valid, message = self._validate_data(data)
        if not valid:
            QMessageBox.warning(self, "Проверка не пройдена", message)
            return

        self.current_data = deepcopy(data)
        self.original_data = deepcopy(data)
        self._render_data()
        self.status_label.setText("Изменения из preview применены")

    def _validate_data(self, data: Dict[str, Any]) -> Tuple[bool, str]:
        if not isinstance(data, dict):
            return False, "Конфигурация должна быть словарём"

        if self.current_target is None:
            return False, "Не выбран конфиг"

        if self.current_target.key == "runtime":
            analysis_mode = data.get("analysis", {}).get("mode") if isinstance(data.get("analysis"), dict) else None
            if analysis_mode not in {"standard", "adaptive", "shadow_compare"}:
                return False, "В runtime config analysis.mode должен быть standard, adaptive или shadow_compare"
            return True, "OK"

        if self.current_target.key == "hardware":
            camera = data.get("hardware", {}).get("camera", {}) if isinstance(data.get("hardware"), dict) else {}
            default = camera.get("default", {}) if isinstance(camera.get("default"), dict) else {}
            hfov = default.get("hfov_deg")
            vfov = default.get("vfov_deg")
            if hfov is None or vfov is None:
                return False, "В hardware config должны быть hfov_deg и vfov_deg"
            try:
                if float(hfov) <= 0 or float(vfov) <= 0:
                    return False, "hfov_deg/vfov_deg должны быть больше 0"
            except (TypeError, ValueError):
                return False, "hfov_deg/vfov_deg должны быть числами"

        if self.current_target.key == "metric_klinlog":
            metrics = data.get("metrics", {})
            if not isinstance(metrics, dict):
                return False, "В metric config должен быть раздел metrics"
            for metric_name, metric_cfg in metrics.items():
                if not isinstance(metric_cfg, dict):
                    continue
                thresholds = metric_cfg.get("thresholds")
                if thresholds is not None and not isinstance(thresholds, dict):
                    return False, f"Пороги метрики {metric_name} должны быть словарём"
                for threshold_name in ("good", "warning", "critical"):
                    value = thresholds.get(threshold_name) if isinstance(thresholds, dict) else None
                    if value in (None, ""):
                        continue
                    try:
                        numeric_value = float(value)
                    except (TypeError, ValueError):
                        return False, f"Порог {threshold_name} метрики {metric_name} должен быть числом"
                    if numeric_value <= 0:
                        return False, f"Порог {threshold_name} метрики {metric_name} должен быть больше 0"

        if self.current_target.key == "field_mapper_klinlog":
            if not any(key in data for key in ("raw_to_standard", "identity_fields", "calculated_fields", "display_metadata", "level_fields")):
                return False, "В field mapper config должен быть хотя бы один из разделов: raw_to_standard, identity_fields, calculated_fields, display_metadata, level_fields"
            return True, "OK"

        return True, "OK"

    def _backup_current_file(self) -> Optional[Path]:
        if self.current_target is None or not self.current_target.path.exists():
            return None
        backup_path = self.current_target.path.with_suffix(self.current_target.path.suffix + ".backup")
        shutil.copy2(self.current_target.path, backup_path)
        return backup_path

    def _save_current(self):
        if self.current_target is None:
            return

        data = self._collect_table_values()
        valid, message = self._validate_data(data)
        if not valid:
            QMessageBox.warning(self, "Проверка не пройдена", message)
            return

        try:
            self._backup_current_file()
            if self.current_target.key == "runtime":
                ok = self.manager.save_config("runtime_config", data, str(self.current_target.path), format="yaml")
            elif self.current_target.key == "hardware":
                ok = self.manager.save_config("hardware_config", data, str(self.current_target.path), format="yaml")
            elif self.current_target.key == "metric_klinlog":
                ok = self.manager.save_config("metric_config", data, str(self.current_target.path), format="yaml")
            elif self.current_target.key == "field_mapper_klinlog":
                ok = self.manager.save_config("field_mapper_klinlog", data, str(self.current_target.path), format="yaml")
            else:
                ok = self.manager.save_config(self.current_target.config_type, data, str(self.current_target.path), format=self.current_target.format)

            if not ok:
                raise RuntimeError("ConfigManager вернул ошибку сохранения")

            self.current_data = deepcopy(data)
            self.original_data = deepcopy(data)
            self._render_data()
            self._reload_runtime_configs()
            QMessageBox.information(self, "Сохранено", "Конфигурация сохранена и применена")
        except Exception as exc:
            logger.error("Ошибка сохранения конфига %s: %s", self.current_target.path, exc)
            QMessageBox.critical(self, "Ошибка сохранения", f"Не удалось сохранить конфигурацию:\n{exc}")

    def _reload_runtime_configs(self):
        try:
            if self.current_target and self.current_target.key == "runtime":
                get_runtime_config(force_new=True)
            if self.current_target and self.current_target.key == "hardware":
                get_hardware_config(force_new=True)
            if self.current_target and self.current_target.key == "metric_klinlog":
                MetricConfig(str(self.current_target.path))
            if self.current_target and self.current_target.key == "field_mapper_klinlog":
                self.manager.clear_cache()
                self.manager.load_config("field_mapper_klinlog", str(self.current_target.path), use_cache=False)
            self.manager.clear_cache()
        except Exception as exc:
            logger.warning("Не удалось обновить runtime config cache: %s", exc)

    def _reset_to_defaults(self):
        if self.current_target is None:
            return

        reply = QMessageBox.question(
            self,
            "Сброс к дефолтным",
            "Вернуть конфигурацию к файловым значениям по умолчанию?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        try:
            default_data = self._default_config(self.current_target)
            if not default_data:
                raise RuntimeError("Не удалось получить дефолтный конфиг")
            self._backup_current_file()
            if self.current_target.path.exists():
                if self.current_target.path.suffix.lower() in {'.yaml', '.yml'}:
                    with self.current_target.path.open('w', encoding='utf-8') as fh:
                        yaml.safe_dump(default_data, fh, allow_unicode=True, sort_keys=False)
                else:
                    with self.current_target.path.open('w', encoding='utf-8') as fh:
                        json.dump(default_data, fh, indent=2, ensure_ascii=False)
            else:
                self.current_target.path.parent.mkdir(parents=True, exist_ok=True)
                if self.current_target.path.suffix.lower() in {'.yaml', '.yml'}:
                    with self.current_target.path.open('w', encoding='utf-8') as fh:
                        yaml.safe_dump(default_data, fh, allow_unicode=True, sort_keys=False)
                else:
                    with self.current_target.path.open('w', encoding='utf-8') as fh:
                        json.dump(default_data, fh, indent=2, ensure_ascii=False)

            self.current_data = deepcopy(default_data)
            self.original_data = deepcopy(default_data)
            self._render_data()
            self._reload_runtime_configs()
            QMessageBox.information(self, "Сброс выполнен", "Конфигурация восстановлена к дефолтным значениям")
        except Exception as exc:
            logger.error("Не удалось сбросить конфиг %s: %s", self.current_target.path, exc)
            QMessageBox.critical(self, "Ошибка", f"Не удалось сбросить конфигурацию:\n{exc}")

    def _reload_current(self):
        if self.current_target is None:
            return
        self._load_selected_target()
