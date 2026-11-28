"""Camera entity and options flow.

The Home Assistant camera stack imports the native `turbojpeg` library at import
time. It ships with real HA but is often absent from a bare test venv, so the whole
module is skipped when it (or the camera component) cannot be imported. The pure URL
logic is covered without those deps in test_stream.py.
"""

import pytest

pytest.importorskip("turbojpeg")

from homeassistant.components.camera import async_get_stream_source  # noqa: E402
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

from custom_components.tenda_ch7.const import DOMAIN  # noqa: E402

DATA = {CONF_HOST: "192.0.2.10", CONF_USERNAME: "admin", CONF_PASSWORD: "pw"}


async def _setup(hass, options=None):
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, options=options or {},
                            unique_id="TESTSERIAL", title="Tenda CH7")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_camera_off_by_default(hass: HomeAssistant, fake_camera):
    await _setup(hass)
    assert hass.states.get("camera.tenda_ch7_stream") is None


async def test_camera_enabled_via_option(hass: HomeAssistant, fake_camera):
    await _setup(hass, options={"enable_camera": True, "substream": "sub"})
    assert hass.states.get("camera.tenda_ch7_stream") is not None
    source = await async_get_stream_source(hass, "camera.tenda_ch7_stream")
    assert source == "rtsp://admin:pw@192.0.2.10:554/H264?ch=1&subtype=1"


async def test_options_flow_toggles_camera(hass: HomeAssistant, fake_camera):
    entry = await _setup(hass)
    assert hass.states.get("camera.tenda_ch7_stream") is None

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"enable_camera": True, "substream": "main"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    assert hass.states.get("camera.tenda_ch7_stream") is not None
    source = await async_get_stream_source(hass, "camera.tenda_ch7_stream")
    assert source.endswith("subtype=0")
