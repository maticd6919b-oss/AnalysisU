"""
Вспомогательные функции и утилиты для KlinLog GUI.
"""
import os
import logging
from datetime import datetime
from PyQt5.QtWidgets import QMessageBox
from PyQt5.QtGui import QColor, QPalette
from PyQt5.QtCore import Qt

# Константы для категорий данных KlinLog
KLINLOG_DATA_GROUPS = {
    'gimbal_angles': [
        'IMU_ANGLE_ROLL', 'IMU_ANGLE_PITCH', 'IMU_ANGLE_YAW',
        'FRAME_IMU_ANGLE_ROLL', 'FRAME_IMU_ANGLE_PITCH', 'FRAME_IMU_ANGLE_YAW',
        'ACTUAL_ANGLE_ROLL', 'ACTUAL_ANGLE_PITCH', 'ACTUAL_ANGLE_YAW'
    ],
    'gimbal_imu': [
        'GYRO_DATA_ROLL', 'GYRO_DATA_PITCH', 'GYRO_DATA_YAW',
        'ACC_DATA_ROLL', 'ACC_DATA_PITCH', 'ACC_DATA_YAW'
    ],
    'tracking': [
        'tracker_offset_x', 'tracker_offset_y', 'tracker_state',
        'target_angle_yaw', 'target_angle_pitch'
    ],
    'forcing': [
        'KLIN_FORSING_STRETCHER_OUTPUT', 'KLIN_FORSING_INTEGRAL_OUTPUT',
        'KLIN_FORSING_SUM_OUTPUT', 'KLIN_FORSING_PROP_OUTPUT', 'KLIN_FORSING_DIFF_OUTPUT'
    ],
    'control_output': [
        'KLIN_ROLL_PID_ANGLE', 'KLIN_PITCH_OUTPUT_ANGLE', 'KLIN_YAW_OUTPUT_ANGLE'
    ],
    'pwm': [
        'KLIN_PWM_OUTPUT_ROLL', 'KLIN_PWM_OUTPUT_PITCH', 'KLIN_PWM_OUTPUT_YAW', 'KLIN_PWM_OUTPUT_GAS'
    ],
    'uav_data': [
        'UAV_ATTITUDE_ROLL', 'UAV_ATTITUDE_PITCH', 'UAV_ATTITUDE_YAW',
        'UAV_VFR_AIRSPEED', 'UAV_VFR_ALT'
    ],
    'system': [
        'attack_state', 'ground_distance_target', 'SYSTEM_ERROR', 'ERROR_CODE'
    ]
}

# Константы для цветов
COLORS = {
    'success': '#4CAF50',  # Зеленый
    'warning': '#FFC107',  # Желтый
    'error': '#F44336',    # Красный
    'info': '#2196F3',     # Синий
    'neutral': '#9E9E9E',  # Серый
    'highlight': '#FF9800' # Оранжевый
}

def setup_logger(name='klinlog_gui'):
    """Настройка логгера для приложения."""
    log_dir = 'logs'
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    log_file = os.path.join(log_dir, f'{name}_{timestamp}.log')
    
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)
    
    # Обработчик для файла
    file_handler = logging.FileHandler(log_file)
    file_handler.setLevel(logging.DEBUG)
    file_format = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(file_format)
    
    # Обработчик для консоли
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_format = logging.Formatter('%(levelname)s: %(message)s')
    console_handler.setFormatter(console_format)
    
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    return logger

def configure_styles():
    """Возвращает словарь стилей для виджетов."""
    return {
        'title': 'font-size: 16pt; font-weight: bold; color: #333;',
        'subtitle': 'font-size: 14pt; font-weight: bold; color: #555;',
        'header': 'font-size: 12pt; font-weight: bold; color: #444;',
        'success_text': f'color: {COLORS["success"]};',
        'warning_text': f'color: {COLORS["warning"]};',
        'error_text': f'color: {COLORS["error"]};',
        'info_text': f'color: {COLORS["info"]};',
        'button_primary': '''
            QPushButton {
                background-color: #2196F3;
                color: white;
                border: none;
                padding: 5px 15px;
                border-radius: 3px;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
            QPushButton:pressed {
                background-color: #0D47A1;
            }
        ''',
        'button_success': f'''
            QPushButton {{
                background-color: {COLORS["success"]};
                color: white;
                border: none;
                padding: 5px 15px;
                border-radius: 3px;
            }}
            QPushButton:hover {{
                background-color: #388E3C;
            }}
            QPushButton:pressed {{
                background-color: #1B5E20;
            }}
        ''',
        'progress_bar': f'''
            QProgressBar {{
                border: 1px solid #ccc;
                border-radius: 3px;
                text-align: center;
            }}
            QProgressBar::chunk {{
                background-color: {COLORS["info"]};
                border-radius: 3px;
            }}
        '''
    }

def show_error_message(parent, title, message):
    """Показать диалог с сообщением об ошибке."""
    QMessageBox.critical(parent, title, message)

def show_info_message(parent, title, message):
    """Показать информационный диалог."""
    QMessageBox.information(parent, title, message)

def show_warning_message(parent, title, message):
    """Показать предупреждающий диалог."""
    QMessageBox.warning(parent, title, message)

def show_question_dialog(parent, title, message):
    """Показать диалог с вопросом и вернуть ответ (Yes/No)."""
    reply = QMessageBox.question(
        parent, title, message,
        QMessageBox.Yes | QMessageBox.No,
        QMessageBox.No
    )
    return reply == QMessageBox.Yes

def get_status_color(value, threshold, higher_is_better=True):
    """Получить цвет для значения метрики в зависимости от порога."""
    if higher_is_better:
        if value >= threshold * 1.2:
            return QColor(COLORS['success'])
        elif value >= threshold:
            return QColor(COLORS['info'])
        elif value >= threshold * 0.8:
            return QColor(COLORS['warning'])
        else:
            return QColor(COLORS['error'])
    else:
        if value <= threshold * 0.8:
            return QColor(COLORS['success'])
        elif value <= threshold:
            return QColor(COLORS['info'])
        elif value <= threshold * 1.2:
            return QColor(COLORS['warning'])
        else:
            return QColor(COLORS['error'])

def format_timestamp(timestamp):
    """Форматировать временную метку в читаемый вид."""
    if timestamp is None:
        return "N/A"
    
    # Если timestamp - это число секунд
    try:
        dt = datetime.fromtimestamp(float(timestamp))
        return dt.strftime('%H:%M:%S.%f')[:-3]
    except (ValueError, TypeError, OverflowError):
        return str(timestamp)