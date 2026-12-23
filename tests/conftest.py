"""Let the tests run without Home Assistant installed."""
import enum
import importlib.util
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if importlib.util.find_spec("homeassistant") is None:

    def _module(name, **attrs):
        module = types.ModuleType(name)
        module.__dict__.update(attrs)
        sys.modules[name] = module

    class SensorDeviceClass(enum.StrEnum):
        TEMPERATURE = "temperature"

    class UnitOfTemperature(enum.StrEnum):
        FAHRENHEIT = "°F"

    _module("homeassistant")
    _module("homeassistant.components")
    _module(
        "homeassistant.components.sensor",
        SensorDeviceClass=SensorDeviceClass,
        SensorEntity=type("SensorEntity", (), {}),
    )
    _module("homeassistant.const", UnitOfTemperature=UnitOfTemperature)
    _module("homeassistant.core", HomeAssistant=object)
    _module("homeassistant.helpers")
    _module("homeassistant.helpers.entity_platform", AddEntitiesCallback=object)
    _module("homeassistant.helpers.typing", ConfigType=dict, DiscoveryInfoType=dict)
