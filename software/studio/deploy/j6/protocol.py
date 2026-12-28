"""Shared Studio and J6 socket command validation. No hardware dependencies."""
SCENES = ("aurora", "sunset", "tide", "neon", "prism")
DUAL = ("fade", "alternate")
EFFECTS = ("solid", "blink", "breathe", "double", "heartbeat", "comet", "firefly", "candle",
           "rainbow", *DUAL, *SCENES)
MAX_HZ = {"double": 1, "heartbeat": 1, "alternate": 1, "prism": .3, "neon": .5, "tide": .5, "sunset": .5, "aurora": .5}


def check_board(model, compatible):
    identifiers = compatible.split('\0')
    supported = 'radxa,zero-3w' in identifiers or (
        model == 'Radxa ZERO 3' and 'radxa,zero3-aic8800ds2' in identifiers)
    if not supported or 'rockchip,rk3566' not in identifiers:
        raise RuntimeError("主板型号不匹配，需要 Radxa ZERO 3W / RK3566。")


def valid_color(values):
    return (isinstance(values, list) and len(values) == 3 and any(values)
            and all(type(value) is int and 0 <= value <= 255 for value in values))


def validate(command):
    if not isinstance(command, dict):
        raise ValueError
    action = command.get("action")
    if action in ("off", "status"):
        if set(command) != {"action"}:
            raise ValueError
        return
    if action not in (*EFFECTS, "test"):
        raise ValueError
    keys = {"action", "level"}
    if type(command.get("level")) is not int or not 1 <= command["level"] <= 100:
        raise ValueError
    if action == "test":
        if set(command) != keys:
            raise ValueError
        return
    keys.add("rgb")
    if action != "solid":
        keys.add("hz")
        frequency = command.get("hz")
        maximum = MAX_HZ.get(action, 2)
        if type(frequency) not in (int, float) or not 0.1 <= frequency <= maximum:
            raise ValueError
    if action in DUAL:
        keys.add("secondary")
        if not valid_color(command.get("secondary")):
            raise ValueError
    if set(command) != keys or not valid_color(command["rgb"]):
        raise ValueError
