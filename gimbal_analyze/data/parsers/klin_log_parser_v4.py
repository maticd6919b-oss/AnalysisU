"""
Парсер V4 для бинарных логов САУ "Клин" на основе parser_klin2.py.
"""
import pandas as pd
import numpy as np
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import logging
import json
import struct
import xml.etree.ElementTree as ET
import warnings
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Отключение предупреждений pandas
warnings.filterwarnings("ignore", message="Mean of empty slice", category=RuntimeWarning)
warnings.filterwarnings("ignore", category=pd.errors.PerformanceWarning, message="DataFrame is highly fragmented")


@dataclass
class FieldSpec:
    """Описание одного поля из XML-схемы сообщения."""
    name: str
    type: str
    length: int | None = None


@dataclass
class MessageSpec:
    """Описание одного сообщения из XML-схемы логов."""
    msg_id: int
    name: str
    fields: list[FieldSpec]


@dataclass
class ParserOptions:
    """
    Параметры построения wide DataFrame и очистки данных.
    """
    fill_strategy: str = "interp"           # 'interp', 'ffill', 'none'
    zero_as_missing: bool = True            # Заменять нули на NaN в ключевых полях
    zero_as_missing_columns: list[str] | None = None  # Список полей для замены нулей
    resample_dt_s: float = 0.02             # Шаг временной сетки (сек)
    align_method: str = "nearest"           # Метод merge_asof
    align_tolerance_ms: int | None = 50     # Допуск выравнивания (мс)
    keep_raw_columns: bool = True           # Сохранять raw колонки
    add_gap_flags: bool = True              # Добавлять флаги пропусков
    apply_scaling: bool = True              # Применять масштабирование
    spike_threshold: float = 3.5            # Порог MAD для выбросов
    spike_columns: list[str] | None = None  # Колонки для очистки выбросов


