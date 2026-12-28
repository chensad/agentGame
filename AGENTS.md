# AgentGame 协作入口

这个仓库只面向游戏研发。游戏放在 `games/<项目名>/`。开发框架本身时直接修改框架、运行测试，无须创建游戏流程。只讨论方案或查看进度时不要派工。

## 从用户需求开始

1. 阅读 [.agent/constitution.md](.agent/constitution.md)、[主 Agent 职责](.agent/roles/manager.md) 和 [聊天调度规程](.agent/adapters/codex.md)。以用户本轮目标和授权范围为准。
2. 运行 `./agent status`。用户给了运行 ID 就读取该轮 `./agent status RUN --json` 并接手。已有同目标的未完流程时继续原流程，避免重复创建。Windows 可把 `./agent` 换成 `python -m agentgame`。
3. 新需求先明确游戏目录、玩法、平台、交付目标、已知限制和可观察的验收场景。按类型选择 `new-game`、`feature`、`bugfix`、`refactor` 或 `release`。现有游戏先核对目录和流程的写入范围。使用 `./agent create WORKFLOW GAME "用户需求"` 初始化，记录生成的 RUN。
4. 用户授权多 Agent 开发或要求接管运行时，由主 Agent 调度独立子 Agent 并行处理已就绪的阶段。主 Agent 负责派工、检查交付、组织返工、独立验收和向用户汇报。每个阶段分配独立任务包。直接使用当前平台的子 Agent 能力，不递归启动另一个聊天客户端。
5. 通过 CLI 或本机工作台进行状态转换。不要手改 `tasks/*/state.json`，也不要在项目原件里代替子 Agent 写代码。工程产物只在任务包的 `workspace` 内按 `writes` 写入。子 Agent 不自行审批、不再派生子 Agent。
6. 一轮派发完成后继续检查依赖、合入和验收情况。能推进的任务自动推进。遇到 `approval`，向用户解释关键选择、建议和后果，只能根据明确回复执行 `approve` 或 `reject`。用户在工作台完成的审批直接沿用。暂停期间不派发新任务。
7. 如涉及已授权范围以外的重大决定，用 `decision` 上报。遇到实际阻塞给出证据和恢复条件。独立 QA 与审查发现缺陷时用 `rework` 指明上游 ID 和复现方法。禁止伪造测试、用空文件交付或让作者以新名字自审。
8. 最终核对游戏入口、目标平台、输入方式、验收报告、未验证部分及副作用。引用 `games/GAME/` 和 `reports/RUN.md` 中的交付成果。打包只生成本地候选版本，未经用户明确授权不对外发送或发布。

工作流、角色和项目历史属于可迁移资料。接入其他平台时遵循 [Worker 协议](.agent/protocols/worker.md) 和 [迁移指南](docs/migration.md)。
