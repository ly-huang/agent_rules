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
MODULES = ("development", "environment", "structure", "security", "git", "testing", "evolution")
PRIVATE = re.compile(
    r"/(?:Users|home)/[^/\s]+/|[\w.+-]+@[\w.-]+\.\w+|-----BEGIN .*PRIVATE KEY"
    r"|(?:github_pat_|gh[pousr]_|sk-)[A-Za-z0-9_-]{16,}"
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def render():
    folder = ROOT / "rules"
    files = [folder / (name + ".md") for name in MODULES]
    require(set(files) == set(folder.glob("*.md")), "规则模块缺失或未登记")
    parts, seen = [], set()
    for file in files:
        require(not file.is_symlink(), f"拒绝符号链接 {file.name}")
        body = file.read_text(encoding="utf-8").strip()
        require(body.startswith("#") and "\n- " in body, f"模块格式错误 {file.name}")
        for line in body.splitlines():
            require(not PRIVATE.search(line), f"疑似敏感信息 {file.name}")
            require(not line.startswith(("<<<<<<<", "=======", ">>>>>>>")), "存在合并冲突")
            if line.startswith(("- ", "## ")):
                require(line not in seen, f"重复条款或标题 {file.name}")
                seen.add(line)
        parts.append(body)
    return ("\n\n".join(parts) + "\n").encode()


def atomic(path, data):
    require(not path.is_symlink(), f"拒绝覆盖符号链接 {path}")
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


def release_ready():
    require(Path(git("rev-parse", "--show-toplevel")).resolve() == ROOT, "请在规则仓库操作")
    require(git("branch", "--show-current") == "main", "只能发布 main 分支")
    require(not git("status", "--porcelain"), "请先审核并提交工作区改动")
    git("ls-files", "--error-unmatch", "AGENTS.md", "scripts/rules.py",
        *(f"rules/{name}.md" for name in MODULES))
    for file in git("ls-files", "lessons", "proposals").splitlines():
        require(file in ("lessons/TEMPLATE.md", "proposals/TEMPLATE.md"), "本地草稿被 Git 跟踪")


def draft(kind, slug):
    require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug), "请使用小写英文、数字和短横线")
    folder = ROOT / kind
    require(not folder.is_symlink(), "拒绝写入链接目录")
    path = folder / f"{datetime.now():%Y-%m-%d}-{slug}.md"
    template = (folder / "TEMPLATE.md").read_bytes()
    with open(path, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        f.write(template)
    print(path)


def deploy(home, data, action):
    target = home / "AGENTS.md"
    require(not target.is_symlink(), "全局文件是符号链接，请先人工检查")
    old = target.read_bytes() if target.exists() else None
    if action == "preview":
        print("".join(difflib.unified_diff((old or b"").decode().splitlines(True),
                                          data.decode().splitlines(True),
                                          fromfile="installed", tofile="candidate")))
        return
    if data == old:
        print("内容相同，无需更新")
        return
    home.mkdir(parents=True, exist_ok=True)
    if old is not None:
        with tempfile.NamedTemporaryFile(prefix="AGENTS.md.bak-", dir=home, delete=False) as f:
            f.write(old)
            print("备份", f.name)
    atomic(target, data)
    require(target.read_bytes() == data, "写入后校验失败")
    print("已更新", target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for cmd in ("build", "check", "preview"):
        commands.add_parser(cmd)
    for cmd in ("publish", "restore"):
        sub = commands.add_parser(cmd)
        sub.add_argument("--approved", required=True, action="store_true", help="仅在用户批准后使用")
        if cmd == "restore":
            sub.add_argument("backup", help="备份文件名，不含目录")
    sub = commands.add_parser("draft")
    sub.add_argument("kind", choices=["lessons", "proposals"])
    sub.add_argument("slug")
    args = parser.parse_args()
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    if args.action == "draft":
        return draft(args.kind, args.slug)
    if args.action == "restore":
        require(re.fullmatch(r"AGENTS\.md\.bak-[\w-]+", args.backup), "无效的备份名")
        backup = home / args.backup
        require(not backup.is_symlink() and backup.is_file(), "请检查备份文件")
        return deploy(home, backup.read_bytes(), args.action)
    data = render()
    entry = ROOT / "AGENTS.md"
    if args.action == "build":
        return atomic(entry, data)
    require(not entry.is_symlink() and entry.read_bytes() == data, "请先运行 build 同步 AGENTS.md")
    if args.action == "check":
        print("七个模块与 AGENTS.md 一致，基础检查通过")
        return
    if args.action == "publish":
        release_ready()
    footer = f"\n本机规则仓库位于 `{ROOT}`，仅用于查阅规则和按授权记录脱敏经验。\n"
    deploy(home, data + footer.encode(), args.action)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"操作中止：{error}")
