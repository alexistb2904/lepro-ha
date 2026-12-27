from __future__ import annotations

import colorsys
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_HS_COLOR,
    ATTR_WHITE,
    EFFECT_OFF,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util.color import color_hs_to_RGB, color_RGB_to_hs
from lepro_bluetooth import protocol
from lepro_bluetooth.models import LIMITED
from lepro_bluetooth.protocol import BLACK, Color

from .const import DOMAIN
from .coordinator import LeproConfigEntry, LeproCoordinator

# The coordinator puts the orders in line itself.
PARALLEL_UPDATES = 0
STILL = "solid"
WHITE: Color = (255, 255, 255)
EVERYTHING = frozenset({ATTR_BRIGHTNESS, ATTR_COLOR_TEMP_KELVIN, ATTR_HS_COLOR, ATTR_WHITE, ATTR_EFFECT, "look"})
# These answer with a temperature (d4) like the others, but their white LEDs have a single one.
ONE_WHITE = {"ZB1"}
# On these, a segment is a bulb.
STRINGS = {"ZB1"}
# With a single color, these would look like a still strip.
SEVERAL_COLORS = {"move", "gradient", "circle", "center", "twinkle", "alternate", "flow"}


async def async_setup_entry(hass: HomeAssistant, entry: LeproConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    coordinator, added = entry.runtime_data, False

    @callback
    def add() -> None:
        # What a strip can do is only known once it answered, which may come after a start without a connection.
        nonlocal added
        if added or coordinator.data is None:
            return
        added = True
        light = LeproLight(coordinator)
        async_add_entities([light])
        if light.supported_features & LightEntityFeature.EFFECT:
            async_add_entities(LeproSegment(coordinator, i, light.device_info) for i in range(coordinator.strip.count))

    entry.async_on_unload(coordinator.async_add_listener(add))
    add()


def rainbow(color: Color) -> list[Color]:
    hue, saturation, _ = colorsys.rgb_to_hsv(*(part / 255 for part in color))
    turns = [colorsys.hsv_to_rgb((hue + i / 6) % 1, saturation if saturation > 0.1 else 1, 1) for i in range(6)]
    return [tuple(round(part * 255) for part in turn) for turn in turns]


class LeproLight(CoordinatorEntity[LeproCoordinator], LightEntity):
    _attr_has_entity_name = True
    _attr_name = None
    _attr_translation_key = "strip"
    _attr_min_color_temp_kelvin = protocol.WARM
    _attr_max_color_temp_kelvin = protocol.COLD

    def __init__(self, coordinator: LeproCoordinator) -> None:
        super().__init__(coordinator)
        strip = self.strip = coordinator.strip
        self._attr_unique_id = coordinator.config_entry.unique_id
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, strip.address)},
            name=coordinator.config_entry.title,
            manufacturer="alexistb2904",
            model=f"Lepro {strip.found.model}" if strip.found.model else None,
            model_id=str(strip.found.pid) if strip.found.pid else None,
            sw_version=strip.info.firmware or None,
            hw_version=strip.info.hardware or None,
        )
        self._white = ColorMode.WHITE if strip.found.model in ONE_WHITE else ColorMode.COLOR_TEMP
        modes = {mode for key, mode in (("d4", self._white), ("d5", ColorMode.HS)) if key in strip.raw}
        self._attr_supported_color_modes = modes or {ColorMode.BRIGHTNESS}
        if strip.found.support == LIMITED:
            self._attr_translation_key = None
        elif "d50" in strip.raw:
            self._attr_supported_features = LightEntityFeature.EFFECT
            self._attr_effect_list = [EFFECT_OFF, *(name for name in protocol.EFFECTS if name != STILL)]
        self._adopt()

    def _adopt(self) -> None:
        state, modes = self.coordinator.data, self._attr_supported_color_modes
        self._attr_is_on = state.on
        self._attr_brightness = max(1, round(state.level * 255))
        self._attr_color_temp_kelvin = state.kelvin or None
        self._attr_hs_color = color_RGB_to_hs(*next(filter(any, state.colors), BLACK)) if state.colors else None
        wanted = self._white if state.kelvin else ColorMode.HS
        self._attr_color_mode = wanted if wanted in modes else next(iter(modes))
        if self._attr_supported_features & LightEntityFeature.EFFECT:
            self._attr_effect = EFFECT_OFF if state.kelvin or state.effect == STILL else state.effect or None

    @callback
    def _handle_coordinator_update(self) -> None:
        self._adopt()
        super()._handle_coordinator_update()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.order(EVERYTHING & kwargs.keys(), lambda: self._show(**kwargs))

    async def _show(self, **kwargs: Any) -> None:
        now, effect = self.coordinator.data, kwargs.get(ATTR_EFFECT)
        level = kwargs[ATTR_BRIGHTNESS] / 255 if ATTR_BRIGHTNESS in kwargs else None
        if ATTR_COLOR_TEMP_KELVIN in kwargs:
            await self.strip.white(kwargs[ATTR_COLOR_TEMP_KELVIN], now.level if level is None else level)
        elif ATTR_WHITE in kwargs:
            await self.strip.white(protocol.WARM, kwargs[ATTR_WHITE] / 255)
        elif ATTR_HS_COLOR in kwargs or effect:
            colors = [color_hs_to_RGB(*kwargs[ATTR_HS_COLOR])] if ATTR_HS_COLOR in kwargs else now.colors or [WHITE]
            if effect in SEVERAL_COLORS and len(set(colors)) == 1:
                colors = rainbow(colors[0])
            await self.strip.show(colors, level, self._known(effect), now.speed, now.reverse)
        elif level is not None:
            await self.strip.dim(level)
        else:
            await self.strip.power(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.order(EVERYTHING, lambda: self.strip.power(False))

    def _known(self, effect: str | None) -> str:
        return STILL if effect in (None, EFFECT_OFF) else effect

    async def async_show_colors(self, colors: list[Color], effect: str, speed: int, reverse: bool, brightness_pct: int | None = None) -> None:
        level = None if brightness_pct is None else brightness_pct / 100
        await self.coordinator.order(EVERYTHING, lambda: self.strip.show(colors, level, self._known(effect), speed, reverse))

    async def async_play_scene(self, scene: str, brightness_pct: int | None = None) -> None:
        try:
            text = protocol.check_scene(scene)
        except ValueError as error:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="bad_scene", translation_placeholders={"reason": str(error)}) from error

        async def work() -> None:
            level = self.coordinator.data.level if brightness_pct is None else brightness_pct / 100
            await self.strip.write({"d1": 1, "d2": protocol.SCENE, "d50": text, **protocol.brightness(protocol.SCENE, level, {})})

        await self.coordinator.order(EVERYTHING, work)


