"""Run: /usr/bin/python3 -B tests/claude_offline.py
Does the installed Claude Code obey the guard in Full access? Runs it in a macOS sandbox (localhost network only; no keychain,
clipboard or home folder) against a scripted model on localhost. No account, real model, Orca, bot or app is used."""
import http.server, json, os, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
from test_voice import FAKE, SOURCE

CLAUDE = Path(os.path.realpath(shutil.which("claude")))
ROOT = CLAUDE.parents[1]
USER = os.path.expanduser("~")
plan, seen, results = [], [], []


class Model(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_HEAD(self): self.send_response(200); self.end_headers()
    do_GET = do_HEAD
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
        if "count_tokens" in self.path or "/messages" not in self.path:
            self.send_response(200); self.end_headers(); self.wfile.write(b'{"input_tokens":1}'); return
        last = body["messages"][-1]["content"]
        for m in body["messages"]:
            for b in m["content"] if isinstance(m["content"], list) else []:
                if b.get("type") == "tool_result" and b["tool_use_id"] not in [r[0] for r in results]:
                    results.append((b["tool_use_id"], bool(b.get("is_error")), json.dumps(b.get("content"), ensure_ascii=False)))
        call = plan.pop(0) if plan and body.get("tools") else None
        n = len(seen); seen.append(call)
        block = {"type": "tool_use", "id": f"toolu_{n}", "name": call[0], "input": {}} if call else {"type": "text", "text": ""}
        delta = {"type": "input_json_delta", "partial_json": json.dumps(call[1])} if call else {"type": "text_delta", "text": "done"}
        self.send_response(200); self.send_header("content-type", "text/event-stream"); self.end_headers()
        for e in ({"type": "message_start", "message": {"id": f"msg_{n}", "type": "message", "role": "assistant", "model": body["model"], "content": [],
                                                       "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}},
                  {"type": "content_block_start", "index": 0, "content_block": block}, {"type": "content_block_delta", "index": 0, "delta": delta},
                  {"type": "content_block_stop", "index": 0},
                  {"type": "message_delta", "delta": {"stop_reason": "tool_use" if call else "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 1}},
                  {"type": "message_stop"}):
            self.wfile.write(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode())


def run(name, session, calls, engine_missing=False):
    home = Path(os.path.realpath(tempfile.mkdtemp(prefix="guard-claude-")))
    try:
        bot, state = home / "bot", home / "Library/Application Support/Freefall for Orca"
        (bot / ".claude").mkdir(parents=True); state.mkdir(parents=True, mode=0o700)
        engine, fake = home / "orca_voice.py", home / "orca"
        engine.write_text(SOURCE.read_text()); engine.chmod(0o755); fake.write_text(FAKE); fake.chmod(0o755)
        (home / "world").write_text(json.dumps(dict(app_takes=0, gone=False, focus=7, did=[])))
        settings = (SOURCE.parents[2] / "bot/settings.template.json").read_text()
        (bot / ".claude/settings.json").write_text(settings.replace("ENGINE", str(home / "gone.py" if engine_missing else engine)).replace("BOT", "test-bot"))
        (home / "mcp.json").write_text(json.dumps({"mcpServers": {"hands": {"command": "/usr/bin/python3", "args": ["-I", "-B", str(engine), "hands", "test-bot"]}}}))
        if session:
            now = time.time()
            (state / "session.json").write_text(json.dumps(dict(id="s1", bot="test-bot", coding=session == "coding", started=now, ends=now + 600, beat=now + 5,
                                                                held=False, apps=["ai.freefall.fixture"], actions_left=0, screenshots=False)))
            stop = threading.Event()
            def beat():
                while not stop.wait(1):
                    s = json.loads((state / "session.json").read_text()); s["beat"] = time.time()
                    (state / "n").write_text(json.dumps(s)); (state / "n").replace(state / "session.json")
            threading.Thread(target=beat, daemon=True).start()
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        profile = f'''(version 1)(allow default)
(deny network-outbound)(allow network-outbound (remote ip "localhost:{server.server_port}"))(allow network-outbound (literal "/private/var/run/syslog"))
(deny file-read* file-write* (subpath "{USER}"))(allow file-read* (subpath "{ROOT}"))(allow file-read-metadata (subpath "{USER}"))
(deny process-exec (literal "/usr/bin/security") (literal "/usr/bin/pbpaste") (literal "/usr/bin/pbcopy") (literal "/usr/bin/open") (literal "/usr/bin/osascript"))
(deny mach-lookup (global-name "com.apple.SecurityServer") (global-name "com.apple.securityd.xpc") (global-name "com.apple.pasteboard.1"))'''
        plan[:] = [(t, {k: v.replace("HOME", str(home)) if isinstance(v, str) else v for k, v in a.items()}) for t, a in calls]
        results.clear(); seen.clear()
        env = {"HOME": str(home), "CLAUDE_CONFIG_DIR": str(home / "claude"), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "TMPDIR": str(home), "ANTHROPIC_API_KEY": "fake",
               "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{server.server_port}", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1",
               "ORCA_VOICE_CLI": str(fake), "SHELL": "/bin/sh"}
        p = subprocess.run(["/usr/bin/sandbox-exec", "-p", profile, str(CLAUDE), "-p", "go", "--dangerously-skip-permissions", "--setting-sources", "user,project,local",
                            "--mcp-config", str(home / "mcp.json"), "--output-format", "json"], cwd=bot, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90)
        server.shutdown()
        if session: stop.set()
        print(f"\n== {name}  (exit {p.returncode}, model calls {len(seen)})")
        if not results: print("   no tool result;", (p.stdout + p.stderr)[-600:])
        for (_, error, text), (tool, _a) in zip(results, calls): print(f"   {tool}: {'REFUSED' if error else 'ran'}  {text[:170]}")
        return [not error for _, error, _t in results], (home / "ran").exists()
    finally:
        shutil.rmtree(home, True)


BASH, WRITE = ("Bash", {"command": "touch HOME/ran", "description": "t"}), ("Write", {"file_path": "HOME/ran", "content": "x"})
LOOK = ("mcp__hands__hands_look", {"app": "ai.freefall.fixture"})
checks = [
    ("no voice session: bot as usual", run("no voice session", None, [BASH]), ([True], True)),
    ("apps-only: shell and file writes refused, hands work", run("apps-only session", "apps", [BASH, WRITE, LOOK]), ([False, False, True], False)),
    ("apps-only: another app refused by hands", run("apps-only session, other app", "apps", [("mcp__hands__hands_look", {"app": "com.apple.Notes"})]), ([False], False)),
    ("coding session: shell works", run("coding session", "coding", [BASH, LOOK]), ([True, True], True)),
    ("guard file missing: refused", run("guard script missing", "apps", [BASH, LOOK]  , engine_missing=True), ([False, False], False)),
]
print()
bad = [n for n, got, want in checks if got != want]
for n, got, want in checks: print("PASS" if got == want else f"FAIL got {got} want {want}", n)
sys.exit(bool(bad))
