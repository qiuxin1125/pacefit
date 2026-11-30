/* PaceFit 前端（vanilla JS SPA，由 FastAPI 托管） */

const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);
const api = async (path, opts = {}) => {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const message = typeof body.detail === "string" ? body.detail : "请求未完成，请检查输入后重试。";
    const error = new Error(message);
    error.status = res.status;
    throw error;
  }
  return res.json();
};
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

let state = { plan: null, report: null, strategy: "spread3", resCat: "", planId: null };

/* ---------- 导航 ---------- */
function go(view) {
  $$(".view").forEach((v) => v.classList.add("hidden"));
  $("#view-" + view).classList.remove("hidden");
  $$(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  if (view === "plans") loadPlans();
  if (view === "today") loadToday();
  if (view === "resources") loadResources();
}

function toast(msg, ms = 2600) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(t._h);
  t._h = setTimeout(() => t.classList.add("hidden"), ms);
}
const closeModal = (id) => $("#" + id).classList.add("hidden");

/* ---------- 导入页 ---------- */
const EXAMPLES = {
  sql: `# 2周 SQL 学习计划

第一周：查询基础
- 阅读 SQL 文档

第二周：小项目
- 必须完成 SQL 项目（6小时）`,
  react: `我：我想用4周时间系统学完 React，每天下班后大概能学1.5小时，周末多一点。帮我做个计划。

Claude：好的，这是为你定制的 4 周 React 学习计划：

# 4周学完 React 计划

第一周：基础打底
- 学习 JSX 语法与组件基础（2小时）
- 阅读 React 官方文档「快速入门」章节（90分钟）
- 理解 props 与组件组合（1小时）
- 练习：写 3 个静态小组件（90分钟）

第二周：Hooks 核心
- useState 与事件处理（2小时）
- useEffect 完全指南精读（必须，2小时）
- 自定义 Hooks 入门（90分钟）
- 练习：做一个计时器组件（1小时）

第三周：状态管理与路由
- Context API 用法（2小时）
- React Router 基础（90分钟）
- 可选：Zustand 状态库尝鲜（1小时）

第四周：项目实战
- 项目实战：开发一个 TodoList 应用（4小时）
- 部署到 Vercel（1小时）
- 复习总结，整理学习笔记（90分钟）`,
  kaoyan: `我：还有60天就考研了，数学和英语都比较薄弱，每天能学8小时，帮我排个冲刺计划。

ChatGPT：以下是你的考研冲刺 60 天计划：

# 考研冲刺60天计划

第一周：摸底与查漏
- 数学：做一套近年真题摸底（3小时）
- 英语：精读2篇真题阅读，整理生词（2小时）
- 政治：通览核心考案框架（90分钟）
- 复盘错题，建立错题本（1小时）

第二周：数学强化
- 高数重点章节复习：极限与微分（必须，3小时）
- 线代核心：行列式与矩阵（2小时）
- 每天早上背单词30分钟（30分钟）
- 英语真题阅读训练（2小时）

第三周：英语突破
- 真题阅读逐句精translate（3小时）
- 作文模板整理与仿写（2小时）
- 数学真题套卷训练（3小时）

第四周：政治冲刺与全真模拟
- 政治选择题刷题（2小时）
- 全真模拟：按考试时间做整套真题（必须，6小时）
- 可选：英语二小作文拓展练习（1小时）
- 错题回顾与心态调整（90分钟）`,
  fitness: `我：我想用8周时间减脂5公斤，平时久坐，只有晚上和周末有时间，帮我定个健身计划。

豆包：给你一份科学的 8 周减脂计划：

# 健身减脂8周计划

第一周：建立习惯
- 晚上快走30分钟（30分钟）
- 学习基础拉伸动作（30分钟）
- 记录每日饮食，计算热量缺口（30分钟）

第二周：有氧入门
- 帕梅拉30分钟全身燃脂跟练（30分钟）
- 慢跑3公里（必须，30分钟）
- 核心训练10分钟跟练（30分钟）

第三周：加入力量
- 自重力量训练：深蹲俯卧撑（45分钟）
- 有氧：跳绳间歇训练（30分钟）
- 周末爬山或长距离快走（2小时）

第四周：强度提升
- HIIT 高强度间歇训练（30分钟）
- 力量训练：增加负重（45分钟）
- 可选：瑜伽放松拉伸（1小时）`,
};

