"""Initialize the local .env once. No credentials are written to stdout."""
from pathlib import Path
import secrets

root = Path(__file__).resolve().parents[1]
file = root / ".env"
template = (root / ".env.example").read_text(encoding="utf8")
if file.exists():
    raise SystemExit(".env exists, no changes made.")
for key in ("JWT_SECRET", "POSTGRES_PASSWORD"):
    template = template.replace(key + "=\n", key + "=" + secrets.token_hex(32) + "\n")
with file.open("x", encoding="utf8") as output:
    output.write(template)
print("Created local .env")
