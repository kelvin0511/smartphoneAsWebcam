import sys

from phonecam import driver_installer, virtual_cam


def test_bundled_driver_present():
    d = driver_installer.bundled_driver_dir()
    assert d is not None
    for name in driver_installer.DLL_NAMES:
        assert (d / name).stat().st_size > 10_000


def test_non_windows_noop():
    if sys.platform != "win32":
        assert driver_installer.is_installed() is False
        assert driver_installer.ensure_installed() is False


def test_windows_never_falls_back_to_obs(monkeypatch):
    import types

    created = []

    class Cam:
        def __init__(self, **kw):
            created.append(kw)
            self.device = kw.get("device", "x")

    fake = types.SimpleNamespace(Camera=Cam, PixelFormat=types.SimpleNamespace(RGB=1))
    monkeypatch.setitem(sys.modules, "pyvirtualcam", fake)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(driver_installer, "ensure_installed", lambda *a, **k: True)
    out = virtual_cam.VirtualCameraOutput()
    out.open()
    assert created[0]["backend"] == "unitycapture"
    assert created[0]["device"] == "SmartphoneWebcam"

    created.clear()
    monkeypatch.setattr(driver_installer, "ensure_installed", lambda *a, **k: False)
    out = virtual_cam.VirtualCameraOutput()
    out.open()
    assert not created and out.error_code == "open_failed"
