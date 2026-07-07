"""Сегментация tracking-эпизодов по latch-like полю trs_status."""
from __future__ import annotations

from typing import List

import logging
import pandas as pd

from gimbal_analyze.analysis.attack_segmenter import AttackSegmenter, AttackEpisode

logger = logging.getLogger(__name__)


class TrackingSegmenter(AttackSegmenter):
    """Сегментатор эпизодов сопровождения по нормализованному trs_status."""

    def __init__(self, tracking_field: str = "trs_status") -> None:
        super().__init__(attack_field=tracking_field)

    def segment(self, data: pd.DataFrame) -> List[AttackEpisode]:
        """Выделить эпизоды сопровождения.

        Основной путь — `trs_status`. Если поле отсутствует или не даёт
        эпизодов, используем детерминированный fallback по `trs_state`
        и `tracking_correlation_score`, чтобы GUI не показывал пустой экран на
        данных, где tracking status отсутствует, но трекинг наблюдается косвенно.
        """
        episodes = super().segment(data)
        if episodes:
            for episode in episodes:
                episode.detection_method = 'trs_status'
                episode.quality_flags['segmenter'] = 'trs_status'
                episode.quality_flags['mode'] = 'tracking'
            logger.debug("TrackingSegmenter: основной путь trs_status дал %s эпизодов", len(episodes))
            return episodes

        if data is None or data.empty:
            return []

        fallback_field = None
        fallback_threshold = 0.5
        if 'trs_state' in data.columns:
            fallback_field = 'trs_state'
            fallback_threshold = 0.0
        elif 'tracking_correlation_score' in data.columns:
            fallback_field = 'tracking_correlation_score'
            fallback_threshold = 0.7

        if fallback_field is None:
            logger.debug("TrackingSegmenter: fallback fields not found, episodes=0")
            return []

        working = data.copy()
        active = pd.to_numeric(working[fallback_field], errors='coerce').fillna(0) >= fallback_threshold

        if not active.any():
            logger.debug("TrackingSegmenter: fallback field %s produced no active intervals", fallback_field)
            return []

        fallback_episodes: List[AttackEpisode] = []
        in_episode = False
        start_idx = None
        episode_counter = 0
        time_col = 'timestamp' if 'timestamp' in working.columns else ('timestamp_ns' if 'timestamp_ns' in working.columns else None)

        for pos, is_active in enumerate(active.tolist()):
            if is_active and not in_episode:
                in_episode = True
                start_idx = pos
            elif not is_active and in_episode:
                end_idx = pos - 1
                episode = self._build_episode(
                    data=working,
                    episode_idx=episode_counter + 1,
                    start_pos=start_idx if start_idx is not None else pos,
                    end_pos=end_idx,
                    time_col=time_col,
                )
                episode.detection_method = f'fallback:{fallback_field}'
                episode.quality_flags.update({
                    'segmenter': 'tracking_fallback',
                    'mode': 'tracking',
                    'fallback_field': fallback_field,
                    'fallback_threshold': fallback_threshold,
                })
                fallback_episodes.append(episode)
                episode_counter += 1
                in_episode = False
                start_idx = None

        if in_episode and start_idx is not None:
            episode = self._build_episode(
                data=working,
                episode_idx=episode_counter + 1,
                start_pos=start_idx,
                end_pos=len(working) - 1,
                time_col=time_col,
            )
            episode.detection_method = f'fallback:{fallback_field}'
            episode.quality_flags.update({
                'segmenter': 'tracking_fallback',
                'mode': 'tracking',
                'fallback_field': fallback_field,
                'fallback_threshold': fallback_threshold,
            })
            fallback_episodes.append(episode)

        logger.info(
            "TrackingSegmenter: fallback segmentation by %s found %s episodes",
            fallback_field,
            len(fallback_episodes),
        )
        return fallback_episodes
