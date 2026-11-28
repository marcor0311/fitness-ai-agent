"""Directorio privado fuera del repositorio para credenciales: directorios 700, archivos 600, escritura atómica."""

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import tempfile


class CoachError(Exception):
    """Mensaje seguro para mostrar: nunca incluye tokens ni respuestas OAuth completas."""


def secrets_dir():
    return Path(os.environ.get("FITNESS_AGENT_SECRETS_DIR") or "~/.config/fitness-ai-agent").expanduser()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix=".tmp-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_json(path, default=None):
    if not path.exists():
        return default
    if path.stat().st_mode & 0o077:
        raise CoachError(f"{path.name} debe tener permisos 600 (chmod 600 '{path}').")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise CoachError(f"{path.name} está dañado.") from None


@contextmanager
def locked(name):
    """Serializa renovaciones de tokens rotativos y ejecuciones simultáneas del agente."""
    path = secrets_dir() / "locks" / f"{name}.lock"
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(path, "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def settings():
    return read_json(secrets_dir() / "settings.json", {}) or {}


def save_settings(**changes):
    current = settings()
    current.update(changes)
    write_json(secrets_dir() / "settings.json", current)
    return current
