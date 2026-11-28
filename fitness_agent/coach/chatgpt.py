"""Sign in with ChatGPT (token sharing para apps open source y locales) y Responses API con el plan del usuario.

Flujo oficial: https://developers.openai.com/siwc/token-sharing-open-source/sign-in
- Callback solo en 127.0.0.1 (puerto 1455 por defecto). Por eso el agente corre en la Mac, no en Cloudflare.
- Access token de 1 h; refresh token rotativo de 30 días: se guarda siempre el último y se serializa la renovación.
- Sin API key ni otra facturación: si el plan no está disponible, la etapa queda pendiente para reintentar.
"""

import base64
import hashlib
import json
import secrets
import time
import uuid
from urllib.parse import urlencode

import httpx
import jwt

from .loopback import wait_for_callback
from ..runtime import oauth_state, save_credentials
from .private import CoachError, locked

ISSUER = "https://auth.openai.com"
RESOURCE = "https://api.openai.com/v1"
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
REQUIRED = {"resource.invoke", "chatgpt.tokens.use.direct"}
CALLBACK_PATH = "/auth/callback"
DEFAULT_PORT = 1455
SAFE_CODES = {"access_denied", "invalid_grant", "invalid_scope", "rate_limit_exceeded", "model_not_found",
              "insufficient_quota", "subscription_sharing_usage_limit_exceeded",
              "subscription_sharing_usage_unavailable", "refresh_token_reused", "refresh_token_expired"}


class PlanUnavailable(CoachError):
    """Límite del plan o servicio no disponible: reintentar más tarde, no es un error de datos."""


def _code(response):
    try:
        error = response.json().get("error", "")
        code = error.get("code", "") if isinstance(error, dict) else error
    except (ValueError, AttributeError):
        code = ""
    return code if isinstance(code, str) and code in SAFE_CODES else ""


def _checked(response, stage):
    if response.is_success:
        return response
    code = _code(response)
    raise CoachError(f"{stage}: HTTP {response.status_code}" + (f" ({code})" if code else "") + ".")


