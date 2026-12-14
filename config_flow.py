from __future__ import annotations

from typing import Any
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers import selector

from .const import (
    CONF_ENERGY_ENTITY,
    CONF_EXCLUDED_END_HOUR,
    CONF_EXCLUDED_START_HOUR,
    CONF_LOOKBACK_DAYS,
    CONF_MIN_SAMPLES,
    CONF_TEMP_ENTITY,
    CONF_WEATHER_ENTITY,
    DEFAULT_ENERGY_ENTITY,
    DEFAULT_EXCLUDED_END_HOUR,
    DEFAULT_EXCLUDED_START_HOUR,
    DEFAULT_LOOKBACK_DAYS,
    DEFAULT_MIN_SAMPLES,
    DEFAULT_TEMP_ENTITY,
    DEFAULT_WEATHER_ENTITY,
    DOMAIN,
    INTEGRATION_NAME,
)


class AshpCurveFitConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for ASHP Curve Fit."""

    VERSION = 1

    @staticmethod
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> AshpCurveFitOptionsFlow:
        """Create the options flow."""
        return AshpCurveFitOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        if user_input is not None:
            await self.async_set_unique_id(
                f"{user_input[CONF_ENERGY_ENTITY]}_{user_input[CONF_TEMP_ENTITY]}"
            )
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=INTEGRATION_NAME,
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
                vol.Required(
                    CONF_WEATHER_ENTITY, default=DEFAULT_WEATHER_ENTITY
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="weather")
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


class AshpCurveFitOptionsFlow(config_entries.OptionsFlow):
    """Configure ASHP Curve Fit options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_ENERGY_ENTITY,
                    default=self.config_entry.options.get(
                        CONF_ENERGY_ENTITY,
                        self.config_entry.data.get(
                            CONF_ENERGY_ENTITY, DEFAULT_ENERGY_ENTITY
                        ),
                    ),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Required(
                    CONF_TEMP_ENTITY,
                    default=self.config_entry.options.get(
                        CONF_TEMP_ENTITY,
                        self.config_entry.data.get(
                            CONF_TEMP_ENTITY, DEFAULT_TEMP_ENTITY
                        ),
                    ),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Required(
                    CONF_WEATHER_ENTITY,
                    default=self.config_entry.options.get(
                        CONF_WEATHER_ENTITY,
                        self.config_entry.data.get(
                            CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY
                        ),
                    ),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="weather")
                ),
                vol.Required(
                    CONF_LOOKBACK_DAYS,
                    default=self.config_entry.options.get(
                        CONF_LOOKBACK_DAYS,
                        self.config_entry.data.get(
                            CONF_LOOKBACK_DAYS, DEFAULT_LOOKBACK_DAYS
                        ),
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1,
                        max=365,
                        step=1,
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_MIN_SAMPLES,
                    default=self.config_entry.options.get(
                        CONF_MIN_SAMPLES,
                        self.config_entry.data.get(
                            CONF_MIN_SAMPLES, DEFAULT_MIN_SAMPLES
                        ),
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=2,
                        max=500,
                        step=1,
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_EXCLUDED_START_HOUR,
                    default=self.config_entry.options.get(
                        CONF_EXCLUDED_START_HOUR, DEFAULT_EXCLUDED_START_HOUR
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0, max=23, step=1, mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_EXCLUDED_END_HOUR,
                    default=self.config_entry.options.get(
                        CONF_EXCLUDED_END_HOUR, DEFAULT_EXCLUDED_END_HOUR
                    ),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0, max=23, step=1, mode=selector.NumberSelectorMode.BOX
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
