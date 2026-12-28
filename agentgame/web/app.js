'use strict';

const $ = selector => document.querySelector(selector);
const view = $('#view');
const roles = {
  designer: ['游戏策划', 'pen'], architect: ['架构设计', 'layers'], developer: ['游戏开发', 'code'],
  artist: ['美术设计', 'brush'], tester: ['质量测试', 'flask'], reviewer: ['独立审查', 'shield'],
  manager: ['项目管理', 'box']
};
const states = {
  waiting: '等待依赖', ready: '待领取', running: '执行中', approval: '待审批',
  done: '已完成', blocked: '已阻塞', failed: '失败', paused: '已暂停', cancelled: '已终止', preview: '未开始'
};
const actions = {approve: '批准', reject: '驳回', unblock: '解除阻塞', retry: '重试', redo: '要求返工'};
const paths = {
  team: 'M2 20v-2a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v2 M13 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M17 4a3 3 0 0 1 0 6 M18 13a5 5 0 0 1 4 5v2',
  grid: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  layers: 'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
  history: 'M3 4v6h6 M3.5 9a9 9 0 1 1 .8 7 M12 7v5l3 2',
  plus: 'M5 12h14 M12 5v14', close: 'M6 6l12 12 M18 6L6 18',
  play: 'M6 4v16l14-8z', pause: 'M6 4h4v16H6z M14 4h4v16h-4z',
  pen: 'M4 16L16 4q2-2 4 0t0 4L8 20l-6 2z M14 6l4 4 M4 16l4 4',
  code: 'M7 6l-6 6 6 6 M17 6l6 6-6 6 M14 4l-4 16',
  brush: 'M9 13L18 3q2-2 3 0t-1 4L11 16 M3 17q0-4 4-4t4 4q0 5-10 4z',
  flask: 'M8 3h8 M10 3v7L4 20q-.5 1 1 1h14q1.5 0 1-1l-6-10V3 M8 14h8',
  shield: 'M12 2l8 3v7q0 6-8 10-8-4-8-10V5z M8.5 12l2.5 2.5 5-5',
  box: 'M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5',
  copy: 'M8 8h13v13H8z M16 5V3H3v13h2',
  right: 'M9 6l6 6-6 6', check: 'M4 12l5 5L20 6',
  file: 'M5 2h9l5 5v15H5z M14 2v6h5 M9 12h6 M9 16h5',
  list: 'M8 5h13 M8 12h13 M8 19h13 M3 5h.6 M3 12h.6 M3 19h.6',
  clock: 'M3 12a9 9 0 1 1 18 0 9 9 0 1 1-18 0 M12 7v5l3 2',
  flow: 'M3 3h6v6H3z M15 15h6v6h-6z M6 9v6q0 3 3 3h6 M9 6h6q3 0 3 3v6',
  game: 'M8 6h8q4 0 5 5l1 6q-1 4-4 2l-3-3H9l-3 3q-4 2-4-2l1-6q1-5 5-5z M6 11h4 M8 9v4 M16 10h.3 M18 12h.3',
  branch: 'M6 3v13 M6 15a4 4 0 0 1 4-4h5a3 3 0 0 0 3-3 M9 19a3 3 0 1 1-6 0 3 3 0 0 1 6 0 M21 5a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
  chat: 'M3 4h18v13H9l-6 4z M7 9h10 M7 13h6'
};
function icon(type) {
  return `<svg class="glyph" aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[type]}"/></svg>`;
}
document.querySelectorAll('[data-icon]').forEach(node => node.insertAdjacentHTML('afterbegin', icon(node.dataset.icon)));

const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, ch => '&#' + ch.charCodeAt(0) + ';');
const stamp = value => new Date(value).toLocaleString('zh-CN', {hour12: false});
const workflow = id => state.workflows.find(item => item.id === id);
const taskTitle = id => tasks.find(task => task.id === id)?.title ?? id;
const currentTask = () => tasks.find(task => task.id === selected);
let state, run, flow, tasks, selected, context, pane = 'detail', filter = 'all';
let busy = false, pollTimer, toastTimer, revision = 0;
const closedRun = () => ['done','cancelled'].includes(run?.status);
const integrating = () => run?.git?.status === 'checking';
const demo = () => flow?.id === 'demo' || run?.workflow === 'demo';

