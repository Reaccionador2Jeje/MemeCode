"""Connection catalog, credential isolation and explicit cost consent."""
import io
import json
import urllib.error
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from runtime import agent, providers, horde
def ok_response(payload):
    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self, limit=-1):
            return json.dumps(payload).encode("utf-8")
    return Response()


def http_error(code, message):
    body = json.dumps({"error": {"message": message}}).encode()
    return urllib.error.HTTPError("https://provider.invalid", code, "Error", {}, io.BytesIO(body))


def connection(model, url, key="", paid="0", quota="0"):
    return {"MEMECODE_MODEL": model, "MEMECODE_BASE_URL": url,
            "MEMECODE_API_KEY": key, "MEMECODE_ALLOW_PAID": paid,
            "MEMECODE_CONFIRM_QUOTA": quota}


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = patch.dict(os.environ, {"XDG_CONFIG_HOME": self.tmp.name}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_default_is_free_and_does_not_request_network(self):
        with patch("runtime.agent.urllib.request.urlopen") as network:
            settings = agent.provider_settings()
        self.assertEqual(settings["MEMECODE_MODEL"], horde.AUTO_MODEL)
        self.assertEqual(settings["MEMECODE_ALLOW_PAID"], "0")
        self.assertFalse(providers.validation_error(settings))
        network.assert_not_called()

    def test_only_empty_legacy_template_migrates(self):
        agent._write_config(agent.config_file(), {**connection("gpt-4o-mini", providers.OPENAI_URL), "MEMECODE_CONFIG_VERSION": "1"})
        self.assertEqual(agent.provider_settings()["MEMECODE_MODEL"], providers.DEFAULT_MODEL)
        agent._write_config(agent.config_file(), {**connection("gpt-4o-mini", providers.OPENAI_URL, "legacy"), "MEMECODE_CONFIG_VERSION": "1"})
        settings = agent.provider_settings()
        self.assertEqual(settings["MEMECODE_API_KEY"], "legacy")
        self.assertIn("autoriza Pro", providers.validation_error(settings))

    def test_all_fixed_presets_match_their_catalog_tier(self):
        for p in providers.PRESETS:
            if p.model and p.url:
                self.assertEqual(providers.tier_for(p.model, p.url), p.tier, p.id)

    def test_free_routes_only_on_exact_openrouter_endpoint(self):
        free = "google/gemma-4-31b-it:free"
        self.assertTrue(providers.is_openrouter_free(free, providers.OPENROUTER_URL))
        self.assertFalse(providers.is_openrouter_free("google/gemma-4-31b-it", providers.OPENROUTER_URL))
        self.assertFalse(providers.is_openrouter_free(free, "https://openrouter.ai.evil.invalid/api/v1"))
        self.assertFalse(providers.is_openrouter_free(free, "https://openrouter.ai/api/v1/other"))
        self.assertFalse(providers.is_openrouter_free(free, providers.OPENAI_URL))

    def test_paid_and_unknown_cost_are_blocked_without_optin(self):
        values = connection("gpt-example", providers.OPENAI_URL, "key")
        with self.assertRaisesRegex(agent.AgentError, "autoriza Pro"):
            agent.save_provider_config(values)
        values["MEMECODE_ALLOW_PAID"] = "1"
        agent.save_provider_config(values)
        self.assertFalse(providers.validation_error(agent.provider_settings()))
        self.assertIn("autoriza Pro", providers.validation_error(agent.provider_settings(model="other-paid")))
        self.assertFalse(providers.validation_error(agent.provider_settings(model="other-paid", allow_paid=True)))

    def test_quota_requires_confirmation_even_with_key(self):
        values = connection("openai/gpt-oss-20b", providers.GROQ_URL, "key")
        with self.assertRaisesRegex(agent.AgentError, "Groq Free"):
            agent.save_provider_config(values)
        values["MEMECODE_CONFIRM_QUOTA"] = "1"
        agent.save_provider_config(values)
        self.assertFalse(providers.validation_error(agent.provider_settings()))

    def test_switch_connections_preserves_keys_without_cross_provider_leak(self):
        agent.save_provider_config(connection("openrouter/free", providers.OPENROUTER_URL, "router-key"))
        agent.save_provider_config(connection("openai/gpt-oss-20b", providers.GROQ_URL, "groq-key", quota="1"))
        self.assertEqual(agent.provider_settings()["MEMECODE_API_KEY"], "groq-key")
        agent.save_provider_config(connection("google/gemma-4-31b-it:free", providers.OPENROUTER_URL))
        self.assertEqual(agent.provider_settings()["MEMECODE_API_KEY"], "router-key")
        self.assertEqual(agent.provider_settings(base_url=providers.OPENAI_URL)["MEMECODE_API_KEY"], "")
        self.assertEqual(agent.provider_settings(base_url=providers.GROQ_URL)["MEMECODE_API_KEY"], "groq-key")
        agent.save_provider_config(connection("openrouter/free", providers.OPENROUTER_URL), forget_key=True)
        self.assertEqual(agent.provider_settings()["MEMECODE_API_KEY"], "")
        self.assertEqual(agent.saved_provider_key(providers.GROQ_URL), "groq-key")
        if os.name != "nt":
            self.assertEqual(agent.config_file().stat().st_mode & 0o777, 0o600)

    def test_provider_environment_keys_are_scoped(self):
        agent.save_provider_config(connection("openrouter/free", providers.OPENROUTER_URL))
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "router", "GROQ_API_KEY": "groq",
                                    "MEMECODE_API_KEY": "unscoped"}):
            self.assertEqual(agent.provider_settings()["MEMECODE_API_KEY"], "router")
            self.assertEqual(agent.provider_settings(base_url=providers.GROQ_URL)["MEMECODE_API_KEY"], "groq")
            self.assertEqual(agent.provider_settings(base_url="https://openrouter.ai.evil.invalid/api/v1")["MEMECODE_API_KEY"], "")
        with patch.dict(os.environ, {"MEMECODE_API_KEY": "generic", "MEMECODE_BASE_URL": providers.OPENROUTER_URL}):
            self.assertEqual(agent.provider_settings()["MEMECODE_API_KEY"], "generic")
            self.assertEqual(agent.provider_settings(base_url=providers.GROQ_URL)["MEMECODE_API_KEY"], "")

    def test_local_preset_has_no_key_even_with_remote_env_key(self):
        agent.save_provider_config(connection("qwen3:1.7b", providers.OLLAMA_URL))
        with patch.dict(os.environ, {"MEMECODE_API_KEY": "remote-key"}):
            settings = agent.provider_settings()
        self.assertFalse(providers.validation_error(settings))
        self.assertEqual(settings["MEMECODE_API_KEY"], "")

    def test_remote_http_and_embedded_credentials_rejected(self):
        for url in ("http://example.invalid/v1", "https://key@example.invalid/v1",
                    "https://example.invalid/v1?key=secret"):
            self.assertTrue(providers.validation_error(connection("x", url, "key", paid="1")))

    def test_free_request_preserves_price_ceiling_on_compatibility_retry(self):
        reply = ok_response({"choices": [{"message": {"role": "assistant", "content": "ok"}}]})
        with patch("runtime.agent.urllib.request.urlopen", side_effect=[
            http_error(400, "temperature unsupported"), reply
        ]) as request:
            agent.provider_request([{"role": "user", "content": "hello"}], api_key="router",
                model=providers.OPENROUTER_FREE_MODEL, base_url=providers.OPENROUTER_URL)
        self.assertEqual(request.call_count, 2)
        for call in request.call_args_list:
            body = json.loads(call.args[0].data)
            self.assertEqual(body["model"], providers.OPENROUTER_FREE_MODEL)
            self.assertEqual(body["provider"]["max_price"], {"prompt": 0, "completion": 0, "request": 0})

    def test_quota_error_does_not_switch_models(self):
        with patch("runtime.agent.urllib.request.urlopen", side_effect=http_error(429, "quota exhausted")) as network:
            with self.assertRaisesRegex(agent.AgentError, "429"):
                agent.provider_request([], api_key="key", model=providers.OPENROUTER_FREE_MODEL,
                                       base_url=providers.OPENROUTER_URL)
        self.assertEqual(network.call_count, 1)

    def test_cli_connection_test_rejects_paid_before_network(self):
        agent._write_config(agent.config_file(), connection("gpt-example", providers.OPENAI_URL, "key"))
        with patch("sys.argv", ["memecode", "--test-connection"]), patch("runtime.agent.urllib.request.urlopen") as network:
            self.assertEqual(agent.main(), 2)
        network.assert_not_called()

    def test_cli_connection_test_accepts_local_without_key(self):
        agent.save_provider_config(connection("qwen3:4b", providers.OLLAMA_URL))
        reply = ok_response({"choices": [{"message": {"role": "assistant", "content": "MemeCode conectado."}}]})
        with patch("sys.argv", ["memecode", "--test-connection"]), patch("runtime.agent.urllib.request.urlopen", return_value=reply) as network:
            self.assertEqual(agent.main(), 0)
        network.assert_called_once()

    def test_local_request_no_authorization_header(self):
        reply = ok_response({"choices": [{"message": {"role": "assistant", "content": "ok"}}]})
        with patch("runtime.agent.urllib.request.urlopen", return_value=reply) as request:
            agent.provider_request([], api_key="", model="qwen3:4b", base_url=providers.OLLAMA_URL)
        self.assertIsNone(request.call_args.args[0].get_header("Authorization"))
        self.assertEqual(request.call_args.args[0].full_url, providers.OLLAMA_URL + "/chat/completions")


