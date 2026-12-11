#!/usr/bin/env python3
"""管理原型/PRD 工作区，并检查、清理残留的 agent worktree。

用法:
    python3 workspace.py init <slug> [--root .]
    python3 workspace.py check <slug> [--root .]
    python3 workspace.py cleanup [--root .] [--salvage] [--yes]

init     创建 <root>/.specs/<slug>/prototype/history 与 shots，并确保 .specs/ 在 .gitignore。
check    报告工作区、gitignore、worktree 和 worktree-agent-* 分支状态。
cleanup  只处理 <root>/.claude/worktrees/agent-* 和 worktree-agent-* 分支；
         默认只打印计划，加 --yes 才执行；--salvage 先把其中的 .specs/ 产物复制回主工作区。

本脚本不会调用 `git worktree add`，也不会碰用户的其他 workspace。
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
AGENT_WORKTREE_MARK = ".claude/worktrees/agent-"
TEMP_BRANCH_PREFIX = "worktree-agent-"


def run_git(root: Path, *args: str) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return 1, "", "git 未安装"
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def git_root(root: Path) -> Path | None:
    code, out, _ = run_git(root, "rev-parse", "--show-toplevel")
    return Path(out).resolve() if code == 0 and out else None


def parse_worktrees(root: Path) -> list[dict]:
    code, out, _ = run_git(root, "worktree", "list", "--porcelain")
    if code != 0:
        return []
    entries: list[dict] = []
    current: dict = {}
    for line in out.splitlines():
        if not line.strip():
            if current:
                entries.append(current)
                current = {}
            continue
        key, _, value = line.partition(" ")
        if key == "worktree":
            current["path"] = value
        elif key == "branch":
            current["branch"] = value.removeprefix("refs/heads/")
        elif key == "detached":
            current["detached"] = True
    if current:
        entries.append(current)
    return entries


def is_agent_worktree(entry: dict, root: Path) -> bool:
    try:
        path = Path(entry.get("path", "")).resolve()
    except OSError:
        return False
    if path == root:
        return False
    return AGENT_WORKTREE_MARK in str(path).replace("\\", "/")


def temp_branches(root: Path) -> list[str]:
    code, out, _ = run_git(
        root, "branch", "--list", f"{TEMP_BRANCH_PREFIX}*", "--format=%(refname:short)"
    )
    if code != 0:
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


def ensure_gitignore(root: Path) -> tuple[bool, str]:
    path = root / ".gitignore"
    existing = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    entries = {line.strip() for line in existing.splitlines()}
    if ".specs/" in entries or ".specs" in entries:
        return False, str(path)
    addition = "" if not existing or existing.endswith("\n") else "\n"
    path.write_text(existing + addition + ".specs/\n", encoding="utf-8")
    return True, str(path)


def cmd_init(args: argparse.Namespace) -> int:
    if not SLUG_RE.match(args.slug):
        print(f"ERROR: slug 必须是 kebab-case: {args.slug}", file=sys.stderr)
        return 1
    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        print(f"ERROR: 目录不存在: {root}", file=sys.stderr)
        return 1
    base = root / ".specs" / args.slug
    for sub in ("prototype/history", "shots"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    changed, gitignore = ensure_gitignore(root)
    print(f"workspace: {base}")
    print(f"  prototype: {base / 'prototype'}")
    print(f"  history:   {base / 'prototype' / 'history'}")
    print(f"  shots:     {base / 'shots'}")
    print(f"gitignore: {gitignore} ({'已追加 .specs/' if changed else '已包含 .specs/'})")
    print("下一步: 写 state.json，并把所有产物保持在这个目录下。")
    return 0


def collect_agent_worktrees(root: Path) -> tuple[list[dict], list[str]]:
    entries = parse_worktrees(root)
    return [e for e in entries if is_agent_worktree(e, root)], temp_branches(root)


def cmd_check(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    repo = git_root(root)
    base = root / ".specs" / args.slug
    print(f"cwd:       {Path.cwd()}")
    print(f"root:      {root}")
    print(f"git repo:  {repo or '否（不是 git 仓库）'}")
    print(f"workspace: {base} ({'存在' if base.is_dir() else '不存在'})")

    if repo:
        code, _, _ = run_git(root, "check-ignore", "-q", f".specs/{args.slug}")
        print(f"gitignore: {'已忽略 .specs/' if code == 0 else '未忽略 .specs/'}")

    entries = parse_worktrees(root)
    print("worktrees:")
    if not entries:
        print("  （未检测到，可能不是 git 仓库）")
    for entry in entries:
        mark = "AGENT" if is_agent_worktree(entry, root) else "     "
        branch = entry.get("branch", "(detached)")
        print(f"  [{mark}] {entry.get('path', '?')}  {branch}")

    agents = [e for e in entries if is_agent_worktree(e, root)]
    branches = temp_branches(root)
    scattered: list[str] = []
    for entry in entries:
        worktree = Path(entry.get("path", ""))
        try:
            if worktree.resolve() == root:
                continue
        except OSError:
            continue
        candidate = worktree / ".specs" / args.slug
        if candidate.is_dir():
            kind = "agent worktree" if is_agent_worktree(entry, root) else "其他 workspace"
            scattered.append(f"{candidate}  [{kind}]")

    if branches:
        print(f"临时分支: {', '.join(branches)}")
    if scattered:
        print("散落的产物:")
        for path in scattered:
            print(f"  - {path}")

    if agents or branches:
        print()
        print("WARN: 检测到 agent worktree 或 worktree-agent-* 分支。")
        print("      确认是残留后运行: python3 workspace.py cleanup --salvage --yes")
        print("      只清理 <root>/.claude/worktrees/agent-*，不会动其他 workspace。")
    elif scattered:
        print()
        print("WARN: 主工作区之外有同一 slug 的产物；先确认哪份是准的，不要在这里继续写。")
    else:
        print()
        print("OK: 没有 agent worktree 或临时分支。")
    return 0


def salvage_specs(root: Path, worktree: Path) -> tuple[list[str], list[str]]:
    source = worktree / ".specs"
    copied: list[str] = []
    conflicts: list[str] = []
    if not source.is_dir():
        return copied, conflicts
    for item in sorted(source.rglob("*")):
        if not item.is_file():
            continue
        relative = item.relative_to(source)
        dest = root / ".specs" / relative
        if dest.exists():
            conflicts.append(str(dest.relative_to(root)))
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, dest)
        copied.append(str(dest.relative_to(root)))
    return copied, conflicts


def cmd_cleanup(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    if not git_root(root):
        print(f"ERROR: 不是 git 仓库: {root}", file=sys.stderr)
        return 1

    agents, branches = collect_agent_worktrees(root)
    if not agents and not branches:
        print("OK: 没有需要清理的 agent worktree 或临时分支。")
        return 0

    print("计划清理:")
    for entry in agents:
        print(f"  worktree: {entry.get('path')}  {entry.get('branch', '(detached)')}")
        if args.salvage:
            print("            先把其中的 .specs/ 产物复制回主工作区（不覆盖已有文件）")
    for branch in branches:
        print(f"  branch:   {branch}")
    if not args.salvage and any((Path(e.get("path", "")) / ".specs").is_dir() for e in agents):
        print("  注意: 未加 --salvage，worktree 内的 .specs/ 产物会随之删除。")

    if not args.yes:
        print()
        print("这是 dry-run。确认无误后加 --yes 执行。")
        return 0

    copied: list[str] = []
    conflicts: list[str] = []
    if args.salvage:
        for entry in agents:
            c, f = salvage_specs(root, Path(entry.get("path", "")))
            copied.extend(c)
            conflicts.extend(f)

    removed: list[str] = []
    failed: list[str] = []
    for entry in agents:
        path = entry.get("path", "")
        code, _, err = run_git(root, "worktree", "remove", "--force", path)
        if code == 0:
            removed.append(path)
        else:
            failed.append(f"{path}: {err}")
    run_git(root, "worktree", "prune")

    remaining_refs = {
        entry.get("branch") for entry in parse_worktrees(root) if entry.get("branch")
    }
    deleted: list[str] = []
    skipped: list[str] = []
    for branch in branches:
        if branch in remaining_refs:
            skipped.append(branch)
            continue
        code, _, err = run_git(root, "branch", "-D", branch)
        if code == 0:
            deleted.append(branch)
        else:
            failed.append(f"branch {branch}: {err}")

    print()
    print(f"已移除 worktree: {len(removed)}")
    for path in removed:
        print(f"  - {path}")
    if copied:
        print(f"已回收产物: {len(copied)} 个文件")
        for path in copied:
            print(f"  - {path}")
    if conflicts:
        print(f"已跳过同名产物: {len(conflicts)} 个（主工作区已有，未覆盖）")
        for path in conflicts:
            print(f"  - {path}")
    if deleted:
        print(f"已删除临时分支: {', '.join(deleted)}")
    if skipped:
        print(f"仍被其他 worktree 使用的分支，未删除: {', '.join(skipped)}")
    if failed:
        print("FAILED:")
        for item in failed:
            print(f"  - {item}")
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="管理 .specs 工作区并清理 agent worktree")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="创建 .specs/<slug> 目录并更新 .gitignore")
    p_init.add_argument("slug")
    p_init.add_argument("--root", default=".", help="项目根目录（默认当前目录）")
    p_init.set_defaults(func=cmd_init)

    p_check = sub.add_parser("check", help="检查工作区、gitignore、worktree 与临时分支")
    p_check.add_argument("slug")
    p_check.add_argument("--root", default=".", help="项目根目录（默认当前目录）")
    p_check.set_defaults(func=cmd_check)

    p_clean = sub.add_parser("cleanup", help="清理 .claude/worktrees/agent-* 与 worktree-agent-* 分支")
    p_clean.add_argument("--root", default=".", help="项目根目录（默认当前目录）")
    p_clean.add_argument("--salvage", action="store_true", help="先回收 worktree 内的 .specs/ 产物")
    p_clean.add_argument("--yes", action="store_true", help="真正执行，否则只打印计划")
    p_clean.set_defaults(func=cmd_cleanup)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
