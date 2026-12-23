"""Tests for the setup screen and the entities it creates, in real Home Assistant."""
import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.heatmaster_hassio.const import DOMAIN

HOST = "192.0.2.1"
DATA = {CONF_HOST: HOST, CONF_PASSWORD: "heatmaster"}
TEMPERATURE = "sensor.heatmaster_boiler_water_temperature"


async def submit(hass, data):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert flow["type"] is FlowResultType.FORM and not flow["errors"]
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], data)
    await hass.async_block_till_done()
    return result


async def add(hass, **data):
    entry = MockConfigEntry(domain=DOMAIN, title="Heatmaster boiler", data=DATA | data)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.mark.parametrize("host", [HOST, f" http://{HOST}/logo.html "])
async def test_add_boiler_with_only_an_address(hass, controller, host):
    result = await submit(hass, {CONF_HOST: host})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == DATA
    assert result["result"].state is ConfigEntryState.LOADED
    states = {s.entity_id: s.state for s in hass.states.async_all("sensor")}
    assert states == {
        TEMPERATURE: states[TEMPERATURE],
        "sensor.heatmaster_boiler_o2": "7.5",
        "sensor.heatmaster_boiler_top_damper": "40.0",
        "sensor.heatmaster_boiler_bottom_damper": "60.0",
        "sensor.heatmaster_boiler_furnace_status": "Idle",
        "sensor.heatmaster_boiler_boiler_alarm": "unknown",
        "sensor.heatmaster_boiler_boiler_bypass": "unknown",
    }
    # Home Assistant converts to the user's unit; the test instance is metric.
    assert float(states[TEMPERATURE]) == pytest.approx((181 - 32) / 1.8, abs=0.01)
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), result["result"].entry_id)
    assert [d.name for d in devices] == ["Heatmaster boiler"]


async def test_wrong_password_then_correct(hass, controller):
    controller.password = "changed"
    result = await submit(hass, DATA)
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST, CONF_PASSWORD: "changed"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_unreachable_address(hass, controller):
    controller.online = False
    assert (await submit(hass, DATA))["errors"] == {"base": "cannot_connect"}


async def test_same_boiler_twice(hass, controller):
    await add(hass)
    result = await submit(hass, DATA)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "already_configured")


async def test_loads_while_the_boiler_is_off_and_recovers(hass, controller):
    controller.online = False
    entry = await add(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(TEMPERATURE).state == "unavailable"
    controller.online = True
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(TEMPERATURE).state != "unavailable"


async def test_reconfigure_keeps_the_password_when_left_empty(hass, controller):
    controller.password = "changed"
    entry = await add(hass, host="192.0.2.9", password="changed")
    flow = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_HOST: HOST})
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {CONF_HOST: HOST, CONF_PASSWORD: "changed"}


async def test_unload(hass, controller):
    entry = await add(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_existing_yaml_still_works(hass, controller):
    config = {"sensor": [{"platform": DOMAIN, "ip": HOST}]}
    assert await async_setup_component(hass, "sensor", config)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.heatmaster_hassio_furnace_status") is not None
