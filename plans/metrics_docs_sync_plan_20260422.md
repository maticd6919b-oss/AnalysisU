# План синхронизации documentation packs по метрикам

**Дата:** 2026-04-22  
**Основание:** [`docs/metrics.rst`](docs/metrics.rst), [`actual_docs/metrics_guide.md`](actual_docs/metrics_guide.md) и файлы уровней L1-L6 в [`actual_docs/`](actual_docs/)

## Цель

Свести к одному контракту:

- обзорную страницу [`docs/metrics.rst`](docs/metrics.rst:1);
- подробное руководство [`actual_docs/metrics_guide.md`](actual_docs/metrics_guide.md:1);
- документацию по уровням [`actual_docs/metrics_l1.md`](actual_docs/metrics_l1.md:1)–[`actual_docs/metrics_l6.md`](actual_docs/metrics_l6.md:1).

## Зафиксированный текущий контракт

- Архитектура анализа — L1-L6.
- `attack_state` — latch-like поле, удерживается до следующего `0`.
- `tracker_state` — discrete exact поле, не latch-like.
- Угловые серии (yaw и связанные серии) требуют circular-aware preprocessing.
- Анализ атак должен строиться как parser normalization → attack segmentation → per-episode analysis → robust aggregation.

## Что уже исправлено в [`docs/metrics.rst`](docs/metrics.rst)

- Переведён обзор на шесть уровней.
- Исправлена роль `attack_state`.
- Убрано смешение `tracker_state` с latch-like полями.
- Добавлены ссылки на исходные Markdown-документы в `actual_docs/`.
- Исправлены пути к YAML-конфигам.

## Что нужно ещё выровнять

### 1. Терминология L1-L6

Сверить, чтобы одни и те же метрики назывались одинаково во всех файлах.

### 2. Формулы и пороги

Проверить расхождения между:

- [`actual_docs/metrics_guide.md`](actual_docs/metrics_guide.md:1)
- [`actual_docs/metrics_l1.md`](actual_docs/metrics_l1.md:1)
- [`actual_docs/metrics_l2.md`](actual_docs/metrics_l2.md:1)
- [`actual_docs/metrics_l3.md`](actual_docs/metrics_l3.md:1)
- [`actual_docs/metrics_l4.md`](actual_docs/metrics_l4.md:1)
- [`actual_docs/metrics_l5.md`](actual_docs/metrics_l5.md:1)
- [`actual_docs/metrics_l6.md`](actual_docs/metrics_l6.md:1)

### 3. Согласовать L5 и L6 с runtime-контрактом

Особенно проверить:

- использование `tracker_state` в L5;
- описание `l6_*` метрик;
- связь L6 с эпизодным анализом и robust aggregation.

### 4. Очистить возможные остатки старой логики

Проверить, нет ли в `actual_docs`:

- старой трёхуровневой схемы;
- описаний, где `tracker_state` трактуется как latch-like;
- противоречий между overview и detail-файлами.

## Порядок работ

1. Проверить [`actual_docs/metrics_guide.md`](actual_docs/metrics_guide.md:1) как главный источник истины.
2. Сверить L1–L6 по отдельности.
3. Снять терминологические расхождения.
4. Уточнить пороги и формулы только там, где есть реальный конфликт.
5. После этого при необходимости вычистить [`docs/metrics.rst`](docs/metrics.rst:1) до роли обзорной страницы.

## Критерий готовности

Синхронизация считается выполненной, если:

- [`docs/metrics.rst`](docs/metrics.rst:1) не противоречит `actual_docs`;
- `actual_docs/metrics_guide.md` и `metrics_l1.md`–`metrics_l6.md` используют единые термины;
- `attack_state` и `tracker_state` описаны согласованно с текущим parser-level контрактом;
- L6 явно привязан к per-episode анализу и robust aggregation.
