# coding

预留：coding 领域的自研 / 本地维护 skill。

收录范围：开发、调试、测试、代码评审、发布、任务同步、代码库分析等。

## Skill 索引

| Skill | 说明 | 状态 |
|---|---|---|
| [mas-brief-to-prototype](mas-brief-to-prototype/SKILL.md) | 把 leader 用 Excel/Word 画的概要需求、概念稿转成可交互的单文件 HTML 页面原型，用于和 leader 多轮复核。先读原始文档与当前代码现状、集中提问对齐，再生成原型；支持... | 可用 |
| [mas-idea-to-issues](mas-idea-to-issues/SKILL.md) | 把一句话产品需求、调整结论或优化点整理成有代码事实依据、可直接分派的 GitLab 或 GitHub issue | 可用 |
| [mas-prototype-to-prd](mas-prototype-to-prd/SKILL.md) | 把已经与 leader 对齐的原型、决策记录和原始概要需求，整理成一份精简、可直接执行的 PRD/Spec，并在 GitLab/GitHub 建一条干净的 spec issue，供新会话直接用 ... | 可用 |
| [mas-ship-work](mas-ship-work/SKILL.md) | 开发收尾：把当前分支提交、验证、推送，创建 GitLab MR 或 GitHub PR，CI 通过后合并，并按项目规范处理关联 issue | 可用 |
| [mas-winc-run-setup](mas-winc-run-setup/SKILL.md) | Generate or update `.winc/run.json` for the Winc editor by inspecting a project's actual dev work... | 可用 |
| [mas-zentao-task-sync](mas-zentao-task-sync/SKILL.md) | 把双周迭代计划 Excel（迭代甘特图）与禅道 zentao.example.com 的任务双向同步——批量创建开发/测试任务、更新本人自己的任务状态与进度、把团队其他成员在禅道里的进展回写到 ... | 可用 |

含内部信息的 skill（例如依赖公司内网系统的同步工具）不进入公开仓库；需要本地维护时放到仓库根目录的 `local-skills/`（已 gitignore）或单独的私有仓库。

新增 skill 时按 `skills/coding/<name>/` 建目录，并提供 `SKILL.md`。
