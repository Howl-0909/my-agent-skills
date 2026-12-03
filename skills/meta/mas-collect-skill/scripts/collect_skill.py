#!/usr/bin/env python3
"""mas-collect-skill：把本机 agent 目录里的 skill 归档进本仓库。

设计原则：
- 默认 dry-run，只有 --apply 才写仓库。
- 归档前做脱敏；报告只显示命中的类别和位置，不回显原值。
- 有明确上游的 skill 只生成 upstream/<domain>/<name>/UPSTREAM.md，不复制源码。

用法：
    python3 collect_skill.py scan [--json]
    python3 collect_skill.py inspect <name-or-path> [--json]
    python3 collect_skill.py collect <name-or-path> --domain <coding|documents|video|meta>
                                  [--mode auto|local|upstream] [--apply] [--json]
                                  [--repo PATH] [--no-index]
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
from datetime import date
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

# ---------------------------------------------------------------------------
# 仓库与配置
# ---------------------------------------------------------------------------

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv",
    ".idea", ".vscode", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    ".archify", "dist", "build",
}
SKIP_SUFFIXES = {
    ".pyc", ".pyo", ".log", ".sqlite", ".sqlite3", ".db", ".zip", ".tar",
    ".gz", ".tgz", ".bz2", ".xz", ".7z", ".dmg", ".pkg",
}
ENV_FILE_RE = re.compile(r"^\.env($|\.)", re.I)
ENV_TEMPLATE_RE = re.compile(r"\.(example|sample|template|dist|defaults)$", re.I)
SENSITIVE_FILENAMES = {
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "credentials",
    "credentials.json", "cookies.txt", ".netrc", ".npmrc", ".pypirc",
}
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".jks", ".keystore"}


def find_repo_root(start: Path | None = None) -> Path:
    candidates = []
    if start is not None:
        candidates.append(start)
    candidates += [Path.cwd(), Path(__file__).resolve().parent]
    for base in candidates:
        for path in [base, *base.parents]:
            if (path / "config" / "agents.yaml").is_file():
                return path
    raise SystemExit("找不到仓库根目录（缺少 config/agents.yaml）；用 --repo 指定。")


def load_agents(repo: Path) -> dict:
    if yaml is None:
        raise SystemExit("需要 PyYAML：python3 -m pip install pyyaml")
    with open(repo / "config" / "agents.yaml", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return data.get("agents", {})


def expand(path: str) -> Path:
    return Path(os.path.expanduser(str(path)))


# ---------------------------------------------------------------------------
# skill 扫描
# ---------------------------------------------------------------------------

def frontmatter(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}
    if yaml is None:
        return {}
    try:
        data = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def skill_dirs(repo: Path) -> set[str]:
    names = set()
    for pattern in ("skills/*/*", "local-skills/*/*", "upstream/*/*"):
        for path in repo.glob(pattern):
            if path.is_dir():
                names.add(path.name)
    return names


def scan_agent_dirs(repo: Path) -> list[dict]:
    agents = load_agents(repo)
    archived = skill_dirs(repo)
    seen = {}
    for agent, spec in agents.items():
        detect = expand(spec.get("detect", "")) if spec.get("detect") else None
        if not detect or not detect.exists():
            continue
        scopes = spec.get("scopes", {}) or {}
        for scope_name, scope_path in scopes.items():
            if scope_name.startswith("alternate"):
                continue
            root = expand(scope_path)
            if not root.is_dir():
                continue
            for entry in sorted(root.iterdir()):
                if entry.name.startswith(".") or not entry.is_dir():
                    continue
                real = entry.resolve()
                sk = real / "SKILL.md"
                if not sk.is_file():
                    continue
                item = seen.setdefault(entry.name, {
                    "name": entry.name,
                    "paths": [],
                    "agents": [],
                    "real_path": str(real),
                    "real_paths": [],
                    "is_symlink": entry.is_symlink(),
                    "archived": entry.name in archived,
                    "description": (frontmatter(sk).get("description") or "")[:120],
                })
                if str(real) not in item["real_paths"]:
                    item["real_paths"].append(str(real))
                item["paths"].append(str(entry))
                item["agents"].append(agent)
    return sorted(seen.values(), key=lambda x: x["name"].lower())


def find_source(repo: Path, target: str) -> Path:
    direct = Path(target).expanduser()
    if direct.is_dir():
        return direct.resolve()
    matches = [item for item in scan_agent_dirs(repo) if item["name"] == target]
    reals = sorted({path for item in matches for path in item.get("real_paths")
                    or [item["real_path"]]})
    if not reals:
        raise SystemExit(f"找不到 skill：{target}（用 `scan` 查看本机可归档的 skill）")
    if len(reals) > 1:
        raise SystemExit(f"{target} 在多个位置存在，请传路径：\n  " + "\n  ".join(reals))
    return Path(reals[0])


# ---------------------------------------------------------------------------
# 上游线索
# ---------------------------------------------------------------------------

def normalize_repo(url: str) -> str:
    url = url.strip()
    m = re.match(r"git@([^:]+):(.+?)(?:\.git)?$", url)
    if m:
        return f"https://{m.group(1)}/{m.group(2)}"
    url = re.sub(r"\.git$", "", url)
    return url


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def find_upstream_hint(src: Path) -> dict:
    hint: dict = {}
    for filename in ("skill-release.json", ".skill-release.json"):
        data = read_json(src / filename)
        source = data.get("source") or {}
        repo = source.get("repository") or data.get("repository")
        if repo:
            hint.update(repo=repo, subpath=source.get("path") or data.get("path"),
                        ref=source.get("ref") or source.get("branch") or data.get("ref"),
                        license=data.get("license") or source.get("license"),
                        version=data.get("version"))
            break

    pkg = read_json(src / "package.json")
    if pkg:
        repo = pkg.get("repository")
        if isinstance(repo, dict):
            repo = repo.get("url")
        repo = repo or pkg.get("homepage")
        if repo:
            hint.setdefault("repo", repo)
            hint.setdefault("license", pkg.get("license"))
            hint.setdefault("version", pkg.get("version"))

    plugin = read_json(src / ".claude-plugin" / "plugin.json")
    if plugin:
        repo = plugin.get("repository")
        if isinstance(repo, dict):
            repo = repo.get("url")
        hint.setdefault("repo", repo)
        hint.setdefault("license", plugin.get("license"))
        hint.setdefault("version", plugin.get("version"))

    fm = frontmatter(src / "SKILL.md")
    meta = fm.get("metadata") if isinstance(fm.get("metadata"), dict) else {}
    upstream = fm.get("upstream") if isinstance(fm.get("upstream"), dict) else {}
    for candidate in (meta.get("source"), fm.get("source"), upstream.get("repo")):
        if candidate:
            hint.setdefault("repo", candidate)
    for key in ("version", "license"):
        for container in (meta, fm, upstream):
            if container.get(key):
                hint.setdefault(key, container.get(key))

    lockpath = Path.home() / ".agents" / ".skill-lock.json"
    lock = read_json(lockpath)
    entry = (lock.get("skills") or {}).get(src.name) or {}
    if entry.get("sourceType") == "github" and entry.get("sourceUrl"):
        hint.setdefault("repo", entry["sourceUrl"])
        hint.setdefault("ref", entry.get("ref"))
        hint.setdefault("version", entry.get("version"))
    elif entry.get("sourceType") == "well-known" and entry.get("sourceBaseUrl"):
        hint.setdefault("source_url", entry["sourceBaseUrl"])
        hint.setdefault("version", entry.get("version"))

    if hint.get("repo"):
        hint["repo"] = normalize_repo(str(hint["repo"]))
        if not re.match(r"https?://", hint["repo"]):
            hint.pop("repo", None)
    return hint


def guess_license(src: Path, hint: dict) -> str:
    if hint.get("license"):
        return str(hint["license"])
    for name in ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING"):
        path = src / name
        if not path.is_file():
            continue
        try:
            head = path.read_text(encoding="utf-8", errors="ignore")[:800].lower()
        except OSError:
            continue
        if "apache license" in head:
            return "Apache-2.0"
        if "mit license" in head or "permission is hereby granted, free of charge" in head:
            return "MIT"
        if "gnu general public license" in head:
            return "GPL-3.0" if "version 3" in head else "GPL-2.0"
    return "unknown"


# ---------------------------------------------------------------------------
# 脱敏
# ---------------------------------------------------------------------------

class Redactor:
    """按类别替换敏感内容。报告里不保留原值。"""

    def __init__(self, extra_terms: list[str] | None = None):
        self.extra_terms = [t for t in (extra_terms or []) if len(t) >= 3]
        self.patterns = [
            ("private-key", re.compile(
                r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
                re.S), "<REDACTED_PRIVATE_KEY>"),
            ("openai-style-key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), "<REDACTED_API_KEY>"),
            ("github-token", re.compile(
                r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,})\b"),
             "<REDACTED_GITHUB_TOKEN>"),
            ("gitlab-token", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b"), "<REDACTED_GITLAB_TOKEN>"),
            ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "<REDACTED_SLACK_TOKEN>"),
            ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "<REDACTED_AWS_KEY>"),
            ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"), "<REDACTED_GOOGLE_KEY>"),
            ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
             "<REDACTED_JWT>"),
            ("bearer-token", re.compile(r"(?i)\b(Bearer)\s+[A-Za-z0-9._~+/-]{16,}=*"),
             r"\1 <REDACTED_TOKEN>"),
            ("home-path", re.compile(r"(?<![A-Za-z0-9.])/(?:Users|home)/[^/\s\"'`:,;]+"),
             "$HOME"),
            ("windows-home", re.compile(r"[A-Za-z]:\\+Users\\+[^\\\s\"']+"), "%USERPROFILE%"),
            ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "<email>"),
            ("internal-url", re.compile(
                r"https?://(?:[A-Za-z0-9-]+\.)+(?:internal|corp|intranet|intra|lan|localdomain)"
                r"(?:\.(?:[A-Za-z0-9-]+))*(?::\d+)?(?:/[^\s\"'`)]*)?"), "<internal-url>"),
            ("internal-ip", re.compile(
                r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}"
                r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"), "<internal-ip>"),
            ("internal-host", re.compile(
                r"\b(?:[A-Za-z0-9-]+\.)+(?:internal|corp|intranet|intra|lan|localdomain)"
                r"(?:\.(?:[A-Za-z0-9-]+))*\b"), "<internal-host>"),
        ]
        self.assign_re = re.compile(
            r"(?i)(?P<key>\b(?:[A-Za-z0-9]+_)*(?:password|passwd|pwd|secret|token|api[_-]?key"
            r"|access[_-]?key|access[_-]?token|refresh[_-]?token|private[_-]?key"
            r"|client[_-]?secret|auth[_-]?token|cookie|session[_-]?id)\b)"
            r"(?P<keyquote>[\"']?)(?P<sep>\s*[:=]\s*)"
            r"(?P<quote>[\"']?)(?P<value>[^\s\"',;#]{6,})(?P=quote)")
        self.phone_re = re.compile(r"(?<!\d)(1[3-9]\d{9})(?!\d)")
        self.phone_context = re.compile(r"(?i)(phone|tel|mobile|手机|电话|联系方式|联系)")
        self.placeholder = re.compile(
            r"^(?:\$\{.*\}|\$[A-Za-z_][A-Za-z0-9_]*|%[A-Z_]+%|<.*>|"
            r"changeme|change_me|example|placeholder|your[-_].*|xxx+|none|null|true|false)$",
            re.I)

    def _extra(self, text: str, category: str, findings: list[dict], path: str, line: int):
        for term in self.extra_terms:
            if term in text:
                text = text.replace(term, "<user>")
                findings.append(self._finding(path, line, category, term))
        return text

    @staticmethod
    def _finding(path: str, line: int, category: str, masked: str = "") -> dict:
        return {"file": path, "line": line, "category": category, "matched": masked}

    def redact_text(self, text: str, path: str) -> tuple[str, list[dict]]:
        findings: list[dict] = []
        for category, pattern, replacement in self.patterns:
            count = len(pattern.findall(text))
            if count:
                lines = sorted({text[:m.start()].count("\n") + 1
                                for m in pattern.finditer(text)})
                for line in lines[:20]:
                    findings.append(self._finding(path, line, category))
                text = pattern.sub(replacement, text)

        def replace_assign(match: re.Match) -> str:
            value = match.group("value")
            if self.placeholder.match(value):
                return match.group(0)
            if value.startswith(("http://", "https://", "process.env", "os.environ", "env.")):
                return match.group(0)
            key = match.group("key")
            keyquote = match.group("keyquote") or ""
            sep = match.group("sep")
            quote = match.group("quote") or ""
            findings.append(self._finding(
                path, text[:match.start()].count("\n") + 1, "secret-assignment",
                key.strip()))
            return f"{key}{keyquote}{sep}{quote}<REDACTED>{quote}"

        text = self.assign_re.sub(replace_assign, text)

        kept_lines = text.splitlines(keepends=True)
        for lineno, line in enumerate(kept_lines, 1):
            if self.phone_context.search(line):
                new_line, n = self.phone_re.subn("<phone>", line)
                if n:
                    findings.append(self._finding(path, lineno, "phone-number"))
                    kept_lines[lineno - 1] = new_line
            kept_lines[lineno - 1] = self._extra(
                kept_lines[lineno - 1], "personal-identifier", findings, path, lineno)
        return "".join(kept_lines), findings


def looks_binary(data: bytes) -> bool:
    return b"\x00" in data[:8192]


def is_sensitive_filename(name: str) -> bool:
    return name in SENSITIVE_FILENAMES or Path(name).suffix.lower() in SENSITIVE_SUFFIXES


def env_keys(text: str) -> list[str]:
    keys = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key = line.split("=", 1)[0].strip()
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            keys.append(key)
    return keys


def secret_env_references(text: str) -> list[str]:
    pattern = re.compile(
        r"\$\{?([A-Z][A-Z0-9_]*(?:TOKEN|KEY|SECRET|PASSWORD|PASSWD|COOKIE|AUTH)[A-Z0-9_]*)")
    return sorted(set(pattern.findall(text)))


def build_archive_plan(src: Path, redactor: Redactor) -> dict:
    """遍历源 skill，产出 {files: [...], redactions: [...], skipped: [...]}。"""
    files, redactions, skipped, binary = [], [], [], []
    env_keys_all: list[str] = []
    for root, dirs, names in os.walk(src, followlinks=False):
        for name in list(dirs):
            if (Path(root) / name).is_symlink():
                skipped.append({
                    "file": str((Path(root) / name).relative_to(src)),
                    "reason": "符号链接目录，未归档（确认是否需要）",
                })
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS
                   and not (Path(root) / d).is_symlink()]
        for name in sorted(names):
            path = Path(root) / name
            rel = str(path.relative_to(src))
            if name in SKIP_DIRS or name == ".DS_Store":
                continue
            if name.lower().endswith(tuple(SKIP_SUFFIXES)):
                skipped.append({"file": rel, "reason": "cache/log/archive"})
                continue
            if ENV_FILE_RE.match(name) and not ENV_TEMPLATE_RE.search(name):
                try:
                    env_keys_all += env_keys(path.read_text(encoding="utf-8", errors="ignore"))
                except OSError:
                    pass
                skipped.append({"file": rel, "reason": "env-file（值不进入仓库，改为 .env.example）"})
                continue
            if is_sensitive_filename(name):
                skipped.append({"file": rel, "reason": "密钥/凭据文件"})
                continue
            if path.is_symlink():
                target = path.resolve()
                if not str(target).startswith(str(src.resolve())):
                    skipped.append({"file": rel, "reason": f"指向 skill 之外的符号链接：{target}"})
                    continue
            try:
                data = path.read_bytes()
            except OSError as exc:
                skipped.append({"file": rel, "reason": f"读取失败：{exc}"})
                continue
            if looks_binary(data):
                binary.append({"file": rel, "reason": "二进制文件，未扫描内容"})
                files.append({"file": rel, "kind": "binary"})
                continue
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                binary.append({"file": rel, "reason": "非 UTF-8 文本，未扫描内容"})
                files.append({"file": rel, "kind": "binary"})
                continue
            new_text, found = redactor.redact_text(text, rel)
            redactions.extend(found)
            env_keys_all += secret_env_references(text)
            files.append({"file": rel, "kind": "text", "redacted": new_text != text,
                          "redaction_count": len(found), "content": new_text})
    return {
        "files": files,
        "redactions": redactions,
        "skipped": skipped,
        "binary": binary,
        "env_keys": sorted(set(env_keys_all)),
    }


# ---------------------------------------------------------------------------
# 写入
# ---------------------------------------------------------------------------

def upstream_doc(name: str, hint: dict, src: Path, description: str) -> str:
    repo = hint.get("repo") or "<upstream-repo>"
    subpath = hint.get("subpath") or name
    ref = hint.get("ref") or "main"
    license_id = guess_license(src, hint)
    version = hint.get("version") or "unknown"
    description = (description or f"{name}（上游 skill）").replace("\n", " ").strip()
    target_list = "[claude-code, codex, opencode, commandcode, workbuddy]"
    return f"""---