function fillExample(key) {
  $("#paste-area").value = EXAMPLES[key];
  onPasteInput();
}

const SOURCE_RULES = [
  ["Claude 对话", /Claude|Anthropic|Human[:：]/i],
  ["ChatGPT 对话", /ChatGPT|GPT-?[45o]|OpenAI/i],
  ["豆包对话", /豆包|doubao/i],
  ["Gemini 对话", /Gemini|Bard/i],
];

function onPasteInput() {
  const text = $("#paste-area").value;
  $("#char-count").textContent = `${text.length} / 30000`;
  const hit = SOURCE_RULES.find(([, re]) => re.test(text));
  const hint = $("#source-hint");
  if (hit) {
    hint.textContent = "识别为 " + hit[0];
    hint.className = "badge badge-green";
    hint.style.visibility = "visible";
  } else hint.style.visibility = "hidden";
}

async function startParse() {
  const text = $("#paste-area").value.trim();
  if (!text) return toast("先粘贴一段 AI 对话，或点击示例");
  if (text.length > 30000) return toast("超出 30000 字符限制");
  const btn = $("#parse-btn");
  btn.disabled = true;
  const prog = $("#parse-progress");
  prog.classList.remove("hidden");
  const steps = $$("#parse-progress .step");
  steps.forEach((s) => (s.className = "step"));
  const setStep = (i, st) => (steps[i].className = "step " + st);
  setStep(0, "on");
  try {
    const plan = await api("/api/parse", { method: "POST", body: { text } });
    setStep(0, "done"); setStep(1, "on");
    await new Promise((r) => setTimeout(r, 350));
    setStep(1, "done"); setStep(2, "on");
    state.plan = plan;
    openReview();
    await evaluateNow();
    setStep(2, "done");
  } catch (e) {
    toast("解析失败：" + e.message);
  } finally {
    btn.disabled = false;
    setTimeout(() => prog.classList.add("hidden"), 600);
  }
}

/* ---------- 评估页 ---------- */
function openReview() {
  const p = state.plan;
  $("#plan-title").value = p.title;
  $("#plan-category").value = p.category;
  $("#plan-start").value = p.start_date;
  $("#plan-end").value = p.end_date;
  const srcName = { claude: "Claude", chatgpt: "ChatGPT", doubao: "豆包", gemini: "Gemini", unknown: "未知来源" };
  $("#plan-source").textContent = "来源：" + (srcName[p.source_llm] || p.source_llm);
  $("#plan-engine").textContent = { rule: "规则引擎解析", claude: "Claude 解析", doubao: "豆包解析" }[p.parse_engine] || p.parse_engine;
  renderTaskTree();
  state.report = null;
  $("#eval-report").innerHTML = '<p class="muted">正在试排…</p>';
  $("#confirm-btn").disabled = true;
  go("review");
}

function leaves(tasks) {
  return tasks.flatMap((t) => (t.children && t.children.length ? leaves(t.children) : [t]));
}

