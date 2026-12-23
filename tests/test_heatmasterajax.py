"""Tests for the LOGO! client. The payloads are synthetic, not controller captures."""
import pytest
import requests

from custom_components.heatmaster_hassio import heatmasterajax
from custom_components.heatmaster_hassio.heatmasterajax import HeatmasterAjax


def readings(*values):
    return "<r>" + "".join(f'<p id="{i}" v="{v}"/>' for i, v in enumerate(values)) + "</r>"


def labels(**lines):
    return "<r>" + "".join(f'<t id="{k[1:]}" v="{v}"/>' for k, v in lines.items()) + "</r>"


READINGS = readings(181, 7.5, 40, 60)
NO_READINGS = readings("n", "n", "n", "n")


@pytest.fixture
def client(monkeypatch):
    """Return a client that replays payloads, and records the screen requested."""
    monkeypatch.setattr(heatmasterajax.time, "sleep", lambda _: None)
    hm = HeatmasterAjax("192.0.2.1")
    hm.auth_cookie = {"Security-Hint": "x"}
    hm.replies, hm.requested = [], []

    def fetch():
        hm.requested.append(hm.status)
        reply = hm.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(hm, "_fetch_raw_data", fetch)
    return hm


def poll(client, *replies):
    client.replies = list(replies)
    data = client.get_data()
    assert not client.replies, "not every reply was requested"
    return data


def test_readings_confirm_status_but_not_alarm_or_bypass(client):
    assert poll(client, READINGS) == {
        "Temperature": 181.0,
        "o2": 7.5,
        "Top Damper": 40.0,
        "Bot Damper": 60.0,
        "Status": "Idle",
    }


def test_reply_without_readings_reports_nothing(client):
    assert not poll(client, NO_READINGS, NO_READINGS)


def test_reply_without_readings_is_retried_once(client):
    assert poll(client, NO_READINGS, READINGS)["Temperature"] == 181.0


def test_status_change_requests_the_new_screen(client):
    data = poll(client, labels(_1="Heating"), READINGS)
    assert client.requested == [1, 0]
    assert data["Status"] == "Heating"
    assert data["Temperature"] == 181.0
    assert (data["Alarm"], data["Bypass"]) == ("Off", "Off")


def test_alarm_before_any_status_does_not_invent_one(client):
    data = poll(client, labels(_1="ALARM Low Temp"), labels(_1="ALARM Low Temp"))
    assert data["Alarm"] == "On"
    assert "Status" not in data


def test_alarm_keeps_the_confirmed_status(client):
    poll(client, labels(_1="Heating"), READINGS)
    data = poll(client, labels(_1="ALARM"), labels(_1="ALARM"))
    assert (data["Status"], data["Alarm"]) == ("Heating", "On")


def test_alarm_on_another_line_is_detected_and_clears(client):
    data = poll(client, labels(_1="Heating", _2="Alarm: Low O2"), READINGS)
    assert (data["Status"], data["Alarm"]) == ("Heating", "On")
    data = poll(client, labels(_1="Idle"), READINGS)
    assert (data["Status"], data["Alarm"]) == ("Idle", "Off")


def test_bypass_is_reported(client):
    data = poll(client, labels(_1="Heating", _3="BY-PASS OPEN"), READINGS)
    assert data["Bypass"] == "On"


def test_cold_start_reports_max_air_without_numbers(client):
    data = poll(client, labels(_1="Cold Start"), NO_READINGS)
    assert (data["Status"], data["Top Damper"]) == ("Cold Start", "MaxAir")


@pytest.mark.parametrize("reply", ["", "<broken", requests.ConnectionError("reset")])
def test_failed_poll_returns_none(client, reply):
    assert poll(client, reply) is None


def test_malformed_reply_after_retry_keeps_the_first_result(client):
    data = poll(client, labels(_1="Idle"), "<broken")
    assert data["Status"] == "Idle"


def test_malformed_reply_after_status_change_in_retry(client):
    assert poll(client, NO_READINGS, labels(_1="Heating"), "<broken")["Status"] == "Heating"
