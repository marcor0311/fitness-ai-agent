"""Parse the fitness agent CLI and dispatch its commands."""

import argparse
import sqlite3
import sys

from .commands import coach, gym, pulse, training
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
    store_parser = sub.add_parser("store", help="Copia local completa en SQLite (data/fitness.db).")
    store_parser.add_argument("action", choices=("import", "backfill", "captures", "reports", "push", "status"), help=(
        "import: copiar los archivos existentes de data/; backfill: descargar todo el historial y el catálogo "
        "de Hevy; captures: traer de Hevy Web la hora de cada serie (completed_at) de los entrenamientos sin captura, "
        "espaciado y sin reintentar ante 429; reports: reconstruir sin modelo el reporte de cada sesión pasada; push: subir a la nube los resúmenes, el catálogo y la base de cada rutina; status: contar lo guardado."))
    store_parser.add_argument("--limit", type=int, help="captures: máximo de entrenamientos por ejecución.")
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
    hr_parser = sub.add_parser("heart-rate", help=(
        "Gráfica de frecuencia cardíaca del último entrenamiento, desde el perfil público de Hevy Web (sin sesión)."))
    hr_parser.add_argument("workout", help="ID del entrenamiento; debe ser el último del perfil.")
    hr_parser.add_argument("--username", help="Usuario de Hevy (o variable HEVY_USERNAME).")
    hr_parser.add_argument("--out", help="Ruta del HTML (por defecto data/heart-rate/<id>.html).")
    hr_parser.add_argument("--no-browser", action="store_true", help="No abrir el navegador.")
    coach_parser = sub.add_parser("coach", help="Agente analista: informe por correo de cada entrenamiento nuevo.")
    coach_parser.add_argument("action", choices=("run", "preview", "validate", "email-test", "login", "gmail-auth",
                                                 "config", "status", "install", "uninstall"), help=(
        "run: procesar lo pendiente; preview: abrir una vista local del reporte; login: Sign in with ChatGPT; "
        "gmail-auth: autorizar el envío; config: modelo, razonamiento y fecha de inicio; status; install/uninstall: "
        "ejecución automática con launchd."))
    coach_parser.add_argument("--workout", help="run: analizar y enviar un entrenamiento concreto de Hevy.")
    coach_parser.add_argument("--dry-run", action="store_true", help="run: analizar sin enviar ni registrar.")
    coach_parser.add_argument("--model", help="login/config: modelo del catálogo de tu cuenta.")
    coach_parser.add_argument("--reasoning", choices=("low", "medium", "high"), help="config: esfuerzo de razonamiento.")
    coach_parser.add_argument("--since", help="config: fecha ISO desde la que se informan entrenamientos.")
    coach_parser.add_argument("--email", help="gmail-auth/config: dirección que recibe los informes.")
    coach_parser.add_argument("--sender", help="config: cuenta de Gmail que envía (la del token).")
    coach_parser.add_argument("--gmail-token-file", help=(
        "config: importar un token de Gmail (gmail.send) a .env; el archivo original se conserva."))
    coach_parser.add_argument("--fixture", choices=("synthetic", "synthetic-upper", "b-lower"), default="synthetic",
                              help="preview/validate/email-test: fuente local de datos.")
    coach_parser.add_argument("--report-link-file", help="email-test: archivo privado con un enlace autorizado del reporte.")
    coach_parser.add_argument("--analysis-file", help="preview/validate/email-test: comentario guardado en JSON.")
    coach_parser.add_argument("--out", help="preview/email-test: ruta del archivo HTML o EML.")
    coach_parser.add_argument("--deterministic", action="store_true", help="run: generar el informe sin llamar al modelo.")
    coach_parser.add_argument("--confirm-send", action="store_true",
                              help="email-test: enviar un único correo de prueba al destinatario configurado.")
    coach_parser.add_argument("--no-browser", action="store_true", help="preview: no abrir el navegador.")
    args = parser.parse_args(argv)
    try:
        if args.command == "setup":
            training.setup()
        elif args.command == "pull":
            training.pull()
        elif args.command == "report":
            training.report(args.workout, args.force)
        elif args.command == "store":
            training.store_command(args.action, args.limit)
        elif args.command == "heart-rate":
            pulse.heart_rate_command(args.workout, args.username, args.out, not args.no_browser)
        elif args.command == "coach":
            coach.coach_command(args)
        elif args.command == "gym":
            gym.gym_command(args.action, args.port, not args.no_browser)
        elif args.command == "routine" and args.action == "export":
            training.routine_export(args.reference, args.out)
        elif args.command == "routine":
            training.routine_apply(args.file, args.confirm)
        else:
            training.sync(args.weeks)
        return 0
    except (HevyError, OSError, EOFError, ValueError, sqlite3.Error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nOperación cancelada.", file=sys.stderr)
        return 130
