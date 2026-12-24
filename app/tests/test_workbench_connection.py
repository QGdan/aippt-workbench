"""Exercise model diagnostics and session status without remote credentials."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from urllib import error

from pptflow.providers.text import ProviderConfig, ProviderFailure, generate, http_failure, probe
from pptflow.runtime import write_json, read_json
from pptflow.workbench import ModelSession, Conflict, start_project
from pptflow.workbench_ai import normalize_plan_slots, draft_plan


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def session(self):
        file = self.base / "provider.json"
        write_json(file, dict(model="fixture", endpoint="https://example.test/v1/chat/completions",
                              protocol="chat-completions", apiKeyEnv=""))
        session = ModelSession(file)
        session.connect(json.dumps({"key": "fixture-session"}))
        return session

    def registered_model(self, env_name="PPTFLOW_TEST_MAIN", model="fixture"):
        return ModelSession(dict(model=model, endpoint="https://fixture.invalid/v1/chat/completions",
                                 protocol="chat-completions", apiKeyEnv=env_name))

    def broker(self, model):
        from pptflow.agent.codex_driver import Broker
        broker = Broker.__new__(Broker)
        broker.ctx = SimpleNamespace(bench=SimpleNamespace(model=model), folder=self.base,
                                     metadata={"model": model.connection[0].model_dump(mode="json")})
        broker.tools = SimpleNamespace(catalog=lambda: [])
        broker.requests = 0
        return broker

    def test_registered_environment_reaches_real_broker_without_leaking_to_receipts(self):
        fake = "env-only-unit-test"
        model = self.registered_model()
        broker = self.broker(model)
        with patch("pptflow.workbench.os.environ", {"PPTFLOW_TEST_MAIN": fake}), \
             patch("pptflow.agent.codex_driver.http.build_opener") as opener:
            self.assertTrue(model.status()["ready"])
            response = opener.return_value.open.return_value.__enter__.return_value
            response.status, response.headers = 200, {"Content-Type": "application/json"}
            response.read1.side_effect = [b'{"usage":{"input_tokens":1}}', b""]
            broker.proxy(MagicMock(), {"messages": []})
            opener.return_value.open.assert_called_once()
            call = opener.return_value.open.call_args.args[0]
            self.assertEqual(call.full_url, model.status()["endpoint"])
            self.assertEqual(json.loads(call.data)["model"], "fixture")
            self.assertEqual(call.get_header("Authorization"), "Bearer " + fake)
            config, key = model.credentials()
            self.assertIsInstance(key, str)
            self.assertEqual(config, model.connection[0].model_dump(mode="json"))
            model.succeeded(config, key)
            self.assertEqual(model.status()["check"]["status"], "passed")
            self.assertNotIn(fake, json.dumps(model.status()))
            for receipt in (self.base / "provider").rglob("*"):
                if receipt.is_file():
                    self.assertNotIn(fake.encode(), receipt.read_bytes())

    def test_registered_environment_is_used_for_probe_and_failures_but_not_after_rotation(self):
        fake, new = "first-unit-key", "second-unit-key"
        env = {"PPTFLOW_TEST_MAIN": fake}
        model = self.registered_model()
        def rotate(*args):
            env["PPTFLOW_TEST_MAIN"] = new
            return 8
        with patch("pptflow.workbench.os.environ", env):
            with patch("pptflow.workbench.probe", return_value=7) as check:
                self.assertEqual(model.test()["check"]["latencyMs"], 7)
                self.assertEqual(check.call_args.args[1], fake)
            config, key = model.credentials()
            model.failed(config, key, ProviderFailure("credentials", "测试回显 " + fake, "检查设置 " + fake, 401))
            self.assertNotIn(fake, json.dumps(model.status()))
            self.assertEqual(model.status()["check"]["status"], "failed")
            with patch("pptflow.workbench.probe", side_effect=rotate):
                with self.assertRaises(Conflict):
                    model.test()
            self.assertNotEqual(model.status()["check"]["status"], "testing")
            model.succeeded(config, key)
            self.assertNotEqual(model.status()["check"]["status"], "passed")
            self.assertNotIn(fake, json.dumps(model.status()))
            self.assertNotIn(new, json.dumps(model.status()))

    def test_explicit_session_wins_over_registered_environment_and_keeps_public_config(self):
        model = self.registered_model()
        saved = []
        model.on_change = saved.append
        with patch("pptflow.workbench.os.environ", {"PPTFLOW_TEST_MAIN": "other-unit-key"}):
            old = model.credentials()
            model.connect(json.dumps({"key": "session-only-unit-test"}))
            config, key = model.credentials()
            self.assertEqual(key, "session-only-unit-test")
            self.assertEqual(config, old[0])
            self.assertEqual(saved, [config])
            self.assertNotIn(key, json.dumps(saved) + json.dumps(model.status()))
            model.succeeded(*old)
            self.assertEqual(model.status()["check"]["status"], "untested")
            with patch("pptflow.workbench.probe", return_value=1) as check:
                model.test()
                self.assertEqual(check.call_args.args[1], key)

    def test_missing_blank_unregistered_or_placeholder_connections_cannot_send(self):
        for name, env, model_name in [
            ("PPTFLOW_TEST_MAIN", {}, "fixture"),
            ("PPTFLOW_TEST_MAIN", {"PPTFLOW_TEST_MAIN": ""}, "fixture"),
            ("PPTFLOW_TEST_MAIN", {"PPTFLOW_TEST_MAIN": "  "}, "fixture"),
            ("PPTFLOW_TEST_MAIN", {"PPTFLOW_TEST_MAIN": "not a valid header"}, "fixture"),
            ("", {"PPTFLOW_TEST_MAIN": "not-registered"}, "fixture"),
            ("PPTFLOW_TEST_MAIN", {"PPTFLOW_TEST_MAIN": "not-the-model"}, "REPLACE_WITH_AVAILABLE_MODEL"),
        ]:
            with self.subTest(name=name, model=model_name), patch("pptflow.workbench.os.environ", env), \
                 patch("pptflow.workbench.probe") as check, \
                 patch("pptflow.agent.codex_driver.http.build_opener") as opener:
                model = self.registered_model(name, model_name)
                model.connect('{"key":"   "}')
                self.assertFalse(model.status()["ready"])
                for action in (model.credentials, model.test,
                               lambda: self.broker(model).proxy(MagicMock(), {"messages": []})):
                    with self.assertRaisesRegex(ValueError, "模型和密钥") as error:
                        action()
                    self.assertNotIn("not-the-model", str(error.exception))
                check.assert_not_called()
                opener.assert_not_called()
                self.assertFalse((self.base / "provider").exists())

    def test_changing_endpoint_drops_previous_environment_binding_after_restart(self):
        saved = []
        model = self.registered_model()
        model.on_change = saved.append
        with patch("pptflow.workbench.os.environ", {"PPTFLOW_TEST_MAIN": "fixture-for-a"}), \
             patch("pptflow.agent.codex_driver.http.build_opener") as opener:
            original, old = model.credentials()
            target = "https://other-fixture.invalid/v1/chat/completions"
            with self.assertRaisesRegex(ValueError, "填写该服务的密钥"):
                model.connect(json.dumps({"endpoint": target}))
            self.assertEqual(model.credentials(), (original, old))
            model.connect(json.dumps({"endpoint": target, "key": "fixture-for-b", "apiKeyEnv": "PPTFLOW_TEST_MAIN"}))
            new, key = model.credentials()
            self.assertEqual((new["endpoint"], key), (target, "fixture-for-b"))
            self.assertEqual(saved[-1]["apiKeyEnv"], "")
            self.assertEqual(saved[-1], new)
            self.assertNotIn(key, json.dumps(saved))
            restarted = ModelSession(saved[-1])
            self.assertFalse(restarted.status()["ready"])
            with self.assertRaisesRegex(ValueError, "模型和密钥"):
                self.broker(restarted).proxy(MagicMock(), {"messages": []})
            opener.assert_not_called()
            self.assertFalse((self.base / "provider").exists())

    def test_same_normalized_endpoint_keeps_its_registered_environment_after_restart(self):
        model = self.registered_model()
        saved = []
        model.on_change = saved.append
        with patch("pptflow.workbench.os.environ", {"PPTFLOW_TEST_MAIN": "same-trusted-env"}):
            model.connect(json.dumps({"endpoint": "https://fixture.invalid/v1/", "model": "updated-model",
                                      "key": "fixture-one-session"}))
            config, key = model.credentials()
            self.assertEqual(key, "fixture-one-session")
            self.assertEqual(config["apiKeyEnv"], "PPTFLOW_TEST_MAIN")
            self.assertEqual(config["endpoint"], "https://fixture.invalid/v1/chat/completions")
            self.assertEqual(ModelSession(saved[-1]).credentials(), (config, "same-trusted-env"))

    def test_configuration_is_not_a_verified_connection_and_base_url_normalizes(self):
        model = self.session()
        self.assertEqual(model.status()["check"]["status"], "untested")
        fields = dict(model="fixture", endpoint="https://example.test/v1/", protocol="responses", key="fixture-secret")
        status = model.connect(json.dumps(fields))
        self.assertEqual(status["endpoint"], "https://example.test/v1/responses")
        self.assertEqual(status["check"]["status"], "untested")
        self.assertNotIn("fixture-secret", json.dumps(status))
        with patch("pptflow.workbench.probe", return_value=25):
            self.assertEqual(model.test()["check"]["latencyMs"], 25)
        fields["model"] = "fixture-updated"
        self.assertEqual(model.connect(json.dumps(fields))["check"]["status"], "untested")

    def test_failed_test_keeps_credentials_and_can_recover(self):
        model = self.session()
        with patch("pptflow.workbench.probe", side_effect=ProviderFailure("credentials", "密钥无效", "重新填写密钥", 401)):
            result = model.test()
        self.assertTrue(result["ready"])
        self.assertEqual(result["check"]["httpStatus"], 401)
        with patch("pptflow.workbench.probe", return_value=30):
            self.assertEqual(model.test()["check"]["status"], "passed")

    def test_older_request_cannot_mark_changed_credentials_as_failed(self):
        model = self.session()
        config, key = model.credentials()
        model.connect(json.dumps(dict(key="new-key")))
        model.failed(config, key, ProviderFailure("credentials", "old", "old"))
        self.assertEqual(model.status()["check"]["status"], "untested")

    def test_configuration_changed_during_test_rejects_old_result(self):
        model = self.session()
        def change(*args):
            model.connect(json.dumps(dict(key="new-key")))
            return 4
        with patch("pptflow.workbench.probe", side_effect=change):
            with self.assertRaises(Conflict):
                model.test()
        self.assertEqual(model.status()["check"]["status"], "untested")

    def test_gateway_and_authentication_are_different(self):
        gateway = error.HTTPError("https://example.test", 403, "Forbidden",
                                  {"server":"cloudflare", "content-type":"text/plain"}, None)
        auth = error.HTTPError("https://example.test", 401, "Unauthorized", {}, None)
        self.assertEqual(http_failure(gateway).code, "gateway")
        self.assertEqual(http_failure(auth).code, "credentials")

    def test_compiler_owned_fields_are_only_removed_when_exact_duplicates(self):
        value = dict(slides=[dict(slideId="cover", headline="标题", label="标签", footer="来源", slots=dict(
            headline=dict(type="text", text="标题"), label=dict(type="text", text="标签"),
            footer=dict(type="text", text="来源"), page=dict(type="text", text="01 / 01"),
            subtitle=dict(type="text", text="副标题")))])
        result = normalize_plan_slots(value)
        self.assertEqual(list(result["slides"][0]["slots"]), ["subtitle"])
        self.assertIn("headline", value["slides"][0]["slots"])
        value["slides"][0]["slots"]["headline"]["text"] = "另一个标题"
        with self.assertRaisesRegex(ValueError, "不一致"):
            normalize_plan_slots(value)

    def test_real_response_duplicate_pattern_passes_the_actual_planner(self):
        root = self.base / "project"
        start_project(root)
        spec = read_json(root / "project.json")
        raw = dict(catalogRef="aippt-editorial@1", narrative="测试流程", ledger=dict(claims=[]),
                   slides=[dict(slideId="cover", layoutId="text-cover", headline="从资料到演示",
                                label="流程演示", footer="概念草案", objective="介绍流程",
                                speakerNotes="说明资料如何进入演示文稿。", durationSeconds=20, slots=dict(
                                    headline=dict(type="text", text="从资料到演示"),
                                    label=dict(type="text", text="流程演示"),
                                    footer=dict(type="text", text="概念草案"),
                                    page=dict(type="text", text="01 / 01"),
                                    subtitle=dict(type="text", text="资料导入、生成与逐页修改")))])
        brief = {**spec["brief"], "audience":"项目开发者"}
        with patch("pptflow.workbench_ai.generate", return_value=raw):
            outcome = draft_plan(root, spec, brief, "", root / "layouts.json", {}, None)
        self.assertEqual(outcome["status"], "planned")
        project = read_json(root / "project.json")
        self.assertEqual(project["deck"]["slides"][0]["headline"], "从资料到演示")

    def test_refused_proxy_is_explained_without_leaking_proxy_credentials(self):
        config = dict(model="fixture", endpoint="https://example.test/v1/responses",
                      apiKeyEnv="", maxAttempts=1)
        failure = error.URLError(ConnectionRefusedError(10061, "refused"))
        with patch("pptflow.providers.text.send_model", side_effect=failure), \
             patch("pptflow.providers.text.request.getproxies", return_value={"https":"http://user:password@127.0.0.1:9"}), \
             patch("pptflow.providers.text.request.proxy_bypass", return_value=False):
            with self.assertRaises(ProviderFailure) as raised:
                generate(config, "test", {}, {}, self.base / "run")
        self.assertEqual(raised.exception.code, "proxy")
        log = json.dumps(read_json(self.base / "run/attempt-01/attempt.json"))
        self.assertNotIn("password", log)
        self.assertNotIn("10061", str(raised.exception))

    def test_actual_http_probe_uses_both_protocols_without_project_data(self):
        received = []
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                received.append(data)
                body = (dict(status="completed", output=[dict(type="message",
                        content=[dict(type="output_text", text='{"ok":true}')])]) if "input" in data else
                        dict(choices=[dict(finish_reason="stop", message=dict(content='{"ok":true}'))]))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())
            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            for protocol in ("responses", "chat-completions"):
                config = ProviderConfig(model="fixture", protocol=protocol, apiKeyEnv="",
                                        endpoint=f"http://127.0.0.1:{server.server_port}/v1/model")
                self.assertGreaterEqual(probe(config, None), 0)
            self.assertEqual(len(received), 2)
            self.assertNotIn("documents", json.dumps(received))
            self.assertFalse(received[0]["store"])
        finally:
            server.shutdown()
            server.server_close()
            worker.join()


if __name__ == "__main__":
    unittest.main()
