"""Local gym editor, route viewer and graph commands."""

from datetime import datetime, timezone
import json
import subprocess
import webbrowser

from .. import cloud, gym, gym_path, gym_space, runtime
from ..hevy import HevyClient, HevyError
from ..review import load_preferences
from ..runtime import private_write


def load_snapshot():
    snapshot = cloud.read_json(runtime.ROOT / "data" / "snapshot.json", None)
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("routines"), list):
        raise HevyError("Falta data/snapshot.json. Ejecutá primero: python3 -m fitness_agent sync")
    return snapshot


def snapshot_routines():
    return load_snapshot()["routines"]


def load_inventory(path):
    inventory = cloud.read_json(path, None)
    if inventory is None:
        raise HevyError("Falta data/gyms.json. Ejecutá: python3 -m fitness_agent gym init (o gym space)")
    return inventory


def download_catalog(folder):
    client = HevyClient(runtime.load_key())
    print("Descargando el catálogo de ejercicios de Hevy…", flush=True)
    templates = client.exercise_templates()
    keep = ("id", "title", "type", "primary_muscle_group", "secondary_muscle_groups", "equipment", "is_custom",
            "thumbnail_url")
    catalog = {"downloaded_at": datetime.now(timezone.utc).isoformat(),
               "templates": [{k: t.get(k) for k in keep} for t in templates]}
    private_write(folder / "exercise-catalog.json", json.dumps(catalog, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(templates)} ejercicios en {folder / 'exercise-catalog.json'}.")
    return catalog


def ensure_assets(page):
    if page.is_file():
        return
    try:
        subprocess.run(["npm", "--prefix", "frontend", "run", "build:gym"], cwd=runtime.ROOT, check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        raise HevyError("Instalá el frontend con npm ci --prefix frontend para compilar el gimnasio.") from error


def gym_space_command(folder, path, port, open_browser):
    ensure_assets(gym_space.PAGE)
    snapshot = load_snapshot()
    catalog = cloud.read_json(folder / "exercise-catalog.json", None) or download_catalog(folder)
    entries = gym_space.catalog_entries(snapshot.get("exercise_templates"), catalog)

    def backup(content, now):
        private_write(folder / "changes" / f"gyms-{now.strftime('%Y%m%dT%H%M%SZ')}.json", content)

    editor = gym_space.Editor(path, snapshot["routines"], entries, private_write, backup)
    try:
        server, url = gym_space.serve(editor, port)
    except OSError:
        raise HevyError(f"El puerto {port} está en uso. Probá con: gym space --port 0") from None
    print(f"Espacio del gimnasio: {len(entries)} ejercicios de Hevy con máquina, barra o mancuernas.")
    print(f"Abrí {url}", flush=True)
    print("Solo accesible desde este equipo. Guardá desde la página; Ctrl+C cierra el servidor.", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEspacio cerrado.")
    finally:
        server.server_close()


def gym_path_command(folder, path, port, open_browser):
    ensure_assets(gym_path.PAGE)
    snapshot = load_snapshot()
    load_preferences(folder / "preferences.json")  # Validar antes de abrir; la página vuelve a leerlo al recargar.
    viewer = gym_path.Viewer(path, snapshot["routines"], snapshot.get("exercise_templates"),
                             lambda: load_preferences(folder / "preferences.json"))
    try:
        server, url = gym_path.serve(viewer, port)
    except OSError:
        raise HevyError(f"El puerto {port} está en uso. Probá con: gym path --port 0") from None
    print("Recorrido 3D de las rutinas sobre las máquinas ubicadas en gym space (solo lectura).")
    print(f"Abrí {url}", flush=True)
    print("Solo accesible desde este equipo. Tras guardar en gym space, tocá Recargar; Ctrl+C cierra el servidor.",
          flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nRecorrido cerrado.")
    finally:
        server.server_close()


DEFAULT_PORTS = {"space": 8765, "path": 8766}


def gym_command(action, port=None, open_browser=True):
    folder = runtime.ROOT / "data"
    path = folder / "gyms.json"
    if action == "init":
        if path.exists():
            raise HevyError(f"Ya existe {path}; editalo en lugar de reemplazarlo.")
        snapshot = load_snapshot()
        inventory = gym.template(snapshot["routines"], snapshot.get("exercise_templates"))
        private_write(path, json.dumps(inventory, ensure_ascii=False, indent=2) + "\n")
        print(f"Inventario inicial en {path}. Ubicá las máquinas con: python3 -m fitness_agent gym space")
        return
    if action == "catalog":
        download_catalog(folder)
        return
    if port is None:
        port = DEFAULT_PORTS.get(action, 8765)
    if action == "space":
        gym_space_command(folder, path, port, open_browser)
        return
    if action == "path":
        gym_path_command(folder, path, port, open_browser)
        return
    preferences = load_preferences(folder / "preferences.json")
    inventory = load_inventory(path)
    if action == "graph":
        analysis = gym.analyze(inventory, snapshot_routines(), preferences)
        private_write(folder / "gym-graph.json", json.dumps(analysis, ensure_ascii=False, indent=2) + "\n")
        for line in gym.graph_lines(analysis):
            print(line)
        print(f"Detalle: {folder / 'gym-graph.json'}")
        return
    for line in gym.check_lines(inventory, snapshot_routines(), preferences):
        print(line)
