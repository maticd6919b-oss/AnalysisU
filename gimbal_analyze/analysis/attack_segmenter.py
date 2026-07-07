"""Сегментация attack-эпизодов по latch-like полю attack_state.

Модуль выделяет эпизоды атаки на уже нормализованных данных.
Логика intentionally simple: поле attack_state трактуется как бинарный latch,
где 1 означает активный эпизод, а 0 — завершение.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import logging
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class AttackEpisode:
    """Один эпизод атаки в терминах строк DataFrame."""

    idx: int
    start_idx: int
    end_idx: int
    start_time: float
    end_time: float
    duration: float
    detection_method: str = "attack_state"
    quality_flags: Dict[str, Any] = field(default_factory=dict)

    @property
    def length(self) -> int:
        return self.end_idx - self.start_idx + 1


@dataclass
class AttackAggregationResult:
    """Итог агрегации per-episode результатов."""

    episode_count: int
    episode_scores: List[float]
    worst_case: float
    median: float
    mean: float
    success_rate: float
    duration_weighted: float
    robust_score: float
    per_episode: List[Dict[str, Any]] = field(default_factory=list)


class AttackSegmenter:
    """Сегментатор эпизодов атаки по нормализованному attack_state."""

    def __init__(self, attack_field: str = "attack_state") -> None:
        self.attack_field = attack_field

    def segment(self, data: pd.DataFrame) -> List[AttackEpisode]:
        """Выделить эпизоды атаки из уже нормализованного DataFrame."""
        if data is None or data.empty or self.attack_field not in data.columns:
            return []

        working = data.copy()
        if "timestamp" in working.columns:
            time_col = "timestamp"
        elif "timestamp_ns" in working.columns:
            time_col = "timestamp_ns"
        else:
            time_col = None

        attack = pd.to_numeric(working[self.attack_field], errors="coerce").fillna(0).astype(float)
        active = attack > 0

        episodes: List[AttackEpisode] = []
        in_episode = False
        start_idx: Optional[int] = None
        episode_counter = 0

        for pos, is_active in enumerate(active.tolist()):
            if is_active and not in_episode:
                in_episode = True
                start_idx = pos
            elif not is_active and in_episode:
                end_idx = pos - 1
                episodes.append(
                    self._build_episode(
                        data=working,
                        episode_idx=episode_counter + 1,
                        start_pos=start_idx if start_idx is not None else pos,
                        end_pos=end_idx,
                        time_col=time_col,
                    )
                )
                episode_counter += 1
                in_episode = False
                start_idx = None

        if in_episode and start_idx is not None:
            episodes.append(
                self._build_episode(
                    data=working,
                    episode_idx=episode_counter + 1,
                    start_pos=start_idx,
                    end_pos=len(working) - 1,
                    time_col=time_col,
                )
            )

        logger.debug("AttackSegmenter: найдено %s эпизодов", len(episodes))
        return episodes

    def _build_episode(
        self,
        data: pd.DataFrame,
        episode_idx: int,
        start_pos: int,
        end_pos: int,
        time_col: Optional[str],
    ) -> AttackEpisode:
        if time_col is not None:
            start_time = float(data.iloc[start_pos][time_col])
            end_time = float(data.iloc[end_pos][time_col])
        else:
            start_time = float(start_pos)
            end_time = float(end_pos)

        duration = max(0.0, end_time - start_time)
        quality_flags: Dict[str, Any] = {
            "has_timestamp": time_col is not None,
            "length": end_pos - start_pos + 1,
        }

        return AttackEpisode(
            idx=episode_idx,
            start_idx=start_pos,
            end_idx=end_pos,
            start_time=start_time,
            end_time=end_time,
            duration=duration,
            detection_method="attack_state",
            quality_flags=quality_flags,
        )

    @staticmethod
    def aggregate_episode_results(episode_results: List[Dict[str, Any]]) -> AttackAggregationResult:
        """Робастно агрегировать результаты по эпизодам.

        Итоговый скор строится не как простая средняя по всем эпизодам, а как
        консервативная свёртка из worst-case, median и duration-weighted mean.
        Это лучше отражает готовность к атаке, чем один суммарный скор.
        """
        if not episode_results:
            return AttackAggregationResult(
                episode_count=0,
                episode_scores=[],
                worst_case=0.0,
                median=0.0,
                mean=0.0,
                success_rate=0.0,
                duration_weighted=0.0,
                robust_score=0.0,
                per_episode=[],
            )

        scores = [float(item.get("overall_score", 0.0)) for item in episode_results]
        durations = [max(float(item.get("duration", 0.0)), 0.0) for item in episode_results]
        total_duration = sum(durations)
        duration_weighted = (
            sum(score * duration for score, duration in zip(scores, durations)) / total_duration
            if total_duration > 0 else sum(scores) / len(scores)
        )
        worst_case = min(scores)
        median = float(pd.Series(scores).median())
        mean = float(pd.Series(scores).mean())
        success_rate = sum(1 for score in scores if score >= 0.8) / len(scores)

        # Консервативная агрегация: хуже влияет low-tail, но не игнорируется типичное качество.
        robust_score = float(
            0.5 * worst_case +
            0.3 * median +
            0.2 * duration_weighted
        )

        return AttackAggregationResult(
            episode_count=len(scores),
            episode_scores=scores,
            worst_case=worst_case,
            median=median,
            mean=mean,
            success_rate=float(success_rate),
            duration_weighted=float(duration_weighted),
            robust_score=robust_score,
            per_episode=episode_results,
        )
