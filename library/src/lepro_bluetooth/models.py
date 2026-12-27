from __future__ import annotations

TESTED, EXPECTED, LIMITED, REFUSED = "tested", "expected", "limited", "refused"

STRIPS = {
    "S1": (46, 73, 74, 75),
    "S1-5": (45,),
    "S2": (101, 102, 103),
    "N1": (42, 44, 72),
    "SW1": (104, 105, 106, 107, 108),
    "OE1": (88,),
    "PG1": (63, 109, 110),
    "E1": (68, 69, 70, 115, 116),
    "EE1": (96, 97, 98, 99, 100, 117, 118),
    "ZB1": (55,),
    "WL1": (50,),
    "STV1": (47, 111, 112),
}
OTHERS = {
    "O1 lamp": (59,),
    "TB1 lamp": (58, 87),
    "TB2 lamp": (57,),
    "T1 ceiling lamp": (41, 64, 94),
    "B1": (34, 35, 49, 52, 53, 54, 65),
    "B2": (84, 85),
    "B3": (92, 93, 119),
    "BC1": (38, 56, 67),
    "BG1": (37, 39),
    "BP1": (43, 48),
    "BR1": (36, 66, 90),
    "BR2": (91,),
    "R2": (40, 51, 61, 62),
    "F1": (60, 89),
    "F2": (120, 121, 122),
    "SE1": (76,),
    "ZC1": (71,),
}
WIFI_ONLY = 33
PLUGS = (77, 78, 79, 82, 83, 86)
CAMERAS = (95, 113, 114, 123)
NAMES = {pid: name for table in (STRIPS, OTHERS) for name, pids in table.items() for pid in pids} | dict.fromkeys(PLUGS, "P1 plug")

ADJUSTABLE, WARM_ONLY, NO_WHITE = "adjustable", "warm", "none"
# These answer with a temperature (d4) like the others, whatever their LEDs can do, so only the model tells.
WHITES = {"ZB1": WARM_ONLY} | dict.fromkeys(("TB1 lamp", "TB2 lamp", "F1", "F2", "SE1", "ZC1"), NO_WHITE)
# On these, a segment is a bulb.
STRINGS = {"ZB1", "E1", "EE1", "PG1"}


def name_of(pid: int) -> str:
    return NAMES.get(pid) or (f"product {pid}" if pid else "")


def refusal(pid: int, version: int = 2) -> str:
    if version == 1:
        return "This Lepro device speaks an older protocol that is not supported."
    if 0 < pid <= WIFI_ONLY:
        return "This Lepro model only works over Wi-Fi with the Lepro servers. It can't be controlled over Bluetooth."
    if pid in CAMERAS:
        return "This Lepro device is a camera, not a light."
    return "This Lepro device is a plug, not a light." if pid in PLUGS else ""


def white(pid: int) -> str:
    return WHITES.get(name_of(pid), ADJUSTABLE)


def support(pid: int, version: int = 2) -> str:
    if refusal(pid, version):
        return REFUSED
    if pid == 45:
        return TESTED
    return EXPECTED if any(pid in pids for pids in STRIPS.values()) else LIMITED
