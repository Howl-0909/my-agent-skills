#!/usr/bin/env python3
"""Verify that file paths and line numbers cited in issue drafts actually exist.

Usage:
    python3 verify_citations.py --root /path/to/repo drafts.md
    python3 verify_citations.py --root /path/to/repo --json drafts.md
    python3 verify_citations.py --root /path/to/repo ./drafts-dir

The checker is deliberately conservative: it ignores obvious placeholders,
globs, URLs, and generated/vendor directories. It only reports a failure when a
looks-like-a-real reference cannot be resolved, which is exactly the signal we
want before creating issues.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

EXTENSIONS = (
    "tsx|ts|jsx|js|mjs|cjs|java|kt|kts|go|py|rb|rs|vue|svelte|php|cs|cpp|cc|cxx|"
    "hpp|h|css|scss|less|html|sql|ya?ml|json|jsonc|md|mdx|sh|bash|zsh|xml|gradle|"
    "toml|properties|conf|env|txt"
)
BACKTICK_RE = re.compile(r"`([^`\n]+)`")
PLAIN_RE = re.compile(
    r"(?<![\w/.\-])"
    r"((?:\.{0,2}/)?(?:[\w@.+\-]+/)+[\w@.+\-]+\.(?:" + EXTENSIONS + r"))"
    r"(?![A-Za-z0-9])"
    r"(?::(\d+)(?:-(\d+))?)?"
)
BACKTICK_PATH_RE = re.compile(
    r"^([^\s`]+?\.(?:" + EXTENSIONS + r"))"
    r"(?![A-Za-z0-9])"
    r"(?::(\d+)(?:-(\d+))?)?$"
)
COMMAND_LINE_RE = re.compile(
    r"^\s*(?:\$\s+)?"
    r"(?:cd|npm|pnpm|yarn|npx|mvn|gradle|go|git|python3?|pytest|make|docker|glab|gh)\b"
)
PLACEHOLDER_MARKERS = (
    "...",
    "*",
    "<",
    ">",
    "{",
    "}",
    "$",
    "~",
    "://",
    "http:",
    "https:",
    "path/to/",
    "your/",
    "xxx",
    "/foo/",
    "/bar/",
)
VENDOR_DIRS = (
    "node_modules/",
    "/dist/",
    "/build/",
    "/target/",
    "/.git/",
    "/vendor/",
    "/coverage/",
)


@dataclass
class Failure:
    source: str
    source_line: int
    reference: str
    reason: str


@dataclass
class Result:
    checked: int
    files: int
    failures: list[Failure]


def iter_markdown(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files.extend(sorted(p for p in path.rglob("*.md") if p.is_file()))
        elif path.is_file():
            files.append(path)
        else:
            print(f"warning: not found: {path}", file=sys.stderr)
    return files


def is_placeholder(reference: str) -> bool:
    lowered = reference.lower()
    return any(marker in lowered for marker in PLACEHOLDER_MARKERS) or any(
        vendor in f"/{lowered}" for vendor in VENDOR_DIRS
    )


def resolve(root: Path, reference: str) -> Path:
    candidate = Path(reference)
    if candidate.is_absolute():
        return candidate
    return root / candidate


def check_reference(
    root: Path, reference: str, line: str | None, end_line: str | None
) -> str | None:
    if is_placeholder(reference):
        return None

    target = resolve(root, reference)
    if not target.is_file():
        return f"file not found: {target}"

    if line is None:
        return None

    try:
        start = int(line)
        end = int(end_line) if end_line else start
    except ValueError:
        return f"invalid line reference: {line}-{end_line}"

    if start < 1 or end < start:
        return f"invalid line range: {line}-{end_line}"

    try:
        total = sum(1 for _ in target.open("r", encoding="utf-8", errors="replace"))
    except OSError as exc:
        return f"cannot read file: {exc}"

    if start > total:
        return f"line {start} exceeds file length ({total} lines)"
    if end > total:
        return f"line {end} exceeds file length ({total} lines)"
    return None


def extract_references(
    text: str, include_plain: bool = True
) -> list[tuple[str, str | None, str | None]]:
    found: list[tuple[str, str | None, str | None]] = []
    seen: set[tuple[str, str | None, str | None]] = set()

    for span in BACKTICK_RE.findall(text):
        match = BACKTICK_PATH_RE.fullmatch(span.strip())
        if not match:
            continue
        key = (match.group(1), match.group(2), match.group(3))
        if key not in seen:
            seen.add(key)
            found.append(key)

    if include_plain:
        for match in PLAIN_RE.finditer(text):
            key = (match.group(1), match.group(2), match.group(3))
            if key not in seen:
                seen.add(key)
                found.append(key)

    return found


def check_file(root: Path, md_file: Path) -> tuple[int, list[Failure]]:
    text = md_file.read_text(encoding="utf-8", errors="replace")
    failures: list[Failure] = []
    checked = 0
    in_fence = False

    for line_number, line_text in enumerate(text.splitlines(), start=1):
        if line_text.strip().startswith("```"):
            in_fence = not in_fence
            continue

        # Fenced blocks and command lines often contain paths relative to a
        # subdirectory (e.g. `npm test -- src/...`) or shell syntax. Only audit
        # inline backticked references there; plain-token scanning is reserved
        # for prose, where the skill requires repo-relative paths.
        include_plain = not in_fence and not COMMAND_LINE_RE.match(line_text)
        for reference, start, end in extract_references(
            line_text, include_plain=include_plain
        ):
            checked += 1
            reason = check_reference(root, reference, start, end)
            if reason:
                failures.append(
                    Failure(
                        source=str(md_file),
                        source_line=line_number,
                        reference=reference
                        + (f":{start}" if start else "")
                        + (f"-{end}" if end else ""),
                        reason=reason,
                    )
                )

    return checked, failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help="Markdown files or directories")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Repository root")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    args = parser.parse_args()

    root = args.root.expanduser().resolve()
    files = iter_markdown([p.expanduser() for p in args.paths])
    if not files:
        print("error: no Markdown files found", file=sys.stderr)
        return 2

    checked = 0
    failures: list[Failure] = []
    for md_file in files:
        file_checked, file_failures = check_file(root, md_file)
        checked += file_checked
        failures.extend(file_failures)

    result = Result(checked=checked, files=len(files), failures=failures)
    if args.json:
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    else:
        if failures:
            print(f"FAIL: {len(failures)} broken reference(s) in {len(files)} file(s)")
            for failure in failures:
                print(
                    f"- {failure.source}:{failure.source_line} "
                    f"-> {failure.reference} ({failure.reason})"
                )
        else:
            print(f"OK: {checked} reference(s) verified in {len(files)} file(s)")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
