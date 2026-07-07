
"""Unit definitions and validation for KlinLog GUI."""

from typing import Tuple, Optional


class Units:
    """Константы единиц измерения."""
    DEGREES = "градусы"
    RADIANS = "радианы"
    CELSIUS = "°C"
    KELVIN = "K"
    FAHRENHEIT = "°F"
    SECONDS = "секунды"
    MILLISECONDS = "миллисекунды"
    MICROSECONDS = "микросекунды"
    METERS = "метры"
    METERS_PER_SECOND = "м/с"
    PERCENT = "проценты"
    HERTZ = "Гц"
    VOLTS = "В"
    AMPS = "А"
    PIXELS = "пиксели"
    UNITLESS = "безразмерный"
    BINARY = "бинарный"
    DEG_PER_SEC = "град/с"
    G_FORCE = "g"
    MICROSECONDS_PER_SEC = "мкс/с"


VALID_UNITS = {
    Units.DEGREES, Units.RADIANS,
    Units.CELSIUS, Units.KELVIN, Units.FAHRENHEIT,
    Units.SECONDS, Units.MILLISECONDS, Units.MICROSECONDS,
    Units.METERS, Units.METERS_PER_SECOND,
    Units.PERCENT, Units.HERTZ,
    Units.VOLTS, Units.AMPS,
    Units.PIXELS, Units.UNITLESS, Units.BINARY,
    Units.DEG_PER_SEC, Units.G_FORCE, Units.MICROSECONDS_PER_SEC,
}


def validate_unit(unit: str) -> Tuple[bool, Optional[str]]:
    """Проверка корректности единицы измерения."""
    if not unit or not isinstance(unit, str):
        return False, "Пустая или некорректная единица измерения"
    if unit in VALID_UNITS:
        return True, None
    return False, f"Неизвестная единица измерения: '{unit}'"
