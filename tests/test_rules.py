import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "rules-repo"
        self.home = Path(tmp.name) / "codex"
        self.target = self.home / "AGENTS.md"
        self.root.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(CODEX_HOME=str(self.home), GIT_CONFIG_GLOBAL=os.devnull)
        for folder in ("rules", "scripts", "proposals", "lessons"):
            shutil.copytree(SOURCE / folder, self.root / folder,
                            ignore=shutil.ignore_patterns("__pycache__") if folder in ("rules", "scripts")
                            else lambda d, names: set(names) - {"TEMPLATE.md"})
        for file in (".gitignore", "AGENTS.md"):
            shutil.copyfile(SOURCE / file, self.root / file)
        self.git("init", "-b", "main")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "test")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, env=self.env, text=True)

    def cli(self, *args, fails=False):
        p = subprocess.run([sys.executable, "-B", "scripts/rules.py", *args],
                           cwd=self.root, env=self.env, text=True, capture_output=True)
        self.assertEqual(bool(p.returncode), fails, p.stderr)
        return p.stdout.strip()

    def test_preview_and_approval(self):
        self.assertIn("开发规范", self.cli("preview"))
        self.cli("publish", fails=True)
        self.assertFalse(self.home.exists())
        self.cli("publish", "--approved")
        self.assertIn(str(self.root.resolve()), self.target.read_text())

    def test_restore_and_idempotence(self):
        self.home.mkdir()
        self.target.write_bytes(b"original")
        self.cli("publish", "--approved")
        self.cli("publish", "--approved")
        backup, = self.home.glob("AGENTS.md.bak-*")
        self.cli("restore", backup.name, "--approved")
        self.assertEqual(self.target.read_bytes(), b"original")
        self.cli("restore", "../AGENTS.md.bak-bad", "--approved", fails=True)

    def test_branch_and_dirty_tree(self):
        self.git("switch", "-qc", "candidate/demo")
        self.cli("publish", "--approved", fails=True)
        self.git("switch", "-q", "main")
        (self.root / "other").touch()
        self.cli("publish", "--approved", fails=True)
        self.assertFalse(self.home.exists())

    def test_local_only(self):
        for kind in ("lessons", "proposals"):
            path = Path(self.cli("draft", kind, "demo"))
            self.assertTrue(path.exists())
            self.cli("draft", kind, "demo", fails=True)
            self.cli("draft", kind, "../escape", fails=True)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.git("add", "-f", str(path))
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "oops")
        self.cli("publish", "--approved", fails=True)

    def test_drift_and_validation(self):
        entry = self.root / "AGENTS.md"
        original = entry.read_bytes()
        entry.write_text("unexpected")
        self.cli("check", fails=True)
        self.cli("build")
        self.assertEqual(entry.read_bytes(), original)
        module = self.root / "rules/git.md"
        for invalid in ("<<<<<<< demo", "- /Users/example/local", "- 重复\n- 重复"):
            module.write_text("## Git\n- 内容\n" + invalid)
            self.cli("build", fails=True)
        self.assertEqual(entry.read_bytes(), original)

    def test_symlink(self):
        self.home.mkdir()
        self.target.symlink_to(self.home / "absent")
        self.cli("publish", "--approved", fails=True)
        self.assertFalse((self.home / "absent").exists())
