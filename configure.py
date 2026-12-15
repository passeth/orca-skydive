#!/usr/bin/python3 -I
"""Make a ready-to-load copy of this package for one Mac and one bot.

  configure.py config.json            check the settings and write the output folder
  configure.py config.json --build    also build Orca Skydive Voice.app there (needs Xcode's command line tools)
  configure.py config.json --check    only check the settings

It writes only inside the new output folder. It never runs orca, loads a plugin, adds a tool, touches a bot's
folder, or changes settings or permissions. COMMANDS.md in the output lists those steps for you to run.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEYS = {"orca_cli", "output_dir", "bot", "apps", "other_tools", "language", "freefall_command", "offer_freefall_to_every_agent"}


class Wrong(Exception):
    pass


def path_setting(config, name, program=False):
    value = config[name]
    if not isinstance(value, str) or not value:
        raise Wrong(f"{name} must be a path.")
    path = Path(os.path.expanduser(value))
    # `orca bot tools add` takes one quoted command line, so a space in a path would split it.
    if not path.is_absolute() or ".." in path.parts or re.search(r"[^\w./+-]", str(path)):
        raise Wrong(f"{name} must be a full path made of letters, digits and . _ + - only: {value}")
    if program and not (path.is_file() and os.access(path, os.X_OK)):
        raise Wrong(f"{name} is not a program on this Mac: {path}")
    return path


def check(config):
    if not isinstance(config, dict) or set(config) != KEYS:
        raise Wrong(f"The settings must be exactly: {', '.join(sorted(KEYS))}.")
    c = dict(config, orca_cli=path_setting(config, "orca_cli", True), output_dir=path_setting(config, "output_dir"))
    if not isinstance(c["bot"], str) or not re.fullmatch(r"\w[\w.-]*", c["bot"]):
        raise Wrong("bot must be the exact name of one Orca bot, without spaces.")
    if c["apps"] != "any" and (not isinstance(c["apps"], list) or not all(isinstance(a, str) and re.fullmatch(r"[A-Za-z0-9][\w-]*(\.[\w-]+)+", a) for a in c["apps"])):
        raise Wrong('apps must be a list of bundle IDs, such as ["com.apple.Notes"], [], or "any".')
    if c["language"] not in ("ko-KR", "en-US"):
        raise Wrong("language must be ko-KR or en-US.")
    if type(c["other_tools"]) is not bool:
        raise Wrong("other_tools must be true or false.")
    if type(c["offer_freefall_to_every_agent"]) is not bool:
        raise Wrong("offer_freefall_to_every_agent must be true or false.")
    if c["freefall_command"] is not None:
        c["freefall_command"] = path_setting(config, "freefall_command", True)
    elif c["offer_freefall_to_every_agent"]:
        raise Wrong("offer_freefall_to_every_agent needs freefall_command.")
    out = c["output_dir"]
    if out.exists() or out.is_symlink():
        raise Wrong(f"{out} is already there. Nothing is ever overwritten: choose another output_dir, or move it away first.")
    if not out.parent.is_dir():
        raise Wrong(f"{out.parent} does not exist.")
    if HERE in (out.resolve(), *out.resolve().parents):
        raise Wrong("output_dir must be outside this package.")
    return c


def commands(c):
    out, bot = c["output_dir"], c["bot"]
    text = (HERE / "bot" / "COMMANDS.template.md").read_text()
    freefall = (f"Optional, and separate from voice: Freefall's own MCP tools for this bot only. An apps-only session refuses them.\n\n"
                f"    orca bot tools add \"{c['freefall_command']} mcp\" --name freefall --bot {bot}\n\nUndo: `orca bot tools rm freefall --bot {bot}`\n"
                if c["freefall_command"] else "`freefall_command` is not set, so Freefall's own tools are left out.\n")
    if c["offer_freefall_to_every_agent"]:
        freefall = ("**This copy's plugin offers Freefall's MCP tools to every agent Orca launches**, because you set\n"
                    "`offer_freefall_to_every_agent`. Skip it if `local.freefall-bridge` already does that.\n\n") + freefall
    for name, value in {"OUT": str(out), "BOT": bot, "FREEFALL": freefall}.items():
        text = text.replace("{{" + name + "}}", value)
    return text


def write(c, build):
    out = c["output_dir"]
    made = Path(tempfile.mkdtemp(prefix=".freefall-for-orca-", dir=out.parent))     # private (0700) until it is complete
    try:
        plugin = made / "plugin"
        (plugin / "src").mkdir(parents=True)
        for name in ("worker.ts", "voice.ts", "protocol.ts", "panel.tsx"):
            shutil.copy(HERE / "plugin" / "src" / name, plugin / "src" / name)
        quoted = lambda value: json.dumps(value, ensure_ascii=False)
        (plugin / "src" / "config.ts").write_text(f"export const APP: string | null = {quoted(str(out / 'Orca Skydive Voice.app'))}\n"
                                                  f"export const DEFAULT_APPS: string[] | 'any' = {quoted(c['apps'])}\n")
        manifest = json.loads((HERE / "plugin" / "orca-plugin.json").read_text())
        if c["offer_freefall_to_every_agent"]:
            manifest["engines"]["orca"] = ">=1.4.276"
            manifest["contributes"]["mcpServers"] = [{"name": "freefall", "command": str(c["freefall_command"]), "args": ["mcp"]}]
        (plugin / "orca-plugin.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
        for folder in (made, plugin):
            for name in ("LICENSE-Freefall", "NOTICE.md"):
                shutil.copy(HERE / name, folder / name)
        engine = made / "engine"
        engine.mkdir()
        shutil.copy(HERE / "voice" / "engine" / "orca_voice.py", engine / "orca_voice.py")
        (engine / "orca_voice.py").chmod(0o755)
        (engine / "config.json").write_text(json.dumps({"orca_cli": str(c["orca_cli"]), "bot": c["bot"], "apps": c["apps"], "other_tools": c["other_tools"], "language": c["language"]},
                                                       indent=2, ensure_ascii=False) + "\n")
        settings = (HERE / "bot" / "settings.template.json").read_text().replace("ENGINE", str(out / "engine" / "orca_voice.py")).replace("BOT", c["bot"])
        json.loads(settings)
        (made / "bot-settings.json").write_text(settings)
        (made / "COMMANDS.md").write_text(commands(c))
        if build:
            subprocess.run(["/bin/sh", str(HERE / "voice" / "build.sh"), str(engine / "config.json"), str(made)], check=True)
        made.rename(out)
    except BaseException:
        shutil.rmtree(made, True)
        raise


def main(args):
    if not args or len(args) > 2 or args[1:] not in ([], ["--build"], ["--check"]):
        sys.exit(__doc__)
    try:
        c = check(json.loads(Path(args[0]).read_text()))
        if args[1:] != ["--check"]:
            write(c, args[1:] == ["--build"])
    except (OSError, ValueError, Wrong) as exc:
        sys.exit(f"Nothing was written. {exc}")
    except subprocess.CalledProcessError:
        sys.exit("Nothing was written. The app did not build.")
    if args[1:] == ["--check"]:
        return print("The settings are fine. Nothing was written.")
    print(f"Wrote {c['output_dir']}. Nothing is active. Next: read COMMANDS.md there.")
    if args[1:] != ["--build"]:
        print("Orca Skydive Voice.app was not built; use --build.")


if __name__ == "__main__":
    main(sys.argv[1:])
