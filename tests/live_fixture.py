"""NOT an offline test. Run: FIXTURE_APP=/path/FixtureApp.app ORCA_CLI=/path/orca /usr/bin/python3 -B tests/live_fixture.py

Controls the REAL FixtureApp (made-up data, in memory) through the real hands and the real
`orca computer`, and passes only if the app itself shows the result. It quits and reopens
FixtureApp, and brings it to the front once for a moment. The bot's chat is a fake and the
session is in a temporary folder, so no bot, microphone or screenshot is involved. It never
copies, cuts, pastes or reads the clipboard."""
import os
import re
import subprocess
import tempfile
import threading
import time
import unittest

import test_voice
APP = "ai.freefall.fixture"
try:        # no default paths: say which FixtureApp and which orca to drive
    BINARY = os.path.join(os.environ["FIXTURE_APP"], "Contents/MacOS/FixtureApp")
    ORCA = os.environ["ORCA_CLI"]
except KeyError as missing:
    raise SystemExit(f"Set {missing} first. This test opens and controls a real app.")


def front():
    asn = subprocess.run(["/usr/bin/lsappinfo", "front"], capture_output=True, text=True).stdout.strip()
    return subprocess.run(["/usr/bin/lsappinfo", "info", "-only", "bundleid", asn], capture_output=True, text=True).stdout


def running():
    return subprocess.run(["/usr/bin/pgrep", "-fl", "FixtureApp.app/Contents/MacOS/FixtureApp"], capture_output=True, text=True).stdout


