---
name: mas-zentao-task-sync
description: 把双周迭代计划 Excel（迭代甘特图）与禅道 zentao.example.com 的任务双向同步——批量创建开发/测试任务、更新本人自己的任务状态与进度、把团队其他成员在禅道里的进展回写到 Excel。只要用户提到禅道、迭代计划、迭代甘特图、创建迭代任务、同步任务进度、更新第 N 条任务、把任务标记完成、回写 Excel、团队任务进展等，就使用本 skill，哪怕用户没有说出“同步”这个词。
metadata:
  short-description: 迭代计划 Excel ↔ 禅道任务双向同步
  domain: coding
  requires: [python3, openpyxl, 禅道账号]
  targets: [claude-code, codex, opencode, commandcode, workbuddy]
  version: 0.1.0
---

# 迭代计划 ↔ 禅道任务同步

这个 skill 把「双周迭代计划 Excel」和禅道「示例项目 / 示例迭代」连起来，覆盖三个日常动作：

| 场景 | 用户会怎么说 | 对应命令 |
|---|---|---|
| 迭代开始，批量建任务 | “把新的迭代计划同步到禅道” | `import` |
| 更新我自己的进度 | “我第 18 条任务做到 50% 了 / 标记完成” | `update` |
| 把团队进展收回 Excel | “把其他人的任务状态同步回表格” | `sync` |

所有命令都由同一个脚本提供：
`scripts/zentao_sync.py`（依赖 Python 3 + openpyxl，本机已装好）。

## 硬性规则（先读）

1. **只同步「开发」「测试」两类任务。** 设计、需求、联调、修复、发布等类型在创建和回写时都要跳过。这是用户的明确要求——不要“顺手”把它们也建到禅道。
2. **Excel 只写 H（状态）和 I（进度）两列**，绝不改动模板结构、公式、条件格式或其它列。脚本用 XML 定点写入，保留甘特条和配色；不要改用 openpyxl 保存整个工作簿。
3. **写操作前先 `--dry-run`**（`sync` 必须；`import` 建议；`update` 在目标明确时可直接执行，但匹配到多行时先 dry-run）。
4. **`update` 默认只能改 `ZENTAO_ME`（本人）自己的任务。** 要改别人的任务必须显式加 `--force`，并且先向用户确认。
5. **不要删除禅道任务。** 本 skill 不提供删除流程；如需删除，请用户在禅道页面操作。
6. **日期以 Excel 的「开始日期/结束日期」列为准**；禅道任务的预计开始/截止日期不一致时，`import --update` 才会纠正。
7. 每次写 Excel 前脚本会自动备份为 `*.bak-时间戳`；告诉用户备份位置。

## 首次配置

凭据放在项目根目录的 `.zentao.env`（自行创建，权限 600，已在仓库 `.gitignore` 中忽略）：

```
ZENTAO_URL=https://zentao.example.com
ZENTAO_ACCOUNT=your-account
ZENTAO_PASSWORD=***
ZENTAO_PROJECT=1234        # 换成你的项目 ID
ZENTAO_EXECUTION=5678      # 换成你的执行（迭代）ID
ZENTAO_ME=your-account
```

脚本会从 `--excel` 所在目录向上查找 `.zentao.env`，也支持 `--env` 或环境变量 `ZENTAO_ENV_FILE`。
**不要把密码写进 skill 目录或任何会被分享的地方。**

## 三个工作流

### A. 迭代开始：批量创建任务（import）

```bash
python3 .claude/skills/mas-zentao-task-sync/scripts/zentao_sync.py import \
  --excel "迭代计划/261112-示例项目-1.4.0迭代计划.xlsx"
```

行为：
- 读「迭代概览」B3（迭代名称）、B5/B6（起止日期），读「迭代甘特图」第 6~45 行。
- 任务名 = `【迭代名称】` + Excel 任务名（多行合并为一行）。前缀可用 `--prefix ""` 去掉。
- 类型映射：开发→devel，测试→test；其余类型直接跳过并计数。
- 优先级：P0→1、P1→2、P2→3、P3→4（禅道没有 P0）。
- 负责人按真实姓名匹配禅道账号；匹配不到会报错并跳过该行。
- 描述写入模块、类型、优先级、计划状态/进度、来源文件，以及「依赖 / 备注」列。
- **幂等**：按任务名匹配禅道已有任务，已存在则采纳并写入映射文件，不会重复创建。
- 同名任务大于 1 条时会打印警告（优先采用未关闭、ID 较大的一条），把重复项告诉用户人工处理；skill 不删除任务。
- 计划结束日期晚于禅道执行结束日期时会打印提醒——燃尽图和延期统计会失真，建议在禅道调整执行周期。
- 加 `--update` 时，已存在但负责人/日期/工时/优先级有差异的任务会被 PUT 更新。**这会按 Excel 覆盖禅道里的改派**：如果团队已经在禅道里把任务转给了别人，先提醒用户再执行。描述只在「模块/类型/优先级/依赖备注」变化时才更新，来源文件、计划状态等文案差异不会触发刷新。

