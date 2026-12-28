# 迁移与接入其他平台

## 带走框架

在项目根目录运行 `python3 scripts/export_template.py`。解压生成的 `dist/agentgame-template.zip` 后进入 `agentGame/`。脚本按路径清单包含框架、七岗位配置、交接协议、文档、测试和演示源文件，排除 `.agent/memory/`、`games/`、`tasks/`、`reports/`、临时工作区、Git 元数据与虚拟环境。若曾将私人内容写入角色、模板或文档，分享前先核对包内内容。

使用 Python 3.10 以上版本，在虚拟环境中从 requirements.txt 安装依赖。执行以下命令即可在新位置验证。

```bash
python3 -m agentgame verify
python3 -m agentgame team
python3 -m unittest discover -s tests -v
python3 -m agentgame demo
python3 -m agentgame serve
```

Windows 可使用 `py -3` 或已配置的 `python`。解压后执行位丢失时，以上模块入口仍然可用。

## 交接进行中的游戏

1. 在原平台使用 `./agent pause RUN` 暂停派发。用 `status RUN --json` 查看活动任务，等现有执行者交接。若进程已中断，先保留需要的本地改动，再用 `recover RUN TASK --note "中断原因"` 注销旧凭据。
2. 确认不再有 `running`。迁移上述框架，同时复制 `games/GAME/`、`tasks/RUN/` 与 `reports/RUN.md`。保留多轮历史时复制相应的全部记录。消息和历次交接随运行记录迁移，检查其中的项目资料是否适合共享。不要在两个主机上同时推进同一份运行记录。
3. 原运行选择了 Git 模式时，还须迁移包含 develop、integration/RUN 以及 agent/RUN/* 等相关本地分支的完整提交历史。可在原目录用 `git bundle create /安全路径/agentgame.bundle --branches` 保存全部本地分支，在目标目录先用 `git init -b import-empty` 建立空仓库，再通过 `git fetch /安全路径/agentgame.bundle 'refs/heads/*:refs/heads/*'` 向空仓库导入，再切换到 develop 并安装本地保护。不要覆盖目标机器已有分支。Git 模式的未完成游戏代码仍在候选分支内，目标 games 目录使用检出的 develop 版本。复制模式不需要 Git。游戏引擎、平台 SDK 和外部依赖需在目标机重新准备。
4. 在新目录执行 `python3 -m agentgame verify`、`python3 -m agentgame status RUN --json`，核对游戏路径、阶段、阻塞原因和待审批事项。使用 `resume RUN` 恢复派发，然后让新平台接管。等待中的审批仍须由用户决定。
5. 用下一项 `claim` 返回的新工作区继续开发。不得复用旧机绝对路径。自动化迁移测试见 `tests/test_engine.py` 中的 `test_portable_handoff`。

## 按需迁移岗位记忆

日常 Git 提交和模板导出均不携带本机记忆。需要延续经验时，先停止两端写入，核对可共享范围。单独复制 `.agent/memory/GAME/` 或所需岗位的 `ROLE.json` 到目标目录的同一相对路径。保留原始游戏名、岗位名和完整文件，包括已遗忘记录的 ID。若目标端已有记忆，先备份并核对差异，避免覆盖。只迁移运行报告不会自动建立记忆。

单独迁移记忆后，目标端的「团队角色」也会列出该游戏。用以下命令对照两端的来源、任务和内容。后两条命令需要同时迁移运行记录。RUN、GAME、ROLE、TASK 均用实际值替换。

```bash
python3 -m agentgame memory GAME ROLE --limit 10
python3 -m agentgame messages RUN
python3 -m agentgame handoffs RUN --task TASK
```

后续任务包自动读取同游戏同岗位最近 10 条记忆。需要让某条经验退出后续上下文时，在本机执行 `python3 -m agentgame forget GAME ROLE RUN:TASK`。交接报告和历史消息仍会保留，已复制到其他设备的数据需分别处理。

## 接入新的 Agent 宿主

有原生子 Agent 的平台可指定 [AGENTS.md](../AGENTS.md) 为入口，通过 `claim` 和 `finish` 驱动。将 [.agent/adapters/codex.md](../.agent/adapters/codex.md) 中的派工动作映射到新平台，保留独立执行者、任务分支与工作区、岗位权限上限、任务写入范围和质量要求。主 Agent 在本机保管凭据、转发任务消息并核实证据。协调意见和历史记忆不能代替用户审批。

能运行外部进程的宿主可实现 [JSON Worker 协议](../.agent/protocols/worker.md)。使用 `task.role` 选择角色或模型，以 `workspace` 为游戏根，按 `task.writes` 限定工具范围。新流程使用 v2，按照任务包内的 `result_schema` 返回结果，逐条提交验收证据。旧运行仍可能提供 v1 任务包，不要手改版本号。

先检查离线 demo，再验证审批前不能领取、并行写入互不冲突、消息收发与岗位记忆范围正确、QA 退回后重测、取消后不再领取、迁移后从同一阶段继续。合入 main 前须单独核对版本并等待用户确认。

首期未接入 Claude Code 的专用命令，也未验证其他模型的质量和权限。不要把上下文、密钥或平台专用参数写进公共工作流。
