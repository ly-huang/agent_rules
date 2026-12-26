"""Build, review and install the Codex rules. Python 3.9+, standard library."""
import argparse
import difflib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
MODULES = ("development", "execution", "environment", "structure", "resources",
           "security", "git", "testing", "evolution")
VERSION = re.compile(rb"^# Codex Global Development Guidelines \((\d+\.\d+\.\d+)\)$", re.M)
PRIVATE = re.compile(
    r"/(?:Users|home)/[^/\s]+/|[A-Za-z]:[\\/]Users[\\/][^\s\\/]+[\\/]"
    r"|[\w.+-]{1,64}@[\w.-]{1,253}\.\w+|-----BEGIN (?:[A-Z0-9-]+ )*PRIVATE KEY"
    r"|(?:github_pat_|gh[pousr]_|sk-)[A-Za-z0-9_-]{16,}"
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_file(path):
    require(not path.is_symlink() and path.is_file(), f"Expected a regular file: {path.name}")
    return path.read_bytes()


def render():
    folder = ROOT / "rules"
    require(not folder.is_symlink(), "Refusing linked rules directory")
    files = [folder / (name + ".md") for name in MODULES]
    require(set(files) == set(folder.glob("*.md")), "Missing or unregistered rule module")
    parts, seen = [], set()
    for file in files:
        body = read_file(file).decode("utf-8").strip()
        lines = body.splitlines()
        headings = [i for i, line in enumerate(lines) if line.startswith("## ")]
        require(len(headings) == 1 and (not parts or headings == [0]),
                f"Expected one section in {file.name}")
        section = headings[0]
        require(any(line.startswith("- ") for line in lines[section:]), f"No rules in {file.name}")
        for i, line in enumerate(lines):
            if i > section and line.strip():
                require(re.fullmatch(r"- (?:MUST|SHOULD|MAY) \S.*", line),
                        f"Invalid rule format in {file.name} at line {i + 1}")
            require(not PRIVATE.search(line), f"Possible sensitive information in {file.name}")
            require(not line.lstrip().startswith(("<<<<<<<", "=======", ">>>>>>>")), "Merge conflict markers found")
            if line.startswith(("- ", "## ")):
                key = " ".join(line.split()).casefold()
                require(key not in seen, f"Duplicate rule or heading in {file.name}")
                seen.add(key)
        parts.append(body)
    data = ("\n\n".join(parts) + "\n").encode()
    require(VERSION.match(data), "Missing rules version")
    return data


def atomic(path, data):
    require(not path.is_symlink(), f"Refusing to overwrite symlink {path}")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.close()
            os.replace(name, path)
        finally:
            name.unlink(missing_ok=True)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def check_draft_history():
    require(Path(git("rev-parse", "--show-toplevel")).resolve() == ROOT, "Run in the rules repository")
    require(git("rev-parse", "--is-shallow-repository") == "false",
            "Incomplete history in shallow repository")
    changes = git("--no-replace-objects", "log", "--full-history", "-m", "--format=%H",
                  "HEAD", "--", ":(icase)lessons", ":(icase)proposals", ":(exclude)lessons/TEMPLATE.md",
                  ":(exclude)proposals/TEMPLATE.md")
    require(not changes, "Local draft in commit history. Review before publication.")


def audit_tree(commit, seen):
    label = commit[:12]
    tree = subprocess.check_output(
        ["git", "--no-replace-objects", "ls-tree", "-rlz", commit], cwd=ROOT)
    for record in tree.split(b"\0")[:-1]:
        metadata, raw_path = record.split(b"\t", 1)
        path = raw_path.decode("utf-8")
        name = Path(path).name.casefold()
        require(not PRIVATE.search(path) and name != ".env"
                and not name.startswith((".env.", "agents.md.bak-"))
                and not name.endswith((".key", ".pem", ".log")),
                f"Review sensitive filename at {label}")
        mode, kind, oid, size = metadata.split()
        require(kind == b"blob" and mode != b"120000", f"Review link or submodule at {label}")
        if oid in seen:
            continue
        require(int(size) <= 2 * 1024 * 1024, f"Review file over 2 MiB at {label} manually")
        seen.add(oid)
        content = subprocess.check_output(
            ["git", "--no-replace-objects", "cat-file", "blob", oid], cwd=ROOT)
        require(b"\0" not in content, f"Review binary file at {label}")
        text = content.decode("utf-8")
        # The original regression test includes this literal mock path.
        if path == "tests/test_rules.py":
            text = text.replace('"- /Users/' 'example/local"', '""')
        require(not PRIVATE.search(text.replace("test@example.invalid", "")),
                f"Possible sensitive content at {label} in blob {oid[:12].decode()}")


def audit():
    tip = git("rev-parse", "HEAD")
    check_draft_history()
    require(not git("status", "--porcelain", "--untracked-files=all"),
            "Uncommitted changes excluded. Review and rerun audit after committing.")
    commits = git("--no-replace-objects", "log", "-z", "--format=%H%n%ae%n%ce%n%B", tip)
    seen = set()
    records = commits.rstrip("\0").split("\0")
    for record in records:
        commit, author, committer, message = record.split("\n", 3)
        for address in (author, committer):
            require(not PRIVATE.search(address) or address == "test@example.invalid" or
                    re.fullmatch(r"[\w.+-]+@users\.noreply\.github\.com", address),
                    f"Review commit email at {commit[:12]}")
        require(not PRIVATE.search(message), f"Review commit message at {commit[:12]}")
        audit_tree(commit, seen)
    require(git("rev-parse", "HEAD") == tip, "HEAD changed during audit")
    print(f"Audited {len(records)} commits and {len(seen)} blobs reachable from HEAD.")


def stats(data):
    count = data.count(b"\n- ")
    print(f"Modules: {len(MODULES)} | Rules: {count} | Bytes: {len(data)}")
    for kind in ("lessons", "proposals"):
        folder = ROOT / kind
        require(not folder.is_symlink(), "Refusing linked draft directory")
        count = sum(p.name != "TEMPLATE.md" and not p.is_symlink() and p.is_file()
                    for p in folder.glob("*.md"))
        print(f"{kind}: {count}")


def status(home, data):
    target = home / "AGENTS.md"
    require(not target.is_symlink(), "Inspect global symlink manually")
    print("Candidate:", VERSION.match(data).group(1).decode())
    if not target.exists():
        print("Not installed")
        return
    installed = read_file(target)
    version = VERSION.match(installed)
    print("Installed:", version.group(1).decode() if version else "unknown")
    print("Up to date" if installed == data else "Content differs")


def release_ready():
    check_draft_history()
    require(git("branch", "--show-current") == "main", "Publish only from the main branch")
    require(not git("status", "--porcelain", "--untracked-files=all"), "Review and commit working tree changes first")
    # Git status can omit tracked files marked assume-unchanged or skip-worktree.
    for name in ("AGENTS.md", "scripts/rules.py", *(f"rules/{m}.md" for m in MODULES)):
        committed = subprocess.check_output(["git", "--no-replace-objects", "cat-file", "blob",
                                             f"HEAD:{name}"], cwd=ROOT)
        require(read_file(ROOT / name) == committed, f"File differs from HEAD: {name}")


def draft(kind, slug):
    require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug), "Use lowercase letters and digits separated by single hyphens")
    folder = ROOT / kind
    require(not folder.is_symlink(), "Refusing to write through a directory symlink")
    path = folder / f"{datetime.now():%Y-%m-%d}-{slug}.md"
    template = read_file(folder / "TEMPLATE.md")
    ignored = subprocess.run(["git", "check-ignore", "-q", "--", str(path)], cwd=ROOT)
    require(ignored.returncode == 0, "Git must ignore the draft before it can be created")
    with open(path, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        f.write(template)
    print(path)


def deploy(home, data, action):
    target = home / "AGENTS.md"
    require(not target.is_symlink(), "The global file is a symlink. Inspect it manually before proceeding.")
    old = read_file(target) if target.exists() else None
    if data == old:
        print("No changes needed")
        return
    if action == "preview":
        for line in difflib.unified_diff((old or b"").decode().splitlines(True),
                                         data.decode().splitlines(True),
                                         fromfile="installed", tofile="candidate"):
            print(line, end="" if line.endswith("\n") else "\n\\ No newline at end of file\n")
        return
    home.mkdir(parents=True, exist_ok=True)
    if old is not None:
        with tempfile.NamedTemporaryFile(prefix="AGENTS.md.bak-", dir=home, delete=False) as f:
            f.write(old)
        require(read_file(Path(f.name)) == old, "Backup verification failed")
        print("Backup", f.name)
    atomic(target, data)
    require(target.read_bytes() == data, "Verification failed after writing")
    print("Updated", target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for cmd, detail in (
        ("build", "Regenerate AGENTS.md from the rule modules"),
        ("check", "Validate the modules and generated file"),
        ("preview", "Show the local installation diff without writing"),
        ("status", "Compare candidate and installed versions and content"),
        ("stats", "Count modules, rules, bytes, and local drafts"),
        ("audit", "Inspect committed history before a public push"),
    ):
        commands.add_parser(cmd, help=detail)
    for cmd in ("publish", "restore"):
        sub = commands.add_parser(cmd, allow_abbrev=False, help=f"{cmd.capitalize()} global rules on this machine with approval")
        sub.add_argument("--approved", required=True, action="store_true", help="Use only with explicit user approval")
        if cmd == "restore":
            sub.add_argument("backup", help="Backup filename without a directory")
    sub = commands.add_parser("draft", help="Create a local, Git-ignored draft")
    sub.add_argument("kind", choices=["lessons", "proposals"])
    sub.add_argument("slug")
    args = parser.parse_args()
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    if args.action == "audit":
        return audit()
    if args.action == "draft":
        return draft(args.kind, args.slug)
    if args.action in ("publish", "restore", "status", "preview"):
        require(home.is_absolute() and not home.resolve().is_relative_to(ROOT),
                "Use an absolute CODEX_HOME outside the rules repository")
    if args.action == "restore":
        require(re.fullmatch(r"AGENTS\.md\.bak-[\w-]+", args.backup), "Invalid backup filename")
        backup = home / args.backup
        return deploy(home, read_file(backup), args.action)
    data = render()
    entry = ROOT / "AGENTS.md"
    if args.action == "build":
        return atomic(entry, data)
    require(read_file(entry) == data, "Run build to synchronize AGENTS.md first")
    if args.action == "check":
        print(f"All {len(MODULES)} modules match AGENTS.md. Basic checks passed.")
        return
    if args.action == "stats":
        return stats(data)
    if args.action == "publish":
        release_ready()
    footer = f"\nUse the local rules repository at `{ROOT}` only to consult rules and record sanitized lessons as authorized.\n"
    candidate = data + footer.encode()
    if args.action == "status":
        return status(home, candidate)
    deploy(home, candidate, args.action)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"Operation aborted: {error}")
