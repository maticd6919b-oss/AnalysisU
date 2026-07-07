"""
Парсер бинарного формата SimpleBGC (PRIMARY LOG).
"""

import struct
import numpy as np
import logging
from collections import defaultdict
from typing import Dict, List, Tuple, Optional, Any

from .entry_types import EntryType, COMMAND_SIZES, COMMAND_NAMES
from ..utils.unit_conversion import UNIT_CONVERSION

logger = logging.getLogger(__name__)

# Поля для CMD_REALTIME_DATA_4 (из main.py)
RT_DATA_FIELDS = [
    "ACC_X", "ACC_Y", "ACC_Z",
    "GYRO_X", "GYRO_Y", "GYRO_Z",
    "SERIAL_ERR_CNT",
    "SYSTEM_ERROR",
    "SYSTEM_SUB_ERROR",
    "RC_ROLL", "RC_PITCH", "RC_YAW",
    "RC_CMD",
    "EXT_FC_ROLL", "EXT_FC_PITCH",
    "IMU_ANGLE_ROLL", "IMU_ANGLE_PITCH", "IMU_ANGLE_YAW",
    "FRAME_IMU_ANGLE_ROLL", "FRAME_IMU_ANGLE_PITCH", "FRAME_IMU_ANGLE_YAW",
    "TARGET_ANGLE_ROLL", "TARGET_ANGLE_PITCH", "TARGET_ANGLE_YAW",
    "CYCLE_TIME",
    "I2C_ERROR_COUNT",
    "ERROR_CODE",
    "BAT_LEVEL",
    "RT_DATA_FLAGS",
    "CUR_IMU",
    "CUR_PROFILE",
    "MOTOR_POWER_ROLL", "MOTOR_POWER_PITCH", "MOTOR_POWER_YAW",
    "FRAME_CAM_ANGLE_ROLL", "FRAME_CAM_ANGLE_PITCH", "FRAME_CAM_ANGLE_YAW",
    "BALANCE_ERROR_ROLL", "BALANCE_ERROR_PITCH", "BALANCE_ERROR_YAW",
    "CURRENT",
    "MAG_X", "MAG_Y", "MAG_Z",
    "IMU_TEMPERATURE",
    "FRAME_IMU_TEMPERATURE",
    "IMU_G_ERR",
    "IMU_H_ERR",
    "MOTOR_OUT_ROLL", "MOTOR_OUT_PITCH", "MOTOR_OUT_YAW",
    "CALIB_MODE",
    "CAN_IMU_EXT_SENS_ERR",
    "ACTUAL_ANGLE_ROLL", "ACTUAL_ANGLE_PITCH", "ACTUAL_ANGLE_YAW"
]

# Поля для CMD_REALTIME_DATA_CUSTOM
CUSTOM_RT_DATA_FIELDS = [
    "ENCODER_RAW24_ROLL", "ENCODER_RAW24_PITCH", "ENCODER_RAW24_YAW"
]

# Расширенные поля для новых типов записей
EXTENDED_FIELDS = [
    "PWM_AILERON", "PWM_ELEVATOR", "PWM_RUDDER",
    "GIMBAL_CMD_ROLL", "GIMBAL_CMD_PITCH", "GIMBAL_CMD_YAW",
    "TRACKING_TARGET_X", "TRACKING_TARGET_Y", "TRACKING_DETECTED", "TRACKING_CORRELATION_SCORE",
    "SYNC_MARKER",
    "ARDU_ROLL", "ARDU_PITCH", "ARDU_YAW", "ARDU_ALT",
    "CPU_USAGE_PCT", "GPU_USAGE_PCT", "LATENCY_MS"
]

# Описания ошибок (упрощенная версия из спецификации SimpleBGC32)
ERROR_DESCRIPTIONS = {
    "SYSTEM_ERROR": {
        0: "No error",
        1: "System initialization error",
        2: "I2C bus error",
        3: "I2C device error",
        4: "IMU communication error",
        5: "IMU calibration error",
        6: "Motor driver error",
        7: "Encoder error",
        8: "Low battery",
        9: "Overheat",
        10: "Motor overload",
        11: "Invalid profile",
        12: "Calibration needed",
    },
    "SYSTEM_SUB_ERROR": {
        0: "No error",
        1: "IMU1 not responding",
        2: "IMU2 not responding",
        3: "Motor1 fault",
        4: "Motor2 fault",
        5: "Motor3 fault",
        6: "Encoder1 fault",
        7: "Encoder2 fault",
        8: "Encoder3 fault",
    },
    "CAN_IMU_EXT_SENS_ERR": {
        0: "No error",
        1: "CAN bus error",
        2: "External sensor timeout",
        3: "External sensor data invalid",
    }
}


