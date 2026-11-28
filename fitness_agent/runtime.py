"""Local paths, credentials, and atomic private writes."""

import fcntl
import json
import os
from pathlib import Path
import re
import tempfile

from .hevy import HevyError

ROOT = Path(__file__).resolve().parent.parent
ASSIGNMENT = re.compile(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z_0-9]*)\s*=\s*(.*)")


def private_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _env_lines():
    path = ROOT / ".env"
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def _env_values():
    values = {}
    for line in _env_lines():
        match = ASSIGNMENT.fullmatch(line)
        if not match:
            continue
        name, value = match.groups()
        if value.startswith('"'):
            try:
                value, _ = json.JSONDecoder().raw_decode(value)
            except ValueError:
                value = value.strip('"')
        elif value.startswith("'") and "'" in value[1:]:
            value = value.split("'", 2)[1]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        values[name] = value
    return values


def credential(name):
    return os.environ.get(name) or _env_values().get(name, "")


def oauth_state(name):
    value = _env_values().get(name)
    if value:
        try:
            state = json.loads(value)
        except ValueError:
            state = None
        if isinstance(state, dict):
            return state
        raise HevyError(f"El valor de {name} en .env no es válido.")
    return None


def save_credentials(**values):
    """Update related values together, preserving unrelated entries and comments."""
    fd = os.open(ROOT / ".env.lock", os.O_CREAT | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        lines = []
        for line in _env_lines():
            match = ASSIGNMENT.fullmatch(line)
            if not match or match[1] not in values:
                lines.append(line)
        for name, value in values.items():
            if value is None:
                continue
            if isinstance(value, dict):
                value = json.dumps(value, separators=(",", ":"))
            lines.append(f"{name}={json.dumps(value)}")
        private_write(ROOT / ".env", "\n".join(lines) + "\n")


def load_key():
    value = credential("HEVY_API_KEY").strip()
    if not value:
        raise HevyError("Falta HEVY_API_KEY en .env. Ejecutá: python3 -m fitness_agent setup")
    return value


def load_read_auth():
    value = credential("READ_API_AUTH").strip()
    if not value:
        raise HevyError("Falta READ_API_AUTH en .env.")
    return value


def load_chart_auth():
    value = credential("CHART_UPLOAD_AUTH").strip()
    if not value:
        raise HevyError("Falta CHART_UPLOAD_AUTH en .env.")
    return value
