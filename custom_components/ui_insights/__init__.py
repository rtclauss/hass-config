"""Private, owner-only UI reports. No entity states or Recorder events."""

import time
from datetime import timedelta

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store

from .report import prune, replace

DOMAIN = "ui_insights"
CONFIG_SCHEMA = cv.empty_config_schema(DOMAIN)
short = vol.All(str, vol.Length(max=64))
row = {
    vol.Required("at"): int,
    vol.Required("count"): vol.All(int, vol.Range(min=1)),
    vol.Required("kind"): vol.In(["Control", "View", "Tap", "Detail", "Visible"]),
    vol.Required("item"): vol.All(str, vol.Length(max=512)),
    vol.Required("tags"): vol.All([short], vol.Length(max=8)),
}


async def async_setup(hass, config):
    store = Store(hass, 1, DOMAIN, private=True)
    owners = await store.async_load() or {}

    @callback
    def persist():
        store.async_delay_save(lambda: owners, 5)

    @callback
    def expire(_now):
        prune(owners, int(time.time() * 1000))
        persist()

    @websocket_api.websocket_command({
        vol.Required("type"): "ui_insights/sync",
        vol.Required("client"): vol.All(str, vol.Match(r"^[a-f0-9]{32}$")),
        vol.Required("revision"): vol.All(int, vol.Range(min=1)),
        vol.Required("label"): short,
        vol.Required("notes"): vol.All(str, vol.Length(max=1500)),
        vol.Required("rows"): vol.All([row], vol.Length(max=20000)),
    })
    @callback
    def sync(hass, connection, msg):
        user = connection.user
        if not user.is_owner:
            connection.send_error(msg["id"], "unauthorized", "Owner required")
            return
        if replace(owners, user.id, msg, int(time.time() * 1000)):
            persist()
        connection.send_result(msg["id"])

    @websocket_api.websocket_command({vol.Required("type"): "ui_insights/report"})
    @callback
    def report(hass, connection, msg):
        user = connection.user
        if not user.is_owner:
            connection.send_error(msg["id"], "unauthorized", "Owner required")
            return
        prune(owners, int(time.time() * 1000))
        connection.send_result(msg["id"], owners.get(user.id, {}))

    websocket_api.async_register_command(hass, sync)
    websocket_api.async_register_command(hass, report)
    async_track_time_interval(hass, expire, timedelta(hours=1))
    expire(None)
    return True
