"""Envío por Gmail API con permiso exclusivo `gmail.send` (sin lectura del buzón).

Mismo enfoque que aws-cloud-consultant-agent: cliente OAuth de escritorio descargado de Google Cloud,
consentimiento local en 127.0.0.1 con PKCE y token propio de este proyecto en el directorio privado.
"""

import base64
import hashlib
import secrets
import time
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from urllib.parse import urlencode

import httpx

from .loopback import wait_for_callback
from ..runtime import credential, oauth_state, save_credentials
from .private import CoachError, locked, read_json

SCOPE = "https://www.googleapis.com/auth/gmail.send"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


class GmailUnavailable(CoachError):
    """Falla transitoria: reintentar el envío más tarde."""


class GmailAmbiguous(CoachError):
    """Gmail pudo haber aceptado el mensaje sin confirmarlo: no reintentar solo."""


def load_client():
    client_id = credential("GMAIL_CLIENT_ID")
    client_secret = credential("GMAIL_CLIENT_SECRET")
    if not client_id or not client_secret:
        raise CoachError("Configurá GMAIL_CLIENT_ID y GMAIL_CLIENT_SECRET en .env.")
    return {"client_id": client_id, "client_secret": client_secret}


def import_token(path):
    """Copy Gmail credentials from an authorized-user export into .env."""
    saved = read_json(path) or {}
    if SCOPE not in (saved.get("scopes") or str(saved.get("scope", "")).split()):
        raise CoachError("El token de Gmail configurado no tiene permiso gmail.send.")
    if saved.get("token_uri", TOKEN_URL) != TOKEN_URL or not all(
            saved.get(key) for key in ("refresh_token", "client_id", "client_secret")):
        raise CoachError("El token de Gmail configurado no tiene el formato esperado.")
    with locked("gmail-refresh"):
        save_credentials(GMAIL_CLIENT_ID=saved["client_id"], GMAIL_CLIENT_SECRET=saved["client_secret"],
                         GMAIL_SESSION_JSON={"refresh_token": saved["refresh_token"], "scope": SCOPE})


def authorize(email):
    with locked("gmail-refresh"):
        _authorize(email)


def _authorize(email):
    info = load_client()
    verifier, state = secrets.token_urlsafe(48), secrets.token_urlsafe(32)

    def url(redirect_uri):
        return AUTH_URL + "?" + urlencode({
            "client_id": info["client_id"], "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPE,
            "access_type": "offline", "prompt": "consent", "login_hint": email, "state": state,
            "code_challenge_method": "S256",
            "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("="),
        })

    params, redirect_uri = wait_for_callback(0, "/", url)
    if not secrets.compare_digest(params.get("state", ""), state) or "code" not in params:
        raise CoachError("Google no autorizó el envío.")
    response = httpx.post(TOKEN_URL, data={
        "grant_type": "authorization_code", "code": params["code"], "code_verifier": verifier,
        "client_id": info["client_id"], "client_secret": info["client_secret"], "redirect_uri": redirect_uri,
    }, timeout=20)
    if not response.is_success:
        raise CoachError(f"Google rechazó el intercambio del código (HTTP {response.status_code}).")
    tokens = response.json()
    if SCOPE not in tokens.get("scope", "").split() or not tokens.get("refresh_token"):
        raise CoachError("No se concedió gmail.send con acceso sin conexión.")
    save_credentials(GMAIL_SESSION_JSON={
        "refresh_token": tokens["refresh_token"], "access_token": tokens["access_token"],
        "expires_at": time.time() + int(tokens.get("expires_in", 3600)), "scope": SCOPE,
    })


def access_token():
    with locked("gmail-refresh"):
        saved = oauth_state("GMAIL_SESSION_JSON")
        if not saved:
            raise CoachError("Autorizá Gmail: python -m fitness_agent coach gmail-auth")
        if saved.get("expires_at", 0) - time.time() > 120:
            return saved["access_token"]
        info = load_client()
        try:
            response = httpx.post(TOKEN_URL, data={
                "grant_type": "refresh_token", "refresh_token": saved["refresh_token"],
                "client_id": info["client_id"], "client_secret": info["client_secret"],
            }, timeout=20)
        except httpx.HTTPError:
            raise GmailUnavailable("Sin conexión con Google; se reintentará el envío.") from None
        if response.status_code == 400:
            # invalid_grant: revocado o vencido (en apps "En prueba" Google lo vence a los 7 días).
            raise CoachError("Google rechazó renovar el acceso; ejecutá python -m fitness_agent coach gmail-auth")
        if not response.is_success:
            raise GmailUnavailable(f"Google no renovó el acceso (HTTP {response.status_code}); se reintentará.")
        tokens = response.json()
        saved.update(access_token=tokens["access_token"], expires_at=time.time() + int(tokens.get("expires_in", 3600)))
        if tokens.get("refresh_token"):
            saved["refresh_token"] = tokens["refresh_token"]
        save_credentials(GMAIL_SESSION_JSON=saved)
        return saved["access_token"]


def build_message(sender, recipient, subject, text, html, reference, images=None, *, sender_name="Fitness AI Coach"):
    """images: {content_id: png} incrustadas en el HTML, que las cita como src="cid:<content_id>"."""
    message = EmailMessage()
    message["From"] = formataddr((sender_name, sender))
    message["To"] = recipient
    message["Subject"] = subject
    message["Message-ID"] = make_msgid(idstring=reference[:24], domain="fitness-ai-agent.local")
    message.set_content(text)
    message.add_alternative(html, subtype="html")
    if images:
        html_part = message.get_payload()[-1]
        for content_id, png in images.items():
            html_part.add_related(png, maintype="image", subtype="png", cid=f"<{content_id}>",
                                  disposition="inline", filename=f"{content_id.split('@')[0]}.png")
    return message


def send(message):
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    token = access_token()
    try:
        response = httpx.post(SEND_URL, headers={"Authorization": f"Bearer {token}"}, json={"raw": raw},
                              timeout=30, follow_redirects=False)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
        raise GmailUnavailable("No se pudo conectar con Gmail; se reintentará.") from None
    except httpx.HTTPError:
        # Ambiguo: pudo haberse enviado. No reintentar solo; queda marcado para revisión.
        raise GmailAmbiguous("Gmail no confirmó el envío (tiempo agotado); revisá tu bandeja antes de reenviar.") from None
    if response.status_code == 429:
        raise GmailUnavailable(f"Gmail no aceptó el envío (HTTP {response.status_code}); se reintentará.")
    if response.status_code >= 500:
        raise GmailAmbiguous(f"Gmail no confirmó el envío (HTTP {response.status_code}).")
    if not response.is_success:
        raise CoachError(f"Gmail rechazó el mensaje (HTTP {response.status_code}).")
    try:
        message_id = response.json()["id"]
    except (ValueError, KeyError, TypeError):
        raise GmailAmbiguous("Gmail no confirmó el ID del mensaje.") from None
    if not isinstance(message_id, str) or not message_id:
        raise GmailAmbiguous("Gmail no confirmó el ID del mensaje.")
    return message_id
