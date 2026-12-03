#!/usr/bin/env python3
"""示例项目 迭代计划 <-> 禅道 任务同步。

子命令：
  list    查看 Excel 任务行与禅道当前状态
  import  把 Excel 中「开发/测试」任务批量建到禅道迭代
  sync    把禅道状态/进度写回 Excel（只动开发/测试行）
  update  更新「我的」任务状态/进度（禅道 + Excel 同步写）

只依赖 Python 3 标准库 + openpyxl。
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xlsx_io  # noqa: E402

SYNC_TYPES_DEFAULT = "devel,test"  # 只同步开发与测试
WEEKDAY_NAMES = "一二三四五六日"


# --------------------------------------------------------------------------- #
# 配置
# --------------------------------------------------------------------------- #
def _parse_env_file(path):
    cfg = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip().strip('"').strip("'")
    return cfg


def find_env_file(explicit, excel=None):
    if explicit:
        if not os.path.exists(explicit):
            sys.exit(f"环境变量文件不存在：{explicit}")
        return os.path.abspath(explicit)
    if os.environ.get("ZENTAO_ENV_FILE"):
        p = os.path.expanduser(os.environ["ZENTAO_ENV_FILE"])
        if os.path.exists(p):
            return os.path.abspath(p)
    starts = []
    if excel:
        starts.append(os.path.dirname(os.path.abspath(excel)))
    starts.append(os.getcwd())
    for start in starts:
        d = start
        while True:
            p = os.path.join(d, ".zentao.env")
            if os.path.exists(p):
                return p
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    sys.exit(
        "找不到禅道配置文件 .zentao.env。请在与 Excel 同级的项目目录创建，"
        "或通过 --env 指定，内容参见 SKILL.md 的「首次配置」。"
    )


def load_config(env_path):
    file_cfg = _parse_env_file(env_path)
    cfg = dict(file_cfg)
    for k in list(cfg):
        if os.environ.get(k):
            cfg[k] = os.environ[k]
    missing = [k for k in ("ZENTAO_URL", "ZENTAO_ACCOUNT", "ZENTAO_PASSWORD") if not cfg.get(k)]
    if missing:
        sys.exit(f"配置文件 {env_path} 缺少字段：{', '.join(missing)}")
    missing += [k for k in ("ZENTAO_PROJECT", "ZENTAO_EXECUTION", "ZENTAO_ME") if not cfg.get(k)]
    if missing:
        sys.exit(f"配置文件 {env_path} 缺少字段：{', '.join(missing)}")
    cfg["ZENTAO_PROJECT"] = int(cfg["ZENTAO_PROJECT"])
    cfg["ZENTAO_EXECUTION"] = int(cfg["ZENTAO_EXECUTION"])
    cfg["_env_path"] = env_path
    return cfg


def find_excel(explicit):
    if explicit:
        if not os.path.exists(explicit):
            sys.exit(f"Excel 文件不存在：{explicit}")
        return os.path.abspath(explicit)
    here = os.getcwd()
    dirs = [here, os.path.join(here, "迭代计划"), os.path.dirname(here)]
    cands = []
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            if fn.startswith("~$") or fn.startswith(".~") or not fn.lower().endswith(".xlsx"):
                continue
            if "迭代计划" in fn:
                cands.append(os.path.join(d, fn))
    cands = sorted(set(cands), key=os.path.getmtime, reverse=True)
    if len(cands) == 1:
        return cands[0]
    if not cands:
        sys.exit("没有找到 *迭代计划*.xlsx，请用 --excel 指定文件。")
    lines = "\n".join(f"  - {c}" for c in cands[:10])
    sys.exit(f"找到多个迭代计划文件，请用 --excel 指定：\n{lines}")


# --------------------------------------------------------------------------- #
# 禅道 API
# --------------------------------------------------------------------------- #
class ZenTaoError(RuntimeError):
    pass


class ZenTao:
    def __init__(self, url, account, password):
        self.base = url.rstrip("/")
        self.account = account
        self.password = password
        self.token = None

    # -- 底层 ---------------------------------------------------------------
    def _raw(self, method, path, body=None):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("Token", self.token)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read().decode("utf-8", "replace")
                return resp.status, _json_or_text(raw)
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "replace")
            return exc.code, _json_or_text(raw)
        except urllib.error.URLError as exc:
            raise ZenTaoError(f"连接禅道失败：{exc.reason}") from exc

    def login(self):
        status, data = self._raw(
            "POST", "/api.php/v1/tokens", {"account": self.account, "password": self.password}
        )
        if status >= 400 or not isinstance(data, dict) or not data.get("token"):
            raise ZenTaoError(f"登录禅道失败（{status}）：{data}")
        self.token = data["token"]

    def request(self, method, path, body=None):
        if not self.token:
            self.login()
        status, data = self._raw(method, path, body)
        if status == 401:  # token 过期，重新登录一次
            self.login()
            status, data = self._raw(method, path, body)
        if status >= 400:
            raise ZenTaoError(f"{method} {path} -> HTTP {status}: {data}")
        if isinstance(data, dict) and data.get("error") and not data.get("id"):
            raise ZenTaoError(f"{method} {path} -> {data['error']}")
        return data

    # -- 业务 ---------------------------------------------------------------
    def users(self):
        data = self.request("GET", "/api.php/v1/users?limit=500")
        return data.get("users", [])

    def execution(self, execution_id):
        return self.request("GET", f"/api.php/v1/executions/{execution_id}")

    def tasks(self, execution_id):
        out, page = [], 1
        while True:
            data = self.request(
                "GET", f"/api.php/v1/executions/{execution_id}/tasks?limit=500&page={page}"
            )
            batch = data.get("tasks", [])
            out.extend(batch)
            total = data.get("total") or len(out)
            if not batch or len(out) >= total:
                break
            page += 1
        return out

    def get_task(self, task_id):
        return self.request("GET", f"/api.php/v1/tasks/{task_id}")

    def create_task(self, execution_id, payload):
        return self.request("POST", f"/api.php/v1/executions/{execution_id}/tasks", payload)

    def update_task(self, task_id, payload):
        return self.request("PUT", f"/api.php/v1/tasks/{task_id}", payload)

    def start_task(self, task_id, real_started, consumed, left):
        return self.request(
            "POST",
            f"/api.php/v1/tasks/{task_id}/start",
            {"realStarted": real_started, "consumed": consumed, "left": left},
        )

    def finish_task(self, task_id, finished_date, current_consumed=0):
        # 禅道的 currentConsumed 是「本次再消耗」，会累加到已消耗工时
        return self.request(
            "POST",
            f"/api.php/v1/tasks/{task_id}/finish",
            {"finishedDate": finished_date, "currentConsumed": current_consumed, "left": 0},
        )


def _json_or_text(raw):
    try:
        return json.loads(raw)
    except Exception:
        return {"error": raw[:500]}


# --------------------------------------------------------------------------- #
# 映射文件
# --------------------------------------------------------------------------- #
def map_path(excel):
    stem, _ = os.path.splitext(os.path.abspath(excel))
    return stem + ".zentao-map.json"


def load_map(excel):
    p = map_path(excel)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    return {"tasks": {}}


def save_map(excel, data):
    data["updated"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(map_path(excel), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    return map_path(excel)


def map_key(iteration, name):
    return f"{iteration}|{xlsx_io.norm_name(name)}"


# --------------------------------------------------------------------------- #
# 通用
# --------------------------------------------------------------------------- #
def zen_name_for(plan, row, prefix=None):
    prefix = prefix if prefix is not None else f"【{plan['iteration']}】"
    name = row["name"]
    if prefix and not name.startswith(prefix):
        return prefix + name
    return name


def build_desc(plan, row):
    lines = [
        f"模块：{row['module'] or '未分类'}",
        f"类型：{row['type_cn']}",
        f"优先级：{row['pri_cn'] or '未设置'}",
        f"计划状态：{row['status'] or '未开始'}",
        f"计划进度：{int(round(row['progress'] * 100))}%",
        f"来源：{os.path.basename(plan['path'])}",
    ]
    if row["dep"]:
        lines.append(f"依赖/备注：{row['dep']}")
    return "\n".join(lines)


def task_brief(task):
    assigned = task.get("assignedTo") or {}
    return {
        "id": task.get("id"),
        "name": task.get("name"),
        "owner": assigned.get("realname") or assigned.get("account") or "",
        "status": task.get("status"),
        "progress": task.get("progress", 0),
        "estimate": task.get("estimate"),
        "consumed": task.get("consumed"),
        "left": task.get("left"),
        "start": task.get("estStarted"),
        "deadline": task.get("deadline"),
        "type": task.get("type"),
    }


def build_task_index(tasks):
    """按任务名建索引。同名任务优先取未关闭、ID 较大的那条，并返回重复项。"""
    groups = {}
    for task in tasks:
        key = xlsx_io.norm_name(task.get("name"))
        if key:
            groups.setdefault(key, []).append(task)
    chosen, dupes = {}, {}
    for key, group in groups.items():
        group.sort(
            key=lambda t: (
                0 if t.get("status") not in ("closed", "cancel") else 1,
                -(t.get("id") or 0),
            )
        )
        chosen[key] = group[0]
        if len(group) > 1:
            dupes[key] = group
    return chosen, dupes


def desc_core(desc):
    """比较描述时只保留会真实变化的业务行，忽略来源、计划状态/进度等易漂移内容。"""
    text = re.sub(r"<[^>]+>", "", desc or "")
    keep = []
    for line in text.splitlines():
        line = xlsx_io.norm_name(line)
        if line.startswith(("模块：", "类型：", "优先级：", "依赖/备注：")):
            keep.append(line)
    return "\n".join(keep)


def check_execution_window(zt, cfg, plan):
    """计划周期超出禅道执行周期时提醒（燃尽图/延期统计会失真）。"""
    try:
        info = zt.execution(cfg["ZENTAO_EXECUTION"])
    except ZenTaoError:
        return
    end = (info or {}).get("end")
    if plan.get("end") and end and plan["end"] > end:
        print(
            f"! 注意：计划结束日期 {plan['end']} 晚于禅道执行结束日期 {end}，"
            "燃尽图和延期统计会失真，建议在禅道把执行周期调到与计划一致"
        )


def excel_progress_for(task):
    status = task.get("status")
    if status in ("done", "closed"):
        return 1.0
    try:
        return round(float(task.get("progress") or 0) / 100.0, 2)
    except (TypeError, ValueError):
        return 0.0


def resolve_owner(user_map, realname):
    if not realname:
        return None
    if realname in user_map:
        return user_map[realname]
    # 兼容 "本人(Y)" 这类带前缀的写法
    m = re.match(r"^[A-Za-z]:?\s*(.+)$", realname)
    if m and m.group(1) in user_map:
        return user_map[m.group(1)]
    return None


def parse_progress(value):
    if value is None:
        return None
    v = float(value)
    if v > 1:  # 允许传入 50 表示 50%
        v = v / 100.0
    return round(min(max(v, 0.0), 1.0), 2)


# --------------------------------------------------------------------------- #
# list
# --------------------------------------------------------------------------- #
def cmd_list(args, cfg, plan, zt):
    tasks = zt.tasks(cfg["ZENTAO_EXECUTION"])
    by_id = {t["id"]: t for t in tasks}
    by_name, dupes = build_task_index(tasks)
    mapping = load_map(plan["path"])["tasks"]
    types = set(args.types.split(","))

    print(f"迭代：{plan['iteration']}  ({plan['start']} ~ {plan['end']})")
    print(f"禅道执行：{cfg['ZENTAO_EXECUTION']}   Excel：{os.path.basename(plan['path'])}")
    print()
    header = f"{'#':>3} {'行':>3} {'类型':<4} {'负责人':<6} {'禅道ID':>6} {'禅道状态':<8} {'进度':>5}  任务名称"
    print(header)
    print("-" * len(header))
    for row in plan["rows"]:
        if row["type"] not in types:
            continue
        entry = mapping.get(map_key(plan["iteration"], row["name"]))
        task = by_id.get(entry["id"]) if entry else by_name.get(xlsx_io.norm_name(zen_name_for(plan, row)))
        if not task:
            print(f"{str(row['no']):>3} {row['row']:>3} {row['type_cn']:<4} {row['owner']:<6} {'-':>6} {'未创建':<8} {'-':>5}  {row['name']}")
            continue
        t = task_brief(task)
        print(
            f"{str(row['no']):>3} {row['row']:>3} {row['type_cn']:<4} {t['owner']:<6} {t['id']:>6} "
            f"{(t['status'] or ''):<8} {t['progress']:>4}%  {row['name']}"
        )
    return 0


# --------------------------------------------------------------------------- #
# import
# --------------------------------------------------------------------------- #
def cmd_import(args, cfg, plan, zt):
    types = set(args.types.split(","))
    prefix = args.prefix if args.prefix is not None else f"【{plan['iteration']}】"
    user_map = {}
    for u in zt.users():
        user_map[u.get("realname") or u.get("account")] = u.get("account")

    tasks = zt.tasks(cfg["ZENTAO_EXECUTION"])
    by_name, dupes = build_task_index(tasks)

    mapping = load_map(plan["path"])
    mapping.update(
        {
            "url": cfg["ZENTAO_URL"],
            "project": cfg["ZENTAO_PROJECT"],
            "execution": cfg["ZENTAO_EXECUTION"],
            "iteration": plan["iteration"],
            "excel": os.path.basename(plan["path"]),
        }
    )
    errors = []
    created = adopted = updated = skipped = 0

    print(f"迭代：{plan['iteration']}   禅道执行：{cfg['ZENTAO_EXECUTION']}   前缀：{prefix or '（无）'}")
    check_execution_window(zt, cfg, plan)
    if args.dry_run:
        print(">>> DRY RUN：只显示计划，不写禅道、不写映射文件")
    print()

    for row in plan["rows"]:
        if row["type"] not in types:
            skipped += 1
            print(f"  跳过  #{row['no']}  类型={row['type_cn']}  {row['name'][:30]}")
            continue
        owner = resolve_owner(user_map, row["owner"])
        if not owner:
            errors.append(f"#{row['no']} 找不到禅道用户：{row['owner']}")
            print(f"  错误  #{row['no']}  找不到禅道用户「{row['owner']}」")
            continue

        zen_name = zen_name_for(plan, row, prefix)
        payload = {
            "project": cfg["ZENTAO_PROJECT"],
            "execution": cfg["ZENTAO_EXECUTION"],
            "module": 0,
            "type": row["type"],
            "name": zen_name,
            "pri": row["pri"],
            "estimate": row["estimate"],
            "assignedTo": owner,
            "estStarted": row["start"],
            "deadline": row["end"],
            "desc": build_desc(plan, row),
        }
        existing = by_name.get(xlsx_io.norm_name(zen_name))

        if existing:
            group = dupes.get(xlsx_io.norm_name(zen_name))
            if group:
                detail = "，".join(f"#{t['id']}({t.get('status')})" for t in group)
                print(f"  ! 禅道有同名任务 {len(group)} 条：{detail}；本次使用 #{existing['id']}")
            mapping["tasks"][map_key(plan["iteration"], row["name"])] = {
                "id": existing["id"],
                "row": row["row"],
                "owner": row["owner"],
                "type": row["type"],
                "zen_name": zen_name,
                "excel_name": row["name"],
            }
            if args.update:
                changes = _diff_task(existing, payload)
                if changes:
                    updated += 1
                    print(f"  更新  #{row['no']}  禅道#{existing['id']}  {', '.join(changes)}  {row['name'][:30]}")
                    if not args.dry_run:
                        zt.update_task(existing["id"], changes)
                else:
                    adopted += 1
                    print(f"  一致  #{row['no']}  禅道#{existing['id']}  已存在，无需更新")
            else:
                adopted += 1
                print(f"  已存在  #{row['no']}  禅道#{existing['id']}  {row['name'][:34]}")
            continue

        print(f"  新建  #{row['no']}  {row['type_cn']}  {row['owner']:<4} {row['start']}~{row['end']}  {row['estimate']}h  {row['name'][:30]}")
        if args.dry_run:
            created += 1
            continue
        try:
            task = zt.create_task(cfg["ZENTAO_EXECUTION"], payload)
        except ZenTaoError as exc:
            errors.append(f"#{row['no']} 创建失败：{exc}")
            print(f"     └─ 创建失败：{exc}")
            continue
        created += 1
        mapping["tasks"][map_key(plan["iteration"], row["name"])] = {
            "id": task["id"],
            "row": row["row"],
            "owner": row["owner"],
            "type": row["type"],
            "zen_name": zen_name,
            "excel_name": row["name"],
        }
        by_name[xlsx_io.norm_name(zen_name)] = task

    if not args.dry_run:
        path = save_map(plan["path"], mapping)
        print(f"\n映射文件已更新：{path}")
    print(
        f"\n汇总：新建 {created}，已存在/采纳 {adopted}，更新 {updated}，"
        f"跳过（类型过滤）{skipped}，错误 {len(errors)}"
    )
    for e in errors:
        print(f"  ! {e}")
    return 1 if errors else 0


def _diff_task(existing, payload):
    changes = {}
    assigned = existing.get("assignedTo") or {}
    if (assigned.get("account") or "") != payload["assignedTo"]:
        changes["assignedTo"] = payload["assignedTo"]
    for key in ("estStarted", "deadline", "estimate", "pri", "type"):
        cur = existing.get(key)
        new = payload[key]
        if key == "estimate":
            try:
                if float(cur or 0) == float(new or 0):
                    continue
            except (TypeError, ValueError):
                pass
        elif key == "pri":
            if int(cur or 0) == int(new or 0):
                continue
        elif (cur or "") == (new or ""):
            continue
        changes[key] = new
    if desc_core(existing.get("desc")) != desc_core(payload["desc"]):
        changes["desc"] = payload["desc"]
    return changes


# --------------------------------------------------------------------------- #
# sync（禅道 → Excel）
# --------------------------------------------------------------------------- #
def cmd_sync(args, cfg, plan, zt):
    types = set(args.types.split(","))
    tasks = zt.tasks(cfg["ZENTAO_EXECUTION"])
    by_id = {t["id"]: t for t in tasks}
    by_name, _dupes = build_task_index(tasks)
    mapping = load_map(plan["path"])
    prefix = args.prefix if args.prefix is not None else f"【{plan['iteration']}】"

    updates = {}
    report = []
    me_realname = _me_realname(zt, cfg["ZENTAO_ME"]) if args.only_me else None
    for row in plan["rows"]:
        if row["type"] not in types:
            continue
        if args.only_me and row["owner"] != me_realname:
            continue
        key = map_key(plan["iteration"], row["name"])
        entry = mapping["tasks"].get(key)
        task = by_id.get(entry["id"]) if entry else None
        if task is None:
            task = by_name.get(xlsx_io.norm_name(zen_name_for(plan, row, prefix)))
            if task:
                mapping["tasks"][key] = {
                    "id": task["id"],
                    "row": row["row"],
                    "owner": row["owner"],
                    "type": row["type"],
                    "zen_name": zen_name_for(plan, row, prefix),
                    "excel_name": row["name"],
                }
        if task is None:
            report.append((row, None, None, "禅道未找到"))
            continue

        zen_status = task.get("status")
        if zen_status == "cancel":
            report.append((row, task, None, "禅道已取消，未改动"))
            continue
        new_status = xlsx_io.ZEN_TO_EXCEL_STATUS.get(zen_status)
        if not new_status:
            report.append((row, task, None, f"未知状态 {zen_status}，未改动"))
            continue
        new_progress = excel_progress_for(task)

        fields = {}
        if row["status"] != new_status:
            fields["status"] = new_status
        if abs(float(row["progress"]) - float(new_progress)) > 0.004:
            fields["progress"] = new_progress
        if fields:
            updates.setdefault(row["row"], {}).update(fields)
        report.append((row, task, fields, None))

    print(f"迭代：{plan['iteration']}   Excel：{os.path.basename(plan['path'])}")
    if args.dry_run:
        print(">>> DRY RUN：只显示差异，不写 Excel")
    print()
    header = f"{'#':>3} {'禅道ID':>6} {'责任':<6} {'Excel(原)':<10} {'禅道(新)':<14} 任务"
    print(header)
    print("-" * (len(header) + 30))
    for row, task, fields, note in report:
        if note == "禅道未找到":
            print(f"{str(row['no']):>3} {'-':>6} {row['owner']:<6} {row['status']:<10} {'未创建':<14} {row['name'][:34]}")
            continue
        if task is None:
            continue
        old = f"{row['status']}/{int(round(row['progress']*100))}%"
        if note:
            new = note
        elif fields:
            s = fields.get("status", row["status"])
            p = fields.get("progress", row["progress"])
            new = f"{s}/{int(round(float(p)*100))}%"
        else:
            new = "无变化"
        print(f"{str(row['no']):>3} {task['id']:>6} {row['owner']:<6} {old:<10} {new:<14} {row['name'][:34]}")

    changed_rows = len(updates)
    if not args.dry_run and updates:
        result = xlsx_io.patch_status_progress(plan["path"], updates)
        cells = [c["cell"] for c in result["changed"]]
        verified = xlsx_io.verify_cells(plan["path"], cells) if cells else {}
        print(f"\n已写回 Excel：{changed_rows} 行 / {len(cells)} 个单元格")
        if result["backup"]:
            print(f"备份：{result['backup']}")
        if any(v is None for v in verified.values()):
            print("! 有单元格写回后读取为空，请打开 Excel 检查")
            return 1
    elif updates:
        print(f"\nDRY RUN：将更新 {changed_rows} 行的状态/进度")
    else:
        print("\nExcel 已与禅道一致，无需改动")

    if not args.dry_run:
        save_map(plan["path"], mapping)
    return 0


def _me_realname(zt, account):
    for u in zt.users():
        if u.get("account") == account:
            return u.get("realname") or account
    return account


# --------------------------------------------------------------------------- #
# update（我的任务）
# --------------------------------------------------------------------------- #
def _find_rows(plan, args):
    """--row 先按 Excel 序号（# 列）匹配；找不到再按物理行号兜底。"""
    rows = plan["rows"]
    if args.id:
        return [], None
    if args.row is not None:
        by_no = [r for r in rows if str(r["no"]) == str(args.row)]
        if by_no:
            return by_no, "序号"
        by_line = [r for r in rows if str(r["row"]) == str(args.row)]
        if by_line:
            return by_line, "物理行号"
        return [], None
    if args.match:
        return [r for r in rows if args.match in r["name"]], "名称片段"
    return [], None


