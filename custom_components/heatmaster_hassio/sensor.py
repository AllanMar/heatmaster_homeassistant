"""Platform for sensor integration."""
from __future__ import annotations

import logging
import time

from cachetools import TTLCache, cached
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from .const import DOMAIN
from .heatmasterajax import HeatmasterAjax

_LOGGER = logging.getLogger(__name__)

# Ride out brief outages, then stop presenting old readings as current.
STALE_AFTER_SECONDS = 180
# Define the entities that expose controller readings and state in Home Assistant.
SENSOR_LIST = [["Water Temperature", "Temperature", SensorDeviceClass.TEMPERATURE, UnitOfTemperature.FAHRENHEIT],
               ["O2", "o2", None, "%"],
               # This can be the text "MaxAir" during Cold Start, not only a percentage.
               ["Top Damper", "Top Damper", None, None],
               ["Bottom Damper", "Bot Damper", None, "%"],
               ["Furnace Status", "Status", None, None],
               ["Boiler Alarm", "Alarm", None, None],
               ["Boiler Bypass", "Bypass", None, None]]

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensors of a boiler added through the UI."""
    host = entry.data[CONF_HOST]
    hm_data = HeatmasterData(HeatmasterAjax(host, password=entry.data[CONF_PASSWORD]))
    device_info = DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="Heatmaster",
        configuration_url=f"http://{host}",
    )
    async_add_entities(
        [
            HeatMasterSensor(hm_data, *data, entry_id=entry.entry_id, device_info=device_info)
            for data in SENSOR_LIST
        ],
        update_before_add=True,
    )


def setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up the sensors from configuration.yaml, kept for existing installs."""
    # A single shared data source keeps all sensors on the same controller poll.
    hm_data = HeatmasterData(HeatmasterAjax(config["ip"]))
    sensors = [HeatMasterSensor(hm_data, data[0], data[1], data[2], data[3]) for data in SENSOR_LIST]
    add_entities(sensors)

class HeatMasterSensor(SensorEntity):
    """A reading or state of the boiler."""

    def __init__(
        self,
        heatmaster_data,
        name,
        value_key,
        device_class,
        unit_of_mesurement,
        entry_id=None,
        device_info=None,
    ):
        super().__init__()
        self._name = f"{DOMAIN} {name}"
        self._value_key = value_key
        self._unique_id = f"{self._name.lower()}-{self._value_key.replace(' ', '_').lower()}"
        if entry_id is not None:
            # Added through the UI: named after its device, and unique per boiler.
            self._name = name
            self._unique_id = f"{entry_id}-{value_key.replace(' ', '_').lower()}"
            self._attr_has_entity_name = True
            self._attr_device_info = device_info
        self._value = None
        self._last_seen: float | None = None
        self.hm = heatmaster_data
        self.data = None
        
        # self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_device_class = device_class
        if unit_of_mesurement is not None:
            self._attr_native_unit_of_measurement = unit_of_mesurement

    @property
    def name(self) -> str:
        """Return the name of the entity."""
        return self._name

    @property
    def unique_id(self) -> str:
        """Return the unique ID of the sensor."""
        return self._unique_id

    @property
    def available(self) -> bool:
        """Return False once the controller or this reading has gone stale."""
        if not _is_fresh(self.hm.last_success):
            return False
        # A reading that was never reported is unknown rather than unavailable.
        return self._last_seen is None or _is_fresh(self._last_seen)

    @property
    def native_value(self):
        return self._value

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Show percent for numeric damper readings, but not for MaxAir text."""
        if self._value_key == "Top Damper":
            # Preserve the controller's Cold Start state without labeling it a percent.
            return "%" if isinstance(self._value, (int, float)) else None
        return getattr(self, "_attr_native_unit_of_measurement", None)

    def update(self) -> None:
        """Fetch the shared poll result and remember when this reading was seen."""
        self.hm.update()
        data = self.hm.data
        if not data:
            # Keep the last good value through brief transport failures;
            # `available` turns False if the outage lasts.
            _LOGGER.debug(
                "Heatmaster entity update: key=%s keeping_last_value=%r reason=no_poll_data",
                self._value_key,
                self._value,
            )
            return

        # An omitted field in a partial response also preserves the last good
        # value for a while; a present field (including numeric zero) refreshes it.
        if self._value_key in data:
            self._value = data[self._value_key]
            self._last_seen = self.hm.last_success
        _LOGGER.debug(
            "Heatmaster entity update: key=%s available=%s present=%s value=%r",
            self._value_key,
            self.available,
            self._value_key in data,
            self._value,
        )

def _is_fresh(timestamp: float | None) -> bool:
    """Return True if a monotonic timestamp is recent enough to trust."""
    return timestamp is not None and time.monotonic() - timestamp < STALE_AFTER_SECONDS


class HeatmasterData:
    def __init__(self, heatmaster_ajax):
        self.heatmaster_ajax = heatmaster_ajax
        self.data = None
        self.last_success: float | None = None

    # Coordinate Home Assistant's per-entity updates around one brief shared
    # polling window, avoiding unnecessary requests to the controller.
    @cached(cache=TTLCache(maxsize=10, ttl=5))
    def update(self):
        self.data = self.heatmaster_ajax.get_data()
        if self.data:
            self.last_success = time.monotonic()
        _LOGGER.debug(f"Raw Data from HeatMasterClass: {self.data}")
