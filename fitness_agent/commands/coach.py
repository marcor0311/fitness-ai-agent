"""Lift Intelligence report preview and local delivery commands."""

from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import webbrowser

from .. import cloud, runtime
from ..coach import private
from ..hevy import HevyError
from ..runtime import private_write


def coach_command(args):
    """Agente analista (LangGraph + ChatGPT + Gmail). Importación diferida: requiere requirements-agent.txt."""
    try:
        if args.action in {"preview", "validate", "email-test"}:
            from ..coach import gmail, presentation, sample, web_report
            context, analyst = sample.load(runtime.ROOT / "data", args.fixture,
                                           Path(args.analysis_file) if args.analysis_file else None)
            if args.action == "validate":
                print(json.dumps(context["summary"], ensure_ascii=False, indent=2))
            elif args.action == "preview":
                path = Path(args.out) if args.out else runtime.ROOT / "data" / "coach" / "previews" / f"{args.fixture}-v8.html"
                original = web_report.original_chart(
                    sample.chart_snapshot(runtime.ROOT / "data", args.fixture), context["workout"]
                ) if context["cardiovascular"] else None
                private_write(path, presentation.render_preview(runtime.ROOT, runtime.ROOT / "data", context, analyst, original))
                print(f"Vista previa V8 ({args.fixture}): {path}")
                if not args.no_browser:
                    webbrowser.open(path.resolve().as_uri())
            else:
                config = private.settings()
                recipient = config.get("email")
                if args.confirm_send and not recipient:
                    raise private.CoachError("Configurá un destinatario con coach gmail-auth o coach config --email.")
                recipient = recipient or "preview@example.invalid"
                wid = context["workout"]["id"]
                # Exercise the shared notification template without publishing a fixture.
                expected_origin = os.environ.get("CLOUD_API_URL", cloud.DEFAULT_URL)
                link = "https://preview.example.invalid/report"
                if args.confirm_send and not args.report_link_file:
                    raise private.CoachError("Para un envío real, indicá --report-link-file con un enlace autorizado.")
                try:
                    if args.report_link_file:
                        from urllib.parse import urlsplit
                        link = Path(args.report_link_file).read_text(encoding="utf-8").strip()
                        parts = urlsplit(link)
                        if parts.path != "/report" or not parts.fragment or parts.query:
                            raise ValueError("Invalid report link")
                    else:
                        expected_origin = link
                    rendered = subprocess.run(["node", "--input-type=module", "-e",
                        "import {readFileSync} from 'node:fs';"
                        "import {reportEmail} from './shared/report-email.ts';"
                        "const [url, origin] = JSON.parse(readFileSync(0, 'utf8'));"
                        "console.log(JSON.stringify(reportEmail(url, origin)));"], cwd=runtime.ROOT, check=True,
                        input=json.dumps([link, expected_origin]), capture_output=True, text=True)
                    result = json.loads(rendered.stdout)
                except (OSError, ValueError, subprocess.CalledProcessError):
                    raise private.CoachError("Usá Node con soporte TypeScript y un enlace autorizado del Worker.") from None
                title = " ".join(context["workout"]["title"].split())
                message = gmail.build_message(config.get("sender") or recipient, recipient,
                                              f"[Test] Lift Intelligence | {title}",
                                              result["text"], result["html"], wid, sender_name="Lift Intelligence")
                path = Path(args.out) if args.out else runtime.ROOT / "data" / "coach" / "previews" / f"{args.fixture}-v8.eml"
                private_write(path, message.as_string())
                print(f"Archivo de prueba V8: {path}")
                if args.confirm_send:
                    message_id = gmail.send(message)
                    print(f"Gmail aceptó el correo de prueba: {message_id}.")
        elif args.action == "login":
            from ..coach.chatgpt import ChatGPTSession
            result = ChatGPTSession().sign_in()
            print(f"Sesión de ChatGPT iniciada. Modelos disponibles: {', '.join(result['models']) or 'ninguno'}.")
            if args.model:
                private.save_settings(model=args.model)
        elif args.action == "gmail-auth":
            from ..coach import gmail
            email = (args.email or input("Tu dirección de Gmail (remitente y destinatario): ")).strip()
            if "@" not in email:
                raise HevyError("Dirección de correo inválida.")
            gmail.authorize(email)
            private.save_settings(email=email)
            print("Gmail autorizado solo para enviar (gmail.send).")
        elif args.action == "config":
            token_file = args.gmail_token_file and str(Path(args.gmail_token_file).expanduser().resolve())
            for address in (args.email, args.sender):
                if address and "@" not in address:
                    raise HevyError("Dirección de correo inválida.")
            changes = {k: v for k, v in (("model", args.model), ("reasoning", args.reasoning), ("since", args.since),
                                         ("email", args.email), ("sender", args.sender)) if v}
            if token_file:
                from ..coach import gmail
                gmail.import_token(Path(token_file))
            print(json.dumps(private.save_settings(**changes) if changes else private.settings(), indent=2))
        elif args.action == "status":
            from ..coach import launchd
            from ..coach.chatgpt import ChatGPTSession
            config = private.settings()
            print(f"Directorio privado: {private.secrets_dir()}")
            print(f"ChatGPT: {'sesión guardada' if ChatGPTSession().status() else 'sin sesión (coach login)'}")
            authorized = runtime.oauth_state("GMAIL_SESSION_JSON") is not None
            print(f"Gmail: {'listo' if authorized else 'sin autorizar (coach gmail-auth)'}"
                  f" · de: {config.get('sender') or config.get('email', '—')} · a: {config.get('email', '—')}")
            print(f"Modelo: {config.get('model', 'primero del catálogo')} · desde: {config.get('since', 'primera ejecución')}")
            print(f"Ejecución automática: {'instalada' if launchd.plist_path().exists() else 'no instalada (coach install)'}")
        elif args.action == "install":
            from ..coach import launchd
            path, log = launchd.install(runtime.ROOT)
            print(f"LaunchAgent instalado: {path}\nSe ejecuta al iniciar sesión y cada 5 minutos. Registro: {log}")
        elif args.action == "uninstall":
            from ..coach import launchd
            print(f"LaunchAgent eliminado: {launchd.uninstall()}")
        else:
            from ..coach.runner import Runner
            stamp = lambda message: print(f"[{datetime.now().isoformat(timespec='seconds')}] {message}", flush=True)
            preview = runtime.ROOT / "data" / "coach" / "previews" if args.dry_run else None
            result = Runner(runtime.ROOT, private_write, runtime.load_key, runtime.load_read_auth, stamp,
                            load_report_auth=runtime.load_chart_auth).run(
                args.workout, args.dry_run, preview, deterministic=args.deterministic)
            if preview and result.get("analyzed"):
                print(f"Vistas previas en {preview}")
    except ModuleNotFoundError as exc:
        if exc.name not in {"langgraph", "google", "requests", "httpx", "jwt"}:
            raise
        raise HevyError("Faltan dependencias del agente: .venv/bin/pip install -r requirements-agent.txt") from None
    except private.CoachError as exc:
        raise HevyError(str(exc)) from None
