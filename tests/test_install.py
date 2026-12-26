import base64
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import zipfile

import install

ROOT = Path(__file__).resolve().parents[1]


class GithubAccess(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, AGENT_RULES_GITHUB_TOKEN="", GH_DEBUG="api")
        env.start()
        self.addCleanup(env.stop)
        for name, target in (("which", "shutil.which"), ("run", "subprocess.run"),
                             ("https", "install.api")):
            mock = patch(target)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        self.which.return_value = "/bin/gh"
        self.output = io.StringIO()
        redirect = redirect_stdout(self.output)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def test_explicit_token_wins(self):
        os.environ["AGENT_RULES_GITHUB_TOKEN"] = "fixture-only"
        install.github_api()("/commits/main")
        self.https.assert_called_once_with("/commits/main", "fixture-only")
        self.which.assert_not_called()
        self.run.assert_not_called()
        self.assertNotIn("fixture-only", self.output.getvalue())

    def test_cli_uses_github_com_without_exporting_credentials(self):
        self.run.return_value = subprocess.CompletedProcess([], 0, b'HTTP/2.0 200 OK\r\nX: y\r\n\r\n{"a":1}')
        self.assertEqual(install.github_api()("/commits/main"), {"a": 1})
        args, kwargs = self.run.call_args
        self.assertEqual(args[0], ["/bin/gh", "api", "--hostname", "github.com", "--include",
                                  "repos/" + install.REPO + "/commits/main"])
        self.assertNotIn("GH_DEBUG", kwargs["env"])
        self.assertEqual(kwargs["env"]["GH_PROMPT_DISABLED"], "1")
        self.https.assert_not_called()

    def test_missing_cli(self):
        self.which.return_value = None
        install.github_api()("/commits/main")
        self.run.assert_not_called()
        self.https.assert_called_once_with("/commits/main")

    def test_login_required_falls_back_once(self):
        self.run.return_value = subprocess.CompletedProcess([], 4, b"")
        fetch = install.github_api()
        fetch("/releases/latest")
        fetch("/commits/v0.0.2")
        self.run.assert_called_once()
        self.assertEqual(self.https.call_count, 2)

    def test_cli_errors_do_not_retry_anonymously(self):
        for code, message in [(404, "No matching stable"), (403, "rate limited"),
                              (429, "rate limited"), (500, "request failed")]:
            self.run.return_value = subprocess.CompletedProcess([], 1, f"HTTP/2 {code}\n\n{{}}".encode())
            with self.assertRaisesRegex(ValueError, message):
                install.remote("stable")
        self.run.side_effect = subprocess.TimeoutExpired("gh", 15)
        with self.assertRaisesRegex(ValueError, "timed out"):
            install.remote("main")
        self.https.assert_not_called()

    @patch("install.time.sleep")
    def test_retry_only_one_pre_response_eof(self, sleep):
        eof = subprocess.CompletedProcess([], 1, b"", b"private: EOF\n")
        success = subprocess.CompletedProcess([], 0, b"HTTP/2 200\n\n{}")
        self.run.side_effect = [eof, success, eof, eof]
        fetch = install.github_api()
        self.assertEqual(fetch("/releases/latest"), {})
        self.assertEqual(self.run.call_args_list[0], self.run.call_args_list[1])
        with self.assertRaisesRegex(ValueError, "closed twice"):
            fetch("/commits/v0.0.2")
        self.assertEqual(self.run.call_count, 4)
        self.assertEqual(sleep.call_count, 2)
        self.assertNotIn("private", self.output.getvalue())
        self.https.assert_not_called()

    def test_no_mid_download_fallback(self):
        self.run.side_effect = [subprocess.CompletedProcess([], 0, b"HTTP/2 200\n\n{}"),
                                subprocess.CompletedProcess([], 4, b"")]
        fetch = install.github_api()
        fetch("/releases/latest")
        with self.assertRaisesRegex(ValueError, "request failed"):
            fetch("/commits/v0.0.2")
        self.https.assert_not_called()


