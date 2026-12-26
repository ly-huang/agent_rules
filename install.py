"""Standalone Codex rules installer. Python 3.9+, standard library only."""
import argparse
import base64
import difflib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error
import zipfile
from contextlib import contextmanager
from urllib.parse import quote

REPO = "ly-huang/agent_rules"
API = "https://api.github.com/repos/" + REPO
FILES = ("AGENTS.md", "lessons/TEMPLATE.md", "proposals/TEMPLATE.md", "docs/WORKFLOW.md")
BEGIN = b"<!-- AGENT_RULES:BEGIN -->"
END = b"<!-- AGENT_RULES:END -->"
LIMIT = 128 * 1024
VERSION = r"\d+\.\d+\.\d+"
TITLE = re.compile(rb"^# Codex Global Development Guidelines \((" + VERSION.encode() + rb")\)\n")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    require(not path.is_symlink() and path.is_file(), f"Expected regular file: {path.name}")
    return path.read_bytes()


def write(path, data):
    require(not path.is_symlink(), f"Refusing link: {path.name}")
    if path.exists() and read(path) == data:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def encode(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode()


def validate(files):
    require(set(files) == set(FILES), "Unexpected package contents")
    for data in files.values():
        require(0 < len(data) <= LIMIT and b"\0" not in data, "Invalid text file")
        data.decode("utf-8")
    rules = files["AGENTS.md"]
    match = TITLE.match(rules)
    require(match and b"AGENT_RULES:" not in rules and b"\n- MUST " in rules, "Invalid rules")
    return match.group(1).decode()


def manifest(files):
    return {"version": validate(files), "sha256": {k: digest(v) for k, v in files.items()}}


def working_files(root):
    for name in FILES:
        require(not (root / name).parent.is_symlink(), f"Refusing linked parent for {name}")
    return {name: read(root / name) for name in FILES}


def package(root, destination):
    files = working_files(root)
    files["manifest.json"] = encode(manifest(files))
    with zipfile.ZipFile(destination, "x") as archive:
        # Fixed metadata and stored bytes make identical inputs reproducible.
        for name, data in files.items():
            archive.writestr(zipfile.ZipInfo(name), data)
    print("Archive SHA-256", digest(read(destination)))


def offline(path):
    require(not path.is_symlink() and path.stat().st_size <= 8 * LIMIT, "Invalid archive")
    raw = read(path)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        require(sorted(archive.namelist()) == sorted((*FILES, "manifest.json")), "Unexpected archive entries")
        require(all(item.file_size <= LIMIT for item in archive.infolist()), "Oversized archive entry")
        files = {name: archive.read(name) for name in FILES}
        expected = json.loads(archive.read("manifest.json"))
    require(expected == manifest(files), "Archive integrity check failed")
    return files, digest(raw)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Refusing GitHub API redirect")


RATE_LIMIT = "GitHub access denied or rate limited. Retry later or use a reviewed ZIP."


def api(endpoint, token=None):
    request = urllib.request.Request(API + endpoint, headers={"User-Agent": "agent-rules-installer"})
    if token:
        request.add_unredirected_header("Authorization", "Bearer " + token)
    try:
        response = urllib.request.build_opener(NoRedirect).open(request, timeout=15)
    except urllib.error.HTTPError as error:
        if error.code in (403, 429):
            raise ValueError(RATE_LIMIT) from error
        raise
    with response:
        require(response.geturl().startswith(API + "/"), "Unexpected GitHub response URL")
        data = response.read(4 * LIMIT + 1)
        require(len(data) <= 4 * LIMIT, "Oversized GitHub response")
        return json.loads(data)


def gh_request(gh, endpoint, env):
    command = [gh, "api", "--hostname", "github.com", "--include", "repos/" + REPO + endpoint]
    for attempt in range(2):
        try:
            result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                                    env=env, timeout=15)
        except subprocess.TimeoutExpired:
            raise ValueError("GitHub CLI request timed out") from None
        # Retry only a connection closed before any HTTP response. Keep stderr private.
        if result.returncode != 1 or result.stdout or not result.stderr.rstrip().endswith(b" EOF"):
            return result
        if attempt:
            raise ValueError("GitHub CLI connection closed twice before a response")
        time.sleep(1)


