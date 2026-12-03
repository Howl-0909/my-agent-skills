# mas-collect-skill

把本机 agent 目录里已经沉淀的 skill 归档进本仓库。默认 dry-run，先脱敏、复核通过后写入；写入后默认提交并推送。README 索引按仓库实际内容全量重建。

- 完整流程与安全边界：[`SKILL.md`](SKILL.md)
- 实现：[`scripts/collect_skill.py`](scripts/collect_skill.py)

## 快速使用

```sh
# 扫描本机 agent 目录
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py scan

# 预览归档计划（分类、脱敏命中、跳过项）
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py inspect <name>

# 写入、更新索引，并默认提交 + 推送
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py collect <name> --domain coding --apply

# 手动改动 skill 后，按实际内容重建 README 索引
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py sync-readme --check
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py sync-readme
```

只要本地归档不提交，用 `--no-commit`；只提交不推送，用 `--no-push`。

## 行为

- 从 `config/agents.yaml` 读取各 agent 的 skill 目录；symlink 会解析到真实来源。
- 有 GitHub 上游线索时只生成 `upstream/<domain>/<name>/UPSTREAM.md`，不复制源码。
- 否则复制到 `skills/<domain>/<name>/`，并做高置信度脱敏：密钥、Token、私钥、家目录、邮箱、内网 URL/IP、带上下文的手机号、本机用户名。
- `.env` 不进入仓库，键会写进 `.env.example`，供 `mas-install-skill` 在安装时提示配置。
- 密钥文件、缓存、日志、二进制文件不扫描或直接跳过，报告里会列出。
- `--apply` 默认只提交本次归档目录与索引文件，再推送当前分支；不会带上用户的其他改动。
- 根 README 与领域 README 的索引每次 `collect` 都会从实际 skill 目录全量重建：新增补上、删除/改名移除、顺序统一；单独运行 `sync-readme` 也能对齐。

自动脱敏不能识别真实项目名、客户名、任务号等业务信息，`--apply` 前仍要人工复核。
