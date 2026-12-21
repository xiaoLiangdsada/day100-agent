"""Build and verify a local Android demo with JDK 17 and pinned Google tools on Windows."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from ipaddress import IPv4Address, ip_network
import os
from pathlib import Path
import re
import secrets
import shutil
import struct
import subprocess
import tempfile
from urllib.parse import urlsplit
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "android"
CACHE = ROOT / ".local" / "android"
TOOLS = "https://dl.google.com/dl/android/maven2/com/android/tools/"
SDK = (
    "https://android.googlesource.com/platform/prebuilts/sdk/+/3af7c93524be6f51e092b87b17f009f13ee98b43/"
)
PACKAGES = {
    "aapt2.jar": (
        TOOLS + "build/aapt2/8.7.3-12006047/aapt2-8.7.3-12006047-windows.jar",
        "9406af8e4742da01e4ce65773e23bda40ed5f599917b38cacc261c9ba0952331",
    ),
    "r8.jar": (
        TOOLS + "r8/8.7.18/r8-8.7.18.jar",
        "58366f77067207c39a17d469de7b05701d2877212a9c55201bcb0af43e59e903",
    ),
    "apksig.jar": (
        TOOLS + "build/apksig/8.7.3/apksig-8.7.3.jar",
        "c070ed1394629d74641aa0906f60b2ffa1ee77e6366a1f93437f59717b1aeb89",
    ),
    "android.jar": (
        SDK + "35/public/android.jar?format=TEXT",
        "ee568219aa3754977207a8fd849fdbf3a299658dd26dd0907d39ca830587f8aa",
    ),
}


def fetch(name: str) -> None:
    path = CACHE / name
    url, checksum = PACKAGES[name]
    if path.exists() and sha256(path.read_bytes()).hexdigest() == checksum:
        return
    with urlopen(url, timeout=120) as stream:
        data = stream.read()
    if name == "android.jar":
        data = base64.b64decode(data)
    if sha256(data).hexdigest() != checksum:
        raise SystemExit("Invalid SHA-256 for " + name)
    path.write_bytes(data)


def origin(raw: str, demo: bool) -> tuple[str, str]:
    value = urlsplit(raw)
    if (
        not re.fullmatch(r"[a-zA-Z0-9.-]+(:[0-9]+)?", value.netloc)
        or value.query
        or value.fragment
        or value.path not in ("", "/")
    ):
        raise SystemExit("Supply a server origin without credentials or path")
    if not value.hostname or value.port == 0:
        raise SystemExit("Server required")
    exception = ""
    if demo:
        host = IPv4Address(value.hostname)
        if (
            value.scheme != "http"
            or value.port != 8101
            or not any(host in ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
        ):
            raise SystemExit("Use http://<private-IPv4>:8101 for the isolated demo")
        exception = (
            '<domain-config cleartextTrafficPermitted="true">'
            f'<domain includeSubdomains="false">{host}</domain></domain-config>'
        )
    elif value.scheme != "https":
        raise SystemExit("Use HTTPS outside the isolated demo")
    return f"{value.scheme}://{value.hostname}" + (
        f":{value.port}" if value.port not in (None, 443) else ""
    ), exception


def build(work: Path, url: str, exception: str) -> None:
    def run(*args, password=None):
        env = {**os.environ, "DAY100_SIGN_PASS": password} if password else None
        subprocess.run([str(arg) for arg in args], check=True, cwd=work, env=env)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fetch, PACKAGES))
    with ZipFile(CACHE / "aapt2.jar") as archive:
        archive.extract("aapt2.exe", work)
    aapt = work / "aapt2.exe"
    sdk = CACHE / "android.jar"
    sign = CACHE / "apksig.jar"
    assets = shutil.copytree(ROOT / "frontend" / "dist" / "app", work / "assets")
    index = assets / "index.html"
    if exception:
        # Fixed entry names allow a small, version-independent page on the LAN gateway.
        # Module chunks referenced by the entry bundle keep their content hashes.
        content = index.read_text("utf8")
        for suffix in ("js", "css"):
            (entry,) = (assets / "assets").glob("index-*." + suffix)
            target = entry.with_name("app." + suffix)
            content = content.replace("/assets/" + entry.name, "/assets/" + target.name)
            entry.rename(target)
        index.write_text(content, "utf8")
    xml = shutil.copytree(SOURCE / "res", work / "res") / "xml"
    xml.mkdir()
    (xml / "network_security_config.xml").write_text(
        '<network-security-config><base-config cleartextTrafficPermitted="false"/>'
        + exception
        + "</network-security-config>",
        "utf8",
    )
    (work / "BuildData.java").write_text(
        'package app.day100.mobile; final class BuildData { static final String ORIGIN = "'
        + url
        + '"; }',
        "utf8",
    )
    run(aapt, "compile", "--dir", "res", "-o", "res.zip")
    run(
        aapt,
        "link",
        "-I",
        sdk,
        "--manifest",
        SOURCE / "AndroidManifest.xml",
        "--min-sdk-version",
        "26",
        "--target-sdk-version",
        "35",
        "-o",
        "unsigned.apk",
        "res.zip",
    )
    for name in ("classes", "dex"):
        (work / name).mkdir()
    run(
        "javac",
        "-encoding",
        "UTF-8",
        "--release",
        "8",
        "-cp",
        sdk,
        "-d",
        "classes",
        "BuildData.java",
        SOURCE / "src" / "MainActivity.java",
    )
    run("jar", "cf", "classes.jar", "-C", "classes", ".")
    run(
        "java",
        "-cp",
        CACHE / "r8.jar",
        "com.android.tools.r8.D8",
        "--min-api",
        "26",
        "--lib",
        sdk,
        "--output",
        "dex",
        "classes.jar",
    )
    with ZipFile(work / "unsigned.apk", "a", compression=ZIP_DEFLATED) as apk:
        # Use POSIX names in local and central ZIP headers also on Windows.
        for item in assets.rglob("*"):
            if item.is_file():
                apk.write(item, "assets/" + item.relative_to(assets).as_posix())
        apk.write(work / "dex" / "classes.dex", "classes.dex")

    key = CACHE / "day100.p12"
    secret = CACHE / "signing.txt"
    if not key.exists() and not secret.exists():
        with secret.open("x", encoding="utf8") as file:
            file.write(secrets.token_urlsafe(32))
    password = secret.read_text("utf8").strip()
    if not key.exists():
        run(
            "keytool",
            "-genkeypair",
            "-alias",
            "day100",
            "-keyalg",
            "RSA",
            "-keysize",
            "2048",
            "-validity",
            "8000",
            "-storetype",
            "PKCS12",
            "-keystore",
            key,
            "-storepass:env",
            "DAY100_SIGN_PASS",
            "-dname",
            "CN=Day100 Local",
            password=password,
        )
    run("javac", "-encoding", "UTF-8", "-cp", sign, "-d", ".", SOURCE / "Sign.java")
    signed = work / "Day100.apk"
    run(
        "java",
        "-cp",
        str(sign) + os.pathsep + ".",
        "Sign",
        key,
        "unsigned.apk",
        signed,
        password=password,
    )
    with ZipFile(signed) as apk, signed.open("rb") as file:
        resources = apk.getinfo("resources.arsc")
        file.seek(resources.header_offset + 26)
        offset = resources.header_offset + 30 + sum(struct.unpack("<HH", file.read(4)))
        if resources.compress_type != ZIP_STORED or offset % 4:
            raise SystemExit("resources.arsc must be uncompressed and aligned")
        expected = {
            "assets/" + f.relative_to(assets).as_posix() for f in assets.rglob("*") if f.is_file()
        }
        if expected != {name for name in apk.namelist() if name.startswith("assets/")} or apk.testzip():
            raise SystemExit("Asset verification failed")
    output = CACHE.parent / "Day100-android.apk"
    shutil.copyfile(signed, output)
    if exception:
        dest = CACHE.parent / "phone" / "download"
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(output, dest / "Day100.apk.tmp")
        (dest / "Day100.apk.tmp").replace(dest / "Day100.apk")
        (dest / "origin.txt").write_text(url, "utf8")
    print(output, sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--skip-web", action="store_true", help="Use existing dist/app")
    args = parser.parse_args()
    if os.name != "nt" or not all(shutil.which(tool) for tool in ("java", "javac", "jar", "keytool")):
        raise SystemExit("Requires Windows and JDK 17 on PATH")
    url, exception = origin(args.server, args.demo)
    if not args.skip_web:
        subprocess.run([shutil.which("pnpm"), "build:app"], check=True, cwd=ROOT / "frontend")
    CACHE.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as folder:
        build(Path(folder), url, exception)
