from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import PLATFORMS
from .coordinator import AshpCurveFitCoordinator

type AshpCurveFitConfigEntry = ConfigEntry[AshpCurveFitCoordinator]


async def async_setup_entry(
    hass: HomeAssistant, entry: AshpCurveFitConfigEntry
) -> bool:
    """Set up ASHP Daily Curve Fit from a config entry."""
    coordinator = AshpCurveFitCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: AshpCurveFitConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