function renderTaskTree() {
  const wrap = $("#task-tree");
  wrap.innerHTML = "";
  const renderLeaf = (t, list, idx) => {
    const row = document.createElement("div");
    row.className = "task-row";
    row.innerHTML = `
      <input class="t-title" value="${esc(t.title)}">
      <input class="t-min" type="number" min="5" step="5" value="${t.estimated_min}" aria-label="任务时长（分钟）">
      <small class="muted t-source">${{source: "原文", estimate: "估算", edited: "已调整"}[t.duration_source] || "待核对"}</small>
      <select class="t-pri" title="优先级">
        ${["P0", "P1", "P2"].map((p) => `<option ${p === t.priority ? "selected" : ""}>${p}</option>`).join("")}
      </select>
      <select class="t-tod" title="推荐时段">
        ${[["any", "任意"], ["morning", "早"], ["afternoon", "午"], ["evening", "晚"]]
          .map(([v, l]) => `<option value="${v}" ${v === t.preferred_time ? "selected" : ""}>${l}</option>`).join("")}
      </select>
      <button class="t-del" title="删除">✕</button>`;
    row.querySelector(".t-title").oninput = (e) => { t.title = e.target.value; markDirty(); };
    row.querySelector(".t-min").oninput = (e) => {
      t.estimated_min = +e.target.value || 30;
      t.duration_source = "edited";
      row.querySelector(".t-source").textContent = "已调整";
      markDirty();
    };
    row.querySelector(".t-pri").onchange = (e) => { t.priority = e.target.value; markDirty(); };
    row.querySelector(".t-tod").onchange = (e) => { t.preferred_time = e.target.value; markDirty(); };
    row.querySelector(".t-del").onclick = () => { list.splice(idx, 1); renderTaskTree(); markDirty(); };
    wrap.appendChild(row);
  };
  state.plan.tasks.forEach((root, ri) => {
    if (root.children && root.children.length) {
      const g = document.createElement("div");
      g.className = "task-group";
      g.textContent = root.title;
      wrap.appendChild(g);
      root.children.forEach((c, ci) => renderLeaf(c, root.children, ci));
    } else {
      renderLeaf(root, state.plan.tasks, ri);
    }
  });
  $("#task-count").textContent = `共 ${leaves(state.plan.tasks).length} 个可执行任务`;
}

function addTask() {
  const t = { title: "新任务", description: "", estimated_min: 60, priority: "P1", preferred_time: "any", tags: [], children: [] };
  const tasks = state.plan.tasks;
  const last = tasks[tasks.length - 1];
  if (last && last.children && last.children.length) last.children.push(t);
  else tasks.push(t);
  renderTaskTree();
  markDirty();
}

let dirtyTimer = null;
let evaluationRevision = 0;
function markDirty() {
  evaluationRevision++;
  $("#eval-spinner").classList.remove("hidden");
  $("#eval-report").setAttribute("aria-busy", "true");
  $("#confirm-btn").disabled = true;
  clearTimeout(dirtyTimer);
  dirtyTimer = setTimeout(evaluateNow, 500);
}

async function evaluateNow() {
  clearTimeout(dirtyTimer);
  const revision = ++evaluationRevision;
  $("#confirm-btn").disabled = true;
  const p = state.plan;
  p.title = $("#plan-title") ? $("#plan-title").value || p.title : p.title;
  if (!$("#view-review").classList.contains("hidden")) {
    p.category = $("#plan-category").value;
    p.start_date = $("#plan-start").value || p.start_date;
    p.end_date = $("#plan-end").value || p.end_date;
  }
  try {
    const report = await api("/api/evaluate", { method: "POST", body: { plan: p } });
    if (revision !== evaluationRevision) return;
    state.report = report;
    renderReport();
    $("#confirm-btn").disabled = !report.preview.instances.length;
  } catch (e) {
    if (revision !== evaluationRevision) return;
    state.report = null;
    $("#eval-report").innerHTML = `<p role="alert">${esc(e.message)}</p><button class="btn btn-ghost small" onclick="evaluateNow()">重试</button>`;
  } finally {
    if (revision === evaluationRevision) {
      $("#eval-spinner").classList.add("hidden");
      $("#eval-report").removeAttribute("aria-busy");
    }
  }
}

