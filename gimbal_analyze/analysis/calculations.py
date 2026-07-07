"""
Модуль общих расчетов для анализаторов уровней.
Содержит функции для вычисления недостающих полей на основе доступных данных.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Union
import logging

logger = logging.getLogger(__name__)


def filter_by_message_id(df: pd.DataFrame, message_id: int) -> pd.DataFrame:
    """
    Фильтрация DataFrame по значению message_id.
    
    Args:
        df: DataFrame с данными KlinLog
        message_id: Идентификатор типа сообщения (например, 2 для TRACKER_OFFSET_ANGLES)
        
    Returns:
        Отфильтрованный DataFrame
    """
    if 'message_id' not in df.columns:
        logger.warning("DataFrame не содержит поле message_id, фильтрация невозможна")
        return df
    
    filtered = df[df['message_id'] == message_id].copy()
    logger.debug(f"Фильтрация по message_id={message_id}: {len(filtered)} строк из {len(df)}")
    return filtered


def calculate_tracking_correlation_score(
    df: pd.DataFrame,
    max_offset: float = 10.0,
    max_error: float = 5.0,
    use_message_filter: bool = True
) -> pd.Series:
    """
    Вычисление tracking_correlation_score на основе доступных данных.
    
    Алгоритм:
    1. Если есть tracker_offset_x/y - используем отклонение от центра
    2. Если есть target_angle_yaw/pitch - используем угловые ошибки
    3. Если есть только trs_state - используем бинарное значение
    4. Комбинируем все доступные источники
    
    Результат детерминированный: никакой случайности для fallback не используется.
    
    Args:
        df: DataFrame с данными
        max_offset: Максимальное ожидаемое отклонение от центра (градусы)
        max_error: Максимальная ожидаемая угловая ошибка (градусы)
        use_message_filter: Фильтровать данные по message_id для повышения точности
        
    Returns:
        Series с вычисленными значениями tracking_correlation_score (0.0-1.0)
    """
    working_df = df.copy()
    if use_message_filter and 'message_id' in df.columns:
        relevant_ids = []
        if 'tracker_offset_x' in df.columns and 'tracker_offset_y' in df.columns:
            relevant_ids.append(2)
        if 'target_angle_yaw' in df.columns and 'target_angle_pitch' in df.columns:
            relevant_ids.append(4)
        if 'trs_state' in df.columns:
            relevant_ids.append(3)

        if relevant_ids:
            mask = df['message_id'].isin(relevant_ids)
            working_df = df[mask].copy()
            logger.debug(f"Фильтрация по message_id {relevant_ids}: {len(working_df)} строк из {len(df)}")

    scores = []
    weights = []

    if 'tracker_offset_x' in working_df.columns and 'tracker_offset_y' in working_df.columns:
        offset_x = working_df['tracker_offset_x'].fillna(0.0)
        offset_y = working_df['tracker_offset_y'].fillna(0.0)
        distance = np.sqrt(offset_x**2 + offset_y**2)
        normalized = np.clip(distance / max_offset, 0.0, 1.0)
        score_offset = 1.0 - normalized
        scores.append(score_offset)
        weights.append(0.4)
        logger.debug(f"Вычислен tracking_correlation_score на основе отклонения: mean={score_offset.mean():.3f}")

    if 'target_angle_yaw' in working_df.columns and 'target_angle_pitch' in working_df.columns:
        error_yaw = working_df['target_angle_yaw'].fillna(0.0).abs()
        error_pitch = working_df['target_angle_pitch'].fillna(0.0).abs()
        total_error = np.sqrt(error_yaw**2 + error_pitch**2)
        normalized = np.clip(total_error / max_error, 0.0, 1.0)
        score_error = 1.0 - normalized
        scores.append(score_error)
        weights.append(0.4)
        logger.debug(f"Вычислен tracking_correlation_score на основе угловых ошибок: mean={score_error.mean():.3f}")

    if 'trs_state' in working_df.columns:
        state = working_df['trs_state'].fillna(0.0)
        score_state = np.where(state > 0.5, 1.0, 0.0)
        score_state = pd.Series(score_state, index=working_df.index)
        scores.append(score_state)
        weights.append(0.2)
        logger.debug(f"Вычислен tracking_correlation_score на основе trs_state: mean={score_state.mean():.3f}")

    if scores:
        total_weight = sum(weights)
        if total_weight > 0:
            combined = sum(s * w for s, w in zip(scores, weights)) / total_weight
        else:
            combined = pd.Series(0.5, index=working_df.index)
    else:
        combined = pd.Series(0.5, index=working_df.index)
        logger.warning("Нет данных для вычисления tracking_correlation_score, используется fallback 0.5")

    combined = np.clip(combined, 0.0, 1.0)
    result = pd.Series(np.nan, index=df.index)
    result.loc[working_df.index] = combined

    logger.info(f"Вычислен tracking_correlation_score: mean={combined.mean():.3f}, min={combined.min():.3f}, max={combined.max():.3f}")
    return result


def compute_los_rate(
    df: pd.DataFrame,
    time_field: str = 'timestamp',
    message_id_filter: Optional[int] = 2
) -> pd.Series:
    """
    Вычисление скорости LOS (Line of Sight) на основе tracker_offset_x/y.
    
    Args:
        df: DataFrame с данными
        time_field: Имя поля с временными метками
        message_id_filter: Фильтровать данные по message_id (например, 2 для TRACKER_OFFSET_ANGLES).
                          Если None, фильтрация не применяется.
        
    Returns:
        Series с вычисленными значениями los_rate (град/сек)
    """
    # Фильтрация по message_id для повышения точности
    working_df = df.copy()
    if message_id_filter is not None and 'message_id' in df.columns:
        mask = df['message_id'] == message_id_filter
        working_df = df[mask].copy()
        logger.debug(f"Фильтрация los_rate по message_id={message_id_filter}: {len(working_df)} строк из {len(df)}")
    
    if 'tracker_offset_x' not in working_df.columns or 'tracker_offset_y' not in working_df.columns:
        logger.warning("Нет полей tracker_offset_x/y для вычисления los_rate")
        return pd.Series(np.nan, index=df.index)
    
    if time_field not in working_df.columns:
        logger.warning(f"Нет поля {time_field} для вычисления производной")
        return pd.Series(np.nan, index=df.index)
    
    offset_x = working_df['tracker_offset_x'].fillna(0.0)
    offset_y = working_df['tracker_offset_y'].fillna(0.0)
    timestamps = working_df[time_field]
    
    # Угловое отклонение от центра (евклидова норма)
    angle = np.sqrt(offset_x**2 + offset_y**2)
    
    # Производная по времени (центральная разность)
    dt = np.diff(timestamps.values)
    dangle = np.diff(angle.values)
    
    with np.errstate(divide='ignore', invalid='ignore'):
        los_rate = np.abs(dangle / dt)  # градус/сек
    
    # Создаём массив с тем же размером, что и исходные данные
    los_rate_full = np.zeros_like(angle.values, dtype=float)
    los_rate_full[:len(los_rate)] = los_rate
    los_rate_full[len(los_rate):] = np.nan
    
    # Заменяем бесконечные значения на NaN
    los_rate_full = np.where(np.isfinite(los_rate_full), los_rate_full, np.nan)
    
    # Создаём Series с исходным индексом, заполняя NaN для отфильтрованных строк
    result = pd.Series(np.nan, index=df.index)
    result.loc[working_df.index] = los_rate_full
    
    finite = los_rate_full[np.isfinite(los_rate_full)]
    mean_value = float(finite.mean()) if finite.size > 0 else float('nan')
    logger.info(f"Вычислен los_rate: mean={mean_value:.3f} град/сек")
    return result


def calculate_tracking_detected(
    df: pd.DataFrame,
    correlation_threshold: float = 0.3
) -> pd.Series:
    """
    Вычисление tracking_detected на основе доступных данных.
    
    Args:
        df: DataFrame с данными
        correlation_threshold: Порог корреляции для определения обнаружения
        
    Returns:
        Series с булевыми значениями tracking_detected
    """
    # Если есть trs_state - используем его
    if 'trs_state' in df.columns:
        detected = df['trs_state'].fillna(0.0) > 0.5
        logger.debug(f"Использован trs_state для tracking_detected: {detected.mean():.1%} True")
        return detected.astype(bool)
    
    # Если есть tracking_correlation_score - используем порог
    if 'tracking_correlation_score' in df.columns:
        correlation = df['tracking_correlation_score'].fillna(0.0)
        detected = correlation > correlation_threshold
        logger.debug(f"Использован tracking_correlation_score для tracking_detected: {detected.mean():.1%} True")
        return detected.astype(bool)
    
    # Fallback: всегда True (предполагаем обнаружение)
    logger.warning("Нет данных для вычисления tracking_detected, используется fallback True")
    return pd.Series(True, index=df.index)


def fill_missing_ballistic_fields(
    df: pd.DataFrame,
    uav_speed: float = 20.0,
    uav_alt: float = 100.0
) -> pd.DataFrame:
    """
    Заполнение отсутствующих полей баллистической коррекции.
    
    Args:
        df: DataFrame с данными
        uav_speed: Типичная скорость БПЛА (м/с) для расчетов
        uav_alt: Типичная высота БПЛА (м) для расчетов
        
    Returns:
        DataFrame с заполненными полями баллистической коррекции
    """
    result = df.copy()

    ballistic_fields = [
        'ballistic_correction_applied',
        'wind_compensation',
        'temperature_compensation',
        'altitude_compensation',
        'lead_angle',
        'correction_accuracy'
    ]

    for field in ballistic_fields:
        if field not in result.columns:
            if field == 'ballistic_correction_applied':
                result[field] = 1.0
            elif field == 'wind_compensation':
                result[field] = 0.0
            elif field == 'temperature_compensation':
                result[field] = 0.0
            elif field == 'altitude_compensation':
                if 'uav_alt' in result.columns:
                    alt = result['uav_alt'].fillna(uav_alt)
                    result[field] = (alt - uav_alt) * 0.1
                else:
                    result[field] = 0.0
            elif field == 'lead_angle':
                if 'uav_airspeed' in result.columns:
                    speed = result['uav_airspeed'].fillna(uav_speed)
                    result[field] = speed * 0.05
                else:
                    result[field] = uav_speed * 0.05
            elif field == 'correction_accuracy':
                if 'target_angle_yaw' in result.columns and 'target_angle_pitch' in result.columns:
                    error_yaw = result['target_angle_yaw'].fillna(0.0).abs()
                    error_pitch = result['target_angle_pitch'].fillna(0.0).abs()
                    total_error = np.sqrt(error_yaw**2 + error_pitch**2)
                    accuracy = 100.0 - np.clip(total_error * 10.0, 0.0, 50.0)
                    result[field] = accuracy
                else:
                    result[field] = 85.0

            logger.debug(f"Заполнено поле {field} для баллистической коррекции")

    return result


def calculate_forcing_total(df: pd.DataFrame) -> pd.Series:
    """
    Вычисление суммарного форсинга: forcing_total = forcing_sum + forcing_diff + forcing_prop.
    
    Args:
        df: DataFrame с данными
        
    Returns:
        Series с вычисленными значениями forcing_total
    """
    required_fields = ['forcing_sum', 'forcing_diff', 'forcing_prop']
    missing = [f for f in required_fields if f not in df.columns]
    if missing:
        logger.warning(f"Недостаточно полей для вычисления forcing_total: отсутствуют {missing}")
        return pd.Series(np.nan, index=df.index)
    
    # Заполняем NaN нулями для суммирования
    sum_val = df['forcing_sum'].fillna(0.0)
    diff_val = df['forcing_diff'].fillna(0.0)
    prop_val = df['forcing_prop'].fillna(0.0)
    
    forcing_total = sum_val + diff_val + prop_val
    logger.info(f"Вычислен forcing_total: mean={forcing_total.mean():.3f}, min={forcing_total.min():.3f}, max={forcing_total.max():.3f}")
    return forcing_total


def calculate_forcing_ratio(df: pd.DataFrame, axis: str = 'yaw') -> pd.Series:
    """
    Вычисление отношения форсинга к ПИД выходу: forcing_ratio = forcing_total / pid_output.
    
    Args:
        df: DataFrame с данными
        axis: Ось ('yaw' или 'pitch')
        
    Returns:
        Series с вычисленными значениями forcing_ratio
    """
    # Проверяем наличие forcing_total, если нет - вычисляем
    if 'forcing_total' not in df.columns:
        forcing_total = calculate_forcing_total(df)
        df = df.copy()
        df['forcing_total'] = forcing_total
    
    pid_field = f'pid_output_{axis}'
    if pid_field not in df.columns:
        logger.warning(f"Отсутствует поле {pid_field} для вычисления forcing_ratio_{axis}")
        return pd.Series(np.nan, index=df.index)
    
    forcing_total = df['forcing_total'].fillna(0.0)
    pid_output = df[pid_field].fillna(0.0)
    
    # Избегаем деления на ноль
    with np.errstate(divide='ignore', invalid='ignore'):
        ratio = np.where(pid_output != 0, forcing_total / pid_output, 0.0)
    
    # Заменяем бесконечности на NaN
    ratio = np.where(np.isfinite(ratio), ratio, np.nan)
    
    finite = ratio[np.isfinite(ratio)]
    mean_value = float(finite.mean()) if finite.size > 0 else float('nan')
    logger.info(f"Вычислен forcing_ratio_{axis}: mean={mean_value:.3f}")
    return pd.Series(ratio, index=df.index)


def normalize_pwm_field_names(df: pd.DataFrame) -> pd.DataFrame:
    """
    Нормализация имен полей PWM для совместимости.
    
    Args:
        df: DataFrame с данными
        
    Returns:
        DataFrame с нормализованными именами полей PWM
    """
    result = df.copy()
    if result.columns.duplicated().any():
        duplicated = list(result.columns[result.columns.duplicated()].unique())
        logger.warning(
            "Найдены дублирующиеся столбцы при нормализации PWM полей: %s. Оставляем первое вхождение.",
            duplicated,
        )
        result = result.loc[:, ~result.columns.duplicated(keep='first')].copy()
    
    # Маппинг для обратной совместимости
    pwm_mapping = {
        # Старые имена ArduPilot -> Новые имена KlinLog
        "PWM_AILERON": "roll_pwm",
        "PWM_ELEVATOR": "pitch_pwm",
        "PWM_RUDDER": "yaw_pwm",
        # RC команды -> PWM выходы (приблизительно)
        "RC_ROLL": "roll_pwm",
        "RC_PITCH": "pitch_pwm",
        "RC_YAW": "yaw_pwm",
        # Дополнительные маппинги
        "pwm_roll": "roll_pwm",
        "pwm_pitch": "pitch_pwm",
        "pwm_yaw": "yaw_pwm",
        "pwm_throttle": "gas_pwm"
    }
    
    for old_name, new_name in pwm_mapping.items():
        if old_name not in result.columns or new_name in result.columns:
            continue
        source = result.loc[:, old_name]
        if isinstance(source, pd.DataFrame):
            logger.warning(
                "Источник PWM-поля %s содержит дублированные столбцы, используем первое вхождение",
                old_name,
            )
            source = source.iloc[:, 0]
        result[new_name] = source
        logger.debug(f"Применен маппинг PWM: {old_name} -> {new_name}")
    
    return result


def add_missing_tracking_fields(df: pd.DataFrame) -> pd.DataFrame:
    """
    Добавление недостающих полей для трекинга и ошибок (уровни L4, L6).
    
    Создаёт поля:
    - tracker_offset_x_deg, tracker_offset_y_deg (алиасы tracker_offset_x, tracker_offset_y)
    - trs_status (алиас trs_state)
    - error_yaw_raw, error_pitch_raw (разница target_angle - actual)
    - tracking_error_roll, tracking_error_pitch, tracking_error_yaw (алиасы balance_error_*)
    - forcing_integral, forcing_proportional, forcing_derivative (алиасы forcing_sum, forcing_prop, forcing_diff)
    - forcing_feedforward (нули)
    
    Args:
        df: DataFrame с данными
        
    Returns:
        DataFrame с добавленными полями
    """
    result = df.copy()
    
    # Алиасы для трекинга
    if 'tracker_offset_x' in result.columns and 'tracker_offset_x_deg' not in result.columns:
        result['tracker_offset_x_deg'] = result['tracker_offset_x']
    if 'tracker_offset_y' in result.columns and 'tracker_offset_y_deg' not in result.columns:
        result['tracker_offset_y_deg'] = result['tracker_offset_y']
    
    if 'trs_state' in result.columns and 'trs_status' not in result.columns:
        result['trs_status'] = result['trs_state']
    
    # Вычисление сырых ошибок
    if 'target_angle_yaw' in result.columns:
        if 'sbgc_actual_yaw' in result.columns:
            result['error_yaw_raw'] = result['target_angle_yaw'] - result['sbgc_actual_yaw']
        elif 'imu_angle_yaw' in result.columns:
            result['error_yaw_raw'] = result['target_angle_yaw'] - result['imu_angle_yaw']
    
    if 'target_angle_pitch' in result.columns:
        if 'sbgc_actual_pitch' in result.columns:
            result['error_pitch_raw'] = result['target_angle_pitch'] - result['sbgc_actual_pitch']
        elif 'imu_angle_pitch' in result.columns:
            result['error_pitch_raw'] = result['target_angle_pitch'] - result['imu_angle_pitch']
    
    # Алиасы для ошибок трекинга (уровень L6)
    if 'balance_error_roll' in result.columns and 'tracking_error_roll' not in result.columns:
        result['tracking_error_roll'] = result['balance_error_roll']
    if 'balance_error_pitch' in result.columns and 'tracking_error_pitch' not in result.columns:
        result['tracking_error_pitch'] = result['balance_error_pitch']
    if 'balance_error_yaw' in result.columns and 'tracking_error_yaw' not in result.columns:
        result['tracking_error_yaw'] = result['balance_error_yaw']
    
    # Алиасы для форсинга (уровень L5)
    if 'forcing_sum' in result.columns and 'forcing_integral' not in result.columns:
        result['forcing_integral'] = result['forcing_sum']
    if 'forcing_prop' in result.columns and 'forcing_proportional' not in result.columns:
        result['forcing_proportional'] = result['forcing_prop']
    if 'forcing_diff' in result.columns and 'forcing_derivative' not in result.columns:
        result['forcing_derivative'] = result['forcing_diff']
    
    # forcing_feedforward (нули)
    if 'forcing_feedforward' not in result.columns:
        result['forcing_feedforward'] = 0.0
    
    logger.info("Добавлены недостающие поля трекинга и форсинга")
    return result


def calculate_missing_fields(
    df: pd.DataFrame,
    calculate_correlation: bool = True,
    calculate_los_rate: bool = True,
    calculate_tracking: bool = True,
    fill_ballistic: bool = False,
    calculate_forcing: bool = True,
    add_tracking_fields: bool = True
) -> pd.DataFrame:
    """
    Комплексное вычисление недостающих полей.
    
    Args:
        df: DataFrame с данными
        calculate_correlation: Вычислять tracking_correlation_score
        calculate_los_rate: Вычислять los_rate
        calculate_tracking: Вычислять tracking_detected
        fill_ballistic: Заполнять поля баллистической коррекции
        calculate_forcing: Вычислять поля форсинга (forcing_total, forcing_ratio_yaw, forcing_ratio_pitch)
        add_tracking_fields: Добавлять недостающие поля трекинга (уровни L4, L6)
        
    Returns:
        DataFrame с вычисленными полями
    """
    result = df.copy()
    if result.columns.duplicated().any():
        duplicated = list(result.columns[result.columns.duplicated()].unique())
        logger.warning(
            "Найдены дублирующиеся столбцы перед расчётом недостающих полей: %s. Оставляем первое вхождение.",
            duplicated,
        )
        result = result.loc[:, ~result.columns.duplicated(keep='first')].copy()
    
    # Нормализация имен полей PWM
    result = normalize_pwm_field_names(result)
    
    # Добавление недостающих полей трекинга
    if add_tracking_fields:
        result = add_missing_tracking_fields(result)
    
    # Вычисление tracking_correlation_score
    if calculate_correlation and 'tracking_correlation_score' not in result.columns:
        result['tracking_correlation_score'] = calculate_tracking_correlation_score(result)
    
    # Вычисление los_rate
    if calculate_los_rate and 'los_rate' not in result.columns:
        result['los_rate'] = compute_los_rate(result)
    
    # Вычисление tracking_detected
    if calculate_tracking and 'tracking_detected' not in result.columns:
        result['tracking_detected'] = calculate_tracking_detected(result)
    
    # Вычисление полей форсинга
    if calculate_forcing:
        # forcing_total
        if 'forcing_total' not in result.columns:
            forcing_total = calculate_forcing_total(result)
            if not forcing_total.isna().all():
                result['forcing_total'] = forcing_total
                logger.info("Добавлено поле forcing_total")
        
        # forcing_ratio_yaw
        if 'forcing_ratio_yaw' not in result.columns:
            ratio_yaw = calculate_forcing_ratio(result, axis='yaw')
            if not ratio_yaw.isna().all():
                result['forcing_ratio_yaw'] = ratio_yaw
                logger.info("Добавлено поле forcing_ratio_yaw")
        
        # forcing_ratio_pitch
        if 'forcing_ratio_pitch' not in result.columns:
            ratio_pitch = calculate_forcing_ratio(result, axis='pitch')
            if not ratio_pitch.isna().all():
                result['forcing_ratio_pitch'] = ratio_pitch
                logger.info("Добавлено поле forcing_ratio_pitch")
    
    # Заполнение полей баллистической коррекции
    if fill_ballistic:
        result = fill_missing_ballistic_fields(result)
    
    return result


# Утилитарные функции для анализаторов
def get_available_pwm_fields(df: pd.DataFrame) -> List[str]:
    """
    Получение списка доступных полей PWM.
    
    Args:
        df: DataFrame с данными
        
    Returns:
        Список доступных имен полей PWM
    """
    # Основные поля PWM в KlinLog
    pwm_fields = ["roll_pwm", "pitch_pwm", "yaw_pwm", "gas_pwm"]
    
    # Также проверяем RC команды
    rc_fields = ["RC_ROLL", "RC_PITCH", "RC_YAW", "RC_CMD"]
    
    available = []
    for field in pwm_fields + rc_fields:
        if field in df.columns:
            available.append(field)
    
    logger.debug(f"Доступные поля PWM: {available}")
    return available