function pill(key = 'preview') {
  return `<span class="status ${escapeHTML(key)}">${escapeHTML(states[key] ?? key)}</span>`;
}
function button(label, action, symbol, variant = '') {
  return `<button type="button" class="${variant}" data-action="${action}">${icon(symbol)}${label}</button>`;
}
function roleInfo(name) {
  return Object.hasOwn(roles, name) ? roles[name] : [name, 'box'];
}

const teamPath = (role, game) => '#team/' + encodeURIComponent(role) + (game ? '/' + encodeURIComponent(game) : '');
const bullets = items => `<ul>${items.map(item => `<li>${escapeHTML(item)}</li>`).join('')}</ul>`;
const fieldList = (label, values) => values?.length
  ? `<div class="block"><h4>${label}</h4>${bullets(values)}</div>` : '';

// Tasks with identical prerequisites can be handed out together.
const groupKey = task => [...task.needs].sort().join('/');
function outline(stages, approvals = false) {
  const groups = new Map();
  for (const task of stages) {
    const key = groupKey(task);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(task.title + (approvals && task.approval ? '（需审批）' : ''));
  }
  return Array.from(groups.values(), titles => titles.join(' ＋ ')).join(' → ');
}

function hero() {
  let buttons = '';
  if (demo()) {
    if (!run) buttons = button('运行演示', 'demo', 'play', 'primary');
    else if (run.playable) buttons = `<a class="button primary" href="/play/${encodeURIComponent(run.id)}/index.html" target="_blank" rel="noopener">${icon('game')}打开试玩</a>`;
    else if (!run.paused && run.status === 'ready') buttons = button('继续运行', 'run', 'play', 'primary');
    if (closedRun()) buttons += button('再跑一次', 'demo', 'history');
  } else if (!run) {
    buttons = button('使用此流程', 'use', 'plus', 'primary');
  } else if (!closedRun() && !integrating() && !run.paused) {
    buttons = button('复制接管指令', 'chat', 'chat', 'primary');
  }
  if (!run) buttons += `<a class="button" href="#library">${icon('layers')}浏览流程库</a>`;
  else if (!closedRun() && !integrating()) {
    buttons += run.paused ? button('恢复调度', 'resume', 'play', 'primary') : button('暂停调度', 'pause', 'pause');
  } else if (closedRun() && !demo()) buttons += button('继续迭代', 'iterate', 'plus', 'primary');
  const title = demo() ? '星湾拾光' : (run?.game || flow.name);
  const subtitle = run ? run.brief : demo()
    ? '用本地脚本完成一款拾星小游戏，从玩法设计到可试玩版本。'
    : outline(tasks);
  const tag = demo() ? '离线演示' : run ? (flow?.name || run.workflow) : '流程预览';
  const count = tasks.filter(t => t.status === 'done').length;
  return `<section class="hero">
    <div class="hero-copy">
      <div class="eyebrow">${icon('game')}${escapeHTML(tag)}<i></i>${run ? pill(run.status) : `${tasks.length} 个阶段 · ${new Set(tasks.map(t => t.role)).size} 个角色`}</div>
      <h1>${escapeHTML(title)}</h1>
      ${run && subtitle.length > 40 ? `<details class="brief"><summary>查看完整需求</summary><p>${escapeHTML(subtitle)}</p></details>` : ''}
      <p class="excerpt">${escapeHTML(subtitle)}</p>
      ${buttons ? `<div class="buttons">${buttons}</div>` : ''}
      ${run ? `<div class="progress"><progress value="${count}" max="${tasks.length}" aria-label="阶段完成数"></progress>${count} / ${tasks.length} 阶段</div>` : ''}
    </div>
  </section>`;
}

function gitRef(label, value, shorten = true) {
  if (!value) return '';
  const full = escapeHTML(value);
  return `<button type="button" class="git-ref" data-action="copy-ref" data-value="${full}"
    title="复制${label} · ${full}" aria-label="复制完整${label} ${full}">
    <span>${label}</span><code>${shorten ? escapeHTML(value.slice(0, 8)) : full}</code>${icon('copy')}
  </button>`;
}