function renderReport() {
  const r = state.report;
  if (!r) return;
  const levelText = { green: "预算有余量", yellow: "预算偏紧", red: "预算缺口较大" };
  const { instances, unscheduled, calendar, calendar_minutes } = r.preview;
  const slotTime = (value) => value.slice(0, 16).replace("T", " ");
  const outsideCalendar = calendar && (!calendar.active || state.plan.end_date > calendar.end_date);
  $("#eval-report").innerHTML = `
    <section aria-label="排程预览">
      <h3>保存前预览</h3>
      <p class="small">${instances.length ? `可安排 ${instances.length} 个时间块` : "目前没有可安排的时间块，请调整任务或可用时段。"}</p>
      <p class="small muted">${calendar?.active ? `已扣除日历占用和缓冲，合计 ${calendar_minutes} 分钟。` : "可导入已有日历，让计划避开会议和约会。"}
        <button class="btn btn-ghost small" onclick="openCalendar()">日历占用</button>
      </p>
      ${outsideCalendar ? `<p class="small bottleneck">当前计划有日期超出日历快照或时区已变更，请重新导入后确认。</p>` : ""}
      ${unscheduled.length ? `<div class="bottleneck">还有 ${unscheduled.reduce((sum, task) => sum + task.remaining_min, 0)} 分钟未排
        <ul>${unscheduled.map(task => `<li>${esc(task.title)}${task.week ? ` · 限第 ${task.week} 周` : ""} · 剩余 ${task.remaining_min} 分钟</li>`).join("")}</ul></div>` : ""}
      ${instances.length ? `<details><summary>查看具体排程</summary><ol>
        ${instances.map(slot => `<li>${esc(slotTime(slot.start))}–${esc(slot.end.slice(11, 16))} · ${esc(slot.title)}</li>`).join("")}
      </ol></details>` : ""}
      <p class="muted small">保存时会再次核对空闲时段。如有变化，页面会刷新预览。</p>
    </section>
    <div class="prob-ring">
      <div class="prob-num ${r.level}">${r.probability}/100</div>
      <div><b>计划可行性估算 · ${levelText[r.level]}</b><br><span class="muted small">${esc(r.summary)}</span></div>
    </div>
    <div>${r.factors.map((f) => `<div class="factor"><b>${esc(f.name)}</b><span>${esc(f.value)}</span></div>
      <div class="muted small" style="margin:-4px 0 4px">${esc(f.detail)}</div>`).join("")}</div>
    ${r.bottlenecks.map((b) => `<div class="bottleneck">⚠ ${esc(b)}</div>`).join("")}
    <h3 style="margin-top:14px">调整建议</h3>
    ${r.suggestions.map((s, i) => `
      <div class="suggestion">
        <div><b>${esc(s.title)}</b><br><span class="muted small">${esc(s.detail)}</span></div>
        <div style="text-align:right"><span class="s-prob">→ ${s.new_probability}/100</span><br>
          <button class="btn btn-ghost small" onclick="applySuggestion(${i})">一键应用</button></div>
      </div>`).join("")}`;
}

async function applySuggestion(i) {
  const s = state.report.suggestions[i];
  const a = s.action;
  if (a.type === "extend") {
    state.plan.end_date = a.end_date;
    $("#plan-end").value = a.end_date;
  } else if (a.type === "drop_p2") {
    const drop = (list) => {
      for (let j = list.length - 1; j >= 0; j--) {
        if (list[j].children && list[j].children.length) {
          drop(list[j].children);
          if (!list[j].children.length) list.splice(j, 1);
        } else if (list[j].priority === "P2") list.splice(j, 1);
      }
    };
    drop(state.plan.tasks);
    renderTaskTree();
  } else if (a.type === "boost_daily") {
    await api("/api/settings", { method: "POST", body: { extra_min: a.extra_min } });
    toast(`已把每日可用时间延长 ${a.extra_min} 分钟`);
  }
  await evaluateNow();
  toast("已应用：" + s.title);
}

async function confirmPlan() {
  const btn = $("#confirm-btn");
  if (btn.disabled || !state.report?.preview.instances.length) return;
  const revision = evaluationRevision;
  btn.disabled = true;
  try {
    state.plan.title = $("#plan-title").value || state.plan.title;
    const res = await api("/api/plans", {
      method: "POST",
      body: { plan: state.plan, feasibility_score: state.report.probability, preview_token: state.report.preview.token },
    });
    let msg = `已入库并排程 ${res.scheduled} 个时间块`;
    if (res.unscheduled?.length) {
      const remaining = res.unscheduled.reduce((total, task) => total + task.remaining_min, 0);
      msg += `，${res.unscheduled.length} 个任务还有 ${remaining} 分钟未排入日程`;
    }
    toast(msg + "，正在打开计划页…", 3500);
    state.planId = res.plan_id;
    go("plans");
    setTimeout(() => showPlanDetail(res.plan_id), 100);
  } catch (e) {
    toast(e.message);
    if (e.status === 409) await evaluateNow();
  } finally {
    if (revision === evaluationRevision) btn.disabled = false;
  }
}

/* ---------- 计划列表 ---------- */
const CAT_LABEL = { reading: ["📖 读书", "badge-blue"], skill: ["🛠 技能", "badge-green"], fitness: ["💪 锻炼", "badge-orange"], exam: ["📝 考试", "badge-red"], other: ["✨ 其他", "badge-gray"] };

