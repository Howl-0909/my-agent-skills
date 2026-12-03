#!/usr/bin/env python3
"""Validate a .winc/run.json against the rules of Winc's parser.

Checks JSONC syntax, the five supported fields, unknown keys, duplicate names,
and that each cwd exists relative to the project root. Does not start anything.

Usage:
    python3 validate_run_json.py [project-root] [--check-commands] [--json]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

ALLOWED_ENTRY_KEYS = {"name", "command", "args", "cwd", "env"}


def read_text(path: Path) -> str:
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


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


def has_nul(value: str) -> bool:
    return "\0" in value


def command_token(command: str) -> str | None:
    """Return a simple first token when the command is not a shell expression."""
    stripped = command.strip()
    if not stripped:
        return None
    if any(char in stripped for char in "|&;<>()$`"):
        return None
    first = stripped.split()[0]
    if "=" in first or first.startswith(("~", "-")):
        return None
    return first


def validate(path: Path, root: Path, check_commands: bool) -> dict:
    result: dict = {
        "path": str(path),
        "ok": True,
        "errors": [],
        "warnings": [],
        "configurations": [],
    }
    errors: list[str] = result["errors"]
    warnings: list[str] = result["warnings"]

    if not path.is_file():
        errors.append(f"file not found: {path}")
        result["ok"] = False
        return result

    try:
        data = json.loads(strip_jsonc(read_text(path)))
    except json.JSONDecodeError as exc:
        errors.append(f"invalid JSONC: {exc}")
        result["ok"] = False
        return result

    if not isinstance(data, dict):
        errors.append("top level must be an object with a configurations array")
        result["ok"] = False
        return result

    for key in data:
        if key != "configurations":
            errors.append(f"unsupported top-level field: {key}")

    items = data.get("configurations")
    if not isinstance(items, list):
        errors.append("configurations must be an array")
        result["ok"] = False
        return result

    seen_names: dict[str, int] = {}
    for index, item in enumerate(items, start=1):
        where = f"configuration {index}"
        if not isinstance(item, dict):
            errors.append(f"{where}: entry must be an object")
            continue
        for key in item:
            if key not in ALLOWED_ENTRY_KEYS:
                errors.append(f"{where}: unsupported field '{key}'")

        name = item.get("name")
        if not isinstance(name, str) or not name.strip() or has_nul(name):
            errors.append(f"{where}: name must be a non-empty string without NUL")
        else:
            if name in seen_names:
                errors.append(
                    f"{where}: duplicate name '{name}' (first used by configuration {seen_names[name]})"
                )
            else:
                seen_names[name] = index

        command = item.get("command")
        if not isinstance(command, str) or not command.strip() or has_nul(command):
            errors.append(f"{where}: command must be a non-empty string without NUL")

        args = item.get("args", [])
        if not isinstance(args, list) or any(
            not isinstance(arg, str) or has_nul(arg) for arg in args
        ):
            errors.append(f"{where}: args must be an array of strings without NUL")

        cwd = item.get("cwd", None)
        if cwd is not None:
            if not isinstance(cwd, str) or has_nul(cwd):
                errors.append(f"{where}: cwd must be a string without NUL")
            else:
                if os.path.isabs(cwd):
                    warnings.append(
                        f"{where}: cwd '{cwd}' is absolute; relative paths keep the file portable"
                    )
                    resolved = Path(cwd)
                else:
                    resolved = (root / cwd).resolve()
                if not resolved.is_dir():
                    errors.append(f"{where}: cwd does not exist or is not a directory: {resolved}")
                else:
                    try:
                        resolved.relative_to(root.resolve())
                    except ValueError:
                        warnings.append(
                            f"{where}: cwd escapes the project root: {resolved}"
                        )

        env = item.get("env", {})
        if not isinstance(env, dict):
            errors.append(f"{where}: env must be an object of string values")
        else:
            for key, value in env.items():
                if not isinstance(key, str) or not key or "=" in key or has_nul(key):
                    errors.append(
                        f"{where}: invalid env key '{key}' (must be non-empty and contain no '=' or NUL)"
                    )
                if not isinstance(value, str) or has_nul(value):
                    errors.append(f"{where}: env value for '{key}' must be a string without NUL")

        result["configurations"].append(
            {
                "name": name,
                "command": command,
                "args": args if isinstance(args, list) else [],
                "cwd": cwd if isinstance(cwd, str) else None,
            }
        )

        if check_commands and isinstance(command, str) and (isinstance(cwd, str) or cwd is None):
            directory = root / cwd if isinstance(cwd, str) else root
            token = command_token(command)
            if token:
                if token.startswith(("./", "../", "/", "~/")):
                    candidate = Path(os.path.expanduser(token))
                    if not candidate.is_absolute():
                        candidate = directory / candidate
                    if not candidate.exists():
                        warnings.append(
                            f"{where}: command '{token}' is not a file under {directory}"
                        )
                elif shutil.which(token) is None:
                    warnings.append(
                        f"{where}: '{token}' was not found on this process PATH; "
                        "Winc uses an interactive shell, so confirm it there"
                    )

    result["ok"] = not errors
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", default=".", help="project root (default: cwd)")
    parser.add_argument(
        "--file",
        default=None,
        help="path to run.json (default: <root>/.winc/run.json)",
    )
    parser.add_argument(
        "--check-commands",
        action="store_true",
        help="warn when a simple command token is not on PATH",
    )
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    path = Path(args.file) if args.file else root / ".winc" / "run.json"

    result = validate(path, root, args.check_commands)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if result["ok"]:
            print(f"OK: {result['path']} ({len(result['configurations'])} configurations)")
        for warning in result["warnings"]:
            print(f"warning: {warning}")
        for error in result["errors"]:
            print(f"error: {error}")
        if not result["ok"]:
            print(f"FAILED: {len(result['errors'])} error(s)")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