function gitPanel() {
  const git = run?.git;
  if (!git) return '';
  const phases = {
    building: ['执行中', 'running'], checking: ['集成检查中', 'running'],
    blocked: ['合入受阻', 'blocked'], integrated: ['已合入 develop', 'done']
  };
  const [label, tint] = run.status === 'cancelled' ? ['已终止', 'cancelled']
    : run.paused ? ['已暂停', 'paused']
    : Object.hasOwn(phases, git.status) ? phases[git.status] : ['等待集成', 'waiting'];
  const canRetry = git.status === 'blocked' && run.status === 'blocked' && !run.paused
    && tasks.every(t => t.status === 'done');
  const reviewers = tasks.map((task, index) => {
    if (!['tester', 'reviewer'].includes(task.role)) return '';
    const [name, symbol] = roleInfo(task.role);
    const title = tasks.some(t => t !== task && t.role === task.role) ? task.title : name;
    return `<button type="button" class="git-stage" data-action="select" data-index="${index}"
      title="${escapeHTML(task.title)}">${icon(symbol)}<span>${escapeHTML(title)}</span>${pill(task.status)}${icon('right')}</button>`;
  }).join('');
  const checks = (git.checks || []).map(check => `<li>
    ${check.ok ? '<span class="status done">通过</span>' : '<span class="status failed">未通过</span>'}
    <div>${escapeHTML(check.name)}<p>${escapeHTML(check.summary)}</p></div>
  </li>`).join('');
  return `<section class="panel git-panel" aria-labelledby="git-heading">
    <div class="git-head">
      <h2 id="git-heading">${icon('branch')}Git 集成 <span class="status ${tint}" role="status">${label}</span></h2>
      <p>${icon('shield')}合入 main 需用户单独确认，阶段审批仅对当前任务生效。</p>
    </div>
    <div class="git-refs">
      ${gitRef('集成分支', git.branch, false)}${gitRef('基线', git.base)}
      ${gitRef('候选提交', git.head)}${gitRef('develop 提交', git.develop_commit)}
    </div>
    <div class="git-stages">${reviewers}</div>
    ${checks ? `<div class="git-results"><h3>自动检查</h3><ul>${checks}</ul></div>` : ''}
    ${git.reason || canRetry ? `<div class="git-reason">
      <p>${escapeHTML(git.reason)}</p>
      ${canRetry ? button('重试合入 develop', 'integrate', 'history', 'primary') : ''}
    </div>` : ''}
  </section>`;
}

function taskList() {
  const filterOptions = {all: '全部状态', ...Object.fromEntries(tasks.map(t => [t.status, states[t.status]]))};
  const rows = tasks.map((task, index) => {
    if (filter !== 'all' && task.status !== filter) return '';
    const [name, symbol] = roleInfo(task.role);
    const parallel = tasks.some(t => t !== task && groupKey(t) === groupKey(task));
    return `<button class="task" aria-pressed="${task.id === selected}" data-action="select" data-index="${index}">
      <span class="number">${task.status === 'done' ? icon('check') : String(index + 1).padStart(2, '0')}</span>
      <span class="role-icon ${escapeHTML(task.role)}">${icon(symbol)}</span>
      <span class="task-title">${escapeHTML(task.title)}<small>${escapeHTML(name)}${parallel ? ' · 可并行' : ''}</small></span>
      ${pill(task.status)}${icon('right')}
    </button>`;
  }).join('');
  return `<section class="panel">
    <div class="panel-head"><h2>${icon('flow')}开发流程<span class="count">${tasks.length}</span></h2>
      ${run ? `<select id="filter" aria-label="按状态筛选">${Object.entries(filterOptions).map(([key, label]) =>
        `<option value="${escapeHTML(key)}" ${filter === key ? 'selected' : ''}>${escapeHTML(label)}</option>`).join('')}</select>`
      : '<span class="muted">流程预览</span>'}
    </div>
    <div class="rows">${rows || '<p class="empty">没有符合条件的阶段</p>'}</div>
  </section>`;
}

