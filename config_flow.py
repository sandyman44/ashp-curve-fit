from __future__ import annotations

from typing import Any
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers import selector

from .const import (
    CONF_ENERGY_ENTITY,
    CONF_LOOKBACK_DAYS,
    CONF_MIN_SAMPLES,
    CONF_TEMP_ENTITY,
    DEFAULT_ENERGY_ENTITY,
    DEFAULT_LOOKBACK_DAYS,
    DEFAULT_MIN_SAMPLES,
    DEFAULT_TEMP_ENTITY,
    DOMAIN,
)


class AshpCurveFitConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for ASHP Daily Curve Fit."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        if user_input is not None:
            await self.async_set_unique_id(
                f"{user_input[CONF_ENERGY_ENTITY]}_{user_input[CONF_TEMP_ENTITY]}"
            )
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title="ASHP Daily Curve Fit",
                data=user_input,
            )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_ENERGY_ENTITY, default=DEFAULT_ENERGY_ENTITY
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Required(
                    CONF_TEMP_ENTITY, default=DEFAULT_TEMP_ENTITY
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Optional(
                    CONF_LOOKBACK_DAYS, default=DEFAULT_LOOKBACK_DAYS
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=365)),
                vol.Optional(
                    CONF_MIN_SAMPLES, default=DEFAULT_MIN_SAMPLES
                ): vol.All(vol.Coerce(int), vol.Range(min=2, max=500)),
            }
        )

        return self.async_show_form(step_id="user", data_schema=schema)
