"""Textual terminal interface for MemeCode."""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from textual import on, work
from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Footer, Header, Input, Label, Select, Static

try:
    from . import agent, providers, horde
except ImportError:
    import agent
    import providers
    import horde


class ApprovalScreen(ModalScreen[bool]):
    CSS = """
    ApprovalScreen { align: center middle; }
    #approval-box { width: 92%; max-width: 72; height: 82%; border: round $warning; padding: 1 2; background: $surface; }
    #approval-details { height: 1fr; }
    #approval-actions { height: 3; align-horizontal: right; }
    """

    def __init__(self, prompt: str) -> None:
        super().__init__()
        self.prompt = prompt

    def compose(self) -> ComposeResult:
        with Container(id="approval-box"):
            yield Label("MemeCode necesita tu autorización")
            with VerticalScroll(id="approval-details"):
                yield Static(self.prompt, markup=False)
            with Horizontal(id="approval-actions"):
                yield Button("Rechazar", id="deny")
                yield Button("Aprobar", id="approve", variant="success")

    @on(Button.Pressed)
    def choose(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "approve")


class ProviderScreen(ModalScreen[dict[str, str] | None]):
    """Choose a built-in free/local connection or deliberately unlock Pro."""
    CSS = """
    ProviderScreen { align: center middle; }
    #provider-box { width: 94%; max-width: 78; height: 92%; max-height: 32; border: round $accent; padding: 1 2; background: $surface; }
    #provider-fields { height: 1fr; }
    #provider-actions { height: 3; align-horizontal: right; }
    #provider-note { height: auto; color: $text-muted; margin: 1 0; }
    #key-note { height: auto; color: $text-muted; }
    #horde-note { height: auto; color: $text-muted; }
    #horde-refresh { margin: 1 0; }
    """

    def __init__(self) -> None:
        super().__init__()
        self.values = agent.setup_provider_config(interactive=False)
        self.initial = providers.preset_for(self.values["MEMECODE_MODEL"], self.values["MEMECODE_BASE_URL"])
        self.active_id = self.initial.id
        self.show_pro = self.initial.tier == "pro"

    @staticmethod
    def options(show_pro: bool):
        return [(f"[{providers.TIER_LABELS[p.tier]}] {p.label}", p.id)
                for p in providers.PRESETS if show_pro or p.tier != "pro"]

    def compose(self) -> ComposeResult:
        with Container(id="provider-box"):
            yield Label("Modelos y conexiones")
            with VerticalScroll(id="provider-fields"):
                yield Checkbox("Mostrar modelos Pro y conexiones personalizadas", value=self.show_pro, id="show-pro")
                yield Select(self.options(self.show_pro), value=self.active_id, allow_blank=False, id="preset")
                yield Static("", id="provider-note", markup=False)
                yield Button("Ver modelos anónimos en línea", id="horde-refresh")
                yield Select([], prompt="Elige un modelo comunitario", allow_blank=True, id="horde-live", disabled=True)
                yield Static("El modo automático consulta el catálogo al enviar una tarea.", id="horde-note", markup=False)
                yield Label("Modelo (ID API)")
                yield Input(id="model")
                yield Label("URL base")
                yield Input(id="base-url")
                yield Label("API key (oculta; no se muestra la guardada)", id="api-key-label")
                yield Input(password=True, id="api-key")
                yield Static("", id="key-note", markup=False)
                yield Checkbox("Eliminar clave guardada de esta conexión", id="forget-key")
                yield Checkbox("Confirmo las condiciones indicadas arriba", id="consent")
            with Horizontal(id="provider-actions"):
                yield Button("Cancelar", id="cancel")
                yield Button("Guardar", id="save", variant="primary")

    def on_mount(self) -> None:
        self.apply_preset(self.initial, restore=True)

    def apply_preset(self, preset: providers.Preset, *, restore: bool = False) -> None:
        self.active_id = preset.id
        model_input = self.query_one("#model", Input)
        url_input = self.query_one("#base-url", Input)
        model_input.value = self.values["MEMECODE_MODEL"] if restore and preset.editable_model else preset.model
        url_input.value = self.values["MEMECODE_BASE_URL"] if restore and preset.editable_url else preset.url
        model_input.disabled = not preset.editable_model
        url_input.disabled = not preset.editable_url
        self.query_one("#api-key", Input).value = ""
        self.query_one("#forget-key", Checkbox).value = False
        keyless = preset.tier in {"local", "anonymous"}
        self.query_one("#api-key", Input).display = not keyless
        self.query_one("#api-key", Input).disabled = keyless
        self.query_one("#api-key-label", Label).display = not keyless
        self.query_one("#forget-key", Checkbox).display = not keyless
        self.query_one("#forget-key", Checkbox).disabled = keyless
        consent = self.query_one("#consent", Checkbox)
        consent.display = preset.tier in {"pro", "quota"}
        consent.value = False
        note = preset.description
        if preset.tier == "pro":
            note += " Puede generar cargos. Confirma para habilitarlo."
        if preset.key_page:
            note += "\nClave: " + preset.key_page
        self.query_one("#provider-note", Static).update(note)
        self.update_key_note()

    def update_key_note(self) -> None:
        url = self.query_one("#base-url", Input).value
        if providers.is_horde_endpoint(url):
            note = "Sin cuenta, sin API key y sin datos de pago. No se enviarán credenciales."
        elif providers.is_local_endpoint(url):
            note = "Servidor local: no requiere API key."
        elif agent.saved_provider_key(url, self.values):
            note = "Hay una clave guardada para esta URL. Deja el campo vacío para conservarla."
        elif providers.environment_key(url, os.environ):
            note = "Se encontró una clave en el entorno para este proveedor."
        else:
            note = "Introduce tu clave o guarda la conexión para añadirla más tarde."
        self.query_one("#key-note", Static).update(note)

    @on(Checkbox.Changed, "#show-pro")
    def toggle_pro(self, event: Checkbox.Changed) -> None:
        if event.value == self.show_pro:
            return
        self.show_pro = event.value
        select = self.query_one("#preset", Select)
        previous = self.active_id
        if not self.show_pro and providers.PRESET_BY_ID[previous].tier == "pro":
            previous = "horde-auto"
        select.set_options(self.options(self.show_pro))
        select.value = previous
        # set_options resets the selection. Apply immediately, even if it is
        # the same value, so model and URL never remain from a hidden tier.
        self.apply_preset(providers.PRESET_BY_ID[previous], restore=previous == self.initial.id)

    @on(Select.Changed, "#preset")
    def select_preset(self, event: Select.Changed) -> None:
        if not isinstance(event.value, str) or event.value not in providers.PRESET_BY_ID:
            return
        if event.value == self.active_id:
            return
        self.apply_preset(providers.PRESET_BY_ID[event.value], restore=event.value == self.initial.id)

    @on(Button.Pressed, "#horde-refresh")
    def refresh_horde(self, event: Button.Pressed) -> None:
        event.stop()
        self.query_one("#horde-refresh", Button).disabled = True
        self.query_one("#horde-note", Static).update("Consultando modelos comunitarios…")
        self.load_horde_models()

    @work(thread=True, exclusive=True, group="horde-catalog")
    def load_horde_models(self) -> None:
        try:
            models = [m for m in horde.discover() if m.supports_tools and m.context >= 8192 and m.max_output >= 512]
            self.app.call_from_thread(self.show_horde_models, models, "")
        except horde.HordeError as exc:
            self.app.call_from_thread(self.show_horde_models, [], str(exc))

    def show_horde_models(self, models: list[horde.Model], error: str = "") -> None:
        # If the user already closed this modal, do not touch a detached screen.
        if not self.is_mounted or self.app.screen is not self:
            return
        self.query_one("#horde-refresh", Button).disabled = False
        select = self.query_one("#horde-live", Select)
        select.set_options([(f"{m.label} · {m.workers} nodos · {m.context // 1024}k contexto", m.id)
                            for m in models])
        select.disabled = not models
        note = error or (f"{len(models)} modelos con herramientas disponibles ahora." if models
                         else "No hay modelos de programación en línea ahora. Prueba más tarde.")
        self.query_one("#horde-note", Static).update(note)

    @on(Select.Changed, "#horde-live")
    def select_horde_model(self, event: Select.Changed) -> None:
        if not isinstance(event.value, str) or not horde.eligible_id(event.value):
            return
        self.apply_preset(providers.PRESET_BY_ID["horde-other"])
        self.query_one("#preset", Select).value = "horde-other"
        self.query_one("#model", Input).value = event.value

    @on(Input.Changed, "#base-url")
    def change_url(self, event: Input.Changed) -> None:
        self.update_key_note()

    @on(Button.Pressed)
    def choose(self, event: Button.Pressed) -> None:
        if event.button.id not in {"cancel", "save"}:
            return
        if event.button.id == "cancel":
            self.dismiss(None)
            return
        preset = providers.PRESET_BY_ID[self.active_id]
        model = self.query_one("#model", Input).value.strip()
        base_url = self.query_one("#base-url", Input).value.strip()
        key = self.query_one("#api-key", Input).value.strip()
        consent = self.query_one("#consent", Checkbox).value
        try:
            tier = providers.tier_for(model, base_url)
        except ValueError as exc:
            self.app.notify(str(exc), severity="error")
            return
        if preset.tier != "pro" and tier != preset.tier:
            self.app.notify("Este ID no pertenece a la modalidad elegida.", severity="error")
            return
        values = {
            "MEMECODE_MODEL": model, "MEMECODE_BASE_URL": base_url,
            "MEMECODE_API_KEY": "" if tier in {"local", "anonymous"} else key,
            "MEMECODE_ALLOW_PAID": "1" if tier == "pro" and self.show_pro and consent else "0",
            "MEMECODE_CONFIRM_QUOTA": "1" if tier == "quota" and consent else "0",
            "_forget_key": "1" if self.query_one("#forget-key", Checkbox).value else "0",
        }
        error = providers.validation_error(values, require_key=False)
        if error:
            self.app.notify(error, severity="error")
            return
        self.dismiss(values)


