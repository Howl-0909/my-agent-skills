# mas-collect-skill

把本机 agent 目录里已经沉淀的 skill 归档进本仓库。默认 dry-run，先脱敏，再让用户复核后写入。

- 完整流程与安全边界：[`SKILL.md`](SKILL.md)
- 实现：[`scripts/collect_skill.py`](scripts/collect_skill.py)

## 快速使用

```sh
# 扫描本机 agent 目录
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py scan

# 预览归档计划（分类、脱敏命中、跳过项）
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py inspect <name>

# 写入 skills/ 并更新 README 索引
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py collect <name> --domain coding --apply
```

## 行为

- 从 `config/agents.yaml` 读取各 agent 的 skill 目录；symlink 会解析到真实来源。
- 有 GitHub 上游线索时只生成 `upstream/<domain>/<name>/UPSTREAM.md`，不复制源码。
- 否则复制到 `skills/<domain>/<name>/`，并做高置信度脱敏：密钥、Token、私钥、家目录、邮箱、内网 URL/IP、带上下文的手机号、本机用户名。
- `.env` 不进入仓库，键会写进 `.env.example`，供 `mas-install-skill` 在安装时提示配置。
- 密钥文件、缓存、日志、二进制文件不扫描或直接跳过，报告里会列出。

自动脱敏不能识别真实项目名、客户名、任务号等业务信息，提交前仍要人工复核。