class ChatGPTSession:
    def __init__(self, client=None):
        self.client = client or httpx.Client(timeout=httpx.Timeout(30, read=180), follow_redirects=False)

    # ── Registro e inicio de sesión ──────────────────────────────────────────────────────────────
    def registration(self):
        saved = oauth_state("CHATGPT_REGISTRATION_JSON")
        if saved is None:
            # Identificador estable de esta Mac; no se comparte con otros proyectos.
            saved = {"ext_agent_host_id": f"urn:uuid:{uuid.uuid4()}", "redirect_port": DEFAULT_PORT}
            save_credentials(CHATGPT_REGISTRATION_JSON=saved)
        return saved

    def sign_in(self, port=None):
        with locked("chatgpt-refresh"):
            identity = self._sign_in(port)
        return {"email": identity.get("email"), "models": self.models()}

    def _sign_in(self, port):
        reg = self.registration()
        verifier = secrets.token_urlsafe(48)
        state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        session = oauth_state("CHATGPT_SESSION_JSON") or {}

        def authorize_url(redirect_uri):
            query = {
                "client_id": reg.get("client_id", "dynamic_agent_client"),
                "ext_agent_host_id": reg["ext_agent_host_id"], "response_type": "code",
                "redirect_uri": redirect_uri, "scope": SCOPES, "resource": RESOURCE, "state": state, "nonce": nonce,
                "code_challenge_method": "S256",
                "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("="),
            }
            if "client_id" not in reg:
                query["agent_name_hint"] = "Fitness AI Agent (local)"
            elif session.get("id_token"):
                query["id_token_hint"] = session["id_token"]
            return f"{ISSUER}/api/accounts/authorize?{urlencode(query)}"

        params, redirect_uri = wait_for_callback(port or reg.get("redirect_port", DEFAULT_PORT), CALLBACK_PATH, authorize_url)
        if not secrets.compare_digest(params.get("state", ""), state):
            raise CoachError("El state del callback no coincide; se descartó.")
        if params.get("error"):
            raise CoachError("OpenAI no autorizó la conexión.")
        issued = params.get("client_id", reg.get("client_id"))
        if not issued or issued == "dynamic_agent_client" or (reg.get("client_id") and issued != reg["client_id"]):
            raise CoachError("OpenAI no devolvió un registro válido.")
        reg["client_id"] = issued
        save_credentials(CHATGPT_REGISTRATION_JSON=reg)
        tokens = _checked(self.client.post(f"{ISSUER}/api/accounts/oauth/token", data={
            "grant_type": "authorization_code", "client_id": issued, "code": params.get("code", ""),
            "code_verifier": verifier, "redirect_uri": redirect_uri, "resource": RESOURCE,
        }), "Intercambio OAuth").json()
        identity = self._verify_id_token(tokens.get("id_token", ""), issued, nonce)
        if reg.get("subject", identity["sub"]) != identity["sub"]:
            raise CoachError("La cuenta de ChatGPT no es la misma que se registró en esta Mac.")
        reg["subject"] = identity["sub"]
        save_credentials(CHATGPT_REGISTRATION_JSON=reg)
        if not REQUIRED <= set(tokens.get("scope", "").split()):
            raise CoachError("Sesión válida, pero la cuenta no habilitó el uso del plan (chatgpt.tokens.use.direct).")
        self._store(tokens, reg)
        return identity

    def _verify_id_token(self, token, audience, nonce):
        jwks = _checked(self.client.get(f"{ISSUER}/.well-known/jwks.json"), "JWKS").json()
        try:
            kid = jwt.get_unverified_header(token)["kid"]
            key = next(k for k in jwks["keys"] if k["kid"] == kid)
            identity = jwt.decode(token, jwt.PyJWK.from_dict(key).key, algorithms=["RS256"], audience=audience,
                                  issuer=ISSUER, leeway=5, options={"require": ["sub", "exp", "iat", "nonce"]})
            if not secrets.compare_digest(identity["nonce"], nonce) or not identity["sub"]:
                raise ValueError
            return identity
        except (jwt.PyJWTError, KeyError, StopIteration, ValueError, TypeError):
            raise CoachError("No se pudo verificar la identidad de la cuenta.") from None

    def _store(self, tokens, reg):
        previous = oauth_state("CHATGPT_SESSION_JSON") or {}
        save_credentials(CHATGPT_SESSION_JSON={
            "client_id": reg["client_id"], "subject": reg["subject"], "host_id": reg["ext_agent_host_id"],
            "access_token": tokens["access_token"],
            "refresh_token": tokens.get("refresh_token") or previous.get("refresh_token", ""),
            "id_token": tokens.get("id_token") or previous.get("id_token", ""),
            "scope": tokens.get("scope") or previous.get("scope", ""),
            "expires_at": time.time() + int(tokens.get("expires_in", 3600)),
        })

    # ── Renovación ───────────────────────────────────────────────────────────────────────────────
    def access_token(self):
        with locked("chatgpt-refresh"):
            reg = self.registration()
            saved = oauth_state("CHATGPT_SESSION_JSON")
            if not saved:
                raise CoachError("Iniciá sesión: python -m fitness_agent coach login")
            if saved.get("client_id") != reg.get("client_id") or saved.get("subject") != reg.get("subject"):
                raise CoachError("La sesión guardada no corresponde a este registro; iniciá sesión de nuevo.")
            if saved["expires_at"] - time.time() > 120:
                return saved["access_token"]
            try:
                response = self.client.post(f"{ISSUER}/api/accounts/oauth/token", data={
                    "grant_type": "refresh_token", "client_id": saved["client_id"],
                    "refresh_token": saved["refresh_token"], "resource": RESOURCE,
                })
            except httpx.HTTPError:
                raise PlanUnavailable("Sin conexión para renovar la sesión de ChatGPT; se reintentará.") from None
            if response.status_code in (400, 401):
                save_credentials(CHATGPT_SESSION_JSON=None)
                raise CoachError("La sesión de ChatGPT expiró o fue revocada: python -m fitness_agent coach login")
            if response.status_code >= 500 or response.status_code == 429:
                raise PlanUnavailable(f"OpenAI no renovó la sesión (HTTP {response.status_code}); se reintentará.")
            tokens = _checked(response, "Renovación OAuth").json()
            if not tokens.get("refresh_token"):
                raise CoachError("La renovación no devolvió el nuevo refresh token.")
            tokens.setdefault("scope", saved["scope"])
            if not REQUIRED <= set(tokens["scope"].split()):
                raise CoachError("La cuenta ya no autoriza el uso del plan.")
            self._store(tokens, reg)
            return tokens["access_token"]

    def status(self):
        saved = oauth_state("CHATGPT_SESSION_JSON")
        return None if not saved else {"expires_in_s": int(saved["expires_at"] - time.time()), "scope": saved["scope"]}

    # ── Modelos e inferencia ─────────────────────────────────────────────────────────────────────
    def models(self):
        catalog = _checked(self.client.get(f"{RESOURCE}/models", headers=self._headers()), "Catálogo").json()
        return [m.get("slug") or m.get("id") for m in catalog.get("models", catalog.get("data", []))
                if m.get("visibility", "list") == "list" and (m.get("slug") or m.get("id"))]

    def _headers(self):
        return {"Authorization": f"Bearer {self.access_token()}", "Content-Type": "application/json"}

    def structured(self, model, instructions, payload, schema_name, schema, reasoning="high"):
        """Una llamada a /responses con salida JSON estricta. `store:false` y `stream:true` son obligatorios."""
        body = {
            "model": model, "store": False, "stream": True, "instructions": instructions,
            "input": [{"role": "user", "content": [{"type": "input_text", "text": payload}]}],
            "text": {"format": {"type": "json_schema", "name": schema_name, "strict": True, "schema": schema}},
            "reasoning": {"effort": reasoning},
        }
        parts, completed = {}, None
        try:
            with self.client.stream("POST", f"{RESOURCE}/responses", headers=self._headers(), json=body) as response:
                if response.status_code == 429 or response.status_code >= 500:
                    raise PlanUnavailable(f"El plan no respondió (HTTP {response.status_code}); se reintentará.")
                if not response.is_success:
                    response.read()
                    _checked(response, "Responses API")
                for line in response.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    event = json.loads(data)
                    kind = event.get("type")
                    index = (event.get("output_index", 0), event.get("content_index", 0))
                    if kind == "response.output_text.delta":
                        parts[index] = parts.get(index, "") + event.get("delta", "")
                    elif kind == "response.output_text.done":
                        parts[index] = event.get("text", parts.get(index, ""))
                    elif kind == "response.completed":
                        completed = event.get("response") or {}
                    elif kind in {"error", "response.failed", "response.incomplete"}:
                        error = event.get("error") or (event.get("response") or {}).get("error") or {}
                        code = error.get("code", "")
                        if code.startswith("subscription_sharing") or code == "rate_limit_exceeded":
                            raise PlanUnavailable(f"Límite del plan de ChatGPT ({code}); se reintentará.")
                        raise CoachError("El modelo no completó la respuesta" + (f" ({code})" if code in SAFE_CODES else "") + ".")
        except httpx.HTTPError:
            raise PlanUnavailable("Se cortó la conexión con OpenAI; se reintentará.") from None
        if completed is None or completed.get("status") not in (None, "completed"):
            raise PlanUnavailable("La respuesta no se confirmó como completa; se reintentará.")
        text = "".join(parts[k] for k in sorted(parts))
        try:
            return json.loads(text), {"response_id": completed.get("id"), "model": completed.get("model") or model,
                                      "usage": completed.get("usage") or {}}
        except ValueError:
            raise CoachError("El modelo devolvió JSON inválido.") from None
