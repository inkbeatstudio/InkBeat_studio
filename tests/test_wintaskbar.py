import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_taskbar_branding_is_wired_and_safe_elsewhere():
    from app import wintaskbar as W

    run = (ROOT / "run.py").read_text(encoding="utf-8")
    assert "wintaskbar.set_process_id()" in run and "brand_taskbar" in run and "tag_shortcuts()" in run
    cmd, icon = W.launcher(ROOT)
    assert "run.py" in cmd or "InkBeat.exe" in cmd
    if sys.platform != "win32":
        assert W.set_process_id() is False and W.brand_all(ROOT) == 0 and W.tag_shortcut(ROOT / "x.lnk") is False


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_window_and_shortcut_get_app_id(tmp_path):
    import ctypes
    from ctypes import wintypes

    from app import wintaskbar as W

    assert W.set_process_id()
    user32 = ctypes.windll.user32
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                       wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    hwnd = user32.CreateWindowExW(0, "STATIC", "InkBeat test", 0, 0, 0, 10, 10, None, None, None, None)
    assert hwnd
    try:
        assert W.brand_window(hwnd, '"C:\\\\InkBeat\\\\InkBeat.exe"', "C:\\\\InkBeat\\\\InkBeat.exe,0")
        assert W.window_prop(hwnd, W.PID_APP_ID) in (None, W.APP_ID)
    finally:
        user32.DestroyWindow(hwnd)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_shortcut_gets_app_id(tmp_path):
    import ctypes
    from ctypes import wintypes

    from app import wintaskbar as W

    ctx = W._com()
    ctypes_, wintypes_, GUID, PROPERTYKEY, PROPVARIANT, guid, method = ctx
    ole32 = ctypes.windll.ole32
    ole32.CoInitialize(None)
    link = ctypes.c_void_p()
    assert ole32.CoCreateInstance(ctypes.byref(guid("{00021401-0000-0000-C000-000000000046}")), None, 1,
                                  ctypes.byref(guid("{000214F9-0000-0000-C000-000000000046}")), ctypes.byref(link)) == 0
    method(link, 20, ctypes.c_wchar_p)(link, sys.executable)
    pf = ctypes.c_void_p()
    method(link, 0, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))(link, ctypes.byref(guid("{0000010b-0000-0000-C000-000000000046}")), ctypes.byref(pf))
    lnk = tmp_path / "InkBeat.lnk"
    assert method(pf, 6, ctypes.c_wchar_p, wintypes.BOOL)(pf, str(lnk), True) == 0
    W._release(pf)
    W._release(link)
    assert lnk.exists() and W.link_app_id(lnk) is None
    assert W.tag_shortcut(lnk)
    assert W.link_app_id(lnk) == W.APP_ID
    assert W.tag_shortcut(lnk)
