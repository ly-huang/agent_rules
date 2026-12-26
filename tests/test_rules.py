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
        for folder in ("rules", "scripts", "docs", "proposals", "lessons"):
            shutil.copytree(SOURCE / folder, self.root / folder,
                            ignore=shutil.ignore_patterns("__pycache__") if folder in ("rules", "scripts", "docs")
                            else lambda d, names: set(names) - {"TEMPLATE.md"})
        for file in (".gitignore", "AGENTS.md", "install.py"):
            shutil.copyfile(SOURCE / file, self.root / file)
        self.git("init", "-b", "main")
        self.git("add", ".")
        self.commit("test")

    def commit(self, message):
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", message)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, env=self.env, text=True)

    def cli(self, *args, fails=False):
        p = subprocess.run([sys.executable, "-B", "scripts/rules.py", *args],
                           cwd=self.root, env=self.env, text=True, capture_output=True)
        self.assertNotIn("Traceback", p.stderr)
        self.assertEqual(bool(p.returncode), fails, p.stderr)
        return p.stdout.strip()

    def test_preview_and_approval(self):
        self.assertIn("Codex Global Development Guidelines", self.cli("preview"))
        self.cli("publish", fails=True)
        self.assertFalse(self.home.exists())
        self.cli("publish", "--approved")
        self.assertNotIn(str(self.root.resolve()), self.target.read_text())
        self.assertIn(str(self.root.resolve()), (self.home / "agent_rules/config.json").read_text())

    def test_restore_and_idempotence(self):
        self.home.mkdir()
        self.target.write_bytes(b"original")
        preview = self.cli("preview")
        self.assertIn("candidate/AGENTS.md", preview)
        self.assertNotIn("original\n", preview)
        self.cli("publish", "--approved")
        self.assertTrue(self.target.read_bytes().startswith(b"original\n"))
        self.cli("publish", "--approved")
        backup, = (self.home / "agent_rules/backups").glob("*.md")
        self.assertEqual(backup.read_bytes(), b"original")
        self.cli("uninstall", "--approved")
        self.assertEqual(self.target.read_bytes(), b"original")
        backup = self.home / "AGENTS.md.bak-example"
        backup.write_bytes(b"original")
        self.target.write_bytes(b"changed")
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
        self.commit("oops")
        self.cli("publish", "--approved", fails=True)

    def test_deleted_draft_in_history(self):
        self.cli("audit")
        path = self.cli("draft", "lessons", "private")
        self.git("add", "-f", path)
        self.commit("add draft")
        self.git("rm", path)
        self.commit("remove draft")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.cli("audit", fails=True)
        self.cli("publish", "--approved", fails=True)
        self.assertFalse(self.home.exists())

    def test_audit_deleted_content(self):
        self.cli("audit")
        (self.root / "notes").write_text("/home/" + "someone/file")
        self.git("add", "notes")
        self.commit("sample")
        self.git("rm", "notes")
        self.commit("delete")
        self.cli("audit", fails=True)

    def test_audit_dirty_and_secret(self):
        self.cli("audit")
        (self.root / "notes").write_text("-----BEGIN " + "RSA PRIVATE KEY-----")
        self.cli("audit", fails=True)
        self.git("add", "notes")
        self.commit("sample")
        self.cli("audit", fails=True)

    def test_audit_commit_message(self):
        self.cli("audit")
        (self.root / "notes").touch()
        self.git("add", "notes")
        self.commit("token ghp_" + "x" * 20)
        self.cli("audit", fails=True)

    def test_status(self):
        self.assertIn("Not installed", self.cli("status"))
        self.assertFalse(self.home.exists())
        self.cli("publish", "--approved")
        self.assertIn("Up to date", self.cli("status"))
        heading = (self.root / "AGENTS.md").read_text().splitlines()[0]
        version = heading.rsplit("(", 1)[1].rstrip(")")
        self.assertIn(f"Installed: {version}", self.cli("status"))
        self.target.write_bytes(self.target.read_bytes() + b"extra")
        self.assertIn("Up to date", self.cli("status"))
        self.assertTrue(self.target.read_bytes().endswith(b"extra"))
        self.target.write_text("legacy")
        self.cli("status", fails=True)

    def test_stats_and_execution(self):
        self.cli("draft", "proposals", "demo")
        data = (self.root / "AGENTS.md").read_bytes()
        self.assertIn(b"MUST use the command line", data)
        stats = self.cli("stats")
        self.assertIn("Modules: 9", stats)
        self.assertIn("Rules: %d" % data.count(b"\n- "), stats)
        self.assertIn(f"Bytes: {len(data)}", stats)
        self.assertIn("lessons: 0", stats)
        self.assertIn("proposals: 1", stats)
        self.cli("audit")

    def test_drift_and_validation(self):
        entry = self.root / "AGENTS.md"
        original = entry.read_bytes()
        entry.write_text("unexpected")
        self.cli("check", fails=True)
        self.cli("build")
        self.assertEqual(entry.read_bytes(), original)
        module = self.root / "rules/git.md"
        for invalid in ("<<<<<<< demo", "- MUST /Users/" + "example/local",
                        "- MUST repeat\n- MUST repeat", "- Missing level"):
            module.write_text("## Git\n- MUST check\n" + invalid)
            self.cli("build", fails=True)
        self.assertEqual(entry.read_bytes(), original)

    def test_symlink(self):
        self.home.mkdir()
        self.target.symlink_to(self.home / "absent")
        self.cli("publish", "--approved", fails=True)
        self.assertFalse((self.home / "absent").exists())

    def test_exact_approval_and_target_boundaries(self):
        self.cli("publish", "--a", fails=True)
        self.assertFalse(self.home.exists())
        self.home.mkdir()
        backup = self.home / "AGENTS.md.bak-test"
        backup.write_bytes(b"original")
        self.cli("restore", backup.name, "--app", fails=True)
        self.assertFalse(self.target.exists())
        alias = self.home / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        for home in (self.root, self.root / "nested", alias, "relative"):
            self.env["CODEX_HOME"] = str(home)
            self.cli("publish", "--approved", fails=True)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_hidden_worktree_changes(self):
        self.git("update-index", "--assume-unchanged", "AGENTS.md", "rules/git.md")
        module = self.root / "rules/git.md"
        module.write_text(module.read_text() + "- MUST review this local change.\n")
        self.cli("build")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.cli("publish", "--approved", fails=True)
        self.assertFalse(self.home.exists())

    def test_draft_requires_private_destination_and_regular_template(self):
        template = self.root / "lessons/TEMPLATE.md"
        template.unlink()
        template.symlink_to(self.root / "README.md")
        (self.root / "README.md").write_text("unrelated content")
        self.cli("draft", "lessons", "demo", fails=True)
        (self.root / ".gitignore").write_text("")
        self.cli("draft", "proposals", "demo", fails=True)
        for kind in ("lessons", "proposals"):
            self.assertEqual(list((self.root / kind).glob("*-demo.md")), [])

    def test_unmarked_rules_and_whitespace_duplicates(self):
        module = self.root / "rules/git.md"
        for extra in ("  - hidden", "* unmarked", "## Unexpected", "- MUST  CHECK", "- MAY "):
            module.write_text("## Git\n- MUST check\n" + extra)
            self.cli("build", fails=True)

    def test_history_on_merged_branch(self):
        self.git("switch", "-qc", "topic")
        (self.root / "notes").write_text("ghp_" + "x" * 20)
        self.git("add", "notes")
        self.commit("temporary")
        self.git("rm", "notes")
        self.commit("remove")
        self.git("switch", "-q", "main")
        self.cli("audit")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "merge", "--no-ff", "-m", "merge", "topic")
        self.cli("audit", fails=True)

    def test_shallow_history(self):
        (self.root / "notes").touch()
        self.git("add", "notes")
        self.commit("second")
        shallow = self.root.parent / "shallow"
        self.git("clone", "-q", "--no-local", "--depth=1", str(self.root), str(shallow))
        self.root = shallow
        self.assertEqual(self.git("rev-parse", "--is-shallow-repository").strip(), "true")
        self.cli("audit", fails=True)
        self.cli("publish", "--approved", fails=True)

    def test_audit_backup_and_binary(self):
        for name, data in (("AGENTS.md.bak-example", b"private"), ("data", b"binary\0"),
                           ("large", b"x" * (2 * 1024 * 1024 + 1))):
            with self.subTest(name=name):
                self.git("switch", "-qc", "test-" + name, "main")
                (self.root / name).write_bytes(data)
                self.git("add", "-f", name)
                self.commit("fixture")
                self.cli("audit", fails=True)

    def test_workflow_is_part_of_installation_status(self):
        self.cli("publish", "--approved")
        guide = self.root / "docs/WORKFLOW.md"
        guide.write_text(guide.read_text() + "New guide line.\n")
        self.assertIn("Content differs", self.cli("status"))
        self.assertIn("+New guide line.", self.cli("preview"))
