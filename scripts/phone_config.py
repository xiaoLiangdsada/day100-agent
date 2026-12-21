# /// script
# requires-python = ">=3.12"
# dependencies = ["segno==1.6.6"]
# ///
"""Write untracked, demo-only configuration and a QR containing just the private URL."""

import argparse
import ipaddress
import secrets
import socket
from pathlib import Path

import segno

folder = Path(__file__).resolve().parents[1] / ".local" / "phone"


def configure(host: str, *, seed_demo: bool = False) -> None:
    address = ipaddress.IPv4Address(host)
    if not any(
        address in ipaddress.ip_network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise SystemExit("仅支持本机局域网 IPv4 地址")
    with socket.socket() as check:
        check.bind((host, 0))
    folder.mkdir(parents=True, exist_ok=True)
    env = folder / ".env"
    url = f"http://{address}:8101"
    saved = dict(line.split("=", 1) for line in env.read_text().splitlines()) if env.exists() else {}
    settings = {
        "BIND_HOST": str(address),
        "PORT": 8101,
        "POSTGRES_PASSWORD": saved.get("POSTGRES_PASSWORD", secrets.token_hex(24)),
        "JWT_SECRET": saved.get("JWT_SECRET") or secrets.token_hex(32),
        "ALLOWED_ORIGINS": url,
        "LLM_PROVIDER": "mock",
        "EMBEDDING_BASE_URL": "",
        "SECURE_COOKIE": "false",
    }
    env.write_text("".join(f"{k}={v}\n" for k, v in settings.items()), encoding="utf8")
    login = folder / "login.txt"
    if seed_demo and not login.exists():
        with login.open("x", encoding="utf8") as f:
            f.write("demo@day100.example.org\n" + secrets.token_hex(6) + "\n")
    segno.make_qr(url, error="m").save(
        folder / "scan.png", scale=10, border=4, dark="#123e30", light="#ffffff"
    )
    (folder / "download").mkdir(exist_ok=True)
    origin = folder / "download" / "origin.txt"
    if not origin.exists() or origin.read_text("utf8") != url:
        # A previously built APK points at a different server and should no longer be offered.
        (folder / "download" / "Day100.apk").unlink(missing_ok=True)
    # Web entry only. No account identifier, session or password in the QR.
    iphone = url + "/?entry=iphone"
    segno.make_qr(iphone, error="q").save(
        folder / "iphone.png", scale=12, border=4, dark="#123e30", light="#ffffff"
    )
    print("iPhone", iphone)
    print(url)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    parser.add_argument("--seed-demo", action="store_true", help="Prepare an optional mock login")
    args = parser.parse_args()
    configure(args.host, seed_demo=args.seed_demo)
