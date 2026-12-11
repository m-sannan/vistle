"""Key backend for platforms Vistle does not ship on (Linux CI). Presses nothing."""
from typing import List

VK_MAP = {
    "ctrl": 0x11, "control": 0x11, "shift": 0x10,
    "alt": 0x12, "menu": 0x12, "opt": 0x12, "option": 0x12,
    "win": 0x5B, "windows": 0x5B, "super": 0x5B, "meta": 0x5B, "cmd": 0x5B, "command": 0x5B,
    "space": 0x20, "enter": 0x0D, "return": 0x0D, "tab": 0x09,
    "esc": 0x1B, "escape": 0x1B, "backspace": 0x08, "delete": 0x2E, "del": 0x2E,
    "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "capslock": 0x14,
}
for _i in range(1, 25):
    VK_MAP[f"f{_i}"] = 0x70 + (_i - 1)
for _c in "abcdefghijklmnopqrstuvwxyz":
    VK_MAP[_c] = ord(_c.upper())
for _d in "0123456789":
    VK_MAP[_d] = ord(_d)

DISMISS_KEYS = [0x1B, 0x0D]


def send_chord(vk_codes: List[int]) -> bool:
    print(f"[Vistle Hotkey] (no key backend on this platform) would press {vk_codes}")
    return True


def is_key_down(vk: int) -> bool:
    return False


def accessibility_trusted(prompt: bool = False) -> bool:
    return True
