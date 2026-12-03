#!/usr/bin/env python3
"""Read-only inventory of a project for generating .winc/run.json.

Never executes project code. Reads manifests and lockfiles, reports candidate
long-running commands, compose services, existing configuration names, and
which tools are available on PATH.

Usage:
    python3 scan_project.py [project-root] [--max-depth N]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "target",
    "dist",
    "build",
    "out",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "vendor",
    ".idea",
    ".gradle",
    ".next",
    ".nuxt",
    ".svelte-kit",
    "coverage",
    ".terraform",
}

LOCKFILES = [
    ("pnpm-lock.yaml", "pnpm"),
    ("yarn.lock", "yarn"),
    ("bun.lockb", "bun"),
    ("bun.lock", "bun"),
    ("package-lock.json", "npm"),
]

NODE_SCRIPT_PRIORITY = [
    ("dev", "high"),
    ("develop", "high"),
    ("start:dev", "high"),
    ("serve", "high"),
    ("develop:server", "high"),
    ("start", "medium"),
    ("watch", "medium"),
]

MAKE_TARGET_NAMES = {"dev", "develop", "run", "serve", "start", "start-dev", "dev-server"}

INFRA_SERVICES = {
    "mysql",
    "mariadb",
    "postgres",
    "postgresql",
    "redis",
    "mongo",
    "mongodb",
    "minio",
    "rabbitmq",
    "kafka",
    "elasticsearch",
    "opensearch",
    "nats",
    "zookeeper",
}

TOOL_NAMES = [
    "node",
    "npm",
    "pnpm",
    "yarn",
    "bun",
    "java",
    "mvn",
    "gradle",
    "go",
    "cargo",
    "python",
    "python3",
    "uv",
    "poetry",
    "pipenv",
    "ruby",
    "bundle",
    "php",
    "dotnet",
    "docker",
    "make",
    "just",
    "task",
]

COMPOSE_NAMES = (
    "docker-compose.yml",
    "docker-compose.yaml",
    "compose.yml",
    "compose.yaml",
)


def read_text(path: Path, limit: int = 400_000) -> str:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            return handle.read(limit)
    except OSError:
        return ""


def strip_jsonc(text: str) -> str:
    """Remove // and /* */ comments outside strings."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_string = False
    escaped = False
    while i < n:
        char = text[i]
        if in_string:
            out.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            i += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            i += 1
            continue
        if char == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] not in "\r\n":
                i += 1
            continue
        if char == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(char)
        i += 1
    return "".join(out)


def load_jsonc(path: Path) -> tuple[object | None, str | None]:
    try:
        return json.loads(strip_jsonc(read_text(path))), None
    except (OSError, json.JSONDecodeError) as exc:
        return None, str(exc)


