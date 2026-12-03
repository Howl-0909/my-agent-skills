#!/usr/bin/env python3
"""迭代计划 Excel 读写。

读取：用 openpyxl 读取「迭代概览」「迭代甘特图」的计算值。
写回：不解压重排整个工作簿，只在 sheet XML 里替换 H/I 单元格，
      从而完整保留条件格式（甘特条、状态配色、进度数据条）和打印设置。
"""

from __future__ import annotations

import datetime as _dt
import os
import re
import shutil
import tempfile
import warnings
import zipfile

warnings.filterwarnings("ignore")

OVERVIEW_SHEET = "迭代概览"
GANTT_SHEET = "迭代甘特图"
FIRST_ROW, LAST_ROW = 6, 45  # 甘特图表中任务行的范围

# Excel「类型」→ 禅道任务类型
TYPE_TO_ZEN = {
    "开发": "devel",
    "测试": "test",
    "设计": "design",
    "需求": "request",
    "联调": "devel",
    "修复": "devel",
    "发布": "devel",
    "其他": "misc",
}
# Excel「优先级」→ 禅道优先级（禅道只有 1-4）
PRI_TO_ZEN = {"P0": 1, "P1": 2, "P2": 3, "P3": 4}

# 禅道任务状态 → Excel 状态
ZEN_TO_EXCEL_STATUS = {
    "wait": "未开始",
    "doing": "进行中",
    "done": "已完成",
    "closed": "已完成",
    "pause": "已阻塞",
}

EXCEL_STATUSES = ("未开始", "进行中", "已完成", "已阻塞")


def norm_name(value) -> str:
    """把任务名压成单行、去掉多余空白，用于跨系统匹配。"""
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def to_date_str(value):
    if value is None or value == "":
        return None
    if isinstance(value, _dt.datetime):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, _dt.date):
        return value.strftime("%Y-%m-%d")
    s = str(value).strip()
    m = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return s or None


def read_plan(path: str) -> dict:
    """读取迭代计划，返回迭代信息与任务行。"""
    import openpyxl

    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ov = wb[OVERVIEW_SHEET]
    iteration = norm_name(ov["B3"].value)
    start = to_date_str(ov["B5"].value)
    end = to_date_str(ov["B6"].value)
    owner = norm_name(ov["B8"].value)

    ws = wb[GANTT_SHEET]
    rows = []
    for r in range(FIRST_ROW, LAST_ROW + 1):
        name = norm_name(ws.cell(r, 3).value)
        if not name:
            continue
        type_cn = norm_name(ws.cell(r, 5).value)
        pri_cn = norm_name(ws.cell(r, 6).value).upper()
        progress = ws.cell(r, 9).value
        try:
            progress = float(progress) if progress is not None else 0.0
        except (TypeError, ValueError):
            progress = 0.0
        estimate = ws.cell(r, 7).value
        try:
            estimate = float(estimate) if estimate is not None else 0.0
        except (TypeError, ValueError):
            estimate = 0.0
        rows.append(
            {
                "row": r,
                "no": ws.cell(r, 1).value,
                "module": norm_name(ws.cell(r, 2).value),
                "name": name,
                "owner": norm_name(ws.cell(r, 4).value),
                "type_cn": type_cn,
                "type": TYPE_TO_ZEN.get(type_cn, ""),
                "pri_cn": pri_cn,
                "pri": PRI_TO_ZEN.get(pri_cn, 3),
                "estimate": estimate,
                "status": norm_name(ws.cell(r, 8).value),
                "progress": progress,
                "start": to_date_str(ws.cell(r, 10).value),
                "end": to_date_str(ws.cell(r, 11).value),
                "dep": norm_name(ws.cell(r, 12).value),
            }
        )
    wb.close()
    return {"path": path, "iteration": iteration, "start": start, "end": end, "owner": owner, "rows": rows}


def _sheet_xml_path(zf: zipfile.ZipFile, sheet_name: str) -> str:
    wb_xml = zf.read("xl/workbook.xml").decode("utf-8")
    rid = None
    for tag in re.findall(r"<sheet\b[^>]*/>", wb_xml):
        m_name = re.search(r'name="([^"]*)"', tag)
        if m_name and _xml_unescape(m_name.group(1)) == sheet_name:
            m_rid = re.search(r'r:id="([^"]+)"', tag)
            rid = m_rid.group(1) if m_rid else None
            break
    if not rid:
        raise ValueError(f"找不到工作表：{sheet_name}")
    rels = zf.read("xl/_rels/workbook.xml.rels").decode("utf-8")
    for tag in re.findall(r"<Relationship\b[^>]*/>", rels):
        m = re.search(r'Id="([^"]+)"', tag)
        if m and m.group(1) == rid:
            target = re.search(r'Target="([^"]+)"', tag).group(1)
            target = target.lstrip("/")
            return target if target.startswith("xl/") else "xl/" + target
    raise ValueError(f"找不到工作表关系：{sheet_name}")


