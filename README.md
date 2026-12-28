# AgentGame

用于游戏研发的多 Agent 协作框架。主 Agent 拆分和验收，策划、架构、开发、美术、测试与审查在独立工作区执行。聊天、命令行与中文管理台读写同一份任务状态。

[七个岗位的协作方式](docs/team.md) 包括权限上限、专业直连、主 Agent 协调、按验收标准交接和按游戏与岗位分别积累的长期记忆。执行 `./agent team` 可查看实际配置。

Git 项目在 `develop` 上启动。每次领取分配独立任务分支和 worktree，交付后自动提交，经独立测试、审查、集成检查后合入本地 `develop`。**合入 main 必须由用户单独确认。** 详见 [Git 协作与主分支保护](docs/git-workflow.md)。

![AgentGame 本地工作台](docs/dashboard.png)

## 三种用法

### 从聊天发起游戏开发

在项目聊天里发送类似下面的指令。

> 用多 Agent 开发一款桌面与手机都能玩的原创 2D 采矿游戏，项目名 mine-run。单局 90 秒，采矿、躲避落石、返回基地结算。先让我确认玩法和技术方向，之后自动开发、测试、返工和交付。

主 Agent 读取 [协作入口](AGENTS.md)，按角色调度。想继续上次的工作，直接说「接管运行 RUN，按 AGENTS.md 启动子 Agent，继续到下一个决策点或交付」，把 RUN 替换为运行记录中的 ID。

### 在浏览器管理

