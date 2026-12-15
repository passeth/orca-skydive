"""Run: /usr/bin/python3 -B tests/test_voice.py
Scripted lines stand in for the microphone and a fake `orca` for the bot's chat
and the desktop. Nothing here listens, captures, controls or sends anything."""
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "voice" / "engine" / "orca_voice.py"
CHAT = "11111111-aaaa"
TITLE = "Home (11111111)"
FAKE = r'''#!/usr/bin/python3 -I
import fcntl, json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__)); a = sys.argv[1:]; at = lambda n: os.path.join(here, n)
stdin = sys.stdin.read()
with open(at("calls"), "a") as fh: fh.write(json.dumps([a, stdin]) + "\n")
def world(change=None):
    with open(at("lock"), "w") as l:
        fcntl.flock(l, fcntl.LOCK_EX)
        w = json.load(open(at("world")))
        if change: change(w); json.dump(w, open(at("world"), "w"))
        return w
def ok(**r): print(json.dumps({"ok": True, "result": r})); sys.exit(0)
def bad(code, message): print(json.dumps({"ok": False, "error": {"code": code, "message": message}})); sys.exit(1)
say = lambda role, text: {"kind": "message", "role": role, "text": text}
two, w = a[:2], world()
if two == ["bot", "list"]: ok(bots=[{"id": "b", "name": "test-bot"}, {"id": "r", "name": "far", "server": "elsewhere"}])
if two == ["bot", "chats"]: ok(bot=a[3], chats=w["chats"])
if two == ["agent", "show"]: ok(orcaSessionId=a[2].split(":")[1], kind=w["kind"], places=[{"hostId": "local"}])
if two == ["agent", "send"]:
    if w["send"] == "hang": time.sleep(60)
    if w["send"] == "gone": bad("agent_unknown", "No such chat. Nothing was sent.")
    time.sleep(w["send_takes"])
    def go(w):
        w["entries"].append(say("user", a[3])); w["sent"] += 1
        if "--now" in a and a[3].startswith("Stop now"): w["slow"] = False; w["entries"].append(say("assistant", "Stopped."))
        elif not w["slow"]: w["entries"].append(say("assistant", w["answer"]))
    w = world(go); ok(status="accepted", receipt={"requestId": "req%d" % w["sent"], "delivery": "admitted_submitted"})
if two == ["agent", "wait"]:
    end = time.time() + float(a[4])
    while world()["slow"]:
        if time.time() > end: print(json.dumps({"ok": True, "result": {"status": "timed_out", "stage": "turn_running", "blockedOn": w["blocked"]}})); sys.exit(2)
        time.sleep(0.05)
    ok(status="done", turn="own", outcome="success")
if two == ["agent", "read"]: ok(state="done", entries=w["entries"])
if a[0] == "computer":
    time.sleep(w["app_takes"])
    world(lambda w: w["did"].append(a[1]))
    if a[1] == "list-apps": ok(apps=[{"name": n, "bundleId": b} for n, b in (("Fixture", "ai.freefall.fixture"), ("Notes", "com.apple.Notes"), ("Terminal", "com.apple.Terminal"), ("x", None))])
    if w["gone"] and a[1] != "get-app-state": world(lambda w: w.update(closed=True))
    if world().get("closed"): bad("window_not_found", "no open window")
    ok(snapshot={"focusedElementId": w["focus"], "treeText": "0 standard window SECRET\n\t4 button\n\t5 button Search\n\t6 button " + w.get("send_label", "Send") + "\n"
       "\t7 text field (settable), Value: , Placeholder: Search\n\t8 text area, Value: , Message\n\nThe focused UI element is " +
       (w.get("says") or {7: "7 text field, Placeholder: Search", 8: "8 text area, Message"}.get(w["focus"], "0 standard window")) + "."})
bad("invalid_argument", "fake does not know this")
'''


