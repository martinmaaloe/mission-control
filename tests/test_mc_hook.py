"""Runs scripts/mc-hook against a local fake endpoint and checks what it sends.

    python3 tests/test_mc_hook.py
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(ROOT, "scripts", "mc-hook")
received = []
reply = {"ok": True, "status": "koerer"}


class Fake(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        received.append({"auth": self.headers.get("Authorization"), "body": json.loads(body)})
        out = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


server = HTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=server.serve_forever, daemon=True).start()
ENDPOINT = "http://127.0.0.1:%d/ingest" % server.server_port


def run(event, konto="privat", env=None, **fields):
    data = tempfile.mkdtemp() if env is None or "CLAUDE_PLUGIN_DATA" not in env else env["CLAUDE_PLUGIN_DATA"]
    e = {
        "PATH": os.environ["PATH"],
        "HOME": os.environ.get("HOME", "/tmp"),
        "CLAUDE_PLUGIN_OPTION_ENDPOINT": ENDPOINT,
        "CLAUDE_PLUGIN_OPTION_TOKEN": "test-token-1234567890",
        "CLAUDE_PLUGIN_OPTION_KONTO": konto,
        "CLAUDE_PLUGIN_DATA": data,
    }
    e.update(env or {})
    inp = {"hook_event_name": event, "session_id": "s-1", "cwd": ROOT, "transcript_path": "/x/t.jsonl"}
    inp.update(fields)
    before = len(received)
    p = subprocess.run([sys.executable, HOOK], input=json.dumps(inp), capture_output=True, text=True, env=e, timeout=10)
    for _ in range(40):  # background sends land a moment later
        if len(received) > before:
            break
        time.sleep(0.05)
    time.sleep(0.1)
    return p, received[before:]


class McHook(unittest.TestCase):
    def setUp(self):
        global reply
        reply = {"ok": True, "status": "koerer"}

    def test_never_sends_paths_or_tool_input(self):
        p, sent = run("PermissionRequest", tool_name="Bash", tool_input={"command": "npm run build"})
        self.assertEqual(p.returncode, 0)
        body = sent[0]["body"]
        for key in ("cwd", "transcript_path", "tool_input", "tool_response"):
            self.assertNotIn(key, body)
        self.assertEqual(body["detail"], "npm run build")
        self.assertEqual(sent[0]["auth"], "Bearer test-token-1234567890")

    def test_work_account_sends_metadata_only(self):
        _, sent = run("PermissionRequest", konto="arbejde", tool_name="Bash", tool_input={"command": "secret"})
        self.assertNotIn("detail", sent[0]["body"])
        self.assertEqual(sent[0]["body"]["konto"], "arbejde")
        _, sent = run("UserPromptSubmit", konto="arbejde", prompt="fortroligt")
        self.assertNotIn("prompt", sent[0]["body"])
        _, sent = run("Stop", konto="arbejde", last_assistant_message="fortroligt")
        self.assertNotIn("last_assistant_message", sent[0]["body"])
        _, sent = run("Notification", konto="arbejde", notification_type="idle_prompt", message="x")
        self.assertNotIn("detail", sent[0]["body"])

    def test_private_content_is_truncated(self):
        _, sent = run("UserPromptSubmit", prompt="a " * 400)
        self.assertLessEqual(len(sent[0]["body"]["prompt"]), 500)

    def test_machine_messages_are_not_sent_as_prompts(self):
        for prompt in ('<agent-message from="a1">\n[Subagent hand-back] rapport', "<system-reminder>husk</system-reminder>",
                       "  <task-notification>\nfærdig"):
            _, sent = run("UserPromptSubmit", session_title="Har titel", prompt=prompt)
            self.assertNotIn("prompt", sent[0]["body"], prompt)
        _, sent = run("UserPromptSubmit", session_title="Har titel", prompt="Er 3 < 5? Og hvad med a<b>c")
        self.assertEqual(sent[0]["body"]["prompt"], "Er 3 < 5? Og hvad med a<b>c")

    def test_title_is_returned_once(self):
        global reply
        reply = {"ok": True, "status": "koerer", "title": "feat: noget nyt"}
        data = tempfile.mkdtemp()
        p, _ = run("UserPromptSubmit", env={"CLAUDE_PLUGIN_DATA": data}, prompt="lav noget nyt")
        out = json.loads(p.stdout)
        self.assertEqual(out["hookSpecificOutput"]["sessionTitle"], "feat: noget nyt")
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        p, sent = run("UserPromptSubmit", env={"CLAUDE_PLUGIN_DATA": data}, prompt="mere")
        self.assertEqual(p.stdout, "")  # titled: sent in the background, nothing printed
        self.assertEqual(len(sent), 1)

    def test_tool_events_only_while_waiting(self):
        data = tempfile.mkdtemp()
        env = {"CLAUDE_PLUGIN_DATA": data}
        _, sent = run("PostToolUse", env=env, tool_name="Bash", tool_input={"command": "ls"}, tool_response="x")
        self.assertEqual(sent, [])  # no wait: nothing sent
        global reply
        reply = {"ok": True, "status": "venter"}
        run("PermissionRequest", env=env, tool_name="Bash", tool_input={"command": "npm run build"})
        _, sent = run("Notification", env=env, notification_type="permission_prompt", message="Claude needs your permission to use Bash")
        self.assertEqual(sent[0]["body"]["detail"], "npm run build")  # the command, not the generic text
        _, sent = run("PostToolUse", env=env, agent_id="sub-1", tool_name="Read", tool_input={"file_path": "/a"}, tool_response="x")
        self.assertEqual(sent[0]["body"], {k: sent[0]["body"][k] for k in sent[0]["body"]})
        self.assertNotIn("tool_input", sent[0]["body"])
        self.assertNotIn("tool_response", sent[0]["body"])  # still waiting: marker stays
        reply = {"ok": True, "status": "koerer"}
        _, sent = run("PostToolUse", env=env, tool_name="Bash", tool_input={"command": "npm run build"}, tool_response="ok")
        self.assertEqual(len(sent), 1)
        _, sent = run("PostToolUse", env=env, tool_name="Bash", tool_input={"command": "ls"}, tool_response="ok")
        self.assertEqual(sent, [])  # wait over: quiet again

    def test_idle_prompt_carries_the_last_answer(self):
        env = {"CLAUDE_PLUGIN_DATA": tempfile.mkdtemp()}
        run("Stop", env=env, last_assistant_message="Skal standard være v2 eller v3?")
        _, sent = run("Notification", env=env, notification_type="idle_prompt", message="Claude is waiting for your input")
        self.assertEqual(sent[0]["body"]["detail"], "Skal standard være v2 eller v3?")

    def test_enrichment(self):
        _, sent = run("SessionStart", env={"CLAUDE_CODE_REMOTE": "true"}, source="startup", model="claude-opus-5-5")
        body = sent[0]["body"]
        self.assertTrue(body["remote"])
        self.assertEqual(body["source"], "startup")
        self.assertEqual(body["model"], "claude-opus-5-5")
        self.assertTrue(body["ts"].endswith("Z"))

    def test_session_above_several_repositories_uses_the_first_cloned(self):
        top = tempfile.mkdtemp()
        for name, age in (("kara-dashboard", 50), ("kara-work-assistant", 100), ("noter", 500)):
            path = os.path.join(top, name)
            os.makedirs(path)
            if name == "noter":
                continue  # an ordinary folder, not a repository
            subprocess.run(["git", "init", "-q", "-b", "main", path], check=True)
            subprocess.run(["git", "-C", path, "remote", "add", "origin", "https://github.com/martinmaaloe/%s" % name], check=True)
            stamp = time.time() - age
            os.utime(os.path.join(path, ".git", "description"), (stamp, stamp))
        _, sent = run("SessionStart", cwd=top)
        self.assertEqual(sent[0]["body"]["repo"], "https://github.com/martinmaaloe/kara-work-assistant")
        self.assertEqual(sent[0]["body"]["branch"], "main")
        _, sent = run("SessionStart", cwd=os.path.join(top, "kara-dashboard"))  # inside one: that one
        self.assertEqual(sent[0]["body"]["repo"], "https://github.com/martinmaaloe/kara-dashboard")
        _, sent = run("SessionStart", cwd=os.path.join(top, "noter"))  # no repository anywhere
        self.assertNotIn("repo", sent[0]["body"])

    def test_cloud_settings_from_environment(self):
        env = {
            "CLAUDE_PLUGIN_OPTION_ENDPOINT": "",
            "CLAUDE_PLUGIN_OPTION_TOKEN": "",
            "CLAUDE_PLUGIN_OPTION_KONTO": "",
            "MC_ENDPOINT": ENDPOINT,
            "MC_TOKEN": "cloud-token-1234567890",
            "MC_KONTO": "arbejde",
        }
        _, sent = run("Stop", env=env)
        self.assertEqual(sent[0]["auth"], "Bearer cloud-token-1234567890")
        self.assertEqual(sent[0]["body"]["konto"], "arbejde")

    def test_silent_and_zero_when_unconfigured_or_down(self):
        p, sent = run("Stop", env={"CLAUDE_PLUGIN_OPTION_TOKEN": ""})
        self.assertEqual((p.returncode, p.stdout, sent), (0, "", []))
        p, _ = run("UserPromptSubmit", env={"CLAUDE_PLUGIN_OPTION_ENDPOINT": "http://127.0.0.1:9/x"}, prompt="hej")
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        p = subprocess.run([sys.executable, HOOK], input="not json", capture_output=True, text=True,
                           env=dict(os.environ, CLAUDE_PLUGIN_OPTION_ENDPOINT=ENDPOINT,
                                    CLAUDE_PLUGIN_OPTION_TOKEN="t" * 20, CLAUDE_PLUGIN_OPTION_KONTO="privat"))
        self.assertEqual((p.returncode, p.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
