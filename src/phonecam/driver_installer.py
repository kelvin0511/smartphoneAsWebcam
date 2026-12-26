"""Windows: install PhoneCam's own virtual camera device (bundled UnityCapture filter).

The DirectShow filter DLLs (MIT licensed, https://github.com/schellingb/UnityCapture) are bundled
with the EXE and registered once under the dedicated device name ``SmartphoneWebcam`` so PhoneCam
never has to borrow another application's camera (e.g. OBS Virtual Camera).
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

DEVICE_NAME = "SmartphoneWebcam"
DLL_NAMES = ("UnityCaptureFilter32.dll", "UnityCaptureFilter64.dll")


def bundled_driver_dir() -> Path | None:
    """Locate the bundled driver DLLs (PyInstaller bundle or repo checkout)."""
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "driver")
    candidates.append(Path(__file__).resolve().parents[2] / "driver")
    for path in candidates:
        if all((path / name).is_file() for name in DLL_NAMES):
            return path
    return None


def install_dir() -> Path:
    import os

    base = os.environ.get("PROGRAMDATA") or str(Path.home())
    return Path(base) / "PhoneCam" / "driver"


def is_installed(name: str = DEVICE_NAME) -> bool:
    """True if a DirectShow video-input device with this friendly name is registered."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        key_path = r"CLSID\{860BB310-5D01-11d0-BD3B-00A0C911CE86}\Instance"
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                root = winreg.OpenKey(
                    winreg.HKEY_CLASSES_ROOT, key_path, 0, winreg.KEY_READ | view
                )
            except OSError:
                continue
            with root:
                i = 0
                while True:
                    try:
                        sub = winreg.EnumKey(root, i)
                    except OSError:
                        break
                    i += 1
                    try:
                        with winreg.OpenKey(root, sub) as k:
                            if winreg.QueryValueEx(k, "FriendlyName")[0] == name:
                                return True
                    except OSError:
                        continue
    except Exception:  # pragma: no cover - defensive
        logger.debug("Registry check failed", exc_info=True)
    return False


def _regsvr_args(dll: Path, name: str) -> str:
    return f'/s "{dll}" "/i:UnityCaptureName={name}"'


FIREWALL_REMOTE_IP = "localsubnet,192.168.137.0/24"


def _sanitize_cmd_exe_path(exe: str) -> str | None:
    """Validate and batch-escape an executable path for a double-quoted .cmd argument."""
    if not exe or not exe.isascii():
        return None
    if '"' in exe or "\r" in exe or "\n" in exe or any(ord(ch) < 32 for ch in exe):
        return None
    return exe.replace("%", "%%")


def _build_firewall_commands(
    port: int = 8443,
    executable: str = "",
    is_frozen: bool = False,
) -> list[str]:
    """Build idempotent best-effort netsh commands allowing PhoneCam inbound TCP/UDP."""
    remote = f"remoteip={FIREWALL_REMOTE_IP}"
    cmds = [
        'netsh advfirewall firewall delete rule name="PhoneCam HTTPS TCP" >nul 2>&1',
        f'netsh advfirewall firewall add rule name="PhoneCam HTTPS TCP" dir=in action=allow protocol=TCP localport={int(port)} {remote} profile=private,public >nul 2>&1',
    ]
    safe_exe = _sanitize_cmd_exe_path(executable)
    if safe_exe:
        if is_frozen:
            cmds.extend(
                [
                    'netsh advfirewall firewall delete rule name="PhoneCam App TCP" >nul 2>&1',
                    f'netsh advfirewall firewall add rule name="PhoneCam App TCP" dir=in action=allow protocol=TCP program="{safe_exe}" {remote} profile=private,public >nul 2>&1',
                    'netsh advfirewall firewall delete rule name="PhoneCam App UDP" >nul 2>&1',
                    f'netsh advfirewall firewall add rule name="PhoneCam App UDP" dir=in action=allow protocol=UDP program="{safe_exe}" {remote} profile=private,public >nul 2>&1',
                ]
            )
        else:
            cmds.extend(
                [
                    'netsh advfirewall firewall delete rule name="PhoneCam WebRTC UDP" >nul 2>&1',
                    f'netsh advfirewall firewall add rule name="PhoneCam WebRTC UDP" dir=in action=allow protocol=UDP program="{safe_exe}" {remote} profile=private,public >nul 2>&1',
                ]
            )
    return cmds


