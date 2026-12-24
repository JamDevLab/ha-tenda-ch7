from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.tenda_ch7.const import DOMAIN
from custom_components.tenda_ch7.pytenda.client import AuthError

from .conftest import DEVICE

DATA = {CONF_HOST: "192.0.2.10", CONF_USERNAME: "admin", CONF_PASSWORD: "pw"}


async def test_config_flow_success(hass: HomeAssistant):
    with patch("custom_components.tenda_ch7.config_flow._probe", return_value=DEVICE), \
         patch("custom_components.tenda_ch7.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER})
        assert result["type"] is FlowResultType.FORM
        result = await hass.config_entries.flow.async_configure(result["flow_id"], DATA)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "TESTSERIAL"
    assert result["data"] == DATA  # only credentials in data
    # the camera choice asked at setup lands in options, default off
    assert result["result"].options == {"enable_camera": False, "substream": "main"}


async def test_config_flow_custom_name(hass: HomeAssistant):
    with patch("custom_components.tenda_ch7.config_flow._probe", return_value=DEVICE), \
         patch("custom_components.tenda_ch7.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**DATA, "name": "Hofeinfahrt"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].title == "Hofeinfahrt"  # name becomes the entry/device title
    assert result["data"] == DATA  # the name is not stored in data


async def test_config_flow_invalid_auth(hass: HomeAssistant):
    with patch("custom_components.tenda_ch7.config_flow._probe", side_effect=AuthError("x")):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], DATA)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}


async def _setup(hass):
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id="TESTSERIAL", title="Tenda CH7")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_entities_created(hass: HomeAssistant, fake_camera):
    await _setup(hass)
    assert hass.states.get("switch.tenda_ch7_motion_detection").state == "on"
    assert hass.states.get("switch.tenda_ch7_sound_alarm_on_detection").state == "off"
    assert hass.states.get("select.tenda_ch7_night_vision_mode").state == "infrared"
    assert float(hass.states.get("number.tenda_ch7_motion_sensitivity").state) == 60
    assert float(hass.states.get("number.tenda_ch7_image_brightness").state) == 50
    assert float(hass.states.get("number.tenda_ch7_speaker_volume").state) == 100
    assert hass.states.get("switch.tenda_ch7_time_overlay").state == "on"
    assert hass.states.get("switch.tenda_ch7_name_overlay").state == "off"
    assert hass.states.get("button.tenda_ch7_restart") is not None
    assert float(hass.states.get("number.tenda_ch7_brightness_night").state) == 50
    anti = hass.states.get("select.tenda_ch7_anti_flicker")
    assert anti.state == "0" and anti.attributes["options"] == ["0", "1", "2"]
    assert hass.states.get("switch.tenda_ch7_scheduled_auto_reboot").state == "off"
    assert hass.states.get("sensor.tenda_ch7_sd_card_status").state == "no_card"
    assert hass.states.get("sensor.tenda_ch7_device_time") is not None
    assert hass.states.get("binary_sensor.tenda_ch7_clock_drift") is not None


async def test_remove_preset_service(hass: HomeAssistant, fake_camera):
    from .conftest import FakeOnvif
    await _setup(hass)
    await hass.services.async_call(
        "tenda_ch7", "remove_preset",
        {"entity_id": "select.tenda_ch7_ptz_preset", "preset": "Links"}, blocking=True)
    assert FakeOnvif.instances[0].removed == ["2"]  # "Links" -> token 2


async def test_diagnostics_redacts_credentials(hass: HomeAssistant, fake_camera):
    from custom_components.tenda_ch7.diagnostics import async_get_config_entry_diagnostics
    entry = await _setup(hass)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"]["data"]["password"] == "**REDACTED**"
    assert diag["entry"]["data"]["username"] == "**REDACTED**"
    assert diag["device"]["model"] == "CH7"


async def test_volume_write_mirrors_all_formats(hass: HomeAssistant, fake_camera):
    await _setup(hass)
    await hass.services.async_call("number", "set_value",
                                   {"entity_id": "number.tenda_ch7_speaker_volume",
                                    "value": 30}, blocking=True)
    name, payload = fake_camera.instances[0].writes[-1]
    assert name == "Encode"
    vols = [e["Audio"]["AudioOutputVolume"]
            for fmt in ("MainFormat", "ExtraFormat") for e in payload[fmt]]
    assert vols == [30, 30]


