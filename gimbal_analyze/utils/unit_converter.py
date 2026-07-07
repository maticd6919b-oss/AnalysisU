"""
Модуль конвертации единиц измерения для данных Gimbal.

Предоставляет функции для конвертации значений между различными единицами измерения,
используемыми в данных SimpleBGC и Klin логах.
"""

from typing import Union, Tuple, Optional
import math


class UnitConversionError(Exception):
    """Исключение при ошибках конвертации единиц измерения."""
    pass


class UnitConverter:
    """Класс для конвертации единиц измерения."""
    
    # Коэффициенты пересчета для SimpleBGC (RAW -> физические единицы)
    RAW_TO_PHYSICAL = {
        # Углы IMU в градусах (RAW * 360 / 16384)
        "IMU_ANGLE_ROLL": 360.0 / 16384.0,
        "IMU_ANGLE_PITCH": 360.0 / 16384.0,
        "IMU_ANGLE_YAW": 360.0 / 16384.0,
        "FRAME_IMU_ANGLE_ROLL": 360.0 / 16384.0,
        "FRAME_IMU_ANGLE_PITCH": 360.0 / 16384.0,
        "FRAME_IMU_ANGLE_YAW": 360.0 / 16384.0,
        "TARGET_ANGLE_ROLL": 360.0 / 16384.0,
        "TARGET_ANGLE_PITCH": 360.0 / 16384.0,
        "TARGET_ANGLE_YAW": 360.0 / 16384.0,
        "FRAME_CAM_ANGLE_ROLL": 360.0 / 16384.0,
        "FRAME_CAM_ANGLE_PITCH": 360.0 / 16384.0,
        "FRAME_CAM_ANGLE_YAW": 360.0 / 16384.0,
        "ACTUAL_ANGLE_ROLL": 360.0 / 16384.0,
        "ACTUAL_ANGLE_PITCH": 360.0 / 16384.0,
        "ACTUAL_ANGLE_YAW": 360.0 / 16384.0,
        # Скорости в градусах/сек (RAW * 360 / 16384 / 0.01 сек)
        "GYRO_X": (360.0 / 16384.0) / 0.01,
        "GYRO_Y": (360.0 / 16384.0) / 0.01,
        "GYRO_Z": (360.0 / 16384.0) / 0.01,
        # Ускорения в G (RAW / 512)
        "ACC_X": 1.0 / 512.0,
        "ACC_Y": 1.0 / 512.0,
        "ACC_Z": 1.0 / 512.0,
        # Магнитометр (RAW * 0.15 мкТл)
        "MAG_X": 0.15,
        "MAG_Y": 0.15,
        "MAG_Z": 0.15,
        # Энкодеры (RAW24)
        "ENCODER_RAW24_ROLL": 1.0,
        "ENCODER_RAW24_PITCH": 1.0,
        "ENCODER_RAW24_YAW": 1.0,
        # Ток в мА (RAW * 10 мА)
        "CURRENT": 10.0,
        # Температура в градусах Цельсия (RAW * 0.1)
        "IMU_TEMPERATURE": 0.1,
        "FRAME_IMU_TEMPERATURE": 0.1,
        # Ошибки в градусах (RAW * 360 / 32768)
        "IMU_G_ERR": 360.0 / 32768.0,
        "IMU_H_ERR": 360.0 / 32768.0,
        "BALANCE_ERROR_ROLL": 360.0 / 1843.2,
        "BALANCE_ERROR_PITCH": 360.0 / 1843.2,
        "BALANCE_ERROR_YAW": 360.0 / 1843.2,
        # Мощность моторов (RAW * 0.1%)
        "MOTOR_OUT_ROLL": 0.1,
        "MOTOR_OUT_PITCH": 0.1,
        "MOTOR_OUT_YAW": 0.1,
        # Напряжение (RAW * 0.01 В)
        "BAT_LEVEL": 0.01,
    }
    
    # Обратные коэффициенты (физические -> RAW)
    PHYSICAL_TO_RAW = {v: k for k, v in RAW_TO_PHYSICAL.items()}
    
    # Единицы измерения для разных типов данных
    UNIT_TYPES = {
        "angle": ["deg", "degrees", "rad", "radians"],
        "velocity": ["deg/s", "deg/s", "deg/s", "deg/s", "deg/s", "deg/s"],
        "acceleration": ["g", "g", "g"],
        "magnetic": ["uT", "uT", "uT"],
        "encoder": ["ticks", "ticks", "ticks"],
        "current": ["mA", "mA"],
        "temperature": ["°C", "°C", "°C"],
        "error": ["deg", "deg", "deg"],
        "power": ["%", "%", "%"],
        "voltage": ["V", "V"],
    }
    
    @classmethod
    def convert_raw_to_physical(cls, raw_value: Union[int, float], field_name: str) -> float:
        """
        Конвертировать RAW значение в физические единицы.
        
        Args:
            raw_value: RAW значение (целое или дробное)
            field_name: Имя поля для определения коэффициента конвертации
            
        Returns:
            Значение в физических единицах
            
        Raises:
            UnitConversionError: Если поле не найдено или конвертация невозможна
        """
        if field_name not in cls.RAW_TO_PHYSICAL:
            raise UnitConversionError(
                f"Неизвестное поле для конвертации: {field_name}. "
                f"Доступные поля: {list(cls.RAW_TO_PHYSICAL.keys())}"
            )
        
        try:
            raw_value = float(raw_value)
        except (TypeError, ValueError):
            raise UnitConversionError(f"Неверный тип значения для конвертации: {raw_value}")
        
        if raw_value < 0:
            raise UnitConversionError(f"Отрицательное RAW значение: {raw_value}")
        
        coefficient = cls.RAW_TO_PHYSICAL[field_name]
        return raw_value * coefficient
    
    @classmethod
    def convert_physical_to_raw(cls, physical_value: Union[int, float], field_name: str) -> int:
        """
        Конвертировать физические единицы в RAW.
        
        Args:
            physical_value: Значение в физических единицах
            field_name: Имя поля для определения коэффициента конвертации
            
        Returns:
            RAW значение (целое число)
            
        Raises:
            UnitConversionError: Если поле не найдено или конвертация невозможна
        """
        if field_name not in cls.PHYSICAL_TO_RAW:
            raise UnitConversionError(
                f"Неизвестное поле для конвертации: {field_name}. "
                f"Доступные поля: {list(cls.PHYSICAL_TO_RAW.keys())}"
            )
        
        try:
            physical_value = float(physical_value)
        except (TypeError, ValueError):
            raise UnitConversionError(f"Неверный тип значения для конвертации: {physical_value}")
        
        coefficient = cls.RAW_TO_PHYSICAL[field_name]
        raw_value = physical_value / coefficient
        
        # Округлить до ближайшего целого
        return int(round(raw_value))
    
    @classmethod
    def convert_angle(cls, angle: Union[int, float], from_unit: str = "deg", to_unit: str = "deg") -> float:
        """
        Конвертировать угол между единицами измерения.
        
        Args:
            angle: Значение угла
            from_unit: Исходная единица измерения (deg, rad)
            to_unit: Целевая единица измерения (deg, rad)
            
        Returns:
            Значение угла в целевой единице
        """
        try:
            angle = float(angle)
        except (TypeError, ValueError):
            raise UnitConversionError(f"Неверный тип значения для конвертации: {angle}")
        
        if from_unit == to_unit:
            return angle
        
        # Конвертация в радианы
        if from_unit == "deg":
            radians = math.radians(angle)
        elif from_unit == "rad":
            radians = angle
        else:
            raise UnitConversionError(f"Неизвестная единица измерения угла: {from_unit}")
        
        # Конвертация из радиан
        if to_unit == "deg":
            return math.degrees(radians)
        elif to_unit == "rad":
            return radians
        else:
            raise UnitConversionError(f"Неизвестная единица измерения угла: {to_unit}")
    
    @classmethod
    def convert_velocity(cls, velocity: Union[int, float], from_unit: str = "deg/s", to_unit: str = "deg/s") -> float:
        """
        Конвертировать скорость между единицами измерения.
        
        Args:
            velocity: Значение скорости
            from_unit: Исходная единица измерения
            to_unit: Целевая единица измерения
            
        Returns:
            Значение скорости в целевой единице
        """
        try:
            velocity = float(velocity)
        except (TypeError, ValueError):
            raise UnitConversionError(f"Неверный тип значения для конвертации: {velocity}")
        
        if from_unit == to_unit:
            return velocity
        
        # Поддерживаемые единицы скорости
        from_units = ["deg/s", "deg/s", "deg/s", "deg/s", "deg/s", "deg/s"]
        to_units = ["deg/s", "deg/s", "deg/s", "deg/s", "deg/s", "deg/s"]
        
        if from_unit not in from_units:
            raise UnitConversionError(f"Неизвестная единица измерения скорости: {from_unit}")
        if to_unit not in to_units:
            raise UnitConversionError(f"Неизвестная единица измерения скорости: {to_unit}")
        
        # Для SimpleBGC все скорости в градусах/сек
        return velocity
    
    @classmethod
    def convert_temperature(cls, temperature: Union[int, float], from_unit: str = "°C", to_unit: str = "°C") -> float:
        """
        Конвертировать температуру между единицами измерения.
        
        Args:
            temperature: Значение температуры
            from_unit: Исходная единица измерения (°C, K, °F)
            to_unit: Целевая единица измерения (°C, K, °F)
            
        Returns:
            Значение температуры в целевой единице
        """
        try:
            temperature = float(temperature)
        except (TypeError, ValueError):
            raise UnitConversionError(f"Неверный тип значения для конвертации: {temperature}")
        
        if from_unit == to_unit:
            return temperature
        
        # Конвертация в градусы Цельсия
        if from_unit == "°C":
            celsius = temperature
        elif from_unit == "K":
            celsius = temperature - 273.15
        elif from_unit == "°F":
            celsius = (temperature - 32) * 5 / 9
        else:
            raise UnitConversionError(f"Неизвестная единица измерения температуры: {from_unit}")
        
        # Конвертация из градусов Цельсия
        if to_unit == "°C":
            return celsius
        elif to_unit == "K":
            return celsius + 273.15
        elif to_unit == "°F":
            return celsius * 9 / 5 + 32
        else:
            raise UnitConversionError(f"Неизвестная единица измерения температуры: {to_unit}")
    
    @classmethod
    def convert_acceleration(cls, acceleration: Union[int, float], from_unit: str = "g", to_unit: str = "g") -> float:
        """
        Конвертировать ускорение между единицами измерения.
        
        Args:
            acceleration: Значение ускорения
            from_unit: Исходная единица измерения (g, m/s²)
            to_unit: Целевая единица измерения (g, m/s²)
            
        Returns:
            Значение ускорения в целевой единице
        """
        try:
            acceleration = float(acceleration)
        except (TypeError, ValueError):
            raise UnitConversionError(f"Неверный тип значения для конвертации: {acceleration}")
        
        if from_unit == to_unit:
            return acceleration
        
        # 1 g = 9.80665 m/s²
        G_TO_MS2 = 9.80665
        
        if from_unit == "g":
            ms2 = acceleration * G_TO_MS2
        elif from_unit == "m/s²":
            ms2 = acceleration
        else:
            raise UnitConversionError(f"Неизвестная единица измерения ускорения: {from_unit}")
        
        if to_unit == "g":
            return ms2 / G_TO_MS2
        elif to_unit == "m/s²":
            return ms2
        else:
            raise UnitConversionError(f"Неизвестная единица измерения ускорения: {to_unit}")
    
    @classmethod
    def validate_value(cls, value: Union[int, float], field_name: str) -> Tuple[bool, Optional[str]]:
        """
        Валидировать значение для указанного поля.
        
        Args:
            value: Значение для проверки
            field_name: Имя поля
            
        Returns:
            Кортеж (is_valid, error_message)
        """
        if field_name not in cls.RAW_TO_PHYSICAL:
            return True, None
        
        try:
            float(value)
        except (TypeError, ValueError):
            return False, f"Неверный тип значения: {value}"
        
        if value < 0:
            return False, f"Отрицательное значение: {value}"
        
        return True, None
    
    @classmethod
    def get_field_info(cls, field_name: str) -> dict:
        """
        Получить информацию о поле.
        
        Args:
            field_name: Имя поля
            
        Returns:
            Словарь с информацией о поле
        """
        if field_name not in cls.RAW_TO_PHYSICAL:
            return {
                "exists": False,
                "raw_to_physical": None,
                "physical_to_raw": None,
            }
        
        return {
            "exists": True,
            "raw_to_physical": cls.RAW_TO_PHYSICAL[field_name],
            "physical_to_raw": 1.0 / cls.RAW_TO_PHYSICAL[field_name],
            "raw_range": "0 - 2^16",
            "physical_range": f"0 - {2**16 * cls.RAW_TO_PHYSICAL[field_name]:.2f}",
        }