function handoff(task) {
  if (!run) return '';
  let controls = '';
  if (!run.paused && !closedRun() && !integrating()) {
    if (task.status === 'approval') controls = button('批准', 'approve', 'check', 'primary') + button('驳回', 'reject', 'close');
    if (task.status === 'done') controls = button('要求返工', 'redo', 'history');
    if (task.status === 'blocked') controls = button('解除阻塞', 'unblock', 'check', 'primary');
    if (task.status === 'failed') controls = button('重试', 'retry', 'history', 'primary');
  }
  if (task.status === 'ready' && !closedRun() && !demo() && !run.paused) {
    controls = `<p class="muted">交给主 Agent 调度，或在项目目录执行领取命令。</p>
      <div class="command"><code>./agent claim ${escapeHTML(run.id)} --agent ${escapeHTML(task.id)}-${escapeHTML(run.id.slice(-8))} --task ${escapeHTML(task.id)}</code>
      <button class="icon" aria-label="复制领取命令" data-action="copy">${icon('copy')}</button></div>`;
  }
  const report = task.handoff;
  return `${task.agent || task.attempts ? `<p class="meta">${escapeHTML(task.agent || '未分配')} · 已执行 ${Number(task.attempts)} 次</p>` : ''}
    ${task.summary ? `<p class="summary">${escapeHTML(task.summary)}</p>` : ''}
    ${controls ? `<div class="buttons">${controls}</div>` : ''}
    ${report ? `<section class="block handoff">
      <h3>${icon('list')}最近交接 ${report.verdict ? `<span class="count">${escapeHTML(report.verdict)}</span>` : ''}</h3>
      ${report.summary !== task.summary ? `<p class="summary">${escapeHTML(report.summary)}</p>` : ''}
      ${fieldList('变更文件', report.changes)}
      ${fieldList('验证与证据', report.verification)}
      ${fieldList('遗留问题', report.issues)}
      ${fieldList('影响与风险', report.risks)}
      ${fieldList('下一步', report.next_steps)}
      ${fieldList('改进建议', report.suggestions)}
      ${fieldList('可复用经验', report.lessons)}
    </section>` : ''}`;
}
function details() {
  const task = currentTask();
  if (!task) return '<p class="empty">选择一个阶段查看详情</p>';
  const [name, symbol] = roleInfo(task.role);
  const badges = (label, paths, readable = false) => paths.length ? `<div class="block"><h4>${label}</h4><div class="files">
    ${paths.map(path => {
      const code = `<code>${icon('file')}${escapeHTML(path)}</code>`;
      return readable && path.endsWith('.md')
        ? `<a target="_blank" rel="noopener" href="/api/artifact?run=${encodeURIComponent(run.id)}&amp;path=${encodeURIComponent(path)}">${code}</a>`
        : code;
    }).join('')}</div></div>` : '';
  const upstream = tasks.filter(t => t.status === 'done' && task.needs.includes(t.id))
    .flatMap(t => t.deliverables.filter(path => path.endsWith('.md')));
  return `<div class="details">
    <div class="identity"><span class="role-icon ${escapeHTML(task.role)}">${icon(symbol)}</span>
      <div><h3>${escapeHTML(task.title)}</h3><span class="meta">
        ${state.team?.[task.role] ? `<a class="role-link" href="${teamPath(task.role, run?.game)}">${escapeHTML(name)}</a>` : escapeHTML(name)}
        · ${escapeHTML(task.id)}</span></div>
      ${pill(task.status)}
    </div>
    ${task.status === 'approval' ? badges('审批参考文件', upstream, true) : ''}
    ${handoff(task)}
    ${task.branch ? `<div class="git-refs">
      ${gitRef('任务分支', task.branch, false)}${gitRef('基线', task.base_commit)}${gitRef('提交', task.commit)}
    </div>` : ''}
    ${fieldList('验收标准', task.criteria)}
    ${badges('交付文件', task.deliverables, task.status === 'done')}
    ${badges('允许写入', task.writes.filter(path => !task.deliverables.includes(path)))}
    <div class="block"><h4>前置阶段</h4>${task.needs.length ? task.needs.map(id =>
      `<button class="dependency" data-index="${tasks.findIndex(t => t.id === id)}" data-action="select">${escapeHTML(taskTitle(id))} ${icon('right')}</button>`
    ).join(' ') : '无依赖'}${task.approval && !task.approved ? '<p class="approval-hint">此阶段开始前需要用户批准。</p>' : ''}</div>
  </div>`;
}

function events() {
  if (!run?.events.length) return '<p class="empty">启动后，这里会按时间倒序显示运行事件。</p>';
  return `<ol class="events">${[...run.events].reverse().map(event => `<li>
    <time>${escapeHTML(stamp(event.at))} · ${escapeHTML(event.task ? taskTitle(event.task) : event.kind)}</time>
    <p>${escapeHTML(event.message)}</p></li>`).join('')}</ol>`;
}