def _xml_unescape(s: str) -> str:
    return (
        s.replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&apos;", "'")
        .replace("&amp;", "&")
    )


def _xml_escape(s: str) -> str:
    return (
        str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


def _cell_regex(ref: str):
    return re.compile(r'<c r="%s"(?:\s[^>]*)?(?:/>|>.*?</c>)' % re.escape(ref), re.S)


def _style_attr(cell_xml: str) -> str:
    m = re.search(r'\ss="([^"]+)"', cell_xml)
    return f' s="{m.group(1)}"' if m else ""


def _render_cell(ref: str, style: str, value) -> str:
    if isinstance(value, str):
        return f'<c r="{ref}"{style} t="inlineStr"><is><t xml:space="preserve">{_xml_escape(value)}</t></is></c>'
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f'<c r="{ref}"{style}><v>{value}</v></c>'


def patch_status_progress(path: str, updates: dict, backup: bool = True) -> dict:
    """只改甘特图 sheet 的 H（状态）/ I（进度）单元格。

    updates: {行号: {"status": "进行中", "progress": 0.5}}，只写给出的字段。
    返回 {"changed": [...], "backup": 备份路径或 None}
    """
    if not updates:
        return {"changed": [], "backup": None}

    with zipfile.ZipFile(path) as zf:
        sheet_path = _sheet_xml_path(zf, GANTT_SHEET)
        sheet_xml = zf.read(sheet_path).decode("utf-8")
        others = [(info, zf.read(info.filename)) for info in zf.infolist() if info.filename != sheet_path]

    changed = []
    for row, fields in sorted(updates.items()):
        cells = []
        if "status" in fields:
            cells.append(("H", fields["status"]))
        if "progress" in fields:
            cells.append(("I", fields["progress"]))
        for col, value in cells:
            ref = f"{col}{row}"
            cre = _cell_regex(ref)
            m = cre.search(sheet_xml)
            style = _style_attr(m.group(0)) if m else ""
            new_cell = _render_cell(ref, style, value)
            if m:
                if m.group(0) == new_cell:
                    continue
                sheet_xml = sheet_xml[: m.start()] + new_cell + sheet_xml[m.end() :]
            else:
                row_m = re.search(r'<row r="%d"[^>]*>' % row, sheet_xml)
                if not row_m:
                    raise ValueError(f"甘特图表中找不到第 {row} 行")
                end = sheet_xml.index("</row>", row_m.end())
                sheet_xml = sheet_xml[:end] + new_cell + sheet_xml[end:]
            changed.append({"cell": ref, "value": value})

    if not changed:
        return {"changed": [], "backup": None}

    # 让 Excel/WPS 打开时重算「迭代概览」「团队负荷」里的公式
    wb_entry = [x for x in others if x[0].filename == "xl/workbook.xml"]
    if wb_entry:
        info, data = wb_entry[0]
        wb_xml = data.decode("utf-8")
        if "fullCalcOnLoad" not in wb_xml:
            wb_xml = re.sub(r"<calcPr([^>]*?)/>", r'<calcPr\1 fullCalcOnLoad="1"/>', wb_xml, count=1)
        others = [(i, (wb_xml.encode("utf-8") if i.filename == "xl/workbook.xml" else d)) for i, d in others]

    backup_path = None
    if backup:
        backup_path = f"{path}.bak-{_dt.datetime.now():%Y%m%d-%H%M%S}"
        shutil.copy2(path, backup_path)

    fd, tmp = tempfile.mkstemp(suffix=".xlsx", dir=os.path.dirname(os.path.abspath(path)))
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as out:
            for info, data in others:
                out.writestr(info, data)
            out.writestr(sheet_path, sheet_xml.encode("utf-8"))
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

    return {"changed": changed, "backup": backup_path}


def verify_cells(path: str, cells: list) -> dict:
    """写回后读一遍，确认值已落盘。cells: ["H13", "I13"]"""
    import openpyxl

    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb[GANTT_SHEET]
    out = {c: ws[c].value for c in cells}
    wb.close()
    return out
