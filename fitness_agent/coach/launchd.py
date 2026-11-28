"""LaunchAgent de macOS: ejecuta `coach run` al iniciar sesión, al despertar y cada 5 minutos.

Si la Mac estuvo apagada o sin red, la siguiente ejecución recupera lo que el Worker guardó mientras tanto.
"""

from pathlib import Path
import plistlib
import subprocess
import sys

LABEL = "com.fitness-ai-agent.coach"


def plist_path():
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def install(root, interval=300):
    log = root / "data" / "coach" / "launchd.log"
    log.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    config = {
        "Label": LABEL,
        "ProgramArguments": [sys.executable, "-m", "fitness_agent", "coach", "run"],
        "WorkingDirectory": str(root),
        "RunAtLoad": True,
        "StartInterval": interval,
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
