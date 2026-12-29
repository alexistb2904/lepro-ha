import asyncio
from datetime import timedelta

import pytest
from conftest import LAMP, MODELS, SECOND, add
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util import dt
from lepro_bluetooth import protocol
from lepro_bluetooth.fake import ADDRESS
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.lepro_ha.const import DOMAIN
from custom_components.lepro_ha.diagnostics import async_get_config_entry_diagnostics

LIGHT = "light.lepro_ff"
RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)


async def call(hass, name, domain="light", entity=LIGHT, **data):
    await hass.services.async_call(domain, name, {"entity_id": entity, **data}, blocking=True)
    return hass.states.get(entity)


async def later(hass, seconds=31):
    async_fire_time_changed(hass, dt.utcnow() + timedelta(seconds=seconds))
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_device_manufacturer(hass, device_registry):
    entry = await add(hass)
    devices = dr.async_entries_for_config_entry(device_registry, entry.entry_id)
    assert len(devices) == 1
    assert devices[0].manufacturer == "Lepro"


async def test_power_brightness_and_colors(hass, strips):
    await add(hass)
    points = strips[ADDRESS].points
    assert hass.states.get(LIGHT).state == STATE_ON
    assert (await call(hass, "turn_off")).state == STATE_OFF and points["d1"] == 0
    assert (await call(hass, "turn_on")).state == STATE_ON and points["d1"] == 1
    state = await call(hass, "turn_on", hs_color=[240, 100], brightness=128)
    assert (points["d2"], points["d5"]) == (protocol.COLOR, protocol.hsv(BLUE, 128 / 255))
    assert (state.attributes["color_mode"], state.attributes["hs_color"], state.attributes["brightness"]) == ("hs", (240, 100), 128)
    state = await call(hass, "turn_on", color_temp_kelvin=4600)
    assert (points["d2"], points["d3"], points["d4"]) == (protocol.WHITE, 502, 500)
    assert (state.attributes["color_mode"], state.attributes["color_temp_kelvin"], state.attributes["effect"]) == ("color_temp", 4600, "off")
    await call(hass, "turn_on", brightness=255)
    assert (points["d2"], points["d3"]) == (protocol.WHITE, 1000)


async def test_effects(hass, strips):
    await add(hass)
    strip = strips[ADDRESS]
    assert set(hass.states.get(LIGHT).attributes["effect_list"]) == set(protocol.EFFECTS) - {"solid"} | {"off"}
    state = await call(hass, "turn_on", hs_color=[120, 100], effect="comet")
    assert state.attributes["effect"] == "comet" and state.attributes["hs_color"] == (120, 100)
    state = await call(hass, "turn_on", effect="move")
    assert state.attributes["effect"] == "move" and strip.colors[0] == GREEN and len(set(strip.colors)) == 6
    state = await call(hass, "turn_on", brightness=51)
    assert state.attributes["effect"] == "move" and strip.points["d52"] == 200
    state = await call(hass, "turn_on", hs_color=[0, 100])
    assert state.attributes["effect"] == "off" and strip.colors == [RED] * 25


async def test_own_actions(hass, strips):
    await add(hass)
    strip = strips[ADDRESS]
    await call(hass, "show_colors", DOMAIN, colors=[[255, 0, 0], [0, 0, 255]], effect="move", speed=80, reverse=True, brightness_pct=40)
    look = protocol.read_scene(strip.points["d50"], 25)
    assert (look.colors, look.effect, look.speed, look.reverse, strip.points["d52"]) == (protocol.stretch([RED, BLUE], 25), "move", 80, True, 400)
    scene = "N01:P10001303030F300101U7V3000640000E1;"
    state = await call(hass, "play_scene", DOMAIN, scene=scene)
    assert (strip.points["d50"], strip.points["d52"], state.attributes["effect"]) == (scene, 400, None)
    with pytest.raises(ServiceValidationError):
        await call(hass, "play_scene", DOMAIN, scene="hello")