function messages() {
  const items = run.messages || [];
  const labels = {info:'同步信息', question:'提问', reply:'回复', suggestion:'改进建议', escalation:'上报', decision:'协调意见'};
  const byId = new Map(items.map(item => [item.id, item]));
  const who = id => id === '@manager' ? '主 Agent' : taskTitle(id);
  return `<div class="messages">
    <div class="message-head">
      <span class="muted">本轮共 ${items.length} 条消息${closedRun() ? ' · 只读' : ''}</span>
      ${closedRun() ? '' : button('发送消息', 'compose', 'chat', 'primary')}
    </div>
    ${items.length ? `<ol class="thread">${[...items].reverse().map(item => {
      const original = byId.get(item.reply_to);
      return `<li>
        <div class="message-route"><span class="count">${escapeHTML(labels[item.kind] ?? item.kind)}</span>
          ${item.stale ? '<span class="count">已失效</span>' : ''}
          ${escapeHTML(who(item.sender))} → ${escapeHTML(who(item.to))}
        </div>
        ${original ? `<blockquote>${escapeHTML(original.text)}</blockquote>` : ''}
        <p>${escapeHTML(item.text)}</p>
        <div class="message-meta">
          <time>${escapeHTML(stamp(item.at))} · ${escapeHTML(item.actor)}${item.attempt ? ' · 第 ' + Number(item.attempt) + ' 次' : ''}</time>
          ${!closedRun() && !item.stale && item.to === '@manager' ? `<button type="button" data-action="reply" data-id="${escapeHTML(item.id)}">回复</button>` : ''}
        </div>
      </li>`;
    }).join('')}</ol>` : '<p class="empty">本轮还没有消息</p>'}
  </div>`;
}

function inspect() {
  return `<section class="panel" id="inspector">
    <div class="panel-head tabs">
      <button data-action="detail" aria-pressed="${pane === 'detail'}">${icon('list')}任务详情</button>
      ${run ? `<button data-action="messages" aria-pressed="${pane === 'messages'}">${icon('chat')}团队消息${run.messages?.length ? `<span class="count">${run.messages.length}</span>` : ''}</button>` : ''}
      <button data-action="events" aria-pressed="${pane === 'events'}">${icon('clock')}运行事件</button>
    </div>
    ${pane === 'detail' ? details() : pane === 'messages' ? messages() : events()}
  </section>`;
}

function library() {
  return `<h1 class="page-title">流程库</h1><div class="library">${state.workflows.map(item =>
    `<a class="panel card" href="#preview/${encodeURIComponent(item.id)}">
      <div class="meta">${icon('flow')}${escapeHTML(item.id)}</div>
      <h2>${escapeHTML(item.name)}</h2>
      <p>${escapeHTML(outline(item.stages))}</p>
      <div>${item.stages.length} 个阶段 · ${item.stages.filter(t => t.approval).length} 个审批点 <span>查看流程 ${icon('right')}</span></div>
    </a>`).join('')}</div>`;
}

function historyView() {
  return `<h1 class="page-title">运行记录</h1><div class="panel history">${state.runs.map(item =>
    `<a class="record" href="#workbench/${encodeURIComponent(item.id)}">
      <div><h3>${escapeHTML(item.game)}</h3><small>${escapeHTML(item.id)}</small></div>
      <span>${escapeHTML(workflow(item.workflow)?.name || item.workflow)}</span>
      <time>${escapeHTML(stamp(item.updated_at))}</time>${pill(item.status)}${icon('right')}
    </a>`).join('') || '<p class="empty">暂无运行记录。<a href="#workbench">前往工作台</a></p>'}</div>`;
}