class Standalone(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.home = self.tmp / "codex"
        self.target = self.home / "AGENTS.md"
        self.root = self.home / "agent_rules"
        self.tool = self.root / "scripts/install.py"
        self.config = self.root / "config.json"
        cli = patch("shutil.which", return_value=None)
        cli.start()
        self.addCleanup(cli.stop)
        env = patch.dict(os.environ, CODEX_HOME=str(self.home), AGENT_RULES_GITHUB_TOKEN="")
        env.start()
        self.addCleanup(env.stop)
        self.source = self.tmp / "source"
        for name in install.FILES:
            path = self.source / name
            path.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / name, path)
        # Version transitions use a fixed fixture independent of the repository release.
        rules = self.source / "AGENTS.md"
        title = b"# Codex Global Development Guidelines (0.0.2)\n"
        rules.write_bytes(install.TITLE.sub(title, rules.read_bytes(), count=1))
        self.archive = self.bundle("first.zip")
        self.initial = ("install", "--source", self.archive, "--approved")

    def bundle(self, name):
        path = self.tmp / name
        with redirect_stdout(io.StringIO()):
            install.package(self.source, path)
        return str(path)

    def run_tool(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            install.main(list(args))
        return out.getvalue()

    def test_without_git_or_repository(self):
        self.assertIn("Preview only", self.run_tool(*self.initial[:-1]))
        self.assertFalse(self.home.exists())
        self.run_tool(*self.initial)
        shutil.rmtree(self.source)
        Path(self.archive).unlink()
        def isolated(*args):
            return subprocess.check_output([sys.executable, "-I", str(self.tool), *args],
                                           cwd=self.tmp, env=dict(os.environ, PATH=""), text=True)
        self.assertIn("verified", isolated("doctor"))
        self.assertIn("Learning", isolated("guide"))
        self.assertIn("disabled", isolated("auto"))
        draft = Path(isolated("draft", "lessons", "demo").strip())
        self.assertEqual(draft.read_bytes(), (ROOT / "lessons/TEMPLATE.md").read_bytes())
        self.assertEqual(draft.stat().st_mode & 0o077, 0)
        isolated("uninstall", "--approved")
        self.assertFalse(self.target.exists())
        self.assertTrue(draft.exists())

    def test_personal_content_and_rollback(self):
        self.home.mkdir()
        original = b"personal\r\nno final newline"
        self.target.write_bytes(original)
        self.run_tool(*self.initial)
        first = self.target.read_bytes()
        self.assertTrue(first.startswith(original + b"\n"))
        self.assertNotIn(str(ROOT).encode(), first)
        self.run_tool("sync", "--approved")
        self.assertEqual(len(list((self.root / "backups").iterdir())), 1)
        suffix = b"\n# Other\r\n"
        self.target.write_bytes(first + suffix)
        path = self.source / "AGENTS.md"
        path.write_text(path.read_text().replace("0.0.2", "0.0.3"))
        second = self.bundle("second.zip")
        self.run_tool("sync", "--source", second, "--approved")
        self.assertIn(b"0.0.3", self.target.read_bytes())
        self.assertTrue(self.target.read_bytes().endswith(suffix))
        self.run_tool("rollback", "--approved")
        self.assertEqual(self.target.read_bytes(), first + suffix)
        self.run_tool("uninstall", "--approved")
        self.assertEqual(self.target.read_bytes(), original + suffix)

    def test_conflicts(self):
        self.run_tool(*self.initial)
        original = self.target.read_bytes()
        for changed in (original.replace(b"MUST", b"may"), original[:-5],
                        original + install.BEGIN, b"missing"):
            self.target.write_bytes(changed)
            for action in ("sync", "uninstall"):
                with self.assertRaises(ValueError):
                    self.run_tool(action, "--approved")
                self.assertEqual(self.target.read_bytes(), changed)

    def test_failure_restores_content(self):
        self.run_tool(*self.initial)
        original, config = self.target.read_bytes(), self.config.read_bytes()
        path = self.source / "AGENTS.md"
        path.write_text(path.read_text() + "- MUST test.\n")
        second = self.bundle("new.zip")
        write = install.write
        def fail(path, data):
            if path == self.config and data != config:
                raise OSError("simulated config error")
            write(path, data)
        with patch.object(install, "write", fail), self.assertRaises(OSError):
            self.run_tool("sync", "--source", second, "--approved")
        self.assertEqual(self.target.read_bytes(), original)
        self.assertEqual(self.config.read_bytes(), config)
        self.assertIn("verified", self.run_tool("doctor"))

    def test_unsafe_archive_and_checksum(self):
        with zipfile.ZipFile(self.archive, "a") as z:
            z.writestr("../escape", b"bad")
        with self.assertRaises(ValueError):
            self.run_tool(*self.initial)
        self.assertFalse((self.tmp / "escape").exists())
        with zipfile.ZipFile(self.archive, "w") as z:
            for name in install.FILES:
                z.writestr(name, (ROOT / name).read_bytes())
            z.writestr("manifest.json", b"{}")
        with self.assertRaisesRegex(ValueError, "integrity"):
            self.run_tool(*self.initial)
        self.assertFalse(self.home.exists())

    def test_cache_and_override(self):
        self.run_tool(*self.initial)
        override = self.home / "AGENTS.override.md"
        override.write_text("override")
        with self.assertRaisesRegex(ValueError, "override"):
            self.run_tool("doctor")
        override.unlink()
        cache, = (self.root / "versions").iterdir()
        cache.write_bytes(b"invalid")
        with self.assertRaisesRegex(ValueError, "damaged"):
            self.run_tool("sync", "--approved")

    def test_remote_and_auto(self):
        version = "0.0.2"
        def simulate(endpoint):
            self.assertFalse(endpoint.startswith("/releases/"))
            if endpoint.startswith("/commits/"):
                return dict(sha=version[-1] * 40)
            name, revision = endpoint[len("/contents/"):].split("?ref=")
            self.assertEqual(revision, version[-1] * 40)
            data = (self.source / name).read_bytes().replace(b"0.0.2", version.encode())
            oid = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
            return dict(type="file", path=name, encoding="base64", size=len(data),
                        sha=oid, content=base64.b64encode(data).decode())
        with patch.object(install, "api", side_effect=simulate):
            self.assertIn("Preview", self.run_tool("install", "--source", "main"))
            with self.assertRaisesRegex(ValueError, "Revision changed"):
                self.run_tool("install", "--expect", "0" * 40, "--approved")
            self.run_tool("install", "--source", "github", "--enable-auto", "--approved")
            self.assertEqual(json.loads(self.config.read_bytes())["source"], "main")
            version = "0.0.3"
            self.assertIn("24 hours", self.run_tool("auto"))
            checked = json.loads(self.config.read_bytes())["checked"]
            with patch.object(install.time, "time", return_value=checked + 90000):
                self.run_tool("auto")
            self.assertIn(b"0.0.3", self.target.read_bytes())
            self.run_tool("pause", "--approved")
            self.assertIn("disabled", self.run_tool("auto"))

    def test_default_main_without_releases(self):
        files = {name: (self.source / name).read_bytes() for name in install.FILES}
        with patch.object(install, "remote", return_value=(files, "a" * 40)) as fetch:
            self.assertIn("Source: main", self.run_tool("install"))
            fetch.assert_called_once_with("main", None)
            self.assertFalse(self.home.exists())
            self.run_tool("install", "--approved")
            state = json.loads(self.config.read_bytes())
            self.assertEqual(state["source"], "main")
            self.assertTrue(state["auto"])
            self.run_tool("sync")
            fetch.assert_called_with("main", None)

    def test_pinned_install_and_saved_stable(self):
        files = {name: (self.source / name).read_bytes() for name in install.FILES}
        with patch.object(install, "remote", return_value=(files, "b" * 40)) as fetch:
            self.run_tool("--source", "github", "--version", "0.0.2")
            fetch.assert_called_with("stable", "0.0.2")
            self.run_tool("install", "--version", "0.0.2", "--approved")
            fetch.assert_called_with("stable", "0.0.2")
            self.assertFalse(json.loads(self.config.read_bytes())["auto"])
            self.run_tool("sync")
            fetch.assert_called_with("stable", None)
            with self.assertRaisesRegex(ValueError, "stable only"):
                self.run_tool("sync", "--source", "main", "--version", "0.0.2")

    def test_auto_opt_out_and_channel_switch(self):
        files = {name: (self.source / name).read_bytes() for name in install.FILES}
        with patch.object(install, "remote", return_value=(files, "a" * 40)):
            self.assertIn("Auto: True", self.run_tool("install"))
            self.assertIn("Auto: False", self.run_tool("install", "--disable-auto"))
            self.run_tool("install", "--disable-auto", "--approved")
            self.run_tool("sync", "--approved")
            self.assertIn("disabled", self.run_tool("auto"))
            self.run_tool("sync", "--enable-auto", "--approved")
            self.assertIn("24 hours", self.run_tool("auto"))
            self.run_tool("sync", "--source", "stable", "--approved")
            self.assertIn("disabled", self.run_tool("auto"))

    def test_no_stable_fallback(self):
        error = urllib.error.HTTPError("fixture", 404, "missing", {}, None)
        with patch.object(install, "api", side_effect=error) as fetch:
            with self.assertRaisesRegex(ValueError, "No matching stable"):
                self.run_tool("install", "--source", "stable", "--approved")
            fetch.assert_called_once_with("/releases/latest")
        self.assertFalse(self.home.exists())

    def test_network_failure_keeps_install(self):
        self.run_tool(*self.initial)
        original, config = self.target.read_bytes(), self.config.read_bytes()
        with patch.object(install, "api", side_effect=OSError("offline")), self.assertRaises(OSError):
            self.run_tool("sync", "--source", "main", "--approved")
        self.assertEqual(self.target.read_bytes(), original)
        self.assertEqual(self.config.read_bytes(), config)

    def test_local_reads_only_main_and_syncs_when_due(self):
        def git(*args):
            return subprocess.check_output(["git", "-c", "user.name=Test", "-c",
                                            "user.email=test@example.invalid", *args], cwd=self.source)
        git("init", "-q", "-b", "main")
        git("add", ".")
        git("commit", "-qm", "initial")
        git("switch", "-qc", "candidate")
        path = self.source / "AGENTS.md"
        path.write_text(path.read_text() + "- MUST test reviewed changes.\n")
        git("commit", "-qam", "candidate")
        self.run_tool("install", "--source", "local", "--repo", str(self.source), "--approved")
        self.assertNotIn(b"test reviewed changes", self.target.read_bytes())
        git("switch", "-q", "main")
        git("merge", "--ff-only", "candidate")
        with patch.object(install.time, "time", return_value=install.time.time() + 90000):
            self.run_tool("auto")
        self.assertIn(b"test reviewed changes", self.target.read_bytes())
        original = self.target.read_bytes()
        self.source.rename(self.tmp / "renamed")
        shutil.copyfile(self.archive, self.source)
        with patch.object(install.time, "time", return_value=install.time.time() + 180000):
            with self.assertRaisesRegex(ValueError, "changed type"):
                self.run_tool("auto")
        self.assertEqual(self.target.read_bytes(), original)
        self.run_tool("rollback", "--approved")
        self.assertNotIn(b"test reviewed changes", self.target.read_bytes())
        self.assertIn("disabled", self.run_tool("auto"))

    def test_personal_edits_survive_sync(self):
        self.run_tool(*self.initial)
        self.target.write_bytes(b"personal\n" + self.target.read_bytes() + b"\nmore")
        self.run_tool("sync", "--approved")
        self.run_tool("uninstall", "--approved")
        self.assertEqual(self.target.read_bytes(), b"personal\n\nmore")

    def test_reject_link_and_unknown_managed_section(self):
        self.home.mkdir()
        self.target.symlink_to(self.tmp / "missing")
        with self.assertRaises(ValueError):
            self.run_tool(*self.initial)
        self.target.unlink()
        for content in (install.BEGIN, b"# Codex Global Development Guidelines (0.0.1)"):
            self.target.write_bytes(content)
            with self.assertRaises(ValueError):
                self.run_tool(*self.initial)
            self.assertEqual(self.target.read_bytes(), content)

    def test_invalid_remote_blob(self):
        with patch.object(install, "api", side_effect=[
                {"sha": "a" * 40},
                dict(path="AGENTS.md", type="file", encoding="base64",
                     content="WA==", sha="0" * 40, size=1)]):
            with self.assertRaisesRegex(ValueError, "blob mismatch"):
                self.run_tool("--source", "main", "--approved")
        self.assertFalse(self.home.exists())

    def test_preview_excludes_private_text_and_shows_guide_changes(self):
        self.home.mkdir()
        self.target.write_bytes(b"personal-only")
        preview = self.run_tool(*self.initial[:-1])
        self.assertNotIn("personal-only", preview)
        self.assertIn("candidate/AGENTS.md", preview)
        self.run_tool(*self.initial)
        self.target.write_bytes(self.target.read_bytes() + b"\nprivate-last-line")
        guide = self.source / "docs/WORKFLOW.md"
        guide.write_text(guide.read_text() + "Updated instructions.\n")
        before = self.target.read_bytes(), self.config.read_bytes()
        preview = self.run_tool("sync", "--source", self.bundle("guide.zip"))
        self.assertIn("+Updated instructions.", preview)
        self.assertNotIn("personal-only", preview)
        self.assertNotIn("private-last-line", preview)
        self.assertNotIn("candidate/AGENTS.md", preview)
        self.assertEqual(before, (self.target.read_bytes(), self.config.read_bytes()))

    def test_reproducible_archives(self):
        with patch.object(install.time, "time", return_value=install.time.time() + 86400):
            second = self.bundle("again.zip")
        self.assertEqual(Path(self.archive).read_bytes(), Path(second).read_bytes())

    def test_update_lock_prevents_partial_install(self):
        self.root.mkdir(parents=True)
        guard = self.root / "update.lock"
        guard.touch()
        with self.assertRaises(FileExistsError):
            self.run_tool(*self.initial)
        self.assertTrue(guard.exists())
        self.assertFalse(self.tool.exists())
        self.assertFalse(self.config.exists())
        self.assertFalse(self.target.exists())

    def test_automatic_downgrade_and_retag(self):
        files = {name: (self.source / name).read_bytes() for name in install.FILES}
        with patch.object(install, "source_files", return_value=(files, "1"*40)):
            self.run_tool("install", "--source", "stable", "--approved")
        snapshot = self.target.read_bytes(), self.config.read_bytes()
        with patch.object(install.time, "time", return_value=install.time.time() + 90000):
            with patch.object(install, "source_files", return_value=(files, "2"*40)):
                with self.assertRaisesRegex(ValueError, "tag changed"):
                    self.run_tool("auto")
                files["AGENTS.md"] = files["AGENTS.md"].replace(b"0.0.2", b"0.0.1")
                with self.assertRaisesRegex(ValueError, "downgrade"):
                    self.run_tool("auto")
        self.assertEqual(snapshot, (self.target.read_bytes(), self.config.read_bytes()))

    def test_package_rejects_linked_directory(self):
        docs = self.source / "docs"
        docs.rename(self.tmp / "other")
        docs.symlink_to(self.tmp / "other", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "linked parent"):
            self.bundle("linked.zip")
        self.assertFalse((self.tmp / "linked.zip").exists())

    def test_stable_release_selection(self):
        files = {name: (self.source / name).read_bytes() for name in install.FILES}
        def stable(endpoint):
            if endpoint.startswith("/releases/"):
                return dict(tag_name="v0.0.2", draft=False, prerelease=False)
            if endpoint == "/commits/v0.0.2":
                return dict(sha="b" * 40)
            name, revision = endpoint[len("/contents/"):].split("?ref=")
            self.assertEqual(revision, "b" * 40)
            data = files[name]
            oid = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
            return dict(type="file", path=name, encoding="base64", size=len(data),
                        sha=oid, content=base64.b64encode(data).decode())
        with patch.object(install, "api", side_effect=stable) as api:
            self.assertIn("Source: stable | Auto: True", self.run_tool("install", "--source", "stable"))
            api.assert_any_call("/releases/latest")
            self.assertIn("Source: stable | Auto: False", self.run_tool("install", "--version", "0.0.2"))
            api.assert_any_call("/releases/tags/v0.0.2")
