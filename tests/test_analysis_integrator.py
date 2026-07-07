import pytest
import numpy as np
import pandas as pd
from gimbal_analyze.analysis.integrator import AnalysisIntegrator
from gimbal_analyze.analysis.base_analyzer import AnalysisResult, LevelResult, MetricResult
from gimbal_analyze.data.mock_generator import MockDataGenerator

@pytest.fixture
def mock_comprehensive_data():
    generator = MockDataGenerator(seed=42)
    df = generator.generate_comprehensive_data(duration_sec=10.0)
    return df

class TestAnalysisIntegrator:
    def test_integrator_initialization(self):
        integrator = AnalysisIntegrator(paradigm="attack", enable_diagnostics=False, enable_reduced_analyze=False)
        assert integrator.paradigm == "attack"
        assert not integrator.enable_diagnostics
        assert not integrator.enable_reduced_analyze
        assert len(integrator.analyzers) == 6  # L1-L6

    def test_analyze_all_levels(self, mock_comprehensive_data):
        integrator = AnalysisIntegrator(paradigm="attack", enable_diagnostics=False, enable_reduced_analyze=False)
        result = integrator.analyze_all(mock_comprehensive_data)

        assert isinstance(result, AnalysisResult)
        assert result.paradigm == "attack"
        assert result.overall_score is not None
        assert result.attack_readiness is not None
        assert len(result.levels) == 6  # Все 6 уровней должны быть проанализированы

        for level_result in result.levels:
            assert isinstance(level_result, LevelResult)
            assert level_result.overall_score is not None
            assert level_result.passed is not None
            assert len(level_result.metrics) > 0

    def test_generate_comprehensive_report(self, mock_comprehensive_data):
        integrator = AnalysisIntegrator(paradigm="attack", enable_diagnostics=False, enable_reduced_analyze=False)
        result = integrator.analyze_all(mock_comprehensive_data)
        report = integrator.generate_comprehensive_report(result)

        assert isinstance(report, str)
        assert any(h in report for h in ["КОМПЛЕКСНЫЙ ОТЧЁТ", "ИТОГОВЫЙ ОТЧЁТ", "ANALYSIS REPORT"])
        assert "УРОВЕНЬ 1" in report or "LEVEL 1" in report or "L1" in report

    def test_reduced_analyze_mode(self):
        # Создаем данные, в которых отсутствуют некоторые поля для L4, L5, L6
        generator = MockDataGenerator(seed=42)
        df = generator.generate_comprehensive_data(duration_sec=5.0)
        # Удаляем поля, чтобы имитировать минимальные данные для L1-L3
        fields_to_remove = [
            'target_x', 'target_y', 'target_detected', 'correlation_score', 'los_angle', 'los_rate', 'los_error_px', 'los_error_deg',
            'ballistic_correction_applied', 'wind_compensation', 'temperature_compensation', 'altitude_compensation', 'lead_angle', 'correction_accuracy',
            'los_error_rms', 'gimbal_error_rms', 'pwm_saturation_ratio', 'tracking_reliability', 'suppression_ratio', 'control_effort', 'diagnostic_flags'
        ]
        df = df.drop(columns=[f for f in fields_to_remove if f in df.columns], errors='ignore')

        integrator = AnalysisIntegrator(paradigm="tracking", enable_diagnostics=False, enable_reduced_analyze=True)
        result = integrator.analyze_all(df, use_reduced_mode=True)

        assert isinstance(result, AnalysisResult)
        assert result.metadata['reduced_analyze'] is True
        # Ожидаем, что некоторые уровни будут пропущены
        assert len(result.levels) < 6
        assert len(result.metadata['skipped_levels']) > 0

        # Проверяем, что проанализирован хотя бы один уровень
        analyzed_level_numbers = {lr.level for lr in result.levels}
        assert len(analyzed_level_numbers) > 0

        # Убедимся, что есть информация о пропущенных уровнях в metadata
        assert 'skipped_levels' in result.metadata
        assert len(result.metadata['skipped_levels']) > 0

        skipped_level_names = {sl['name'] for sl in result.metadata['skipped_levels']}
        assert "Динамика" in skipped_level_names
        assert "Баллистическая коррекция" in skipped_level_names
        assert "Боевая готовность" in skipped_level_names

    def test_force_analyze_mode(self):
        # Создаем данные, в которых отсутствуют некоторые поля для L4, L5, L6
        generator = MockDataGenerator(seed=42)
        df = generator.generate_comprehensive_data(duration_sec=5.0)
        # Удаляем поля, чтобы имитировать минимальные данные для L1-L3
        fields_to_remove = [
            'target_x', 'target_y', 'target_detected', 'correlation_score', 'los_angle', 'los_rate', 'los_error_px', 'los_error_deg',
            'ballistic_correction_applied', 'wind_compensation', 'temperature_compensation', 'altitude_compensation', 'lead_angle', 'correction_accuracy',
            'los_error_rms', 'gimbal_error_rms', 'pwm_saturation_ratio', 'tracking_reliability', 'suppression_ratio', 'control_effort', 'diagnostic_flags'
        ]
        df = df.drop(columns=[f for f in fields_to_remove if f in df.columns], errors='ignore')

        integrator = AnalysisIntegrator(paradigm="tracking", enable_diagnostics=False, enable_reduced_analyze=True)
        result = integrator.analyze_all(df, use_reduced_mode=True, force_analyze=True)

        assert isinstance(result, AnalysisResult)
        assert result.metadata['reduced_analyze'] is True
        # Проверяем, что флаг force_analyze установлен в metadata
        assert result.metadata.get('force_analyze', False) is True

        # Должен быть как минимум один рассчитанный уровень
        assert len(result.levels) >= 1

        # Для уровней 4-6: либо они присутствуют в result.levels с ошибкой, либо находятся в metadata['skipped_levels']
        skipped_levels_nums = {sl['level'] for sl in result.metadata.get('skipped_levels', [])}
        for lvl in [4, 5, 6]:
            in_levels = any(lr.level == lvl for lr in result.levels)
            in_skipped = lvl in skipped_levels_nums
            assert in_levels or in_skipped
            if in_levels:
                level_result = next(lr for lr in result.levels if lr.level == lvl)
                # Если уровень проанализирован при недостатке данных, ожидаем, что он содержит метрики
                assert len(level_result.metrics) > 0
