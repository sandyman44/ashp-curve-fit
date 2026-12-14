from datetime import timedelta

DOMAIN = "ashp_curve_fit"
INTEGRATION_NAME = "ASHP Curve Fit"
PLATFORMS = ["sensor"]

CONF_ENERGY_ENTITY = "energy_entity"
CONF_TEMP_ENTITY = "temp_entity"
CONF_WEATHER_ENTITY = "weather_entity"
CONF_EXCLUDED_START_HOUR = "excluded_start_hour"
CONF_EXCLUDED_END_HOUR = "excluded_end_hour"
CONF_LOOKBACK_DAYS = "lookback_days"
CONF_MIN_SAMPLES = "min_samples"

DEFAULT_ENERGY_ENTITY = "sensor.ashp_input_daily_v2_ch"
DEFAULT_TEMP_ENTITY = "sensor.ashpmonitor_outdoor_temperature"
DEFAULT_WEATHER_ENTITY = "weather.home"
DEFAULT_EXCLUDED_START_HOUR = 23
DEFAULT_EXCLUDED_END_HOUR = 3
DEFAULT_LOOKBACK_DAYS = 90
DEFAULT_MIN_SAMPLES = 2

UPDATE_INTERVAL = timedelta(hours=1)