class KlinLogParserV4:
    """
    Улучшенный парсер бинарных логов САУ "Клин" на основе parser_klin2.py.
    """
    TYPE_SIZES = {
        "uint8": 1,
        "int8": 1,
        "uint16": 2,
        "int16": 2,
        "uint32": 4,
        "int32": 4,
        "uint64": 8,
        "int64": 8,
        "float": 4,
        "double": 8,
        "bool": 1,
    }
    PACKET_START = 0x3E

    def __init__(
        self,
        log_path: str | Path,
        xml_path: str | Path,
        *,
        scaling_factors_path: str | Path | None = None,
        field_scaling_mapping_path: str | Path | None = None,
        options: ParserOptions | None = None,
        logger: logging.Logger | None = None,
    ):
        self.log_path = Path(log_path)
        self.xml_path = Path(xml_path)
        self.scaling_factors_path = Path(scaling_factors_path) if scaling_factors_path else None
        self.field_scaling_mapping_path = Path(field_scaling_mapping_path) if field_scaling_mapping_path else None
        self.options = options or ParserOptions()
        self.logger = logger or logging.getLogger(self.__class__.__name__)

        self.schema = self._load_schema()
        self.scaling_factors = self._load_json_dict(self.scaling_factors_path, default={})
        self.field_scaling_mapping = self._load_json_dict(self.field_scaling_mapping_path, default={})

    def _load_json_dict(self, path: Path | None, default: dict[str, Any]) -> dict[str, Any]:
        """Загрузить JSON-словарь или вернуть default."""
        if path is None or not path.exists():
            return default
        try:
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else default
        except Exception as e:
            self.logger.warning("Failed to load %s: %s", path, e)
            return default

    def _load_schema(self) -> dict[int, MessageSpec]:
        """Загрузить XML-схему сообщений."""
        root = ET.parse(self.xml_path).getroot()
        schema: dict[int, MessageSpec] = {}
        for msg in root.findall(".//message"):
            msg_id_s = msg.get("id")
            if msg_id_s is None:
                continue
            fields: list[FieldSpec] = []
            for f in msg.findall(".//field"):
                name = f.get("name")
                ftype = f.get("type")
                if not name or not ftype:
                    continue
                length = f.get("length")
                fields.append(FieldSpec(name=name, type=ftype, length=int(length) if length else None))
            msg_id = int(msg_id_s)
            schema[msg_id] = MessageSpec(msg_id=msg_id, name=msg.get("name", f"MSG_{msg_id}"), fields=fields)
        return schema

    def _decode_primitive(self, payload: bytes, pos: int, ftype: str) -> tuple[Any, int]:
        """Декодировать примитивное значение из payload."""
        if ftype == "bool":
            return bool(payload[pos]), pos + 1
        if ftype == "uint8":
            return payload[pos], pos + 1
        if ftype == "int8":
            return struct.unpack_from("<b", payload, pos)[0], pos + 1
        if ftype == "uint16":
            return struct.unpack_from("<H", payload, pos)[0], pos + 2
        if ftype == "int16":
            return struct.unpack_from("<h", payload, pos)[0], pos + 2
        if ftype == "uint32":
            return struct.unpack_from("<I", payload, pos)[0], pos + 4
        if ftype == "int32":
            return struct.unpack_from("<i", payload, pos)[0], pos + 4
        if ftype == "uint64":
            return struct.unpack_from("<Q", payload, pos)[0], pos + 8
        if ftype == "int64":
            return struct.unpack_from("<q", payload, pos)[0], pos + 8
        if ftype == "float":
            return struct.unpack_from("<f", payload, pos)[0], pos + 4
        if ftype == "double":
            return struct.unpack_from("<d", payload, pos)[0], pos + 8
        raise ValueError(f"Unsupported type: {ftype}")

    def _scale_value(self, field_name: str, value: Any) -> Any:
        """Применить коэффициент масштабирования к значению."""
        if not self.options.apply_scaling:
            return value
        if value is None or value is pd.NA:
            return value
        factor_name = self.field_scaling_mapping.get(field_name)
        factor = float(self.scaling_factors.get(factor_name, 1.0)) if factor_name else 1.0
        try:
            return float(value) * factor
        except Exception:
            return value

    def parse_messages(self) -> pd.DataFrame:
        """
        Прочитать бинарный лог и вернуть таблицу сообщений.
        Возвращает DataFrame с колонками timestamp_ns, msg_id, msg_name, raw и scaled поля.
        """
        data = self.log_path.read_bytes()
        n = len(data)
        pos = 0
        rows: list[dict[str, Any]] = []

        while pos + 12 <= n:
            if data[pos] != self.PACKET_START:
                pos += 1
                continue

            msg_id = data[pos + 1]
            payload_size = int.from_bytes(data[pos + 2 : pos + 4], "little")
            timestamp_ns = int.from_bytes(data[pos + 4 : pos + 12], "little")

            start = pos + 12
            end = start + payload_size
            if end > n:
                break

            payload = data[start:end]
            pos = end

            spec = self.schema.get(msg_id)
            if spec is None:
                continue

            row: dict[str, Any] = {"timestamp_ns": int(timestamp_ns), "msg_id": int(msg_id), "msg_name": spec.name}
            p = 0
            for field in spec.fields:
                try:
                    if field.type == "bytes":
                        length = field.length
                        if length is None:
                            row[field.name] = payload[p:]
                            p = len(payload)
                        else:
                            row[field.name] = payload[p : p + length]
                            p += length
                        continue

                    size = self.TYPE_SIZES.get(field.type)
                    if size is None or p + size > len(payload):
                        row[field.name] = pd.NA
                        row[f"{field.name}_scaled"] = pd.NA
                        continue

                    value, p = self._decode_primitive(payload, p, field.type)
                    row[field.name] = value
                    row[f"{field.name}_scaled"] = self._scale_value(field.name, value)
                except Exception as e:
                    self.logger.warning("Decode failed msg_id=%s field=%s: %s", msg_id, field.name, e)
                    row[field.name] = pd.NA
                    row[f"{field.name}_scaled"] = pd.NA

            rows.append(row)

        df = pd.DataFrame(rows)
        if df.empty:
            return df

        df = df.sort_values("timestamp_ns").reset_index(drop=True)
        # Преобразуем timestamp_ns в секунды относительно начала лога
        df["timestamp"] = (df["timestamp_ns"] - df["timestamp_ns"].iloc[0]) / 1e9
        return df

    def _detect_numeric_columns(self, df: pd.DataFrame) -> list[str]:
        """Определить числовые колонки DataFrame."""
        cols: list[str] = []
        for c in df.columns:
            if c in {"timestamp_ns", "timestamp", "msg_id", "msg_name"}:
                continue
            if pd.api.types.is_numeric_dtype(df[c]):
                cols.append(c)
        return cols

    def _apply_zero_as_missing(self, df: pd.DataFrame) -> pd.DataFrame:
        """Заменить нули на NA в выбранных числовых колонках.

        Важно:
        - latch-like и discrete-exact поля не должны терять нули;
        - PWM-каналы тоже должны сохранять нулевое значение как валидное, иначе
          `yaw_pwm`/`pwm_yaw` превращаются в пустой ряд и downstream-метрики
          получают `NaN`.
        """
        out = df.copy()
        cols = self.options.zero_as_missing_columns or self._detect_numeric_columns(out)
        skip_bases = set(self.LATCH_LIKE_FIELDS) | set(self.DISCRETE_EXACT)
        for c in cols:
            if c in out.columns and pd.api.types.is_numeric_dtype(out[c]):
                lowered = c.lower()
                base = lowered
                for suffix in ("_raw_clean", "_scaled_clean", "_clean", "_scaled", "_raw"):
                    if base.endswith(suffix):
                        base = base[: -len(suffix)]
                        break
                if base in skip_bases or "pwm" in base:
                    continue
                if self.options.zero_as_missing:
                    out.loc[out[c] == 0, c] = pd.NA
        return out

    @staticmethod
    def _mad_based_outlier_mask(s: pd.Series, threshold: float = 3.5) -> pd.Series:
        """Маска выбросов по MAD."""
        x = pd.to_numeric(s, errors="coerce")
        med = x.median()
        mad = (x - med).abs().median()
        if pd.isna(mad) or mad == 0:
            return pd.Series(False, index=s.index)
        z = 0.6745 * (x - med).abs() / mad
        return z > threshold

    def _clean_series(self, s: pd.Series) -> pd.Series:
        """
        Очистить ряд от выбросов и заполнить пропуски.
        Защита от пустых рядов.
        """
        x = pd.to_numeric(s, errors="coerce").copy()
        x.loc[self._mad_based_outlier_mask(x, self.options.spike_threshold)] = pd.NA

        if x.dropna().empty:
            return x

        if self.options.fill_strategy == "ffill":
            return x.ffill().bfill()
        if self.options.fill_strategy == "interp":
            return x.interpolate(limit_direction="both")
        if self.options.fill_strategy == "none":
            return x

        raise ValueError("fill_strategy must be 'none', 'ffill' or 'interp'")

    # --- Signal classification (from parser_klin2.py) ---
    DISCRETE_EXACT = {
        "CUR_PROFILE",
        "CALIB_MODE",
        "ERROR_CODE",
        "RT_DATA_FLAGS",
        "SYSTEM_ERROR",
        "SYSTEM_SUB_ERROR",
        "SERIAL_ERR_CNT",
        "I2C_ERROR_COUNT",
        "CUR_IMU",
    }

    LATCH_LIKE_FIELDS = {
        "attack_state",
        "tracking_detected",
        "target_detected",
        "tracking_status",
        "tracker_state",
    }

    QUANTIZED_HINTS = ("pwm", "motor_power", "rc_", "_flags")

    CONTINUOUS_HINTS = (
        "angle", "offset", "speed", "distance", "alt",
        "airspeed", "imu", "gyro", "acc", "output", "target",
    )

    @classmethod
    def classify_signal(cls, column_name: str) -> str:
        """
        Классифицировать сигнал по типу обработки.

        Returns:
            continuous | discrete | latch | quantized | unknown
        """
        lowered = column_name.lower()
        if column_name == "tracker_state":
            return "discrete"
        if column_name in cls.LATCH_LIKE_FIELDS:
            return "latch"
        if lowered.endswith("_raw_clean"):
            base = lowered[:-10]
            if base in cls.LATCH_LIKE_FIELDS:
                return "latch"
        if column_name in cls.DISCRETE_EXACT:
            return "discrete"
        if any(h in lowered for h in cls.QUANTIZED_HINTS):
            return "quantized"
        if any(h in lowered for h in cls.CONTINUOUS_HINTS):
            return "continuous"
        if lowered.endswith("_scaled") or lowered.endswith("_raw"):
            base = lowered[:-6] if lowered.endswith("_scaled") else lowered[:-4]
            if base in cls.LATCH_LIKE_FIELDS:
                return "latch"
            if any(h in base for h in cls.CONTINUOUS_HINTS):
                return "continuous"
            if any(h in base for h in cls.QUANTIZED_HINTS):
                return "quantized"
        return "unknown"

    def _normalize_latch_series(self, s: pd.Series) -> pd.Series:
        """
        Нормализовать latch-like булевый сигнал.

        Семантика:
        - любое значение > 0 переводит состояние в 1;
        - значение 0 переводит состояние в 0;
        - NaN удерживает предыдущее состояние.
        - если ряд уже содержит постоянные единицы между событиями, он остаётся latch-рядом.
        """
        x = pd.to_numeric(s, errors="coerce").copy()
        if x.dropna().empty:
            return x

        state = 0.0
        normalized = []
        for value in x.tolist():
            if pd.isna(value):
                normalized.append(state)
                continue
            state = 1.0 if float(value) > 0 else 0.0
            normalized.append(state)

        return pd.Series(normalized, index=s.index, name=s.name)

    def _clean_by_signal_kind(self, s: pd.Series, kind: str) -> pd.Series:
        """
        Очистить ряд с учётом природы сигнала.

        continuous:  MAD + fill_strategy (interp/ffill).
        latch:       latch-like нормализация состояния.
        discrete/quantized: только ffill/bfill, без интерполяции.
        unknown:    только удаление выбросов, без сглаживания.
        """
        x = pd.to_numeric(s, errors="coerce").copy()
        x.loc[self._mad_based_outlier_mask(x, self.options.spike_threshold)] = pd.NA

        if x.dropna().empty:
            return x

        if kind == "continuous":
            if self.options.fill_strategy == "ffill":
                return x.ffill().bfill()
            if self.options.fill_strategy == "interp":
                return x.interpolate(limit_direction="both")
            if self.options.fill_strategy == "none":
                return x
            raise ValueError("fill_strategy must be 'none', 'ffill' or 'interp'")

        if kind == "latch":
            return self._normalize_latch_series(x)

        if kind in {"discrete", "quantized"}:
            return x.ffill().bfill()

        return x

    def build_wide_dataframe(self, msg_ids: list[int] | None = None) -> pd.DataFrame:
        """
        Построить wide DataFrame с синхронизацией по времени.
        """
        df = self.parse_messages()
        if df.empty:
            return df

        if msg_ids is not None:
            df = df[df["msg_id"].isin(msg_ids)].copy()
            if df.empty:
                return df

        # Замена нулей на NaN
        df = self._apply_zero_as_missing(df)

        # Создание временной сетки
        if self.options.resample_dt_s and self.options.resample_dt_s > 0:
            t0 = int(df["timestamp_ns"].iloc[0])
            t1 = int(df["timestamp_ns"].iloc[-1])
            step_ns = int(self.options.resample_dt_s * 1e9)
            wide = pd.DataFrame({"timestamp_ns": range(t0, t1 + step_ns, step_ns)})
        else:
            wide = df[["timestamp_ns"]].drop_duplicates("timestamp_ns").sort_values("timestamp_ns").reset_index(drop=True)

        used_msgs = msg_ids if msg_ids is not None else list(self.schema.keys())
        tol = None if self.options.align_tolerance_ms is None else int(self.options.align_tolerance_ms * 1_000_000)

        # merge_asof требует отсортированные ключи; сортируем один раз до цикла,
        # чтобы не выполнять повторную сортировку на каждой итерации.
        wide = wide.sort_values("timestamp_ns").reset_index(drop=True)

        for msg_id in used_msgs:
            spec = self.schema.get(msg_id)
            if spec is None:
                continue

            msg_df = df[df["msg_id"] == msg_id].copy()
            if msg_df.empty:
                continue

            raw_cols = ["timestamp_ns"]
            scaled_cols = ["timestamp_ns"]

            for field in spec.fields:
                if field.type == "bytes":
                    continue
                if field.name in msg_df.columns and pd.api.types.is_numeric_dtype(msg_df[field.name]):
                    raw_cols.append(field.name)
                scaled_col = f"{field.name}_scaled"
                if scaled_col in msg_df.columns and pd.api.types.is_numeric_dtype(msg_df[scaled_col]):
                    scaled_cols.append(scaled_col)

            raw_cols = list(dict.fromkeys(raw_cols))
            scaled_cols = list(dict.fromkeys(scaled_cols))

            if self.options.keep_raw_columns and len(raw_cols) > 1:
                part_raw = msg_df[raw_cols].sort_values("timestamp_ns").rename(
                    columns={c: f"{c}_raw" for c in raw_cols if c != "timestamp_ns"}
                )
                wide = pd.merge_asof(
                    wide,
                    part_raw,
                    on="timestamp_ns",
                    direction=self.options.align_method,
                    tolerance=tol,
                )

            if len(scaled_cols) > 1:
                part_scaled = msg_df[scaled_cols].sort_values("timestamp_ns")
                wide = pd.merge_asof(
                    wide,
                    part_scaled,
                    on="timestamp_ns",
                    direction=self.options.align_method,
                    tolerance=tol,
                )

        wide["timestamp"] = (wide["timestamp_ns"] - wide["timestamp_ns"].iloc[0]) / 1e9

        numeric_cols = self._detect_numeric_columns(wide)
        additions: dict[str, pd.Series] = {}

        if self.options.add_gap_flags:
            for c in numeric_cols:
                additions[f"{c}__is_na"] = wide[c].isna()

        clean_cols = self.options.spike_columns or [
            c for c in numeric_cols
            if c.endswith("_raw") or c.endswith("_scaled") or c.endswith("_raw_clean")
        ]
        for c in clean_cols:
            if c in wide.columns and pd.api.types.is_numeric_dtype(wide[c]):
                kind = self.classify_signal(c)
                additions[f"{c}_clean"] = self._clean_by_signal_kind(wide[c], kind)

        # Канонический latch-like сигнал для атаки должен присутствовать в wide-таблице,
        # чтобы downstream-слой и адаптеры могли работать с ним напрямую.
        for latch_field in self.LATCH_LIKE_FIELDS:
            canonical_sources = [
                f"{latch_field}_scaled_clean",
                f"{latch_field}_scaled",
                f"{latch_field}_raw_clean",
                f"{latch_field}_raw",
                latch_field,
            ]
            for source_col in canonical_sources:
                if source_col in wide.columns:
                    additions[latch_field] = self._normalize_latch_series(wide[source_col])
                    break

        # tracking_status и tracker_state должны быть симметричными alias-колонками,
        # чтобы downstream-слои могли опираться на единый контракт сопровождения.
        if 'tracking_status' not in additions:
            tracking_sources = [
                'tracking_status',
                'tracking_status_scaled_clean',
                'tracking_status_scaled',
                'tracking_status_raw_clean',
                'tracking_status_raw',
                'tracker_state',
            ]
            for source_col in tracking_sources:
                if source_col in wide.columns:
                    additions['tracking_status'] = self._normalize_latch_series(wide[source_col])
                    break

        if 'tracker_state' not in additions:
            tracker_sources = [
                'tracker_state',
                'tracker_state_scaled_clean',
                'tracker_state_scaled',
                'tracker_state_raw_clean',
                'tracker_state_raw',
                'tracking_status',
            ]
            for source_col in tracker_sources:
                if source_col in wide.columns:
                    additions['tracker_state'] = self._normalize_latch_series(wide[source_col])
                    break

        if additions:
            wide = pd.concat([wide, pd.DataFrame(additions, index=wide.index)], axis=1)

        return wide