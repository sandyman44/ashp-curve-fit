from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
import logging
import math
from typing import Any

from homeassistant.components.recorder import history, statistics
from homeassistant.components.recorder.util import get_instance
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ENERGY_ENTITY,
    CONF_EXCLUDED_END_HOUR,
    CONF_EXCLUDED_START_HOUR,
    CONF_LOOKBACK_DAYS,
    CONF_MIN_SAMPLES,
    CONF_TEMP_ENTITY,
    DEFAULT_ENERGY_ENTITY,
    DEFAULT_EXCLUDED_END_HOUR,
    DEFAULT_EXCLUDED_START_HOUR,
    DEFAULT_MIN_SAMPLES,
    DEFAULT_TEMP_ENTITY,
    UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

DEFAULT_LONG_TERM_LOOKBACK_DAYS = 365

# Hour bucket key: (YYYY, MM, DD, HH) in local time
HourBucket = tuple[int, int, int, int]

def _to_hour_bucket(dt_utc: datetime) -> HourBucket:
    local_dt = dt_util.as_local(dt_utc)
    return (local_dt.year, local_dt.month, local_dt.day, local_dt.hour)


def _is_allowed_bucket(bucket: HourBucket, start_hour: int, end_hour: int) -> bool:
    """Return whether an hour bucket is outside the inclusive excluded period."""
    hour = bucket[3]
    if start_hour <= end_hour:
        is_excluded = start_hour <= hour <= end_hour
    else:
        is_excluded = hour >= start_hour or hour <= end_hour
    return not is_excluded


def _format_bucket(bucket: HourBucket) -> str:
    y, m, d, h = bucket
    return f"{y:04d}-{m:02d}-{d:02d} {h:02d}:00"


def _parse_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, str) and value.lower() in ("unknown", "unavailable", "none", ""):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(parsed) or math.isinf(parsed):
        return None
    return parsed


def _stat_start_utc(row: dict[str, Any]) -> datetime | None:
    """Handle Home Assistant LTS rows where start may be a datetime or epoch ms/s."""
    start = row.get("start")
    if isinstance(start, datetime):
        return dt_util.as_utc(start) if start.tzinfo else start.replace(tzinfo=dt_util.UTC)
    num = _parse_float(start)
    if num is None:
        return None
    if num > 1e12:
        num = num / 1000.0
    return datetime.fromtimestamp(num, tz=dt_util.UTC)


def _solve_linear_system(
    matrix: list[list[float]], rhs: list[float]
) -> list[float] | None:
    """Solve Ax = b via Gaussian elimination with partial pivoting."""
    n = len(rhs)
    aug = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]

    for col in range(n):
        pivot_row = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot_row][col]) < 1e-12:
            return None
        aug[col], aug[pivot_row] = aug[pivot_row], aug[col]

        for row in range(col + 1, n):
            factor = aug[row][col] / aug[col][col]
            for k in range(col, n + 1):
                aug[row][k] -= factor * aug[col][k]

    solution = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = aug[i][n] - sum(aug[i][j] * solution[j] for j in range(i + 1, n))
        solution[i] = s / aug[i][i]
    return solution


def _fit_linear(xs: list[float], ys: list[float]) -> dict[str, Any] | None:
    """Fit y = m*x + d and return coefficients and R^2."""
    n = len(xs)
    if n < 2:
        return None
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    denom = sum((x - mean_x) ** 2 for x in xs)
    if abs(denom) < 1e-12:
        return None

    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denom
    intercept = mean_y - slope * mean_x

    ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, ys))
    ss_tot = sum((y - mean_y) ** 2 for y in ys)
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 1e-12 else 1.0

    return {
        "slope": slope,
        "intercept": intercept,
        "r_squared": round(r2, 4),
    }


def _fit_quadratic(xs: list[float], ys: list[float]) -> dict[str, Any] | None:
    """Fit y = a*x^2 + b*x + c and return coefficients and R^2."""
    n = len(xs)
    if n < 3:
        return None

    s0 = float(n)
    s1 = sum(xs)
    s2 = sum(x * x for x in xs)
    s3 = sum(x**3 for x in xs)
    s4 = sum(x**4 for x in xs)

    t0 = sum(ys)
    t1 = sum(x * y for x, y in zip(xs, ys))
    t2 = sum((x * x) * y for x, y in zip(xs, ys))

    matrix = [
        [s4, s3, s2],
        [s3, s2, s1],
        [s2, s1, s0],
    ]
    rhs = [t2, t1, t0]
    coeffs = _solve_linear_system(matrix, rhs)
    if coeffs is None:
        return None

    a, b, c = coeffs
    mean_y = t0 / n
    ss_res = sum((y - (a * x * x + b * x + c)) ** 2 for x, y in zip(xs, ys))
    ss_tot = sum((y - mean_y) ** 2 for y in ys)
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 1e-12 else 1.0

    return {
        "a": a,
        "b": b,
        "c": c,
        "r_squared": round(r2, 4),
    }


