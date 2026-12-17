from __future__ import annotations

import os
import sys
from pathlib import Path

APP_ID = "InkBeat.Studio"
NAME = "InkBeat"
_FMTID = "{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"
PID_RELAUNCH_COMMAND, PID_RELAUNCH_ICON, PID_RELAUNCH_NAME, PID_APP_ID = 2, 3, 4, 5


def set_process_id() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        return ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(APP_ID)) == 0
    except Exception:
        return False


def launcher(root: Path) -> tuple[str, str]:
    exe = root / "InkBeat.exe"
    icon = root / "app" / "ui" / "inkbeat.ico"
    if exe.exists():
        return f'"{exe}"', f"{exe},0"
    return f'"{sys.executable}" "{root / "run.py"}"', str(icon)


def own_windows() -> list[int]:
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    pid = os.getpid()
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):
            out.append(int(hwnd))
        return True

    user32.EnumWindows(cb, 0)
    return out


def _com():
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("d1", ctypes.c_ulong), ("d2", ctypes.c_ushort), ("d3", ctypes.c_ushort), ("d4", ctypes.c_ubyte * 8)]

    class PROPERTYKEY(ctypes.Structure):
        _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]

    class PROPVARIANT(ctypes.Structure):
        _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                    ("ptr", ctypes.c_void_p), ("pad", ctypes.c_void_p)]

    ole32 = ctypes.windll.ole32

    def guid(s):
        g = GUID()
        ole32.CLSIDFromString(ctypes.c_wchar_p(s), ctypes.byref(g))
        return g

    def method(obj, idx, *argtypes):
        vtbl = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(vtbl[idx])

    return ctypes, wintypes, GUID, PROPERTYKEY, PROPVARIANT, guid, method


IID_PROPSTORE = "{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}"


def _set_props(store, values: list) -> bool:
    ctypes, wintypes, GUID, PROPERTYKEY, PROPVARIANT, guid, method = _com()
    fmt = guid(_FMTID)
    set_value = method(store, 6, ctypes.POINTER(PROPERTYKEY), ctypes.POINTER(PROPVARIANT))
    keep, ok = [], True
    for pid, value in values:
        buf = ctypes.create_unicode_buffer(value)
        keep.append(buf)
        pv = PROPVARIANT(vt=31, ptr=ctypes.cast(buf, ctypes.c_void_p))
        ok = set_value(store, ctypes.byref(PROPERTYKEY(fmt, pid)), ctypes.byref(pv)) == 0 and ok
    return method(store, 7)(store) == 0 and ok


def _get_prop(store, pid: int) -> str | None:
    ctypes, wintypes, GUID, PROPERTYKEY, PROPVARIANT, guid, method = _com()
    pv = PROPVARIANT()
    if method(store, 5, ctypes.POINTER(PROPERTYKEY), ctypes.POINTER(PROPVARIANT))(store, ctypes.byref(PROPERTYKEY(guid(_FMTID), pid)), ctypes.byref(pv)) != 0:
        return None
    try:
        return ctypes.wstring_at(pv.ptr) if pv.vt == 31 and pv.ptr else None
    finally:
        ctypes.windll.ole32.PropVariantClear(ctypes.byref(pv))


def _window_store(hwnd: int):
    ctypes, wintypes, GUID, PROPERTYKEY, PROPVARIANT, guid, method = _com()
    store = ctypes.c_void_p()
    fn = ctypes.windll.shell32.SHGetPropertyStoreForWindow
    fn.argtypes = [wintypes.HWND, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
    if fn(wintypes.HWND(hwnd), ctypes.byref(guid(IID_PROPSTORE)), ctypes.byref(store)) != 0 or not store:
        return None
    return store


def _release(obj):
    ctypes, *_rest, method = _com()
    if obj:
        method(obj, 2)(obj)


def brand_window(hwnd: int, command: str, icon: str, name: str = NAME) -> bool:
    if sys.platform != "win32":
        return False
    store = _window_store(hwnd)
    if store is None:
        return False
    try:
        return _set_props(store, [(PID_RELAUNCH_COMMAND, command), (PID_RELAUNCH_ICON, icon), (PID_RELAUNCH_NAME, name), (PID_APP_ID, APP_ID)])
    finally:
        _release(store)


def window_prop(hwnd: int, pid: int) -> str | None:
    store = _window_store(hwnd)
    if store is None:
        return None
    try:
        return _get_prop(store, pid)
    finally:
        _release(store)


def _open_link(path: Path, write: bool):
    ctypes, wintypes, GUID, PROPERTYKEY, PROPVARIANT, guid, method = _com()
    ole32 = ctypes.windll.ole32
    ole32.CoInitialize(None)
    link = ctypes.c_void_p()
    if ole32.CoCreateInstance(ctypes.byref(guid("{00021401-0000-0000-C000-000000000046}")), None, 1,
                              ctypes.byref(guid("{000214F9-0000-0000-C000-000000000046}")), ctypes.byref(link)) != 0:
        return None, None, None
    pf, store = ctypes.c_void_p(), ctypes.c_void_p()
    qi = method(link, 0, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))
    qi(link, ctypes.byref(guid("{0000010b-0000-0000-C000-000000000046}")), ctypes.byref(pf))
    if not pf or method(pf, 5, ctypes.c_wchar_p, wintypes.DWORD)(pf, str(path), 2 if write else 0) != 0:
        _release(pf)
        _release(link)
        return None, None, None
    qi(link, ctypes.byref(guid(IID_PROPSTORE)), ctypes.byref(store))
    return link, pf, store


def link_app_id(path: Path) -> str | None:
    if sys.platform != "win32":
        return None
    link, pf, store = _open_link(path, False)
    try:
        return _get_prop(store, PID_APP_ID) if store else None
    finally:
        for o in (store, pf, link):
            _release(o)


def tag_shortcut(path: Path) -> bool:
    if sys.platform != "win32" or not Path(path).exists():
        return False
    ctypes, wintypes, GUID, PROPERTYKEY, PROPVARIANT, guid, method = _com()
    link, pf, store = _open_link(path, True)
    try:
        if not store:
            return False
        if _get_prop(store, PID_APP_ID) == APP_ID:
            return True
        if not _set_props(store, [(PID_APP_ID, APP_ID)]):
            return False
        return method(pf, 6, ctypes.c_wchar_p, wintypes.BOOL)(pf, None, True) == 0
    finally:
        for o in (store, pf, link):
            _release(o)


def shortcut_paths() -> list[Path]:
    out = []
    for env, rel in (("APPDATA", r"Microsoft\Windows\Start Menu\Programs\InkBeat\InkBeat.lnk"), ("PROGRAMDATA", r"Microsoft\Windows\Start Menu\Programs\InkBeat\InkBeat.lnk"),
                     ("USERPROFILE", r"Desktop\InkBeat.lnk"), ("PUBLIC", r"Desktop\InkBeat.lnk")):
        base = os.environ.get(env)
        if base:
            out.append(Path(base) / rel)
    return out


def tag_shortcuts() -> int:
    n = 0
    for p in shortcut_paths():
        try:
            n += bool(p.exists() and tag_shortcut(p))
        except Exception:
            pass
    return n


_DONE: set = set()


def brand_all(root: Path) -> int:
    command, icon = launcher(root)
    n = 0
    for h in own_windows():
        if h in _DONE:
            continue
        try:
            if brand_window(h, command, icon):
                _DONE.add(h)
                n += 1
        except Exception:
            pass
    return n