def rel_posix(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def slug(text: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return value or "app"


def unique_name(base: str, used: set[str]) -> str:
    if base not in used:
        used.add(base)
        return base
    index = 2
    while f"{base}-{index}" in used:
        index += 1
    name = f"{base}-{index}"
    used.add(name)
    return name


def iter_dirs(root: Path, max_depth: int):
    for dirpath, dirnames, filenames in os.walk(root):
        directory = Path(dirpath)
        rel = directory.relative_to(root)
        depth = 0 if rel == Path(".") else len(rel.parts)
        if depth >= max_depth:
            dirnames[:] = []
        else:
            dirnames[:] = sorted(
                name
                for name in dirnames
                if name not in SKIP_DIRS and not name.startswith(".")
            )
        yield directory, rel, filenames


def find_named(root: Path, names: tuple[str, ...], max_depth: int) -> list[Path]:
    found: list[Path] = []
    for directory, _rel, filenames in iter_dirs(root, max_depth):
        for name in names:
            if name in filenames:
                found.append(directory / name)
    return found


def find_lockfile(directory: Path, root: Path) -> str:
    current = directory
    while True:
        for name, manager in LOCKFILES:
            if (current / name).is_file():
                return manager
        if current == root or root not in current.parents:
            break
        current = current.parent
    return "npm"


def node_candidates(manifests: list[Path], root: Path) -> tuple[list[dict], list[dict]]:
    candidates: list[dict] = []
    stacks: list[dict] = []
    for manifest in manifests:
        try:
            data = json.loads(read_text(manifest))
        except json.JSONDecodeError:
            continue
        scripts = data.get("scripts")
        if not isinstance(scripts, dict):
            scripts = {}
        directory = manifest.parent
        rel = rel_posix(directory, root)
        manager = find_lockfile(directory, root)
        if scripts:
            stacks.append(
                {
                    "kind": "node",
                    "dir": rel,
                    "package_manager": manager,
                    "evidence": [rel_posix(manifest, root)],
                }
            )
        for script_name, confidence in NODE_SCRIPT_PRIORITY:
            if script_name not in scripts:
                continue
            command = f"{manager} run {script_name}"
            if manager == "yarn":
                command = f"yarn {script_name}"
            if manager == "bun":
                command = f"bun run {script_name}"
            name = "dev" if rel == "." else f"dev-{slug(rel)}"
            candidates.append(
                {
                    "name": name,
                    "command": command,
                    "args": [],
                    "cwd": "." if rel == "." else rel,
                    "confidence": confidence,
                    "reason": f"{rel_posix(manifest, root)} scripts.{script_name}",
                    "evidence": [rel_posix(manifest, root)],
                }
            )
            break
    return candidates, stacks


def relative_wrapper(directory: Path, wrapper: Path) -> str:
    relative = os.path.relpath(wrapper, directory)
    if not relative.startswith("."):
        relative = "./" + relative
    return relative.replace(os.sep, "/")


def java_candidates(
    poms: list[Path], gradles: list[Path], root: Path
) -> tuple[list[dict], list[dict]]:
    candidates: list[dict] = []
    stacks: list[dict] = []
    for pom in poms:
        text = read_text(pom).lower()
        if "spring-boot" not in text:
            continue
        directory = pom.parent
        rel = rel_posix(directory, root)
        wrapper = directory / "mvnw"
        command = f"{relative_wrapper(directory, wrapper)} spring-boot:run" if wrapper.is_file() else "mvn spring-boot:run"
        stacks.append({"kind": "java", "dir": rel, "evidence": [rel_posix(pom, root)]})
        candidates.append(
            {
                "name": "dev" if rel == "." else f"dev-{slug(rel)}",
                "command": command,
                "args": [],
                "cwd": "." if rel == "." else rel,
                "confidence": "high",
                "reason": "Spring Boot plugin in pom.xml",
                "evidence": [rel_posix(pom, root)],
            }
        )
    for gradle in gradles:
        text = read_text(gradle).lower()
        if "spring" not in text and "bootjar" not in text and "bootrun" not in text:
            continue
        directory = gradle.parent
        rel = rel_posix(directory, root)
        wrapper = directory / "gradlew"
        command = f"{relative_wrapper(directory, wrapper)} bootRun" if wrapper.is_file() else "gradle bootRun"
        stacks.append({"kind": "java", "dir": rel, "evidence": [rel_posix(gradle, root)]})
        candidates.append(
            {
                "name": "dev" if rel == "." else f"dev-{slug(rel)}",
                "command": command,
                "args": [],
                "cwd": "." if rel == "." else rel,
                "confidence": "medium",
                "reason": "Spring Boot plugin in Gradle build",
                "evidence": [rel_posix(gradle, root)],
            }
        )
    return candidates, stacks


def is_go_main(path: Path) -> bool:
    text = read_text(path, 200_000)
    return bool(re.search(r"^\s*package\s+main\b", text, re.M)) and bool(
        re.search(r"^\s*func\s+main\s*\(", text, re.M)
    )


def go_candidates(gomods: list[Path], root: Path) -> tuple[list[dict], list[dict]]:
    candidates: list[dict] = []
    stacks: list[dict] = []
    for gomod in gomods:
        directory = gomod.parent
        rel = rel_posix(directory, root)
        stack = {"kind": "go", "dir": rel, "evidence": [rel_posix(gomod, root)]}
        stacks.append(stack)
        main_files = sorted(directory.glob("*.go"))
        if any(is_go_main(path) for path in main_files):
            candidates.append(
                {
                    "name": "dev" if rel == "." else f"dev-{slug(rel)}",
                    "command": "go run .",
                    "args": [],
                    "cwd": "." if rel == "." else rel,
                    "confidence": "high",
                    "reason": "package main in the module root",
                    "evidence": [rel_posix(gomod, root)],
                }
            )
        cmd_dir = directory / "cmd"
        if cmd_dir.is_dir():
            for child in sorted(cmd_dir.iterdir()):
                if not child.is_dir():
                    continue
                if not any(is_go_main(path) for path in sorted(child.glob("*.go"))):
                    continue
                cwd = "." if rel == "." else rel
                candidates.append(
                    {
                        "name": f"dev-{slug(child.name)}",
                        "command": f"go run ./cmd/{child.name}",
                        "args": [],
                        "cwd": cwd,
                        "confidence": "high",
                        "reason": f"package main in {rel_posix(child, root)}",
                        "evidence": [rel_posix(gomod, root)],
                    }
                )
    return candidates, stacks


def python_candidates(
    manage_files: list[Path], manifests: list[Path], root: Path
) -> tuple[list[dict], list[dict]]:
    candidates: list[dict] = []
    stacks: list[dict] = []
    python = "python3" if shutil.which("python3") else "python"
    for manage in manage_files:
        directory = manage.parent
        rel = rel_posix(directory, root)
        stacks.append({"kind": "python", "dir": rel, "evidence": [rel_posix(manage, root)]})
        candidates.append(
            {
                "name": "dev" if rel == "." else f"dev-{slug(rel)}",
                "command": f"{python} manage.py runserver",
                "args": [],
                "cwd": "." if rel == "." else rel,
                "confidence": "high",
                "reason": "Django manage.py",
                "evidence": [rel_posix(manage, root)],
            }
        )
    for manifest in manifests:
        text = read_text(manifest).lower()
        if not any(name in text for name in ("fastapi", "uvicorn", "flask")):
            continue
        directory = manifest.parent
        rel = rel_posix(directory, root)
        if not any((directory / candidate).is_file() for candidate in ("main.py", "app.py")):
            continue
        module = "app.main:app" if (directory / "app" / "main.py").is_file() else "main:app"
        runner = ""
        if (directory / "uv.lock").is_file():
            runner = "uv run "
        elif (directory / "poetry.lock").is_file():
            runner = "poetry run "
        stacks.append({"kind": "python", "dir": rel, "evidence": [rel_posix(manifest, root)]})
        candidates.append(
            {
                "name": "dev" if rel == "." else f"dev-{slug(rel)}",
                "command": f"{runner}uvicorn {module} --reload",
                "args": [],
                "cwd": "." if rel == "." else rel,
                "confidence": "low",
                "needs_review": True,
                "reason": "ASGI app inferred from layout and dependencies; confirm the module path",
                "evidence": [rel_posix(manifest, root)],
            }
        )
    return candidates, stacks


def rust_candidates(
    manifests: list[Path], root: Path
) -> tuple[list[dict], list[dict]]:
    candidates: list[dict] = []
    stacks: list[dict] = []
    for manifest in manifests:
        text = read_text(manifest)
        directory = manifest.parent
        rel = rel_posix(directory, root)
        stacks.append({"kind": "rust", "dir": rel, "evidence": [rel_posix(manifest, root)]})
        workspace = "[workspace]" in text
        candidates.append(
            {
                "name": "dev" if rel == "." else f"dev-{slug(rel)}",
                "command": "cargo run",
                "args": [],
                "cwd": "." if rel == "." else rel,
                "confidence": "low" if workspace else "medium",
                "needs_review": workspace,
                "reason": "Cargo workspace; choose the package to run" if workspace else "Cargo binary",
                "evidence": [rel_posix(manifest, root)],
            }
        )
    return candidates, stacks


def make_candidates(makefiles: list[Path], root: Path) -> list[dict]:
    candidates: list[dict] = []
    for makefile in makefiles:
        targets = set(
            match.group(1)
            for match in re.finditer(
                r"^([A-Za-z0-9][A-Za-z0-9_.-]*)\s*:(?!=)", read_text(makefile), re.M
            )
        )
        chosen = sorted(targets & MAKE_TARGET_NAMES)
        if not chosen:
            continue
        directory = makefile.parent
        rel = rel_posix(directory, root)
        target = "dev" if "dev" in chosen else chosen[0]
        candidates.append(
            {
                "name": "dev" if rel == "." else f"dev-{slug(rel)}",
                "command": f"make {target}",
                "args": [],
                "cwd": "." if rel == "." else rel,
                "confidence": "medium",
                "reason": f"Makefile target {target}",
                "evidence": [rel_posix(makefile, root)],
            }
        )
    return candidates


def compose_services(text: str) -> list[str]:
    services: list[str] = []
    in_services = False
    for line in text.splitlines():
        if re.match(r"^services:\s*(#.*)?$", line):
            in_services = True
            continue
        if not in_services:
            continue
        if line and not line.startswith((" ", "\t", "#")):
            break
        match = re.match(r"^  ([A-Za-z0-9_.-]+):\s*(#.*)?$", line)
        if match:
            services.append(match.group(1))
    return services


def existing_config(root: Path) -> dict:
    path = root / ".winc" / "run.json"
    result: dict = {"path": str(path), "exists": path.is_file()}
    if not path.is_file():
        return result
    data, error = load_jsonc(path)
    if error:
        result["error"] = error
        return result
    if not isinstance(data, dict) or not isinstance(data.get("configurations"), list):
        result["error"] = "top level must be an object with a configurations array"
        return result
    names: list[str] = []
    for item in data["configurations"]:
        if isinstance(item, dict) and isinstance(item.get("name"), str):
            names.append(item["name"])
    result["names"] = names
    return result


def gitignored(root: Path) -> bool:
    for name in (".gitignore", ".git/info/exclude"):
        path = root / name
        if not path.is_file():
            continue
        for line in read_text(path).splitlines():
            stripped = line.strip()
            if stripped in {".winc", ".winc/", "/.winc", "/.winc/"}:
                return True
    return False


def tool_paths() -> dict[str, str | None]:
    return {name: shutil.which(name) for name in TOOL_NAMES}


def scan(root: Path, max_depth: int) -> dict:
    root = root.resolve()
    notes: list[str] = []
    warnings: list[str] = []

    existing = existing_config(root)
    existing_names = set(existing.get("names", []))
    used_names: set[str] = set()

    candidates: list[dict] = []
    stacks: list[dict] = []

    package_manifests = find_named(root, ("package.json",), max_depth)
    package_candidates, package_stacks = node_candidates(package_manifests, root)
    candidates.extend(package_candidates)
    stacks.extend(package_stacks)

    poms = find_named(root, ("pom.xml",), max_depth)
    gradles: list[Path] = []
    for directory, _rel, filenames in iter_dirs(root, max_depth):
        for name in ("build.gradle", "build.gradle.kts"):
            if name in filenames:
                gradles.append(directory / name)
    java_candidates_list, java_stacks = java_candidates(poms, gradles, root)
    candidates.extend(java_candidates_list)
    stacks.extend(java_stacks)

    gomods = find_named(root, ("go.mod",), max_depth)
    go_candidates_list, go_stacks = go_candidates(gomods, root)
    candidates.extend(go_candidates_list)
    stacks.extend(go_stacks)

    manage_files = find_named(root, ("manage.py",), max_depth)
    python_manifests = find_named(root, ("pyproject.toml", "requirements.txt"), max_depth)
    python_candidates_list, python_stacks = python_candidates(
        manage_files, python_manifests, root
    )
    candidates.extend(python_candidates_list)
    stacks.extend(python_stacks)

    cargo_manifests = find_named(root, ("Cargo.toml",), max_depth)
    rust_candidates_list, rust_stacks = rust_candidates(cargo_manifests, root)
    candidates.extend(rust_candidates_list)
    stacks.extend(rust_stacks)

    makefiles = find_named(root, ("Makefile", "makefile", "GNUmakefile"), max_depth)
    candidates.extend(make_candidates(makefiles, root))

    compose: dict = {"files": [], "services": []}
    for compose_file in find_named(root, COMPOSE_NAMES, max_depth):
        services = compose_services(read_text(compose_file))
        compose["files"].append(rel_posix(compose_file, root))
        for service in services:
            if service not in compose["services"]:
                compose["services"].append(service)

    infra = sorted(
        service
        for service in compose["services"]
        if service.lower() in INFRA_SERVICES
    )
    if infra:
        notes.append(
            "compose provides infrastructure ("
            + ", ".join(infra)
            + "); start it separately, e.g. docker compose up -d "
            + " ".join(infra)
        )
    app_services = sorted(
        service
        for service in compose["services"]
        if service.lower() not in INFRA_SERVICES
    )
    if app_services:
        notes.append(
            "compose also defines application services ("
            + ", ".join(app_services)
            + "); confirm whether development happens on the host or in compose"
        )

    deduped: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    for candidate in candidates:
        key = (candidate["command"], candidate["cwd"], candidate["name"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(candidate)

    for candidate in deduped:
        candidate["conflicts_with_existing"] = candidate["name"] in existing_names
        candidate["name"] = unique_name(candidate["name"], used_names)
        candidate.setdefault("needs_review", False)

    deduped.sort(
        key=lambda item: (
            0 if item["confidence"] == "high" else 1 if item["confidence"] == "medium" else 2,
            item["cwd"],
            item["name"],
        )
    )

    tools = tool_paths()
    if not deduped:
        warnings.append(
            "no run candidates detected; read the project documentation and ask the user for the start command"
        )
    for stack in stacks:
        kind = stack["kind"]
        tool = {
            "node": "node",
            "java": "java",
            "go": "go",
            "python": "python3",
            "rust": "cargo",
        }.get(kind)
        if tool and not tools.get(tool):
            warnings.append(f"{kind} project detected but {tool} is not on PATH")

    readmes = sorted(
        path.name
        for path in root.iterdir()
        if path.is_file() and path.name.lower().startswith("readme")
    ) if root.is_dir() else []

    return {
        "root": str(root),
        "platform": sys.platform,
        "tools": tools,
        "stacks": stacks,
        "candidates": deduped,
        "compose": compose,
        "existing": existing,
        "gitignored": gitignored(root),
        "readmes": readmes,
        "notes": notes,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", default=".", help="project root (default: cwd)")
    parser.add_argument("--max-depth", type=int, default=4, help="directory scan depth")
    args = parser.parse_args()

    root = Path(args.root)
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    print(json.dumps(scan(root, args.max_depth), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