try:
    from runtime.tui import MemeCodeApp, ProviderScreen
    from textual.widgets import Button, Checkbox, Input, Select
    HAS_TEXTUAL = True
except ImportError:
    HAS_TEXTUAL = False


@unittest.skipUnless(HAS_TEXTUAL, "Textual is not installed")
class ProviderTUITests(unittest.IsolatedAsyncioTestCase):
    async def test_selection_pro_gate_and_local_save(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}, clear=True):
            async with MemeCodeApp().run_test(size=(85, 34)) as pilot:
                app = pilot.app
                app.query_one("#prompt", Input).value = "/models"
                await pilot.press("enter")
                await pilot.pause()
                screen = app.screen
                self.assertIsInstance(screen, ProviderScreen)
                select = screen.query_one("#preset", Select)
                self.assertEqual(select.value, "horde-auto")
                screen.query_one("#show-pro", Checkbox).value = True
                await pilot.pause()
                select.value = "pro-openai"
                await pilot.pause()
                screen.query_one("#model", Input).value = "sample-paid"
                screen.query_one("#save", Button).press()
                await pilot.pause()
                self.assertIs(app.screen, screen)  # No explicit consent.
                screen.query_one("#show-pro", Checkbox).value = False
                await pilot.pause()
                self.assertEqual(select.value, "horde-auto")
                select.value = "ollama-small"
                await pilot.pause()
                screen.query_one("#save", Button).press()
                await pilot.pause()
                self.assertNotIsInstance(app.screen, ProviderScreen)
                self.assertEqual(agent.provider_settings()["MEMECODE_MODEL"], "qwen3:1.7b")
                self.assertFalse(providers.validation_error(agent.provider_settings()))
