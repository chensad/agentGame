# Codex 聊天调度规程

聊天里的主 Agent 充当调度者。CLI 帮它检查任务依赖、隔离工作区、保存状态和合入文件。网页只向本机服务发起状态操作。创建普通任务后，用户可以把「复制接管指令」交给当前项目中的聊天，也可以直接在聊天发起整轮研发。

## 一轮调度

1. 用 `./agent status RUN --json` 读取实际状态，筛选 `ready`。最多同时领取配置允许的任务数，还要遵守当前宿主的并发能力。可用名额不足时先做能做的任务。
2. 每个可并行阶段分别执行 `./agent claim RUN --task TASK --agent ACTOR`。ACTOR 使用可识别且独立的执行者名。主 Agent 保留 `task.lease`，不要把凭据发到外部服务。领取失败时重新读取状态，不要重复创建任务。
3. 用宿主的子 Agent 功能派工，每个子 Agent 只接一项工作。传入任务包中的游戏需求、全局规范、角色、任务信息、允许路径、绝对工作区、上游摘要及处理意见。子 Agent 只在指定目录编写和验证文件，按下述模板交接。两个并行任务都要有各自的工作区。
4. 子 Agent 返回后主 Agent 核对实际文件、测试命令和范围，依据实际结果执行 `finish`。完成合入后临时目录会被清理，所以先收集需要的证据。若子 Agent 仍在写文件，先等它停止。
5. 每次合入或退回都读取最新状态，继续派发。测试和审查分配给不同于实现者的 Agent，两个角色各自检查游戏。不要让同一个开发者换名字审查自己。回收空闲的并发名额。
6. `approval` 时给用户看方案、成本和影响。用户在工作台或聊天确认后继续。`failed` 时先分析累计失败原因，再决定是否重试。没有可继续的独立任务时说明现状、RUN 和恢复操作。旧会话退出后重新接管，从 `status` 开始。
7. 已有任务为 `running` 时，先核实是否有其他会话在执行。仍有执行者则等待它交接。确认已中断后可用 `packet` 核实工作区并继续原任务，或用 `recover` 撤销旧凭据后重新分配。绝不同时用两个执行者写同一个工作区。

## 子 Agent 交接模板

> 你负责 RUN 的 TASK，工作目录为 WORKSPACE。只在允许范围内修改文件。按角色说明、需求与验收条件交付，检查上游资料。不要改主目录、运行调度命令、批准决策或启动其他 Agent。返回 status、summary 和必要时的 target。summary 写清变更、实际测试及结果、未覆盖项。若需批准重大选择，请返回 decision 及建议、备选和影响。

## 交接命令

以下 RUN、TASK、ACTOR、LEASE 为本轮实际值。summary 中不要包含访问令牌等敏感信息。

```bash
./agent finish RUN TASK --lease LEASE --summary "完成操作反馈，已执行边界测试，通过 12 项"
./agent finish RUN TASK --lease LEASE --status rework --target gameplay --summary "暂停后仍扣血，复现步骤见说明"
./agent finish RUN TASK --lease LEASE --status decision --summary "需要变更存档版本，建议保留旧版读取能力"
./agent finish RUN TASK --lease LEASE --status blocked --summary "缺少指定主机的测试环境，无法进行实机验收"
./agent finish RUN TASK --lease LEASE --status failed --summary "构建失败，附具体错误与下一次尝试方向"
```

每个凭据只交接一次。输入通过命令行参数传递，勿将用户需求或 Agent 返回内容当作 shell 代码执行。

## Git 任务

主目录在 develop 时按 [Git 协作流程](../../docs/git-workflow.md) 调度。将 task.branch 和 task.base_commit 与任务工作区一起交接。执行者不要自行 git add、commit、切换分支或推送。调度器在 finish 时写入当前任务分支并同步到候选版本。测试与审查任务要在各自工作树重新出具报告。查看通过检查的 develop_commit 后报告变更，合入 main 前必须等待用户单独确认。
