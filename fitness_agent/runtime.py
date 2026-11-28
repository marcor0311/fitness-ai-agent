"""Local paths, credentials, and atomic private writes."""

import os
from pathlib import Path
import tempfile

from . import cloud
from .hevy import HevyError

ROOT = Path(__file__).resolve().parent.parent


def private_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix=".hevy-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load_key():
    value = os.environ.get("HEVY_API_KEY", "").strip()
    if value:
        return value
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip().startswith("HEVY_API_KEY="):
                return line.strip().split("=", 1)[1].strip().strip("\"'")
    raise HevyError("Falta la credencial. Ejecutá: python3 -m fitness_agent setup")


def load_read_auth():
    value = os.environ.get("READ_API_AUTH", "").strip()
    if value:
        return value
    secrets = cloud.read_json(ROOT / "data" / "cloudflare-private.json", {})
    value = secrets.get("READ_API_AUTH") if isinstance(secrets, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise HevyError("Falta READ_API_AUTH en el entorno o en data/cloudflare-private.json.")
    return value.strip()
