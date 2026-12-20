from phonecam.network import (
    SessionAuth,
    build_phone_url,
    generate_qr_ascii,
    generate_qr_svg,
    get_lan_ip,
)


def test_session_auth_verify():
    auth = SessionAuth.generate()
    assert len(auth.pin) == 6
    assert auth.pin.isdigit()
    assert auth.verify_token(auth.token)
    assert auth.verify_pin(auth.pin)
    assert auth.verify_any(token=auth.token)
    assert auth.verify_any(pin=auth.pin)
    assert not auth.verify_any(token="wrong", pin="000000")
    assert not auth.verify_any(token=None, pin=None)


def test_qr_and_url_helpers():
    url = build_phone_url("192.168.1.50", 8443, "abc123")
    assert url == "https://192.168.1.50:8443/phone?token=abc123"

    svg = generate_qr_svg(url)
    assert "<svg" in svg

    ascii_qr = generate_qr_ascii(url)
    assert len(ascii_qr.strip()) > 0


def test_get_lan_ip_returns_string():
    ip = get_lan_ip()
    assert isinstance(ip, str)
    assert len(ip.split(".")) == 4


def test_usb_helpers_and_adb_parsing(monkeypatch):
    import subprocess
    from phonecam import network

    assert network.build_usb_localhost_url(8443, "tok1") == "https://localhost:8443/phone?token=tok1"
    assert network._is_likely_usb_ip("172.20.10.3") is True
    assert network._is_likely_usb_ip("192.168.42.100") is True
    assert network._is_likely_usb_ip("192.168.1.50") is False

    parsed = network.parse_adb_devices_output(
        "List of devices attached\n* daemon started successfully\nABC123\tdevice\nXYZ789\tunauthorized\n"
    )
    assert parsed == [
        {"serial": "ABC123", "state": "device"},
        {"serial": "XYZ789", "state": "unauthorized"},
    ]

    # No adb binary found
    monkeypatch.setattr(network, "find_adb_executable", lambda: None)
    res_missing = network.setup_adb_reverse(8443)
    assert res_missing["ok"] is False
    assert res_missing["code"] == "adb_not_found"

    # Authorized device present -> adb reverse succeeds
    def fake_run(cmd, **_kwargs):
        if "devices" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="List of devices attached\nDEV01\tdevice\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="8443\n", stderr="")

    monkeypatch.setattr(network.subprocess, "run", fake_run)
    res_ok = network.setup_adb_reverse(8443, adb_path="/usr/bin/adb")
    assert res_ok["ok"] is True
    assert res_ok["code"] == "adb_reverse_ready"
    assert res_ok["serial"] == "DEV01"

    # Unauthorized device only
    def fake_run_unauth(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout="List of devices attached\nDEV02\tunauthorized\n", stderr="")

    monkeypatch.setattr(network.subprocess, "run", fake_run_unauth)
    res_unauth = network.setup_adb_reverse(8443, adb_path="/usr/bin/adb")
    assert res_unauth["ok"] is False
    assert res_unauth["code"] == "adb_unauthorized"
