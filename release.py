#!/usr/bin/python3 -I
"""release.py          audit the files that would be released, and print what is wrong
release.py --pack   also write dist/freefall-for-orca-VERSION.tar.gz and its SHA-256 list. Publishes nothing.

Only files named in FILES can be released. The archive is the same, byte for byte, whenever the files are.
"""
import getpass
import gzip
import hashlib
import io
import json
import os
import pwd
import re
import socket
import sys
import tarfile
from pathlib import Path

VERSION = "0.4.2-rc1"
FILES = """.gitignore LICENSE LICENSE-Freefall NOTICE.md PRIVACY.md README.md README.ko.md STATUS.md config.example.json configure.py release.py run-tests.sh
bot/COMMANDS.template.md bot/settings.template.json
plugin/.gitignore plugin/orca-plugin.json plugin/tsconfig.json
plugin/src/config.ts plugin/src/panel.check.ts plugin/src/panel.test.tsx plugin/src/panel.tsx plugin/src/protocol.ts plugin/src/voice.test.ts plugin/src/voice.ts plugin/src/worker.ts
tests/claude_offline.py tests/live_fixture.py tests/test_configure.py tests/test_guard.py tests/test_release.py tests/test_voice.py
voice/build.sh voice/app/Ears.swift voice/app/FreefallVoice.swift voice/app/Utterance.swift voice/engine/orca_voice.py""".split()
LOCAL = {"config.json", ".DS_Store"}          # may lie here; never released
LOCAL_DIRS = {".orca", ".git", "dist", "__pycache__"}
FREEFALL_LICENSE = "88609e5af51d7179633b2f967375596b4d99dc9f3c58d713d3be57b23ba9d9ad"
BAD = {
    "a home folder path": r"/(?:Users|home)/[A-Za-z0-9_][\w.-]*",
    "an email address": r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}",
    "a key or token": r"\b(?:sk-[\w-]{16,}|gh[pousr]_\w{20,}|github_pat_\w+|AKIA[0-9A-Z]{16}|xox[abprs]-[\w-]{10,}|AIza[\w-]{30,}|eyJ[\w-]{10,}\.[\w-]{10,})",
    "a private key": r"-----BEGIN [A-Z ]*PRIVATE KEY",
    "a chat or session ID": r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
}


def private_words():
    """This Mac's user, full name, home folder and host name, looked up now so that they are never written here."""
    me = pwd.getpwuid(os.getuid())
    words = {getpass.getuser(), me.pw_dir, me.pw_gecos.split(",")[0], socket.gethostname().split(".")[0]}
    return {w for w in words if len(w) > 3}


def audit(root, words):
    wrong = []
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root)
        if LOCAL_DIRS & set(name.parts) or str(name) in LOCAL or name.name == ".DS_Store":
            continue
        if path.is_symlink():
            wrong.append(f"{name}: is a link")
        elif path.is_file() and str(name) not in FILES:
            wrong.append(f"{name}: is not on the release list")
    for name in FILES:
        path = root / name
        if path.is_symlink() or not path.is_file():
            wrong.append(f"{name}: is missing")
            continue
        data = path.read_bytes()
        try:
            text = data.decode()
        except UnicodeDecodeError:
            text = "\0"
        if "\0" in text or len(data) > 200_000:
            wrong.append(f"{name}: is not a small text file")
            continue
        if name == "LICENSE":       # names its copyright holder on purpose, on that one line only
            text = re.sub(r"^Copyright \(c\) \d{4} [\w-]+$", "", text, count=1, flags=re.M)
        if name in ("README.md", "README.ko.md"):      # this repository's own address, for `git clone`
            text = re.sub(r"https://github\.com/[\w-]+/orca-skydive\.git\b", "", text)
        wrong += [f"{name}: contains {what}" for what, rule in BAD.items() if re.search(rule, text)]
        wrong += [f"{name}: contains this Mac's user, home folder or host name" for w in words if w.lower() in text.lower()][:1]
    license_ = root / "LICENSE-Freefall"
    if license_.is_file() and hashlib.sha256(license_.read_bytes()).hexdigest() != FREEFALL_LICENSE:
        wrong.append("LICENSE-Freefall: is not Freefall's license, word for word")
    manifest = root / "plugin/orca-plugin.json"
    if manifest.is_file() and json.loads(manifest.read_text())["version"] != VERSION.split("-")[0]:
        wrong.append("plugin/orca-plugin.json: has another version")
    return wrong


def pack(root, dist):
    folder = f"freefall-for-orca-{VERSION}"
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name in sorted(FILES):
            data = (root / name).read_bytes()
            info = tarfile.TarInfo(f"{folder}/{name}")
            info.size, info.mode = len(data), 0o755 if data.startswith(b"#!") else 0o644      # no owner, no dates
            tar.addfile(info, io.BytesIO(data))
    data = gzip.compress(raw.getvalue(), 9, mtime=0)
    dist.mkdir(exist_ok=True)
    (dist / f"{folder}.tar.gz").write_bytes(data)
    rows = [f"{hashlib.sha256(data).hexdigest()}  {folder}.tar.gz"] + [f"{hashlib.sha256((root / n).read_bytes()).hexdigest()}  {folder}/{n}" for n in sorted(FILES)]
    (dist / f"{folder}.SHA256SUMS").write_text("\n".join(rows) + "\n")
    return rows[0]


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    if sys.argv[1:] not in ([], ["--pack"]):
        sys.exit(__doc__)
    found = audit(here, private_words())
    if found:
        sys.exit("\n".join(found + ["Nothing was packed."]))
    print(f"Audit passed: {len(FILES)} text files.")
    if sys.argv[1:]:
        print(pack(here, here / "dist"))
    print("Nothing was published.")