async function loadPlans() {
  const plans = await api("/api/plans");
  const grid = $("#plan-list");
  if (!plans.length) {
    grid.innerHTML = `<p class="muted">还没有计划。去「导入」粘贴一段 AI 对话试试。</p>`;
    $("#plan-detail").innerHTML = "";
    return;
  }
  grid.innerHTML = plans.map((p) => {
    const [label, cls] = CAT_LABEL[p.category] || CAT_LABEL.other;
    const pct = p.progress.total ? Math.round((p.progress.done / p.progress.total) * 100) : 0;
    return `<div class="card plan-card ${p.id === state.planId ? "selected" : ""}" onclick="showPlanDetail(${p.id})">
      <h4>${esc(p.title)}</h4>
      <span class="badge ${cls}">${label}</span>
      <span class="badge badge-gray">${esc(p.start_date)} ~ ${esc(p.end_date)}</span>
      <div class="progress-bar"><i style="width:${pct}%"></i></div>
      <div class="muted small">${p.progress.done}/${p.progress.total} 完成 · 可行性 ${p.feasibility_score == null ? "—" : `${p.feasibility_score}/100`}</div>
    </div>`;
  }).join("");
  if (state.planId) showPlanDetail(state.planId);
}

async function showPlanDetail(id) {
  state.planId = id;
  $$(".plan-card").forEach((c) => c.classList.remove("selected"));
  const d = await api("/api/plans/" + id);
  if (id !== state.planId) return;
  const conflicts = d.tasks.flatMap(task => task.instances.filter(instance => instance.calendar_conflict)
    .map(instance => ({ ...instance, title: task.title })));
  const statusName = { pending: "待排", scheduled: "已排", doing: "进行中", done: "完成", cancelled: "已取消" };
  const lines = d.tasks.map((t) => {
    const isGroup = d.tasks.some((x) => x.parent_task_id === t.id);
    if (isGroup) return `<div class="task-group">${esc(t.title)}</div>`;
    const ins = (t.instances || []).filter((i) => i.status === "scheduled")
      .map((i) => `🗓 ${i.scheduled_start.slice(5, 16)}`).join("、");
    const res = (t.resources || []).map((r) => `<a href="${esc(r.url)}" target="_blank">↗ ${esc(r.title)}</a>`).join("");
    return `<div class="task-line">
      <span class="status-dot ${t.status}"></span>${esc(t.title)}
      <span class="badge badge-gray">${t.estimated_min}min</span>
      <span class="badge badge-gray">${esc(t.priority)}</span>
      <span class="muted small">${t.remaining_min ? `还差 ${t.remaining_min} 分钟` : statusName[t.status] || t.status}</span>
      <button class="btn btn-ghost small" style="float:right" onclick="rematch(${t.id})">⟳ 重新匹配资源</button>
      <div class="sub">${ins ? `<span>${ins}</span>` : ""}${res}</div>
    </div>`;
  }).join("");
  $("#plan-detail").innerHTML = `<div class="detail-box">
    <div class="detail-head">
      <h3>${esc(d.plan.title)}</h3>
      <div style="display:flex;gap:8px">
        <a class="btn btn-ghost" href="/api/plans/${id}/ics">⬇ 导出 .ics 日历</a>
        <button class="btn btn-ghost" onclick="deletePlan(${id})" style="color:var(--red)">删除计划</button>
      </div>
    </div>
    ${conflicts.length ? `<section class="bottleneck" aria-label="已保存排程的冲突">
      <b>${conflicts.length} 个已保存时段与日历重叠</b>
      <ul>${conflicts.map(slot => `<li>${esc(slot.scheduled_start.slice(0, 16))} · ${esc(slot.title)}
        <button class="btn btn-ghost small" onclick="clearConflictingSlot(${id}, ${slot.id})">移回待补排</button></li>`).join("")}</ul>
    </section>` : ""}
    ${d.remaining_min ? `<section class="bottleneck" aria-label="待补排">
      <b>还有 ${d.remaining_min} 分钟待补排</b>
      <p>可以把剩余任务排到截止日之后的七天，已经排好的时间块会保留。</p>
      <button class="btn btn-ghost small" id="fill-preview">查看补排时间</button>
      <div id="fill-result" aria-live="polite"></div></section>` : ""}
    ${lines}</div>`;
  const preview = $("#fill-preview");
  if (preview) preview.onclick = () => fillPlan(id, d.plan.end_date, false);
}

