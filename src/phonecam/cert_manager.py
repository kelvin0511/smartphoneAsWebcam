"""Self-signed TLS certificate management for local HTTPS on LAN."""

from __future__ import annotations

import datetime
import ipaddress
import re
import socket
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

_HOTSPOT_DEFAULT_IP = "192.168.137.1"
_MAX_PRESERVED_SAN_IPS = 32
_DNS_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")


def _local_mdns_hostname() -> str | None:
    """Return ``<hostname>.local`` when the host has a valid non-localhost DNS name."""
    try:
        raw = socket.gethostname().strip().rstrip(".").lower()
    except OSError:
        return None
    if not raw or raw == "localhost":
        return None
    candidate = raw if raw.endswith(".local") else f"{raw}.local"
    if len(candidate) > 253 or not _DNS_LABEL_RE.match(candidate):
        return None
    return candidate


def _extract_existing_san_ips(cert_path: Path) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """Read previously included SAN IP addresses from an existing cert so IP switches don't drop them."""
    if not cert_path.exists():
        return []
    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        return list(san.get_values_for_type(x509.IPAddress))
    except Exception:
        return []


def _cert_matches_ip_and_valid(
    cert_path: Path,
    required_ips: set[str],
    required_dns: set[str] | None = None,
) -> bool:
    """Check if an existing cert is valid, Apple trustd-compliant, and covers required SANs."""
    if not cert_path.exists():
        return False
    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        now = datetime.datetime.now(datetime.timezone.utc)
        if cert.not_valid_after_utc < now + datetime.timedelta(days=7):
            return False

        eku = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        if ExtendedKeyUsageOID.SERVER_AUTH not in eku:
            return False

        ku = cert.extensions.get_extension_for_class(x509.KeyUsage).value
        if not (ku.digital_signature and ku.key_encipherment):
            return False

        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        dns_names = set(san.get_values_for_type(x509.DNSName))
        ip_addrs = {str(ip) for ip in san.get_values_for_type(x509.IPAddress)}
        expected_dns = {"localhost"} | (required_dns or set())
        return expected_dns.issubset(dns_names) and required_ips.issubset(ip_addrs)
    except Exception:
        return False


def ensure_certificates(
    cert_dir: Path,
    lan_ip: str,
    extra_ips: list[str] | None = None,
) -> tuple[Path, Path]:
    """Ensure a valid self-signed cert & key exist for localhost, lan_ip, hotspot, mDNS, and extra IPs."""
    cert_dir.mkdir(parents=True, exist_ok=True)
    cert_path = cert_dir / "phonecam.crt"
    key_path = cert_dir / "phonecam.key"

    required_ips: set[str] = set()
    ordered_ips: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []

    def _add_ip(raw: str | ipaddress.IPv4Address | ipaddress.IPv6Address, *, required: bool) -> None:
        try:
            parsed = raw if isinstance(raw, (ipaddress.IPv4Address, ipaddress.IPv6Address)) else ipaddress.ip_address(raw)
        except ValueError:
            return
        ip_str = str(parsed)
        if required:
            required_ips.add(ip_str)
        if all(str(existing) != ip_str for existing in ordered_ips):
            ordered_ips.append(parsed)

    for base_ip in ("127.0.0.1", _HOTSPOT_DEFAULT_IP, lan_ip, *(extra_ips or [])):
        _add_ip(base_ip, required=True)

    required_dns: set[str] = {"localhost"}
    mdns_name = _local_mdns_hostname()
    if mdns_name:
        required_dns.add(mdns_name)

    if key_path.exists() and _cert_matches_ip_and_valid(cert_path, required_ips, required_dns):
        return cert_path, key_path

    # Preserve previously seen SAN IPs on regeneration so switching networks/DHCP IPs avoids cert churn.
    for prev_ip in _extract_existing_san_ips(cert_path):
        if len(ordered_ips) >= _MAX_PRESERVED_SAN_IPS:
            break
        _add_ip(prev_ip, required=False)

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "PhoneCam Local"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "PhoneCam"),
        ]
    )

    san_entries: list[x509.GeneralName] = [x509.DNSName("localhost")]
    if mdns_name and mdns_name != "localhost":
        san_entries.append(x509.DNSName(mdns_name))
    for parsed in ordered_ips:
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
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=True,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
            critical=False,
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
