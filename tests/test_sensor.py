"""Tests for sensor availability."""
import pytest

from custom_components.heatmaster_hassio import sensor

GOOD = {"Temperature": 181.0, "Status": "Idle"}


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(sensor.time, "monotonic", lambda: now[0])
    return now


class FakeData:
    """Stand in for HeatmasterData without its poll cache."""

    def __init__(self):
        self.reply = self.data = self.last_success = None

    def update(self):
        self.data = self.reply
        if self.data:
            self.last_success = sensor.time.monotonic()


@pytest.fixture
def source(clock):
    return FakeData()


def entity(source, key):
    return sensor.HeatMasterSensor(source, key, key, None, None)


def refresh(source, item, reply):
    source.reply = reply
    item.update()


def test_unavailable_before_the_first_successful_poll(source):
    item = entity(source, "Temperature")
    refresh(source, item, None)
    assert not item.available


def test_short_outage_keeps_the_value_and_long_outage_does_not(source, clock):
    item = entity(source, "Temperature")
    refresh(source, item, GOOD)
    clock[0] += sensor.STALE_AFTER_SECONDS - 1
    refresh(source, item, None)
    assert item.available and item.native_value == 181.0
    clock[0] += 1
    refresh(source, item, None)
    assert not item.available


def test_recovers_after_an_outage(source, clock):
    item = entity(source, "Temperature")
    refresh(source, item, GOOD)
    clock[0] += 1000
    refresh(source, item, None)
    assert not item.available
    refresh(source, item, {"Temperature": 0.0})
    assert item.available and item.native_value == 0.0


def test_reading_missing_from_good_polls_goes_stale(source, clock):
    item = entity(source, "Temperature")
    refresh(source, item, GOOD)
    clock[0] += sensor.STALE_AFTER_SECONDS
    refresh(source, item, {"Status": "Idle"})
    assert not item.available


def test_never_reported_value_is_unknown_not_unavailable(source):
    item = entity(source, "Alarm")
    refresh(source, item, GOOD)
    assert item.available and item.native_value is None


def test_shared_poll_records_success_only_with_data(clock):
    class Client:
        reply = None

        def get_data(self):
            return self.reply

    client = Client()
    failed = sensor.HeatmasterData(client)
    failed.update()
    assert failed.last_success is None
    client.reply = GOOD
    good = sensor.HeatmasterData(client)
    good.update()
    assert good.last_success == clock[0]