产出：`<Excel名>.zentao-map.json`（旁车文件），记录 每个 Excel 任务 ↔ 禅道任务 ID。**不要删除它**；丢了也能按任务名重新匹配，但 Excel 改名后会失联。

### B. 更新我自己的任务（update）

先弄清用户指的是哪条任务：
- `--row` 先按 Excel 的 `#` 序号（A 列，1~40）匹配，找不到时才按物理行号（6~45）兜底，运行时会把用的是哪种解释打印出来。
- `--match` 按任务名片段匹配；`--id` 直接给禅道任务 ID。
- 可用 `list` 命令先看现状。若匹配到多条，命令会逐条列出并受“只能改本人任务”保护，把情况告诉用户再决定。

```bash
# 做到一半
python3 .../zentao_sync.py update --excel "...xlsx" --row 18 --progress 50

# 明确工时
python3 .../zentao_sync.py update --excel "...xlsx" --row 18 --consumed 8 --left 16

# 完成
python3 .../zentao_sync.py update --excel "...xlsx" --row 18 --status done --consumed 24
```

语义：
- `--progress 0.5` 或 `--progress 50` 都表示 50%；换算 `消耗 = 预计工时 × 进度`、`剩余 = 预计 - 消耗`。
- 任务在「未开始」时给进度/工时 → 自动调用“开始任务”（实际开始日期默认今天 09:00，可用 `--date` 指定）。
- 已在「进行中」→ 只更新累计消耗（禅道不允许减少已消耗工时）。
- `--status done` → 按累计消耗与当前消耗的差额调用“完成任务”，完成时间取 `--date` 当天 18:00。
- **已开始/已完成的任务无法通过 API 退回「未开始」**，遇到这种情况要告诉用户去禅道页面操作，不要硬试。
- 默认同时把 Excel 的 H/I 写成与禅道一致；加 `--no-excel` 可只改禅道。
- 更新前会打印“当前 → 将执行的操作 → 执行后”，把这个结果原样告诉用户。

### C. 团队进展回写 Excel（sync）

```bash
# 先看差异
python3 .../zentao_sync.py sync --excel "...xlsx" --dry-run

# 确认后执行
python3 .../zentao_sync.py sync --excel "...xlsx"
```

行为：
- 拉取迭代下全部任务，按映射文件（缺失时按任务名）匹配到 Excel 行。
- 只处理开发/测试行；设计等类型完全不动。
- 状态映射：wait→未开始、doing→进行中、done/closed→已完成、pause→已阻塞；cancel 不动并在报告里标注。
- 进度：done/closed→1.0，其余取禅道 progress/100。
- 只改有差异的单元格；改动前自动备份。
- `--only-me` 只同步自己的行。

**执行前必须先把 dry-run 的差异表给用户看**，等确认后再真跑（用户说“直接同步”时可跳过确认）。

## 优先级 / 状态 / 类型速查

| Excel | 禅道 |
|---|---|
| 开发 / 测试 | devel / test（只有这两类会同步） |
| 设计 | design（不同步） |
| P0 / P1 / P2 / P3 | 1 / 2 / 3 / 4 |
| 未开始 / 进行中 / 已完成 / 已阻塞 | wait / doing / done / pause |

## 输出与汇报

- 命令最后会打印汇总；把「新建/采纳/更新/跳过/错误」的数字和错误明细转述给用户。
- 有错误时脚本退出码为 1；不要声称“全部成功”。
- 写完 Excel 提醒用户：如果文件正被 Excel/WPS 打开，需要关闭后重新打开才能看到新值。

## 故障排查

- **登录失败 / 401**：token 会过期，脚本每次运行都会重新登录；若仍失败，检查 `.zentao.env` 里的账号密码。
- **找不到禅道用户「某某」**：确认 Excel 负责人列写的是禅道真实姓名；可在 `list` 输出里核对。
- **禅道未找到（未创建）**：该行还没建过任务，先跑 `import`。
- **禅道有同名重复任务**：`import` 会打印每条重复任务的 ID 和状态，并优先采用未关闭的那条。把重复项告诉用户，请其在禅道页面关闭或删除；不要自行删任务。
- **负责人与 Excel 不一致**：`sync` 只回写状态/进度，不改 D 列负责人；`import --update` 会按 Excel 改派。先问用户哪种是对的。
- **Excel 写回后概览数字没变**：文件被占用或需要重新打开；概览/负荷是公式，打开时会重算（脚本已设置 fullCalcOnLoad）。
- **API 细节与坑**（建任务路由、finish 的 currentConsumed、不能改 left、不能激活等）见 `references/zentao-api.md`。

## 参考

- `references/zentao-api.md` — 禅道 REST API 实测记录与限制。
- `scripts/zentao_sync.py` — 命令行入口与全部业务逻辑。
- `scripts/xlsx_io.py` — Excel 读取与 XML 定点写回。
