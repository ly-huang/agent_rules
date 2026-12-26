# agent_rules

一套可审阅、可回退的 Codex 全局开发规范。日常使用只需 [AGENTS.md](AGENTS.md)。修改规则时编辑 [rules](rules) 里的模块，再生成入口文件。经验和提案不会自动进入全局规则。

## 首次使用

需要 Python 3.9 以上版本和 Git 2.28 以上版本，无第三方依赖。在仓库根目录执行以下命令。

```sh
python3 scripts/rules.py check
python3 -m unittest discover -s tests -v
python3 scripts/rules.py preview
```

核对预览和已有全局配置。预览可能包含本机私有内容，请勿粘贴到公开讨论。用户批准本次发布后，在干净的 main 分支执行以下命令。

```sh
python3 scripts/rules.py publish --approved
```

默认写入 `~/.codex/AGENTS.md`。如已设置 `CODEX_HOME`，则写入该目录。发布时追加本机规则仓库位置，便于后续项目找到记录入口。仓库移动后重新发布。已有普通文件会先备份再整体替换，内容相同时跳过，不覆盖符号链接。请在新会话中核实生效情况。

## 规则从哪里来

| 模块 | 管理内容 |
| --- | --- |
| [开发](rules/development.md) | 确认目标、复用实现、诊断失败 |
| [环境](rules/environment.md) | 依赖隔离、锁文件、运行环境 |
| [结构](rules/structure.md) | 目录、素材、缓存和临时文件 |
| [安全](rules/security.md) | 权限、敏感信息、对外发布 |
| [Git](rules/git.md) | 工作区保护、提交和推送 |
| [验证](rules/testing.md) | 测试、验收与跨会话交接 |
| [迭代](rules/evolution.md) | 脱敏复盘、候选规则与人工审核 |

## 从项目经验到正式规则

1. 重要任务结束后，AI 先检查是否有新的可复用经验。项目专属命令留在原项目。跨项目记录仅写脱敏摘要，查重后用以下命令创建模板并填写输出路径中的文件。

   ```sh
   python3 scripts/rules.py draft lessons isolated-dependencies
   python3 scripts/rules.py draft proposals isolated-dependencies
   ```

2. 经验可独立保存。有必要调整全局规则时才创建提案。列出证据、反例、适用范围和最小修改，对照七个模块检查语义冲突。脚本只检查基础格式、重复条款、合并标记和部分敏感信息，无法判断语义或保证脱敏。
3. 在干净的 main 上创建候选分支，修改对应模块并更新 [CHANGELOG.md](CHANGELOG.md)。以下示例针对环境规则。

   ```sh
   git switch -c candidate/isolated-dependencies
   # 编辑 rules/environment.md 和 CHANGELOG.md
   python3 scripts/rules.py build
   python3 scripts/rules.py check
   python3 -m unittest discover -s tests -v
   git diff --check
   git diff -- rules/environment.md AGENTS.md CHANGELOG.md
   ```

4. 复核后只提交相关文件。由用户审核实际差异，确认后合入 main，重新预览并按批准范围发布。降低安全限制、扩大权限和远程推送均需明确授权。脚本不会自动合并或推送，`--approved` 仅表示操作者已取得授权。
5. 在其他项目没有写入权限时，AI 在交接中给出脱敏建议即可。这里的复盘依靠会话中的全局指令触发，没有后台监控或自动采集。

**公开仓库注意事项**　Git 默认忽略 lessons 和 proposals 中除模板外的文件。不要强制添加草稿。推送前检查待发布的全部提交和文件，网页上传不会读取本地忽略规则。

## 回退

临时恢复时，使用发布时打印的备份文件名，省略目录。恢复会先备份当前版本。

```sh
python3 scripts/rules.py restore AGENTS.md.bak-xxxxxxxx --approved
```

首次安装没有旧文件时，可将已安装的文件移到备份位置。永久回退已共享的规则时，经审核执行 `git revert <提交号>`，重新检查、测试、预览并发布。恢复本机备份不会改变 Git 历史。
