from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DEFAULT_WEATHER_ENTITY

_LOGGER = logging.getLogger(__name__)

FORECAST_UPDATE_INTERVAL = timedelta(minutes=15)
FORECAST_HORIZON = 48


class AshpForecastCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch hourly weather forecasts for the ASHP load prediction sensors."""

    def __init__(self, hass: HomeAssistant, weather_entity: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="ASHP Hourly Forecast",
            update_interval=FORECAST_UPDATE_INTERVAL,
        )
        self.weather_entity = weather_entity or DEFAULT_WEATHER_ENTITY

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            response = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {"entity_id": self.weather_entity, "type": "hourly"},
                blocking=True,
                return_response=True,
            )
        except Exception as err:
            raise UpdateFailed(
                f"Failed fetching hourly forecast from {self.weather_entity}: {err}"
            ) from err

        if not isinstance(response, dict):
            raise UpdateFailed("Weather forecast service returned an invalid response")

        entity_forecast = response.get(self.weather_entity, {})
        if not isinstance(entity_forecast, dict):
            raise UpdateFailed(
                f"Weather forecast response for {self.weather_entity} is invalid"
            )
        forecast = entity_forecast.get("forecast", [])
        if not isinstance(forecast, list):
            raise UpdateFailed(
                f"Weather forecast response for {self.weather_entity} is invalid"
            )

        return {"forecast": forecast[:FORECAST_HORIZON]}