async function clearConflictingSlot(planId, instanceId) {
  if (!confirm("移出这个学习时段，把对应分钟放回待补排？")) return;
  try {
    await api(`/api/instances/${instanceId}/skip`, { method: "POST" });
    await showPlanDetail(planId);
  } catch (error) {
    toast(error.message);
  }
}

async function fillPlan(id, end, apply) {
  const preview = $("#fill-preview"), result = $("#fill-result");
  preview.disabled = true;
  result.textContent = "正在核对空闲时段…";
  try {
    const data = await api(`/api/plans/${id}/fill`, { method: "POST", body: { expected_end: end, apply } });
    if (id !== state.planId) return;
    if (apply) {
      toast(`新增 ${data.instances.length} 个时间块，剩余 ${data.remaining_min} 分钟`);
      await loadPlans();
    } else if (!data.instances.length) {
      result.textContent = "未来补排周没有合适的空档。可以在设置里调整可用时段，再查看补排时间。";
    } else {
      result.innerHTML = `<ul>${data.instances.map(i => `<li>${esc(i.start.slice(0,16).replace("T"," "))}–${esc(i.end.slice(11,16))} · ${esc(i.title)}</li>`).join("")}</ul>
        <p>补排后还差 ${data.remaining_min} 分钟。新的截止日为 ${esc(data.end_date)}。</p>
        <button class="btn btn-primary small" id="fill-apply">确认补排</button>`;
      $("#fill-apply").onclick = () => fillPlan(id, end, true);
    }
  } catch (error) {
    result.textContent = error.message;
  } finally {
    preview.disabled = false;
  }
}

async function rematch(taskId) {
  await api(`/api/tasks/${taskId}/rematch`, { method: "POST" });
  toast("已重新匹配资源");
  showPlanDetail(state.planId);
}

async function deletePlan(id) {
  if (!confirm("删除该计划及其全部任务与日程？")) return;
  await api("/api/plans/" + id, { method: "DELETE" });
  state.planId = null;
  loadPlans();
  toast("已删除");
}

/* ---------- 今日视图 ---------- */
async function loadToday() {
  const d = await api("/api/today");
  $("#today-title").textContent = `今天做什么 · ${d.date}`;
  $("#overdue-banner").innerHTML = d.overdue_count
    ? `<div class="alert"><span>有 ${d.overdue_count} 个任务已延期未完成</span>
       <button class="btn btn-primary" onclick="openReschedule()">立即重排</button></div>` : "";
  const list = $("#today-list");
  if (!d.items.length) {
    list.innerHTML = `<p class="muted">今天没有安排。去「导入」建一个计划，或在「计划」页查看后续日程。</p>`;
    return;
  }
  list.innerHTML = d.items.map((i) => {
    const time = `${i.scheduled_start.slice(11, 16)} - ${i.scheduled_end.slice(11, 16)}`;
    const res = (i.resources || []).map((r) => `<a href="${esc(r.url)}" target="_blank">↗ ${esc(r.title)}</a>`).join("");
    const done = i.status === "done";
    return `<div class="today-item ${done ? "done" : ""}">
      <div class="today-time">${time}</div>
      <div class="today-body">
        <b>${esc(i.title)}</b> <span class="badge badge-gray">${esc(i.priority)}</span>
        <span class="muted small">· ${esc(i.plan_title)}</span>
        <div class="res-links">${res}</div>
      </div>
      ${done ? `<span class="badge badge-green">已完成</span>` : `
        <button class="btn btn-primary small" onclick="markDone(${i.id})">✓ 完成</button>
        <button class="btn btn-ghost small" onclick="markSkip(${i.id})">跳过</button>`}
    </div>`;
  }).join("");
}

async function markDone(id) {
  await api(`/api/instances/${id}/done`, { method: "POST", body: {} });
  toast("已完成，历史完成率已更新 💪");
  loadToday();
}
async function markSkip(id) {
  await api(`/api/instances/${id}/skip`, { method: "POST" });
  loadToday();
}

