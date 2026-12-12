"""Windows key backend: Win32 SendInput and GetAsyncKeyState (unchanged from v0.1)."""
import ctypes
from ctypes import wintypes
import time
from typing import List

user32 = ctypes.windll.user32
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = wintypes.SHORT
user32.SendInput.argtypes = [wintypes.UINT, ctypes.c_void_p, ctypes.c_int]
user32.SendInput.restype = wintypes.UINT

PUL = ctypes.POINTER(ctypes.c_ulong)

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", PUL),
    ]

class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_ulong),
        ("wParamL", ctypes.c_short),
        ("wParamH", ctypes.c_ushort),
    ]

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", PUL),
    ]

class INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("ki", KEYBDINPUT),
        ("mi", MOUSEINPUT),
        ("hi", HARDWAREINPUT),
    ]

class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_ulong),
        ("union", INPUT_UNION),
    ]

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_EXTENDEDKEY = 0x0001

VK_MAP = {
    "ctrl": 0x11, "control": 0x11,
    "shift": 0x10,
    "alt": 0x12, "menu": 0x12,
    "win": 0x5B, "windows": 0x5B, "super": 0x5B, "meta": 0x5B,
    "space": 0x20,
    "enter": 0x0D, "return": 0x0D,
    "tab": 0x09,
    "esc": 0x1B, "escape": 0x1B,
    "backspace": 0x08,
    "delete": 0x2E, "del": 0x2E,
    "insert": 0x2D,
    "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "capslock": 0x14,
}

for i in range(1, 25):
    VK_MAP[f"f{i}"] = 0x70 + (i - 1)

for c in "abcdefghijklmnopqrstuvwxyz":
    VK_MAP[c] = ord(c.upper())
for d in "0123456789":
    VK_MAP[d] = ord(d)

# Cross-platform spellings so a Mac-style spec still works on Windows.
VK_MAP.update({"cmd": 0x5B, "command": 0x5B, "opt": 0x12, "option": 0x12})

DISMISS_KEYS = [0x1B, 0x0D]  # Escape, Enter


def _send_input(inputs: List[INPUT]):
    n = len(inputs)
    arr = (INPUT * n)(*inputs)
    sent = ctypes.windll.user32.SendInput(n, ctypes.byref(arr), ctypes.sizeof(INPUT))
    if sent != n:
        # 0 usually means another process blocked the input (UIPI) or a bad struct size.
        print(f"[Vistle Keys] SendInput delivered {sent} of {n} events (error {ctypes.GetLastError()})")
    return sent


def _create_key_input(vk: int, is_up: bool) -> INPUT:
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.union.ki.wVk = vk
    inp.union.ki.wScan = 0
    inp.union.ki.dwFlags = KEYEVENTF_KEYUP if is_up else 0
    inp.union.ki.time = 0
    inp.union.ki.dwExtraInfo = ctypes.POINTER(ctypes.c_ulong)()
    return inp


def send_chord(vk_codes: List[int]) -> bool:
    """Press and release the chord. True when Windows accepted every event."""
    # Same delivery as v0.1 (which worked); only the result is logged now.
    sent = _send_input([_create_key_input(vk, is_up=False) for vk in vk_codes])
    time.sleep(0.04)
    sent += _send_input([_create_key_input(vk, is_up=True) for vk in reversed(vk_codes)])
    expected = len(vk_codes) * 2
    print(f"[Vistle Keys] Sent chord {[hex(v) for v in vk_codes]}: {sent} of {expected} events accepted")
    return sent == expected


def is_key_down(vk: int) -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


def accessibility_trusted(prompt: bool = False) -> bool:
    return True