async def test_a_native_scene_brings_the_look_back(hass, strips):
    await add(hass)
    await call(hass, "turn_on", hs_color=[240, 100], brightness=128, effect="breathe")
    before = strips[ADDRESS].points["d50"], strips[ADDRESS].points["d52"]
    assert await async_setup_component(hass, "scene", {})
    await hass.async_block_till_done()
    await hass.services.async_call("scene", "create", {"scene_id": "kept", "snapshot_entities": [LIGHT]}, blocking=True)
    await call(hass, "turn_on", color_temp_kelvin=2700)
    await hass.services.async_call("scene", "turn_on", {"entity_id": "scene.kept"}, blocking=True)
    assert (strips[ADDRESS].points["d50"], strips[ADDRESS].points["d52"]) == before


async def test_a_bulb_has_colors_and_whites_but_no_segments(hass, strips):
    await add(hass, LAMP)
    bulb, points = "light.lepro_02", strips[LAMP].points
    assert hass.states.async_entity_ids("light") == [bulb]
    state = hass.states.get(bulb)
    assert set(state.attributes["supported_color_modes"]) == {"color_temp", "hs"} and "effect_list" not in state.attributes
    state = await call(hass, "turn_on", entity=bulb, hs_color=[240, 100], brightness=128)
    assert points["d5"] == protocol.hsv(BLUE, 128 / 255) and (state.attributes["color_mode"], state.attributes["brightness"]) == ("hs", 128)
    state = await call(hass, "turn_on", entity=bulb, color_temp_kelvin=4600)
    assert (points["d2"], points["d3"], points["d4"]) == (protocol.WHITE, 502, 500) and state.attributes["color_mode"] == "color_temp"
    assert (await call(hass, "turn_off", entity=bulb)).state == STATE_OFF and points["d1"] == 0


async def test_a_white_bulb_gets_no_colors(hass, strips):
    del strips[LAMP].points["d5"]
    strips[LAMP].points["d2"] = protocol.WHITE
    await add(hass, LAMP)
    assert hass.states.get("light.lepro_02").attributes["supported_color_modes"] == ["color_temp"]


async def test_a_single_white_has_no_temperature(hass, strips, monkeypatch):
    monkeypatch.setitem(MODELS, SECOND, 55)
    points = strips[SECOND].points
    points.update(d2=protocol.WHITE, d4=0)
    await add(hass, SECOND)
    string = "light.lepro_01"
    state = hass.states.get(string)
    assert state.attributes["supported_color_modes"] == ["hs", "white"] and "min_color_temp_kelvin" not in state.attributes
    assert (state.attributes["color_mode"], state.attributes["effect"]) == ("white", "off")
    assert (await call(hass, "turn_on", entity=string, hs_color=[240, 100])).attributes["color_mode"] == "hs" and points["d2"] == protocol.COLOR
    state = await call(hass, "turn_on", entity=string, white=128)
    assert (points["d2"], points["d3"], points["d4"]) == (protocol.WHITE, 502, 0)
    assert (state.attributes["color_mode"], state.attributes["brightness"]) == ("white", 128)
    await call(hass, "turn_on", entity=string, brightness=255)
    assert (points["d2"], points["d3"]) == (protocol.WHITE, 1000)


async def test_a_bulb_without_white_only_gets_colors(hass, monkeypatch):
    monkeypatch.setitem(MODELS, LAMP, 60)
    await add(hass, LAMP)
    assert hass.states.get("light.lepro_02").attributes["supported_color_modes"] == ["hs"]


async def test_the_segments_of_string_lights_are_bulbs(hass, monkeypatch):
    monkeypatch.setitem(MODELS, SECOND, 55)
    await add(hass, SECOND)
    assert hass.states.get("light.lepro_01_bulb_01").name == "Lepro 01 Bulb 01"
    assert hass.states.get("light.lepro_01_segment_01") is None


async def test_several_lights_stay_apart(hass, strips):
    entries = [await add(hass), await add(hass, SECOND)]
    await call(hass, "turn_off", entity="light.lepro_01")
    assert (strips[ADDRESS].points["d1"], strips[SECOND].points["d1"]) == (1, 0)
    await hass.config_entries.async_unload(entries[0].entry_id)
    assert not strips[ADDRESS].links[-1].is_connected and strips[SECOND].links[-1].is_connected


