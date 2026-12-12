"""Which other apps are using the microphone right now.

Vistle pauses after it presses a dictation shortcut. The cleanest sign that
dictation is over is that the dictation app lets go of the mic.

  Windows: Windows records, per app, when it last opened and closed the mic
           (HKCU ...\\CapabilityAccessManager\\ConsentStore\\microphone). An app
           has the mic open while LastUsedTimeStop == 0 or Start > Stop.
  macOS:   CoreAudio says whether the default input device is running in any
           process (kAudioDevicePropertyDeviceIsRunningSomewhere). Vistle must
           release its own stream first, or it would always report "in use".

Each reader is a function returning a list of names of apps using the mic.
create_reader() returns None where Vistle has no reader (Linux CI).
"""
import os
import sys
from typing import Callable, List, Optional

# macOS reports Vistle's just-closed stream as "running" for a moment, so the
# "who has the mic" snapshot re-reads for up to this long while it looks busy.
SNAPSHOT_SETTLE = 0.6 if sys.platform == "darwin" else 0.0

MIC_KEY = r"Software\Microsoft\Windows\CapabilityAccessManager\ConsentStore\microphone"


def _qword(key, name: str) -> int:
    import winreg
    try:
        value, _kind = winreg.QueryValueEx(key, name)
        return int(value)
    except OSError:
        return 0


def _app_is_using(start: int, stop: int) -> bool:
    return (start > 0 and stop == 0) or start > stop


def windows_mic_apps(exclude: Optional[List[str]] = None) -> List[str]:
    """Names of apps (other than Vistle) with the mic open, from the consent store."""
    import winreg
    skip = {"vistle.exe", os.path.basename(sys.executable).lower()}
    skip.update(x.lower() for x in (exclude or []))
    using: List[str] = []

    def check(parent, subname: str, label: str):
        try:
            with winreg.OpenKey(parent, subname) as sub:
                if _app_is_using(_qword(sub, "LastUsedTimeStart"), _qword(sub, "LastUsedTimeStop")):
                    # NonPackaged names are paths with "\" written as "#".
                    if label.lower().rsplit("#", 1)[-1] not in skip:
                        using.append(label)
        except OSError:
            pass

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, MIC_KEY) as root:
            i = 0
            while True:
                try:
                    name = winreg.EnumKey(root, i)
                except OSError:
                    break
                i += 1
                if name == "NonPackaged":
                    with winreg.OpenKey(root, name) as np_key:
                        j = 0
                        while True:
                            try:
                                app = winreg.EnumKey(np_key, j)
                            except OSError:
                                break
                            j += 1
                            check(np_key, app, app)
                else:
                    check(root, name, name)
    except OSError:
        pass
    return using


def mac_mic_apps() -> List[str]:
    """["(another app)"] when the default input device is running in any process."""
    import ctypes

    ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")

    class Address(ctypes.Structure):
        _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]

    def fourcc(text: str) -> int:
        return int.from_bytes(text.encode("ascii"), "big")

    ca.AudioObjectGetPropertyData.argtypes = [
        ctypes.c_uint32, ctypes.POINTER(Address), ctypes.c_uint32, ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p,
    ]
    ca.AudioObjectGetPropertyData.restype = ctypes.c_int32

    device = ctypes.c_uint32(0)
    size = ctypes.c_uint32(4)
    addr = Address(fourcc("dIn "), fourcc("glob"), 0)  # default input device
    if ca.AudioObjectGetPropertyData(1, ctypes.byref(addr), 0, None, ctypes.byref(size), ctypes.byref(device)) != 0 or not device.value:
        raise OSError("no default input device")
    running = ctypes.c_uint32(0)
    size = ctypes.c_uint32(4)
    addr = Address(fourcc("gone"), fourcc("glob"), 0)  # DeviceIsRunningSomewhere
    if ca.AudioObjectGetPropertyData(device.value, ctypes.byref(addr), 0, None, ctypes.byref(size), ctypes.byref(running)) != 0:
        raise OSError("could not read DeviceIsRunningSomewhere")
    return ["(another app)"] if running.value else []


def create_reader() -> Optional[Callable[[], List[str]]]:
    if sys.platform == "win32":
        return windows_mic_apps
    if sys.platform == "darwin":
        return mac_mic_apps
    return None