新克隆的仓库请先 `git switch develop`，再用 `./agent guard-main` 安装本地保护。已有 Python 3.10+、PyYAML 和 jsonschema 时直接执行 `./agent serve`，打开 [本机工作台](http://127.0.0.1:8765/)。首次安装可在虚拟环境中运行以下命令。

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m agentgame verify
python3 -m agentgame serve
```

在 Windows 上可使用 `py -3 -m venv .venv`，用 `.venv\Scripts\python.exe -m pip install -r requirements.txt` 安装，之后用 `.venv\Scripts\python.exe -m agentgame serve` 启动。所有 `./agent` 命令都能换成 `python -m agentgame`。

- **工作台**　查看任务、负责人、写入范围、验收标准和事件，控制暂停、恢复、审批、重试及返工。点交付的 Markdown 文件可查看该轮留存的原文。
- **团队角色**　查看七个岗位的职责、权限、上报条件和交接要求。选择游戏查看本机记忆。回到工作台，在「团队消息」里查阅专业讨论、发送协调意见或回复上报。
- **流程库**　预览各阶段、并行关系和审批点。新建任务时输入项目名和需求。项目名以小写字母开头，限小写字母、数字和连字符，最多 40 字符。
- **运行记录**　切换项目和历史记录。普通任务创建后，点「复制接管指令」发到当前项目的 Agent 聊天，或启动已配置的本地 Worker。仅开着网页不会调用模型。
- **星湾拾光**　内置离线演示会自动跑完 6 个阶段，交付可试玩游戏。脚本使用项目自带的示例源文件，无需模型或 API 密钥。有 Node.js 时还会执行规则测试。工作台只托管内置演示，其他游戏按各自的启动文档运行。

服务仅监听 127.0.0.1。端口冲突时用 `./agent serve --port 8787`。停止服务用 Ctrl+C，任务记录仍在磁盘。

### 用命令行执行

```bash
./agent verify
./agent demo
./agent status
./agent create new-game mine-run "双端采矿游戏，90 秒一局，支持重开"
```

创建时会打印 RUN。以下命令中的 RUN、TASK 和 LEASE 均需换成实际值。领取时会输出 JSON 包，先在其中的 workspace 完成指定文件、验证和交接。每次领取只能提交一次。

```bash
./agent status RUN --json
./agent claim RUN --agent designer-1 --task design
./agent packet RUN design
./agent finish RUN design --lease LEASE --summary "已交付 docs/design.md" \
  --verification "第 1 节列出触控与键盘操作、采矿、结算和重开" \
  --verification "第 2 节比较引擎方案，列出首版资源需求和待确认项" \
  --verification "第 3 节说明 90 秒内返航结算场景和预期得分"
./agent messages RUN
./agent handoffs RUN --task design
./agent report RUN
```

有独立的可信 Worker 程序时可自动连续调度。下面的路径需换成你的可执行适配程序。

```bash
./agent run RUN --wait --worker python3 /absolute/path/to/worker.py
```

`--wait` 允许进程在等待审批时保持运行。用户在管理台通过审批后，程序会继续派工。省略该参数时，耗尽可执行任务就返回。对演示可直接执行 `./agent run RUN`。详见 [Worker 接口](.agent/protocols/worker.md)。

## 内置研发流程

| 流程 | 用途 | 关键节点 |
| --- | --- | --- |
| new-game | 新游戏到首个可玩版 | 策划 → 用户确认 → 架构 → 开发与美术并行 → 测试与审查并行 → 交接 |
| feature | 新增玩法或系统 | 需求与接口 → 实现与表现 → 回归和审查 → 交接 |
| bugfix | 修复玩家遇到的问题 | 复现 → 修复与回归用例 → 独立复测与审查 → 交接 |
| refactor | 保持玩法行为的系统重构 | 固化基线 → 重构 → 行为对照与审查 → 交接 |
| release | 本地发行候选包 | 范围 → 回归与许可审查 → 用户批准 → 打包 → 成品冒烟测试 → 交接 |

审批、领取获批任务和合入该任务时，调度器会对比上游 Markdown 交付物与本轮快照。如果审批资料发生变化，请先退回相应上游任务，再按新版本审批。

普通开发按 L3 运行，遇到更换引擎、付费、破坏存档兼容性等重大选择时由用户决定。打包不包含外部发布。平台可用性与自动化权限仍取决于实际宿主。

## 运行控制

| 操作 | 命令 |
| --- | --- |
| 暂停新派发，已领取的任务仍可交接 | `./agent pause RUN` |
| 恢复派发 | `./agent resume RUN` |
| 在明确授权后记录批准 | `./agent approve RUN TASK --note "同意方案 A"` |
| 驳回并阻塞，解除后仍需批准 | `./agent reject RUN TASK --note "缩减首版范围"` |
| 定向消息 | `./agent note RUN TASK --note "需要覆盖触屏操作"` |
| 退回未结流程中的已完成任务，并重跑相关下游 | `./agent redo RUN TASK --note "重现步骤与预期结果"` |
| 解除阻塞 | `./agent unblock RUN TASK --note "环境已就绪"` |
| 失败达到上限后重新尝试 | `./agent retry RUN TASK --note "已修正依赖"` |
| 确认进程已中断后收回任务，保留原工作目录 | `./agent recover RUN TASK --note "原会话已中断"` |
| 没有活动执行者时结束本轮，保留已合入成果 | `./agent cancel RUN --note "需求变更"` |

## 目录与约定

| 路径 | 说明 |
| --- | --- |
| [.agent/constitution.md](.agent/constitution.md) | 全局协作规范与 L3 权限 |
| [.agent/team.yaml](.agent/team.yaml) | 岗位职责、写入上限、退回资格、上报条件、交接与记忆范围 |
| [.agent/config.yaml](.agent/config.yaml) | 默认最多同时执行 3 个任务，累计失败或被退回 3 次后停止自动重试，单次进程超时 900 秒 |
| [.agent/roles](.agent/roles) 与 [.agent/templates](.agent/templates) | 7 种角色及设计、架构、决策、测试、审查与交接模板 |
| [.agent/workflows](.agent/workflows) 与 [.agent/schemas](.agent/schemas) | 流程定义和结构校验 |
| [agentgame](agentgame) | Python 调度器、CLI、本机服务和工作台 |
| games/GAME/ | 游戏根目录，各轮已合入的成果，Git 模式在集成通过后更新 |
| tasks/RUN/ | 运行状态、事件和 Markdown 交付物快照 |
| reports/RUN.md | 自动生成的本轮交接报告 |
| .agent/workspaces/ | 临时工作区，成功后清理，阻塞或失败时保留以便排查 |
| .agent/memory/GAME/ROLE.json | 本机按游戏和角色隔离的已验收经验，默认不进 Git 和模板 |

默认使用 `auto`。Git 仓库需要 Git 2.38+、提交身份和本地 develop。普通目录采用独立副本。可用 `--workspace copy` 显式离线运行。Git 模式只提交允许范围内的游戏文件，自动合入本地 develop 后停止。同一游戏只允许一个未结束流程。文件所有权检查用于发现冲突，执行程序仍需可信。

默认以 `src/`、`assets/`、`tests/` 等作为游戏开发目录。接入已有项目时，先将游戏放入 `games/GAME/`，按引擎目录调整 YAML，在 Git 模式下提交游戏基线和配置后再创建流程。阶段的 `needs` 列出依赖，`writes` 中以斜杠结尾的路径表示整个目录，其他项表示精确文件。每个 `deliverables` 都应是范围内的非空文件。并行任务不得声明重叠写入范围。修改配置和流程后运行 `./agent verify` 并重启管理台。现有任务保留创建时的阶段定义。

## 验证与复用

```bash
python3 -m unittest discover -s tests -v
python3 scripts/export_template.py
```

[迁移指南](docs/migration.md) 涵盖空模板、带进度交接、平台适配和验证。另见 [架构决策](docs/decisions/001-local-workflow.md)。当前提供 Codex 聊天调度规程与通用进程接口，Claude Code 专用适配暂缓。

工作台使用本机字体，附带来自 @fontsource/noto-sans-sc 6.0.0 的界面字形子集 AgentGame Han，见 [SIL OFL 1.1](agentgame/web/FONT-LICENSE.txt)。用户自填内容仍可能需要系统中文字体。