async def test_a_lost_light_comes_back(hass, strips):
    await add(hass)
    strip = strips[ADDRESS]
    strip.reachable = False
    strip.cut()
    assert hass.states.get(LIGHT).state == STATE_UNAVAILABLE
    await later(hass)
    assert hass.states.get(LIGHT).state == STATE_UNAVAILABLE
    strip.reachable = True
    await later(hass, 70)
    assert hass.states.get(LIGHT).state == STATE_ON


async def test_a_change_made_elsewhere_is_noticed(hass, strips):
    await add(hass)
    strips[ADDRESS].links[-1].report({"d1": 0})
    assert hass.states.get(LIGHT).state == STATE_OFF
    strips[ADDRESS].points["d1"] = 1
    await later(hass)
    assert hass.states.get(LIGHT).state == STATE_ON


async def test_a_light_out_of_reach_is_tried_again(hass, strips):
    strips[ADDRESS].reachable = False
    entry = await add(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    strips[ADDRESS].reachable = True
    await later(hass, 60)
    assert entry.state is ConfigEntryState.LOADED
    strips[ADDRESS].reachable = False
    strips[ADDRESS].links[-1].is_connected = False
    with pytest.raises(HomeAssistantError, match="did not answer"):
        await call(hass, "turn_off")


async def test_diagnostics_hold_no_address(hass):
    found = await async_get_config_entry_diagnostics(hass, await add(hass))
    assert (found["product_id"], found["support"], found["leds"]) == (45, "tested", 25)
    assert ADDRESS not in str(found) and "EEFF" not in str(found)


async def test_segments(hass, strips):
    await add(hass)
    strip, segment = strips[ADDRESS], "light.lepro_ff_segment_{:02}".format
    await call(hass, "turn_on", hs_color=[240, 100], brightness_pct=50)
    assert hass.states.get(segment(25)).attributes["hs_color"] == (240, 100)
    state = await call(hass, "turn_on", entity=segment(3), hs_color=[0, 100], brightness=128)
    assert strip.colors == [BLUE] * 2 + [(128, 0, 0)] + [BLUE] * 22 and strip.points["d52"] == 502
    assert (state.attributes["brightness"], state.attributes["hs_color"]) == (128, (0, 100))
    await call(hass, "turn_on", brightness_pct=20)
    assert strip.colors[2] == (128, 0, 0) and strip.points["d52"] == 200
    assert (await call(hass, "turn_off", entity=segment(3))).state == STATE_OFF and strip.colors[2] == (0, 0, 0)
    await call(hass, "turn_on", entity=segment(3))
    assert strip.colors[2] == (128, 0, 0)
    look = strip.points["d50"]
    await call(hass, "turn_off")
    assert hass.states.get(segment(1)).state == STATE_OFF
    await call(hass, "turn_on")
    assert strip.points["d50"] == look and hass.states.get(segment(1)).state == STATE_ON
    await call(hass, "turn_off")
    await call(hass, "turn_on", entity=segment(1), hs_color=[120, 100])
    assert strip.points["d1"] == 1 and strip.colors == [GREEN] + [(0, 0, 0)] * 24


async def test_many_segments_leave_together(hass, strips):
    await add(hass)
    strip, every = strips[ADDRESS], [f"light.lepro_ff_segment_{i:02}" for i in range(1, 26)]
    strip.got.clear()
    await hass.services.async_call("light", "turn_on", {"entity_id": every, "hs_color": [120, 100]}, blocking=True)
    assert strip.colors == [GREEN] * 25 and len(strip.got) == 1
    look = strip.points["d50"]
    await hass.services.async_call("light", "turn_off", {"entity_id": every}, blocking=True)
    assert strip.points["d1"] == 0 and strip.points["d50"] == look and len(strip.got) == 2


async def test_a_slider_builds_no_queue(hass, strips):
    await add(hass)
    strip = strips[ADDRESS]
    await call(hass, "turn_on", hs_color=[240, 100])
    strip.got.clear()
    strip.delay = 0.05
    await asyncio.gather(*(call(hass, "turn_on", brightness=level) for level in range(100, 130)))
    assert len(strip.got) == 2 and hass.states.get(LIGHT).attributes["brightness"] == 129
