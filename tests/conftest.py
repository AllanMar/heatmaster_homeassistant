"""Shared fixtures.

Needs pytest-homeassistant-custom-component, cachetools and requests, plus the
requirements of the installed Home Assistant's bluetooth integration.
"""
import binascii

import pytest
import requests

from custom_components.heatmaster_hassio import heatmasterajax

READINGS = '<r><p id="0" v="181"/><p id="1" v="7.5"/><p id="2" v="40"/><p id="3" v="60"/></r>'


@pytest.fixture(autouse=True)
def _load_custom_integrations(enable_custom_integrations):
    """Let Home Assistant find the integration in this repository."""


class FakeController:
    """Answer like the LOGO! web server, as far as the client relies on it."""

    HOST = "192.0.2.1"
    SERVER_KEY = 123456

    def __init__(self):
        self.password = "heatmaster"
        self.online = True
        self.payload = READINGS

    def post(self, _session, url, data, cookies=None, timeout=None):
        response = requests.Response()
        response.status_code = 200
        if not self.online or url != f"http://{self.HOST}/AJAX":
            raise requests.ConnectionError("unreachable")
        if data.startswith("UAMCHAL:"):
            text = f"700,challenge,{self.SERVER_KEY}"
        elif data.startswith("UAMLOGIN:"):
            secret = f"{self.password}+{self.SERVER_KEY}".encode()
            expected = binascii.crc32(secret) ^ self.SERVER_KEY
            text = "700,session" if data.split(",")[1] == str(expected) else "401"
        else:
            text = self.payload if cookies == {"Security-Hint": "session"} else "Session Expired"
        response._content = text.encode()
        return response


@pytest.fixture
def controller(monkeypatch):
    fake = FakeController()
    monkeypatch.setattr(requests.Session, "post", lambda *a, **k: fake.post(*a, **k))
    monkeypatch.setattr(heatmasterajax.time, "sleep", lambda _: None)
    return fake