def gh_response(endpoint, result):
    headers, separator, body = result.stdout.replace(b"\r\n", b"\n").partition(b"\n\n")
    status = re.match(rb"HTTP/\S+ (\d{3})\b", headers)
    code = int(status[1]) if status else None
    if code == 404:
        raise urllib.error.HTTPError(API + endpoint, code, "Not found", {}, None)
    if code in (403, 429):
        raise ValueError(RATE_LIMIT)
    require(result.returncode == 0 and separator and code == 200, "GitHub CLI request failed")
    require(len(body) <= 4 * LIMIT, "Oversized GitHub response")
    return json.loads(body)


def github_api():
    token = os.environ.get("AGENT_RULES_GITHUB_TOKEN")
    if token:
        print("GitHub access: AGENT_RULES_GITHUB_TOKEN")
        return lambda endpoint: api(endpoint, token)

    # Ignore relative PATH entries when running automatic checks in other projects.
    paths = [p for p in os.get_exec_path() if os.path.isabs(p)]
    gh = shutil.which("gh", path=os.pathsep.join(paths))
    env = dict(os.environ, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1")
    env.pop("GH_DEBUG", None)
    first = True

    def fetch(endpoint):
        nonlocal gh, first
        if gh:
            result = gh_request(gh, endpoint, env)
            # gh exits with 4 when login is required. Never switch mid-download.
            if first and result.returncode == 4:
                gh = None
            else:
                if first:
                    print("GitHub access: gh api (github.com)")
                    first = False
                return gh_response(endpoint, result)
        if first:
            print("GitHub access: anonymous HTTPS")
            first = False
        return api(endpoint)

    return fetch


def remote(channel, version=None):
    fetch = github_api()
    ref = "main"
    if channel == "stable":
        endpoint = "/releases/latest" if not version else "/releases/tags/v" + version
        try:
            release = fetch(endpoint)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise ValueError("No matching stable release. No fallback to main.") from error
            raise
        ref = release["tag_name"]
        require(not release["draft"] and not release["prerelease"] and re.fullmatch("v?" + VERSION, ref),
                "Expected a stable version tag")
    commit = fetch("/commits/" + quote(ref, safe=""))["sha"]
    require(re.fullmatch("[0-9a-f]{40}", commit), "Invalid commit")
    files = {}
    for name in FILES:
        try:
            item = fetch("/contents/" + name + "?ref=" + commit)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise ValueError(f"Missing {name} at {commit}. A 0.0.2+ source is required.") from error
            raise
        require(item["type"] == "file" and item["path"] == name and item["encoding"] == "base64",
                "Unexpected GitHub file")
        data = base64.b64decode("".join(item["content"].split()), validate=True)
        blob = b"blob %d\0" % len(data) + data
        require(item["size"] == len(data) and hashlib.sha1(blob).hexdigest() == item["sha"],
                "GitHub blob mismatch")
        files[name] = data
    actual = validate(files)
    require(channel != "stable" or actual == ref.lstrip("v"), "Release version mismatch")
    require(not version or version == actual, "Requested version mismatch")
    return files, commit


def git_at(path, *args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=path)


def check_history(path, commit):
    require(Path(git_at(path, "rev-parse", "--show-toplevel").decode().strip()).resolve() == path.resolve(),
            "Select the repository root")
    require(git_at(path, "rev-parse", "--is-shallow-repository").strip() == b"false",
            "Incomplete local history. Use a complete checkout or a reviewed ZIP.")
    changes = git_at(path, "log", "--full-history", "-m", "--format=%H", commit, "--",
                  ":(icase)lessons", ":(icase)proposals", ":(exclude)lessons/TEMPLATE.md",
                  ":(exclude)proposals/TEMPLATE.md")
    require(not changes, "Local draft in commit history. Review before publication.")


def source_files(source, version=None):
    if source in ("main", "stable"):
        return remote(source, version)
    path = Path(source)
    if not path.is_dir():
        return offline(path)

    commit = git_at(path, "rev-parse", "--verify", "refs/heads/main^{commit}").decode().strip()
    check_history(path, commit)
    tree = git_at(path, "ls-tree", "-r", commit, "--", *FILES).decode().splitlines()
    names = {line.split("\t", 1)[1] for line in tree if line.startswith("100")}
    require(names == set(FILES), "Local main lacks regular 0.0.2 installation files. Use a reviewed ZIP.")
    return {name: git_at(path, "cat-file", "blob", f"{commit}:{name}") for name in FILES}, commit


def show_diff(previous, candidate):
    """Never include the user's surrounding global instructions in previews."""
    if previous == candidate:
        print("No rule changes")
    for name in FILES:
        old = previous.get(name, b"").decode().splitlines()
        new = candidate[name].decode().splitlines()
        for line in difflib.unified_diff(old, new, fromfile="installed/" + name,
                                         tofile="candidate/" + name, lineterm=""):
            print(line)


def block(record, files):
    header = f"<!-- Version: {record['version']} | Revision: {record['revision']} -->"
    return b"\n".join([BEGIN, header.encode(), files["AGENTS.md"].rstrip(b"\n"), END])


def split(data, expected):
    if expected is None:
        require(b"AGENT_RULES:" not in data, "Unexpected managed markers. Inspect manually.")
        require(b"# Codex Global Development Guidelines" not in data,
                "Existing unmanaged guidelines detected. Review and remove the old copy first.")
        return data, b""
    require(data.count(b"AGENT_RULES:") == 2 and data.count(expected) == 1,
            "Managed section changed or damaged. Preserve edits and resolve manually.")
    return data.split(expected, 1)


@contextmanager
def lock(folder):
    path = folder / "update.lock"
    with path.open("x"):
        try:
            yield
        finally:
            path.unlink()


class Installation:
    def __init__(self, home):
        require(home.is_absolute(), "Use an absolute CODEX_HOME")
        self.home = home.resolve()
        source = Path(__file__).resolve().parent
        if (source / "rules/development.md").is_file():
            require(not self.home.is_relative_to(source), "Keep CODEX_HOME outside the repository")
        self.root = self.home / "agent_rules"
        self.target = self.home / "AGENTS.md"
        self.config = self.root / "config.json"
        require(not self.root.is_symlink() and not self.target.is_symlink()
                and not self.config.is_symlink(), "Refusing linked installation paths")
        for name in ("scripts", "versions", "backups", "lessons", "proposals"):
            require(not (self.root / name).is_symlink(), f"Refusing linked directory: {name}")

    def state(self):
        if not self.config.exists():
            return None
        state = json.loads(read(self.config))
        require(state["format"] == 1 and state["history"], "Invalid installation metadata")
        require(type(state["auto"]) is bool and state["separator"] in ("", "\n")
                and state["source"] == state["history"][-1]["source"], "Invalid update settings")
        return state

    def cached(self, record):
        key = record["cache"]
        require(re.fullmatch("[a-f0-9]{64}", key), "Invalid cache key")
        data = read(self.root / "versions" / (key + ".json"))
        require(digest(data) == key, "Cached version damaged")
        files = {k: v.encode() for k, v in json.loads(data).items()}
        require(re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", record["revision"]), "Invalid revision")
        require(validate(files) == record["version"], "Cached version mismatch")
        return files

    def inspect(self, state):
        old = read(self.target) if self.target.exists() else None
        current = state["history"][-1] if state else None
        expected = block(current, self.cached(current)) if current else None
        before, after = split(old or b"", expected)
        return old, before, after

    def prepare(self):
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        for name in ("scripts", "versions", "backups", "lessons", "proposals"):
            (self.root / name).mkdir(mode=0o700, exist_ok=True)

    def apply(self, state, old, new, updated, cache=None):
        self.prepare()
        with lock(self.root):
            require(self.state() == state and self.inspect(state)[0] == old, "Concurrent edit. Retry.")
            if cache is not None:
                tool = self.root / "scripts/install.py"
                if not state and not tool.exists():
                    write(tool, read(Path(__file__)))
                require(digest(read(tool)) == updated["tool"], "Installed updater differs. Review manually.")
                record = updated["history"][-1]
                write(self.root / "versions" / (record["cache"] + ".json"), cache)
                self.cached(record)
            saved = read(self.config) if state else None
            if old != new and old is not None:
                backup = self.root / "backups" / (str(time.time_ns()) + ".md")
                write(backup, old)
                require(read(backup) == old, "Backup verification failed")
            try:
                if old != new:
                    if new is None:
                        self.target.unlink()
                    else:
                        write(self.target, new)
                        require(read(self.target) == new, "Write verification failed")
                if updated:
                    write(self.config, encode(updated))
                else:
                    self.config.unlink()
                require(self.state() == updated, "Metadata verification failed")
            except Exception:
                for path, data in ((self.target, old), (self.config, saved)):
                    if data is None:
                        path.unlink(missing_ok=True)
                    else:
                        write(path, data)
                raise

    def report(self, doctor=False):
        state = self.state()
        self.inspect(state)
        if not state:
            print("Not installed")
            return
        current = state["history"][-1]
        print("Installed:", current["version"], current["revision"])
        print("Source:", state["source"], "| Automatic sync:", state["auto"])
        print("Managed section verified")
        if doctor:
            for record in state["history"]:
                self.cached(record)
            tool = read(self.root / "scripts/install.py")
            require(digest(tool) == state["tool"], "Installed tool differs from original")
            override = self.home / "AGENTS.override.md"
            require(not override.is_symlink() and not (override.exists() and read(override).strip()),
                    "Global override may shadow AGENTS.md")
            require(not (self.root / "update.lock").exists(), "Update lock present")
            print("Cache, updater, and installation paths verified")

    def draft(self, state, kind, slug):
        require(re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*", slug), "Invalid draft slug")
        template = self.cached(state["history"][-1])[kind + "/TEMPLATE.md"]
        path = self.root / kind / (time.strftime("%Y-%m-%d-") + slug + ".md")
        with open(path, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
            f.write(template)
        print(path)

    def candidate(self, state, args):
        automatic = args.action == "auto"
        default_source = "stable" if args.version else "main"
        source = args.source or (state["source"] if state else default_source)
        require(not args.repo or source == "local", "--repo requires --source local")
        if source == "github":
            source = default_source
        elif source == "local":
            source = str(Path(args.repo or Path.cwd()).resolve())
        elif source not in ("main", "stable"):
            source = str(Path(source).expanduser().resolve())
        if automatic and source not in ("main", "stable"):
            require(source == state["source"] and Path(source).is_dir(),
                    "Local update source moved or changed type. Review manually.")
        if args.source == "local":
            require(Path(source).is_dir(), "Local source must be a repository directory")
        is_repo = source not in ("main", "stable") and Path(source).is_dir()
        if is_repo:
            require(not self.home.is_relative_to(Path(source)), "Keep CODEX_HOME outside the repository")
        require(not args.version or (source == "stable" and re.fullmatch(VERSION, args.version)),
                "Use --version X.Y.Z with stable only")
        files, revision = source_files(source, args.version)
        if args.expect:
            require(args.expect == revision, "Revision changed since preview. Review again.")
        version = validate(files)
        cache = encode({k: v.decode() for k, v in files.items()})
        record = dict(version=version, revision=revision, source=source, cache=digest(cache))
        history = list(state["history"]) if state else []
        if automatic:
            current = history[-1]
            require(tuple(map(int, version.split("."))) >= tuple(map(int, current["version"].split("."))),
                    "Automatic downgrade refused")
            if source == "stable" and version == current["version"]:
                require(record == current, "Stable tag changed. Review manually.")
        if not history or history[-1] != record:
            history.append(record)
        eligible = not args.version and (source in ("main", "stable") or is_repo)
        require(not args.enable_auto or eligible, "Use an unpinned channel for automatic updates")
        # A saved approval never transfers to a different channel.
        enabled = state is None or (state["auto"] and source == state["source"])
        auto = eligible and not args.disable_auto and (args.enable_auto or enabled)
        return files, cache, history, auto

    def update(self, args):
        state = self.state()
        action = args.action
        if action == "auto":
            if not state or not state["auto"]:
                print("Automatic sync disabled")
                return
            if time.time() - state["checked"] < 86400:
                print("Already checked within 24 hours")
                return
        require(state or action == "install", "Install first")
        require(not state or action != "install", "Already installed. Use sync.")
        old, before, after = self.inspect(state)
        if action == "uninstall":
            sep = state["separator"].encode()
            if sep and before.endswith(sep) and digest(before[:-len(sep)]) == state["original"]:
                before = before[:-len(sep)]
            new = before + after
            if not new and state["created"]:
                new = None
            self.apply(state, old, new, None)
            print("Managed rules removed. Local backups, tools, caches, and drafts retained.")
            return
        if action == "rollback":
            require(len(state["history"]) > 1, "No earlier installation")
            cache = None
            history = state["history"][:-1]
            record = history[-1]
            files = self.cached(record)
            updated = dict(state, history=history, source=record["source"], auto=False)
        else:
            files, cache, history, auto = self.candidate(state, args)
            record = history[-1]
            if action != "auto" and not args.approved:
                print("Preview only. Source:", record["source"], "| Auto:", auto, "| Revision:", record["revision"])
                return show_diff(self.cached(state["history"][-1]) if state else {}, files)
            if not state:
                sep = "" if not before or before.endswith(b"\n") else "\n"
                original = digest(before)
                before += sep.encode()
            else:
                sep, original = state["separator"], state["original"]
            updated = dict(format=1, source=record["source"], history=history, auto=auto, original=original,
                           separator=sep, created=state["created"] if state else old is None,
                           tool=state["tool"] if state else digest(read(Path(__file__))),
                           checked=int(time.time()) if not state or auto else state["checked"])
        new = before + block(record, files) + after
        self.apply(state, old, new, updated, cache)
        print("No rule changes" if old == new else "Updated", record["version"], record["revision"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("install", "sync", "auto"):
        cmd = commands.add_parser(name, allow_abbrev=False)
        if name == "auto":
            cmd.set_defaults(source=None, version=None, repo=None, expect=None, enable_auto=False, disable_auto=False)
            continue
        default = "GitHub main" if name == "install" else "saved source"
        cmd.add_argument("--source", help=f"main, stable, github, local, or ZIP path (default: {default})")
        cmd.add_argument("--repo", help="Repository root for --source local")
        cmd.add_argument("--version", help="Pin a stable release (implies stable on a new install)")
        cmd.add_argument("--expect", help="Require the exact revision printed by preview")
        group = cmd.add_mutually_exclusive_group()
        group.add_argument("--enable-auto", action="store_true", help="Enable updates for this channel")
        group.add_argument("--disable-auto", action="store_true",
                           help="Disable updates (on by default for new unpinned channel installs)")
        cmd.add_argument("--approved", action="store_true", help="Apply instead of preview after approval")
    for name in ("rollback", "uninstall", "pause"):
        cmd = commands.add_parser(name, allow_abbrev=False)
        cmd.add_argument("--approved", required=True, action="store_true")
    for name in ("doctor", "status", "guide"):
        commands.add_parser(name)
    cmd = commands.add_parser("draft")
    cmd.add_argument("kind", choices=("lessons", "proposals"))
    cmd.add_argument("slug")
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "--source":
        argv = ["install", *argv]
    args = parser.parse_args(argv)
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    app = Installation(home)
    if args.action in ("doctor", "status"):
        return app.report(args.action == "doctor")
    if args.action in ("draft", "guide", "pause"):
        state = app.state()
        require(state, "Install first")
        if args.action == "guide":
            print(app.cached(state["history"][-1])["docs/WORKFLOW.md"].decode())
        elif args.action == "pause":
            with lock(app.root):
                require(app.state() == state, "Concurrent update")
                write(app.config, encode(dict(state, auto=False)))
            print("Automatic sync disabled")
        else:
            app.draft(state, args.kind, args.slug)
        return
    return app.update(args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, IndexError, AttributeError,
            subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        sys.exit(f"Operation aborted: {error}")
