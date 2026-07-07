"""
Определения типов записей в бинарном логе SimpleBGC (PRIMARY LOG).
"""

from enum import IntEnum


class EntryType(IntEnum):
    """Типы записей (entry types) в PRIMARY LOG."""
    # Основные данные SimpleBGC
    CMD_REALTIME_DATA_3 = 24           # Устаревший
    CMD_REALTIME_DATA_4 = 25           # Основные данные гимбала
    CMD_REALTIME_DATA_CUSTOM = 88      # Пользовательские данные
    
    # Пользовательские события (команды)
    CMD_ZOOM = 200                     # ЗУМ
    CMD_CLICK = 201                    # КЛИК
    CMD_TRACK_ON = 202                 # ЗАХВАТ ВКЛЮЧЁН
    CMD_TRACK_OFF = 203                # ЗАХВАТ ВЫКЛЮЧЕН
    CMD_PROFILE = 204                  # ПРОФИЛЬ
    CMD_HOME = 205                     # ДОМ
    CMD_RESTART = 206                  # RESTART
    
    # Расширенные типы записей для анализа (предположительные ID)
    ENTRY_PWM_SURFACES = 0x12          # PWM команды на плоскости (18 десятичное)
    ENTRY_GIMBAL_CMD = 0x13            # Команды САУ к подвесу (19)
    ENTRY_GIMBAL_REALTIME = 0x14       # Данные от SimpleBGC (20)
    ENTRY_TRACKING = 0x15              # Данные трекера (21)
    ENTRY_SYNC_MARKER = 0x16           # Синхронизационный маркер (22)
    ENTRY_ARDU_PILOT = 0x17            # Данные от ArduPilot (23)
    ENTRY_SYSTEM_METRICS = 0x18        # Системные метрики TX2 (24)


# Размеры пейлоадов для каждого типа записи (байты)
COMMAND_SIZES = {
    EntryType.CMD_REALTIME_DATA_4: 88,
    EntryType.CMD_REALTIME_DATA_CUSTOM: 11,  # минимальный размер, может варьироваться
    EntryType.CMD_ZOOM: 9,
    EntryType.CMD_CLICK: 8,
    EntryType.CMD_TRACK_ON: 0,
    EntryType.CMD_TRACK_OFF: 0,
    EntryType.CMD_PROFILE: 1,
    EntryType.CMD_HOME: 0,
    EntryType.CMD_RESTART: 0,
    EntryType.ENTRY_PWM_SURFACES: 12,  # предположительно 3 х int16 (roll, pitch, yaw) ??
    EntryType.ENTRY_GIMBAL_CMD: 6,     # предположительно 3 х int16
    EntryType.ENTRY_GIMBAL_REALTIME: 88,  # аналогично CMD_REALTIME_DATA_4
    EntryType.ENTRY_TRACKING: 16,      # предположительно target_x, target_y, detected, score
    EntryType.ENTRY_SYNC_MARKER: 4,    # временная метка
    EntryType.ENTRY_ARDU_PILOT: 20,    # предположительно roll, pitch, yaw, alt
    EntryType.ENTRY_SYSTEM_METRICS: 8, # cpu, gpu, latency
}

# Человекочитаемые имена команд
COMMAND_NAMES = {
    EntryType.CMD_REALTIME_DATA_4: "Данные гимбала",
    EntryType.CMD_REALTIME_DATA_CUSTOM: "CUSTOM REALTIME DATA",
    EntryType.CMD_ZOOM: "ЗУМ",
    EntryType.CMD_CLICK: "КЛИК",
    EntryType.CMD_TRACK_ON: "ЗАХВАТ ВКЛЮЧЁН",
    EntryType.CMD_TRACK_OFF: "ЗАХВАТ ВЫКЛЮЧЕН",
    EntryType.CMD_PROFILE: "ПРОФИЛЬ",
    EntryType.CMD_HOME: "ДОМ",
    EntryType.CMD_RESTART: "RESTART",
    EntryType.ENTRY_PWM_SURFACES: "PWM поверхности",
    EntryType.ENTRY_GIMBAL_CMD: "Команды гимбалу",
    EntryType.ENTRY_GIMBAL_REALTIME: "Данные гимбала (реалтайм)",
    EntryType.ENTRY_TRACKING: "Трекинг",
    EntryType.ENTRY_SYNC_MARKER: "Синхромаркер",
    EntryType.ENTRY_ARDU_PILOT: "ArduPilot",
    EntryType.ENTRY_SYSTEM_METRICS: "Системные метрики",
}