"""
Конфигурация аппаратных параметров камеры и трекинга.

Используется для хранения FOV, центра изображения и других hardware-параметров,
которые могут участвовать в расчёте метрик.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from .config_manager import get_config_manager

logger = logging.getLogger(__name__)


class HardwareConfig:
    """Конфигурация аппаратных параметров."""

    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path
        self.manager = get_config_manager()
        self._config: Optional[Dict[str, Any]] = None
        self._load_config()

    def _load_config(self) -> None:
        """Загрузка конфигурации из YAML файла."""
        self._config = self.manager.load_config('hardware_config', self.config_path)

        if self._config is None:
            logger.warning("Конфигурация hardware не загружена, используются значения по умолчанию")
            self._config = self._get_default_config()

    def _get_default_config(self) -> Dict[str, Any]:
        """Получение конфигурации по умолчанию."""
        return {
            'version': '1.0',
            'hardware': {
                'camera': {
                    'default': {
                        'hfov_deg': 50.0,
                        'vfov_deg': 40.0,
                        'sensor_width_px': 1920,
                        'sensor_height_px': 1080,
                    },
                    'profiles': {
                        'gimbal_default': {
                            'hfov_deg': 50.0,
                            'vfov_deg': 40.0,
                            'sensor_width_px': 1920,
                            'sensor_height_px': 1080,
                        }
                    }
                },
                'tracking': {
                    'image_center': {
                        'x_px': 960,
                        'y_px': 540,
                    }
                },
                'normalization': {
                    'angle_unit': 'deg',
                    'distance_unit': 'px',
                }
            }
        }

    def get_config(self) -> Dict[str, Any]:
        """Вернуть полную конфигурацию."""
        if self._config is None:
            self._load_config()
        return self._config or self._get_default_config()

    def get_camera_defaults(self) -> Dict[str, Any]:
        """Получить дефолтные параметры камеры."""
        config = self.get_config()
        return config.get('hardware', {}).get('camera', {}).get('default', {})

    def get_warhead_r_kill(self) -> float:
        """Радиус поражения БЧ в метрах (для расчёта P_hit)."""
        config = self.get_config()
        return float(config.get('hardware', {}).get('warhead', {}).get('r_kill_m', 15.0))

    def get_camera_profile(self, profile_name: str = 'gimbal_default') -> Dict[str, Any]:
        """Получить профиль камеры."""
        config = self.get_config()
        profiles = config.get('hardware', {}).get('camera', {}).get('profiles', {})
        return profiles.get(profile_name, self.get_camera_defaults())

    def get_fov(self, axis: str, profile_name: Optional[str] = None) -> float:
        """Получить FOV для указанной оси."""
        profile = self.get_camera_profile(profile_name or 'gimbal_default')
        key = 'hfov_deg' if axis.lower() == 'h' else 'vfov_deg'
        default_key = 'hfov_deg' if axis.lower() == 'h' else 'vfov_deg'
        value = profile.get(key)
        if value is None:
            value = self.get_camera_defaults().get(default_key)
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0

    def get_image_center(self) -> Dict[str, int]:
        """Получить центр изображения."""
        config = self.get_config()
        return config.get('hardware', {}).get('tracking', {}).get('image_center', {'x_px': 960, 'y_px': 540})


_hardware_config_instance: Optional[HardwareConfig] = None


def get_hardware_config(config_path: Optional[str] = None, force_new: bool = False) -> HardwareConfig:
    """Получить singleton экземпляр HardwareConfig."""
    global _hardware_config_instance

    if force_new or _hardware_config_instance is None:
        _hardware_config_instance = HardwareConfig(config_path)

    return _hardware_config_instance
