"""Agente analista: LangGraph + Sign in with ChatGPT + Gmail, ejecutado en la Mac del usuario.

El Worker de Cloudflare sigue recibiendo los webhooks de Hevy las 24 h. Este paquete corre localmente
(launchd) en cuanto la Mac está en línea: descarga lo pendiente, genera el informe y lo envía por correo.
Requiere las dependencias de `requirements-agent.txt`; el resto del proyecto sigue sin dependencias.
"""