class LiveFixture(test_voice.VoiceTest):
    SHORT = ()
    FAKE = test_voice.FAKE.replace('if a[0] == "computer":', f'''if a[0] == "computer":
    import subprocess
    if "{APP}" not in a and a[1] != "list-apps": bad("test", "only FixtureApp")
    sys.exit(subprocess.run([{ORCA!r}, *a], input=stdin, text=True, env={{**os.environ, "HOME": {os.path.expanduser("~")!r}}}).returncode)
if a[0] == "never":''')

    def ask_user(self, name, **args):       # a new request gives the bot a new budget, as in real use
        self.say(name)
        self.until("heard", text=name)
        self.until("reply", timeout=15)
        return args

    def look(self):
        error, text = self.tool("hands_look", app=APP)
        self.assertFalse(error, text)
        return text.replace("\\n", "\n").replace("\\t", " ").replace('\\"', '"')

    def number(self, what):
        found = re.search(rf"(?m)^\s*(\d+) {what}", self.look())
        self.assertTrue(found, what)
        return int(found.group(1))

    def act(self, **args):
        error, text = self.tool("hands_act", app=APP, **args)
        self.assertFalse(error, text)

    def approve(self, yes, **args):
        text, (error, reply) = self.ask_and(lambda: self.tell("answer", yes=yes), **args)
        self.assertEqual(error, not yes, reply)
        return text

    def shows(self, words):
        for _ in range(10):
            text = self.look()
            if words in text:
                return
            time.sleep(0.3)
        self.fail(f"FixtureApp does not show {words!r}:\n{text}")

    def quit(self):
        if running():
            self.approve(True, action="click", element_index=self.number("close button"))
            for _ in range(20):
                if not running():
                    return
                time.sleep(0.2)
            self.fail("FixtureApp did not quit")

    def test_everything(self):
        step = lambda name: print("  ", name, flush=True)
        self.start(apps=[APP])
        self.ask_user("픽스처 앱을 준비해줘")
        self.quit()
        step("close button, with approval: the app really quit")

        before = front()
        error, text = self.tool("hands_open", app=APP)
        self.assertFalse(error, text)
        self.assertIn(BINARY, running())
        self.shows("No search yet")
        self.assertEqual(front(), before)
        step("launch from closed, in the background")

        field = self.number("text field")
        error, text = self.tool("hands_act", app=APP, action="set_value", element_index=field, text="hello")
        self.assertTrue(error)
        self.shows("No search yet")
        step("the old failing route is refused")

        self.act(action="type_text", element_index=field, text="hello")
        self.act(action="click", element_index=self.number("button Search"))
        self.shows("Results for hello")
        step("type, then the Search button")

        self.ask_user("파란 연으로 바꿔줘")
        self.assertIn("파란 연", self.approve(True, action="type_text", element_index=self.number("text field"), text="파란 연", submit=True))
        self.shows("Results for 파란 연")
        step("replace with Korean text and press Return, with approval")

        self.act(action="type_text", element_index=self.number("text field"), text=" 큰 것", replace=False)
        self.approve(False, action="press_key", key="Return")
        self.assertNotIn("Results for 파란 연 큰 것", self.look())
        self.approve(True, action="press_key", key="Return")
        self.shows("Results for 파란 연 큰 것")
        step("add to the end; Return refused, then allowed")

        self.act(action="press_key", key="Delete")
        self.shows("text field (settable) Placeholder")     # Return had selected the text, so nothing is left
        step("Delete key")

        self.act(action="click", element_index=self.number("link .* result 2"))
        self.shows("Opened 파란 연 큰 것 result 2")
        step("click a result")

        self.ask_user("보내지는 마")
        self.assertIn("Send", self.approve(False, action="click", element_index=self.number("button Send")))
        self.assertNotIn("Send this message?", self.look())
        step("Send refused by the user: the app did not change")
        self.approve(True, action="click", element_index=self.number("button Send"))
        self.shows("Send this message?")
        self.act(action="click", element_index=self.number("button Cancel"))
        self.shows("Cancelled")
        step("Send allowed once, then Cancel")

        self.act(action="type_text", element_index=self.number("text field"), text="지울 글")
        self.act(action="press_key", key="Right")
        self.approve(True, action="drag", x=30, y=98, to_x=300, to_y=98)
        self.act(action="press_key", key="Delete")
        self.shows("text field (settable) Placeholder")
        step("drag selects the text; Delete removes it")

        self.ask_user("빨간 배 검색해줘")
        field, kept = self.number("text field"), "Results for 파란 연 큰 것"
        out = []
        t = threading.Thread(target=lambda: out.append(self.tool("hands_act", app=APP, action="type_text", element_index=field, text="끊긴 검색", submit=True)))
        t.start()
        self.until("ask")
        self.tell("answer", yes=True)
        time.sleep(0.5)
        self.tell("partial", text="멈춰")
        self.say("멈춰")
        began = time.time()
        t.join(10)
        self.assertLess(time.time() - began, 3)
        self.assertTrue(out[0][0], out[0][1])
        self.assertTrue(self.tool("hands_look", app=APP)[0])
        time.sleep(1.5)
        self.ask_user("계속해")
        text = self.look()
        self.assertIn(kept, text)
        self.assertNotIn("Results for 끊긴", text)
        step("spoken stop in the middle of typing: the search never ran")

        self.quit()
        log = tempfile.TemporaryFile("w+")
        app = subprocess.Popen([BINARY], env={**os.environ, "FIXTURE_LOG": "1"}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log)
        time.sleep(2)

        def events(kind):
            log.seek(0)
            return [x for x in log.read().splitlines() if f"event {kind} " in x]
        before = front()
        self.ask_user("스크롤해줘")
        self.act(action="scroll", element_index=self.number("text field"), direction="down")
        time.sleep(0.5)
        self.assertTrue(events(22))
        step("scroll: the app received the wheel events (it has nothing that scrolls)")
        self.approve(True, action="click", x=120, y=98)
        self.assertTrue(events(1) and events(2))
        self.assertRegex(self.look(), r"focused UI element is \d+ text field")
        step("pointer click by position")
        self.assertEqual(front(), before)
        step("all of that without taking the front window")

        out = []
        t = threading.Thread(target=lambda: out.append(self.tool("hands_open", app=APP, front=True)))
        t.start()
        self.until("ask")
        self.tell("answer", yes=True)
        t.join(15)
        self.assertFalse(*out[0])
        self.assertIn(APP, front())
        step("bring to the front, with approval")
        self.quit()
        app.wait(5)
        self.assertFalse(self.tool("hands_open", app=APP)[0])
        self.tell("end")
        self.until("status", on=False)
        self.assertTrue(self.tool("hands_look", app=APP)[0])
        step("after the session: refused")


if __name__ == "__main__":
    unittest.main(defaultTest="LiveFixture.test_everything", verbosity=2)
