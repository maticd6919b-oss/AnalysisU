"""
Класс для проверки отдельных полей данных.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Any
from scipy import stats


class FieldValidator:
    """Валидатор отдельных полей данных."""
    
    def __init__(
        self,
        zero_threshold: float = 1e-10,
        outlier_zscore: float = 3.0,
        missing_threshold: float = 0.3,
        value_ranges: Dict[str, Tuple[float, float]] = None,
        base_validator: Any = None
    ):
        """
        Инициализация валидатора полей.
        
        Args:
            zero_threshold: Порог для определения нулевых значений.
            outlier_zscore: Z-score для определения выбросов.
            missing_threshold: Допустимая доля пропущенных значений.
            value_ranges: Словарь с допустимыми диапазонами значений.
            base_validator: Экземпляр BaseValidator для доступа к спискам полей.
        """
        self.zero_threshold = zero_threshold
        self.outlier_zscore = outlier_zscore
        self.missing_threshold = missing_threshold
        self.value_ranges = value_ranges or {}
        self.base = base_validator
    
    def validate_field(self, df: pd.DataFrame, field: str) -> List[Dict[str, Any]]:
        """Проверка отдельного поля на различные проблемы."""
        issues = []
        
        # Проверка на пропущенные значения
        missing_ratio = self._get_missing_ratio_with_message_id(df, field)
        
        # Для полей KlinLog используем увеличенный порог
        if field in self.base._klinlog_partial_fields:
            klinlog_threshold = 0.98
            if missing_ratio > klinlog_threshold:
                issues.append({
                    'type': 'high_missing_klinlog',
                    'field': field,
                    'severity': 'low',
                    'message': f"Высокая доля пропущенных значений для поля KlinLog: {missing_ratio*100:.1f}%",
                    'value': missing_ratio,
                    'threshold': klinlog_threshold,
                })
        elif missing_ratio > self.missing_threshold:
            issues.append({
                'type': 'high_missing',
                'field': field,
                'severity': 'high' if missing_ratio > 0.5 else 'medium',
                'message': f"Высокая доля пропущенных значений: {missing_ratio*100:.1f}%",
                'value': missing_ratio,
                'threshold': self.missing_threshold,
            })
        
        # Удаляем NaN для дальнейших проверок
        series = df[field].dropna()
        if series.empty:
            return issues
        
        # Проверка на нулевые значения (для числовых полей)
        if pd.api.types.is_numeric_dtype(series):
            zero_count = (np.abs(series) < self.zero_threshold).sum()
            zero_ratio = zero_count / len(series)
            
            # Для полей KlinLog используем более высокий порог
            if field in self.base._klinlog_partial_fields:
                klinlog_zero_threshold = 0.98
                if zero_ratio > klinlog_zero_threshold:
                    issues.append({
                        'type': 'high_zero_values_klinlog',
                        'field': field,
                        'severity': 'low',
                        'message': f"Высокая доля нулевых значений для поля KlinLog: {zero_ratio*100:.1f}%",
                        'value': zero_ratio,
                        'threshold': klinlog_zero_threshold,
                    })
            elif (field in self.base._critical_fields and zero_ratio > 0.1):
                # Для критических полей (не KlinLog) нулевые значения могут быть проблемой
                issues.append({
                    'type': 'high_zero_values',
                    'field': field,
                    'severity': 'medium',
                    'message': f"Высокая доля нулевых значений: {zero_ratio*100:.1f}%",
                    'value': zero_ratio,
                    'threshold': 0.1,
                })
            
            # Проверка на выбросы (Z-score метод)
            try:
                if len(series) > 1 and float(series.std(ddof=0)) > 0.0:
                    z_scores = np.abs(stats.zscore(series, nan_policy='omit'))
                    outlier_mask = z_scores > self.outlier_zscore
                    outlier_ratio = outlier_mask.sum() / len(series)
                    
                    # Для полей KlinLog используем более высокий порог (10%)
                    if field in self.base._klinlog_partial_fields:
                        outlier_threshold = 0.10
                    else:
                        outlier_threshold = 0.05
                    
                    if outlier_ratio > outlier_threshold:
                        issues.append({
                            'type': 'high_outliers',
                            'field': field,
                            'severity': 'medium',
                            'message': f"Высокая доля выбросов: {outlier_ratio*100:.1f}%",
                            'value': outlier_ratio,
                            'threshold': outlier_threshold,
                        })
            except Exception:
                pass  # Игнорируем ошибки вычисления Z-score
            
            # Проверка диапазона значений
            min_val = series.min()
            max_val = series.max()
            
            # Для полей KlinLog игнорируем проверку диапазонов, так как значения в миллиградусах
            # и могут быть преобразованы позже
            is_klinlog_field = field in self.base._klinlog_partial_fields
            
            if not is_klinlog_field:
                # Проверяем стандартные диапазоны только для не-KlinLog полей
                if field in self.base._default_ranges:
                    expected_min, expected_max = self.base._default_ranges[field]
                    if min_val < expected_min or max_val > expected_max:
                        issues.append({
                            'type': 'value_out_of_range',
                            'field': field,
                            'severity': 'medium',
                            'message': f"Значения вне ожидаемого диапазона: [{min_val:.2f}, {max_val:.2f}] "
                                      f"(ожидается [{expected_min}, {expected_max}])",
                            'value': (min_val, max_val),
                            'expected': (expected_min, expected_max),
                        })
                
                # Проверяем пользовательские диапазоны
                if field in self.value_ranges:
                    expected_min, expected_max = self.value_ranges[field]
                    if min_val < expected_min or max_val > expected_max:
                        issues.append({
                            'type': 'value_out_of_custom_range',
                            'field': field,
                            'severity': 'high',
                            'message': f"Значения вне пользовательского диапазона: [{min_val:.2f}, {max_val:.2f}]",
                            'value': (min_val, max_val),
                            'expected': (expected_min, expected_max),
                        })
            else:
                # Для полей KlinLog логируем значения, но не создаём проблему
                self.base.logger.debug(f"Поле KlinLog {field}: диапазон [{min_val:.2f}, {max_val:.2f}], проверка диапазона пропущена")
        
        # Проверка на постоянное значение (малая дисперсия)
        if pd.api.types.is_numeric_dtype(series) and len(series) > 1:
            variance = series.var()
            if variance < 1e-10:
                # Исключаем поля, которым разрешено иметь постоянные значения
                if field not in self.base._allowed_constant_fields:
                    issues.append({
                        'type': 'constant_value',
                        'field': field,
                        'severity': 'low',
                        'message': "Поле имеет постоянное значение (нулевая дисперсия)",
                        'value': variance,
                    })
        
        return issues
    
    def _get_missing_ratio_with_message_id(self, df: pd.DataFrame, field: str) -> float:
        """
        Вычисление доли пропущенных значений с учётом message_id.
        
        Если включена опция ignore_klinlog_partial и поле принадлежит к _klinlog_partial_fields,
        то проверяем пропуски только в тех типах сообщений, где поле должно присутствовать.
        """
        if not self.base.ignore_klinlog_partial or field not in self.base._klinlog_partial_fields:
            # Стандартный расчёт
            return df[field].isnull().mean()
        
        # Если есть поле message_id, анализируем пропуски по типам сообщений
        if self.base.message_id_field in df.columns:
            # Определяем типы сообщений, где поле присутствует (не NaN)
            present_mask = df[field].notna()
            if present_mask.any():
                # Находим message_id, где поле присутствует
                present_ids = df.loc[present_mask, self.base.message_id_field].unique()
                # Фильтруем только эти типы сообщений
                filtered_df = df[df[self.base.message_id_field].isin(present_ids)]
                if len(filtered_df) > 0:
                    return filtered_df[field].isnull().mean()
        
        # Если не удалось определить, возвращаем общий ratio
        return df[field].isnull().mean()