class LeproSegment(CoordinatorEntity[LeproCoordinator], LightEntity):
    """One segment. Its brightness is a share of the brightness of the whole strip."""

    _attr_has_entity_name = True
    _attr_translation_key = "segment"
    _attr_color_mode = ColorMode.HS
    _attr_supported_color_modes = {ColorMode.HS}
    # Keeps the segments out of orders given to a room or by voice, which already reach the whole strip.
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: LeproCoordinator, segment: int, device: DeviceInfo) -> None:
        super().__init__(coordinator)
        self._segment, self._last = segment, WHITE
        if coordinator.strip.found.model in STRINGS:
            self._attr_translation_key = "bulb"
        self._attr_unique_id = f"{coordinator.config_entry.unique_id}_{segment + 1}"
        self._attr_translation_placeholders = {"number": f"{segment + 1:02}"}
        self._attr_device_info = device
        self._adopt()

    def _adopt(self) -> None:
        color = self.coordinator.segments[self._segment]
        self._attr_is_on = color != BLACK
        if self._attr_is_on:
            self._last = color
            self._attr_brightness, self._attr_hs_color = max(color), color_RGB_to_hs(*color)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._adopt()
        super()._handle_coordinator_update()

    async def async_turn_on(self, **kwargs: Any) -> None:
        hue = kwargs.get(ATTR_HS_COLOR) or color_RGB_to_hs(*self._last)
        level = kwargs.get(ATTR_BRIGHTNESS, max(self._last)) / 255
        await self.coordinator.paint(self._segment, tuple(max(1, round(part * level)) if part else 0 for part in color_hs_to_RGB(*hue)))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.paint(self._segment, BLACK)