function teamView(roleId, requestedGame) {
  const team = state.team || {};
  const ids = ['manager', 'designer', 'architect', 'developer', 'artist', 'tester', 'reviewer']
    .filter(id => Object.hasOwn(team, id));
  if (!ids.length) {
    view.innerHTML = '<p class="empty">目前没有团队资料，请核对角色配置。</p>';
    return;
  }
  const role = ids.includes(roleId) ? roleId : ids[0];
  const profile = team[role];
  const games = [...new Set([...state.runs.map(item => item.game), ...(state.memory_games || [])])];
  const game = games.includes(requestedGame) ? requestedGame : games[0];
  const avatar = id => `<span class="role-icon ${id}">${icon(roleInfo(id)[1])}</span>`;
  const roster = ids.map(id => `<a class="task" href="${teamPath(id, game)}" ${id === role ? 'aria-current="page"' : ''}>
    ${avatar(id)}<span class="task-title">${escapeHTML(team[id].name)}<small>${id}</small></span>${icon('right')}
  </a>`).join('');
  view.innerHTML = `<h1 class="page-title">团队角色</h1>
    <div class="team-grid">
      <aside class="panel">
        <div class="panel-head"><h2>${icon('team')}研发团队<span class="count">${ids.length}</span></h2></div>
        <div class="rows">${roster}</div>
      </aside>
      <div class="role-profile">
        <section class="panel details">
          <div class="identity">
            ${avatar(role)}<div><h2>${escapeHTML(profile.name)}</h2><small>${role}</small></div>
            <span class="status ${profile.may_rework ? 'done' : ''}">${profile.may_rework ? '可退回上游' : '可建议返工'}</span>
          </div>
          <p>${escapeHTML(profile.mission)}</p>
          <div class="role-fields">
            ${fieldList('职责与权限', profile.capabilities)}
            ${fieldList('需要上报', profile.escalate)}
            ${fieldList('交接要求', profile.handoff)}
            ${fieldList('记忆范围', profile.memory)}
          </div>
          <div class="block">
            <h4>写入权限上限</h4>
            <div class="files">${profile.writes.map(name => `<code>${escapeHTML(name)}</code>`).join('') || '只读'}</div>
            <p class="muted">实际写入范围还受当次任务限制。专业问题可直接沟通，跨团队变更交主 Agent 协调。</p>
          </div>
        </section>
        <section class="panel memory">
          <div class="panel-head">
            <h2>${icon('history')}长期记忆</h2>
            ${game ? `<select id="memory-game" data-role="${role}" aria-label="选择游戏">
              ${games.map(name => `<option ${game === name ? 'selected' : ''}>${escapeHTML(name)}</option>`).join('')}
            </select>` : ''}
          </div>
          <div id="entries" aria-live="polite" class="details">${game ? '正在读取记忆…' : '项目完成后，可在这里查看此角色的独立记忆。'}</div>
        </section>
      </div>
    </div>`;
  if (game) loadMemory($('#entries'), role, game);
}

async function loadMemory(target, role, game) {
  // Keep the specific target so a slow response can only update its own profile.
  try {
    const {entries} = await request(null, '/api/memory?' + new URLSearchParams({game, role}));
    if (!entries.length) {
      target.textContent = '该角色在此项目中还没有记忆。';
      return;
    }
    target.innerHTML = [...entries].reverse().map(entry => {
      const source = state.runs.some(item => item.id === entry.run && item.game === game)
        ? `<a class="role-link" href="#workbench/${encodeURIComponent(entry.run)}">${escapeHTML(entry.run)}</a>`
        : escapeHTML(entry.run);
      return `<article>
        <div class="meta">${source} · ${escapeHTML(entry.task)} · ${escapeHTML(stamp(entry.at))}</div>
        <p class="summary">${escapeHTML(entry.summary)}</p>
        ${entry.lessons?.length ? bullets(entry.lessons) : ''}
        ${gitRef('提交', entry.commit)}
      </article>`;
    }).join('');
  } catch (error) {
    target.textContent = '无法读取记忆。' + error.message;
  }
}

function draw() {
  if (!state) return;
  const [page, id, game] = location.hash.slice(1).split('/');
  const nav = ['library','history','team'].includes(page) ? page : 'workbench';
  document.querySelectorAll('nav a').forEach(link => {
    if (link.hash === '#' + nav) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  });
  if (nav === 'team') return teamView(id, game);
  if (nav !== 'workbench') {
    view.innerHTML = nav === 'library' ? library() : historyView();
    return;
  }
  run = page === 'preview' ? null : id ? state.runs.find(r => r.id === id) : state.runs[0];
  flow = workflow(run?.workflow || (page === 'preview' ? id : 'demo'));
  if ((!run && id && page !== 'preview') || (!run && !flow)) {
    view.innerHTML = '<p class="empty">未找到该运行或流程。<a href="#library">浏览流程库</a></p>';
    return;
  }
  tasks = run?.tasks || flow.stages;
  const key = run?.id || 'preview-' + flow.id;
  if (key !== context) {
    context = key;
    pane = 'detail';
    filter = 'all';
    selected = (tasks.find(t => ['approval','failed','blocked'].includes(t.status))
      || tasks.find(t => ['running','ready'].includes(t.status)) || tasks[0]).id;
  }
  if (!tasks.some(task => task.status === filter)) filter = 'all';
  const oldScroll = $('.events, .thread')?.scrollTop;
  view.innerHTML = hero() + gitPanel() + `<div class="columns">${taskList()}${inspect()}</div>`;
  $('.hero').prepend(landscape);
  const list = $('.events, .thread');
  if (oldScroll && list) list.scrollTop = oldScroll;
}

