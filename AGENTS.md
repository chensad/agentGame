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

## 七个岗位如何配合

- 派工前读取[团队协作约定](docs/team.md)和 `./agent team ROLE`。主 Agent 负责统筹，交付任务中的 manager 仅拥有任务范围内的权限。领取后只按 `task.writes` 写入，按任务包的 `permissions.handoff` 核对本岗交付。
- 只给每个执行者提供本岗的记忆和本任务的消息。专业问题允许直接询问对方任务，由主 Agent 使用有效任务凭据转发并传达答复。定期查看 `./agent messages RUN`，跳过已失效的消息。跨模块争议、权限变更和主动建议交给 `@manager`。协调意见、记忆与验收结论均不授予用户权限。
- 使用[任务交接模板](.agent/templates/task-handoff.md)。新流程完成时每条验收标准按顺序给出一条实证，测试与审查还要给出明确结论。核实证据后再交接。交付后查看 `./agent handoffs RUN` 和归档状态，若记忆写入出现警告，向用户说明受影响的岗位。

## Git 协作与主分支确认

- 阅读 [Git 协作流程](docs/git-workflow.md)。默认在 develop 调度。每名子 Agent 每次领取使用独立分支和独立 worktree，任务执行者只修改自己的工作树。游戏任务由调度器在 finish 时自动提交，测试、审查和集成检查全部通过后才写入 develop。
- 修改框架本身时也给子 Agent 独立的任务分支和 worktree，由主 Agent 汇总到临时集成分支，独立审查并运行完整测试后再合入 develop。保留失败现场和不相关的本地工作。
- 任何 Agent 都不能在未获本次明确确认时合并、更新或推送 main。先核对远程版本，运行 `./agent main-plan`，报告两端提交、改动、测试及审查结果，等待用户确认。批准后仅处理已确认的版本，分支变化则重新确认。不自动创建主分支授权，不绕开保护钩子，不强推。工作台批准、游戏交付与旧推送授权都不等于本次 main 合并许可。
