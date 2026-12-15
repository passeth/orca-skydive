"""Run: /usr/bin/python3 -B tests/test_guard.py   (offline; the fake orca and state folder of test_voice.py)"""
import json
import subprocess
import time
import unittest

import test_voice
from test_voice import VoiceTest

LOOK = "mcp__hands__hands_look"


class GuardTest(VoiceTest):
    def hook(self, event="PreToolUse", tool="Bash", bot="test-bot", chat="c1", raw=None):
        call = {"session_id": chat, "hook_event_name": event, "cwd": "/x", "permission_mode": "bypassPermissions"}
        if event == "PreToolUse":
            call.update(tool_name=tool, tool_input={"command": "orca computer list-apps"})
        return subprocess.run(["/usr/bin/python3", "-I", "-B", self.script, "guard", bot], env=self.env, text=True, capture_output=True,
                              input=json.dumps(call) if raw is None else raw)

    def denied(self, **more):
        r = self.hook(**more)
        self.assertEqual(r.returncode, 0, r.stderr)
        return bool(r.stdout) and json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"

    def finish(self):
        self.tell("end")
        self.until("status", on=False)

    def test_bot_is_as_usual_without_a_session(self):
        self.assertFalse(self.denied())
        self.assertFalse(self.denied(tool="Write"))

    def test_apps_only_session_leaves_only_hands(self):
        self.start(coding=False)
        for tool in ("Bash", "Write", "Edit", "Read", "Agent", "Skill", "WebFetch", "Monitor", "mcp__typesafe__x", "mcp__hands__other", "mcp__hands2__hands_look", "Unheard"):
            self.assertTrue(self.denied(tool=tool), tool)
        for tool in (LOOK, "mcp__hands__hands_act", "ToolSearch"):
            self.assertFalse(self.denied(tool=tool), tool)
        self.assertFalse(self.tool("hands_look", app="ai.freefall.fixture")[0])

    def test_hands_stay_off_until_the_guard_has_run(self):
        self.start(coding=False)
        self.refused("guard is not running")
        self.denied(bot="another", tool=LOOK)
        self.refused("guard is not running")
        self.denied(tool=LOOK)
        self.assertFalse(self.tool("hands_look", app="ai.freefall.fixture")[0])
        self.finish()
        self.start(coding=False)
        self.refused("guard is not running")       # an old session's proof does not count

    def test_app_list_still_holds_behind_the_guard(self):
        self.start(coding=False, apps=["ai.freefall.fixture"])
        self.denied(tool=LOOK)
        self.refused("allowed only", app="com.apple.Notes")

    def test_stop_leaves_nothing_usable(self):
        self.start(coding=False)
        self.denied(tool=LOOK)
        self.tell("interrupt")
        time.sleep(0.4)
        self.assertTrue(self.denied())
        self.refused("interrupted")

    def test_shell_stays_off_after_the_session_until_the_next_message(self):
        self.start(coding=False)
        self.denied(event="UserPromptSubmit")
        self.finish()
        self.assertTrue(self.denied())
        self.refused("No voice session")
        self.denied(event="UserPromptSubmit", chat="another chat of the bot")
        self.assertTrue(self.denied())
        self.denied(event="UserPromptSubmit")
        self.assertFalse(self.denied())

    def test_shell_stays_off_after_a_crash(self):
        self.start(coding=False)
        self.denied(tool=LOOK)
        self.engine.kill()
        time.sleep(2.5)
        self.assertTrue(self.denied())

    def test_coding_session_and_other_bots_are_not_locked(self):
        self.start(coding=False)
        self.assertFalse(self.denied(bot="another"))
        self.denied()
        self.finish()
        self.start(coding=True)
        self.assertFalse(self.denied())
        self.assertFalse(self.tool("hands_look", app="ai.freefall.fixture")[0])

    def test_session_ends_if_the_guard_never_runs(self):
        self.write(slow=True)
        self.start(coding=False)
        time.sleep(2)
        self.assertEqual(self.sent(), [])           # waits for the first message
        self.say("빨간 우산 검색해줘")
        self.assertIn("guard is not running", self.until("status", on=False)["why"])
        self.assertTrue(self.sent()[-1][0].startswith("Stop now") and self.sent()[-1][1])
        self.refused("No voice session")

    def test_session_goes_on_and_says_so_once_the_guard_has_run(self):
        self.start(coding=False)
        self.assertEqual(self.panel("status")["tools"], "unproven")
        self.denied(event="UserPromptSubmit")
        self.say("빨간 우산 검색해줘")
        self.until("status", tools="hands")
        time.sleep(2.5)
        self.assertEqual([self.panel("status")[k] for k in ("on", "tools")], [True, "hands"])
        self.finish()
        self.start(coding=True)
        self.assertEqual(self.panel("status")["tools"], "all")

    def test_hands_serve_only_their_own_bot(self):
        self.start(coding=True)
        self.bot = self.run_("hands", "another")
        self.refused("with another bot")
        for args in (["hands"], ["hands", ""], ["hands", "a", "b"], ["start"], []):
            r = subprocess.run(["/usr/bin/python3", "-I", "-B", self.script, *args], env=self.env, text=True, capture_output=True, stdin=subprocess.DEVNULL)
            self.assertTrue(r.returncode and not r.stdout, args)

    def test_coding_must_be_asked_for(self):
        for value in (None, "true", 1):
            self.start(coding=value)
            self.assertTrue(self.denied(), value)
            self.finish()

    def test_a_broken_guard_refuses(self):
        self.assertEqual(self.hook(raw="not json").returncode, 2)
        self.assertEqual(self.hook(raw="{}").returncode, 2)
        self.start(coding=False)
        self.denied()
        (self.dir / "Library/Application Support/Freefall for Orca/guard.json").write_text("{")
        self.finish()
        self.assertTrue(self.denied())
        self.denied(event="UserPromptSubmit")
        self.assertFalse(self.denied())


def load_tests(loader, _, __):
    return unittest.TestSuite(GuardTest(n) for n in sorted(vars(GuardTest)) if n.startswith("test_"))


if __name__ == "__main__":
    unittest.main()