async def test_image_setting_writes_inner_dict(hass: HomeAssistant, fake_camera):
    await _setup(hass)
    await hass.services.async_call("number", "set_value",
                                   {"entity_id": "number.tenda_ch7_image_brightness",
                                    "value": 70}, blocking=True)
    cam = fake_camera.instances[0]
    name, payload = cam.writes[-1]
    assert name == "VideoColor"
    assert isinstance(payload, dict) and payload["Brightness"] == 70  # inner dict, not list


async def test_switch_writes_full_table(hass: HomeAssistant, fake_camera):
    await _setup(hass)
    await hass.services.async_call("switch", "turn_on",
                                   {"entity_id": "switch.tenda_ch7_light_alarm_on_detection"},
                                   blocking=True)
    cam = fake_camera.instances[0]
    name, table = cam.writes[-1]
    assert name == "AlertMode"
    assert table["LightAlert"]["AlertType"] == ["VideoHuman", "VideoVehicle"]
    assert table["AuidoAlert"] == cam.tables["AlertMode"]["AuidoAlert"]  # untouched part kept
    assert hass.states.get("switch.tenda_ch7_light_alarm_on_detection").state == "on"


async def test_select_and_number(hass: HomeAssistant, fake_camera):
    await _setup(hass)
    await hass.services.async_call("select", "select_option",
                                   {"entity_id": "select.tenda_ch7_night_vision_mode",
                                    "option": "color"}, blocking=True)
    await hass.services.async_call("number", "set_value",
                                   {"entity_id": "number.tenda_ch7_motion_sensitivity",
                                    "value": 30}, blocking=True)
    cam = fake_camera.instances[0]
    assert cam.tables["NightVision"]["Mode"] == "Color"
    assert cam.tables["MotionDetectWeb"]["detectSettings"]["sensitive"] == 30


async def test_ptz_button_starts_and_stops(hass: HomeAssistant, fake_camera):
    await _setup(hass)
    await hass.services.async_call("button", "press",
                                   {"entity_id": "button.tenda_ch7_move_left"}, blocking=True)
    ptz = [(m, p) for m, p in fake_camera.instances[0].calls if m.startswith("ptz.")]
    assert ("ptz.start", {"channel": 0, "code": "Left", "arg1": 0, "arg2": 4, "arg3": 0}) in ptz
    assert any(m == "ptz.stop" and p["code"] == "Left" for m, p in ptz)


async def test_preset_select_recalls(hass: HomeAssistant, fake_camera):
    from .conftest import FakeOnvif
    await _setup(hass)
    sel = hass.states.get("select.tenda_ch7_ptz_preset")
    assert sel is not None
    assert sel.attributes["options"] == ["Mitte", "Links"]
    await hass.services.async_call("select", "select_option",
                                   {"entity_id": "select.tenda_ch7_ptz_preset",
                                    "option": "Links"}, blocking=True)
    assert FakeOnvif.instances[0].gotos == ["2"]  # "Links" -> token 2


async def test_save_preset_button(hass: HomeAssistant, fake_camera):
    from .conftest import FakeOnvif
    await _setup(hass)
    await hass.services.async_call("button", "press",
                                   {"entity_id": "button.tenda_ch7_save_ptz_preset"}, blocking=True)
    assert len(FakeOnvif.instances[0].saved) == 1  # a preset was created


async def test_unload(hass: HomeAssistant, fake_camera):
    entry = await _setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_options_reload_the_entry(hass: HomeAssistant, fake_camera):
    entry = await _setup(hass)
    before = entry.runtime_data
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        flow["flow_id"], {"enable_camera": False, "substream": "sub"})
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data is not before


async def test_unload_after_the_camera_option_changed(hass: HomeAssistant, fake_camera):
    entry = await _setup(hass)
    hass.config_entries.async_update_entry(entry, options={"enable_camera": True})
    assert await hass.config_entries.async_unload(entry.entry_id)  # camera was never set up
