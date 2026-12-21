"""Install pinned Windows llama.cpp and public GGUFs under the ignored project directory."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import time
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1] / ".local" / "ai"
FILES = [
    (
        "runtime.zip",
        "https://github.com/ggml-org/llama.cpp/releases/download/b13504/llama-b13504-bin-win-vulkan-x64.zip",
        "f3901a2d52d93a5f22b30925da3c676938cd695b7c7534fba349d97ea161a608",
        31038366,
    ),
    (
        "qwen3-4b-instruct.gguf",
        "https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
        "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597",
        2497281120,
    ),
    (
        "deepseek-r1-1.5b.gguf",
        "https://registry.ollama.ai/v2/library/deepseek-r1/blobs/sha256:",
        "aabd4debf0c8f08881923f2c25fc0fdeed24435271c2b3e92c4af36704040dbc",
        1117320512,
    ),
    (
        "qwen3-embedding.gguf",
        "https://registry.ollama.ai/v2/library/qwen3-embedding/blobs/sha256:",
        "06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439",
        639150592,
    ),
]


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def install(entry):
    name, url, sha, size = entry
    target = ROOT / name
    if url.endswith(":"):
        url += sha
    if not target.exists():
        part = ROOT / (name + ".part")
        for retry in range(8):
            pos = part.stat().st_size if part.exists() else 0
            if pos == size:
                break
            try:
                req = urllib.request.Request(
                    url, headers={"Range": f"bytes={pos}-", "User-Agent": "Day100 local install"}
                )
                with urllib.request.urlopen(req, timeout=60) as r:
                    if r.status == 206 and not r.headers.get("Content-Range", "").startswith(
                        f"bytes {pos}-"
                    ):
                        raise RuntimeError("Unexpected response range")
                    with part.open("ab" if r.status == 206 else "wb") as out:
                        while data := r.read(1024 * 1024):
                            if out.tell() + len(data) > size:
                                raise ValueError("size")
                            out.write(data)
                if part.stat().st_size == size:
                    break
            except (OSError, EOFError) as exc:
                print(name, type(exc).__name__, retry, flush=True)
                time.sleep(2 + retry)
        if not part.exists() or digest(part) != sha:
            raise ValueError(name + " failed verification")
        part.replace(target)
    elif digest(target) != sha:
        raise ValueError("Existing file differs " + name)
    if name == "runtime.zip":
        with zipfile.ZipFile(target) as z:
            if not (ROOT / "bin" / "llama-server.exe").exists():
                z.extractall(ROOT / "bin")
    print(name, "verified", flush=True)


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(install, FILES))