name: {name}
description: {description}
kind: upstream
upstream:
  repo: {repo}
  subpath: {subpath}
  ref: {ref}
  license: {license_id}
  last_seen_version: "{version}"
  checked_at: "{date.today().isoformat()}"
install:
  preferred: official
  fallback: git
targets: {target_list}
---

# {name}（上游指针）

本仓库不保存 {name} 源码副本。安装时优先使用上游官方方式，或从原始仓库的 `{subpath}/` 子目录获取。

## 上游信息

- 仓库：{repo}
- Skill 子目录：`{subpath}/`
- 许可证：{license_id}
- 归档时上游版本：{version}
- 来源路径：`{src}`

## 安装

```sh
# 从本仓库安装（需要允许 git 方式）
mas-install-skill {name} --agent <agent> --scope user --upstream-method git
```

也可以按上游 README 的官方安装方式安装。

## 注意

- 不要把上游源码复制进本仓库。
- `last_seen_version` 只是归档时看到的上游版本，不代表本机已安装版本。
- 许可证为 {license_id}；复制上游代码前先确认许可证要求。
"""


DOMAIN_ORDER = ["coding", "documents", "video", "meta"]
ROOT_HEADER = ["| Skill | 领域 | 类型 | 上游 / 来源 | 状态 |", "|---|---|---|---|---|"]
DOMAIN_HEADER = ["| Skill | 说明 | 状态 |", "|---|---|---|"]


def md_cell(text: str, limit: int = 100) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).replace("|", "\\|").strip()
    # 领域索引只保留“做什么”，去掉后面的触发词说明
    text = re.split(r"。\s*(?:用户说|当用户|即使用户)", text, maxsplit=1)[0]
    return text[:limit - 3] + "..." if len(text) > limit else text


def index_entries(repo: Path) -> list[dict]:
    """从仓库实际内容读取索引条目；local-skills 不进入公开 README。"""
    entries = []
    for path in sorted((repo / "skills").glob("*/*/SKILL.md")):
        fm = frontmatter(path)
        entries.append({
            "name": path.parent.name, "domain": path.parent.parent.name, "kind": "local",
            "description": str(fm.get("description") or ""), "repo_url": "",
        })
    for path in sorted((repo / "upstream").glob("*/*/UPSTREAM.md")):
        fm = frontmatter(path)
        upstream = fm.get("upstream") if isinstance(fm.get("upstream"), dict) else {}
        entries.append({
            "name": path.parent.name, "domain": path.parent.parent.name,
            "kind": str(fm.get("kind") or "upstream"),
            "description": str(fm.get("description") or ""),
            "repo_url": str(upstream.get("repo") or ""),
        })

    def order(entry: dict) -> tuple:
        domain = (DOMAIN_ORDER.index(entry["domain"])
                  if entry["domain"] in DOMAIN_ORDER else len(DOMAIN_ORDER))
        kind = 0 if entry["kind"].startswith("upstream") else 1
        return domain, kind, entry["name"].lower()

    return sorted(entries, key=order)


def root_row(entry: dict) -> str:
    if entry["kind"].startswith("upstream"):
        url = entry["repo_url"]
        label = re.sub(r"^https?://(github\.com/)?", "", url).removesuffix(".git")
        link = f"[{label}]({url})" if url else "见 UPSTREAM.md"
        kind = "upstream bundle" if entry["kind"] == "upstream-bundle" else "upstream"
        return f"| {entry['name']} | {entry['domain']} | {kind} | {link} | 从上游安装 |"
    return f"| {entry['name']} | {entry['domain']} | local | 本仓库 | 可用 |"


def domain_row(entry: dict) -> str:
    filename = "UPSTREAM.md" if entry["kind"].startswith("upstream") else "SKILL.md"
    status = "从上游安装" if entry["kind"].startswith("upstream") else "可用"
    return (f"| [{entry['name']}]({entry['name']}/{filename}) | "
            f"{md_cell(entry['description'])} | {status} |")


def rebuild_table(text: str, header: list[str], rows: list[str],
                  marker: str = "## Skill 索引") -> str:
    """整段重建索引表；保留表格前后的说明文字和章节。"""
    lines = text.splitlines()
    if marker not in lines:
        body = text.rstrip()
        prefix = body + "\n\n" if body else ""
        return prefix + marker + "\n\n" + "\n".join(header + rows) + "\n"
    start = lines.index(marker)
    cursor = start + 1
    while cursor < len(lines) and lines[cursor].strip() == "":
        cursor += 1
    while cursor < len(lines) and lines[cursor].lstrip().startswith("|"):
        cursor += 1
    rest = lines[cursor:]
    new_lines = lines[:start + 1] + [""] + header + rows
    if rest:
        if rest[0].strip() != "":
            new_lines.append("")
        new_lines += rest
    return "\n".join(new_lines).rstrip() + "\n"


def sync_readme(repo: Path, check: bool = False) -> list[str]:
    """按仓库实际内容重建根 README 与领域 README 的索引，返回变更文件。"""
    entries = index_entries(repo)
    targets: list[tuple[Path, str]] = []
    root = repo / "README.md"
    if root.is_file():
        targets.append((root, rebuild_table(root.read_text(encoding="utf-8"),
                                            ROOT_HEADER,
                                            [root_row(e) for e in entries])))

    for domain in sorted({p.parent.name for p in (repo / "skills").glob("*")
                          if p.is_dir()} | {e["domain"] for e in entries}):
        local_rows = [domain_row(e) for e in entries
                      if e["domain"] == domain and e["kind"] == "local"]
        path = repo / "skills" / domain / "README.md"
        if path.is_file() and (local_rows or "## Skill 索引" in path.read_text(encoding="utf-8")):
            targets.append((path, rebuild_table(path.read_text(encoding="utf-8"),
                                                DOMAIN_HEADER, local_rows)))

        upstream_rows = [domain_row(e) for e in entries
                         if e["domain"] == domain and e["kind"].startswith("upstream")]
        path = repo / "upstream" / domain / "README.md"
        if path.is_file() and (upstream_rows or "## Skill 索引" in path.read_text(encoding="utf-8")):
            targets.append((path, rebuild_table(path.read_text(encoding="utf-8"),
                                                DOMAIN_HEADER, upstream_rows)))

    changed = []
    for path, new_text in targets:
        old_text = path.read_text(encoding="utf-8")
        if old_text != new_text:
            if not check:
                path.write_text(new_text, encoding="utf-8")
            changed.append(str(path.relative_to(repo)))
    return changed


def check_existing(repo: Path, name: str) -> list[str]:
    """仓库中已归档的同名 skill。local-skills/ 是私有暂存区，不算已归档。"""
    hits = []
    for pattern in ("skills/*/{}".format(name), "upstream/*/{}".format(name)):
        hits += [str(p.relative_to(repo)) for p in repo.glob(pattern)]
    return hits


def remove_existing(repo: Path, rels: list[str], src: Path) -> None:
    """删除 --force 要覆盖的旧目录；绝不删除源目录本身。"""
    src = src.resolve()
    for rel in rels:
        path = (repo / rel).resolve()
        if path == src or src.is_relative_to(path):
            continue
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()


def git(repo: Path, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def commit_paths(repo: Path, paths: list[str], message: str) -> dict:
    """只提交指定路径，不碰用户其他改动。"""
    if git(repo, ["rev-parse", "--is-inside-work-tree"]).returncode != 0:
        return {"status": "skipped", "reason": "not a git repository"}
    paths = [p for p in dict.fromkeys(paths) if p]
    add = git(repo, ["add", "--", *paths])
    if add.returncode != 0:
        return {"status": "failed", "error": add.stderr.strip()}
    if not git(repo, ["diff", "--cached", "--name-only", "--", *paths]).stdout.strip():
        return {"status": "skipped", "reason": "no staged changes"}
    proc = git(repo, ["commit", "-m", message, "--", *paths])
    if proc.returncode != 0:
        return {"status": "failed", "error": (proc.stderr or proc.stdout).strip()}
    sha = git(repo, ["rev-parse", "--short", "HEAD"]).stdout.strip()
    return {"status": "committed", "sha": sha, "message": message, "paths": paths}


def commit_archive(repo: Path, name: str, domain: str, paths: list[str],
                   message: str | None = None) -> dict:
    return commit_paths(repo, paths, message or f"feat({domain}): archive {name} skill")


def push_archive(repo: Path) -> dict:
    branch = git(repo, ["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    if not branch or branch == "HEAD":
        return {"status": "skipped", "reason": "detached HEAD"}
    upstream = git(repo, ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"])
    if upstream.returncode != 0:
        proc = git(repo, ["push", "-u", "origin", branch])
    else:
        proc = git(repo, ["push"])
    if proc.returncode != 0:
        return {"status": "failed", "error": (proc.stderr or proc.stdout).strip(),
                "branch": branch}
    return {"status": "pushed", "branch": branch}


# ---------------------------------------------------------------------------
# 命令
# ---------------------------------------------------------------------------

def personal_terms() -> list[str]:
    """本地用户名等个人信息，归档时替换为 <user>。"""
    terms = []
    try:
        terms.append(getpass.getuser())
    except Exception:  # pragma: no cover
        pass
    home_name = Path.home().name
    if home_name not in ("home", "users", "root", "~"):
        terms.append(home_name)
    return [t for t in terms if len(t) >= 3]


def cmd_scan(repo: Path, as_json: bool) -> int:
    items = scan_agent_dirs(repo)
    if as_json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return 0
    if not items:
        print("没有在已安装的 agent 目录中找到 skill。")
        return 0
    print(f"{'skill':30} {'agent':22} {'已归档':6} 路径")
    for item in items:
        print(f"{item['name'][:30]:30} {','.join(item['agents'])[:22]:22} "
              f"{'yes' if item['archived'] else 'no':6} {item['real_path']}")
    return 0


def cmd_inspect(repo: Path, target: str, as_json: bool) -> int:
    src = find_source(repo, target)
    hint = find_upstream_hint(src)
    redactor = Redactor(personal_terms())
    plan = build_archive_plan(src, redactor)
    info = {
        "name": src.name,
        "source": str(src),
        "upstream_hint": hint,
        "classification": "upstream" if hint.get("repo") or hint.get("source_url") else "local",
        "license_guess": guess_license(src, hint),
        "files": [f["file"] for f in plan["files"]],
        "redactions": plan["redactions"],
        "skipped": plan["skipped"],
        "binary": plan["binary"],
        "env_keys": plan["env_keys"],
        "existing": check_existing(repo, src.name),
    }
    if as_json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0
    print(f"skill: {info['name']}\n来源: {info['source']}\n分类: {info['classification']}")
    if hint:
        print(f"上游线索: {json.dumps(hint, ensure_ascii=False)}")
    print(f"文件: {len(info['files'])}  需脱敏命中: {len(info['redactions'])}  "
          f"跳过: {len(info['skipped'])}  二进制: {len(info['binary'])}")
    if info["existing"]:
        print(f"仓库中已存在: {', '.join(info['existing'])}（用 --apply 需要 --force）")
    for finding in info["redactions"][:40]:
        print(f"  - {finding['file']}:{finding['line']} [{finding['category']}]")
    for item in info["skipped"]:
        print(f"  - 跳过 {item['file']}: {item['reason']}")
    if info["env_keys"]:
        print(f"需要配置的环境变量: {', '.join(info['env_keys'])}")
    return 0


def cmd_collect(repo: Path, target: str, domain: str, mode: str, apply: bool,
                as_json: bool, no_index: bool, force: bool,
                commit: bool = True, push: bool = True,
                commit_message: str | None = None) -> int:
    src = find_source(repo, target)
    name = src.name
    if src.resolve().is_relative_to(repo.resolve()) and not src.resolve().is_relative_to(
            repo.resolve() / "local-skills"):
        raise SystemExit(f"源目录已在仓库内：{src}；skills/ 与 upstream/ 中的 skill 无需再次归档。")
    hint = find_upstream_hint(src)
    classification = mode
    if mode == "auto":
        classification = "upstream" if (hint.get("repo") or hint.get("source_url")) else "local"
    existing = check_existing(repo, name)
    if existing and not force:
        raise SystemExit(f"仓库中已存在 {name}：{', '.join(existing)}；确认覆盖请加 --force。")

    result = {"name": name, "source": str(src), "domain": domain,
              "classification": classification, "applied": apply,
              "readme_changed": [], "warnings": []}
    if classification == "local" and not name.startswith("mas-"):
        result["warnings"].append(
            f"命名约定：个人 skill 建议使用 mas- 前缀（当前为 {name}）；"
            "如需改名，先在源目录改好 SKILL.md 的 name 和目录名再归档。")
    description = ""
    if classification == "upstream":
        dest = repo / "upstream" / domain / name / "UPSTREAM.md"
        fm = frontmatter(src / "SKILL.md")
        description = str(fm.get("description") or "")
        content = upstream_doc(name, hint, src, description)
        result["target"] = str(dest.relative_to(repo))
        result["license"] = guess_license(src, hint)
        if apply:
            if existing and force:
                remove_existing(repo, existing, src)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
    else:
        dest = repo / "skills" / domain / name
        description = str(frontmatter(src / "SKILL.md").get("description") or "")
        redactor = Redactor(personal_terms())
        plan = build_archive_plan(src, redactor)
        result["target"] = str(dest.relative_to(repo))
        result["file_count"] = len(plan["files"])
        result["redactions"] = plan["redactions"]
        result["skipped"] = plan["skipped"]
        result["binary"] = plan["binary"]
        result["env_keys"] = plan["env_keys"]
        if apply:
            if existing and force:
                remove_existing(repo, existing, src)
            dest.mkdir(parents=True, exist_ok=True)
            for item in plan["files"]:
                target_path = dest / item["file"]
                target_path.parent.mkdir(parents=True, exist_ok=True)
                if item["kind"] == "text":
                    target_path.write_text(item["content"], encoding="utf-8")
                else:
                    shutil.copy2(src / item["file"], target_path)
                if os.access(src / item["file"], os.X_OK):
                    target_path.chmod(target_path.stat().st_mode | 0o111)
            if plan["env_keys"] and not (dest / ".env.example").exists():
                lines = [
                    "# mas-collect-skill 生成的占位文件：只提交这个文件，不要提交真实 .env。",
                    "# 使用时加载：",
                    '# set -a; . "${MY_AGENT_SKILLS_SECRETS_DIR:-$HOME/.config/my-agent-skills/secrets}/'
                    + name + '.env"; set +a',
                    "",
                ]
                lines += [f"{key}=" for key in plan["env_keys"]]
                (dest / ".env.example").write_text("\n".join(lines) + "\n", encoding="utf-8")

    if apply and not no_index:
        result["readme_changed"] = sync_readme(repo)

    if apply and commit:
        paths = [str(dest.relative_to(repo)), *result["readme_changed"]]
        result["commit"] = commit_archive(repo, name, domain, paths, commit_message)
        if push and result["commit"].get("status") == "committed":
            result["push"] = push_archive(repo)

    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    print(f"{'已写入' if apply else 'DRY-RUN（加 --apply 写入）'}: {result['target']}")
    print(f"分类: {classification}  领域: {domain}")
    for warning in result["warnings"]:
        print(f"! {warning}")
    if classification == "local":
        print(f"文件: {result['file_count']}  脱敏命中: {len(result['redactions'])}")
        for finding in result["redactions"][:40]:
            print(f"  - {finding['file']}:{finding['line']} [{finding['category']}]")
        for item in result["skipped"][:20]:
            print(f"  - 跳过 {item['file']}: {item['reason']}")
        if result["env_keys"]:
            print(f"需要配置的环境变量: {', '.join(result['env_keys'])}")
    else:
        print(f"许可证推断: {result['license']}（确认后修正 UPSTREAM.md）")
        if result["license"] == "unknown":
            print("  ! 未能识别许可证，提交前手动补齐。")
    if result["readme_changed"]:
        print(f"README 已同步: {', '.join(result['readme_changed'])}")
    elif apply and not no_index:
        print("README 已是最新")

    failed = False
    if result.get("commit"):
        info = result["commit"]
        if info["status"] == "committed":
            print(f"已提交: {info['sha']} {info['message']}")
        elif info["status"] == "skipped":
            print(f"未提交: {info['reason']}")
        else:
            failed = True
            print(f"! 提交失败: {info.get('error', 'unknown error')}")
    if result.get("push"):
        info = result["push"]
        if info["status"] == "pushed":
            print(f"已推送: origin/{info['branch']}")
        else:
            failed = True
            print(f"! 推送失败（本地提交已保留）: {info.get('error') or info.get('reason')}")
    return 4 if failed else 0


def cmd_sync_readme(repo: Path, args) -> int:
    changed = sync_readme(repo, check=args.check)
    result = {"changed": changed, "check": args.check}
    failed = False

    if changed and not args.check and not args.no_commit:
        result["commit"] = commit_paths(
            repo, changed, args.commit_message or "docs: sync skill index")
        if not args.no_push and result["commit"].get("status") == "committed":
            result["push"] = push_archive(repo)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if changed:
            print(("需要更新: " if args.check else "已同步: ") + ", ".join(changed))
        else:
            print("README 已是最新")
        info = result.get("commit")
        if info:
            if info["status"] == "committed":
                print(f"已提交: {info['sha']} {info['message']}")
            elif info["status"] == "skipped":
                print(f"未提交: {info['reason']}")
            else:
                failed = True
                print(f"! 提交失败: {info.get('error', 'unknown error')}")
        info = result.get("push")
        if info:
            if info["status"] == "pushed":
                print(f"已推送: origin/{info['branch']}")
            else:
                failed = True
                print(f"! 推送失败（本地提交已保留）: {info.get('error') or info.get('reason')}")
    return 4 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="归档本机 skill 到 my-agent-skills 仓库")
    parser.add_argument("--repo", default=None, help="仓库根目录（默认自动查找）")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="扫描本机 agent 目录")
    p_scan.add_argument("--json", action="store_true")

    p_inspect = sub.add_parser("inspect", help="查看某个 skill 的归档计划")
    p_inspect.add_argument("target")
    p_inspect.add_argument("--json", action="store_true")

    p_collect = sub.add_parser("collect", help="归档一个 skill")
    p_collect.add_argument("target")
    p_collect.add_argument("--domain", required=True,
                           choices=["coding", "documents", "video", "meta"])
    p_collect.add_argument("--mode", default="auto", choices=["auto", "local", "upstream"])
    p_collect.add_argument("--apply", action="store_true")
    p_collect.add_argument("--json", action="store_true")
    p_collect.add_argument("--no-index", action="store_true")
    p_collect.add_argument("--no-commit", action="store_true", help="只写文件，不创建提交")
    p_collect.add_argument("--no-push", action="store_true", help="提交但不推送")
    p_collect.add_argument("--commit-message", default=None, help="自定义提交信息")
    p_collect.add_argument("--force", action="store_true", help="覆盖仓库中同名 skill")

    p_sync = sub.add_parser("sync-readme", help="按实际 skill 重建 README 索引")
    p_sync.add_argument("--check", action="store_true", help="只检查，不写文件")
    p_sync.add_argument("--json", action="store_true")
    p_sync.add_argument("--no-commit", action="store_true", help="只写文件，不创建提交")
    p_sync.add_argument("--no-push", action="store_true", help="提交但不推送")
    p_sync.add_argument("--commit-message", default=None, help="自定义提交信息")

    args = parser.parse_args(argv)
    repo = Path(args.repo).expanduser().resolve() if args.repo else find_repo_root()
    if args.command == "scan":
        return cmd_scan(repo, args.json)
    if args.command == "inspect":
        return cmd_inspect(repo, args.target, args.json)
    if args.command == "collect":
        return cmd_collect(repo, args.target, args.domain, args.mode,
                           args.apply, args.json, args.no_index, args.force,
                           not args.no_commit, not args.no_push, args.commit_message)
    if args.command == "sync-readme":
        return cmd_sync_readme(repo, args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
