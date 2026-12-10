#!/usr/bin/env python3
"""检查 PRD/Spec 的结构、体积、过程性内容与引用。

用法:
    python3 check_prd.py .specs/<slug>/prd.md --root .
    python3 check_prd.py .specs/<slug>/prd.md --root . --final
    python3 check_prd.py .specs/<slug>/issue.md --root . --final --issue

`--final` 用于最终交付：拒绝过程性内容和本地决策编号、检查体积上限、要求第 10/11/12 节存在。
`--issue` 额外要求正文开头是干净的实现说明，没有草稿摘要。

退出码: 0 = 无错误（可能有警告），1 = 有错误。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REQUIRED_SECTIONS = [
    "## 0.",
    "## 1.",
    "## 2.",
    "## 3.",
    "## 4.",
    "## 5.",
    "## 6.",
    "## 7.",
    "## 8.",
    "## 9.",
    "## 10.",
    "## 11.",
    "## 12.",
    "## 13.",
]

PROCESS_MARKERS = [
    "待确认摘要",
    "变更记录",
    "评审轮次",
    "leader 反馈",
    "决策日志",
    "追溯矩阵",
    "原型版本历史",
    "开发交接单",
    ".specs/",
    "brief.md",
    "decisions.md",
]

CITATION_RE = re.compile(
    r"(?<![\w/])([A-Za-z0-9_./-]+\.(?:tsx?|jsx?|java|kt|go|py|sql|ya?ml|json|md|css|scss|xml|gradle|properties|sh))(?::(\d+))?"
)

PLACEHOLDERS = ["待补充", "TBD", "TODO", "【替换：", "【填写"]
SOFT_PLACEHOLDERS = ["XXX", "xxx", "示例值"]


def section_text(lines: list[str], start_prefix: str) -> str:
    """Return text from a heading until the next same-or-higher level heading."""
    start = None
    level = len(start_prefix.split()[0])
    for i, line in enumerate(lines):
        if line.startswith(start_prefix):
            start = i
            break
    if start is None:
        return ""
    out = []
    for line in lines[start + 1 :]:
        if line.startswith("#") and len(line) - len(line.lstrip("#")) <= level:
            break
        out.append(line)
    return "\n".join(out)


def check_sections(lines: list[str], errors: list[str]) -> None:
    positions = []
    for heading in REQUIRED_SECTIONS:
        idx = next((i for i, line in enumerate(lines) if line.startswith(heading)), None)
        if idx is None:
            errors.append(f"缺少章节: {heading}")
        else:
            positions.append((heading, idx))
    ordered = [pos for _, pos in positions]
    if ordered != sorted(ordered):
        errors.append("章节顺序不对：请按 0→13 排列")
    for heading in ("## 10.", "## 11.", "## 12.", "## 13."):
        if not section_text(lines, heading).strip():
            errors.append(f"章节为空: {heading}")


def check_acceptance(lines: list[str], errors: list[str]) -> int:
    text = section_text(lines, "## 9.")
    if not text:
        errors.append("第 9 节（验收标准）为空")
        return 0
    rows = [line for line in text.splitlines() if line.strip().startswith("| AC-")]
    if not rows:
        errors.append("第 9 节没有 AC-xxx 验收标准行")
        return 0
    ids = []
    for row in rows:
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cells) < 4:
            errors.append(f"验收标准列数不足（需要 ID/场景/标准/验证方式）: {row[:60]}")
            continue
        ac_id = cells[0]
        ids.append(ac_id)
        if not cells[2]:
            errors.append(f"{ac_id} 缺少可观察的标准")
        if not cells[3]:
            errors.append(f"{ac_id} 缺少验证方式")
    dupes = {x for x in ids if ids.count(x) > 1}
    if dupes:
        errors.append(f"验收标准 ID 重复: {', '.join(sorted(dupes))}")
    if len(rows) < 3:
        errors.append(f"验收标准偏少（{len(rows)} 条），复杂需求建议至少覆盖主流程/异常/权限")
    return len(rows)


def check_changes(lines: list[str], changes_file: Path | None, errors: list[str], warnings: list[str]) -> int:
    text = section_text(lines, "## 10.")
    if not text.strip():
        errors.append("第 10 节（与已确认原型的差异）为空；没有差异也应写“无”")
        return 0
    rows = [line for line in text.splitlines() if line.strip().startswith("| CHG-")]
    changes_raw = ""
    if changes_file and changes_file.exists():
        changes_raw = changes_file.read_text(encoding="utf-8", errors="replace")
        if "待确认" in changes_raw:
            warnings.append(
                f"{changes_file.name} 仍有“待确认”的行为差异；确认前不要把对应项写进第 10 节，"
                "应转入第 11 节并注明“先按原型/推荐行为做”"
            )
    if not rows:
        if "无" not in text:
            warnings.append("第 10 节既没有 CHG- 行，也没有写“无”")
        if changes_raw and "CHG-" in changes_raw:
            warnings.append(f"{changes_file.name} 有 CHG- 条目，但第 10 节写的是“无”")
        return 0
    for row in rows:
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cells) < 5:
            errors.append(f"差异行缺少列（ID/原型行为/Spec 行为/原因/确认来源）: {row[:60]}")
    return len(rows)


def check_unresolved(lines: list[str], content: str, errors: list[str], warnings: list[str]) -> int:
    text = section_text(lines, "## 11.")
    if not text.strip():
        errors.append("第 11 节（未决问题）为空；没有未决也应写“无”")
        return 0
    rows = [line for line in text.splitlines() if line.strip().startswith("| Q-")]
    conditional = "条件定稿" in content
    if conditional and not rows:
        errors.append("状态为条件定稿，但第 11 节没有 Q- 行")
    if not rows:
        if "无" not in text:
            warnings.append("第 11 节既没有 Q- 行，也没有写“无”")
        return 0
    for row in rows:
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cells) < 5:
            errors.append(f"未决行缺少列（ID/问题/影响/当前处理/需谁确认）: {row[:60]}")
        elif not cells[3]:
            errors.append(f"{cells[0]} 缺少“当前处理（先按什么做）”")
    return len(rows)


def check_process_markers(content: str, final: bool, errors: list[str]) -> None:
    if not final:
        return
    for marker in PROCESS_MARKERS:
        if marker in content:
            errors.append(f"最终交付里出现过程性内容: {marker}")


def check_issue_header(content: str, issue_mode: bool, errors: list[str]) -> None:
    if not issue_mode:
        return
    head = content.lstrip()[:600]
    if "实现 spec" not in head and "以本 issue 为准" not in head:
        errors.append("issue 正文开头缺少“实现 spec / 以本 issue 为准”说明")
    if head.startswith("# 待确认") or "待确认摘要" in head:
        errors.append("issue 正文开头不应包含“待确认摘要”；请移到 issue-preview.md")


def check_decision_refs(lines: list[str], final: bool, errors: list[str], warnings: list[str]) -> None:
    """Final spec should describe behavior, not cite local decision IDs."""
    body = "\n".join(lines)
    unresolved = section_text(lines, "## 11.")
    outside_unresolved = body.replace(unresolved, "")
    refs = sorted(set(re.findall(r"\b[DA]-\d{3}\b", outside_unresolved)))
    if refs:
        msg = (
            "正文引用了本地决策/假设编号（" + ", ".join(refs[:8]) + "）；"
            "最终 spec 用行为描述和确认来源，不依赖 decisions.md"
        )
        (errors if final else warnings).append(msg)
    q_refs = sorted(set(re.findall(r"\bQ-\d{3}\b", outside_unresolved)))
    if q_refs:
        warnings.append(
            "正文引用了未决问题编号（" + ", ".join(q_refs[:8]) + "）；未决项应集中在第 11 节"
        )


def check_placeholders(content: str, errors: list[str], warnings: list[str]) -> None:
    for token in PLACEHOLDERS:
        if token in content:
            errors.append(f"残留占位符: {token}")
    for token in SOFT_PLACEHOLDERS:
        if token in content:
            warnings.append(f"可能残留占位内容: {token}（确认是示例而非未填）")


def check_citations(content: str, root: Path, warnings: list[str]) -> int:
    checked = 0
    seen = set()
    for match in CITATION_RE.finditer(content):
        rel, line_s = match.group(1), match.group(2)
        if rel.startswith(("http://", "https://")):
            continue
        key = (rel, line_s)
        if key in seen:
            continue
        seen.add(key)
        checked += 1
        target = (root / rel).resolve()
        try:
            target.relative_to(root.resolve())
        except ValueError:
            warnings.append(f"引用在仓库外，跳过: {rel}{':' + line_s if line_s else ''}")
            continue
        if not target.exists():
            warnings.append(f"引用文件不存在: {rel}{':' + line_s if line_s else ''}")
            continue
        if line_s:
            try:
                total = sum(1 for _ in target.open("r", encoding="utf-8", errors="replace"))
            except OSError as exc:
                warnings.append(f"无法读取 {rel}: {exc}")
                continue
            if int(line_s) > total:
                warnings.append(f"引用行号超出文件长度: {rel}:{line_s}（文件 {total} 行）")
    if checked > 12:
        warnings.append(f"代码引用 {checked} 处，建议只保留第 12 节的 3–8 个关键入口")
    return checked


def main() -> int:
    parser = argparse.ArgumentParser(description="检查 PRD/Spec 结构")
    parser.add_argument("prd", help="PRD/Spec 文件路径")
    parser.add_argument("--root", default=".", help="仓库根目录，用于校验路径引用")
    parser.add_argument("--final", action="store_true", help="最终交付模式：拒绝过程性内容并检查体积")
    parser.add_argument("--issue", action="store_true", help="issue 正文模式：要求干净开头")
    parser.add_argument("--max-bytes", type=int, default=48_000, help="最终交付硬上限（默认 48000 bytes）")
    parser.add_argument("--target-bytes", type=int, default=40_000, help="建议体积上限，超过只警告（默认 40000 bytes）")
    args = parser.parse_args()

    path = Path(args.prd).expanduser()
    if not path.exists():
        print(f"ERROR: 文件不存在: {path}")
        return 1
    raw = path.read_bytes()
    content = raw.decode("utf-8", errors="replace")
    lines = content.splitlines()
    root = Path(args.root).expanduser().resolve()

    errors: list[str] = []
    warnings: list[str] = []

    check_sections(lines, errors)
    ac_count = check_acceptance(lines, errors)
    changes_file = path.parent / "changes.md"
    change_count = check_changes(lines, changes_file, errors, warnings)
    unresolved = check_unresolved(lines, content, errors, warnings)
    check_process_markers(content, args.final, errors)
    check_issue_header(content, args.issue, errors)
    check_decision_refs(lines, args.final, errors, warnings)
    check_placeholders(content, errors, warnings)
    citations = check_citations(content, root, warnings)

    if args.final and len(raw) > args.max_bytes:
        errors.append(
            f"体积超限: {len(raw)} bytes > 硬上限 {args.max_bytes} bytes；先删过程内容、重复描述和代码现状长文，不要删验收标准"
        )
    elif args.final and len(raw) > args.target_bytes:
        warnings.append(
            f"体积偏大: {len(raw)} bytes > 建议上限 {args.target_bytes} bytes；可再压缩过程性内容和重复描述"
        )

    print(f"Spec: {path}")
    print(
        f"大小: {len(raw)} bytes；验收标准: {ac_count} 条；"
        f"行为差异: {change_count} 条；未决: {unresolved} 条；代码引用: {citations} 处"
    )
    if warnings:
        print("\nWARNINGS:")
        for item in warnings:
            print(f"  - {item}")
    if errors:
        print("\nERRORS:")
        for item in errors:
            print(f"  - {item}")
        return 1
    print("\nOK: 结构检查通过。内容仍需人工复核。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
