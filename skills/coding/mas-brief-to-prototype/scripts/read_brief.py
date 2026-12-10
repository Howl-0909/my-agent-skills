#!/usr/bin/env python3
"""把概要需求文件转成 agent 可读的布局报告。

支持 .xlsx/.xlsm、.xls、.docx、.md/.txt、.pdf。
Excel 概念稿的关键信息在“哪个单元格放了什么”，所以脚本同时输出
坐标清单、网格视图和样式线索（填充色、加粗、边框、行列尺寸）。

用法:
    python3 read_brief.py <file> [<file> ...]
    python3 read_brief.py <file> --out .specs/<slug>/brief.raw.txt
    python3 read_brief.py <file> --max-col 24 --max-row 120

依赖: openpyxl（xlsx）、xlrd（xls）、python-docx（docx）。
缺失时脚本只报告缺失项，不自动安装。
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

ELLIPSIS = "…"


def fingerprint_lines(path: Path, kind: str) -> list[str]:
    """Header shared by every reader: stable provenance for drift detection."""
    raw = path.read_bytes()
    stat = path.stat()
    return [
        f"# Brief dump: {path.name}",
        "",
        "## 文件",
        f"- 路径: {path}",
        f"- 类型: {kind}",
        f"- 大小: {stat.st_size} bytes",
        f"- mtime: {datetime.datetime.fromtimestamp(stat.st_mtime).isoformat(timespec='seconds')}",
        f"- sha256: {hashlib.sha256(raw).hexdigest()}",
    ]


def disp_width(text: str) -> int:
    width = 0
    for ch in text:
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def clip(text: str, limit: int) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "⏎")
    if disp_width(text) <= limit:
        return text
    out = ""
    used = 0
    for ch in text:
        w = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if used + w > limit - 1:
            break
        out += ch
        used += w
    return out + ELLIPSIS


def pad(text: str, width: int) -> str:
    return text + " " * max(0, width - disp_width(text))


def cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def col_letter(idx: int) -> str:
    """1-based column index to A/B/.../AA."""
    letters = ""
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def read_xlsx(path: Path, max_col: int, max_row: int) -> str:
    try:
        import openpyxl
    except ImportError:
        return missing_dep("openpyxl", path)

    lines: list[str] = []
    wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
    lines.extend(fingerprint_lines(path, "Excel workbook"))
    lines.append(f"- sheets: {', '.join(wb.sheetnames)}")
    lines.append("")

    for ws in wb.worksheets:
        lines.append(f"## Sheet: {ws.title}")
        merged = [str(r) for r in ws.merged_cells.ranges]
        lines.append(
            f"- 使用范围: {ws.dimensions}（{ws.max_row} 行 x {ws.max_column} 列）"
        )
        if merged:
            lines.append(f"- 合并单元格: {', '.join(merged)}")
        images = len(getattr(ws, "_images", []) or [])
        charts = len(getattr(ws, "_charts", []) or [])
        lines.append(f"- 图片: {images}，图表: {charts}")
        if images:
            lines.append(
                "  - 图片内容无法从 xlsx 读取；若图片承载布局或标注，请向用户要截图/PDF 导出。"
            )

        hidden_rows = [
            str(idx) for idx, dim in ws.row_dimensions.items() if getattr(dim, "hidden", False)
        ]
        hidden_cols = [
            str(letter)
            for letter, dim in ws.column_dimensions.items()
            if getattr(dim, "hidden", False)
        ]
        if hidden_rows:
            lines.append(f"- 隐藏行: {', '.join(hidden_rows[:40])}")
        if hidden_cols:
            lines.append(f"- 隐藏列: {', '.join(hidden_cols[:40])}")
        comments = []
        for row in ws.iter_rows(
            min_row=1,
            max_row=min(ws.max_row, max_row),
            min_col=1,
            max_col=min(ws.max_column, max_col),
        ):
            for cell in row:
                if cell.comment and cell.comment.text:
                    comments.append(f"{cell.coordinate}={cell.comment.text.strip()!r}")
        if comments:
            lines.append(f"- 单元格批注: {' | '.join(comments[:20])}")

        # column widths / row heights hint at the canvas shape
        widths = []
        for letter, dim in sorted(ws.column_dimensions.items(), key=lambda kv: kv[1].min or 0):
            if dim.width and dim.width > 0:
                widths.append(f"{letter}={round(dim.width, 1)}")
        if widths:
            lines.append(f"- 列宽: {', '.join(widths[: max_col * 2])}")
        heights = []
        for idx, dim in sorted(ws.row_dimensions.items()):
            if dim.height and dim.height > 0:
                heights.append(f"{idx}={round(dim.height, 1)}")
        if heights:
            lines.append(f"- 行高: {', '.join(heights[: max_row * 2])}")

        # style clues: fills, bold, borders
        fills: dict[str, list[str]] = {}
        bolds: list[str] = []
        bordered = 0
        for row in ws.iter_rows(
            min_row=1,
            max_row=min(ws.max_row, max_row),
            min_col=1,
            max_col=min(ws.max_column, max_col),
        ):
            for cell in row:
                coord = cell.coordinate
                try:
                    fill = cell.fill
                    if fill is not None and fill.fill_type == "solid":
                        rgb = getattr(fill.start_color, "rgb", None)
                        if isinstance(rgb, str) and rgb.upper() not in (
                            "00000000",
                            "FFFFFFFF",
                        ):
                            fills.setdefault(rgb.upper(), []).append(coord)
                    if cell.font is not None and cell.font.bold:
                        bolds.append(coord)
                    border = cell.border
                    if border is not None and any(
                        side is not None and getattr(side, "style", None)
                        for side in (border.left, border.right, border.top, border.bottom)
                    ):
                        bordered += 1
                except Exception:
                    pass
        style_lines = []
        for color, coords in list(fills.items())[:10]:
            shown = ", ".join(coords[:20])
            more = f" 等 {len(coords)} 格" if len(coords) > 20 else ""
            style_lines.append(f"  - 填充 {color}: {shown}{more}")
        if bolds:
            shown = ", ".join(bolds[:30])
            more = f" 等 {len(bolds)} 格" if len(bolds) > 30 else ""
            style_lines.append(f"  - 加粗: {shown}{more}")
        if bordered:
            style_lines.append(f"  - 带边框单元格: {bordered} 个（可能用于画区域/卡片）")
        if style_lines:
            lines.append("- 样式线索:")
            lines.extend(style_lines)

        # coordinate list
        lines.append("")
        lines.append("### 非空单元格（坐标 = 原文）")
        truncated_rows = ws.max_row > max_row
        truncated_cols = ws.max_column > max_col
        any_value = False
        for row in ws.iter_rows(
            min_row=1,
            max_row=min(ws.max_row, max_row),
            min_col=1,
            max_col=min(ws.max_column, max_col),
        ):
            parts = []
            for cell in row:
                text = cell_text(cell.value)
                if text.strip():
                    parts.append(f"{cell.coordinate}={text!r}")
                    any_value = True
            if parts:
                lines.append(" | ".join(parts))
        if not any_value:
            lines.append("（前 %d 行未读到文本；可能是纯图形/图片，请要截图）" % max_row)
        if truncated_rows or truncated_cols:
            lines.append(
                f"（仅显示前 {max_row} 行 x {max_col} 列；完整范围 {ws.max_row}x{ws.max_column}）"
            )

        # grid view
        lines.append("")
        lines.append("### 网格视图（· = 空；用于理解相对位置）")
        header = ["行"] + [col_letter(c) for c in range(1, min(ws.max_column, max_col) + 1)]
        cell_width = 18
        lines.append(" | ".join(pad(h, cell_width) for h in header))
        for r in range(1, min(ws.max_row, max_row) + 1):
            cells = [pad(str(r), cell_width)]
            for c in range(1, min(ws.max_column, max_col) + 1):
                value = ws.cell(row=r, column=c).value
                text = cell_text(value).strip()
                cells.append(pad(clip(text, cell_width) if text else "·", cell_width))
            if any(x.strip() not in ("·", "") for x in cells[1:]):
                lines.append(" | ".join(cells))
        lines.append("")

    return "\n".join(lines)


def read_xls(path: Path, max_col: int, max_row: int) -> str:
    try:
        import xlrd
    except ImportError:
        return missing_dep("xlrd", path)

    lines = fingerprint_lines(path, "Excel 97-2003")
    try:
        book = xlrd.open_workbook(str(path), formatting_info=True, on_demand=True)
    except Exception:
        book = xlrd.open_workbook(str(path), formatting_info=False)
    lines.append(f"- sheets: {', '.join(book.sheet_names())}")
    lines.append("")
    for sheet in book.sheets():
        lines.append(f"## Sheet: {sheet.name}")
        lines.append(f"- 使用范围: {sheet.nrows} 行 x {sheet.ncols} 列")
        merged = []
        for rlo, rhi, clo, chi in getattr(sheet, "merged_cells", []):
            merged.append(
                f"{col_letter(clo + 1)}{rlo + 1}:{col_letter(chi)}{rhi}"
            )
        if merged:
            lines.append(f"- 合并单元格: {', '.join(merged)}")
        hidden_rows = [
            str(idx + 1)
            for idx, info in getattr(sheet, "rowinfo_map", {}).items()
            if getattr(info, "hidden", False)
        ]
        hidden_cols = [
            col_letter(idx + 1)
            for idx, info in getattr(sheet, "colinfo_map", {}).items()
            if getattr(info, "hidden", False)
        ]
        if hidden_rows:
            lines.append(f"- 隐藏行: {', '.join(hidden_rows[:40])}")
        if hidden_cols:
            lines.append(f"- 隐藏列: {', '.join(hidden_cols[:40])}")
        lines.append("")
        lines.append("### 非空单元格（坐标 = 原文）")
        for r in range(min(sheet.nrows, max_row)):
            parts = []
            for c in range(min(sheet.ncols, max_col)):
                cell = sheet.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_EMPTY:
                    continue
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        value = xlrd.xldate_as_datetime(cell.value, book.datemode)
                        text = value.strftime("%Y-%m-%d %H:%M:%S").rstrip(" 00:00:00")
                    except Exception:
                        text = str(cell.value)
                else:
                    text = cell_text(cell.value)
                if text.strip():
                    parts.append(f"{col_letter(c + 1)}{r + 1}={text!r}")
            if parts:
                lines.append(" | ".join(parts))
        lines.append("")
        lines.append("### 网格视图（· = 空）")
        cell_width = 18
        header = ["行"] + [col_letter(c + 1) for c in range(min(sheet.ncols, max_col))]
        lines.append(" | ".join(pad(h, cell_width) for h in header))
        for r in range(min(sheet.nrows, max_row)):
            cells = [pad(str(r + 1), cell_width)]
            for c in range(min(sheet.ncols, max_col)):
                text = cell_text(sheet.cell(r, c).value).strip()
                cells.append(pad(clip(text, cell_width) if text else "·", cell_width))
            if any(x.strip() not in ("·", "") for x in cells[1:]):
                lines.append(" | ".join(cells))
        lines.append("")
    return "\n".join(lines)


def read_docx(path: Path) -> str:
    try:
        import docx
    except ImportError:
        return missing_dep("python-docx", path)

    lines = fingerprint_lines(path, "Word document")
    document = docx.Document(str(path))
    section = document.sections[0] if document.sections else None
    if section and section.page_width and section.page_height:
        lines.append(
            f"- 页面: {section.page_width}x{section.page_height} twips，"
            f"边距 {section.left_margin}/{section.right_margin}/{section.top_margin}/{section.bottom_margin}"
        )
    lines.append(f"- 内嵌图片: {len(document.inline_shapes)}")
    lines.append(f"- 段落: {len(document.paragraphs)}，表格: {len(document.tables)}")
    lines.append(
        "- 注意: Word 文本框、形状、SmartArt 里的文字无法通过 python-docx 读取；"
        "若原文有这些元素，请向用户要截图/PDF。"
    )
    lines.append("")

    for idx, para in enumerate(document.paragraphs):
        text = para.text.strip()
        if text:
            style = para.style.name if para.style is not None else ""
            lines.append(f"P{idx + 1} [{style}] {text}")

    for t_idx, table in enumerate(document.tables, start=1):
        lines.append("")
        lines.append(f"### 表格 {t_idx}（{len(table.rows)} 行 x {len(table.columns)} 列）")
        for row in table.rows:
            values = []
            seen = set()
            for cell in row.cells:
                key = id(cell._tc)
                if key in seen:
                    continue
                seen.add(key)
                values.append(cell.text.replace("\n", " ⏎ ").strip())
            lines.append("| " + " | ".join(values) + " |")
    lines.append("")
    return "\n".join(lines)


def read_text(path: Path) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    header = "\n".join(fingerprint_lines(path, "文本"))
    return f"{header}\n\n## 内容\n\n{text}\n"


def read_pdf(path: Path) -> str:
    pdftotext = shutil.which("pdftotext")
    header = "\n".join(fingerprint_lines(path, "PDF"))
    if not pdftotext:
        return (
            f"{header}\n\n"
            "未找到 pdftotext。请安装 poppler（macOS: brew install poppler），"
            "或让用户提供 Word/Excel 原文件或页面截图。\n"
        )
    result = subprocess.run(
        [pdftotext, "-layout", str(path), "-"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return f"{header}\n\npdftotext 失败: {result.stderr.strip()}\n"
    return f"{header}\n\n## 文本\n\n{result.stdout}\n"


def missing_dep(package: str, path: Path) -> str:
    return (
        f"# Brief dump: {path.name}\n\n"
        f"读取失败: 缺少 Python 依赖 {package}。\n"
        f"请先安装: python3 -m pip install --user openpyxl xlrd python-docx\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="把概要需求文件转成 agent 可读的布局报告")
    parser.add_argument("files", nargs="+", help="需求文件路径")
    parser.add_argument("--out", help="写入文件而不是 stdout")
    parser.add_argument("--max-col", type=int, default=24, help="最多读取多少列（默认 24）")
    parser.add_argument("--max-row", type=int, default=120, help="最多读取多少行（默认 120）")
    args = parser.parse_args()

    chunks = []
    for raw in args.files:
        path = Path(raw).expanduser()
        if not path.exists():
            chunks.append(f"# {path}\n文件不存在。\n")
            continue
        suffix = path.suffix.lower()
        if suffix in (".xlsx", ".xlsm"):
            chunks.append(read_xlsx(path, args.max_col, args.max_row))
        elif suffix == ".xls":
            chunks.append(read_xls(path, args.max_col, args.max_row))
        elif suffix == ".docx":
            chunks.append(read_docx(path))
        elif suffix in (".md", ".txt", ".csv"):
            chunks.append(read_text(path))
        elif suffix == ".pdf":
            chunks.append(read_pdf(path))
        else:
            chunks.append(
                f"# {path}\n不支持的类型 {suffix}。请转换为 xlsx/docx/md 后再读，"
                "或让用户提供截图。\n"
            )

    output = "\n\n" + ("\n\n" + "=" * 72 + "\n\n").join(chunks)
    if args.out:
        out_path = Path(args.out).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output, encoding="utf-8")
        print(f"written: {out_path}")
    else:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
