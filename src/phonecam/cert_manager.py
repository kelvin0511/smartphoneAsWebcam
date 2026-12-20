"""Self-signed TLS certificate management for local HTTPS on LAN."""

from __future__ import annotations

import datetime
import ipaddress
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


def _cert_matches_ip_and_valid(cert_path: Path, required_ips: set[str]) -> bool:
    """Check if an existing cert is valid and includes localhost, 127.0.0.1, and required_ips."""
    if not cert_path.exists():
        return False
    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        now = datetime.datetime.now(datetime.timezone.utc)
        if cert.not_valid_after_utc < now + datetime.timedelta(days=7):
            return False
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        dns_names = set(san.get_values_for_type(x509.DNSName))
        ip_addrs = {str(ip) for ip in san.get_values_for_type(x509.IPAddress)}
        return "localhost" in dns_names and required_ips.issubset(ip_addrs)
    except Exception:
        return False


def ensure_certificates(
    cert_dir: Path,
    lan_ip: str,
    extra_ips: list[str] | None = None,
) -> tuple[Path, Path]:
    """Ensure a valid self-signed cert & key exist for localhost, lan_ip, and optional extra IPs."""
    cert_dir.mkdir(parents=True, exist_ok=True)
    cert_path = cert_dir / "phonecam.crt"
    key_path = cert_dir / "phonecam.key"

    required_ips: set[str] = {"127.0.0.1"}
    parsed_extras: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    for raw_ip in [lan_ip, *(extra_ips or [])]:
        try:
            parsed = ipaddress.ip_address(raw_ip)
            ip_str = str(parsed)
            if ip_str not in required_ips:
                required_ips.add(ip_str)
                parsed_extras.append(parsed)
        except ValueError:
            continue

    if key_path.exists() and _cert_matches_ip_and_valid(cert_path, required_ips):
        return cert_path, key_path

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "PhoneCam Local"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "PhoneCam"),
        ]
    )

    san_entries: list[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    ]
    for parsed in parsed_extras:
        san_entries.append(x509.IPAddress(parsed))

    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=365))
        .add_extension(
            x509.SubjectAlternativeName(san_entries),
            critical=False,
        )
        .add_extension(
            x509.BasicConstraints(ca=False, path_length=None),
            critical=True,
        )
        .sign(private_key, hashes.SHA256())
    )

    key_path.write_bytes(
        private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert_path, key_path
