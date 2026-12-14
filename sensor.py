from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import AshpCurveFitConfigEntry
from .coordinator import (
    AshpCurveFitCoordinator,
    _parse_float,
    _predict_kwh_unrounded,
    predict_kwh,
)
from .forecast_coordinator import AshpForecastCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AshpCurveFitConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the ASHP hourly curve fit sensor."""
    async_add_entities(
        [
            AshpCurveFitSensor(entry.runtime_data.model, entry),
            AshpForecastSensor(
                entry.runtime_data.model,
                entry.runtime_data.forecast,
                entry,
                cumulative=False,
            ),
            AshpForecastSensor(
                entry.runtime_data.model,
                entry.runtime_data.forecast,
                entry,
                cumulative=True,
            ),
        ]
    )


class AshpCurveFitSensor(
    CoordinatorEntity[AshpCurveFitCoordinator], SensorEntity
):
    """Sensor showing predicted hourly kWh at current outdoor temperature."""

    _attr_has_entity_name = True
    _attr_name = "Hourly kWh Curve Prediction"
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:chart-line"

    def __init__(
        self, coordinator: AshpCurveFitCoordinator, entry: AshpCurveFitConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_hourly_kwh_curve"

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data
        if not data or data.get("status") != "ok":
            return None

        temp_state = self.hass.states.get(self.coordinator.temp_entity)
        current_temp = _parse_float(temp_state.state if temp_state else None)
        if current_temp is None:
            return None

        return predict_kwh(data, current_temp)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        linear = data.get("linear") or {}
        quad = data.get("quadratic") or {}

        active_r2 = None
        if data.get("model_type") == "quadratic":
            active_r2 = quad.get("r_squared")
        elif data.get("model_type") == "linear":
            active_r2 = linear.get("r_squared")

        return {
            "status": data.get("status"),
            "model_type": data.get("model_type"),
            "r_squared": active_r2,
            "sample_hours": data.get("sample_count", 0),
            "min_samples": data.get("min_samples"),
            "linear_slope": round(linear["slope"], 5) if "slope" in linear else None,
            "linear_intercept": (
                round(linear["intercept"], 4) if "intercept" in linear else None
            ),
            "linear_r_squared": linear.get("r_squared"),
            "quadratic_a": round(quad["a"], 6) if "a" in quad else None,
            "quadratic_b": round(quad["b"], 5) if "b" in quad else None,
            "quadratic_c": round(quad["c"], 4) if "c" in quad else None,
            "quadratic_r_squared": quad.get("r_squared"),
            "recent_paired_hours": data.get("points", []),
        }


class AshpForecastSensor(
    CoordinatorEntity[AshpForecastCoordinator], SensorEntity
):
    """Sensor showing predicted heat-pump load over the weather forecast."""

    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_icon = "mdi:heat-pump"

    def __init__(
        self,
        model_coordinator: AshpCurveFitCoordinator,
        forecast_coordinator: AshpForecastCoordinator,
        entry: AshpCurveFitConfigEntry,
        *,
        cumulative: bool,
    ) -> None:
        super().__init__(forecast_coordinator)
        self.model_coordinator = model_coordinator
        self.cumulative = cumulative
        suffix = "24h_cumulative" if cumulative else "24h"
        self._attr_unique_id = f"{entry.entry_id}_predicted_load_{suffix}"
        self._attr_name = (
            "ASHP Predicted Load 48h Cumulative"
            if cumulative
            else "ASHP Predicted Load 48h"
        )

    def _predictions(self) -> list[dict[str, Any]] | None:
        model_data = self.model_coordinator.data
        if not model_data or model_data.get("status") != "ok":
            return None

        forecasts = (self.coordinator.data or {}).get("forecast", [])
        predictions = []
        for item in forecasts:
            if not isinstance(item, dict):
                continue
            temperature = _parse_float(item.get("temperature"))
            if temperature is None:
                continue
            prediction = _predict_kwh_unrounded(model_data, temperature)
            if prediction is None:
                continue
            predictions.append(
                {
                    "datetime": _format_forecast_datetime(item.get("datetime")),
                    "temp_c": temperature,
                    "kwh": prediction,
                }
            )
        return predictions

    @property
    def native_value(self) -> float | None:
        predictions = self._predictions()
        if predictions is None:
            return None
        return round(sum(item["kwh"] for item in predictions), 2)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        predictions = self._predictions()
        if predictions is None:
            return {"hourly_predictions": [], "results": {}}

        hourly_predictions = [
            {
                "datetime": item["datetime"],
                "temp_c": item["temp_c"],
                "kwh": round(item["kwh"], 3),
            }
            for item in predictions
            if item["datetime"] is not None
        ]
        results: dict[str, float] = {}
        cumulative_total = 0.0
        for item in predictions:
            if item["datetime"] is None:
                continue
            if self.cumulative:
                cumulative_total += item["kwh"]
                results[item["datetime"]] = round(cumulative_total, 3)
            else:
                results[item["datetime"]] = round(item["kwh"], 3)

        return {
            "hourly_predictions": hourly_predictions,
            "results": results,
        }


def _format_forecast_datetime(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)