/* ---------- 重排 ---------- */
function openReschedule() {
  $("#modal-reschedule").classList.remove("hidden");
  setStrategy(state.strategy);
}
function setStrategy(s) {
  state.strategy = s;
  $$("#strategy-row .chip").forEach((c) => c.classList.toggle("chip-on", c.dataset.s === s));
  previewReschedule();
}
async function previewReschedule() {
  const box = $("#reschedule-preview");
  box.innerHTML = `<p class="muted">计算中…</p>`;
  const r = await api("/api/reschedule", { method: "POST", body: { strategy: state.strategy, apply: false } });
  if (!r.overdue.length) {
    box.innerHTML = `<p class="muted">🎉 没有延期任务，无需重排。</p>`;
    return;
  }
  box.innerHTML = `
    <b>${r.overdue.length} 个延期任务：</b>
    ${r.new.map((n) => `<div>· ${esc(n.title)} <span class="arrow">→</span> ${esc(n.start.slice(5, 16))}</div>`).join("")}
    ${r.dropped.map((d) => `<div style="color:var(--red)">· ${esc(d.title)} → 放弃（P2）</div>`).join("")}
    ${r.unscheduled.length ? `<div style="color:var(--yellow)">⚠ ${r.unscheduled.length} 个任务空闲不够排不下</div>` : ""}`;
}
async function applyReschedule() {
  const r = await api("/api/reschedule", { method: "POST", body: { strategy: state.strategy, apply: true } });
  closeModal("modal-reschedule");
  toast(r.applied ? `已重排 ${r.new.length} 个时间块` : "没有需要重排的任务");
  loadToday();
}

/* ---------- 资源库 ---------- */
let resTimer = null;
const debouncedResources = () => { clearTimeout(resTimer); resTimer = setTimeout(loadResources, 300); };
function setResCat(c) {
  state.resCat = c;
  $$("#res-cats .chip").forEach((x) => x.classList.toggle("chip-on", x.dataset.cat === c));
  loadResources();
}
async function loadResources() {
  const q = encodeURIComponent($("#res-search").value || "");
  const list = await api(`/api/resources?q=${q}&category=${state.resCat}`);
  const typeName = { video: "🎬 视频", doc: "📄 文档", exercise: "✏️ 练习", book: "📚 书", course: "🎓 课程" };
  $("#res-grid").innerHTML = list.map((r) => `
    <div class="card res-card">
      <a class="res-title" href="${esc(r.url)}" target="_blank">${esc(r.title)}</a>
      <div class="res-meta">
        <span class="badge badge-gray">${typeName[r.type] || r.type}</span>
        <span class="badge badge-gray">${r.duration_min ? r.duration_min + "min" : "—"}</span>
        <span class="badge badge-gray">${{ beginner: "初", intermediate: "中", advanced: "高" }[r.difficulty] || "—"}</span>
        <span class="muted small">★ ${r.quality_score}</span>
      </div>
      <div class="tags">${(r.tags || "").split(",").filter(Boolean).slice(0, 4)
        .map((t) => `<span class="badge badge-blue">${esc(t)}</span>`).join("")}</div>
    </div>`).join("") || `<p class="muted">没有匹配的资源</p>`;
}

function openSubmit() { $("#modal-submit").classList.remove("hidden"); }
async function submitResource() {
  const url = $("#sub-url").value.trim();
  if (!url) return toast("URL 必填");
  await api("/api/resources", {
    method: "POST",
    body: { url, title: $("#sub-title").value, type: $("#sub-type").value, category: $("#sub-cat").value, tags: $("#sub-tags").value },
  });
  closeModal("modal-submit");
  toast("已提交入库（MVP 先入库后巡检）");
  loadResources();
}

/* ---------- 设置 ---------- */
const winToText = (w) => w.map((x) => `${x[0]}-${x[1]}`).join("\n");
function textToWin(text) {
  const time = /^(?:[01]?\d|2[0-3]):[0-5]\d$/;
  return text.split("\n").map(line => line.trim()).filter(Boolean).map(line => {
    const parts = line.split("-").map(value => value.trim());
    if (parts.length !== 2 || !parts.every(value => time.test(value))) {
      throw new Error("请按 HH:MM-HH:MM 输入，例如 19:00-20:00");
    }
    const [start, end] = parts.map(value => value.padStart(5, "0"));
    if (start >= end) throw new Error("同一行的结束时间须晚于开始时间");
    return [start, end];
  });
}

