"""Run: /usr/bin/python3 -B tests/test_release.py   (offline; works on temporary copies)"""
import runpy
import shutil
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
R = runpy.run_path(str(ROOT / "release.py"), run_name="release")


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="ffr-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        for name in R["FILES"]:
            (self.dir / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, self.dir / name)

    def audit(self):
        return "\n".join(R["audit"](self.dir, {"".join(["jdoe", "-mac"])}))

    def test_the_real_files_pass(self):
        self.assertEqual(R["audit"](ROOT, R["private_words"]()), [])
        self.assertEqual(self.audit(), "")

    def test_notices_what_must_not_be_released(self):
        readme = (self.dir / "README.md").read_text()
        join = "".join          # built here, so that this file itself passes the audit
        for planted, what in ((join(["/Us", "ers/someone/x"]), "home folder"), (join(["a.b", "@", "mail.example"]), "email"), (join(["sk", "-", "a1b2" * 6]), "key or token"),
                              (join(["gh", "p_", "a1b2" * 6]), "key or token"), (join(["-----BEGIN RSA ", "PRIVATE KEY"]), "private key"),
                              (join(["0123abcd-", "0123-0123-0123-", "0123456789ab"]), "session ID"), (join(["JDoe", "-Mac"]), "host name")):
            (self.dir / "README.md").write_text(readme + planted)
            self.assertIn("README.md: contains", self.audit(), planted)
            self.assertIn(what, self.audit())
        (self.dir / "README.md").write_bytes(b"\xcf\xfa\xed\xfe\0")
        self.assertIn("not a small text file", self.audit())

    def test_only_the_repository_address_may_name_its_owner_in_the_readme(self):
        name, path = "".join(["jdoe", "-mac"]), self.dir / "README.md"
        path.write_text(f"git clone https://github.com/{name}/orca-skydive.git\n")
        self.assertEqual(self.audit(), "")
        path.write_text(f"https://github.com/{name}/another.git\n")
        self.assertIn("README.md: contains", self.audit())
        (self.dir / "STATUS.md").write_text(f"https://github.com/{name}/orca-skydive.git\n")
        self.assertIn("STATUS.md: contains", self.audit())

    def test_only_the_copyright_line_may_name_a_person(self):
        name, path = "".join(["jdoe", "-mac"]), self.dir / "LICENSE"
        path.write_text(f"MIT License\n\nCopyright (c) 2026 {name}\n")
        self.assertEqual(self.audit(), "")
        path.write_text(f"MIT License\n\nCopyright (c) 2026 {name}\n\n{name}\n")
        self.assertIn("LICENSE: contains", self.audit())
        (self.dir / "README.md").write_text(f"Copyright (c) 2026 {name}\n")
        self.assertIn("README.md: contains", self.audit())

    def test_notices_extra_missing_linked_and_changed_files(self):
        (self.dir / "voice/session.log").write_text("x")
        self.assertIn("voice/session.log: is not on the release list", self.audit())
        (self.dir / "INVENTORY.md").write_text("private note")
        self.assertIn("INVENTORY.md: is not on the release list", self.audit())
        (self.dir / "link").symlink_to("/etc/hosts")
        self.assertIn("link: is a link", self.audit())
        (self.dir / "NOTICE.md").unlink()
        self.assertIn("NOTICE.md: is missing", self.audit())
        (self.dir / "LICENSE-Freefall").write_text("MIT")
        self.assertIn("word for word", self.audit())

    def test_archive_is_repeatable_and_has_only_the_listed_files(self):
        a, b = (R["pack"](ROOT, self.dir / d) for d in ("a", "b"))
        self.assertEqual(a, b)
        with tarfile.open(next((self.dir / "a").glob("*.tar.gz"))) as tar:
            members = tar.getmembers()
        self.assertEqual(sorted(m.name.split("/", 1)[1] for m in members), sorted(R["FILES"]))
        self.assertTrue(all(m.isfile() and not m.uname and m.uid == 0 and m.mtime == 0 for m in members))


if __name__ == "__main__":
    unittest.main()
