"""Which microphone is the system default right now?

PortAudio (behind sounddevice) reads the device list once, when it starts, so it
never notices a headset or AirPods plugged in later. Vistle asks the OS directly
for the current default input and compares it with the one it opened.

default_input_id() returns an opaque string that changes when the default input
changes, or None when it can't tell (any error, or an unsupported platform). None
always means "don't switch", so a failure here can never make Vistle deaf.
"""
import sys
from typing import Optional


def _mac_default_input_id() -> Optional[str]:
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
    addr = Address(fourcc("dIn "), fourcc("glob"), 0)  # kAudioHardwarePropertyDefaultInputDevice
    if ca.AudioObjectGetPropertyData(1, ctypes.byref(addr), 0, None, ctypes.byref(size), ctypes.byref(device)) != 0:
        return None
    return f"coreaudio:{device.value}" if device.value else None


def _windows_default_input_id() -> Optional[str]:
    """IMMDeviceEnumerator::GetDefaultAudioEndpoint(eCapture, eConsole)->GetId()."""
    import ctypes

    ole32 = ctypes.WinDLL("ole32")
    ole32.CoTaskMemFree.restype = None
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16),
                    ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]

    def guid(text: str) -> GUID:
        g = GUID()
        if ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(g)) != 0:
            raise OSError(f"bad GUID {text}")
        return g

    def method(obj: ctypes.c_void_p, index: int, restype, *argtypes):
        vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
        fn = proto(vtbl[index])
        return lambda *args: fn(obj, *args)

    COINIT_MULTITHREADED = 0x0
    CLSCTX_ALL = 0x17
    E_CAPTURE, E_CONSOLE = 1, 0

    hr = ole32.CoInitializeEx(None, COINIT_MULTITHREADED) & 0xFFFFFFFF
    must_uninit = hr in (0, 1)  # S_OK or S_FALSE; RPC_E_CHANGED_MODE means COM is already set up here
    enumerator = ctypes.c_void_p()
    device = ctypes.c_void_p()
    try:
        clsid = guid("{BCDE0395-E52F-467C-8E3D-C4579291692E}")  # MMDeviceEnumerator
        iid = guid("{A95664D2-9614-4F35-A746-DE8DB63617E6}")    # IMMDeviceEnumerator
        if ole32.CoCreateInstance(ctypes.byref(clsid), None, CLSCTX_ALL,
                                  ctypes.byref(iid), ctypes.byref(enumerator)) != 0 or not enumerator:
            return None
        get_default = method(enumerator, 4, ctypes.c_long, ctypes.c_int, ctypes.c_int,
                             ctypes.POINTER(ctypes.c_void_p))
        if get_default(E_CAPTURE, E_CONSOLE, ctypes.byref(device)) != 0 or not device:
            return None  # E_NOTFOUND: no microphone at all
        raw = ctypes.c_void_p()
        get_id = method(device, 5, ctypes.c_long, ctypes.POINTER(ctypes.c_void_p))
        if get_id(ctypes.byref(raw)) != 0 or not raw:
            return None
        try:
            return "mmdevice:" + ctypes.wstring_at(raw.value)
        finally:
            ole32.CoTaskMemFree(raw)
    finally:
        if device:
            method(device, 2, ctypes.c_ulong)()      # IUnknown::Release
        if enumerator:
            method(enumerator, 2, ctypes.c_ulong)()
        if must_uninit:
            ole32.CoUninitialize()


_reported_error = False


def default_input_id() -> Optional[str]:
    global _reported_error
    try:
        if sys.platform == "win32":
            return _windows_default_input_id()
        if sys.platform == "darwin":
            return _mac_default_input_id()
    except Exception as e:
        if not _reported_error:  # the watchdog asks every few seconds; log once
            _reported_error = True
            print(f"[Vistle Audio] Could not read the default microphone: {e}")
    return None