# Функции-обертки для удобного использования
def convert_raw_to_physical(raw_value: Union[int, float], field_name: str) -> float:
    """Упрощенная функция для конвертации RAW в физические единицы."""
    return UnitConverter.convert_raw_to_physical(raw_value, field_name)


def convert_physical_to_raw(physical_value: Union[int, float], field_name: str) -> int:
    """Упрощенная функция для конвертации физических единиц в RAW."""
    return UnitConverter.convert_physical_to_raw(physical_value, field_name)


def convert_angle(angle: Union[int, float], from_unit: str = "deg", to_unit: str = "deg") -> float:
    """Упрощенная функция для конвертации углов."""
    return UnitConverter.convert_angle(angle, from_unit, to_unit)


def convert_temperature(temperature: Union[int, float], from_unit: str = "°C", to_unit: str = "°C") -> float:
    """Упрощенная функция для конвертации температур."""
    return UnitConverter.convert_temperature(temperature, from_unit, to_unit)


def validate_value(value: Union[int, float], field_name: str) -> Tuple[bool, Optional[str]]:
    """Упрощенная функция для валидации значения."""
    return UnitConverter.validate_value(value, field_name)


def get_field_info(field_name: str) -> dict:
    """Упрощенная функция для получения информации о поле."""
    return UnitConverter.get_field_info(field_name)