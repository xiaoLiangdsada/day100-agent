"""Create local development staff in the selected Compose stack, never overriding an account."""

import argparse
import os
import secrets
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phone", action="store_true")
    args = parser.parse_args()
    commands = ["docker", "compose"]
    dest = ROOT / ".local"
    if args.phone:
        commands += [
            "--project-name",
            "day100-phone",
            "--env-file",
            ".local/phone/.env",
            "-f",
            "docker-compose.yml",
            "-f",
            "deploy/mobile/compose.yml",
        ]
        dest = dest / "phone"
    dest.mkdir(exist_ok=True, parents=True)
    for role, name, file in [
        ("admin", "后台管理员", "console.txt"),
        ("operator", "运营专员", "operator.txt"),
    ]:
        path = dest / file
        if path.exists():
            print(f"Existing {role} credentials left unchanged.")
            continue
        email = f"{role}@day100.example.org"
        password = secrets.token_urlsafe(21)
        with path.open("x", encoding="utf8") as out:
            out.write(f"{email}\n{password}\n")
        try:
            subprocess.run(
                [
                    *commands,
                    "exec",
                    "-T",
                    "-e",
                    "DAY100_STAFF_PASSWORD",
                    "backend",
                    "python",
                    "-m",
                    "app.staff",
                    "create",
                    "--role",
                    role,
                    "--name",
                    name,
                    "--email",
                    email,
                ],
                cwd=ROOT,
                env={**os.environ, "DAY100_STAFF_PASSWORD": password},
                check=True,
            )
        except subprocess.CalledProcessError:
            path.unlink()
            raise
        print(f"Created {role}. Credentials saved locally in {path.relative_to(ROOT)}.")


if __name__ == "__main__":
    main()
