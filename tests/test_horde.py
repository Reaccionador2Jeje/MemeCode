"""Anonymous community provider tests; no real service requests in CI."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from runtime import agent, horde, providers


def card(ident, *, workers=2, context=16384, output=1024, queued=0, tools=True):
    return {"id": ident, "top_provider": {"context_length": context, "max_completion_tokens": output},
            "x_horde": {"workers": workers, "queued": queued},
            "supported_parameters": ["tools", "temperature"] if tools else ["temperature"]}


def response(payload):
    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self, size=-1):
            return json.dumps(payload).encode()
    return Response()


CODER = "koboldcpp/Qwen3-Coder-Next"
GENERAL = "koboldcpp/Qwen3-8B"


class HordeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, {"XDG_CONFIG_HOME": self.tmp.name}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_keyless_default_and_route_is_exact(self):
        values = agent.provider_settings()
        self.assertEqual(values["MEMECODE_MODEL"], horde.AUTO_MODEL)
        self.assertEqual(values["MEMECODE_BASE_URL"], horde.BASE_URL)
        self.assertEqual(values["MEMECODE_API_KEY"], "")
        self.assertFalse(providers.validation_error(values))
        self.assertTrue(providers.is_horde_endpoint(horde.BASE_URL + "/chat/completions"))
        self.assertFalse(providers.is_horde_endpoint("https://oai.aihorde.net.evil.invalid/v1"))
        self.assertFalse(providers.is_horde_endpoint(horde.BASE_URL + "/other"))

    def test_migration_from_previous_empty_default_only(self):
        agent._write_config(agent.config_file(), {"MEMECODE_MODEL": "openrouter/free",
            "MEMECODE_BASE_URL": providers.OPENROUTER_URL, "MEMECODE_CONFIG_VERSION": "1"})
        self.assertEqual(agent.provider_settings()["MEMECODE_MODEL"], horde.AUTO_MODEL)
        # Deliberate future selection stays selected even with no key yet.
        agent.save_provider_config({"MEMECODE_MODEL": "openrouter/free",
                                    "MEMECODE_BASE_URL": providers.OPENROUTER_URL})
        self.assertEqual(agent.provider_settings()["MEMECODE_MODEL"], "openrouter/free")
        agent._write_config(agent.config_file(), {"MEMECODE_MODEL": "openrouter/free",
            "MEMECODE_BASE_URL": providers.OPENROUTER_URL, "MEMECODE_CONFIG_VERSION": "1",
            "MEMECODE_API_KEY": "existing-key"})
        self.assertEqual(agent.provider_settings()["MEMECODE_API_KEY"], "existing-key")
        self.assertEqual(agent.provider_settings()["MEMECODE_MODEL"], "openrouter/free")

    def test_previous_key_is_never_used_for_anonymous_mode(self):
        agent.save_provider_config({"MEMECODE_MODEL": "openrouter/free",
                                    "MEMECODE_BASE_URL": providers.OPENROUTER_URL,
                                    "MEMECODE_API_KEY": "router-secret"})
        result = agent.save_provider_config({"MEMECODE_MODEL": horde.AUTO_MODEL,
                                            "MEMECODE_BASE_URL": horde.BASE_URL,
                                            "MEMECODE_API_KEY": "should-not-be-stored"})
        self.assertEqual(result["MEMECODE_API_KEY"], "")
        self.assertEqual(agent.saved_provider_key(horde.BASE_URL), "")
        self.assertEqual(agent.saved_provider_key(providers.OPENROUTER_URL), "router-secret")
        with patch.dict(os.environ, {"MEMECODE_API_KEY": "env-secret", "MEMECODE_BASE_URL": horde.BASE_URL}):
            self.assertEqual(agent.provider_settings()["MEMECODE_API_KEY"], "")

    def test_catalog_filters_offline_and_non_coding_variants(self):
        models = horde.parse_catalog({"data": [card(GENERAL), card(CODER, queued=20),
            card("koboldcpp/Qwen3-Coder-Uncensored"), card("koboldcpp/Qwen3-0.6B", workers=0),
            card("koboldcpp/Llama-3.2-3B-Instruct", context=1024), card("bad:id"), None]})
        self.assertEqual([m.id for m in models], [CODER, GENERAL])

    def test_discover_public_catalog_no_auth(self):
        with patch("runtime.horde.urllib.request.urlopen", return_value=response({"data": [card(CODER)]})) as net:
            self.assertEqual(horde.discover()[0].id, CODER)
        req = net.call_args.args[0]
        self.assertEqual(req.full_url, horde.BASE_URL + "/models")
        self.assertIsNone(req.get_header("Authorization"))

    def test_auto_prefers_coder_but_avoids_extreme_queue(self):
        with patch("runtime.horde.discover", return_value=horde.parse_catalog({"data": [
            card(CODER, workers=1, queued=8000), card(GENERAL, queued=0)]})):
            self.assertEqual(horde.choose_model().id, GENERAL)
        with patch("runtime.horde.discover", return_value=[]):
            with self.assertRaisesRegex(horde.HordeError, "No hay modelos"):
                horde.choose_model()

    def test_chat_is_anonymous_even_if_caller_supplies_key(self):
        payload = {"model": CODER, "choices": [{"message": {"role": "assistant", "content": "hola"}, "finish_reason": "stop"}]}
        with patch("runtime.horde.urllib.request.urlopen", return_value=response(payload)) as net:
            reply = agent.provider_request([{"role": "user", "content": "hola"}],
                api_key="do-not-transmit", model=CODER, base_url=horde.BASE_URL)
        req = net.call_args.args[0]
        body = json.loads(req.data)
        self.assertIsNone(req.get_header("Authorization"))
        self.assertNotIn("do-not-transmit", req.data.decode())
        self.assertEqual(body["model"], CODER)
        self.assertIn("tools", body)
        self.assertEqual(body["horde"]["context_fit"], "grow")
        self.assertEqual(reply["_memecode_model"], CODER)

    def test_cli_does_not_require_key_and_reports_real_model(self):
        catalog = response({"data": [card(CODER)]})
        reply = response({"model": CODER, "choices": [{"message": {"content": "connected"}, "finish_reason": "stop"}]})
        with patch("sys.argv", ["memecode", "--test-connection"]), patch("runtime.horde.urllib.request.urlopen", side_effect=[catalog, reply]) as net:
            self.assertEqual(agent.main(), 0)
        self.assertEqual(net.call_count, 2)
        self.assertIsNone(net.call_args.args[0].get_header("Authorization"))

    def test_agent_pins_auto_model_across_tool_loop(self):
        catalog = response({"data": [card(CODER)]})
        call = {"id": "call1", "type": "function", "function": {"name": "list_files", "arguments": "{}"}}
        first = response({"model": CODER, "choices": [{"message": {"role": "assistant", "content": None,
                       "tool_calls": [call]}, "finish_reason": "tool_calls"}]})
        second = response({"model": CODER, "choices": [{"message": {"role": "assistant", "content": "done"}, "finish_reason": "stop"}]})
        with patch("runtime.horde.urllib.request.urlopen", side_effect=[catalog, first, second]) as net:
            with patch("runtime.agent.dispatch_tool", return_value="result") as tool:
                result = agent.run_agent("inspect", Path(self.tmp.name), api_key="", model=horde.AUTO_MODEL,
                                         base_url=horde.BASE_URL)
        self.assertEqual(result, "done")
        tool.assert_called_once()
        self.assertEqual(net.call_count, 3)
        for call in net.call_args_list[1:]:
            self.assertEqual(json.loads(call.args[0].data)["model"], CODER)
        self.assertEqual(json.loads(net.call_args.args[0].data)["messages"][-1]["role"], "tool")

    def test_short_output_never_executes_unfinished_tool_calls(self):
        payload = {"choices": [{"message": {"tool_calls": [{"function": {"name": "run_command"}}]},
                                "finish_reason": "length"}]}
        with patch("runtime.horde.urllib.request.urlopen", return_value=response(payload)), patch("runtime.agent.dispatch_tool") as tool:
            with self.assertRaisesRegex(agent.AgentError, "límite de salida"):
                agent.run_agent("task", Path(self.tmp.name), api_key="", model=CODER, base_url=horde.BASE_URL)
        tool.assert_not_called()


try:
    from runtime.tui import MemeCodeApp, ProviderScreen
    from textual.widgets import Button, Input, Select
    HAS_TEXTUAL = True
except ImportError:
    HAS_TEXTUAL = False


@unittest.skipUnless(HAS_TEXTUAL, "Textual not installed")
class HordeTUITests(unittest.IsolatedAsyncioTestCase):
    async def test_pick_discovered_model_and_save_without_key(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}, clear=True):
            async with MemeCodeApp().run_test(size=(85, 36)) as pilot:
                app = pilot.app
                app.query_one("#prompt", Input).value = "/models"
                await pilot.press("enter")
                await pilot.pause()
                screen = app.screen
                self.assertIsInstance(screen, ProviderScreen)
                self.assertEqual(screen.query_one("#preset", Select).value, "horde-auto")
                self.assertFalse(screen.query_one("#api-key", Input).display)
                screen.show_horde_models([horde.Model(CODER, 2, 16384, 1024, 0, True)])
                screen.query_one("#horde-live", Select).value = CODER
                await pilot.pause()
                self.assertEqual(screen.query_one("#model", Input).value, CODER)
                self.assertFalse(screen.query_one("#api-key", Input).display)
                screen.query_one("#save", Button).press()
                await pilot.pause()
                self.assertNotIsInstance(app.screen, ProviderScreen)
                self.assertEqual(agent.provider_settings()["MEMECODE_MODEL"], CODER)
                self.assertFalse(providers.validation_error(agent.provider_settings()))
