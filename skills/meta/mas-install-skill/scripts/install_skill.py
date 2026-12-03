#!/usr/bin/env python3
"""mas-install-skill：把本仓库的 skill 以软链或复制方式安装到已检测到的 agent。

特点：
- 读取 config/agents.yaml 作为唯一路径来源，不硬编码 agent 目录。
- 只安装到本机真实存在的 agent（--agent all），显式指定未安装的 agent 会警告。
- 支持 user / project / shared 三种 scope。
- 需要密钥的 skill 用 .env.example 声明；密钥存到仓库之外的
  ~/.config/my-agent-skills/secrets/<skill>.env（chmod 600），绝不写进 skill 目录。
- 默认 symlink，随仓库更新自动生效；记录安装状态供 status / uninstall / update 使用。

用法：
    python3 install_skill.py list [--json] [--pull]
    python3 install_skill.py detect [--json]
    python3 install_skill.py install [skill...] --scope user|project|shared
                                  [--agent all|claude-code,codex]
                                  [--method symlink|copy]
                                  [--project-root .] [--upstream-method official|git]
                                  [--member NAME] [--pull] [--dry-run] [--force] [--json]
                                  # 不传 skill 时列出仓库候选并让用户选择，不扫描用户目录
    python3 install_skill.py secrets <skill> [--check] [--json]
                                  [--file PATH] [--ask]
    python3 install_skill.py status [--json]
    python3 install_skill.py uninstall <skill...> [--agent ...] [--yes]
    python3 install_skill.py update [<skill...>]
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

STATE_VERSION = 1
IGNORE_COPY = shutil.ignore_patterns(
    ".git", "node_modules", "__pycache__", ".DS_Store", "*.pyc", ".venv", "venv")
ENV_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$")


# ---------------------------------------------------------------------------
# 基础
# ---------------------------------------------------------------------------

def find_repo_root(explicit: str | None = None) -> Path:
    candidates = [Path(explicit)] if explicit else []
    candidates += [Path.cwd(), Path(__file__).resolve().parent]
    for base in candidates:
        for path in [base, *base.parents]:
            if (path / "config" / "agents.yaml").is_file():
                return path
    raise SystemExit("找不到仓库根目录（缺少 config/agents.yaml）；用 --repo 指定。")


def expand(path: str) -> Path:
    return Path(os.path.expanduser(str(path)))


def state_dir() -> Path:
    override = os.environ.get("MY_AGENT_SKILLS_STATE_DIR")
    return expand(override) if override else Path.home() / ".config" / "my-agent-skills"


def secrets_dir() -> Path:
    override = os.environ.get("MY_AGENT_SKILLS_SECRETS_DIR")
    return expand(override) if override else state_dir() / "secrets"


def cache_dir() -> Path:
    return Path.home() / ".cache" / "my-agent-skills" / "upstream"


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def load_yaml(path: Path) -> dict:
    if yaml is None:
        raise SystemExit("需要 PyYAML：python3 -m pip install pyyaml")
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_agents(repo: Path) -> dict:
    return load_yaml(repo / "config" / "agents.yaml").get("agents", {})


def agent_is_installed(spec: dict) -> bool:
    detect = spec.get("detect")
    return bool(detect) and expand(detect).exists()


# ---------------------------------------------------------------------------
# skill 发现
# ---------------------------------------------------------------------------

def frontmatter(path: Path) -> dict:
    if yaml is None:
        return {}
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}
    try:
        data = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def discover(repo: Path) -> list[dict]:
    found: list[dict] = []
    for path in sorted(repo.glob("skills/*/*/SKILL.md")):
        found.append({
            "name": path.parent.name, "kind": "local", "domain": path.parent.parent.name,
            "path": path.parent, "meta": frontmatter(path),
        })
    local_dir = repo / "local-skills"
    if local_dir.is_dir():
        for path in sorted(local_dir.glob("*/*/SKILL.md")):
            found.append({
                "name": path.parent.name, "kind": "local", "domain": path.parent.parent.name,
                "path": path.parent, "meta": frontmatter(path),
            })
    for path in sorted(repo.glob("upstream/*/*/UPSTREAM.md")):
        meta = frontmatter(path)
        found.append({
            "name": path.parent.name,
            "kind": meta.get("kind", "upstream"),
            "domain": path.parent.parent.name,
            "path": path.parent,
            "meta": meta,
        })
    return found


def resolve(repo: Path, name: str) -> dict:
    matches = [s for s in discover(repo) if s["name"] == name]
    if not matches:
        raise SystemExit(f"仓库里没有 skill：{name}（用 `list` 查看）")
    if len(matches) > 1:
        raise SystemExit(f"skill 名重复：{name} -> " + ", ".join(
            str(m["path"].relative_to(repo)) for m in matches))
    return matches[0]


# ---------------------------------------------------------------------------
# 上游获取
# ---------------------------------------------------------------------------

def git_run(args: list[str], cwd: Path | None = None) -> None:
    proc = subprocess.run(["git", *args], cwd=str(cwd) if cwd else None,
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} 失败：\n{proc.stderr.strip()}")


def pull_repo(repo: Path, quiet: bool = False) -> None:
    """跨机器安装前拉取仓库；只接受 fast-forward，避免覆盖本地改动。"""
    out = sys.stderr if quiet else sys.stdout
    check = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--is-inside-work-tree"],
        capture_output=True, text=True)
    if check.returncode != 0:
        print("! 当前不是 git 仓库，跳过 --pull；继续使用本地内容。", file=out)
        return
    proc = subprocess.run(
        ["git", "-C", str(repo), "pull", "--ff-only"], capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit("git pull --ff-only 失败；先处理本地改动或分支分叉：\n"
                         + (proc.stderr or proc.stdout).strip())
    print("仓库已更新（git pull --ff-only）", file=out)


def fetch_upstream(skill: dict, refresh: bool = False) -> Path:
    upstream = skill["meta"].get("upstream") or {}
    repo_url, ref = upstream.get("repo"), upstream.get("ref") or "main"
    subpath = upstream.get("subpath") or skill["name"]
    if not repo_url:
        raise SystemExit(f"{skill['name']} 的 UPSTREAM.md 缺少 upstream.repo")
    dest = cache_dir() / skill["name"]
    if refresh and dest.exists():
        git_run(["fetch", "--depth", "1", "origin", ref], cwd=dest)
        git_run(["checkout", "--force", "FETCH_HEAD"], cwd=dest)
    elif not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            shutil.rmtree(dest)
        git_run(["clone", "--filter=blob:none", "--no-checkout", repo_url, str(dest)])
        git_run(["fetch", "--depth", "1", "origin", ref], cwd=dest)
        git_run(["checkout", "--force", "FETCH_HEAD"], cwd=dest)
    source = dest / subpath
    if not source.is_dir():
        raise SystemExit(f"上游子目录不存在：{source}")
    return source


def bundle_members(source_root: Path, members: list[str]) -> list[tuple[str, Path]]:
    result = []
    for member in members:
        hits = sorted(source_root.rglob(f"{member}/SKILL.md"))
        if not hits:
            raise SystemExit(f"bundle 中找不到 skill：{member}")
        if len(hits) > 1:
            raise SystemExit(f"bundle 中 {member} 有多个匹配：" +
                             ", ".join(str(h.parent) for h in hits))
        result.append((member, hits[0].parent))
    return result


# ---------------------------------------------------------------------------
# 密钥
# ---------------------------------------------------------------------------

def read_env_example(source: Path) -> list[str]:
    keys: list[str] = []
    for name in (".env.example", ".env.sample", ".env.template"):
        path = source / name
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            match = ENV_KEY_RE.match(line)
            if match:
                keys.append(match.group(1))
        break
    return keys


def secret_store(skill_name: str) -> Path:
    return secrets_dir() / f"{skill_name}.env"


def read_store(skill_name: str) -> dict:
    path = secret_store(skill_name)
    values = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = ENV_KEY_RE.match(line)
        if match:
            values[match.group(1)] = match.group(2)
    return values


def write_store(skill_name: str, updates: dict) -> Path:
    path = secret_store(skill_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    values = read_store(skill_name)
    values.update(updates)
    lines = [f"# {skill_name} secrets — 由 mas-install-skill 维护，勿提交到仓库。"]
    lines += [f"{key}={value}" for key, value in sorted(values.items())]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def secret_status(skill: dict, source: Path) -> dict:
    required = read_env_example(source)
    values = read_store(skill["name"])
    missing = [key for key in required if not values.get(key)]
    return {"required": required, "missing": missing, "store": str(secret_store(skill["name"]))}


# ---------------------------------------------------------------------------
# 安装状态
# ---------------------------------------------------------------------------

def state_path() -> Path:
    return state_dir() / "installed.json"


def load_state() -> dict:
    path = state_path()
    if not path.is_file():
        return {"version": STATE_VERSION, "installs": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {"version": STATE_VERSION, "installs": []}
    data.setdefault("installs", [])
    return data


def save_state(data: dict) -> None:
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def record_install(entry: dict) -> None:
    data = load_state()
    key = (entry["agent"], entry["scope"], entry["skill"], entry["target"])
    data["installs"] = [i for i in data["installs"]
                        if (i.get("agent"), i.get("scope"), i.get("skill"), i.get("target")) != key]
    data["installs"].append(entry)
    save_state(data)


def drop_install(entry: dict) -> None:
    data = load_state()
    data["installs"] = [i for i in data["installs"] if i != entry]
    save_state(data)


# ---------------------------------------------------------------------------
# agent / 目标路径
# ---------------------------------------------------------------------------

def choose_agents(args, agents: dict, interactive: bool) -> list[str]:
    detected = [name for name, spec in agents.items()
                if name != "shared" and agent_is_installed(spec)]
    if args.agent:
        raw = args.agent
        if raw == "all":
            return detected
        return [a.strip() for a in raw.split(",") if a.strip()]
    if interactive and sys.stdin.isatty():
        print("检测到这些 agent：" + ", ".join(detected))
        answer = input("安装到哪些 agent？（逗号分隔，all 表示全部检测到的）：").strip()
        if answer in ("all", ""):
            return detected
        return [a.strip() for a in answer.split(",") if a.strip()]
    raise SystemExit("需要 --agent（可用值：" + ", ".join(detected) + "，或 all）")


def resolve_target(agent: str, scope: str, agents: dict, project_root: Path) -> Path:
    if scope == "shared":
        agent = "shared"
    spec = agents.get(agent)
    if not spec:
        raise SystemExit(f"config/agents.yaml 中没有 agent：{agent}")
    scopes = spec.get("scopes") or {}
    if scope == "shared":
        raw = scopes.get("user")
    elif scope == "project":
        raw = scopes.get("project")
    else:
        raw = scopes.get("user") or scopes.get("alternate_user")
    if not raw:
        raise SystemExit(f"{agent} 没有定义 {scope} scope")
    if scope == "project" and not (str(raw).startswith("~") or os.path.isabs(str(raw))):
        path = project_root / str(raw)
    else:
        path = expand(raw)
    return path


# ---------------------------------------------------------------------------
# 安装
# ---------------------------------------------------------------------------

def prepare_source(repo: Path, skill: dict, args) -> tuple[Path | None, str]:
    """返回 (source, 说明)。source 为 None 表示需要用户按官方方式手动安装。"""
    if skill["kind"] not in ("upstream", "upstream-bundle"):
        return skill["path"], "local"
    install = skill["meta"].get("install") or {}
    preferred = install.get("preferred", "git")
    hint = install.get("official_hint") or f"见 {skill['path']}/UPSTREAM.md"
    allow_git = args.upstream_method == "git"
    if preferred == "official" and not allow_git:
        return None, f"official:{hint}"
    cache = fetch_upstream(skill, refresh=getattr(args, "refresh", False))
    if skill["kind"] == "upstream-bundle":
        members = args.member or []
        if not members:
            raise SystemExit(f"{skill['name']} 是 bundle，用 --member 指定要装的 skill"
                             "（可重复或逗号分隔）")
        return cache, "bundle"
    return cache, "upstream"


def install_one(repo: Path, skill: dict, source: Path, target_name: str, agent: str,
                scope: str, method: str, project_root: Path, agents: dict,
                force: bool, dry_run: bool) -> dict:
    target_dir = resolve_target(agent, scope, agents, project_root)
    target = target_dir / target_name
    source_abs = source.resolve()
    result = {
        "skill": skill["name"], "install_name": target_name, "agent": agent, "scope": scope,
        "method": method, "source": str(source_abs), "target": str(target),
        "status": "planned",
    }

    if target.is_symlink() and target.resolve() == source_abs:
        result["status"] = "already"
        return result
    if (target.exists() or target.is_symlink()) and not force:
        result["status"] = "conflict"
        return result

    if dry_run:
        result["status"] = "dry-run"
        return result

    target_dir.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        # 旧软链不是用户数据，直接替换，避免留下断链备份
        target.unlink()
    elif target.exists():
        backup = target.with_name(target.name + ".bak-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
        final_backup = backup
        i = 1
        while final_backup.exists() or final_backup.is_symlink():
            final_backup = backup.with_name(backup.name + f"-{i}")
            i += 1
        target.rename(final_backup)
        result["backup"] = str(final_backup)

    if method == "copy":
        shutil.copytree(source_abs, target, ignore=IGNORE_COPY, symlinks=False)
    else:
        os.symlink(source_abs, target, target_is_directory=True)
    result["status"] = "installed"
    record_install({
        "skill": skill["name"], "install_name": target_name, "agent": agent,
        "scope": scope, "method": method, "target": str(target),
        "project_root": str(project_root), "source": str(source_abs),
        "installed_at": now(),
        "upstream_ref": (skill["meta"].get("upstream") or {}).get("ref"),
    })
    return result


def skill_choices(repo: Path) -> list[dict]:
    """安装候选：只来自仓库，不扫描用户目录。"""
    installs = load_state().get("installs", [])
    choices = []
    for index, skill in enumerate(discover(repo), 1):
        choices.append({
            "index": str(index),
            "name": skill["name"],
            "domain": skill["domain"],
            "kind": skill["kind"],
            "description": re.sub(r"\s+", " ", str(
                skill["meta"].get("description") or "")).strip(),
            "installed": len([i for i in installs if i.get("skill") == skill["name"]]),
            "path": str(skill["path"]),
            "targets": skill["meta"].get("targets"),
        })
    return choices


def print_choices(choices: list[dict]) -> None:
    print("可安装的 skill：")
    for item in choices:
        desc = item["description"]
        if len(desc) > 56:
            desc = desc[:53] + "..."
        installed = f"已装{item['installed']}" if item["installed"] else ""
        print(f"  {item['index']:>2}) {item['name']:<24} {item['domain']:<10} "
              f"{item['kind']:<16} {installed:<5} {desc}")
    print("\n选择范围：编号（如 1,3）、名称、领域（coding / documents / video / meta）、"
          "类型（local / upstream）或 all。")


def parse_selection(answer: str, choices: list[dict]) -> list[str]:
    answer = answer.strip()
    if not answer or answer.lower() in ("q", "quit", "exit"):
        return []
    names = [c["name"] for c in choices]
    domains = {c["domain"] for c in choices}
    by_index = {c["index"]: c["name"] for c in choices}
    selected: list[str] = []
    skipped_bundles: list[str] = []

    def pick(predicate, allow_bundle=False):
        for item in choices:
            if not predicate(item):
                continue
            if item["kind"] == "upstream-bundle" and not allow_bundle:
                skipped_bundles.append(item["name"])
            else:
                selected.append(item["name"])

    for token in re.split(r"[\s,，]+", answer):
        if not token:
            continue
        low = token.lower()
        if low == "all":
            pick(lambda c: True)
        elif low in domains:
            pick(lambda c: c["domain"] == low)
        elif low in ("local", "upstream", "upstream-bundle"):
            pick(lambda c: c["kind"] == low or
                 (low == "upstream" and c["kind"].startswith("upstream")))
        elif token in by_index:
            pick(lambda c: c["index"] == token, allow_bundle=True)
        elif token in names:
            pick(lambda c: c["name"] == token, allow_bundle=True)
        else:
            raise SystemExit(f"无法识别的选择：{token}；用编号、名称、领域或 all。")
    if skipped_bundles:
        print("提示：bundle 需要用 --member 指定成员，已跳过："
              + ", ".join(dict.fromkeys(skipped_bundles)))
    return list(dict.fromkeys(selected))


def prompt_skills(choices: list[dict]) -> list[str]:
    print_choices(choices)
    try:
        answer = input("\n选择要安装的 skill（编号/名称/领域/all，q 退出）：")
    except EOFError:
        return []
    return parse_selection(answer, choices)


def cmd_install(repo: Path, args) -> int:
    if getattr(args, "pull", False):
        pull_repo(repo, quiet=getattr(args, "json", False))
    if not args.skill:
        choices = skill_choices(repo)
        if not choices:
            raise SystemExit("仓库里没有可安装的 skill。")
        if getattr(args, "json", False):
            print(json.dumps({
                "needs_selection": True,
                "skills": choices,
                "hint": "把列表交给用户选择，然后用 install <skill...> 重新运行",
            }, ensure_ascii=False, indent=2))
            return 0
        if not sys.stdin.isatty():
            print_choices(choices)
            print("\n未指定 skill。把上面的列表给用户选择，再用 "
                  "`install <skill...>` 重新运行。")
            return 0
        args.skill = prompt_skills(choices)
        if not args.skill:
            print("未选择，退出。")
            return 0

    agents = load_agents(repo)
    if args.scope is None:
        if sys.stdin.isatty():
            answer = input("安装范围？user（全局）或 project（当前项目）：").strip() or "user"
            args.scope = answer
        else:
            raise SystemExit("需要 --scope user|project|shared")
    if args.scope not in ("user", "project", "shared"):
        raise SystemExit("--scope 只能是 user、project 或 shared")
    method = args.method or load_yaml(repo / "config" / "agents.yaml").get(
        "defaults", {}).get("method", "symlink")
    if method not in ("symlink", "copy"):
        raise SystemExit("--method 只能是 symlink 或 copy")

    selected = ["shared"] if args.scope == "shared" else choose_agents(
        args, agents, interactive=True)
    if not selected:
        raise SystemExit("没有可安装的 agent：先 --agent 显式指定，或确认对应工具已安装。")
    project_root = Path(args.project_root).expanduser().resolve()
    plan: list[dict] = []
    manual: list[dict] = []
    warnings: list[str] = []

    for agent in selected:
        if agent not in agents:
            warnings.append(f"未知 agent：{agent}")
        elif agent != "shared" and not agent_is_installed(agents[agent]):
            warnings.append(f"{agent} 未检测到（{agents[agent].get('detect')} 不存在），仍按配置写入")

    for name in args.skill:
        skill = resolve(repo, name)
        source, source_kind = prepare_source(repo, skill, args)
        if source is None:
            manual.append({"skill": skill["name"], "hint": source_kind})
            continue

        pairs = [(skill["name"], source)]
        if source_kind == "bundle":
            members = []
            for raw in args.member or []:
                members += [m.strip() for m in raw.split(",") if m.strip()]
            pairs = bundle_members(source, members)
        elif source_kind == "upstream":
            pass

        for target_name, source_path in pairs:
            secret = secret_status({**skill, "name": target_name}, source_path)
            if secret["missing"] and args.ask_secrets and sys.stdin.isatty():
                updates = {}
                for key in secret["missing"]:
                    value = getpass.getpass(f"{target_name} 需要 {key}（留空跳过）：")
                    if value:
                        updates[key] = value
                if updates:
                    write_store(target_name, updates)
                    secret = secret_status({**skill, "name": target_name}, source_path)
            if secret["missing"]:
                warnings.append(f"{target_name} 缺少密钥：{', '.join(secret['missing'])}"
                                f"（store: {secret['store']}）")
            for agent in selected:
                if agent not in agents:
                    continue
                plan.append(install_one(repo, skill, source_path, target_name, agent,
                                        args.scope, method, project_root, agents,
                                        args.force, args.dry_run))

    payload = {"plan": plan, "manual": manual, "warnings": warnings,
               "scope": args.scope, "method": method, "project_root": str(project_root)}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"scope={args.scope}  method={method}  project={project_root}")
        for item in plan:
            print(f"[{item['status']:9}] {item['install_name']} -> {item['agent']}: {item['target']}")
            if item.get("backup"):
                print(f"            备份：{item['backup']}")
        for item in manual:
            hint = item["hint"].split(":", 1)[-1]
            print(f"[manual   ] {item['skill']}：上游推荐官方安装，未自动执行。参考：{hint}")
            print("            若接受 git 方式：给 install 加 --upstream-method git")
        for warning in dict.fromkeys(warnings):
            print(f"! {warning}")

    conflicts = [p for p in plan if p["status"] == "conflict"]
    if conflicts:
        print("\n存在冲突，未覆盖。确认替换请加 --force（原目录会备份为 .bak-<时间>）。",
              file=sys.stderr)
        return 2
    return 3 if manual and not plan else 0


def cmd_secrets(repo: Path, args) -> int:
    skill = resolve(repo, args.skill)
    source = skill["path"]
    store_name = skill["name"]
    if skill["kind"].startswith("upstream"):
        upstream = skill["meta"].get("upstream") or {}
        if args.upstream_method == "git":
            source = fetch_upstream(skill)
        else:
            source = cache_dir() / skill["name"] / (upstream.get("subpath") or skill["name"])
            if not source.is_dir():
                print(json.dumps({
                    "skill": skill["name"],
                    "error": "上游尚未缓存；先安装一次或改用 --upstream-method git",
                    "requirements": [],
                }, ensure_ascii=False, indent=2))
                return 0
        if skill["kind"] == "upstream-bundle":
            if not args.member:
                raise SystemExit("bundle 需要 --member 指定 skill")
            hits = sorted(source.rglob(f"{args.member}/SKILL.md"))
            if len(hits) != 1:
                raise SystemExit(f"bundle 中找不到唯一的 skill：{args.member}")
            source = hits[0].parent
            store_name = args.member
    required = read_env_example(source)
    saved_to = None
    unexpected: list[str] = []
    if args.file:
        updates = {}
        for line in Path(args.file).expanduser().read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            match = ENV_KEY_RE.match(line)
            if match:
                updates[match.group(1)] = match.group(2)
        unexpected = [k for k in updates if required and k not in required]
        saved_to = str(write_store(store_name, updates))
    if args.ask and sys.stdin.isatty():
        values = read_store(store_name)
        updates = {}
        for key in required:
            if values.get(key):
                continue
            value = getpass.getpass(f"{key}（留空跳过）：")
            if value:
                updates[key] = value
        if updates:
            saved_to = str(write_store(store_name, updates))

    values = read_store(store_name)
    status = {
        "skill": store_name,
        "store": str(secret_store(store_name)),
        "required": [{"key": key, "present": bool(values.get(key))} for key in required],
        "missing": [key for key in required if not values.get(key)],
    }
    if saved_to:
        status["saved_to"] = saved_to
    if unexpected:
        status["unexpected_keys"] = unexpected
    if args.json or args.check:
        print(json.dumps(status, ensure_ascii=False, indent=2))
    else:
        print(f"skill: {status['skill']}\nstore: {status['store']}")
        if not required:
            print("该 skill 没有声明 .env.example，无需配置密钥。")
        for item in status["required"]:
            print(f"  {'ok     ' if item['present'] else 'missing'} {item['key']}")
        if status["missing"]:
            print("\n用 --file <envfile> 写入，或在终端用 --ask 交互输入。")
    return 0


def cmd_list(repo: Path, args) -> int:
    if getattr(args, "pull", False):
        pull_repo(repo, quiet=getattr(args, "json", False))
    choices = skill_choices(repo)
    installs = load_state().get("installs", [])
    if args.json:
        print(json.dumps({"skills": choices, "installs": installs},
                         ensure_ascii=False, indent=2))
        return 0
    print(f"{'#':>2}  {'skill':26} {'domain':10} {'kind':16} {'已装':4} 说明")
    for item in choices:
        desc = item["description"]
        if len(desc) > 48:
            desc = desc[:45] + "..."
        print(f"{item['index']:>2}  {item['name'][:26]:26} {item['domain']:10} "
              f"{item['kind']:16} {item['installed'] or '':4} {desc}")
    return 0


def cmd_detect(repo: Path, args) -> int:
    agents = load_agents(repo)
    rows = []
    for name, spec in agents.items():
        rows.append({
            "agent": name, "label": spec.get("label", name),
            "installed": agent_is_installed(spec),
            "detect": str(expand(spec.get("detect", ""))) if spec.get("detect") else "",
            "user": str(expand((spec.get("scopes") or {}).get("user", "")))
            if (spec.get("scopes") or {}).get("user") else "",
            "project": (spec.get("scopes") or {}).get("project", ""),
        })
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    print(f"{'agent':14} {'已安装':6} {'user 目录':42} project")
    for row in rows:
        print(f"{row['agent']:14} {'yes' if row['installed'] else 'no':6} "
              f"{row['user'][:42]:42} {row['project']}")
    return 0


def cmd_status(repo: Path, args) -> int:
    installs = load_state().get("installs", [])
    rows = []
    for entry in installs:
        target = Path(entry.get("target", ""))
        source = Path(entry.get("source", ""))
        source_exists = source.exists()
        ok = target.is_symlink() and source_exists and target.resolve() == source.resolve()
        if not ok and entry.get("method") == "copy":
            ok = (target / "SKILL.md").is_file()
        exists = target.exists() or target.is_symlink()
        if ok:
            state = "ok"
        elif target.is_symlink() and not source_exists:
            state = "dangling"
        elif not exists:
            state = "missing"
        else:
            state = "drift"
        rows.append({**entry, "healthy": ok, "exists": exists,
                     "source_exists": source_exists, "state": state})
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    if not rows:
        print("没有通过 mas-install-skill 记录的安装。")
        return 0
    for row in rows:
        mark = row["state"]
        print(f"[{mark:8}] {row['skill']} -> {row['agent']} ({row['scope']}) {row['method']}")
        print(f"          {row['target']} -> {row['source']}")
    return 0


def cmd_uninstall(repo: Path, args) -> int:
    installs = load_state().get("installs", [])
    targets = [i for i in installs if i.get("skill") in args.skill]
    if args.agent:
        wanted = set(args.agent.split(","))
        targets = [i for i in targets if i.get("agent") in wanted]
    if args.scope:
        targets = [i for i in targets if i.get("scope") == args.scope]
    if not targets:
        print("没有匹配的安装记录。")
        return 0
    for item in targets:
        print(f"将移除 {item['skill']} -> {item['agent']} ({item['scope']}): {item['target']}")
    if not args.yes:
        if not sys.stdin.isatty():
            raise SystemExit("非交互环境删除安装需要 --yes")
        if input("确认？[y/N] ").strip().lower() not in ("y", "yes"):
            return 0
    for item in targets:
        target = Path(item["target"])
        source = Path(item.get("source", ""))
        if target.is_symlink():
            if source and target.resolve() == source.resolve():
                target.unlink()
                print(f"已删除软链：{target}")
            else:
                print(f"跳过（软链指向已变化）：{target}")
                continue
        elif target.is_dir() and item.get("method") == "copy":
            shutil.rmtree(target)
            print(f"已删除副本：{target}")
        elif target.exists():
            print(f"跳过（不是软链或副本）：{target}")
            continue
        drop_install(item)
    return 0


def cmd_update(repo: Path, args) -> int:
    installs = load_state().get("installs", [])
    if args.skill:
        installs = [i for i in installs if i.get("skill") in args.skill]
    if not installs:
        print("没有需要更新的安装记录。")
        return 0
    agents = load_agents(repo)
    updated = 0
    for item in installs:
        skill = resolve(repo, item["skill"])
        install_name = item.get("install_name") or item["skill"]
        source = skill["path"]
        if skill["kind"].startswith("upstream"):
            cache = fetch_upstream(skill, refresh=True)
            if skill["kind"] == "upstream-bundle":
                hits = sorted(cache.rglob(f"{install_name}/SKILL.md"))
                if len(hits) != 1:
                    print(f"跳过 {install_name}：上游 bundle 中找不到唯一目录")
                    continue
                source = hits[0].parent
            else:
                source = cache
        project_root = Path(item.get("project_root") or Path(item["target"]).parent)
        if item.get("method") == "symlink":
            target = Path(item["target"])
            if target.is_symlink() and target.resolve() == source.resolve():
                print(f"ok（symlink 自动跟随）：{target}")
            else:
                print(f"drift（重新链接）：{target}")
                install_one(repo, skill, source, install_name, item["agent"], item["scope"],
                            "symlink", project_root, agents, force=True, dry_run=False)
                updated += 1
        else:
            install_one(repo, skill, source, install_name, item["agent"], item["scope"],
                        "copy", project_root, agents, force=True, dry_run=False)
            print(f"updated（copy 重新复制）：{item['target']}")
            updated += 1
    print(f"完成，更新 {updated} 项。")
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="安装 my-agent-skills 中的 skill")
    parser.add_argument("--repo", default=None, help="仓库根目录（默认自动查找）")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("list")
    p.add_argument("--json", action="store_true")
    p.add_argument("--pull", action="store_true", help="先 git pull --ff-only 再列候选")

    p = sub.add_parser("detect")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("install")
    p.add_argument("skill", nargs="*", help="不传时列出可安装的 skill，让用户选择")
    p.add_argument("--agent", default=None, help="all 或逗号分隔，如 claude-code,codex")
    p.add_argument("--scope", default=None, choices=["user", "project", "shared"])
    p.add_argument("--method", default=None, choices=["symlink", "copy"])
    p.add_argument("--project-root", default=".")
    p.add_argument("--upstream-method", default="official", choices=["official", "git"])
    p.add_argument("--member", action="append", help="bundle 中要安装的 skill，可重复")
    p.add_argument("--ask-secrets", action="store_true", help="在终端交互输入缺失的密钥")
    p.add_argument("--pull", action="store_true", help="先 git pull --ff-only 再安装")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("secrets")
    p.add_argument("skill")
    p.add_argument("--check", action="store_true", help="输出 JSON 状态")
    p.add_argument("--json", action="store_true")
    p.add_argument("--file", default=None, help="从 env 文件读取并写入密钥库")
    p.add_argument("--ask", action="store_true", help="在终端交互输入缺失的密钥")
    p.add_argument("--member", default=None, help="bundle 中的 skill 名")
    p.add_argument("--upstream-method", default="git", choices=["official", "git"])

    p = sub.add_parser("status")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("uninstall")
    p.add_argument("skill", nargs="+")
    p.add_argument("--agent", default=None)
    p.add_argument("--scope", default=None, choices=["user", "project", "shared"])
    p.add_argument("--yes", action="store_true")

    p = sub.add_parser("update")
    p.add_argument("skill", nargs="*")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo = find_repo_root(args.repo)
    if args.command == "list":
        return cmd_list(repo, args)
    if args.command == "detect":
        return cmd_detect(repo, args)
    if args.command == "install":
        return cmd_install(repo, args)
    if args.command == "secrets":
        return cmd_secrets(repo, args)
    if args.command == "status":
        return cmd_status(repo, args)
    if args.command == "uninstall":
        return cmd_uninstall(repo, args)
    if args.command == "update":
        return cmd_update(repo, args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
