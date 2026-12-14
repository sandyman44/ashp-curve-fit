from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY, PLATFORMS
from .coordinator import AshpCurveFitCoordinator
from .forecast_coordinator import AshpForecastCoordinator


@dataclass
class AshpCurveFitRuntimeData:
    """Coordinators used by the integration platforms."""

    model: AshpCurveFitCoordinator
    forecast: AshpForecastCoordinator
    unsubscribe_model_listener: Callable[[], None]


type AshpCurveFitConfigEntry = ConfigEntry[AshpCurveFitRuntimeData]


async def async_setup_entry(
    hass: HomeAssistant, entry: AshpCurveFitConfigEntry
) -> bool:
    """Set up ASHP Daily Curve Fit from a config entry."""
    model_coordinator = AshpCurveFitCoordinator(hass, entry)
    await model_coordinator.async_config_entry_first_refresh()

    forecast_coordinator = AshpForecastCoordinator(
        hass,
        entry.options.get(
            CONF_WEATHER_ENTITY,
            entry.data.get(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY),
        ),
    )
    await forecast_coordinator.async_refresh()
    unsubscribe_model_listener = model_coordinator.async_add_listener(
        lambda: hass.async_create_task(forecast_coordinator.async_request_refresh())
    )
    entry.runtime_data = AshpCurveFitRuntimeData(
        model_coordinator, forecast_coordinator, unsubscribe_model_listener
    )
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: AshpCurveFitConfigEntry
) -> None:
    """Reload the integration when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: AshpCurveFitConfigEntry
) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        entry.runtime_data.unsubscribe_model_listener()
    return unloaded
