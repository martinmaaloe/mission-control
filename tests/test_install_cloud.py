"""Checks scripts/install-cloud.

    python3 tests/test_install_cloud.py
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL = os.path.join(ROOT, "scripts", "install-cloud")
ENDPOINT = "https://example.functions.supabase.co/mission-control-ingest"


def run(settings, *extra):
    args = [sys.executable, INSTALL, "--settings", settings] + list(extra)
    return subprocess.run(args, capture_output=True, text=True, timeout=10)


class InstallCloud(unittest.TestCase):
    def setUp(self):
        self.settings = os.path.join(tempfile.mkdtemp(), ".claude", "settings.json")

    def test_installs_every_plugin_event(self):
        p = run(self.settings, "--konto", "privat", "--endpoint", ENDPOINT)
        self.assertEqual(p.returncode, 0)
        hooks = json.load(open(self.settings))["hooks"]
        plugin = json.load(open(os.path.join(ROOT, "hooks", "hooks.json")))["hooks"]
        self.assertEqual(sorted(hooks), sorted(plugin))  # same events as the plugin
        command = hooks["Stop"][0]["hooks"][0]["command"]
        self.assertIn("MC_KONTO=privat", command)
        self.assertIn("MC_ENDPOINT=" + ENDPOINT, command)
        self.assertIn(os.path.join(ROOT, "scripts", "mc-hook"), command)

    def test_keeps_other_settings_and_does_not_duplicate(self):
        os.makedirs(os.path.dirname(self.settings))
        other = {"type": "command", "command": "echo hi"}
        json.dump({"model": "x", "hooks": {"Stop": [{"hooks": [other]}]}}, open(self.settings, "w"))
        run(self.settings, "--konto", "privat", "--endpoint", ENDPOINT)
        run(self.settings, "--konto", "arbejde", "--endpoint", ENDPOINT)
        s = json.load(open(self.settings))
        self.assertEqual(s["model"], "x")
        stop = s["hooks"]["Stop"]
        self.assertEqual(len(stop), 2)  # the other hook plus one of ours
        self.assertEqual(stop[0]["hooks"][0], other)
        self.assertIn("MC_KONTO=arbejde", stop[1]["hooks"][0]["command"])

    def test_never_fails_the_setup_script(self):
        for extra in ([], ["--konto", "forkert", "--endpoint", ENDPOINT], ["--konto", "privat", "--endpoint", "http://x"],
                      ["--konto", "privat", "--endpoint", ENDPOINT, "--hook", "/findes/ikke"]):
            p = run(self.settings, *extra)
            self.assertEqual(p.returncode, 0, extra)
            self.assertFalse(os.path.exists(self.settings), extra)

    def test_installed_command_sends_an_event(self):
        # The command as written to settings.json must work when a shell runs it.
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        got = []

        class Fake(BaseHTTPRequestHandler):
            def do_POST(self):
                got.append((self.headers.get("Authorization"), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *a):
                pass

        server = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        run(self.settings, "--konto", "arbejde", "--endpoint", ENDPOINT)
        command = json.load(open(self.settings))["hooks"]["Stop"][0]["hooks"][0]["command"]
        command = command.replace(ENDPOINT, "http://127.0.0.1:%d/i" % server.server_port)
        inp = json.dumps({"hook_event_name": "Stop", "session_id": "s-9", "cwd": ROOT, "last_assistant_message": "hemmeligt"})
        env = {"PATH": os.environ["PATH"], "HOME": tempfile.mkdtemp()}
        p = subprocess.run(command, shell=True, input=inp, capture_output=True, text=True, env=env, timeout=10)
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0][0].startswith("Bearer "))
        self.assertEqual(got[0][1]["konto"], "arbejde")
        self.assertNotIn("last_assistant_message", got[0][1])  # work account: metadata only


if __name__ == "__main__":
    unittest.main()
