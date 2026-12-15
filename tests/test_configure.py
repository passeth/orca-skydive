"""Run: /usr/bin/python3 -B tests/test_configure.py   (offline; writes only to a temporary folder)"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class ConfigureTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(os.path.realpath(tempfile.mkdtemp(prefix="ffo-")))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.ran = self.dir / "ran"
        for name in ("orca", "freefall"):
            (self.dir / name).write_text(f"#!/bin/sh\ntouch {self.ran}\n")
            (self.dir / name).chmod(0o755)
        self.out = self.dir / "out"
        self.good = {**json.loads((ROOT / "config.example.json").read_text()), "orca_cli": str(self.dir / "orca"), "output_dir": str(self.out), "bot": "my-bot"}

    def run_(self, *args, text=None, **change):
        (self.dir / "config.json").write_text(text if text is not None else json.dumps({**self.good, **change}))
        return subprocess.run(["/usr/bin/python3", "-I", "-B", str(ROOT / "configure.py"), str(self.dir / "config.json"), *args],
                              env={"HOME": str(self.dir), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True)

    def refused(self, words="", **change):
        r = self.run_(**change)
        self.assertTrue(r.returncode, change)
        self.assertIn("Nothing was written", r.stderr)
        self.assertIn(words, r.stderr)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["config.json", "freefall", "orca"])

    def test_writes_a_complete_copy_and_activates_nothing(self):
        r = self.run_(apps=["com.example.App"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Nothing is active", r.stdout)
        self.assertFalse(self.ran.exists(), "configure.py must not run orca")
        self.assertFalse((self.dir / ".orca").exists())
        self.assertEqual(self.out.stat().st_mode & 0o777, 0o700)
        files = sorted(str(p.relative_to(self.out)) for p in self.out.rglob("*") if p.is_file())
        self.assertEqual(files, ["COMMANDS.md", "LICENSE-Freefall", "NOTICE.md", "bot-settings.json", "engine/config.json", "engine/orca_voice.py", "plugin/LICENSE-Freefall",
                                 "plugin/NOTICE.md", "plugin/orca-plugin.json", "plugin/src/config.ts", "plugin/src/panel.tsx", "plugin/src/protocol.ts", "plugin/src/voice.ts",
                                 "plugin/src/worker.ts"])
        manifest = json.loads((self.out / "plugin/orca-plugin.json").read_text())
        self.assertNotIn("mcpServers", manifest["contributes"])
        self.assertEqual(manifest["capabilities"], [])
        commands = (self.out / "COMMANDS.md").read_text()
        self.assertNotIn("{{", commands)
        self.assertIn(f'orca bot tools add "{self.out}/engine/orca_voice.py hands my-bot" --name hands --bot my-bot', commands)
        self.assertNotIn("--name freefall", commands)
        hook = json.loads((self.out / "bot-settings.json").read_text())["hooks"]["PreToolUse"][0]
        self.assertEqual((hook["matcher"], hook["hooks"][0]["onFailure"]), ("*", "block"))
        self.assertEqual(hook["hooks"][0]["args"][2:], [str(self.out / "engine/orca_voice.py"), "guard", "my-bot"])

    def test_shows_the_product_name_and_the_fresh_chat_step(self):
        self.run_()
        m = json.loads((self.out / "plugin/orca-plugin.json").read_text())
        c = m["contributes"]
        shown = [m["name"], m["description"], *(x["title"] for x in c["panels"] + c["commands"]), c["statusBarItems"][0]["tooltip"]]
        self.assertFalse([s for s in shown if "Freefall" in s])
        self.assertIn("Orca Skydive", c["panels"][0]["title"])
        self.assertEqual((m["id"], c["panels"][0]["id"]), ("freefall-orca", "voice"))      # IDs stay as they were
        text = " ".join((self.out / "COMMANDS.md").read_text().split())
        steps = [text.index(s) for s in ("--name hands --bot my-bot", "Open a **new** chat with my-bot", "open \"")]
        self.assertEqual(steps, sorted(steps))
        for words in ("can keep its old tools", "its old permission", "nothing here changes it", "not a sandbox"):
            self.assertIn(words, text)

    def test_the_written_engine_uses_the_configured_orca(self):
        self.run_()
        code = "import sys, runpy; print(runpy.run_path(sys.argv[1])['ORCA'])"
        r = subprocess.run(["/usr/bin/python3", "-I", "-B", "-c", code, str(self.out / "engine/orca_voice.py")], env={"HOME": str(self.dir)}, capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), str(self.dir / "orca"))

    def test_any_app_is_a_choice_the_user_writes_down(self):
        self.assertEqual(self.run_(apps="any").returncode, 0)
        self.assertIn("DEFAULT_APPS: string[] | 'any' = \"any\"", (self.out / "plugin/src/config.ts").read_text())
        self.assertEqual(json.loads((self.out / "engine/config.json").read_text())["apps"], "any")
        self.assertIs(json.loads((self.out / "engine/config.json").read_text())["other_tools"], False)
        self.assertEqual(json.loads((ROOT / "config.example.json").read_text())["apps"], [])

    def test_freefall_is_left_out_unless_asked_for(self):
        self.run_(freefall_command=str(self.dir / "freefall"))
        self.assertNotIn("mcpServers", json.loads((self.out / "plugin/orca-plugin.json").read_text())["contributes"])
        self.assertIn(f'orca bot tools add "{self.dir}/freefall mcp" --name freefall --bot my-bot', (self.out / "COMMANDS.md").read_text())

    def test_offering_freefall_to_every_agent_is_spelled_out(self):
        self.run_(freefall_command=str(self.dir / "freefall"), offer_freefall_to_every_agent=True)
        self.assertEqual(json.loads((self.out / "plugin/orca-plugin.json").read_text())["contributes"]["mcpServers"],
                         [{"name": "freefall", "command": str(self.dir / "freefall"), "args": ["mcp"]}])
        self.assertIn("every agent Orca launches", (self.out / "COMMANDS.md").read_text())

    def test_never_overwrites(self):
        self.run_()
        (self.out / "mine").write_text("keep")
        self.assertIn("Nothing is ever overwritten", self.run_().stderr)
        self.assertEqual((self.out / "mine").read_text(), "keep")

    def test_refuses_bad_settings(self):
        self.refused("must be exactly", extra=1)
        self.refused(text="{")
        self.refused(text="[]")
        for bot in ("", "two words", "a;b", "-x", "../x", 'a"b', "a'b", None):
            self.refused("bot must be", bot=bot)
        for path in ("", "relative/orca", "/no/such/orca", str(self.dir), str(self.dir / "a b"), str(self.dir / "$(x)"), None):
            self.refused("orca_cli", orca_cli=path)
        for path in ("", "out", str(self.dir / "a b"), str(self.dir / ".." / "x"), "/no/such/folder/out", str(ROOT / "out"), str(self.dir / "o;b"), None):
            self.refused(output_dir=path)
        for apps in ("com.a.b", ["Notes"], ["-x.y"], [1], None):
            self.refused("apps must be", apps=apps)
        self.refused("language", language="fr-FR")
        self.refused("other_tools", other_tools="yes")
        self.refused("true or false", offer_freefall_to_every_agent="yes")
        self.refused("needs freefall_command", offer_freefall_to_every_agent=True)
        self.refused("freefall_command", freefall_command="freefall")

    def test_the_example_must_be_filled_in(self):
        self.assertIn("bot must be", self.run_(bot=json.loads((ROOT / "config.example.json").read_text())["bot"]).stderr)

    def test_check_writes_nothing(self):
        self.assertEqual(self.run_("--check").returncode, 0)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