function toast(message) {
  clearTimeout(toastTimer);
  $('#toast').hidden = false;
  $('#toast').textContent = message;
  toastTimer = setTimeout(() => $('#toast').hidden = true, 3200);
}

async function request(data, url = '/api/state') {
  const response = data
    ? await fetch('/api/action', {method: 'POST', body: JSON.stringify(data),
      headers: {'Content-Type':'application/json', 'X-AgentGame':'1'}})
    : await fetch(url, {cache: 'no-store'});
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || '无法执行操作，请重试。');
  return result;
}

async function poll() {
  const ticket = ++revision;
  clearTimeout(pollTimer);
  try {
    const result = await request();
    if (ticket !== revision) return;
    $('#connection').textContent = '本地已连接';
    $('#connection').className = 'online';
    $('[data-action="new"]').disabled = !result.workflows.some(w => w.id !== 'demo');
    if (JSON.stringify(state) !== JSON.stringify(result)) {
      state = result;
      draw();
    }
  } catch (error) {
    if (ticket !== revision) return;
    $('#connection').textContent = '连接中断';
    $('#connection').className = 'offline';
    if (!state) view.textContent = '无法载入工作台，正在重试。' + error.message;
  } finally {
    if (ticket === revision) pollTimer = setTimeout(poll, 2400);
  }
}

async function send(payload, dialog) {
  if (busy) return;
  busy = true;
  const submit = dialog?.querySelector('.primary');
  if (submit) submit.disabled = true;
  try {
    const result = await request(payload);
    dialog?.close();
    await poll();
    if (['create', 'demo'].includes(payload.action)) location.hash = '#workbench/' + result.id;
    else draw();
    toast(payload.action === 'create' ? '已创建任务，等待 Agent 领取。' : '操作已提交');
  } catch (error) {
    if (dialog?.open) dialog.querySelector('.error').textContent = error.message;
    else toast(error.message);
  } finally {
    if (submit) submit.disabled = false;
    busy = false;
  }
}

const createForm = $('#create-form');
const flowSelect = createForm.elements.workflow;
function describeFlow() {
  const current = workflow(flowSelect.value);
  $('#stages-hint').textContent = current ? outline(current.stages, true) : '';
}
flowSelect.addEventListener('change', describeFlow);
function newTask(flowId, game = '') {
  createForm.reset();
  createForm.elements.game.value = game;
  createForm.querySelector('.error').textContent = '';
  flowSelect.replaceChildren(...state.workflows.filter(w => w.id !== 'demo').map(w => new Option(w.name, w.id)));
  if (workflow(flowId)) flowSelect.value = flowId;
  describeFlow();
  $('#new-run').showModal();
}
createForm.addEventListener('submit', event => {
  event.preventDefault();
  send({action: 'create', ...Object.fromEntries(new FormData(createForm))}, $('#new-run'));
});

const decision = $('#decision');
const decisionForm = $('#decision-form');
function choose(action) {
  const note = decisionForm.elements.note;
  note.required = ['reject','unblock','redo'].includes(action);
  note.placeholder = note.required ? '请填写处理意见' : '填写处理意见（选填）';
  note.value = '';
  decision.querySelector('.error').textContent = '';
  $('#decision-title').textContent = actions[action];
  $('#decision-target').textContent = run.game + ' / ' + taskTitle(selected)
    + (run.git && action === 'approve' ? '。仅批准此阶段，合入 main 需用户单独确认。' : '')
    + (action === 'redo' ? '。返工会使下游阶段的当前结果失效。' : '');
  Object.assign(decision.dataset, {run: run.id, task: selected, op: action});
  decision.showModal();
}
decisionForm.addEventListener('submit', event => {
  event.preventDefault();
  const {run, task, op} = decision.dataset;
  send({run, task, action: op, note: decisionForm.elements.note.value.trim()}, decision);
});

