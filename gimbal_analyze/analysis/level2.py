"""
Уровень 2: Анализ управления (PWM, стабильность управления).
Анализирует качество управления через PWM сигналы, насыщение, джиттер и стабильность.
Обновлённая версия в соответствии с методикой KLIN v1.3.
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Any, Union, Optional
import logging

from gimbal_analyze.analysis.base_analyzer import BaseAnalyzer, LevelResult, MetricResult
from gimbal_analyze.analysis.calculations import get_available_pwm_fields, normalize_pwm_field_names
from gimbal_analyze.analysis.metric_engine import MetricEngine
from gimbal_analyze.preprocessing.angular_jump_corrector import AngularJumpCorrector

logger = logging.getLogger(__name__)


class Level2ControlAnalyzer(BaseAnalyzer):
    """Анализатор уровня 2: Управление (PWM)."""
    
    def __init__(self, paradigm: str = "attack", confidence_calculator=None):
        """
        Инициализация анализатора уровня 2.
        
        Args:
            paradigm: Парадигма анализа ("tracking" или "attack")
            confidence_calculator: Экземпляр ConfidenceCalculator для вычисления доверенности
        """
        super().__init__(level=2, name="Управление (PWM)", paradigm=paradigm, confidence_calculator=confidence_calculator)

        # Declarative-слой используется точечно для переноса безопасных L2-метрик в MetricEngine
        # без разрушения legacy-ветки уровня 2.
        self.metric_engine = MetricEngine()

        # Корректор углов нужен для устойчивой работы с производными и ошибками,
        # когда в данных присутствуют wrapped / periodic angle-like сигналы.
        self._angular_jump_corrector = AngularJumpCorrector()
        self.angular_corrector = self._angular_jump_corrector
        
        # Поля PWM для анализа (корректные имена из KlinLog)
        # Основные поля: roll_pwm, pitch_pwm, yaw_pwm, gas_pwm
        self.pwm_fields = ["roll_pwm", "pitch_pwm", "yaw_pwm", "gas_pwm"]
        # Альтернативные имена для обратной совместимости со старыми версиями
        self.pwm_alt_fields = {
            "pwm_roll": "roll_pwm",
            "pwm_pitch": "pitch_pwm",
            "pwm_yaw": "yaw_pwm",
            "pwm_throttle": "gas_pwm",
            "PWM_AILERON": "roll_pwm",
            "PWM_ELEVATOR": "pitch_pwm",
            "PWM_RUDDER": "yaw_pwm",
            "RC_ROLL": "roll_pwm",  # RC команды могут использоваться как альтернатива
            "RC_PITCH": "pitch_pwm",
            "RC_YAW": "yaw_pwm",
            "RC_CMD": "gas_pwm"
        }
        self.pwm_limits = {
            "min": 1000,  # минимальное значение PWM (микросекунды)
            "max": 2000,  # максимальное значение PWM
            "neutral": 1500  # нейтральное положение
        }
        # Специальные пределы для gas_pwm (ШИМ двигателя БПЛА)
        self.gas_pwm_limits = {
            "min": 1000,
            "max": 2000,
            "neutral": 1500
        }
    
    def analyze(self, data: Union[pd.DataFrame, Dict[str, Any]]) -> LevelResult:
        """
        Выполнение анализа уровня 2.
        
        Args:
            data: DataFrame с данными, должен содержать поля PWM
            
        Returns:
            LevelResult: Результат анализа уровня
        """
        logger.info("Запуск анализа уровня 2 (Управление)")
        
        # Преобразуем данные в DataFrame если нужно
        if isinstance(data, dict):
            df = pd.DataFrame(data)
        else:
            df = data.copy()
        
        # Нормализуем имена полей PWM для совместимости
        df = normalize_pwm_field_names(df)
        
        # Сначала приводим угловые/углеподобные ряды к circular-aware виду,
        # а уже потом ищем PWM-поля и считаем производные метрики.
        df = self._normalize_angle_like_fields(df)
        
        # Получаем доступные поля PWM (используем функцию из calculations.py)
        available_pwm_fields = get_available_pwm_fields(df)
        
        if not available_pwm_fields:
            logger.warning("Отсутствуют поля PWM для анализа уровня 2")
            # Проверяем наличие RC команд как альтернативы
            rc_fields = ["RC_ROLL", "RC_PITCH", "RC_YAW", "RC_CMD"]
            available_rc_fields = [f for f in rc_fields if f in df.columns]
            if available_rc_fields:
                logger.info(f"Используем RC команды как альтернативу PWM: {available_rc_fields}")
                # Копируем RC команды в соответствующие PWM поля для анализа
                rc_to_pwm = {
                    "RC_ROLL": "roll_pwm",
                    "RC_PITCH": "pitch_pwm",
                    "RC_YAW": "yaw_pwm",
                    "RC_CMD": "gas_pwm"
                }
                for rc_field, pwm_field in rc_to_pwm.items():
                    if rc_field in df.columns and pwm_field not in df.columns:
                        df[pwm_field] = df[rc_field]
                        available_pwm_fields.append(pwm_field)
                        logger.debug(f"Используем {rc_field} как {pwm_field} для анализа")
            
            if not available_pwm_fields:
                return self.create_level_result([])
        
        # Вычисляем метрики
        metrics = []
        
        # 1. Насыщение PWM
        saturation_metrics = self._analyze_pwm_saturation(df, available_pwm_fields)
        metrics.extend(saturation_metrics)
        
        # 2. Джиттер PWM
        jitter_metrics = self._analyze_pwm_jitter(df, available_pwm_fields)
        metrics.extend(jitter_metrics)
        
        # 3. Стабильность управления
        stability_metrics = self._analyze_control_stability(df, available_pwm_fields)
        metrics.extend(stability_metrics)
        
        # 4. Динамика PWM
        dynamics_metrics = self._analyze_pwm_dynamics(df, available_pwm_fields)
        metrics.extend(dynamics_metrics)
        
        # 5. Точечный перенос декларативных L2-метрик в runtime path.
        metrics.extend(self._append_declarative_metrics(df, metrics))

        # Создаём результат уровня с доверенностью
        return self.create_level_result(metrics, data=df)
    
    def _prepare_angle_series(self, series: pd.Series) -> pd.Series:
        """
        Circular-aware preprocessing для угловых серий.

        Обычный std()/diff() на циклических углах даёт ложные пики на wrap-around.
        Поэтому перед расчётом метрик нужно приводить углы к непрерывной траектории.
        """
        if isinstance(series, pd.DataFrame):
            if series.shape[1] == 0:
                return pd.Series(dtype=float)
            series = series.iloc[:, 0]

        numeric = pd.to_numeric(series, errors='coerce').astype(float).dropna()
        if numeric.empty:
            return numeric

        try:
            return self._angular_jump_corrector.unwrap_series(numeric)
        except Exception as exc:
            logger.debug("Не удалось применить unwrap_series в L2, fallback на principal-angle: %s", exc)
            return ((numeric + 180.0) % 360.0) - 180.0

    def _circular_residual_series(self, left: pd.Series, right: pd.Series) -> pd.Series:
        """Возвращает signed residual между двумя уже нормализованными рядами."""
        aligned = pd.concat([left, right], axis=1).dropna()
        if aligned.empty:
            return pd.Series(dtype=float)

        residual = aligned.iloc[:, 0] - aligned.iloc[:, 1]
        residual.name = f"{getattr(left, 'name', 'left')}_minus_{getattr(right, 'name', 'right')}"
        return residual

    def _angle_residual(self, target: pd.Series, actual: pd.Series) -> pd.Series:
        """Возвращает круговую ошибку между target и actual в непрерывном виде."""
        target_u = self._prepare_angle_series(target)
        actual_u = self._prepare_angle_series(actual)
        return self._circular_residual_series(target_u, actual_u)

    def _control_error_series(self, series: pd.Series) -> pd.Series:
        """Нормализует ошибки управления и трекинга перед расчётом корреляций."""
        return self._prepare_angle_series(series)

    def _normalize_angle_like_fields(self, data: pd.DataFrame) -> pd.DataFrame:
        """Нормализует угловые и углеподобные поля перед вычислением метрик.

        Для PWM-уровня это в первую очередь защита от wrap-around в альтернативных
        ошибках/сигналах, которые могут попасть в анализ динамики и корреляции.
        Метод не меняет обычные PWM-каналы, а только делает угловые ряды
        согласованными для статистических расчётов.
        """
        df = data.copy()
        angle_candidates = [
            col for col in df.columns
            if any(token in col.lower() for token in ('angle', 'yaw', 'pitch', 'roll', 'error'))
        ]
        if not angle_candidates:
            return df

        for col in angle_candidates:
            df[col] = self._control_error_series(df[col])
        return df

    def _append_declarative_metrics(self, data: pd.DataFrame, existing_metrics: List[MetricResult]) -> List[MetricResult]:
        """Добавляет точечно вычисленные declarative-метрики из MetricEngine.

        На этом этапе переносим только безопасные кандидаты уровня L2,
        которые уже описаны в YAML и не требуют дополнительной доменной логики.
        """
        influence_error = pd.Series(dtype=float)
        for candidate in (
            'target_angle_yaw', 'target_angle_pitch', 'target_angle_roll',
            'tracking_error_yaw', 'tracking_error_pitch', 'tracking_error_roll',
            'error_yaw_raw', 'error_pitch_raw', 'error_roll_raw',
        ):
            if candidate in data.columns:
                influence_error = self._control_error_series(data[candidate])
                break

        candidate_metrics = [
            ('l2_tracking_error_pitch', 'target_angle_pitch'),
            ('l2_tracking_error_yaw', 'target_angle_yaw'),
            ('l2_tracking_error_combined', 'target_angle_pitch'),
            ('l2_control_error_roll', 'target_angle_roll'),
            ('l2_control_error_pitch', 'target_angle_pitch'),
            ('l2_control_error_yaw', 'target_angle_yaw'),
            ('l2_pwm_saturation_mean', 'roll_pwm'),
            ('l2_pwm_jitter_mean', 'roll_pwm'),
            ('l2_control_stability_overall', 'roll_pwm'),
            ('l2_pwm_error_correlation_roll', 'roll_pwm'),
            ('l2_pwm_error_correlation_pitch', 'pitch_pwm'),
            ('l2_pwm_error_correlation_yaw', 'yaw_pwm'),
            ('l2_pwm_error_correlation_gas', 'gas_pwm'),
        ]
        # l2_pwm_saturation_*, l2_pwm_jitter_*, l2_pwm_stability_* per-axis metrics
        # are produced by hardcoded _analyze_pwm_saturation/jitter/control_stability
        # methods and should not be duplicated in MetricEngine until those methods
        # are removed (Phase F unification).
        return self.metric_engine.append_declarative_metric_results(
            data,
            existing_metrics,
            candidate_metrics,
            variables={'influence_error': influence_error},
        )

    def _analyze_pwm_saturation(self, data: pd.DataFrame, pwm_fields: List[str]) -> List[MetricResult]:
        """Анализ насыщения PWM сигналов."""
        metrics = []
        
        # Пороги насыщения (близко к пределам)
        saturation_threshold = 50  # микросекунды от предела
        
        total_saturation_ratio = 0.0
        field_count = 0
        
        for field in pwm_fields:
            if field not in data.columns:
                continue
                
            pwm_values = data[field].dropna()
            if len(pwm_values) == 0:
                continue
            
            # Выбираем пределы в зависимости от поля
            if field == "gas_pwm":
                pwm_limits = self.gas_pwm_limits
                field_display_name = "gas_pwm (ШИМ двигателя БПЛА)"
            else:
                pwm_limits = self.pwm_limits
                field_display_name = field
            
            min_saturation = pwm_limits["min"] + saturation_threshold
            max_saturation = pwm_limits["max"] - saturation_threshold
            
            # Определяем насыщение (близко к пределам)
            saturated = (pwm_values <= min_saturation) | (pwm_values >= max_saturation)
            saturation_ratio = float(np.mean(saturated))
            
            metrics.append(
                MetricResult(
                    name=f"Насыщение {field_display_name}",
                    metric_id=f"l2_pwm_saturation_{field.replace('_pwm','')}",
                    value=saturation_ratio,
                    threshold=self.thresholds.get("pwm_saturation_max", 0.05),
                    passed=saturation_ratio <= self.thresholds.get("pwm_saturation_max", 0.05),
                    unit="",
                    description=f"Доля времени в насыщении для {field_display_name}"
                )
            )
            
            total_saturation_ratio += saturation_ratio
            field_count += 1
        
        # Среднее насыщение по всем каналам
        return metrics
    
    def _analyze_pwm_jitter(self, data: pd.DataFrame, pwm_fields: List[str]) -> List[MetricResult]:
        """Анализ джиттера (быстрых колебаний) PWM сигналов."""
        metrics = []
        
        total_jitter = 0.0
        field_count = 0
        
        for field in pwm_fields:
            if field not in data.columns:
                continue
                
            pwm_values = data[field].dropna()
            if len(pwm_values) < 10:
                continue
            
            # Вычисляем производную (разность между соседними значениями)
            if 'timestamp' in data.columns:
                aligned = data[[field, 'timestamp']].dropna()
                if len(aligned) >= 2:
                    pwm_aligned = aligned[field].astype(float)
                    timestamps = aligned['timestamp'].astype(float)
                    dt = np.diff(timestamps.values)
                    dpwm = np.diff(pwm_aligned.values)
                    min_len = min(len(dpwm), len(dt))
                    if min_len > 0:
                        dpwm_slice = dpwm[:min_len]
                        dt_slice = dt[:min_len]
                        valid = (dt_slice > 0) & np.isfinite(dt_slice)
                        if np.any(valid):
                            with np.errstate(divide='ignore', invalid='ignore'):
                                deriv = dpwm_slice[valid] / dt_slice[valid]
                            deriv = deriv[np.isfinite(deriv)]
                            if len(deriv) > 0:
                                jitter = float(np.std(deriv))  # СКО производной как мера джиттера
                            else:
                                jitter = 0.0
                        else:
                            jitter = 0.0
                    else:
                        jitter = 0.0
                else:
                    jitter = 0.0
            else:
                # Простая разность без учёта времени
                dpwm = np.diff(pwm_values.values)
                jitter = float(np.std(dpwm)) if len(dpwm) > 0 else 0.0
            
            metrics.append(
                MetricResult(
                    name=f"Джиттер {field}",
                    metric_id=f"l2_pwm_jitter_{field.replace('_pwm','')}",
                    value=jitter,
                    threshold=self.thresholds.get("pwm_jitter_max", 10.0),
                    passed=jitter <= self.thresholds.get("pwm_jitter_max", 10.0),
                    unit="мкс/с",
                    description=f"СКО производной PWM для {field} (мера джиттера)",
                    score_metric=False,
                )
            )
            
            total_jitter += jitter
            field_count += 1
        
        # Средний джиттер по всем каналам
        return metrics
    
    def _analyze_control_stability(self, data: pd.DataFrame, pwm_fields: List[str]) -> List[MetricResult]:
        """Анализ стабильности управления."""
        metrics = []
        
        # Используем скользящее окно для оценки стабильности
        window_size = 50
        
        for field in pwm_fields:
            if field not in data.columns:
                continue
                
            pwm_values = data[field].dropna()
            if len(pwm_values) < window_size * 2:
                continue
            
            # Вычисляем скользящее стандартное отклонение
            rolling_std = pwm_values.rolling(window=window_size, min_periods=window_size//2).std()
            rolling_std = rolling_std.dropna()
            
            if len(rolling_std) == 0:
                continue
            
            # Мера стабильности: среднее скользящее СКО
            avg_rolling_std = float(rolling_std.mean())
            
            metrics.append(
                MetricResult(
                    name=f"Стабильность {field}",
                    metric_id=f"l2_pwm_stability_{field.replace('_pwm','')}",
                    value=avg_rolling_std,
                    threshold=self.thresholds.get("control_stability_max", 100.0),
                    passed=avg_rolling_std <= self.thresholds.get("control_stability_max", 100.0),
                    unit="мкс",
                    description=f"Среднее скользящее СКО для {field} (мера стабильности)"
                )
            )
        
        # Общая стабильность по всем каналам
        return metrics
    
    def _analyze_pwm_dynamics(self, data: pd.DataFrame, pwm_fields: List[str]) -> List[MetricResult]:
        """Анализ динамики PWM (способность быстро реагировать)."""
        metrics = []
        
        # Для оценки динамики используем корреляцию между PWM и ошибкой слежения
        # Используем исправленные поля ошибок слежения из KlinLogAdapterV2
        error_fields = [
            "target_angle_yaw", "target_angle_pitch", "target_angle_roll",  # Прямые ошибки слежения
            "tracking_error_yaw", "tracking_error_pitch", "tracking_error_roll",  # Рассчитанные ошибки
            "error_yaw_raw", "error_pitch_raw", "error_roll_raw"  # Сырые ошибки
        ]
        
        # Находим доступные поля ошибок
        available_error_fields = [f for f in error_fields if f in data.columns]
        
        if available_error_fields:
            return []
        
        # Если нет данных об ошибке, оцениваем динамику по спектральным характеристикам
        elif 'timestamp' in data.columns:
            for field in pwm_fields:
                if field not in data.columns:
                    continue
                    
                pwm_values = data[field].dropna()
                if len(pwm_values) < 100:
                    continue
                
                try:
                    from scipy import signal
                    
                    # Оцениваем частотную характеристику
                    timestamps = data['timestamp'].dropna()
                    if len(timestamps) >= len(pwm_values):
                        fs = 1.0 / np.mean(np.diff(timestamps[:len(pwm_values)]))
                        if fs > 0:
                            # Вычисляем спектральную плотность мощности
                            f, Pxx = signal.welch(pwm_values, fs=fs, nperseg=min(256, len(pwm_values)//4))
                            
                            # Находим частоту с максимальной энергией
                            max_freq_idx = np.argmax(Pxx)
                            max_freq = f[max_freq_idx]
                            
                            # Динамика оценивается по доминирующей частоте
                            # Высокая частота = хорошая динамика
                            dynamics_score = min(1.0, max_freq / 10.0)  # нормализуем к 10 Гц
                            
                            # Определяем отображаемое имя поля
                            if field == "gas_pwm":
                                field_display_name = "gas_pwm (ШИМ двигателя БПЛА)"
                            else:
                                field_display_name = field
                            
                            metrics.append(
                                MetricResult(
                                    name=f"Динамика {field_display_name}",
                                    metric_id=f"l2_pwm_dynamics_{field.replace('_pwm','')}",
                                    value=dynamics_score,
                                    threshold=self.thresholds.get("pwm_dynamics_min", 0.7),
                                    passed=dynamics_score >= self.thresholds.get("pwm_dynamics_min", 0.7),
                                    unit="",
                                    description=f"Оценка динамики PWM {field_display_name} по доминирующей частоте ({max_freq:.1f} Гц)"
                                )
                            )
                except ImportError:
                    logger.warning("scipy не установлен, пропускаем анализ динамики по спектру")
                except Exception as e:
                    logger.warning(f"Ошибка анализа динамики PWM: {e}")
        
        return metrics
    
    def generate_detailed_report(self, result: LevelResult) -> str:
        """Генерация детального текстового отчёта по результатам анализа."""
        report_lines = []
        
        report_lines.append("=" * 80)
        report_lines.append("ОТЧЁТ УРОВНЯ 2: АНАЛИЗ УПРАВЛЕНИЯ (PWM)")
        report_lines.append(f"Парадигма: {self.paradigm}")
        report_lines.append(f"Общий скор: {result.overall_score:.2%}")
        report_lines.append(f"Статус: {'ПРОЙДЕНО' if result.passed else 'НЕ ПРОЙДЕНО'}")
        
        # Добавляем информацию о доверенности уровня
        if result.confidence:
            conf = result.confidence
            report_lines.append(f"Доверенность уровня: {conf.confidence_level.value.upper()} ({conf.numeric_confidence:.1%})")
        
        # Информация об используемых полях PWM
        report_lines.append(f"Ожидаемые поля PWM: {', '.join(self.pwm_fields)}")
        report_lines.append("Примечание: поля автоматически нормализуются через calculations.py")
        report_lines.append("=" * 80)
        
        # Группируем метрики по категориям
        categories = {
            "Насыщение PWM": [],
            "Джиттер PWM": [],
            "Стабильность управления": [],
            "Динамика PWM": []
        }
        
        for metric in result.metrics:
            name = metric.name.lower()
            if "насыщение" in name:
                categories["Насыщение PWM"].append(metric)
            elif "джиттер" in name:
                categories["Джиттер PWM"].append(metric)
            elif "стабильность" in name:
                categories["Стабильность управления"].append(metric)
            elif "динамика" in name or "корреляция" in name:
                categories["Динамика PWM"].append(metric)
            else:
                categories["Насыщение PWM"].append(metric)  # по умолчанию
        
        # Выводим метрики по категориям
        for category_name, category_metrics in categories.items():
            if not category_metrics:
                continue
                
            report_lines.append(f"\n{category_name.upper()}:")
            report_lines.append("-" * 40)
            
            for metric in category_metrics:
                status = "✅" if metric.passed else "❌"
                confidence_info = ""
                if metric.confidence:
                    confidence_info = f" [доверенность: {metric.confidence.confidence_level.value}]"
                report_lines.append(
                    f"  {status} {metric.name}: {metric.value:.4f} {metric.unit} "
                    f"(порог: {metric.threshold:.4f}){confidence_info}"
                )
                if metric.description:
                    report_lines.append(f"     {metric.description}")
        
        # Сводка
        report_lines.append("\n" + "=" * 80)
        report_lines.append("СВОДКА:")
        passed_count = sum(1 for m in result.metrics if m.passed)
        total_count = len(result.metrics)
        report_lines.append(f"  Пройдено метрик: {passed_count}/{total_count} ({passed_count/total_count:.1%})")
        report_lines.append(f"  Общий скор уровня: {result.overall_score:.2%}")
        
        # Информация о доверенности
        if result.confidence:
            conf = result.confidence
            report_lines.append(f"  Доверенность уровня: {conf.confidence_level.value.upper()} ({conf.numeric_confidence:.1%})")
            if conf.missing_fields:
                report_lines.append(f"  Отсутствующие поля: {', '.join(conf.missing_fields[:3])}")
                if len(conf.missing_fields) > 3:
                    report_lines.append(f"    ... и ещё {len(conf.missing_fields) - 3} полей")
        
        # Специальная информация об обновлённых полях
        report_lines.append("\n" + "=" * 80)
        report_lines.append("ИНФОРМАЦИЯ О ПОЛЯХ PWM:")
        report_lines.append("-" * 40)
        report_lines.append("  • Используются корректные имена полей из KlinLog формата")
        report_lines.append("  • roll_pwm, pitch_pwm, yaw_pwm - выходы ШИМ на каналы управления подвесом")
        report_lines.append("  • gas_pwm - ШИМ двигателя БПЛА (дополнительный канал)")
        report_lines.append("  • RC_ROLL, RC_PITCH, RC_YAW, RC_CMD - команды от пульта (не PWM выходы)")
        report_lines.append("  • Поддержка обратной совместимости со старыми именами полей")
        report_lines.append("  • Автоматическое вычисление недостающих полей через calculations.py")
        
        if result.passed:
            report_lines.append("\n  ✅ Уровень 2 пройден успешно")
        else:
            report_lines.append("\n  ❌ Уровень 2 не пройден")
            
            # Рекомендации по улучшению
            failed_metrics = [m for m in result.metrics if not m.passed]
            if failed_metrics:
                report_lines.append("\n  РЕКОМЕНДАЦИИ ПО УЛУЧШЕНИЮ:")
                for metric in failed_metrics[:3]:  # первые 3 самые важные
                    report_lines.append(f"    • {metric.name}: текущее значение {metric.value:.4f} {metric.unit}, требуется ≤ {metric.threshold:.4f} {metric.unit}")
        
        report_lines.append("=" * 80)
        
        return "\n".join(report_lines)