def _predict_kwh_unrounded(model_data: dict[str, Any], temp_c: float) -> float | None:
    """Predict hourly kWh without rounding for a given outdoor temperature."""
    model_type = model_data.get("model_type")
    if model_type == "quadratic" and model_data.get("quadratic"):
        q = model_data["quadratic"]
        return max(0.0, q["a"] * (temp_c**2) + q["b"] * temp_c + q["c"])
    if model_type == "linear" and model_data.get("linear"):
        ln = model_data["linear"]
        return max(0.0, ln["slope"] * temp_c + ln["intercept"])
    return None


def predict_kwh(model_data: dict[str, Any], temp_c: float) -> float | None:
    """Predict hourly kWh for a given outdoor temperature."""
    prediction = _predict_kwh_unrounded(model_data, temp_c)
    return round(prediction, 3) if prediction is not None else None


class AshpCurveFitCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator that fits hourly heat pump kWh against hourly mean outdoor temp."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="ASHP Hourly Curve Fit",
            update_interval=UPDATE_INTERVAL,
        )
        self.entry = entry
        self.energy_entity: str = entry.options.get(
            CONF_ENERGY_ENTITY,
            entry.data.get(CONF_ENERGY_ENTITY, DEFAULT_ENERGY_ENTITY),
        )
        self.temp_entity: str = entry.options.get(
            CONF_TEMP_ENTITY,
            entry.data.get(CONF_TEMP_ENTITY, DEFAULT_TEMP_ENTITY),
        )
        self.lookback_days: int = entry.options.get(
            CONF_LOOKBACK_DAYS,
            entry.data.get(CONF_LOOKBACK_DAYS, DEFAULT_LONG_TERM_LOOKBACK_DAYS),
        )
        self.min_samples: int = entry.options.get(
            CONF_MIN_SAMPLES,
            entry.data.get(CONF_MIN_SAMPLES, DEFAULT_MIN_SAMPLES),
        )
        self.excluded_start_hour: int = entry.options.get(
            CONF_EXCLUDED_START_HOUR, DEFAULT_EXCLUDED_START_HOUR
        )
        self.excluded_end_hour: int = entry.options.get(
            CONF_EXCLUDED_END_HOUR, DEFAULT_EXCLUDED_END_HOUR
        )

    async def _async_update_data(self) -> dict[str, Any]:
        now_local = dt_util.now()
        current_hour_local = now_local.replace(minute=0, second=0, microsecond=0)
        start_local = current_hour_local - timedelta(days=self.lookback_days)

        start_utc = dt_util.as_utc(start_local)
        end_utc = dt_util.as_utc(current_hour_local)

        try:
            stats_by_id, states_by_entity = await get_instance(
                self.hass
            ).async_add_executor_job(self._query_recorder, start_utc, end_utc)
        except Exception as err:
            raise UpdateFailed(f"Failed querying recorder data: {err}") from err

        energy_by_hour: dict[HourBucket, float] = self._extract_hourly_kwh_from_stats(
            stats_by_id.get(self.energy_entity, [])
        )
        temp_by_hour: dict[HourBucket, float] = self._extract_hourly_mean_temp_from_states(
            states_by_entity.get(self.temp_entity, [])
        )
        temp_by_hour.update(
            self._extract_hourly_mean_temp_from_stats(
                stats_by_id.get(self.temp_entity, [])
            )
        )

        paired_points: list[dict[str, Any]] = []
        xs: list[float] = []
        ys: list[float] = []

        for bucket in sorted(set(energy_by_hour) & set(temp_by_hour)):
            if not _is_allowed_bucket(
                bucket, self.excluded_start_hour, self.excluded_end_hour
            ):
                continue
            kwh = energy_by_hour[bucket]
            if kwh <= 0.001:
                continue
            temp = temp_by_hour[bucket]
            paired_points.append(
                {
                    "hour": _format_bucket(bucket),
                    "outdoor_temp_c": round(temp, 2),
                    "hourly_kwh": round(kwh, 4),
                }
            )
            xs.append(temp)
            ys.append(kwh)

        if len(paired_points) < self.min_samples:
            return {
                "status": "insufficient_data",
                "sample_count": len(paired_points),
                "min_samples": self.min_samples,
                "model_type": None,
                "linear": None,
                "quadratic": None,
                "points": paired_points,
            }

        linear_fit = _fit_linear(xs, ys)
        quad_fit = _fit_quadratic(xs, ys)

        model_type = "linear"
        if quad_fit and linear_fit:
            if quad_fit["r_squared"] >= linear_fit["r_squared"] + 0.02:
                model_type = "quadratic"
        elif quad_fit and not linear_fit:
            model_type = "quadratic"

        max_plot_points = 400
        if len(paired_points) > max_plot_points:
            step = len(paired_points) / max_plot_points
            plot_points = [
                paired_points[int(i * step)] for i in range(max_plot_points)
            ]
        else:
            plot_points = paired_points

        return {
            "status": "ok",
            "sample_count": len(paired_points),
            "min_samples": self.min_samples,
            "model_type": model_type,
            "linear": linear_fit,
            "quadratic": quad_fit,
            "points": plot_points,
        }

    def _query_recorder(
        self, start_utc: datetime, end_utc: datetime
    ) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[Any]]]:
        stats_by_id = statistics.statistics_during_period(
            self.hass,
            start_utc,
            end_utc,
            [self.energy_entity, self.temp_entity],
            "hour",
            None,
            {"mean", "state", "change", "sum"},
        )
        states_by_entity = history.get_significant_states(
            self.hass,
            start_utc,
            end_utc,
            [self.temp_entity],
            None,
            True,
            False,
        )
        return stats_by_id, states_by_entity

    def _extract_hourly_kwh_from_stats(
        self, rows: list[dict[str, Any]]
    ) -> dict[HourBucket, float]:
        """Extract kWh used in each completed hour from hourly LTS rows."""
        ordered: list[tuple[HourBucket, float | None, float | None]] = []

        for row in rows:
            dt_start = _stat_start_utc(row)
            if dt_start is None:
                continue
            bucket = _to_hour_bucket(dt_start)
            if not _is_allowed_bucket(
                bucket, self.excluded_start_hour, self.excluded_end_hour
            ):
                continue
            change_val = _parse_float(row.get("change"))
            state_val = _parse_float(row.get("state"))
            ordered.append((bucket, change_val, state_val))

        ordered.sort(key=lambda item: item[0])
        result: dict[HourBucket, float] = {}
        prev_state: float | None = None

        for bucket, change_val, state_val in ordered:
            kwh: float | None = None
            if change_val is not None and change_val >= 0:
                kwh = change_val
            elif state_val is not None and state_val >= 0:
                if prev_state is not None:
                    kwh = state_val - prev_state if state_val >= prev_state else state_val
                else:
                    kwh = state_val

            if state_val is not None and state_val >= 0:
                prev_state = state_val

            if kwh is not None and kwh >= 0.001:
                result[bucket] = kwh

        return result

    def _extract_hourly_mean_temp_from_states(
        self, states: list[Any]
    ) -> dict[HourBucket, float]:
        """Compute hourly mean outdoor temperature from recorder state history."""
        per_hour_temps: dict[HourBucket, list[float]] = defaultdict(list)

        for state in states:
            val = _parse_float(getattr(state, "state", None))
            last_updated = getattr(state, "last_updated", None)
            if val is None or last_updated is None:
                continue
            bucket = _to_hour_bucket(last_updated)
            if not _is_allowed_bucket(
                bucket, self.excluded_start_hour, self.excluded_end_hour
            ):
                continue
            per_hour_temps[bucket].append(val)

        return {
            bucket: sum(vals) / len(vals)
            for bucket, vals in per_hour_temps.items()
            if vals
        }

    def _extract_hourly_mean_temp_from_stats(
        self, rows: list[dict[str, Any]]
    ) -> dict[HourBucket, float]:
        """Extract hourly mean outdoor temperature from LTS rows."""
        result: dict[HourBucket, float] = {}

        for row in rows:
            dt_start = _stat_start_utc(row)
            if dt_start is None:
                continue
            bucket = _to_hour_bucket(dt_start)
            if not _is_allowed_bucket(
                bucket, self.excluded_start_hour, self.excluded_end_hour
            ):
                continue
            mean_val = _parse_float(row.get("mean"))
            if mean_val is not None:
                result[bucket] = mean_val

        return result