class VoiceTest(unittest.TestCase):
    FAKE = FAKE
    SHORT = (("POLL_SECONDS = 2", "POLL_SECONDS = 0.3"), ("BEAT_SECONDS = 2", "BEAT_SECONDS = 0.3"), ("STALE_SECONDS = 8", "STALE_SECONDS = 2"),
             ("timeout=20, stdin", "timeout=2, stdin"), ("ASK_SECONDS = 60", "ASK_SECONDS = 3"), ("ACTIONS = 40", "ACTIONS = 6"), ("GUARD_SECONDS = 30", "GUARD_SECONDS = 1.5"))

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="freefall-voice-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        text = SOURCE.read_text()
        for a, b in self.SHORT:
            assert text.count(a) == 1, a
            text = text.replace(a, b)
        self.script = self.dir / "orca_voice.py"
        self.script.write_text(text)
        self.fake = self.dir / "orca"
        self.fake.write_text(self.FAKE)
        self.fake.chmod(0o755)
        self.world = dict(chats=[{"id": CHAT, "title": "Home", "home": True, "closed": False}], kind="chat", entries=[], sent=0, slow=False,
                          answer="4입니다.", send="ok", send_takes=0, app_takes=0, blocked=None, did=[], focus=7, gone=False)
        self.write()
        self.env = {"PATH": "/usr/bin:/bin", "HOME": str(self.dir), "ORCA_VOICE_CLI": str(self.fake)}
        self.events, self.seen = queue.Queue(), []
        self.engine = self.run_("engine")
        threading.Thread(target=lambda: [self.events.put(json.loads(x)) for x in self.engine.stdout], daemon=True).start()
        self.bot = self.run_("hands", "test-bot")

    def run_(self, *job):
        p = subprocess.Popen(["/usr/bin/python3", "-I", "-B", self.script, *job], env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (p.kill(), p.wait(), p.stdin.close(), p.stdout.close()))
        return p

    def write(self, **change):      # only while the fake is idle or just polling
        import fcntl
        with open(self.dir / "lock", "w") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            path = self.dir / "world"
            if path.exists():
                self.world = json.loads(path.read_text())
            self.world.update(change)
            path.write_text(json.dumps(self.world))

    def calls(self, *start):
        path = self.dir / "calls"
        rows = [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []
        return [r for r in rows if r[0][:len(start)] == list(start)]

    def sent(self):
        return [(a[3], "--now" in a) for a, _ in self.calls("agent", "send")]

    def tell(self, do, **fields):
        self.engine.stdin.write(json.dumps({"do": do, **fields}) + "\n")
        self.engine.stdin.flush()

    def say(self, text):
        self.tell("heard", text=text)

    def until(self, event, timeout=6, **match):
        end = time.time() + timeout
        while time.time() < end:
            try:
                e = self.events.get(timeout=max(0.01, end - time.time()))
            except queue.Empty:
                break
            self.seen.append(e)
            if e["event"] == event and all(e.get(k) == v for k, v in match.items()):
                return e
        self.fail(f"no {event} {match}; saw {self.seen[-8:]}")

    def start(self, **more):
        self.tell("start", **{**dict(bot="test-bot", chat=CHAT, title=TITLE, minutes=30, apps=None, screenshots=False, speak=False, coding=True), **more})
        self.until("status", on=True, state="listening")

    def tool(self, name, **args):
        self.bot.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}) + "\n")
        self.bot.stdin.flush()
        r = json.loads(self.bot.stdout.readline())["result"]
        return r["isError"], r["content"][0]["text"]

    def refused(self, words, name="hands_look", **args):
        before = len(self.calls("computer"))
        error, text = self.tool(name, **(args or {"app": "ai.freefall.fixture"}))
        self.assertTrue(error, text)
        self.assertIn(words, text)
        self.assertEqual(len(self.calls("computer")), before)

    # ---- off by default, routing
    def test_off_until_started(self):
        self.until("status", on=False)
        self.say("메모장 열어줘")
        self.tell("interrupt")
        time.sleep(0.5)
        self.assertEqual(self.calls(), [])
        self.refused("No voice session")

    def test_lists_only_bots_on_this_mac(self):
        self.tell("bots")
        self.assertEqual(self.until("bots")["bots"], ["test-bot"])
        self.tell("chats", bot="test-bot")
        self.assertEqual(self.until("chats")["chats"], [{"id": CHAT, "title": TITLE, "home": True}])

    def test_start_refuses_a_wrong_chat(self):
        for change, chat in (({}, "other"), ({"kind": "terminal"}, CHAT), ({"kind": "chat", "chats": [{"id": CHAT, "closed": True}]}, CHAT)):
            self.write(**change)
            self.tell("start", bot="test-bot", chat=chat, title=TITLE, minutes=30, apps=None)
            self.until("problem")
            self.until("status", on=False)
        for minutes, apps in ((0, None), (121, None), (30, []), (30, ["-x y"])):
            self.tell("start", bot="test-bot", chat=CHAT, title=TITLE, minutes=minutes, apps=apps)
            self.until("problem")
        self.refused("No voice session")

    def test_an_out_of_date_list_starts_nothing(self):
        """Seen for real: a used chat still showed its old name "Untitled", so words meant for a new chat went to it."""
        used, new = "22222222-bbbb", "33333333-cccc"
        self.write(chats=[{"id": used, "title": None, "lastAsked": None}, {"id": CHAT, "title": "Home", "home": True, "lastAsked": "x"}])
        self.tell("chats", bot="test-bot")
        shown = self.until("chats")["chats"]
        self.assertEqual([c["title"] for c in shown], ["Untitled, empty (22222222)", TITLE])
        self.write(chats=[{"id": new, "title": None, "lastAsked": None}, {"id": used, "title": None, "lastAsked": "hi"}, {"id": CHAT, "title": "Home", "home": True, "lastAsked": "x"}])
        for title in (shown[0]["title"], "", None):
            self.tell("start", bot="test-bot", chat=used, title=title, minutes=30, apps=None, coding=True)
            fresh = [c["title"] for c in self.until("chats")["chats"]]
            self.assertIn("choose the chat again", self.until("problem")["text"])
            self.assertEqual(fresh, ["Untitled, empty (33333333)", "Untitled (22222222)", TITLE])
        self.say("안녕")
        self.refused("No voice session")
        self.assertEqual(self.sent(), [])
        self.start(chat=new, title=fresh[0])
        self.say("안녕")
        self.until("reply")
        self.assertEqual(self.calls("agent", "send")[0][0][2], "orca_session_id:" + new)

    def test_speech_goes_to_the_same_chat_without_pressing_send(self):
        self.start()
        self.say("2 더하기  2는?")
        self.assertEqual(self.until("reply")["text"], "4입니다.")
        self.until("status", state="listening")
        self.say("고마워, 3 더하기 3은?")
        self.until("reply")
        (first, now1), (second, now2) = self.sent()
        self.assertTrue(first.startswith("[Voice session started.") and first.endswith("2 더하기 2는?"))
        self.assertEqual((second, now1, now2), ("고마워, 3 더하기 3은?", False, False))
        for args, _ in self.calls("agent", "send"):
            self.assertEqual(args[2], "orca_session_id:" + CHAT)
            self.assertEqual(args[-3:], ["--environment", "local", "--json"])

    # ---- correction and interruption
    def test_speaking_while_it_works_steers_the_running_turn(self):
        self.start()
        self.write(slow=True)
        self.say("파란 연 검색해줘")
        self.until("status", state="working")
        time.sleep(0.5)
        self.say("아니, 빨간 배로 해줘")
        self.until("heard", text="아니, 빨간 배로 해줘")
        time.sleep(0.6)
        self.assertEqual(self.sent()[1], ("아니, 빨간 배로 해줘", True))
        self.write(slow=False, entries=self.world["entries"] + [{"kind": "message", "role": "user", "text": "x"}, {"kind": "message", "role": "assistant", "text": "빨간 배를 찾았어요."}])
        self.assertEqual(self.until("reply")["text"], "빨간 배를 찾았어요.")
        self.assertEqual(sum(e["event"] == "reply" for e in self.seen), 1)

    def test_interrupt_stops_hands_first_then_tells_the_bot(self):
        self.start()
        self.write(slow=True)
        self.say("앱을 정리해줘")
        self.until("status", state="working")
        time.sleep(0.5)
        self.assertFalse(self.tool("hands_look", app="ai.freefall.fixture")[0])
        self.write(app_takes=4)
        threading.Timer(0.5, self.say, ["멈춰!"]).start()
        began = time.time()
        error, text = self.tool("hands_act", app="ai.freefall.fixture", action="click", element_index=5)
        self.assertLess(time.time() - began, 2.5)
        self.assertTrue(error)
        self.assertIn("cut off", text)
        self.assertNotIn("SECRET", text)
        self.until("status", state="stopping")
        self.assertEqual(self.until("reply")["text"], "Stopped.")
        self.until("status", state="interrupted")
        self.assertTrue(self.sent()[-1][0].startswith("Stop now.") and self.sent()[-1][1])
        self.refused("interrupted")
        self.write(app_takes=0)
        self.say("계속해")             # only the user's next words give the hands back
        self.until("reply")
        self.assertFalse(self.tool("hands_look", app="ai.freefall.fixture")[0])

    def test_partial_stop_word_holds_at_once(self):
        self.start()
        self.say("시작해")
        self.until("reply")
        self.tell("partial", text="멈춰")
        self.until("status", state="interrupted")
        self.refused("interrupted")

    def test_interrupt_drops_words_not_sent_yet(self):
        self.start()
        self.write(slow=True, send_takes=0.8)
        self.say("첫 번째")
        time.sleep(0.3)
        self.say("두 번째")
        self.tell("interrupt")
        self.until("status", state="interrupted")
        texts = [t for t, _ in self.sent()]
        self.assertEqual(len(texts), 2)
        self.assertTrue(texts[0].endswith("첫 번째") and texts[1].startswith("Stop now."))

    def test_which_words_are_commands(self):
        from importlib.machinery import SourceFileLoader
        control = SourceFileLoader("voice_engine", str(SOURCE)).load_module().control
        for want, texts in {
            "stop": ["멈춰", "멈춰!", "그만해줘", "멈춰 멈춰", "멈춰, 멈춰.", "멈춰. 멈춰! 멈춰!", "그만 그만", "Stop stop stop", "stop it, stop it", "잠깐만 잠깐만"],
            "end": ["세션 종료", "세션 종료.", "세션종료", "End session", "페스션 종료.", "페스션종료"],
            "yes": ["허용", "승인해줘."],
            "no": ["거절", "하지 마"],
            None: [
                # quoted or discussed
                '"멈춰"', "“멈춰 멈춰”", "'멈춰 멈춰'", "‘세션 종료’", '"페스션 종료"', "“허용”", "「세션 종료」", "멈춰 멈춰라고 말하면 어떻게 돼?",
                "멈춰 멈춰가 왜 메시지로 갔어?", "세션 종료라고 말했어", "페스션 종료라고 들렸어", "세션 종료 버튼을 만들어줘", "멈춰 명령을 테스트해줘",
                # part of something longer
                "멈춰 멈춰 있는 타이머", "멈춰 멈춰 그리고 커밋해줘", "멈춰 있는 타이머를 다시 시작해줘", "don't stop", "stop the server", "stop stop words from indexing",
                # similar or unrelated words
                "섹션 종료", "패션 종료", "미션 종료", "버전 종료", "세션 종류", "세션 정리", "페스션", "종료", "종료 종료", "그만그만", "그만그만해", "멈춤 멈춤",
                # only a stop may be repeated, and only the same one
                "허용 허용", "멈춰 세션 종료", "멈춰 허용", "계속 계속", "", "..."],
        }.items():
            for text in texts:
                self.assertEqual(control(text), want, text)

    def test_repeated_stop_is_a_stop_and_keeps_the_hands_off(self):
        self.start()
        self.write(slow=True)
        self.say("앱을 정리해줘")
        self.until("status", state="working")
        time.sleep(0.5)
        self.tell("partial", text="멈춰")
        self.tell("partial", text="멈춰 멈춰")
        self.say("멈춰 멈춰")
        self.until("heard", kind="interrupt", text="멈춰 멈춰")
        self.until("status", state="interrupted")
        self.refused("interrupted")
        self.assertEqual(len(self.sent()), 2)
        self.assertTrue(self.sent()[1][0].startswith("Stop now.") and self.sent()[1][1])

    def test_observed_mishearing_ends_the_session_and_is_not_sent(self):
        self.start()
        self.say("페스션 종료.")
        self.until("status", on=False, why="You ended the session by voice.")
        self.refused("No voice session")
        self.assertEqual(self.sent(), [])

    def test_talking_about_commands_is_an_ordinary_message(self):
        self.start()
        for i, text in enumerate(("“세션 종료”", "섹션 종료", "멈춰 멈춰라고 말하면 어떻게 돼?"), 1):
            self.tell("partial", text=text)
            self.say(text)
            self.until("heard", text=text, kind="sent")
            self.until("reply")
            self.until("status", on=True, state="listening")
            self.assertEqual(len(self.sent()), i)

    def test_quoted_yes_does_not_approve(self):
        self.ready()
        _, (error, _) = self.ask_and(lambda: self.say("“허용”"), action="click", element_index=6)
        self.assertTrue(error)
        self.assertEqual(self.did(), [])

    def test_stop_word_inside_a_sentence_is_not_a_stop(self):
        self.start()
        self.say("멈춰 있는 타이머를 다시 시작해줘")
        self.until("reply")
        self.assertTrue(self.sent()[0][0].endswith("멈춰 있는 타이머를 다시 시작해줘"))

    # ---- spoken replies
    def test_own_voice_is_not_sent_back_and_user_can_talk_over_it(self):
        self.write(answer="파일 세 개를 정리했고 테스트가 모두 통과했습니다.")
        self.start(speak=True)
        self.say("정리해줘")
        self.until("say")
        self.say("테스트가 모두 통과했습니다")
        self.until("heard", kind="echo")
        self.tell("partial", text="아니 잠시")
        self.until("hush")
        self.say("이제 커밋 메시지를 써줘")
        self.until("heard", kind="sent")
        self.until("reply")
        self.assertEqual(len(self.sent()), 2)

    # ---- trouble
    def test_unconfirmed_send_is_never_repeated(self):
        self.start()
        self.write(send="hang")
        self.say("메일 보내줘")
        self.assertIn("not sent again", self.until("problem")["text"])
        time.sleep(1)
        self.assertEqual(len(self.sent()), 1)

    def test_lost_chat_ends_the_session(self):
        self.start()
        self.write(send="gone")
        self.say("안녕하세요")
        self.assertIn("Not sent", self.until("problem")["text"])
        self.until("status", on=False)
        self.refused("No voice session")

    def test_bot_waiting_for_approval_is_shown(self):
        self.start()
        self.write(slow=True, blocked="permission")
        self.say("배포해줘")
        self.assertIn("Waiting for you", self.until("progress")["text"])

    # ---- ending
    def test_every_ending_turns_the_hands_off(self):
        for end in (lambda: self.tell("end"), lambda: self.say("세션 종료")):
            self.start()
            self.assertFalse(self.tool("hands_look", app="com.apple.Notes")[0])
            end()
            self.until("status", on=False)
            self.refused("No voice session")
        self.start()
        self.engine.stdin.close()       # the app quit
        self.engine.wait(5)
        self.refused("No voice session")
        self.engine.stdin = open(os.devnull, "w")

    def test_crashed_engine_turns_the_hands_off(self):
        self.start()
        self.engine.kill()
        time.sleep(2.3)
        self.refused("session is over")

    def test_time_limit(self):
        self.start()
        path = self.dir / "Library/Application Support/Freefall for Orca/session.json"
        s = json.loads(path.read_text())
        path.write_text(json.dumps({**s, "started": time.time() - 600, "ends": time.time() - 0.1}))
        error, text = self.tool("hands_look", app="ai.freefall.fixture")
        self.assertTrue(error, text)
        self.until("status", on=False)
        self.refused("No voice session")

    # ---- hands
    def test_apps_the_user_allowed(self):
        self.start(apps=["ai.freefall.fixture"])
        error, text = self.tool("hands_apps")
        self.assertIn("ai.freefall.fixture", text)
        self.assertNotIn("Notes", text)
        self.refused("allowed only", app="com.apple.Notes")
        self.tell("end")
        self.until("status", on=False)
        self.start()
        error, text = self.tool("hands_apps")
        self.assertIn("com.apple.Notes", text)
        self.assertNotIn("Terminal", text)
        for app in ("com.apple.Terminal", "com.bitwarden.desktop", "org.keepassxc.keepassxc", "me.proton.pass.electron", "com.1password.1password", "com.apple.ScriptEditor2",
                    "com.apple.Automator", "com.apple.shortcuts", "com.github.wez.wezterm", "co.zeit.hyper", "com.apple.SecurityAgent", "local.freefall-orca.voice"):
            self.refused("not allowed", app=app)
        self.refused("not allowed", "hands_open", app="com.stablyai.orca")

    def test_actions_need_a_request_a_look_and_a_budget(self):
        act = dict(app="ai.freefall.fixture", action="type_text", element_index=7, text="private words")
        self.start()
        self.refused("hands_look for this app first", "hands_act", **act)
        self.tool("hands_look", app="ai.freefall.fixture")
        self.refused("last action", "hands_act", **act)     # the user has not asked for anything yet
        self.say("검색해줘")
        self.until("reply")
        self.assertFalse(self.tool("hands_act", **act)[0])
        args, stdin = self.calls("computer", "type-text")[0]
        self.assertEqual(stdin, "private words")
        self.assertNotIn("private words", args)
        self.assertEqual([a[1] for a, _ in self.calls("computer")][-6:], ["get-app-state", "click", "get-app-state", "hotkey", "type-text", "get-app-state"])
        self.refused_act("type_text", **{**act, "action": "set_value"})     # what failed in the first real test
        for bad in (dict(action="press_key", key="F5"), dict(action="hotkey", key="Q --allow-system-shortcut"), dict(action="start"),
                    dict(action="click", element_index="--x")):
            self.assertTrue(self.tool("hands_act", app="ai.freefall.fixture", **bad)[0])
        self.assertFalse(self.tool("hands_act", app="ai.freefall.fixture", action="hotkey", key="CmdOrCtrl+A")[0])
        for args, _ in self.calls("computer"):
            self.assertFalse({"--restore-window", "--allow-system-shortcut", "--activate"} & set(args))

    def refused_act(self, words, **args):
        before = self.did()
        error, text = self.tool("hands_act", **{"app": "ai.freefall.fixture", **args})
        self.assertTrue(error, text)
        self.assertIn(words, text)
        self.assertEqual(self.did(), before)

    def did(self):
        return [a[1] for a, _ in self.calls("computer") if a[1] not in ("get-app-state", "list-apps", "list-windows")]

    def ready(self, **more):
        self.start(**more)
        self.say("해줘")
        self.until("reply")
        self.until("status", state="listening")
        self.assertFalse(self.tool("hands_look", app="ai.freefall.fixture")[0])

    def ask_and(self, answer, **args):
        """Runs one action on another thread and answers the question it raises."""
        out = []
        t = threading.Thread(target=lambda: out.append(self.tool("hands_act", app="ai.freefall.fixture", **args)))
        t.start()
        text = self.until("ask")["text"]
        answer()
        t.join(10)
        return text, out[0]

    def test_risky_actions_wait_for_the_user(self):
        self.ready()
        send = dict(action="click", element_index=6)
        for no in (lambda: self.tell("answer", yes=False), lambda: self.say("거절"), lambda: self.say("그 전에 제목을 고쳐줘"), lambda: self.say("멈춰"), lambda: None):
            text, (error, reply) = self.ask_and(no, **send)
            self.assertIn("Send", text)
            self.assertTrue(error, reply)
            self.assertEqual(self.did(), [])
            self.say("다시 해줘")
            self.until("heard", text="다시 해줘")
            time.sleep(1)
        for yes in (lambda: self.tell("answer", yes=True), lambda: self.say("허용해줘")):
            _, (error, reply) = self.ask_and(yes, **send)
            self.assertFalse(error, reply)
        self.assertEqual(self.did(), ["click", "click"])
        self.assertNotIn("허용해줘", [t for t, _ in self.sent()])

    def test_a_yes_is_only_for_the_control_that_was_shown(self):
        self.ready()
        swap = lambda: (self.write(send_label="Delete everything"), self.tell("answer", yes=True))
        text, (error, reply) = self.ask_and(swap, action="click", element_index=6)
        self.assertIn("Send", text)
        self.assertTrue(error)
        self.assertIn("changed while", reply)
        self.assertEqual(self.did(), [])

    def test_what_asks_first(self):
        self.ready()
        no = lambda: self.tell("answer", yes=False)
        for args in (dict(action="click", element_index=4), dict(action="click", x=5, y=5), dict(action="hotkey", key="CmdOrCtrl+W"), dict(action="hotkey", key="CmdOrCtrl+C"),
                     dict(action="drag", x=1, y=1, to_x=9, to_y=9), dict(action="type_text", element_index=8, text="hi", submit=True),
                     dict(action="type_text", element_index=7, text="one\ntwo")):
            self.assertTrue(self.ask_and(no, **args)[1][0], args)
        self.write(focus=8)
        self.ask_and(no, action="press_key", key="Return")
        self.write(focus=7)     # a search field: nothing it says about itself is proof, so it asks too
        for args in (dict(action="press_key", key="Return"), dict(action="type_text", element_index=7, text="연", submit=True), dict(action="type_text", element_index=7, text="x\x03")):
            text, (error, _) = self.ask_and(no, **args)
            self.assertTrue(error, args)
        self.write(focus=0)
        self.ask_and(no, action="press_key", key="Space")
        self.write(focus=0)
        self.ask_and(no, action="press_key", key="Delete")
        self.assertEqual(self.did(), [])
        self.refused_act("quit", action="hotkey", key="CmdOrCtrl+Q")
        self.refused_act("dangerous", action="type_text", element_index=7, text="sudo rm -rf /")

    def test_no_field_name_or_draft_lets_return_through(self):
        self.ready()
        no = lambda: self.tell("answer", yes=False)
        for line in ("8 text area Message #research", "8 text area, Value: 주소 보내줄게, Message", "8 text field, Value: find me, Placeholder: Message", "8 search field Search"):
            self.write(focus=8, says=line)
            text, (error, _) = self.ask_and(no, action="press_key", key="Return")
            self.assertTrue(error and line[2:] in text, text)
        self.assertEqual(self.did(), [])
        yes = lambda: self.tell("answer", yes=True)
        self.assertFalse(self.ask_and(yes, action="press_key", key="Return")[1][0])
        self.assertEqual(self.did(), ["press-key"])
        self.write(focus=7, says=None)
        text, (error, _) = self.ask_and(yes, action="type_text", element_index=7, text="내일 봐요", submit=True)
        self.assertFalse(error)
        self.assertIn("내일 봐요", text)
        self.assertEqual(self.did()[-1], "press-key")

    def test_return_is_dropped_if_the_field_changes_while_asking(self):
        self.ready()
        self.write(focus=8)
        _, (error, text) = self.ask_and(lambda: (self.write(focus=7), self.tell("answer", yes=True)), action="press_key", key="Return")
        self.assertTrue(error)
        self.assertIn("changed while", text)
        self.assertEqual(self.did(), [])

    def test_text_is_not_typed_when_the_field_has_no_focus(self):
        self.ready()
        self.write(focus=8)
        error, text = self.tool("hands_act", app="ai.freefall.fixture", action="type_text", element_index=7, text="hi")
        self.assertIn("did not take the keyboard focus", text)
        self.assertEqual(self.did(), ["click"])

    def test_an_action_that_closes_the_window_is_not_called_a_failure(self):
        self.ready()
        self.write(gone=True)
        error, text = self.tool("hands_act", app="ai.freefall.fixture", action="click", element_index=5)
        self.assertFalse(error, text)
        self.assertIn("may have closed", text)
        self.assertTrue(self.tool("hands_act", app="ai.freefall.fixture", action="click", element_index=5)[0])

    def test_own_voice_cannot_approve(self):
        self.write(answer="허용 버튼을 눌러도 될까요?")
        self.start(speak=True)
        self.say("보내줘")
        self.until("say")
        self.tool("hands_look", app="ai.freefall.fixture")
        _, (error, _) = self.ask_and(lambda: self.say("허용"), action="click", element_index=6)
        self.assertTrue(error)
        self.assertEqual(self.did(), [])

    # ---- the Orca panel
    def panel(self, do, **more):
        code = "import sys, json; sys.argv = ['x']; __file__ = %r; exec(open(__file__).read().split('if __name__')[0]); print(json.dumps(talk(json.loads(%r))))"
        out = subprocess.run(["/usr/bin/python3", "-I", "-B", "-c", code % (str(self.script), json.dumps({"do": do, **more}))], env=self.env, capture_output=True, text=True)
        return json.loads(out.stdout)

    def test_panel_can_watch_and_stop_but_not_start_approve_or_speak(self):
        self.until("status", on=False)
        self.assertEqual(self.panel("status")["state"], "off")
        self.assertEqual(self.panel("chats", bot="test-bot")["chats"][0]["id"], CHAT)
        self.panel("ask_start", bot="test-bot", chat=CHAT, minutes=5, apps=None)
        self.until("ask_start", bot="test-bot")
        for do in ("start", "heard", "answer", "mic", "unmute"):
            self.assertIn("error", self.panel(do, text="x", yes=True, bot="test-bot", chat=CHAT, minutes=5))
        self.assertFalse(self.panel("status")["on"])
        self.ready()
        self.assertEqual([self.panel("status")[k] for k in ("state", "mic")], ["listening", False])    # on, but hearing nothing
        self.tell("mic", on=True)
        time.sleep(0.2)
        s = self.panel("status")
        self.assertEqual((s["on"], s["bot"], s["mic"], s["lines"][-1]["who"]), (True, "test-bot", True, "Bot"))
        self.tell("mic", on=False)
        time.sleep(0.2)
        self.assertFalse(self.panel("status")["mic"])
        self.assertEqual(self.panel("interrupt")["state"], "interrupted")
        self.refused("interrupted")
        self.assertFalse(self.panel("end")["on"])
        self.refused("No voice session")

    def test_second_copy_refuses_to_run(self):
        self.until("status", on=False)
        second = self.run_("engine")
        self.assertIn("already open", second.stdout.readline())
        self.assertEqual(second.wait(5), 0)
        self.start()

    def test_budget_runs_out(self):
        self.start()
        self.say("많이 눌러줘")
        self.until("reply")
        self.tool("hands_look", app="ai.freefall.fixture")
        path = self.dir / "Library/Application Support/Freefall for Orca/session.json"
        s = json.loads(path.read_text())
        self.assertEqual(s["actions_left"], 6)
        for _ in range(6):
            self.assertFalse(self.tool("hands_act", app="ai.freefall.fixture", action="press_key", key="Tab")[0])
        self.refused("last action", "hands_act", app="ai.freefall.fixture", action="press_key", key="Tab")


if __name__ == "__main__":
    unittest.main(verbosity=2)
