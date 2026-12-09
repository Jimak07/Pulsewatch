"""Per-monitor Isolation Forest anomaly detection on latency telemetry."""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import os
from threading import Lock
from time import monotonic
from typing import Any, Optional

import numpy as np
from sklearn.ensemble import IsolationForest


MODEL_TTL_SECONDS = 3600.0
RETRAIN_EVERY_CHECKS = 50
ROLLING_WINDOW = 10
CONTAMINATION = 0.05
RANDOM_STATE = 42
N_ESTIMATORS = 50


def get_anomaly_min_samples() -> int:
    raw = os.getenv("ANOMALY_MIN_SAMPLES", "30").strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return 30


def extract_latency_ms(telemetry: Optional[dict[str, Any]]) -> Optional[float]:
    """Return numeric latency in ms from a check telemetry dict, if present."""
    if not isinstance(telemetry, dict):
        return None
    for key in ("response_time_ms", "handshake_time_ms", "latency_ms", "lookup_time_ms"):
        value = telemetry.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0:
            return float(value)
    return None


def _parse_timestamp(value: datetime | str | None) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value)
            return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def build_feature_vector(
    latency_ms: float,
    timestamp: datetime | str | None,
    rolling_mean: float,
) -> list[float]:
    """Build [response_time_ms, hour_sin, hour_cos, rolling_mean_delta]."""
    dt = _parse_timestamp(timestamp).astimezone(timezone.utc)
    hour_fraction = dt.hour + dt.minute / 60.0 + dt.second / 3600.0
    angle = 2.0 * math.pi * (hour_fraction / 24.0)
    hour_sin = math.sin(angle)
    hour_cos = math.cos(angle)
    rolling_mean_delta = float(latency_ms) - float(rolling_mean)
    return [float(latency_ms), hour_sin, hour_cos, rolling_mean_delta]


@dataclass
class _CachedMonitorModel:
    model: IsolationForest
    trained_at: float
    checks_since_train: int
    recent_latencies: deque[float]


class AnomalyDetectorService:
    """In-memory cached per-monitor Isolation Forest detector."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._cache: dict[int, _CachedMonitorModel] = {}

    def invalidate(self, server_id: Optional[int] = None) -> None:
        with self._lock:
            if server_id is None:
                self._cache.clear()
            else:
                self._cache.pop(server_id, None)

    def _get_valid_cached(self, server_id: int) -> Optional[_CachedMonitorModel]:
        now = monotonic()
        with self._lock:
            entry = self._cache.get(server_id)
            if entry is None:
                return None
            if (now - entry.trained_at) >= MODEL_TTL_SECONDS or entry.checks_since_train >= RETRAIN_EVERY_CHECKS:
                return None
            return entry

    @staticmethod
    def _fit_model_sync(samples: list[tuple[float, datetime | str | None]]) -> tuple[IsolationForest, deque[float]]:
        window: deque[float] = deque(maxlen=ROLLING_WINDOW)
        rows: list[list[float]] = []
        for latency_ms, ts in samples:
            rolling_mean = (sum(window) / len(window)) if window else float(latency_ms)
            rows.append(build_feature_vector(float(latency_ms), ts, rolling_mean))
            window.append(float(latency_ms))

        matrix = np.asarray(rows, dtype=float)
        model = IsolationForest(
            contamination=CONTAMINATION,
            random_state=RANDOM_STATE,
            n_estimators=N_ESTIMATORS,
        )
        model.fit(matrix)
        return model, window

    @staticmethod
    def _predict_sync(
        model: IsolationForest,
        recent_latencies: deque[float],
        latency_ms: float,
        timestamp: datetime | str | None,
    ) -> tuple[bool, float]:
        rolling_mean = (sum(recent_latencies) / len(recent_latencies)) if recent_latencies else float(latency_ms)
        vector = np.asarray([build_feature_vector(float(latency_ms), timestamp, rolling_mean)], dtype=float)
        prediction = int(model.predict(vector)[0])
        score = round(float(model.decision_function(vector)[0]), 6)
        return prediction == -1, score

    def _store_cached(
        self,
        server_id: int,
        model: IsolationForest,
        recent_latencies: deque[float],
    ) -> _CachedMonitorModel:
        entry = _CachedMonitorModel(
            model=model,
            trained_at=monotonic(),
            checks_since_train=0,
            recent_latencies=deque(recent_latencies, maxlen=ROLLING_WINDOW),
        )
        with self._lock:
            self._cache[server_id] = entry
        return entry

    def _record_observation(self, server_id: int, latency_ms: float, is_anomaly: bool) -> None:
        with self._lock:
            entry = self._cache.get(server_id)
            if entry is None:
                return
            entry.checks_since_train += 1
            if not is_anomaly:
                entry.recent_latencies.append(float(latency_ms))

    async def score_check(
        self,
        server_id: int,
        latency_ms: Optional[float],
        timestamp: datetime | str | None,
        baseline_samples: Optional[list[tuple[float, datetime | str | None]]] = None,
    ) -> tuple[bool, Optional[float]]:
        """Score a successful check without blocking the asyncio event loop.

        Returns `(is_anomaly, anomaly_score)`. Returns `(False, None)` when fewer
        than `ANOMALY_MIN_SAMPLES` baseline samples are available or latency is missing.
        """
        if latency_ms is None or not math.isfinite(latency_ms) or latency_ms < 0:
            return False, None

        min_samples = get_anomaly_min_samples()
        cached = self._get_valid_cached(server_id)

        if cached is None:
            samples = baseline_samples or []
            if len(samples) < min_samples:
                return False, None
            model, window = await asyncio.to_thread(self._fit_model_sync, samples)
            cached = self._store_cached(server_id, model, window)

        with self._lock:
            model_ref = cached.model
            window_copy = deque(cached.recent_latencies, maxlen=ROLLING_WINDOW)

        is_anomaly, score = await asyncio.to_thread(
            self._predict_sync,
            model_ref,
            window_copy,
            float(latency_ms),
            timestamp,
        )
        self._record_observation(server_id, float(latency_ms), is_anomaly)
        return is_anomaly, score


def extract_baseline_samples_from_rows(rows: list[Any], limit: int = 500) -> list[tuple[float, str | None]]:
    """Extract chronological (latency_ms, timestamp) pairs from HealthCheck ORM rows."""
    samples: list[tuple[float, str | None]] = []
    for row in rows[-limit:]:
        raw_json = getattr(row, "telemetry_json", None)
        if not raw_json:
            continue
        try:
            telemetry = json.loads(raw_json)
        except (TypeError, ValueError):
            continue
        latency = extract_latency_ms(telemetry)
        if latency is not None:
            samples.append((latency, getattr(row, "timestamp", None)))
    return samples


anomaly_detector = AnomalyDetectorService()