async function openSettings() {
  const s = await api("/api/settings");
  $("#set-weekday").value = winToText(s.weekday_windows);
  $("#set-weekend").value = winToText(s.weekend_windows);
  $("#set-rate").textContent = `当前历史完成率：${Math.round(s.completion_rate * 100)}%（随任务完成/延期自动更新，用于负荷评估）`;
  $("#modal-settings").classList.remove("hidden");
}
async function saveSettings() {
  try {
    const wd = textToWin($("#set-weekday").value);
    const we = textToWin($("#set-weekend").value);
    await api("/api/settings", { method: "POST", body: { weekday_windows: wd, weekend_windows: we } });
    closeModal("modal-settings");
    toast("可用时段已保存");
    if (state.plan && !$("#view-review").classList.contains("hidden")) await evaluateNow();
  } catch (e) {
    toast(e.message);
  }
}

/* ---------- 已有日历 ---------- */
async function openCalendar() {
  $("#calendar-error").textContent = "";
  $("#calendar-file").value = "";
  $("#calendar-state").textContent = "读取当前占用…";
  $("#calendar-save").disabled = true;
  $("#modal-calendar").classList.remove("hidden");
  $("#calendar-file").focus();
  try {
    renderCalendarState(await api("/api/calendar"));
  } catch (error) {
    $("#calendar-error").textContent = error.message;
  } finally {
    $("#calendar-save").disabled = false;
  }
}

function renderCalendarState({ calendar, timezone }) {
  const text = calendar
    ? calendar.active
      ? `已导入 ${calendar.busy_count} 个占用区间，覆盖至 ${calendar.end_date}。`
      : "日历快照使用了不同的时区，请重新导入。"
    : "尚未导入日历。";
  $("#calendar-state").textContent = `${text} 排程时区 ${timezone}。`;
  $("#calendar-clear").classList.toggle("hidden", !calendar);
  $("#calendar-save").textContent = calendar ? "替换已有占用" : "导入占用";
}

async function importCalendar() {
  const file = $("#calendar-file").files[0];
  if (!file || !file.name.toLowerCase().endsWith(".ics")) {
    $("#calendar-error").textContent = "请选择一个 .ics 文件。";
    return;
  }
  if (file.size > 4000000) {
    $("#calendar-error").textContent = "请选择小于 4 MB 的日历文件。";
    return;
  }
  await changeCalendar("PUT", file);
}

async function clearCalendar() {
  if (!confirm("清除已导入的日历占用？以后排程会按可用时段和已保存任务计算。")) return;
  await changeCalendar("DELETE");
}

async function changeCalendar(method, file) {
  $("#calendar-error").textContent = "";
  $("#calendar-save").disabled = true;
  $("#calendar-clear").disabled = true;
  try {
    const text = file ? await file.text() : undefined;
    const data = await api("/api/calendar", { method, body: file ? { text } : undefined });
    renderCalendarState(data);
    $("#calendar-file").value = "";
    toast(method === "PUT" ? "日历占用已导入" : "日历占用已清除");
    if (state.plan && !$("#view-review").classList.contains("hidden")) await evaluateNow();
    if (state.planId && !$("#view-plans").classList.contains("hidden")) await showPlanDetail(state.planId);
  } catch (error) {
    $("#calendar-error").textContent = error.message;
  } finally {
    $("#calendar-save").disabled = false;
    $("#calendar-clear").disabled = false;
  }
}

/* ---------- 初始化 ---------- */
$("#paste-area").addEventListener("input", onPasteInput);
(async () => {
  try {
    const e = await api("/api/engine");
    const name = { claude: ["Claude 解析", "badge-green"], doubao: ["豆包解析", "badge-green"], rule: ["规则引擎（离线）", "badge-gray"] }[e.engine];
    const badge = $("#engine-badge");
    badge.textContent = name[0];
    badge.className = "badge " + name[1];
  } catch { $("#engine-badge").textContent = "离线"; }
})();
go("import");
