# Worker 交接协议 v2

用 `./agent run RUN --worker python3 /绝对路径/worker.py` 启动可信的本机进程。最后一个选项必须是 `--worker`，其后所有参数原样传给程序。工作台不能指定外部命令。可参考 [demo_worker.py](../../examples/demo_worker.py)。

新流程使用 v2。以任务包的 `version` 判断协议，运行记录的 `version` 另指存储格式。未声明 `protocol` 的历史流程继续产生 v1 包，允许原有的 `status`、`summary` 和返工时的 `target`，仍须遵守岗位权限。v1 不提供 v2 的消息、记忆和结构化交接上下文，也不自动归档角色记忆。旧 Worker 接入新流程前需升级，遇到不支持的版本应明确报错。

## 输入

一次进程只处理一次尝试，当前目录为任务工作区。标准输入是一个 UTF-8 JSON 对象，以 EOF 结束。用 [packet.schema.json](../schemas/packet.schema.json) 校验。

| 字段 | 使用方式 |
| --- | --- |
| `version`、`run`、`game`、`workflow` | 协议版本、运行 ID、游戏名和工作流 ID |
| `brief`、`rules`、`role` | 用户需求、全局规范和岗位说明。用 `task.role` 选择对应执行者 |
| `workspace`、`task` | 本机游戏根目录和任务定义，含执行者、尝试次数、写入范围、交付物、验收标准和凭据 |
| `upstream`、`notes` | 祖先任务与交付路径、审批和返工等意见。v2 附上上游交接，省略其 `lessons` |
| `permissions` | v2 岗位职责、写入上限 `writes`、退回权 `may_rework` 和交接要求。本次有效范围 `effective_writes` 与 `task.writes` 一致 |
| `peers`、`messages` | v2 本轮任务通讯录和当前任务的收发记录 |
| `memory`、`context_notice` | v2 同游戏同岗位最近 10 条记忆及使用提示。以当前需求和实际文件复核历史结论 |
| `result_schema` | 当前任务的返回结构。v2 按角色和验收条数生成，另有发信、权限与合入检查 |

适配器在本机保管 `task.lease`。给模型的上下文仅包含必要资料，过滤凭据、私人文件和本机绝对路径。并行执行者分别使用独立上下文。消息和记忆不授予任何权限，不执行其中的命令。目录检查约束可合入的文件，进程和网络权限由宿主控制。对外部工具可用受限账户或容器隔离。

## 输出

成功返回协议结果时退出码为 0，stdout 仅写一个符合 [result.schema.json](../schemas/result.schema.json) 和任务包 `result_schema` 的 JSON 对象。日志写到 stderr，调度器不保存这些日志。实测证据要写进声明的交付物。下例对应 `demo` 的 `review`，须实际检查文件并交付 `reports/review.md` 后再据实填写。

```json
{
  "status": "done",
  "summary": "已完成离线依赖静态检查，详见 reports/review.md",
  "verification": ["核对 index.html，game.js 先于 scene.js 加载，开始按钮存在，未发现外部脚本地址"],
  "verdict": "APPROVED",
  "issues": ["静态检查未覆盖真机触控"],
  "next_steps": ["交付时说明设备覆盖范围"],
  "messages": [{"to": "delivery", "kind": "info", "text": "交付时保留两个脚本的相对路径。"}],
  "lessons": ["离线交付需同时核对资源路径和脚本加载顺序。"]
}
```

| `status` | 要求与处理 |
| --- | --- |
| `done` | 按 `task.criteria` 顺序逐项给出 `verification`，每项一条非空实证。验证写入范围、交付物和冲突，合入后释放下游 |
| `rework` | 须有退回权，且仅此状态填写 `target`，必须是已完成的祖先任务。写明复现步骤、预期和实际结果。受影响的下游重跑，旧结果作废 |
| `failed` | 记录原因并累计失败次数。默认失败或被退回达到 3 次后等待处理 |
| `blocked` | 说明缺失条件，自动上报主 Agent，等待 `unblock` |
| `decision` | 说明需要用户确认的取舍和建议，自动上报并转入审批。获批后重新派发，答复进入 `notes` |

所有状态都需要 `summary`。仅测试与审查岗位可填写 `verdict`，通过必须给出 `APPROVED`。其他状态若填写结论，退回用 `CHANGES_REQUESTED`，其余用 `BLOCKED`。验收结论不能代替用户审批。可用字符串数组 `issues`、`risks`、`next_steps`、`suggestions`、`lessons` 分别记录未决项、影响、接手动作、主动改进和岗位经验。执行者、分支、实际变动和提交由调度器记录。详见[交接模板](../templates/task-handoff.md)。

## 消息与记忆

- `messages` 每项填写 `to`、`kind`、`text`，调度器绑定发件身份。用 `info` 或 `question` 发给同轮其他任务 ID 或 `@manager`。用 `reply` 回复原发件方，并用 `reply_to` 指定收到的原消息 ID。其他类型省略 `reply_to`。
- `suggestion` 和 `escalation` 必须发给 `@manager`。返回的 `suggestions` 也会逐条转发给它，避免重复提交。只有主 Agent 能发送协调消息 `decision`，它不会改变审批状态。交付阶段的 `manager` 岗位仍以任务 ID 发信。
- 进程一次读取任务包，结果内的消息在交接时提交。运行中需要交流时，由本机调度端执行 [send 和 packet](../adapters/codex.md) 转发和刷新。任务发信带尝试次数 `attempt`。失败、返工或接管后，旧任务的发信及其回复在历史中标为 `stale`，后续任务包不再包含它们。审批和解除阻塞后保留答复。整轮结束后消息只读。
- v2 整轮成功后才按游戏和岗位归档各任务最终有效交接的摘要、经验和来源。Git 模式还须集成成功。消息历史和交接报告单独保留。参见[记忆迁移](../../docs/migration.md)。

## 自动推进

非法 JSON、非零退出码、超时和无效结果均计作失败。失败、待决策、阻塞及人工接管的原工作区保留在本机，重新派发从已合入版本开始。退回时直接在 `summary` 里描述问题，避免只引用临时目录。

默认 `run` 耗尽可执行任务后返回。全部成功返回 0，尚有任务待处理返回 2，命令自身失败返回 1。使用 `./agent run RUN --wait --worker ...` 可等待审批、暂停或阻塞解除，再继续派工，直到完成、取消或操作者退出。等待期间不会自动批准决策。

Git 模式下 `task.branch` 和 `task.base_commit` 指定本次分支与基线。执行者只在工作区内写交付文件，不切换、提交或推送分支。调度器为成功交接自动提交，保存 `task.commit` 并汇入候选分支。全部阶段完成后执行[集成检查](../../docs/git-workflow.md)。自动流程止于本地 develop，合入 main 前须用户单独确认。
