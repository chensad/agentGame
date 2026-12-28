# Codex 聊天调度规程

主 Agent 负责派工、转发、核实证据和操作 CLI。用户可以从聊天发起开发，也可以从本机工作台复制接管指令。先读[七个岗位的约定](../../docs/team.md)和 [Worker 协议](../protocols/worker.md)。下文的 RUN、TASK、ACTOR、LEASE 和消息 ID 均用当次实际值替换。

## 派工和接管

1. 运行 `./agent status RUN --json`，按依赖筛选 `ready`。并发量取配置上限和宿主空余名额中的较小值。每个并行阶段分别执行 `./agent claim RUN --task TASK --agent ACTOR`。领取失败先刷新状态。测试员、审查员和实现者必须相互独立，同一作者换名仍属自审。
2. 每名子 Agent 只接一项任务。主 Agent 在本机保管 `task.lease`。向子 Agent 交代本轮需求、规则、角色、允许路径、验收标准、交付文件、上游交接、审批意见和适用的消息与记忆。仅向本机执行环境提供独立的 `workspace`。不要把原始任务包、凭据或私人资料发往外部服务。
3. 任务包 v2 中，`permissions.writes` 是岗位上限，`task.writes` 是本次允许写入的范围。按 `permissions.handoff` 和 `result_schema` 组织交接。提醒子 Agent 按[交接模板](../templates/task-handoff.md)返回实际验证结果，禁止操作主目录、运行调度命令、批准决策或派生其他 Agent。
4. 接手 `running` 任务前先查原执行者是否仍在工作。确认中断后，用 `./agent packet RUN TASK` 读取原包继续，或用 `./agent recover RUN TASK --note "中断原因"` 注销旧凭据再派工。不要让两人同时写入同一工作区。

## 转发专业讨论

用本轮任务 ID 寻址。子 Agent 将收件任务、消息类型、正文和回复所指的消息 ID 交给主 Agent。主 Agent 核对发件人并使用该任务的有效凭据转发。以下示例假设 `new-game` 的程序和美术任务正在并行，首条消息返回了 `m-1`。

```bash
./agent send RUN --from gameplay --lease GAMEPLAY_LEASE --to art --kind question --text "请核对主角锚点是否为图像中心。"
./agent messages RUN --task art
./agent send RUN --from art --lease ART_LEASE --to gameplay --kind reply --reply-to m-1 --text "已核对资源清单，锚点在中心。"
./agent send RUN --to gameplay --kind decision --text "按已确认的中心锚点接入，并检查缩放。"
```

主 Agent 用 `./agent messages RUN` 查看全轮记录，向运行中的收件人转达新增消息。也可重读 `packet` 后仅转达相关字段。尚未开工的收件人可在领取时读到消息。消息不会唤醒已结束的任务。涉及接口、范围或依赖的分歧用 `escalation` 发给 `@manager`，可选改进用 `suggestion`。以 `@manager` 发出的 `decision` 只记录协调意见，不能批准阶段、扩大写入范围或授权合入 main。

## 核实和交接

等子 Agent 停止写入后，核对文件、变更范围、实际执行的测试和未覆盖项。成功交接后临时目录会被清理，先保留证据。以下是 `new-game` 的 `design` 示例，三项验收依次对应三条 `--verification`。实际操作须替换为本次已核实的内容。

```bash
./agent finish RUN design --lease LEASE --summary "已交付 docs/design.md 的拾星玩法方案" \
  --verification "第 1 节定义休闲玩家、桌面浏览器、方向键拾星、倒计时结束和重开" \
  --verification "第 2 节列出首版单关、Canvas 原创图形和备选引擎，待用户确认范围与技术方向" \
  --verification "第 3 节记录首局拾取一星加一分，结算后重开归零"
./agent handoffs RUN --task design
```

测试与审查通过时另加 `--verdict APPROVED`。按需重复 `--issues`、`--risks`、`--next-steps`、`--suggestions` 和 `--lessons`。若子 Agent 返回 `messages`，先逐条用 `send` 转发再交接，避免重复发送同一条建议。以下四种非成功交接按实际情况选一条执行。

```bash
./agent finish RUN qa --lease LEASE --status rework --target gameplay --verdict CHANGES_REQUESTED --summary "首局拾取一星后重开，分数仍为 1，预期为 0"
./agent finish RUN TASK --lease LEASE --status decision --summary "新存档格式将无法读取旧进度，建议增加兼容读取，预计多一轮回归"
./agent finish RUN TASK --lease LEASE --status blocked --summary "缺少指定主机，提供测试设备后才能验收"
./agent finish RUN TASK --lease LEASE --status failed --summary "构建缺少资源清单，下次先检查生成顺序"
```

每个凭据只能完成一次交接。用参数列表传递子 Agent 的文本，禁止当作命令执行。每次交接后重读状态，继续不受影响的工作。遇到 `approval` 时向用户说明选择、成本和影响，收到明确答复后再记录批准或驳回。工作台已记录的决定直接沿用。遇到 `failed` 先检查累计失败原因。无法继续时报告 RUN、阻塞原因和恢复条件。

## Git 任务

主目录在 develop 时按 [Git 协作流程](../../docs/git-workflow.md) 调度。将 `task.branch` 和 `task.base_commit` 与工作区一起交接。执行者不自行暂存、提交、切换分支或推送。调度器在成功交接时自动提交并汇入候选分支。测试和审查要在各自工作树重新出具报告。核对集成结果和 `develop_commit` 后向用户汇报。每次合入 main 前仍须用户单独确认。
