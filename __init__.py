from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Callable

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry

from .const import (
    CONF_WEATHER_ENTITY,
    DEFAULT_WEATHER_ENTITY,
    DOMAIN,
    INTEGRATION_NAME,
    PLATFORMS,
)
from .coordinator import AshpCurveFitCoordinator
from .forecast_coordinator import AshpForecastCoordinator

_LOGGER = logging.getLogger(__name__)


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
    """Set up ASHP Curve Fit from a config entry."""
    if entry.title == "ASHP Daily Curve Fit":
        hass.config_entries.async_update_entry(entry, title=INTEGRATION_NAME)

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
    _migrate_forecast_entity_ids(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _migrate_forecast_entity_ids(
    hass: HomeAssistant, entry: AshpCurveFitConfigEntry
) -> None:
    """Rename the forecast entities from their old 24-hour IDs."""
    registry = entity_registry.async_get(hass)
    entity_ids = (
        (
            f"{entry.entry_id}_predicted_load_24h",
            "sensor.predicted_load_24h",
            "sensor.ashp_predicted_load_48h",
        ),
        (
            f"{entry.entry_id}_predicted_load_24h_cumulative",
            "sensor.predicted_load_24h_cumulative",
            "sensor.ashp_predicted_load_48h_cumulative",
        ),
    )

    for unique_id, old_entity_id, new_entity_id in entity_ids:
        registered_entity_id = registry.async_get_entity_id(
            "sensor", DOMAIN, unique_id
        )
        if registered_entity_id != old_entity_id:
            continue
        if registry.async_get(new_entity_id) is not None:
            _LOGGER.warning(
                "Could not rename %s to %s because that entity ID is already in use",
                old_entity_id,
                new_entity_id,
            )
            continue
        registry.async_update_entity(old_entity_id, new_entity_id=new_entity_id)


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