class SimpleBGCParser:
    """Парсер бинарных логов SimpleBGC."""
    
    def __init__(self):
        self.rt_data = {}
        self.events = []
        self._init_data_structures()
        
    def _init_data_structures(self):
        """Инициализация структур данных."""
        all_fields = RT_DATA_FIELDS + CUSTOM_RT_DATA_FIELDS + EXTENDED_FIELDS
        for field in all_fields:
            self.rt_data[field] = {
                "timestamps": [],
                "values": [],
                "descriptions": [] if field in ["SYSTEM_ERROR", "SYSTEM_SUB_ERROR", "CAN_IMU_EXT_SENS_ERR"] else None
            }
    
    def parse_file(self, file_path: str) -> Tuple[Dict, List, Dict]:
        """
        Парсинг всего файла.
        
        Возвращает:
            rt_data: словарь с данными по каждому полю
            events: список событий
            metadata: метаданные (общее количество пакетов и т.д.)
        """
        self._init_data_structures()
        self.events = []
        
        total_packets = 0
        rt_packets = 0
        event_packets = 0
        
        try:
            with open(file_path, 'rb') as f:
                while True:
                    packet_info = self._parse_next_packet(f)
                    if packet_info is None:
                        break
                    
                    total_packets += 1
                    entry_type, timestamp, payload = packet_info
                    
                    if entry_type in (EntryType.CMD_REALTIME_DATA_4, EntryType.CMD_REALTIME_DATA_CUSTOM):
                        rt_packets += 1
                        self._process_rt_packet(entry_type, timestamp, payload)
                    elif entry_type in (EntryType.CMD_ZOOM, EntryType.CMD_CLICK, EntryType.CMD_TRACK_ON,
                                        EntryType.CMD_TRACK_OFF, EntryType.CMD_PROFILE, EntryType.CMD_HOME,
                                        EntryType.CMD_RESTART):
                        event_packets += 1
                        self._process_event_packet(entry_type, timestamp, payload)
                    else:
                        # Обработка новых типов записей (ENTRY_*)
                        self._process_custom_entry(entry_type, timestamp, payload)
        
        except Exception as e:
            logger.error(f"Ошибка при парсинге файла {file_path}: {e}", exc_info=True)
            raise
        
        # Применяем коэффициенты пересчета единиц измерения
        self._apply_unit_conversions()
        
        # Конвертируем списки в numpy массивы
        self._convert_to_numpy()
        
        # Вычисляем диапазон времени
        time_range = self._compute_time_range()
        
        metadata = {
            "total_packets": total_packets,
            "rt_packets": rt_packets,
            "event_packets": event_packets,
            "time_range": time_range
        }
        
        return self.rt_data, self.events, metadata
    
    def _parse_next_packet(self, file_obj) -> Optional[Tuple[EntryType, float, bytes]]:
        """
        Чтение следующего пакета из файла.
        
        Формат пакета: 
            start_byte (1 байт) = '>' (62)
            timestamp (4 байта, float, little-endian)
            command (1 байт)
            length (1 байт)
            payload (length байт)
        
        Возвращает (entry_type, timestamp, payload) или None если конец файла.
        """
        # Чтение стартового байта
        start_byte = file_obj.read(1)
        if not start_byte:
            return None
        
        if start_byte[0] != 62:  # '>'
            # Пропускаем до следующего валидного стартового байта
            while True:
                byte = file_obj.read(1)
                if not byte:
                    return None
                if byte[0] == 62:
                    file_obj.seek(-1, 1)  # Возвращаемся назад, чтобы следующий вызов прочитал '>'
                    return self._parse_next_packet(file_obj)
        
        # Чтение временной метки
        timestamp_bytes = file_obj.read(4)
        if len(timestamp_bytes) < 4:
            return None
        timestamp = struct.unpack('<f', timestamp_bytes)[0]
        
        # Чтение команды
        cmd_byte = file_obj.read(1)
        if not cmd_byte:
            return None
        cmd = cmd_byte[0]
        
        # Чтение длины
        length_byte = file_obj.read(1)
        if not length_byte:
            return None
        length = length_byte[0]
        
        # Чтение пейлоада
        payload = file_obj.read(length)
        if len(payload) < length:
            return None
        
        try:
            entry_type = EntryType(cmd)
        except ValueError:
            # Неизвестный тип записи, пропускаем
            logger.debug(f"Пропущен неизвестный тип записи: {cmd}")
            return self._parse_next_packet(file_obj)
        
        return entry_type, timestamp, payload
    
    def _process_rt_packet(self, entry_type: EntryType, timestamp: float, payload: bytes):
        """Обработка пакета реального времени (данные гимбала)."""
        if entry_type == EntryType.CMD_REALTIME_DATA_4:
            self._parse_cmd_realtime_data_4(payload, timestamp)
        elif entry_type == EntryType.CMD_REALTIME_DATA_CUSTOM:
            self._parse_cmd_realtime_data_custom(payload, timestamp)
    
    def _process_event_packet(self, entry_type: EntryType, timestamp: float, payload: bytes):
        """Обработка пакета события."""
        event = {
            "timestamp": timestamp,
            "command": entry_type.value,
            "name": COMMAND_NAMES.get(entry_type, f"Команда {entry_type.value}"),
            "data": {}
        }
        
        if entry_type == EntryType.CMD_ZOOM and len(payload) >= 9:
            zoom = payload[0]
            hfov = struct.unpack_from('<f', payload, 1)[0]
            vfov = struct.unpack_from('<f', payload, 5)[0]
            event["data"] = {"zoom": zoom, "hfov": hfov, "vfov": vfov}
            event["label"] = f"ЗУМ: {zoom}, HFOV: {hfov:.2f}, VFOV: {vfov:.2f}"
        
        elif entry_type == EntryType.CMD_CLICK and len(payload) >= 8:
            x = struct.unpack_from('<f', payload, 0)[0]
            y = struct.unpack_from('<f', payload, 4)[0]
            event["data"] = {"x": x, "y": y}
            event["label"] = f"КЛИК: X={x}, Y={y}"
        
        elif entry_type == EntryType.CMD_TRACK_ON:
            event["label"] = "ЗАХВАТ ВКЛЮЧЁН"
        
        elif entry_type == EntryType.CMD_TRACK_OFF:
            event["label"] = "ЗАХВАТ ВЫКЛЮЧЕН"
        
        elif entry_type == EntryType.CMD_PROFILE and len(payload) >= 1:
            profile_id = payload[0]
            event["data"] = {"profile_id": profile_id}
            event["label"] = f"ПРОФИЛЬ: {profile_id}"
        
        elif entry_type == EntryType.CMD_HOME:
            event["label"] = "ДОМ"
        
        elif entry_type == EntryType.CMD_RESTART:
            event["label"] = "RESTART"
        
        self.events.append(event)
    
    def _process_custom_entry(self, entry_type: EntryType, timestamp: float, payload: bytes):
        """Обработка пользовательских типов записей (ENTRY_*)."""
        try:
            if entry_type == EntryType.ENTRY_PWM_SURFACES:
                if len(payload) >= 6:
                    # 3 x int16
                    aileron = struct.unpack_from('<h', payload, 0)[0]
                    elevator = struct.unpack_from('<h', payload, 2)[0]
                    rudder = struct.unpack_from('<h', payload, 4)[0]
                    self.rt_data["PWM_AILERON"]["timestamps"].append(timestamp)
                    self.rt_data["PWM_AILERON"]["values"].append(aileron)
                    self.rt_data["PWM_ELEVATOR"]["timestamps"].append(timestamp)
                    self.rt_data["PWM_ELEVATOR"]["values"].append(elevator)
                    self.rt_data["PWM_RUDDER"]["timestamps"].append(timestamp)
                    self.rt_data["PWM_RUDDER"]["values"].append(rudder)
                else:
                    logger.warning(f"Пакет ENTRY_PWM_SURFACES имеет недостаточный размер: {len(payload)}")
            
            elif entry_type == EntryType.ENTRY_GIMBAL_CMD:
                if len(payload) >= 6:
                    roll = struct.unpack_from('<h', payload, 0)[0]
                    pitch = struct.unpack_from('<h', payload, 2)[0]
                    yaw = struct.unpack_from('<h', payload, 4)[0]
                    self.rt_data["GIMBAL_CMD_ROLL"]["timestamps"].append(timestamp)
                    self.rt_data["GIMBAL_CMD_ROLL"]["values"].append(roll)
                    self.rt_data["GIMBAL_CMD_PITCH"]["timestamps"].append(timestamp)
                    self.rt_data["GIMBAL_CMD_PITCH"]["values"].append(pitch)
                    self.rt_data["GIMBAL_CMD_YAW"]["timestamps"].append(timestamp)
                    self.rt_data["GIMBAL_CMD_YAW"]["values"].append(yaw)
                else:
                    logger.warning(f"Пакет ENTRY_GIMBAL_CMD имеет недостаточный размер: {len(payload)}")
            
            elif entry_type == EntryType.ENTRY_GIMBAL_REALTIME:
                # Аналогично CMD_REALTIME_DATA_4
                self._parse_cmd_realtime_data_4(payload, timestamp)
            
            elif entry_type == EntryType.ENTRY_TRACKING:
                if len(payload) >= 16:
                    target_x = struct.unpack_from('<f', payload, 0)[0]
                    target_y = struct.unpack_from('<f', payload, 4)[0]
                    detected = payload[8]  # uint8
                    score = struct.unpack_from('<f', payload, 12)[0]  # предположительно с 12 байта
                    self.rt_data["TRACKING_TARGET_X"]["timestamps"].append(timestamp)
                    self.rt_data["TRACKING_TARGET_X"]["values"].append(target_x)
                    self.rt_data["TRACKING_TARGET_Y"]["timestamps"].append(timestamp)
                    self.rt_data["TRACKING_TARGET_Y"]["values"].append(target_y)
                    self.rt_data["TRACKING_DETECTED"]["timestamps"].append(timestamp)
                    self.rt_data["TRACKING_DETECTED"]["values"].append(detected)
                    self.rt_data["TRACKING_CORRELATION_SCORE"]["timestamps"].append(timestamp)
                    self.rt_data["TRACKING_CORRELATION_SCORE"]["values"].append(score)
                else:
                    logger.warning(f"Пакет ENTRY_TRACKING имеет недостаточный размер: {len(payload)}")
            
            elif entry_type == EntryType.ENTRY_SYNC_MARKER:
                if len(payload) >= 4:
                    marker = struct.unpack_from('<I', payload, 0)[0]  # uint32
                    self.rt_data["SYNC_MARKER"]["timestamps"].append(timestamp)
                    self.rt_data["SYNC_MARKER"]["values"].append(marker)
                else:
                    logger.warning(f"Пакет ENTRY_SYNC_MARKER имеет недостаточный размер: {len(payload)}")
            
            elif entry_type == EntryType.ENTRY_ARDU_PILOT:
                if len(payload) >= 16:
                    roll = struct.unpack_from('<f', payload, 0)[0]
                    pitch = struct.unpack_from('<f', payload, 4)[0]
                    yaw = struct.unpack_from('<f', payload, 8)[0]
                    alt = struct.unpack_from('<f', payload, 12)[0]
                    self.rt_data["ARDU_ROLL"]["timestamps"].append(timestamp)
                    self.rt_data["ARDU_ROLL"]["values"].append(roll)
                    self.rt_data["ARDU_PITCH"]["timestamps"].append(timestamp)
                    self.rt_data["ARDU_PITCH"]["values"].append(pitch)
                    self.rt_data["ARDU_YAW"]["timestamps"].append(timestamp)
                    self.rt_data["ARDU_YAW"]["values"].append(yaw)
                    self.rt_data["ARDU_ALT"]["timestamps"].append(timestamp)
                    self.rt_data["ARDU_ALT"]["values"].append(alt)
                else:
                    logger.warning(f"Пакет ENTRY_ARDU_PILOT имеет недостаточный размер: {len(payload)}")
            
            elif entry_type == EntryType.ENTRY_SYSTEM_METRICS:
                if len(payload) >= 8:
                    cpu = struct.unpack_from('<H', payload, 0)[0]  # uint16
                    gpu = struct.unpack_from('<H', payload, 2)[0]  # uint16
                    latency = struct.unpack_from('<I', payload, 4)[0]  # uint32
                    self.rt_data["CPU_USAGE_PCT"]["timestamps"].append(timestamp)
                    self.rt_data["CPU_USAGE_PCT"]["values"].append(cpu)
                    self.rt_data["GPU_USAGE_PCT"]["timestamps"].append(timestamp)
                    self.rt_data["GPU_USAGE_PCT"]["values"].append(gpu)
                    self.rt_data["LATENCY_MS"]["timestamps"].append(timestamp)
                    self.rt_data["LATENCY_MS"]["values"].append(latency)
                else:
                    logger.warning(f"Пакет ENTRY_SYSTEM_METRICS имеет недостаточный размер: {len(payload)}")
            
            else:
                logger.debug(f"Необработанный тип записи: {entry_type.name}, timestamp={timestamp}, payload_len={len(payload)}")
        
        except Exception as e:
            logger.error(f"Ошибка при обработке записи {entry_type.name}: {e}", exc_info=True)
    
    def _parse_cmd_realtime_data_4(self, payload: bytes, timestamp: float):
        """Парсинг пакета CMD_REALTIME_DATA_4."""
        # ACC_DATA[3]
        for i, axis in enumerate(["X", "Y", "Z"]):
            val = struct.unpack_from('<h', payload, i * 2)[0]
            self.rt_data[f"ACC_{axis}"]["timestamps"].append(timestamp)
            self.rt_data[f"ACC_{axis}"]["values"].append(val)

        # GYRO_DATA[3]
        offset = 6
        for i, axis in enumerate(["X", "Y", "Z"]):
            val = struct.unpack_from('<h', payload, offset + i * 2)[0]
            self.rt_data[f"GYRO_{axis}"]["timestamps"].append(timestamp)
            self.rt_data[f"GYRO_{axis}"]["values"].append(val)

        offset = 12
        val = struct.unpack_from('<H', payload, offset)[0]
        self.rt_data["SERIAL_ERR_CNT"]["timestamps"].append(timestamp)
        self.rt_data["SERIAL_ERR_CNT"]["values"].append(val)

        offset = 14
        val = struct.unpack_from('<H', payload, offset)[0]
        self.rt_data["SYSTEM_ERROR"]["timestamps"].append(timestamp)
        self.rt_data["SYSTEM_ERROR"]["values"].append(val)
        description = ERROR_DESCRIPTIONS["SYSTEM_ERROR"].get(val, f"Неизвестная ошибка: {val}")
        self.rt_data["SYSTEM_ERROR"]["descriptions"].append(description)

        offset = 16
        val = payload[offset]
        self.rt_data["SYSTEM_SUB_ERROR"]["timestamps"].append(timestamp)
        self.rt_data["SYSTEM_SUB_ERROR"]["values"].append(val)
        description = ERROR_DESCRIPTIONS["SYSTEM_SUB_ERROR"].get(val, f"Неизвестная подошибка: {val}")
        self.rt_data["SYSTEM_SUB_ERROR"]["descriptions"].append(description)

        offset = 18
        # Пропускаем 3 байта RESERVED

        for i, axis in enumerate(["ROLL", "PITCH", "YAW"]):
            val = struct.unpack_from('<h', payload, offset + i * 2)[0]
            self.rt_data[f"RC_{axis}"]["timestamps"].append(timestamp)
            self.rt_data[f"RC_{axis}"]["values"].append(val)

        offset = 24
        val = struct.unpack_from('<h', payload, offset)[0]
        self.rt_data["RC_CMD"]["timestamps"].append(timestamp)
        self.rt_data["RC_CMD"]["values"].append(val)

        offset = 26
        for i, axis in enumerate(["ROLL", "PITCH"]):
            val = struct.unpack_from('<h', payload, offset + i * 2)[0]
            self.rt_data[f"EXT_FC_{axis}"]["timestamps"].append(timestamp)
            self.rt_data[f"EXT_FC_{axis}"]["values"].append(val)

        offset = 30
        for i, axis in enumerate(["ROLL", "PITCH", "YAW"]):
            val = struct.unpack_from('<h', payload, offset + i * 2)[0]
            self.rt_data[f"IMU_ANGLE_{axis}"]["timestamps"].append(timestamp)
            self.rt_data[f"IMU_ANGLE_{axis}"]["values"].append(val)

        offset = 36
        for i, axis in enumerate(["ROLL", "PITCH", "YAW"]):
            val = struct.unpack_from('<h', payload, offset + i * 2)[0]
            self.rt_data[f"FRAME_IMU_ANGLE_{axis}"]["timestamps"].append(timestamp)
            self.rt_data[f"FRAME_IMU_ANGLE_{axis}"]["values"].append(val)

        offset = 42
        for i, axis in enumerate(["ROLL", "PITCH", "YAW"]):
            val = struct.unpack_from('<h', payload, offset + i * 2)[0]
            self.rt_data[f"TARGET_ANGLE_{axis}"]["timestamps"].append(timestamp)
            self.rt_data[f"TARGET_ANGLE_{axis}"]["values"].append(val)

        offset = 48
        val = struct.unpack_from('<H', payload, offset)[0]
        self.rt_data["CYCLE_TIME"]["timestamps"].append(timestamp)
        self.rt_data["CYCLE_TIME"]["values"].append(val)

        offset = 50
        val = struct.unpack_from('<H', payload, offset)[0]
        self.rt_data["I2C_ERROR_COUNT"]["timestamps"].append(timestamp)
        self.rt_data["I2C_ERROR_COUNT"]["values"].append(val)

        offset = 52
        val = payload[offset]
        self.rt_data["ERROR_CODE"]["timestamps"].append(timestamp)
        self.rt_data["ERROR_CODE"]["values"].append(val)

        offset = 53
        val = struct.unpack_from('<H', payload, offset)[0]
        self.rt_data["BAT_LEVEL"]["timestamps"].append(timestamp)
        self.rt_data["BAT_LEVEL"]["values"].append(val)

        offset = 55
        val = payload[offset]
        self.rt_data["RT_DATA_FLAGS"]["timestamps"].append(timestamp)
        self.rt_data["RT_DATA_FLAGS"]["values"].append(val)

        offset = 56
        val = payload[offset]
        self.rt_data["CUR_IMU"]["timestamps"].append(timestamp)
        self.rt_data["CUR_IMU"]["values"].append(val)

        offset = 57
        val = payload[offset]
        self.rt_data["CUR_PROFILE"]["timestamps"].append(timestamp)
        self.rt_data["CUR_PROFILE"]["values"].append(val)

        offset = 58
        for i, axis in enumerate(["ROLL", "PITCH", "YAW"]):
            val = payload[offset + i]
            self.rt_data[f"MOTOR_POWER_{axis}"]["timestamps"].append(timestamp)
            self.rt_data[f"MOTOR_POWER_{axis}"]["values"].append(val)

        # Дополнительные данные из CMD_REALTIME_DATA_4
        if len(payload) >= 88:
            offset = 61
            for i, axis in enumerate(["ROLL", "PITCH", "YAW"]):
                val = struct.unpack_from('<h', payload, offset + i * 2)[0]
                self.rt_data[f"FRAME_CAM_ANGLE_{axis}"]["timestamps"].append(timestamp)
                self.rt_data[f"FRAME_CAM_ANGLE_{axis}"]["values"].append(val)

            offset = 67
            # Пропускаем 1 байт RESERVED

            offset = 68
            for i, axis in enumerate(["ROLL", "PITCH", "YAW"]):
                val = struct.unpack_from('<h', payload, offset + i * 2)[0]
                self.rt_data[f"BALANCE_ERROR_{axis}"]["timestamps"].append(timestamp)
                self.rt_data[f"BALANCE_ERROR_{axis}"]["values"].append(val)

            offset = 74
            val = struct.unpack_from('<H', payload, offset)[0]
            self.rt_data["CURRENT"]["timestamps"].append(timestamp)
            self.rt_data["CURRENT"]["values"].append(val)

            offset = 76
            for i, axis in enumerate(["X", "Y", "Z"]):
                val = struct.unpack_from('<h', payload, offset + i * 2)[0]
                self.rt_data[f"MAG_{axis}"]["timestamps"].append(timestamp)
                self.rt_data[f"MAG_{axis}"]["values"].append(val)

            offset = 82
            val = struct.unpack_from('<b', payload, offset)[0]
            self.rt_data["IMU_TEMPERATURE"]["timestamps"].append(timestamp)
            self.rt_data["IMU_TEMPERATURE"]["values"].append(val)

            offset = 83
            val = struct.unpack_from('<b', payload, offset)[0]
            self.rt_data["FRAME_IMU_TEMPERATURE"]["timestamps"].append(timestamp)
            self.rt_data["FRAME_IMU_TEMPERATURE"]["values"].append(val)

            offset = 84
            val = payload[offset]
            self.rt_data["IMU_G_ERR"]["timestamps"].append(timestamp)
            self.rt_data["IMU_G_ERR"]["values"].append(val)

            offset = 85
            val = payload[offset]
            self.rt_data["IMU_H_ERR"]["timestamps"].append(timestamp)
            self.rt_data["IMU_H_ERR"]["values"].append(val)

            offset = 86
            for i, axis in enumerate(["ROLL", "PITCH", "YAW"]):
                val = struct.unpack_from('<h', payload, offset + i * 2)[0]
                self.rt_data[f"MOTOR_OUT_{axis}"]["timestamps"].append(timestamp)
                self.rt_data[f"MOTOR_OUT_{axis}"]["values"].append(val)

            offset = 92
            val = payload[offset]
            self.rt_data["CALIB_MODE"]["timestamps"].append(timestamp)
            self.rt_data["CALIB_MODE"]["values"].append(val)

            offset = 93
            val = payload[offset]
            self.rt_data["CAN_IMU_EXT_SENS_ERR"]["timestamps"].append(timestamp)
            self.rt_data["CAN_IMU_EXT_SENS_ERR"]["values"].append(val)
            description = ERROR_DESCRIPTIONS["CAN_IMU_EXT_SENS_ERR"].get(val, f"Неизвестная ошибка CAN: {val}")
            self.rt_data["CAN_IMU_EXT_SENS_ERR"]["descriptions"].append(description)

            offset = 94
            for i, axis in enumerate(["ROLL", "PITCH", "YAW"]):
                val = struct.unpack_from('<h', payload, offset + i * 2)[0]
                self.rt_data[f"ACTUAL_ANGLE_{axis}"]["timestamps"].append(timestamp)
                self.rt_data[f"ACTUAL_ANGLE_{axis}"]["values"].append(val)
    
    def _parse_cmd_realtime_data_custom(self, payload: bytes, timestamp: float):
        """Парсинг пакета CMD_REALTIME_DATA_CUSTOM."""
        # Пропускаем первые 2 байта (timestamp из пакета, не используем)
        offset = 2

        # Читаем 3 байта для каждого энкодера
        if len(payload) >= offset + 9:
            for i, axis in enumerate(["ROLL", "PITCH", "YAW"]):
                bytes_data = payload[offset:offset + 3]
                val = bytes_data[0] | (bytes_data[1] << 8) | (bytes_data[2] << 16)
                if val & 0x800000:
                    val -= 0x1000000
                self.rt_data[f"ENCODER_RAW24_{axis}"]["timestamps"].append(timestamp)
                self.rt_data[f"ENCODER_RAW24_{axis}"]["values"].append(val)
                offset += 3
    
    def _apply_unit_conversions(self):
        """Применение коэффициентов пересчета единиц измерения."""
        for field, data in self.rt_data.items():
            if field in UNIT_CONVERSION and data["values"]:
                factor = UNIT_CONVERSION[field]
                if factor != 1.0:
                    data["values"] = [v * factor for v in data["values"]]
    
    def _convert_to_numpy(self):
        """Конвертация списков в numpy массивы."""
        for field in self.rt_data:
            if self.rt_data[field]["timestamps"]:
                self.rt_data[field]["timestamps"] = np.array(self.rt_data[field]["timestamps"], dtype=np.float64)
            else:
                self.rt_data[field]["timestamps"] = np.array([], dtype=np.float64)
            
            if self.rt_data[field]["values"]:
                self.rt_data[field]["values"] = np.array(self.rt_data[field]["values"], dtype=np.float32)
            else:
                self.rt_data[field]["values"] = np.array([], dtype=np.float32)
            
            if self.rt_data[field]["descriptions"] is not None and self.rt_data[field]["descriptions"]:
                self.rt_data[field]["descriptions"] = np.array(self.rt_data[field]["descriptions"])
            elif self.rt_data[field]["descriptions"] is not None:
                self.rt_data[field]["descriptions"] = np.array([])
    
    def _compute_time_range(self) -> Tuple[float, float]:
        """Вычисление общего диапазона времени."""
        all_timestamps = []
        for field in self.rt_data:
            if len(self.rt_data[field]["timestamps"]) > 0:
                all_timestamps.extend(self.rt_data[field]["timestamps"])
        
        if all_timestamps:
            return (min(all_timestamps), max(all_timestamps))
        else:
            return (0.0, 0.0)