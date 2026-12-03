# 禅道 REST API 实测记录

实例：`https://zentao.example.com`，开源版 18.0（企业版界面），2026-11 实测。
所有请求带 `Content-Type: application/json`；除登录外带 `Token` 请求头。

## 认证

```http
POST /api.php/v1/tokens
{"account": "your-account", "password": "***"}
→ 201 {"token": "..."}
```

- token 会过期（实测不到 1 小时），脚本每次运行重新登录，并在 401 时自动重登一次。
- 无 token 的写操作返回 401 `{"error":"Unauthorized"}`。

## 用户

```http
GET /api.php/v1/users?limit=500
→ {"total":37,"users":[{"id":16,"account":"your-account","realname":"本人",...}]}
```

用 `realname` 匹配 Excel 的负责人列，写入时用 `account`。

## 任务列表

```http
GET /api.php/v1/executions/{executionID}/tasks?limit=500&page=1
→ {"total":254,"tasks":[...]}
```

`task` 关键字段：`id, name, type, pri, estimate, consumed, left, progress, status, estStarted, deadline, assignedTo{account,realname}, desc`。

## 创建任务

```http
POST /api.php/v1/executions/{executionID}/tasks
```

字段：`project, execution, module, type, name, pri, estimate, assignedTo, estStarted, deadline, desc`。

- **必须用 executions 下的嵌套路由。** `POST /api.php/v1/tasks` 会 500：
  `tasksEntry::post()` 参数错误，不要用。
- `project` 也要带上（取 `ZENTAO_PROJECT`）。
- `estStarted`/`deadline` 用 `YYYY-MM-DD`。
- `desc` 支持纯文本（换行会保留）。

## 更新任务字段

```http
PUT /api.php/v1/tasks/{id}
{"assignedTo":"user-b","estStarted":"...","deadline":"...","estimate":8,"pri":2,"desc":"..."}
```

- 可更新：`name, assignedTo, estStarted, deadline, estimate, pri, desc, type` 等。
- `consumed` 可以通过 PUT 增加（不能减少）。
- **`left` 通过 PUT 改不动**（返回成功但值不变），剩余工时只在 start/finish 时生效。
- `status` 可以 wait→doing，但 done→wait 不生效；没有 activate 接口（`/activate` 返回 not found）。

## 开始任务

```http
POST /api.php/v1/tasks/{id}/start
{"realStarted": "2026-11-16 09:00:00", "consumed": 4, "left": 6}
```

- 必须带时间部分；只给日期在后续 finish 时会被判成“实际完成小于实际开始”。
- 任务已经是 doing 时再次 start → 400「此任务已被启动」。
- `consumed`/`left` 会写入并影响 progress。

## 完成任务

```http
POST /api.php/v1/tasks/{id}/finish
{"finishedDate": "2026-11-16 18:00:00", "currentConsumed": 5, "left": 0}
```

- **`currentConsumed` 是“本次再消耗”，会累加到已有 consumed。** 目标累计 T、当前已消耗 C 时传 `T - C`。
- 传 `consumed` 字段会被忽略（实测）。
- `finishedDate` 必须带时间且 ≥ 实际开始时间，否则 400「实际完成不能小于实际开始」。
- 完成后 `left` 归 0、`progress` 100、`status` done。

## 删除任务

```http
DELETE /api.php/v1/tasks/{id}
→ {"message":"success"}
```

本 skill 不提供删除，仅用于测试清理。

## 业务约定（本项目）

- 项目 id 与执行（迭代）id 由 `.zentao.env` 的 `ZENTAO_PROJECT` / `ZENTAO_EXECUTION` 指定；迭代周期按实际填写。
- 任务名统一前缀 `【迭代名称】`，与已有任务（如 `【示例产品】`）保持一致。
- 优先级只有 1–4，没有 P0；约定 P0→1、P1→2。
- 迭代下没有维护任务模块（只有 `/`），Excel 的「模块」列写进任务描述。
- 只同步「开发/测试」。

## Excel 写回

- 用 `openpyxl(data_only=True)` 读取（日期列 J/K 是引用「迭代概览」B5 的公式，必须读缓存值）。
- 写回不要用 openpyxl 保存：它会丢掉 x14 dataBar / 条件格式扩展，甘特条与状态配色会受影响。
- 直接改 `xl/worksheets/sheetN.xml` 里 H/I 单元格：
  - 状态用 `t="inlineStr"` 写入，保留原 `s`（样式）属性；
  - 进度写数值；
  - 在 `xl/workbook.xml` 的 `calcPr` 上加 `fullCalcOnLoad="1"`，打开时重算概览和团队负荷。
- 写入前备份 `*.bak-YYYYmmdd-HHMMSS`。
