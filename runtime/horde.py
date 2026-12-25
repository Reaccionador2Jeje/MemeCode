"""Anonymous access to the officially documented AI Horde chat front.

AI Horde is a community service, not an OpenCode proxy. No private credentials
are required or sent; all work is subject to its ordinary anonymous limits.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
import urllib.error
import urllib.request

BASE_URL = "https://oai.aihorde.net/v1"
AUTO_MODEL = "horde:auto"
USER_AGENT = "MemeCode:2:https://github.com/Reaccionador2Jeje/MemeCode"
PRIVACY_NOTICE = ("AI Horde ejecuta las peticiones en equipos de voluntarios. "
                  "Usa solo proyectos y datos que puedas compartir; no envíes información privada. "
                  "Los modelos y las colas cambian, y el acceso anónimo tiene prioridad baja.")


class HordeError(Exception):
    """An actionable error from the public community service."""


@dataclass(frozen=True)
class Model:
    id: str
    workers: int
    context: int
    max_output: int
    queued: float
    supports_tools: bool

    @property
    def label(self) -> str:
        return self.id.split("/", 1)[-1]


def eligible_id(model: str) -> bool:
    """Show coding/general-purpose models rather than roleplay or safety-stripped variants."""
    if not re.fullmatch(r"[A-Za-z0-9._/-]{1,180}", model) or "/" not in model:
        return False
    name = model.rsplit("/", 1)[-1].lower()
    blocked = ("uncensored", "abliterat", "heretic", "nsfw", "roleplay", "lumimaid", "rp", "magnum", "stheno", "lunaris", "nocturne")
    if any(word in name for word in blocked):
        return False
    return any(word in name for word in ("qwen", "devstral", "codestral", "deepseek", "llama", "gemma", "starcoder", "gpt-oss", "mistral", "lfm"))


def _integer(value, default=0) -> int:
    return value if type(value) is int and value > 0 else default


def parse_catalog(payload: dict) -> list[Model]:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise HordeError("El catálogo de AI Horde devolvió un formato inesperado.")
    found: dict[str, Model] = {}
    for entry in payload["data"]:
        if not isinstance(entry, dict):
            continue
        ident = entry.get("id")
        if not isinstance(ident, str) or not eligible_id(ident):
            continue
        stats = entry.get("x_horde")
        limits = entry.get("top_provider")
        params = entry.get("supported_parameters")
        if not isinstance(stats, dict) or not isinstance(limits, dict) or not isinstance(params, list):
            continue
        workers = _integer(stats.get("workers"))
        context = _integer(limits.get("context_length"), _integer(entry.get("context_length")))
        output = _integer(limits.get("max_completion_tokens"))
        queue = stats.get("queued", 0)
        queue = float(queue) if type(queue) in (int, float) and 0 <= queue < 1e12 else 0.0
        if workers < 1 or context < 2048 or output < 128:
            continue
        found[ident] = Model(ident, workers, context, output, queue, "tools" in params)
    return sorted(found.values(), key=_rank)


def _rank(model: Model) -> tuple:
    name = model.label.lower()
    coding = any(word in name for word in ("coder", "devstral", "codestral", "starcoder"))
    # Prefer coding-capable models with sufficient context and modest queues.
    # The queue is a rough load signal, not an ETA or quality benchmark.
    return (not model.supports_tools, model.context < 8192,
            model.queued / model.workers > 4096, not coding,
            model.queued / model.workers, -min(model.context, 65536), -model.workers, model.id)


def _error_message(exc: urllib.error.HTTPError) -> str:
    try:
        payload = json.loads(exc.read(4000))
        error = payload.get("error", {})
        detail = error.get("message", "") if isinstance(error, dict) else ""
    except (ValueError, AttributeError):
        detail = ""
    hint = {
        403: "El acceso anónimo no admite esta solicitud ahora (puede superar los límites gratuitos). Reduce la tarea o el contexto.",
        404: "El modelo o sus herramientas no están disponibles. Actualiza /models y elige otro.",
        429: "La cola anónima está ocupada. Espera y vuelve a probar; no se enviará otra petición automáticamente.",
        502: "El trabajador o la red comunitaria no completó la solicitud.",
        503: "No hay trabajadores elegibles o la cola supera el tiempo disponible. Prueba más tarde u otro modelo.",
    }.get(exc.code, "La solicitud fue rechazada.")
    return f"AI Horde HTTP {exc.code}: {hint}" + (f" ({detail[:300]})" if isinstance(detail, str) and detail else "")


def _json_request(request: urllib.request.Request, *, timeout: int) -> dict:
    try:
        with urllib.request.urlopen(request, timeout=timeout) as result:
            raw = result.read(2_000_001)
    except urllib.error.HTTPError as exc:
        raise HordeError(_error_message(exc)) from exc
    except (OSError, urllib.error.URLError, TimeoutError) as exc:
        raise HordeError("No se pudo contactar a AI Horde o terminó el tiempo de espera. No se reintentó automáticamente.") from exc
    if len(raw) > 2_000_000:
        raise HordeError("La respuesta de AI Horde es demasiado grande.")
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise HordeError("AI Horde no devolvió JSON válido.") from exc
    if not isinstance(payload, dict) or payload.get("error"):
        raise HordeError("AI Horde devolvió una respuesta de error inesperada.")
    return payload


def _headers() -> dict[str, str]:
    # The official front uses anonymous access when Authorization is absent.
    return {"Accept": "application/json", "Content-Type": "application/json",
            "User-Agent": USER_AGENT, "Client-Agent": USER_AGENT}


def discover() -> list[Model]:
    request = urllib.request.Request(BASE_URL + "/models", headers=_headers(), method="GET")
    return parse_catalog(_json_request(request, timeout=12))


def choose_model(*, tools_enabled: bool = True) -> Model:
    models = [model for model in discover() if not tools_enabled or model.supports_tools]
    if not models:
        raise HordeError("No hay modelos comunitarios compatibles en línea ahora. Usa /models para actualizar o prueba más tarde.")
    # Avoid very small contexts for coding when a larger one is available.
    usable = [model for model in models if model.context >= 8192 and model.max_output >= 512]
    if tools_enabled and not usable:
        raise HordeError("No hay un modelo anónimo con herramientas y contexto suficiente para programar en este momento.")
    return (usable or models)[0]


def complete(messages: list[dict], *, model: str, tools: list[dict] | None = None) -> dict:
    actual = choose_model(tools_enabled=bool(tools)).id if model == AUTO_MODEL else model
    if not eligible_id(actual):
        raise HordeError("ID de modelo de AI Horde no admitido. Selecciona un modelo del catálogo.")
    body = {"model": actual, "messages": messages, "stream": False,
            "max_tokens": 512 if tools else 128, "temperature": 0.2,
            "horde": {"context_fit": "grow", "conformance": "strict",
                      "include_reasoning": False, "availability_mode": "fail_fast"}}
    if tools:
        body["tools"] = tools
    request = urllib.request.Request(BASE_URL + "/chat/completions",
                                     data=json.dumps(body).encode("utf-8"),
                                     headers=_headers(), method="POST")
    payload = _json_request(request, timeout=120)
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise HordeError("AI Horde respondió sin alternativas de chat.")
    message = choices[0].get("message")
    if not isinstance(message, dict):
        raise HordeError("AI Horde respondió sin mensaje de chat.")
    if choices[0].get("finish_reason") == "length":
        if message.get("tool_calls"):
            raise HordeError("AI Horde alcanzó el límite de salida durante una llamada a herramientas. Divide la tarea.")
        text = message.get("content")
        if isinstance(text, str):
            message = {**message, "content": text + "\n\n[Límite de salida de AI Horde; divide la tarea para continuar.]"}
    return {**message, "_memecode_model": str(payload.get("model") or actual)}