def cmd_update(args, cfg, plan, zt):
    me = cfg["ZENTAO_ME"]
    mapping = load_map(plan["path"])
    tasks = zt.tasks(cfg["ZENTAO_EXECUTION"])
    by_id = {t["id"]: t for t in tasks}
    by_name, _dupes = build_task_index(tasks)
    prefix = args.prefix if args.prefix is not None else f"【{plan['iteration']}】"

    targets = []  # (row 或 None, task)
    if args.id:
        task = by_id.get(int(args.id))
        if not task:
            sys.exit(f"禅道任务 {args.id} 不在执行 {cfg['ZENTAO_EXECUTION']} 中")
        row = next((r for r in plan["rows"] if map_key(plan["iteration"], r["name"]) in mapping["tasks"] and mapping["tasks"][map_key(plan["iteration"], r["name"])]["id"] == task["id"]), None)
        targets.append((row, task))
    else:
        rows, how = _find_rows(plan, args)
        if not rows:
            sys.exit("没有匹配的任务行，请用 --row（Excel 序号）或 --match（名称片段）指定")
        if how == "物理行号":
            print(f"提示：没有 Excel 序号 #{args.row}，已按物理行号 {args.row} 匹配")
        elif how == "序号":
            print(f"按 Excel 序号 #{args.row} 匹配")
        elif how == "名称片段":
            print(f"按名称片段「{args.match}」匹配到 {len(rows)} 条")
        for row in rows:
            entry = mapping["tasks"].get(map_key(plan["iteration"], row["name"]))
            task = by_id.get(entry["id"]) if entry else by_name.get(xlsx_io.norm_name(zen_name_for(plan, row, prefix)))
            if not task:
                sys.exit(f"#{row['no']} 在禅道中找不到对应任务，请先运行 import")
            targets.append((row, task))

    now = dt.datetime.now()
    date = args.date or now.strftime("%Y-%m-%d")
    exit_code = 0
    excel_updates = {}

    for row, task in targets:
        assigned = (task.get("assignedTo") or {}).get("account") or ""
        if assigned != me and not args.force:
            print(f"跳过 禅道#{task['id']}：指派给 {assigned or '无'}，不是 {me}（如确需修改加 --force）")
            exit_code = 1
            continue

        estimate = float(task.get("estimate") or 0)
        consumed_now = float(task.get("consumed") or 0)
        left_now = float(task.get("left") or estimate)
        progress = parse_progress(args.progress)
        consumed = args.consumed
        left = args.left
        if consumed is None and progress is not None:
            consumed = round(estimate * progress, 1)
            if progress >= 1:
                left = 0 if left is None else left
        if consumed is not None:
            consumed = max(consumed, consumed_now)  # 禅道不允许减少总消耗
        if left is None and consumed is not None:
            left = max(round(estimate - consumed, 1), 0)

        status = args.status
        if status is None:
            status = "doing" if (progress is not None and progress > 0 and task.get("status") == "wait") else task.get("status")
        print(f"\n禅道#{task['id']}  {row['name'] if row else task.get('name')}")
        print(f"  当前：状态={task.get('status')} 消耗={consumed_now}h 剩余={left_now}h 进度={task.get('progress')}%")

        if status == "wait" and task.get("status") != "wait":
            print("  ! 禅道不支持通过 API 把已开始/已完成的任务退回「未开始」，请到禅道页面操作")
            exit_code = 1
            continue
        if task.get("status") == "done" and status != "done":
            print("  ! 任务已完成，API 不支持退回，请到禅道页面操作")
            exit_code = 1
            continue

        if status == "doing":
            if task.get("status") == "wait":
                real_started = f"{date} 09:00:00"
                print(f"  开始任务：实际开始={real_started} 消耗={consumed if consumed is not None else 0}h 剩余={left if left is not None else estimate}h")
                if not args.dry_run:
                    zt.start_task(task["id"], real_started, consumed if consumed is not None else 0, left if left is not None else estimate)
            elif consumed is not None or left is not None:
                payload = {}
                if consumed is not None and consumed != consumed_now:
                    payload["consumed"] = consumed
                if left is not None and left != left_now:
                    payload["left"] = left
                if payload:
                    print(f"  更新工时：{payload}")
                    if not args.dry_run:
                        zt.update_task(task["id"], payload)
        elif status == "done":
            target_total = consumed if consumed is not None else max(consumed_now, estimate)
            if target_total < consumed_now:
                print(f"  ! 目标消耗 {target_total}h 小于已消耗 {consumed_now}h，按已消耗完成")
                target_total = consumed_now
            extra = round(target_total - consumed_now, 1)
            print(f"  完成任务：累计消耗={target_total}h（本次再记 {extra}h） 完成日期={date} 18:00")
            if not args.dry_run:
                zt.finish_task(task["id"], f"{date} 18:00:00", extra)

        if not args.dry_run:
            fresh = zt.get_task(task["id"])
            print(f"  现在：状态={fresh.get('status')} 消耗={fresh.get('consumed')}h 剩余={fresh.get('left')}h 进度={fresh.get('progress')}%")
            if row is not None and not args.no_excel:
                excel_updates[row["row"]] = {
                    "status": xlsx_io.ZEN_TO_EXCEL_STATUS.get(fresh.get("status"), row["status"]),
                    "progress": excel_progress_for(fresh),
                }
        else:
            print("  （DRY RUN，未调用禅道）")

    if excel_updates and not args.dry_run:
        result = xlsx_io.patch_status_progress(plan["path"], excel_updates)
        if result["changed"]:
            print(f"\nExcel 已同步：{', '.join(c['cell'] for c in result['changed'])}")
            if result["backup"]:
                print(f"备份：{result['backup']}")
        save_map(plan["path"], mapping)
    return exit_code


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _types_arg(value):
    parts = [p.strip() for p in value.split(",") if p.strip()]
    for p in parts:
        if p not in ("devel", "test"):
            sys.exit("--types 只接受 devel,test（需求/设计等类型按要求不同步）")
    return ",".join(parts)


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--excel", help="迭代计划 xlsx 路径（默认自动查找 *迭代计划*.xlsx）")
    common.add_argument("--env", help=".zentao.env 路径（默认向 Excel 所在目录及上层查找）")
    common.add_argument("--types", type=_types_arg, default=SYNC_TYPES_DEFAULT, help="同步的任务类型，默认 devel,test")
    common.add_argument("--prefix", default=None, help="禅道任务名前缀，默认【迭代名称】")
    common.add_argument("--dry-run", action="store_true", help="只显示计划，不写禅道/Excel")

    p = argparse.ArgumentParser(description="迭代计划 <-> 禅道任务同步")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("list", parents=[common], help="查看任务与禅道状态")

    p_imp = sub.add_parser("import", parents=[common], help="批量创建任务到禅道")
    p_imp.add_argument("--update", action="store_true", help="已存在的任务若字段有差异则更新")

    p_sync = sub.add_parser("sync", parents=[common], help="把禅道状态写回 Excel")
    p_sync.add_argument("--only-me", action="store_true", help="只同步自己的任务")

    p_upd = sub.add_parser("update", parents=[common], help="更新我的任务状态/进度")
    p_upd.add_argument("--row", help="Excel 序号（# 列）或行号")
    p_upd.add_argument("--match", help="任务名称片段")
    p_upd.add_argument("--id", help="禅道任务 ID")
    p_upd.add_argument("--status", choices=["wait", "doing", "done"], help="目标状态")
    p_upd.add_argument("--progress", help="进度：0~1 或 0~100（如 0.5 / 50）")
    p_upd.add_argument("--consumed", type=float, help="累计消耗工时")
    p_upd.add_argument("--left", type=float, help="预计剩余工时")
    p_upd.add_argument("--date", help="操作日期 YYYY-MM-DD，默认今天")
    p_upd.add_argument("--no-excel", action="store_true", help="只改禅道，不回写 Excel")
    p_upd.add_argument("--force", action="store_true", help="允许修改非本人的任务")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    excel = find_excel(args.excel)
    env = find_env_file(args.env, excel)
    cfg = load_config(env)
    plan = xlsx_io.read_plan(excel)
    zt = ZenTao(cfg["ZENTAO_URL"], cfg["ZENTAO_ACCOUNT"], cfg["ZENTAO_PASSWORD"])

    if args.command == "list":
        return cmd_list(args, cfg, plan, zt)
    if args.command == "import":
        return cmd_import(args, cfg, plan, zt)
    if args.command == "sync":
        return cmd_sync(args, cfg, plan, zt)
    if args.command == "update":
        return cmd_update(args, cfg, plan, zt)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ZenTaoError as exc:
        print(f"禅道错误：{exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
