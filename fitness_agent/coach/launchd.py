"""LaunchAgent de macOS: ejecuta `coach run` al iniciar sesión, al despertar y cada 5 minutos.

Hevy pide no sincronizar en punto, cuando se disparan las tareas de todos: cada instalación elige un
desfase aleatorio de 1 a 4 minutos, así nunca corre en :00 ni en los múltiplos de 5.

Si la Mac estuvo apagada o sin red, la siguiente ejecución recupera lo que el Worker guardó mientras tanto.
"""

from pathlib import Path
import plistlib
import random
import subprocess
import sys

LABEL = "com.fitness-ai-agent.coach"


def plist_path():
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def schedule(rng=random):
    offset = rng.randint(1, 4)
    return [{"Minute": minute} for minute in range(offset, 60, 5)]


def install(root):
    log = root / "data" / "coach" / "launchd.log"
    log.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    config = {
        "Label": LABEL,
        "ProgramArguments": [sys.executable, "-m", "fitness_agent", "coach", "run"],
        "WorkingDirectory": str(root),
        "RunAtLoad": True,
        "StartCalendarInterval": schedule(),
        "ProcessType": "Background",
        "StandardOutPath": str(log),
        "StandardErrorPath": str(log),
        "EnvironmentVariables": {"PYTHONUNBUFFERED": "1"},
    }
    path = plist_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["launchctl", "unload", str(path)], capture_output=True)
    path.write_bytes(plistlib.dumps(config))
    subprocess.run(["launchctl", "load", "-w", str(path)], check=True)
    return path, log


def uninstall():
    path = plist_path()
    if path.exists():
        subprocess.run(["launchctl", "unload", "-w", str(path)], capture_output=True)
        path.unlink()
    return path