// The dialog stays outside the polled view, pinned to the original run while drafting.
const compose = $('#compose');
const messageForm = $('#message-form');
function writeMessage(replyId) {
  if (closedRun()) return;
  const original = run.messages?.find(item => item.id === replyId && item.to === '@manager');
  if (replyId && !original) return;
  const {to, kind} = messageForm.elements;
  messageForm.reset();
  messageForm.querySelector('.error').textContent = '';
  compose.dataset.run = run.id;
  compose.dataset.reply = replyId || '';
  $('#compose-title').textContent = original ? '回复消息' : '发送消息';
  $('#message-context').textContent = `主 Agent · ${run.id}`;
  $('#original-message').hidden = !original;
  $('#original-message').textContent = original?.text ?? '';
  to.replaceChildren(...tasks.map(task => new Option(`${task.title} · ${task.id}`, task.id)));
  to.value = original?.sender ?? selected;
  kind.value = original ? 'reply' : 'info';
  to.disabled = kind.disabled = Boolean(original);
  compose.showModal();
}
messageForm.addEventListener('submit', event => {
  event.preventDefault();
  const {run, reply} = compose.dataset;
  const {to, kind, text} = messageForm.elements;
  const current = state.runs.find(item => item.id === run);
  const error = messageForm.querySelector('.error');
  if (!current || ['done','cancelled'].includes(current.status)) {
    error.textContent = '该轮已结束，消息仅可查看。';
    return;
  }
  if (!text.value.trim()) {
    error.textContent = '请填写消息正文。';
    return;
  }
  const payload = {action: 'message', run, to: to.value, kind: kind.value, text: text.value.trim()};
  if (reply) payload.reply_to = reply;
  send(payload, compose);
});

async function copy(text, message = '指令已复制') {
  try {
    await navigator.clipboard.writeText(text);
    toast(message);
  } catch {
    $('#manual-copy textarea').value = text;
    $('#manual-copy').showModal();
    $('#manual-copy textarea').select();
  }
}
document.addEventListener('click', event => {
  const target = event.target.closest('button[data-action]');
  if (!target) return;
  const action = target.dataset.action;
  if (action === 'close') target.closest('dialog').close();
  if (action === 'new') newTask('new-game');
  if (action === 'iterate') newTask('feature', run.game);
  if (action === 'use') newTask(flow.id);
  if (action === 'demo') send({action});
  if (['pause','resume','run','integrate'].includes(action)) send({action, run: run.id});
  if (Object.hasOwn(actions, action)) choose(action);
  if (action === 'chat') copy(`请按项目 AGENTS.md 接管运行 ${run.id}，启动多个子 Agent 并行处理就绪阶段，完成验收与返工，遇到重大决策请暂停并等我审批。`);
  if (action === 'copy-ref') copy(target.dataset.value, '已复制完整标识');
  if (action === 'copy') copy($('.command code').textContent);
  if (action === 'compose') writeMessage();
  if (action === 'reply') writeMessage(target.dataset.id);
  if (action === 'select') {
    selected = tasks[Number(target.dataset.index)].id;
    if (target.matches('.dependency, .git-stage')) filter = 'all';
    pane = 'detail';
    draw();
    if (matchMedia('(max-width: 820px)').matches) $('#inspector').scrollIntoView();
    else $('.task[aria-pressed="true"]')?.focus({preventScroll: true});
  }
  if (['events','detail','messages'].includes(action)) {
    pane = action;
    draw();
    $('.tabs [aria-pressed="true"]').focus({preventScroll: true});
  }
});

view.addEventListener('change', event => {
  if (event.target.id === 'memory-game') {
    const {value, dataset} = event.target;
    history.replaceState(null, '', teamPath(dataset.role, value));
    teamView(dataset.role, value);
    $('#memory-game').focus({preventScroll: true});
  }
  if (event.target.id === 'filter') {
    filter = event.target.value;
    if (filter !== 'all') selected = tasks.find(t => t.status === filter).id;
    draw();
    $('#filter').focus({preventScroll:true});
  }
});

addEventListener('hashchange', () => {
  draw();
  scrollTo(0, 0);
});
poll();
