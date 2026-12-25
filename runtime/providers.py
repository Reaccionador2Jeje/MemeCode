"""Built-in provider catalog and billing-aware connection validation.

No API keys, downloads or network requests are bundled with this catalog.
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

try:
    from . import horde
except ImportError:
    import horde

OPENROUTER_URL = "https://openrouter.ai/api/v1"
GROQ_URL = "https://api.groq.com/openai/v1"
OLLAMA_URL = "http://127.0.0.1:11434/v1"
OPENAI_URL = "https://api.openai.com/v1"
ANTHROPIC_URL = "https://api.anthropic.com/v1"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"
OPENROUTER_FREE_MODEL = "openrouter/free"
DEFAULT_MODEL = horde.AUTO_MODEL
DEFAULT_BASE_URL = horde.BASE_URL


@dataclass(frozen=True)
class Preset:
    id: str
    label: str
    model: str
    url: str
    tier: str
    key_page: str = ""
    env_key: str = ""
    description: str = ""
    editable_model: bool = False
    editable_url: bool = False


OR_KEYS = "https://openrouter.ai/settings/keys"
GROQ_KEYS = "https://console.groq.com/keys"
PRESETS = (
    Preset("horde-auto", "AI Horde · Automático sin cuenta", horde.AUTO_MODEL, horde.BASE_URL, "anonymous", description=horde.PRIVACY_NOTICE),
    Preset("horde-other", "AI Horde · Otro modelo del catálogo", "", horde.BASE_URL, "anonymous", description=horde.PRIVACY_NOTICE, editable_model=True),
    Preset("free-auto", "OpenRouter · Automático", OPENROUTER_FREE_MODEL, OPENROUTER_URL, "free", OR_KEYS, "OPENROUTER_API_KEY", "Selecciona modelos gratuitos disponibles. Su identidad puede variar entre peticiones."),
    Preset("gemma31", "OpenRouter · Gemma 4 31B", "google/gemma-4-31b-it:free", OPENROUTER_URL, "free", OR_KEYS, "OPENROUTER_API_KEY", "Modelo fijo, variante gratuita; sujeto a disponibilidad."),
    Preset("gemma26", "OpenRouter · Gemma 4 26B", "google/gemma-4-26b-a4b-it:free", OPENROUTER_URL, "free", OR_KEYS, "OPENROUTER_API_KEY", "Modelo fijo, variante gratuita; sujeto a disponibilidad."),
    Preset("free-other", "OpenRouter · Otro modelo :free", "", OPENROUTER_URL, "free", OR_KEYS, "OPENROUTER_API_KEY", "Introduce un ID que termine en :free. No se aceptan rutas de pago.", editable_model=True),
    Preset("groq20", "Groq · GPT-OSS 20B", "openai/gpt-oss-20b", GROQ_URL, "quota", GROQ_KEYS, "GROQ_API_KEY", "Usa una cuenta Groq Free sin facturación. Una cuenta de pago puede generar cargos."),
    Preset("groq120", "Groq · GPT-OSS 120B", "openai/gpt-oss-120b", GROQ_URL, "quota", GROQ_KEYS, "GROQ_API_KEY", "Usa una cuenta Groq Free sin facturación. Una cuenta de pago puede generar cargos."),
    Preset("groq-qwen", "Groq · Qwen 3.8 27B", "qwen/qwen3.8-27b", GROQ_URL, "quota", GROQ_KEYS, "GROQ_API_KEY", "Usa una cuenta Groq Free sin facturación. Una cuenta de pago puede generar cargos."),
    Preset("ollama-small", "Ollama · Qwen3 1.7B", "qwen3:1.7b", OLLAMA_URL, "local", description="Local, sin clave ni cobro por tokens. Requiere Ollama y ejecutar ollama pull qwen3:1.7b."),
    Preset("ollama-4b", "Ollama · Qwen3 4B", "qwen3:4b", OLLAMA_URL, "local", description="Local, sin clave ni cobro por tokens. Requiere Ollama y ejecutar ollama pull qwen3:4b."),
    Preset("pro-openrouter", "OpenRouter · Modelo Pro", "", OPENROUTER_URL, "pro", OR_KEYS, "OPENROUTER_API_KEY", "Introduce el ID exacto de un modelo de pago.", editable_model=True),
    Preset("pro-openai", "OpenAI · API", "", OPENAI_URL, "pro", "https://platform.openai.com/api-keys", "OPENAI_API_KEY", "Introduce el ID de Chat Completions. La API se factura aparte de ChatGPT.", editable_model=True),
    Preset("pro-anthropic", "Anthropic · Claude", "", ANTHROPIC_URL, "pro", "https://console.anthropic.com/settings/keys", "ANTHROPIC_API_KEY", "Introduce el ID exacto de Claude.", editable_model=True),
    Preset("pro-gemini", "Google · Gemini", "", GEMINI_URL, "pro", "https://aistudio.google.com/apikey", "GEMINI_API_KEY", "Introduce el ID exacto; la disponibilidad gratuita depende del modelo y cuenta. Se trata como coste desconocido.", editable_model=True),
    Preset("custom", "Conexión personalizada", "", "", "pro", description="API compatible con OpenAI, Anthropic o Gemini. El coste no se puede verificar.", editable_model=True, editable_url=True),
)
PRESET_BY_ID = {p.id: p for p in PRESETS}
TIER_LABELS = {"anonymous": "SIN CLAVE", "free": "GRATIS", "quota": "CUOTA FREE (confirmar)", "local": "LOCAL", "pro": "PRO / COSTE NO VERIFICADO"}


def normalize_url(url: str) -> str:
    """Reject credentials embedded in URLs and insecure remote transport."""
    value = url.strip().rstrip("/")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("URL API inválida.") from exc
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or any(c.isspace() for c in value)):
        raise ValueError("Usa una URL API http(s) sin credenciales, parámetros ni fragmentos.")
    if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("La API remota debe usar https://. HTTP solo se permite en localhost.")
    # Normalize host casing and preserve an explicitly configured port/path.
    host = parsed.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    default_port = 443 if parsed.scheme == "https" else 80
    netloc = host + (f":{port}" if port is not None and port != default_port else "")
    return f"{parsed.scheme}://{netloc}{parsed.path.rstrip('/')}"


def endpoint_id(url: str) -> str:
    normalized = normalize_url(url)
    for suffix in ("/chat/completions", "/messages"):
        if normalized.endswith(suffix):
            return normalized[:-len(suffix)]
    return normalized


def is_local_endpoint(url: str) -> bool:
    try:
        return urlsplit(normalize_url(url)).hostname in {"localhost", "127.0.0.1", "::1"}
    except ValueError:
        return False


def is_horde_endpoint(url: str) -> bool:
    try:
        return normalize_url(url) in {horde.BASE_URL, horde.BASE_URL + "/chat/completions"}
    except ValueError:
        return False


def keyless_endpoint(url: str) -> bool:
    return is_horde_endpoint(url) or is_local_endpoint(url)


def horde_model_preset(model: horde.Model) -> Preset:
    detail = (f"{horde.PRIVACY_NOTICE} Trabajadores: {model.workers}. "
              f"Contexto anunciado: {model.context} tokens. "
              f"Herramientas: {'sí' if model.supports_tools else 'solo chat'}.")
    return Preset("horde-model:" + model.id, "AI Horde · " + model.label,
                  model.id, horde.BASE_URL, "anonymous", description=detail)


def is_openrouter_free(model: str, url: str) -> bool:
    try:
        # Restrict to the actual Chat Completions endpoint, not arbitrary paths.
        endpoint = normalize_url(url)
    except ValueError:
        return False
    return endpoint in {OPENROUTER_URL, OPENROUTER_URL + "/chat/completions"} and (
        model == OPENROUTER_FREE_MODEL or (model.endswith(":free") and "/" in model and not any(c.isspace() for c in model)))


def tier_for(model: str, url: str) -> str:
    normalized = normalize_url(url)
    if is_horde_endpoint(normalized):
        if model != horde.AUTO_MODEL and not horde.eligible_id(model):
            raise ValueError("Elige un modelo AI Horde válido del catálogo.")
        return "anonymous"
    if is_openrouter_free(model, normalized):
        return "free"
    if normalized in {GROQ_URL, GROQ_URL + "/chat/completions"} and any(
        p.tier == "quota" and p.model == model for p in PRESETS
    ):
        return "quota"
    if (normalized in {OLLAMA_URL, OLLAMA_URL + "/chat/completions", "http://localhost:11434/v1", "http://localhost:11434/v1/chat/completions"}
            and any(p.model == model and p.tier == "local" for p in PRESETS)):
        return "local"
    return "pro"


def preset_for(model: str, url: str) -> Preset:
    try:
        identity = endpoint_id(url)
        for p in PRESETS:
            if p.url and p.model and p.model == model and endpoint_id(p.url) == identity:
                return p
        if is_horde_endpoint(url):
            return PRESET_BY_ID["horde-other"]
        if is_openrouter_free(model, url):
            return PRESET_BY_ID["free-other"]
        for p in PRESETS:
            if p.tier == "pro" and p.url and endpoint_id(p.url) == identity:
                return p
    except ValueError:
        pass
    return PRESET_BY_ID["custom"]


def environment_key(url: str, environ) -> str:
    try:
        normalized = normalize_url(url)
        # Never send provider-specific environment keys to custom routes,
        # alternate hosts, or nonstandard paths.
        for p in PRESETS:
            if p.env_key and normalized in {p.url, p.url + "/chat/completions", p.url + "/messages"}:
                value = environ.get(p.env_key, "")
                if value:
                    return value
                if p.env_key == "GEMINI_API_KEY":
                    return environ.get("GOOGLE_API_KEY", "")
    except ValueError:
        pass
    return ""


def validation_error(settings: dict[str, str], *, require_key: bool = True) -> str:
    model = settings.get("MEMECODE_MODEL", "")
    url = settings.get("MEMECODE_BASE_URL", "")
    if not model or any(c.isspace() for c in model):
        return "El modelo no puede estar vacío ni contener espacios."
    try:
        tier = tier_for(model, url)
    except ValueError as exc:
        return str(exc)
    paid = settings.get("MEMECODE_ALLOW_PAID") == "1"
    if tier == "pro" and not paid:
        return "Este modelo no es una ruta gratuita verificada. Selecciona un modelo GRATIS/LOCAL o autoriza Pro expresamente en /setup."
    if tier == "quota" and not paid and settings.get("MEMECODE_CONFIRM_QUOTA") != "1":
        return "Confirma en /setup que usas una cuenta Groq Free sin facturación."
    if require_key and not keyless_endpoint(url) and not settings.get("MEMECODE_API_KEY", "").strip():
        return "Falta la API key de este proveedor. Abre /setup o configura su variable de entorno."
    return ""


def safe_endpoint_label(url: str) -> str:
    try:
        return normalize_url(url)
    except ValueError:
        return "(URL inválida; abre /setup)"


def describe(settings: dict[str, str]) -> str:
    model = settings.get("MEMECODE_MODEL", "")
    url = settings.get("MEMECODE_BASE_URL", "")
    try:
        tier = tier_for(model, url)
    except ValueError:
        return "Conexión inválida"
    return f"{TIER_LABELS[tier]} · {'AI Horde automático' if model == horde.AUTO_MODEL else model}"
