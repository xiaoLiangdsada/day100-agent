"""Reproduce only the CC0 movement frames used by Day100, pinned to reviewed git blobs."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "frontend/app/public/movements"
SOURCE = "https://raw.githubusercontent.com/hitmanrepo/open-exercise-illustrations/2786aefa4b36a08faeca8114e0d1eb0af3ef6732"
MANIFEST = ROOT / "backend/app/fitness/frames.json"


def blob(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def sync(item: tuple[str, str]) -> None:
    file, expected = item
    target = ASSETS / file
    if target.exists() and blob(target.read_bytes()) == expected:
        return
    for retry in range(3):
        try:
            with urlopen(f"{SOURCE}/images/{file}", timeout=30) as response:
                body = response.read()
            if blob(body) != expected or body[8:12] != b"WEBP":
                raise ValueError(file)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
            return
        except OSError:
            if retry == 2:
                raise
            time.sleep(2**retry)


if __name__ == "__main__":
    data = json.loads(MANIFEST.read_text(encoding="utf8"))
    files = [
        (f"{key}/{name}.webp", sha)
        for key, values in data.items()
        for name, sha in values["frames"].items()
    ]
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(sync, files))
    print(f"Verified {len(files)} frames for {len(data)} movements.")
