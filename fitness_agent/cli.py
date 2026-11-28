"""Parse the fitness agent CLI and dispatch its commands."""

import argparse
import sys

from .commands import gym, training
from .hevy import HevyError


def positive_weeks(value):
    try:
        result = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Las semanas deben ser un entero positivo.") from None
    if not 1 <= result <= 520:
        raise argparse.ArgumentTypeError("Las semanas deben estar entre 1 y 520.")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Hevy: rutinas, historial y reportes para hipertrofia.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("setup", help="Ingresar y validar la API key localmente.")
    sync_parser = sub.add_parser("sync", help="Descargar las tres rutinas y preparar su revisión.")
    sync_parser.add_argument("--weeks", type=positive_weeks, default=12, help="Ventana del historial (12 por defecto).")
    sub.add_parser("pull", help="Descargar los entrenamientos que el webhook guardó en Cloudflare.")
    report_parser = sub.add_parser("report", help="Generar el reporte de cada entrenamiento recibido.")
    report_parser.add_argument("--workout", help="Reportar un entrenamiento concreto de Hevy por ID.")
    report_parser.add_argument("--force", action="store_true", help="Regenerar aunque no haya cambios.")
    routine_parser = sub.add_parser("routine", help="Exportar o aplicar cambios de una rutina.")
    routine_sub = routine_parser.add_subparsers(dest="action", required=True)
    export_parser = routine_sub.add_parser("export", help="Guardar la rutina actual como archivo editable.")
    export_parser.add_argument("reference", help="ID o título completo de la rutina.")
    export_parser.add_argument("--out", help="Ruta del archivo (por defecto data/routines/<id>.json).")
    apply_parser = routine_sub.add_parser("apply", help="Mostrar diferencias; con --confirm, aplicarlas en Hevy.")
    apply_parser.add_argument("file")
    apply_parser.add_argument("--confirm", action="store_true", help="Escribir en Hevy tras respaldar.")
    gym_parser = sub.add_parser("gym", help="Espacio 3D de máquinas, recorrido 3D, inventario y grafo de cercanía.")
    gym_parser.add_argument("action", choices=("space", "path", "graph", "check", "init", "catalog"), help=(
        "space: abrir el espacio 3D para ubicar máquinas; path: ver en 3D el recorrido de cada rutina; graph: "
        "distancias y orden propuesto en texto; check: validar y "
        "contar zonas; init: crear data/gyms.json; catalog: volver a descargar el catálogo de Hevy."))
    gym_parser.add_argument("--port", type=int, help="Puerto local de gym space (8765) o gym path (8766); 0 elige uno libre.")
    gym_parser.add_argument("--no-browser", action="store_true", help="No abrir el navegador con gym space o gym path.")
    args = parser.parse_args(argv)
    try:
        if args.command == "setup":
            training.setup()
        elif args.command == "pull":
            training.pull()
        elif args.command == "report":
            training.report(args.workout, args.force)
        elif args.command == "gym":
            gym.gym_command(args.action, args.port, not args.no_browser)
        elif args.command == "routine" and args.action == "export":
            training.routine_export(args.reference, args.out)
        elif args.command == "routine":
            training.routine_apply(args.file, args.confirm)
        else:
            training.sync(args.weeks)
        return 0
    except (HevyError, OSError, EOFError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nOperación cancelada.", file=sys.stderr)
        return 130
