from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import AshpCurveFitConfigEntry
from .coordinator import AshpCurveFitCoordinator, _parse_float, predict_kwh


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AshpCurveFitConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the ASHP hourly curve fit sensor."""
    async_add_entities([AshpCurveFitSensor(entry.runtime_data, entry)])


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
