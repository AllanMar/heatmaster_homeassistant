"""Setup screen for the Heatmaster integration."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import DEFAULT_PASSWORD, DOMAIN
from .heatmasterajax import HeatmasterAjax

PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _clean_host(host: str) -> str:
    """Accept an address pasted from the browser."""
    return host.strip().removeprefix("http://").split("/")[0]


def _test_login(host: str, password: str) -> str | None:
    """Return an error key, or None if the boiler accepted the login."""
    client = HeatmasterAjax(host, password=password)
    return None if client.login(retry=False) else client.login_error


class HeatmasterConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the boiler's address and password."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a boiler."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = _clean_host(user_input[CONF_HOST])
            password = user_input[CONF_PASSWORD]
            self._async_abort_entries_match({CONF_HOST: host})
            error = await self.hass.async_add_executor_job(_test_login, host, password)
            if error is None:
                return self.async_create_entry(
                    title="Heatmaster boiler",
                    data={CONF_HOST: host, CONF_PASSWORD: password},
                )
            errors["base"] = error

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_PASSWORD, default=DEFAULT_PASSWORD): PASSWORD_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                schema, {CONF_HOST: (user_input or {}).get(CONF_HOST)}
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address or password of a boiler."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = _clean_host(user_input[CONF_HOST])
            password = user_input.get(CONF_PASSWORD) or entry.data[CONF_PASSWORD]
            if host != entry.data[CONF_HOST]:
                self._async_abort_entries_match({CONF_HOST: host})
            error = await self.hass.async_add_executor_job(_test_login, host, password)
            if error is None:
                return self.async_update_reload_and_abort(
                    entry, data={CONF_HOST: host, CONF_PASSWORD: password}
                )
            errors["base"] = error

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Optional(CONF_PASSWORD): PASSWORD_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                schema, {CONF_HOST: (user_input or entry.data)[CONF_HOST]}
            ),
            errors=errors,
        )
