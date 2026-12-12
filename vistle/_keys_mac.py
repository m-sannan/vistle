"""macOS key backend: Quartz CGEvent posting and key-state polling.

Posting keys needs Accessibility permission for Vistle
(System Settings > Privacy & Security > Accessibility). Without it macOS
drops the events silently, so the page shows a hint until it is granted.
"""
import time
from typing import List

try:
    import Quartz
except Exception as exc:  # pragma: no cover - only on a broken Mac install
    Quartz = None
    print(f"[Vistle Hotkey] Quartz unavailable: {exc}")

# ANSI virtual key codes (Carbon kVK_*). Windows names map to the Mac key
# that plays the same role: win/windows/super/meta -> Command.
VK_MAP = {
    "ctrl": 59, "control": 59,
    "shift": 56,
    "alt": 58, "opt": 58, "option": 58, "menu": 58,
    "cmd": 55, "command": 55, "win": 55, "windows": 55, "super": 55, "meta": 55,
    "fn": 63,
    "space": 49,
    "enter": 36, "return": 36,
    "tab": 48,
    "esc": 53, "escape": 53,
    "backspace": 51,
    "delete": 117, "del": 117,
    "insert": 114,
    "home": 115, "end": 119,
    "pageup": 116, "pagedown": 121,
    "up": 126, "down": 125, "left": 123, "right": 124,
    "capslock": 57,
}
_LETTERS = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9,
    "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "o": 31, "u": 32,
    "i": 34, "p": 35, "l": 37, "j": 38, "k": 40, "n": 45, "m": 46,
}
_DIGITS = {"1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "9": 25, "7": 26, "8": 28, "0": 29}
_FKEYS = [122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111,
          105, 107, 113, 106, 64, 79, 80, 90]
VK_MAP.update(_LETTERS)
VK_MAP.update(_DIGITS)
for _i, _code in enumerate(_FKEYS, start=1):
    VK_MAP[f"f{_i}"] = _code

DISMISS_KEYS = [53, 36]  # Escape, Return

# Modifier key code -> CGEventFlags bit.
_MOD_FLAGS = {
    56: 0x00020000,  # shift
    59: 0x00040000,  # control
    58: 0x00080000,  # option
    55: 0x00100000,  # command
    63: 0x00800000,  # fn (secondary fn)
}


def _post(source, code: int, down: bool, flags: int):
    ev = Quartz.CGEventCreateKeyboardEvent(source, code, down)
    if code in _MOD_FLAGS:
        Quartz.CGEventSetType(ev, Quartz.kCGEventFlagsChanged)
    Quartz.CGEventSetFlags(ev, flags)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


def send_chord(vk_codes: List[int]) -> bool:
    """Post the chord. True when every event was posted; errors are raised to the caller."""
    if Quartz is None:
        print("[Vistle Hotkey] Cannot press keys: Quartz is missing.")
        return False
    source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
    flags = 0
    for code in vk_codes:
        flags |= _MOD_FLAGS.get(code, 0)
        _post(source, code, True, flags)
        time.sleep(0.008)
    time.sleep(0.04)
    for code in reversed(vk_codes):
        flags &= ~_MOD_FLAGS.get(code, 0)
        _post(source, code, False, flags)
        time.sleep(0.008)
    return True


def is_key_down(code: int) -> bool:
    if Quartz is None:
        return False
    try:
        return bool(Quartz.CGEventSourceKeyState(Quartz.kCGEventSourceStateHIDSystemState, code))
    except Exception:
        return False


def is_fn_down() -> bool:
    """True while the Fn key is held (the secondary-fn flag). Wispr Flow starts and stops on it."""
    if Quartz is None:
        return False
    try:
        flags = Quartz.CGEventSourceFlagsState(Quartz.kCGEventSourceStateHIDSystemState)
        return bool(flags & 0x00800000)
    except Exception:
        return False


def accessibility_trusted(prompt: bool = False) -> bool:
    """True when macOS lets Vistle post key presses. prompt=True shows the system dialog."""
    try:
        from ApplicationServices import AXIsProcessTrustedWithOptions, kAXTrustedCheckOptionPrompt
        return bool(AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: bool(prompt)}))
    except Exception:
        try:
            from ApplicationServices import AXIsProcessTrusted
            return bool(AXIsProcessTrusted())
        except Exception:
            return False
