"""Self-signed certificate for the field server's HTTPS port (8443).

Phone browsers give the GPS position only to secure pages: the grower's form (/demande, "Me localiser")
needs https:// when it is opened from another device than the PC. The certificate is self-signed, so the
browser warns once ("Avancé" -> "Continuer"). Written to .keys/ (never committed); made only if missing.
"""
import datetime
import ipaddress
import socket
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

KEYS = Path(__file__).resolve().parent / ".keys"
CERT, KEY = KEYS / "https-cert.pem", KEYS / "https-key.pem"


def main():
    if CERT.exists() and KEY.exists():
        return
    KEYS.mkdir(exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    ips = {"127.0.0.1"}
    try:
        ips |= {a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        pass
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Ghalogram (serveur de terrain)")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=825))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")] +
                                                       [x509.IPAddress(ipaddress.ip_address(i)) for i in sorted(ips)]),
                           critical=False)
            .sign(key, hashes.SHA256()))
    KEY.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption()))
    CERT.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    print(f"certificat créé : {CERT}")


if __name__ == "__main__":
    main()
