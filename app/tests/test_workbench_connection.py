"""Exercise model diagnostics and session status without remote credentials."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch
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
        return ModelSession(file)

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