def _firewall_commands(port: int = 8443) -> list[str]:
    """Return idempotent best-effort netsh commands allowing PhoneCam inbound TCP/UDP."""
    return _build_firewall_commands(
        port=port,
        executable=sys.executable or "",
        is_frozen=bool(getattr(sys, "frozen", False)),
    )


def _firewall_uninstall_commands() -> list[str]:
    """Return best-effort netsh commands to remove PhoneCam firewall rules on uninstall."""
    return [
        'netsh advfirewall firewall delete rule name="PhoneCam HTTPS TCP" >nul 2>&1',
        'netsh advfirewall firewall delete rule name="PhoneCam App TCP" >nul 2>&1',
        'netsh advfirewall firewall delete rule name="PhoneCam App UDP" >nul 2>&1',
        'netsh advfirewall firewall delete rule name="PhoneCam WebRTC UDP" >nul 2>&1',
    ]


def install(name: str = DEVICE_NAME) -> bool:
    """Copy and register the bundled filter (triggers one UAC prompt). Returns success."""
    if sys.platform != "win32":
        return False
    src = bundled_driver_dir()
    if src is None:
        logger.warning("Bundled virtual camera driver not found; skipping auto-install.")
        return False
    dest = install_dir()
    try:
        dest.mkdir(parents=True, exist_ok=True)
        for dll in DLL_NAMES:
            shutil.copy2(src / dll, dest / dll)
    except OSError as exc:
        logger.warning("Could not stage driver files: %s", exc)
        return False

    script = dest / "install.cmd"
    lines = [
        "@echo off",
        f'%SystemRoot%\\SysWOW64\\regsvr32.exe {_regsvr_args(dest / DLL_NAMES[0], name)}',
        f'%SystemRoot%\\System32\\regsvr32.exe {_regsvr_args(dest / DLL_NAMES[1], name)}',
    ]
    try:
        lines.extend(_firewall_commands())
    except Exception:  # pragma: no cover - defensive best-effort
        logger.debug("Skipping firewall command generation", exc_info=True)
    script.write_text("\r\n".join(lines) + "\r\n", encoding="ascii", errors="ignore")
    try:
        import ctypes

        logger.info("Installing virtual camera '%s' (administrator approval required)...", name)
        rc = ctypes.windll.shell32.ShellExecuteW(  # type: ignore[attr-defined]
            None, "runas", "cmd.exe", f'/c "{script}"', None, 0
        )
        if rc <= 32:
            logger.warning("Driver install was cancelled or failed (code %s).", rc)
            return False
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Driver install failed: %s", exc)
        return False

    import time

    for _ in range(30):
        if is_installed(name):
            return True
        time.sleep(0.5)
    return False


def ensure_installed(name: str = DEVICE_NAME) -> bool:
    """Make sure the dedicated device exists; install it when missing."""
    if sys.platform != "win32":
        return False
    return is_installed(name) or install(name)


def uninstall() -> None:
    """Unregister the filter (admin prompt)."""
    if sys.platform != "win32":
        return
    dest = install_dir()
    script = dest / "uninstall.cmd"
    if not (dest / DLL_NAMES[0]).is_file():
        return
    lines = [
        "@echo off",
        f'%SystemRoot%\\SysWOW64\\regsvr32.exe /s /u "{dest / DLL_NAMES[0]}"',
        f'%SystemRoot%\\System32\\regsvr32.exe /s /u "{dest / DLL_NAMES[1]}"',
        *_firewall_uninstall_commands(),
    ]
    script.write_text("\r\n".join(lines) + "\r\n", encoding="ascii", errors="ignore")
    import ctypes

    ctypes.windll.shell32.ShellExecuteW(None, "runas", "cmd.exe", f'/c "{script}"', None, 0)  # type: ignore[attr-defined]