class MemeCodeApp(App[None]):
    TITLE = "MemeCode"
    SUB_TITLE = "Coding Agent"
    BINDINGS = [("ctrl+c", "quit", "Salir"), ("ctrl+l", "clear_chat", "Limpiar")]
    CSS = """
    Screen { background: $background; }
    #messages { height: 1fr; padding: 1 2; }
    .message { width: 100%; height: auto; margin-bottom: 1; padding: 1 2; border: round $primary-background; }
    .user-message { border-left: solid $success; }
    .agent-message { border-left: solid $accent; }
    .system-message { border-left: solid $warning; color: $text-muted; }
    #connection-status { height: auto; padding: 0 2; color: $text-muted; }
    #prompt { dock: bottom; margin: 0 1 1 1; }
    """

    def __init__(self, workspace: str = ".") -> None:
        super().__init__()
        self.workspace = workspace
        self.busy = False

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("", id="connection-status", markup=False)
        yield VerticalScroll(id="messages")
        yield Input(placeholder="Escribe una tarea…  (/models, /test, /help, /exit)", id="prompt")
        yield Footer()

    def on_mount(self) -> None:
        self.write_message("Sistema", f"Workspace: {Path(self.workspace).expanduser().resolve()}", "system-message")
        settings = self.refresh_connection_status()
        error = providers.validation_error(settings)
        if error:
            self.write_message("Sistema", "Modelo preconfigurado: " + providers.describe(settings) + "\n"
                               + error + " Usa /models para elegir una conexión.", "system-message")
        elif providers.is_horde_endpoint(settings["MEMECODE_BASE_URL"]):
            self.write_message("Sistema", "Listo: AI Horde anónimo. Escribe una tarea directamente o usa /test.\n"
                               + horde.PRIVACY_NOTICE, "system-message")
        else:
            self.write_message("Sistema", "Conexión configurada. Usa /test para comprobarla antes de trabajar.", "system-message")
        self.query_one("#prompt", Input).focus()

    def refresh_connection_status(self) -> dict[str, str]:
        settings = agent.provider_settings(interactive=False)
        error = providers.validation_error(settings)
        self.query_one("#connection-status", Static).update(
            providers.describe(settings) + (" · requiere configuración" if error else " · configurado"))
        return settings

    def write_message(self, author: str, message: str, css_class: str) -> None:
        panel = self.query_one("#messages", VerticalScroll)
        panel.mount(Static(f"{author}\n{message}", classes=f"message {css_class}", markup=False))
        panel.scroll_end(animate=False)

    @on(Input.Submitted, "#prompt")
    async def submit_prompt(self, event: Input.Submitted) -> None:
        task = event.value.strip()
        event.input.value = ""
        if not task:
            return
        if task.lower() in {"/exit", "/quit"}:
            self.exit()
            return
        if task.lower() == "/help":
            self.write_message("Sistema", "Escribe una tarea para el agente. /models, /connections o /setup abren el selector. /status muestra la conexión activa; /test la comprueba (envía una petición real); /clear limpia el chat y /exit sale.", "system-message")
            return
        if task.lower() == "/clear":
            await self.query_one("#messages", VerticalScroll).remove_children()
            return
        if task.lower() in {"/models", "/connections", "/setup", "/model"}:
            self.push_screen(ProviderScreen(), self.save_provider)
            return
        if task.lower() == "/status":
            settings = self.refresh_connection_status()
            self.write_message("Conexión", providers.describe(settings) + "\n" +
                               providers.safe_endpoint_label(settings["MEMECODE_BASE_URL"]) + "\n" +
                               (providers.validation_error(settings) or "Configurada; usa /test para probar acceso."), "system-message")
            return
        if task.lower() == "/test":
            if self.busy:
                self.notify("Espera a que termine la tarea actual.", severity="warning")
                return
            settings = agent.provider_settings(interactive=False)
            error = providers.validation_error(settings)
            if error:
                self.write_message("Sistema", error, "system-message")
                return
            self.write_message("Sistema", "Probando conexión, autenticación y respuesta del modelo…", "system-message")
            self.busy = True
            self.query_one("#prompt", Input).disabled = True
            self.test_provider(settings)
            return
        if self.busy:
            self.notify("Espera a que termine la tarea actual.", severity="warning")
            return
        settings = agent.provider_settings(interactive=False)
        error = providers.validation_error(settings)
        if error:
            self.write_message("Sistema", error, "system-message")
            return
        self.write_message("Tú", task, "user-message")
        self.busy = True
        self.query_one("#prompt", Input).disabled = True
        self.run_task(task, settings)

    def save_provider(self, values: dict[str, str] | None) -> None:
        if values is None:
            return
        try:
            saved = agent.save_provider_config(values, forget_key=values.get("_forget_key") == "1")
            active = self.refresh_connection_status()
            message = "Conexión guardada: " + providers.describe(saved)
            if (active["MEMECODE_MODEL"], active["MEMECODE_BASE_URL"]) != (saved["MEMECODE_MODEL"], saved["MEMECODE_BASE_URL"]):
                message += "\nLas variables de entorno mantienen activa otra conexión."
            error = providers.validation_error(active)
            message += "\n" + (error or "Usa /test para comprobar el acceso.")
            if providers.is_horde_endpoint(active["MEMECODE_BASE_URL"]):
                message += "\n" + horde.PRIVACY_NOTICE
            self.write_message("Sistema", message, "system-message")
        except (OSError, agent.AgentError) as exc:
            self.notify(f"No se pudo guardar: {exc}", severity="error")

    def _show_approval(self, prompt: str, event: threading.Event, decision: dict[str, bool]) -> None:
        def finished(value: bool) -> None:
            decision["approved"] = bool(value)
            event.set()
        self.push_screen(ApprovalScreen(prompt), finished)

    def request_approval(self, prompt: str) -> bool:
        event = threading.Event()
        decision: dict[str, bool] = {"approved": False}
        self.call_from_thread(self._show_approval, prompt, event, decision)
        event.wait()
        return decision["approved"]

    @work(thread=True, exclusive=True)
    def run_task(self, task: str, settings: dict[str, str]) -> None:
        try:
            root = agent.workspace_root(self.workspace)
            memecode_root = Path(agent.__file__).resolve().parents[1]
            core = agent.load_memingo_core(memecode_root)
            system_prompt = agent.build_system_prompt(core)
            answer = agent.run_agent(
                task, root,
                api_key=settings["MEMECODE_API_KEY"],
                model=settings["MEMECODE_MODEL"],
                base_url=settings["MEMECODE_BASE_URL"],
                system_prompt=system_prompt,
                approval_fn=self.request_approval,
                output_fn=self.report_output,
            )
            self.call_from_thread(self.write_message, "MemeCode", answer or "(Sin respuesta)", "agent-message")
        except Exception as exc:
            self.call_from_thread(self.write_message, "Error", str(exc), "system-message")
        finally:
            self.call_from_thread(self._task_finished)

    @work(thread=True, exclusive=True)
    def test_provider(self, settings: dict[str, str]) -> None:
        try:
            message = agent.provider_request(
                [{"role": "user", "content": "Responde exactamente: MemeCode conectado."}],
                api_key=settings["MEMECODE_API_KEY"],
                model=settings["MEMECODE_MODEL"],
                base_url=settings["MEMECODE_BASE_URL"],
                tools_enabled=False,
            )
            answer = agent._response_text(message.get("content"))
            if not answer:
                raise agent.AgentError("El proveedor respondió sin texto.")
            self.call_from_thread(
                self.write_message, "Prueba de conexión",
                f"Conexión correcta. Modelo utilizado: {message.get('_memecode_model', settings['MEMECODE_MODEL'])}\nRespuesta: {answer}",
                "system-message",
            )
        except Exception as exc:
            self.call_from_thread(self.write_message, "Prueba de conexión fallida", str(exc), "system-message")
        finally:
            self.call_from_thread(self._task_finished)

    def report_output(self, message: str) -> None:
        self.call_from_thread(self.write_message, "Salida de comando", message, "system-message")

    def _task_finished(self) -> None:
        self.busy = False
        self.query_one("#prompt", Input).disabled = False
        self.query_one("#prompt", Input).focus()

    async def action_clear_chat(self) -> None:
        await self.query_one("#messages", VerticalScroll).remove_children()


def run_tui(workspace: str = ".") -> int:
    MemeCodeApp(workspace).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(run_tui())
