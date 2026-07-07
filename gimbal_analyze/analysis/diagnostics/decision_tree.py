"""
Диагностическое дерево для анализа боевой готовности.
Согласно методике KLIN v1.3, часть 4 плана рефакторинга.
"""

import json
import os
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
import logging

from gimbal_analyze.analysis.base_analyzer import LevelResult
from .diagnostic_result import DiagnosticResult, Diagnosis, DiagnosisType, SeverityLevel

logger = logging.getLogger(__name__)


@dataclass
class DiagnosticRule:
    """Правило диагностики."""
    id: str
    condition: str
    diagnosis: str
    root_cause: List[str]
    recommendation: str
    priority: str
    impact: float


class DiagnosticDecisionTree:
    """Диагностическое дерево для анализа боевой готовности."""
    
    def __init__(self, rules_path: Optional[str] = None):
        """
        Инициализация диагностического дерева.
        
        Args:
            rules_path: Путь к файлу с правилами диагностики
        """
        self.rules = self._load_rules(rules_path)
        self.attack_readiness_conditions = self._get_attack_readiness_conditions()
    
    def _load_rules(self, rules_path: Optional[str]) -> List[DiagnosticRule]:
        """Загрузка правил диагностики."""
        default_rules = [
            DiagnosticRule(
                id="attack_readiness_fail_los_std",
                condition="level4.los_error_std > 0.5",
                diagnosis="❌ СТАБИЛЬНОСТЬ: Ошибка LOS волатильна (STD = {value}° > 0.5°)",
                root_cause=["Плохая вибрационная изоляция", "Нестабильный трекер", "Шум IMU"],
                recommendation="Улучшить vibration isolation или настроить трекер",
                priority="HIGH",
                impact=0.8
            ),
            DiagnosticRule(
                id="attack_readiness_fail_los_rate",
                condition="level4.los_rate > 3.0",
                diagnosis="❌ ЦЕЛЬ АКТИВНА: Скорость LOS = {value}°/с > 3°/с",
                root_cause=["Быстрое движение цели", "Медленная реакция подвеса"],
                recommendation="Ждать момента снижения скорости цели или маневрировать",
                priority="MEDIUM",
                impact=0.6
            ),
            DiagnosticRule(
                id="attack_readiness_fail_gimbal_settling",
                condition="level3.gimbal_settling_time_ms > 100",
                diagnosis="⚠️ МЕДЛЕННЫЙ ПОДВЕС: Время установления = {value}мс > 100мс",
                root_cause=["Низкое усиление PID", "Механические ограничения", "Задержки обработки"],
                recommendation="Увеличить Kp контроллера или уменьшить механический люфт",
                priority="MEDIUM",
                impact=0.5
            ),
            DiagnosticRule(
                id="attack_readiness_fail_target_loss",
                condition="level4.target_loss_ratio > 0.01",
                diagnosis="❌ ПОТЕРИ ЦЕЛИ: Доля потерь = {value}% > 1%",
                root_cause=["Окклюзия цели", "Слабый трекер", "Плохое освещение"],
                recommendation="Улучшить алгоритм трекинга или условия съёмки",
                priority="HIGH",
                impact=0.7
            ),
            DiagnosticRule(
                id="correlation_pwm_saturation_los_error",
                condition="level2.pwm_saturation_ratio > 0.02 AND level4.los_error_rms > 0.8",
                diagnosis="⚡ КОРРЕЛЯЦИЯ: Насыщение PWM приводит к высокой ошибке LOS",
                root_cause=["Недостаточный запас по управлению", "Слишком агрессивный контроллер"],
                recommendation="Уменьшить усиление контроллера или увеличить пределы PWM",
                priority="HIGH",
                impact=0.9
            )
        ]
        
        if rules_path and os.path.exists(rules_path):
            try:
                with open(rules_path, 'r', encoding='utf-8') as f:
                    rules_data = json.load(f)
                
                loaded_rules = []
                for rule_data in rules_data.get("rules", []):
                    rule = DiagnosticRule(
                        id=rule_data["id"],
                        condition=rule_data["condition"],
                        diagnosis=rule_data["diagnosis"],
                        root_cause=rule_data["root_cause"],
                        recommendation=rule_data["recommendation"],
                        priority=rule_data["priority"],
                        impact=rule_data["impact"]
                    )
                    loaded_rules.append(rule)
                
                return loaded_rules
            except Exception as e:
                logger.error(f"Ошибка загрузки правил из {rules_path}: {e}")
                return default_rules
        else:
            return default_rules
    
    def _get_attack_readiness_conditions(self) -> List[Dict[str, Any]]:
        """Получение условий Attack Readiness из методики KLIN v1.3."""
        return [
            {
                "level": 4,
                "metric": "los_error_rms",
                "operator": "<",
                "value": 0.8,
                "description": "RMS ошибки LOS < 0.8°"
            },
            {
                "level": 4,
                "metric": "los_error_std",
                "operator": "<",
                "value": 0.5,
                "description": "STD ошибки LOS < 0.5°"
            },
            {
                "level": 4,
                "metric": "los_rate",
                "operator": "<",
                "value": 3.0,
                "description": "Скорость LOS < 3.0°/с"
            },
            {
                "level": 3,
                "metric": "gimbal_settling_time_ms",
                "operator": "<",
                "value": 100,
                "description": "Время установления подвеса < 100 мс"
            },
            {
                "level": 4,
                "metric": "target_loss_ratio",
                "operator": "<",
                "value": 0.01,
                "description": "Доля потерь цели < 1%"
            },
            {
                "level": 6,
                "metric": "miss_distance",
                "operator": "<",
                "value": 1.5,
                "description": "Прогнозируемый промах < 1.5°"
            }
        ]
    
    def diagnose(self, analysis_results: Dict[str, LevelResult]) -> DiagnosticResult:
        """
        Выполнение диагностики на основе результатов анализа.
        
        Args:
            analysis_results: Словарь с результатами анализа уровней
            
        Returns:
            DiagnosticResult: Результаты диагностики
        """
        result = DiagnosticResult()
        
        # 1. Проверка условий Attack Readiness
        attack_readiness_passed = self._check_attack_readiness(analysis_results)
        
        if not attack_readiness_passed:
            # Поиск конкретных причин
            failed_conditions = self._find_failed_conditions(analysis_results)
            for condition in failed_conditions:
                diagnosis = self._create_diagnosis_for_condition(condition, analysis_results)
                if diagnosis:
                    result.add_diagnosis(diagnosis)
        
        # 2. Применение правил диагностики
        for rule in self.rules:
            if self._evaluate_rule(rule, analysis_results):
                diagnosis = self._create_diagnosis_from_rule(rule, analysis_results)
                if diagnosis:
                    result.add_diagnosis(diagnosis)
        
        # 3. Анализ корреляций между уровнями
        correlation_diagnoses = self._analyze_correlations(analysis_results)
        for diagnosis in correlation_diagnoses:
            result.add_diagnosis(diagnosis)
        
        # 4. Расчёт общего статуса
        result.calculate_overall_status()
        
        return result
    
    def _check_attack_readiness(self, results: Dict[str, LevelResult]) -> bool:
        """Проверка всех условий Attack Readiness."""
        for condition in self.attack_readiness_conditions:
            level_key = f"level{condition['level']}"
            if level_key not in results:
                continue
            
            level_result = results[level_key]
            metric_value = self._get_metric_value(level_result, condition['metric'])
            
            if metric_value is None:
                continue
            
            if condition['operator'] == '<':
                if not (metric_value < condition['value']):
                    return False
            elif condition['operator'] == '>':
                if not (metric_value > condition['value']):
                    return False
            elif condition['operator'] == '<=':
                if not (metric_value <= condition['value']):
                    return False
            elif condition['operator'] == '>=':
                if not (metric_value >= condition['value']):
                    return False
        
        return True
    
    def _find_failed_conditions(self, results: Dict[str, LevelResult]) -> List[Dict[str, Any]]:
        """Поиск невыполненных условий."""
        failed_conditions = []
        
        for condition in self.attack_readiness_conditions:
            level_key = f"level{condition['level']}"
            if level_key not in results:
                continue
            
            level_result = results[level_key]
            metric_value = self._get_metric_value(level_result, condition['metric'])
            
            if metric_value is None:
                continue
            
            failed = False
            if condition['operator'] == '<':
                failed = not (metric_value < condition['value'])
            elif condition['operator'] == '>':
                failed = not (metric_value > condition['value'])
            elif condition['operator'] == '<=':
                failed = not (metric_value <= condition['value'])
            elif condition['operator'] == '>=':
                failed = not (metric_value >= condition['value'])
            
            if failed:
                failed_conditions.append({
                    **condition,
                    'actual_value': metric_value
                })
        
        return failed_conditions
    
    def _get_metric_value(self, level_result: LevelResult, metric_name: str) -> Optional[float]:
        """Получение значения метрики из результата уровня."""
        for metric in level_result.metrics:
            # Сравниваем имена метрик (игнорируем регистр и пробелы)
            normalized_name = metric.name.lower().replace(' ', '_')
            target_name = metric_name.lower().replace(' ', '_')
            
            if normalized_name == target_name or target_name in normalized_name:
                return metric.value
        
        return None
    
    def _create_diagnosis_for_condition(self, condition: Dict[str, Any], 
                                       results: Dict[str, LevelResult]) -> Optional[Diagnosis]:
        """Создание диагноза для невыполненного условия."""
        severity_map = {
            "los_error_std": SeverityLevel.HIGH,
            "los_rate": SeverityLevel.MEDIUM,
            "gimbal_settling_time_ms": SeverityLevel.MEDIUM,
            "target_loss_ratio": SeverityLevel.HIGH,
            "miss_distance": SeverityLevel.CRITICAL
        }
        
        severity = severity_map.get(condition['metric'], SeverityLevel.MEDIUM)
        
        return Diagnosis(
            type=DiagnosisType.THRESHOLD_VIOLATION,
            level=condition['level'],
            metric=condition['metric'],
            value=condition['actual_value'],
            threshold=condition['value'],
            severity=severity,
            root_causes=[f"Нарушение условия: {condition['description']}"],
            description=f"Условие {condition['description']} не выполнено"
        )
    
    def _evaluate_rule(self, rule: DiagnosticRule, results: Dict[str, LevelResult]) -> bool:
        """Оценка правила диагностики."""
        # Упрощённая реализация - в реальной системе нужен парсер условий
        try:
            # Пример: "level4.los_error_std > 0.5"
            parts = rule.condition.split()
            if len(parts) != 3:
                return False
            
            metric_ref = parts[0]  # "level4.los_error_std"
            operator = parts[1]    # ">"
            threshold = float(parts[2])  # "0.5"
            
            # Извлекаем уровень и метрику
            level_part, metric_part = metric_ref.split('.')
            level_num = int(level_part.replace('level', ''))
            
            level_key = f"level{level_num}"
            if level_key not in results:
                return False
            
            metric_value = self._get_metric_value(results[level_key], metric_part)
            if metric_value is None:
                return False
            
            # Проверяем условие
            if operator == '>':
                return metric_value > threshold
            elif operator == '<':
                return metric_value < threshold
            elif operator == '>=':
                return metric_value >= threshold
            elif operator == '<=':
                return metric_value <= threshold
            elif operator == '==':
                return abs(metric_value - threshold) < 0.001
            elif operator == '!=':
                return abs(metric_value - threshold) >= 0.001
        
        except Exception as e:
            logger.error(f"Ошибка оценки правила {rule.id}: {e}")
        
        return False
    
    def _create_diagnosis_from_rule(self, rule: DiagnosticRule, 
                                   results: Dict[str, LevelResult]) -> Optional[Diagnosis]:
        """Создание диагноза из правила."""
        priority_map = {
            "LOW": SeverityLevel.LOW,
            "MEDIUM": SeverityLevel.MEDIUM,
            "HIGH": SeverityLevel.HIGH,
            "CRITICAL": SeverityLevel.CRITICAL
        }
        
        severity = priority_map.get(rule.priority, SeverityLevel.MEDIUM)
        
        # Извлекаем значение метрики для форматирования диагноза
        try:
            parts = rule.condition.split()
            metric_ref = parts[0]
            level_part, metric_part = metric_ref.split('.')
            level_num = int(level_part.replace('level', ''))
            
            level_key = f"level{level_num}"
            metric_value = self._get_metric_value(results[level_key], metric_part)
            
            diagnosis_text = rule.diagnosis.format(value=metric_value) if metric_value is not None else rule.diagnosis
        except:
            diagnosis_text = rule.diagnosis
        
        return Diagnosis(
            type=DiagnosisType.SYSTEMIC_ISSUE,
            level=0,  # общий уровень
            metric=rule.id,
            value=rule.impact,
            threshold=0.5,
            severity=severity,
            root_causes=rule.root_cause,
            description=diagnosis_text
        )
    
    def _analyze_correlations(self, results: Dict[str, LevelResult]) -> List[Diagnosis]:
        """Анализ корреляций между уровнями."""
        diagnoses = []
        
        # Пример: корреляция между насыщением PWM (L2) и ошибкой LOS (L4)
        if 'level2' in results and 'level4' in results:
            pwm_saturation = self._get_metric_value(results['level2'], 'pwm_saturation_ratio')
            los_error = self._get_metric_value(results['level4'], 'los_error_rms')
            
            if pwm_saturation is not None and los_error is not None:
                if pwm_saturation > 0.03 and los_error > 1.0:
                    diagnosis = Diagnosis(
                        type=DiagnosisType.CROSS_LEVEL_CORRELATION,
                        level=0,
                        metric="pwm_saturation_vs_los_error",
                        value=pwm_saturation / los_error if los_error > 0 else 0,
                        threshold=0.03,
                        severity=SeverityLevel.HIGH,
                        root_causes=["Недостаточный запас по управлению", "Агрессивный контроллер"],
                        description=f"Высокое насыщение PWM ({pwm_saturation:.2%}) коррелирует с высокой ошибкой LOS ({los_error:.2f}°)"
                    )
                    diagnoses.append(diagnosis)
        
        return diagnoses