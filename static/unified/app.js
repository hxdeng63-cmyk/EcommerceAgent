/* U1-06 统一聊天界面（所有权：static/unified/app.js，新文件）。
 *
 * 纪律（对照 U1-06 任务书）：
 * - 服务端权威：刷新恢复先查 GET /api/unified/conversations 核验；localStorage
 *   只作定位提示，绝不当持久化证据（MF-2）；
 * - 显式 thread_id：发送时始终携带服务端已登记 thread_id（MF-2）；
 * - 真实进度：进度 chip 只来自 GET /api/unified/events/{task_id}（EventStore 节点
 *   完成投影，after_seq=last_seq 循环续传）与 /api/unified/ui/task/{task_id} 行
 *   progress_node/progress_last_seq；绝不虚构 *_start（MF-4）；
 * - task_id 产生前诚实显示「受理中」（MF-1/4）；无 task_id 轮次（knowledge/
 *   research/unsupported）正常渲染，不虚构任务（MF-1）；
 * - 截止/取消而子任务未终态：显示「已截止 / 已请求取消 / 子任务仍在收尾」及
 *   child_task_id，持续轮询到真实终态，绝不显示「已全部停止」（MF-6）；
 * - 图表/表格：读取 charts.json(chart_datasets) 与 report.json 原生 SVG/HTML
 *   渲染，不假定 PNG 存在（MF-8）；
 * - 不加未实现按钮（无 PDF 导出/无文件上传）；不把 8 个 U1 阶段显示成 8 个业务
 *   Agent；能力徽标只显示真实生效能力/真实路由子代理名。
 */
"use strict";

const TERMINAL_STATES = ["succeeded", "failed", "cancelled", "interrupted"];
const SETTLED_STATES = TERMINAL_STATES.concat(["awaiting_clarification"]);
const FIVE_WS_EVENTS = ["session_created", "assistant_call", "tool_start",
                         "task_result", "error"];

const NODE_LABELS = {
  lifecycle: "生命周期",
  planner: "计划", clarify: "澄清", rejected: "计划被拒", sql: "SQL",
  retrieve: "检索", analysis: "分析", validate: "校验", report: "报告",
};
const EVENT_LABELS = {
  task_created: "任务受理",
  plan_ok: "计划完成",
  plan_clarify: "需要澄清",
  plan_rejected: "计划被拒",
  sql_ok: "SQL 执行完成",
  retrieve_ok: "数据检索完成",
  analysis_ok: "分析完成",
  validate_ok: "校验通过",
  validate_fail: "校验未通过",
  report_ok: "报告生成完成",
  task_succeeded: "任务成功",
  task_failed: "任务失败",
  task_cancelled: "任务取消",
  task_interrupted: "任务中断",
};

const S = {
  conversations: [],
  current: null,          // {conversation_id, thread_id, continuable}
  turns: [],              // 当前会话的轮次视图（服务端合并）
  timers: {},             // key -> timeout id
  ws: null,
  wsThread: null,
  wsReconnectTimer: null,
};
window.__UI = S;                                   // 探针只读观测面
window.__UI_WS_LOG = [];                           // 探针观测：WS 信封日志（上限 500）

// ---------------------------------------------------------------- HTTP
async function api(path, opts) {
  const resp = await fetch(path, opts);
  let body = null;
  try { body = await resp.json(); } catch (e) { body = null; }
  if (!resp.ok) {
    const err = new Error((body && body.detail) || ("HTTP " + resp.status));
    err.status = resp.status;
    throw err;
  }
  return body;
}

function $(id) { return document.getElementById(id); }
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = text;
  return n;
}

// ---------------------------------------------------------------- 启动
async function init() {
  try {
    const h = await api("/healthz");
    const chip = $("health");
    chip.textContent = "健康: pid=" + h.pid + " workers=" + h.workers +
      " 活跃业务=" + h.active_business;
    chip.className = "chip ok";
  } catch (e) {
    $("health").textContent = "健康检查失败: " + e.message;
    $("health").className = "chip bad";
  }
  await loadConversations();
  // MF-2：本地提示仅在被服务端会话列表核验通过时用于预选；否则选服务端最新会话，
  // 绝不用未登记残值静默分叉新会话。
  let hint = null;
  try { hint = JSON.parse(localStorage.getItem("u1ui.hint") || "null"); }
  catch (e) { hint = null; }
  const hinted = hint && S.conversations.find(
    (c) => c.conversation_id === hint.conversation_id &&
           c.thread_id === hint.thread_id);
  if (hinted) {
    await selectConversation(hinted.conversation_id);
  } else if (S.conversations.length) {
    await selectConversation(S.conversations[0].conversation_id);
  } else {
    renderWelcome();
  }
}

async function loadConversations() {
  S.conversations = await api("/api/unified/conversations");
  renderSidebar();
}

function renderSidebar() {
  const ul = $("conv-list");
  ul.textContent = "";
  if (!S.conversations.length) {
    ul.appendChild(el("li", "muted", "（服务端暂无会话）"));
    return;
  }
  for (const c of S.conversations) {
    const li = el("li", "conv-item" +
      (S.current && S.current.conversation_id === c.conversation_id
        ? " active" : ""));
    li.dataset.conversationId = c.conversation_id;
    li.appendChild(el("div", "cid mono",
      c.conversation_id + (c.thread_id ? " · thread=" + c.thread_id : "")));
    const sum = c.last_turn
      ? ("T" + c.last_turn.turn_index + " " + c.last_turn.action +
         (c.last_turn.state ? " · " + c.last_turn.state : "") +
         (c.clarify_pending ? " · 待澄清" : ""))
      : (c.latest_task ? "task " + c.latest_task.state : "（无轮次）");
    li.appendChild(el("div", "sum", sum));
    li.addEventListener("click", () => selectConversation(c.conversation_id));
    ul.appendChild(li);
  }
}

function renderWelcome() {
  $("conv-meta").textContent = "";
  $("conv-meta").appendChild(el("span", "muted",
    "尚未选择会话——发送第一条消息将创建新会话。"));
  $("messages").textContent = "";
  renderClarifyBar();
}

function renderConvMeta() {
  const box = $("conv-meta");
  box.textContent = "";
  if (!S.current) { renderWelcome(); return; }
  const c = S.conversations.find(
    (x) => x.conversation_id === S.current.conversation_id) || S.current;
  box.appendChild(el("span", "mono",
    "conversation_id=" + c.conversation_id +
    (c.thread_id ? " · thread_id=" + c.thread_id : " · （无 thread 绑定，只读历史）")));
  box.appendChild(el("span", "muted",
    "　主 Agent=统一主 Agent（单进程服务 127.0.0.1:8774）；专业能力按轮次真实路由。"));
}

// ---------------------------------------------------------------- 会话切换
async function selectConversation(conversationId) {
  stopAllTimers();
  const c = S.conversations.find((x) => x.conversation_id === conversationId);
  if (!c) return;
  S.current = { conversation_id: c.conversation_id, thread_id: c.thread_id,
                 continuable: !!c.thread_id };
  localStorage.setItem("u1ui.hint", JSON.stringify(
    { conversation_id: c.conversation_id, thread_id: c.thread_id }));
  renderSidebar();
  renderConvMeta();
  connectWS(c.thread_id);
  const [history, subs] = await Promise.all([
    api("/api/unified/conversations/" + conversationId + "/history"),
    api("/api/unified/ui/submissions?conversation_id=" + conversationId),
  ]);
  S.turns = mergeTurns(history.turns || [], subs.submissions || []);
  renderTurns();
  renderClarifyBar();
  for (const t of S.turns) pollTurn(t);
}

// 合并：unified_turns 行（权威）+ 提交登记（补 turn_id/answer/进行中/无 turn 表轮次）
function mergeTurns(historyTurns, submissions) {
  const turns = [];
  const seenIdx = new Set();
  for (const h of historyTurns) {
    seenIdx.add(h.turn_index);
    turns.push({
      key: "turn-" + h.turn_index, kind: "settled-turn",
      conversation_id: S.current.conversation_id,
      turn_id: h.turn_id, turn_index: h.turn_index,
      raw: h.raw_question, resolved: h.resolved_question,
      capability: h.capability, state: h.state, task_id: h.task_id,
      clarify_pending: h.clarify_pending,
      pending_clarification: h.pending_clarification,
      explicit: h.explicit, inherited: h.inherited, refusal: h.refusal,
      verified_result_refs: h.verified_result_refs || [],
      answer_summary: h.answer_summary,
      submission_ref: h.submission_ref,
      created_at_utc: h.created_at_utc,
      events: [], lastSeq: 0, taskLive: null,
    });
  }
  for (const sub of submissions) {
    if (sub.turn_index !== null && sub.turn_index !== undefined &&
        seenIdx.has(sub.turn_index)) {
      const t = turns.find((x) => x.turn_index === sub.turn_index);
      if (t) {
        t.submission_ref = sub.submission_ref;
        if (sub.turn_id) t.turn_id = sub.turn_id;
        if (sub.cutoff) t.cutoff = sub.cutoff;
        if (sub.background) t.background = sub.background;
        if (sub.core_numbers) t.core_numbers = sub.core_numbers;
        if (sub.routed) t.routed = sub.routed;
        if (sub.answer_summary && !t.answer_summary) {
          t.answer_summary = sub.answer_summary;
        }
        if (sub.capability_effective) t.capability_effective = sub.capability_effective;
        if (sub.error) t.error = sub.error;
        continue;
      }
    }
    // 无 turn 表行的轮次（research/supervisor 直答）或进行中提交
    turns.push({
      key: "sub-" + sub.submission_ref, kind: "submission",
      submission_ref: sub.submission_ref,
      conversation_id: sub.conversation_id, thread_id: sub.thread_id,
      turn_id: sub.turn_id, turn_index: sub.turn_index,
      raw: sub.query, resolved: null,
      capability: sub.capability, capability_effective: sub.capability_effective,
      state: sub.turn_state, task_id: sub.task_id,
      mode: sub.mode, guard_status: sub.guard_status,
      answer_summary: sub.answer_summary, error: sub.error,
      cutoff: sub.cutoff, routed: sub.routed, background: sub.background,
      core_numbers: sub.core_numbers, status: sub.status,
      progress_node: sub.progress_node, progress_last_seq: sub.progress_last_seq,
      created_at_utc: sub.created_at_utc,
      events: [], lastSeq: 0, taskLive: null,
    });
  }
  turns.sort((a, b) => (a.turn_index || 1e9) - (b.turn_index || 1e9) ||
    String(a.created_at_utc || "").localeCompare(String(b.created_at_utc || "")));
  return turns;
}

function stopAllTimers() {
  for (const k of Object.keys(S.timers)) {
    clearTimeout(S.timers[k]);
    delete S.timers[k];
  }
}

async function refreshSidebarOnce(t) {
  if (t._sidebarRefreshed) return;
  t._sidebarRefreshed = true;
  try {
    await loadConversations();
    renderSidebar();
  } catch (e) { /* 侧栏刷新失败不反噬轮次面 */ }
}

// ---------------------------------------------------------------- 轮次渲染
function renderTurns() {
  const box = $("messages");
  box.textContent = "";
  if (!S.turns.length) {
    box.appendChild(el("div", "muted", "（本会话暂无轮次——发送第一条消息）"));
  }
  for (const t of S.turns) box.appendChild(renderTurnCard(t));
  box.scrollTop = box.scrollHeight;
}

function renderTurnCard(t) {
  const card = el("div", "turn");
  card.dataset.turnKey = t.key;
  card.dataset.conversationId = t.conversation_id || (S.current && S.current.conversation_id) || "";
  if (t.task_id) card.dataset.taskId = t.task_id;
  if (t.turn_id) card.dataset.turnId = t.turn_id;
  if (t.submission_ref) card.dataset.submissionRef = t.submission_ref;

  const userRow = el("div", "user-row");
  userRow.appendChild(el("span", "who", "用户"));
  userRow.appendChild(el("div", "q", t.raw || "(空)"));
  if (t.resolved && t.resolved !== t.raw) {
    userRow.appendChild(el("div", "resolved", "解析后完整问题：" + t.resolved));
  }
  const fparts = [];
  if (t.explicit && Object.keys(t.explicit).length) {
    fparts.push("显式条件=" + JSON.stringify(t.explicit));
  }
  if (t.inherited && Object.keys(t.inherited).length) {
    fparts.push("继承条件=" + JSON.stringify(t.inherited));
  }
  if (fparts.length) userRow.appendChild(el("div", "filters", fparts.join("；")));
  card.appendChild(userRow);

  const body = el("div", "assistant");
  const meta = el("div", "meta");
  body.appendChild(meta);
  const status = el("div", "status", "");
  status.dataset.role = "status";
  body.appendChild(status);
  const cutoffBox = el("div", "cutoff-banner hidden");
  body.appendChild(cutoffBox);
  const progress = el("div", "progress");
  body.appendChild(progress);
  const answer = el("div", "answer");
  body.appendChild(answer);
  // U3-02：已验证核心数字（FactRef；含品类并集订单样本与 M16 组件的中文标签）
  const facts = el("div", "facts");
  body.appendChild(facts);
  const refusal = el("div", "refusal-box hidden");
  body.appendChild(refusal);
  const errBox = el("div", "error-box hidden");
  body.appendChild(errBox);
  const charts = el("div", "charts");
  body.appendChild(charts);
  const sources = el("div", "sources");
  body.appendChild(sources);
  const actions = el("div", "actions");
  body.appendChild(actions);
  card.appendChild(body);
  t.dom = {
    card, status, cutoffBox, progress, answer, refusal, errBox, charts,
    sources, actions, meta, facts,
  };
  paintTurn(t);
  return card;
}

function renderMetaLine(t) {
  const meta = el("div", "meta");
  const convId = t.conversation_id || (S.current && S.current.conversation_id);
  const bits = ["主 Agent=统一主 Agent",
    "能力=" + effectiveCapability(t)];
  if (t.mode) bits.push("mode=" + t.mode);
  if (t.turn_index !== null && t.turn_index !== undefined) {
    bits.push("turn_index=" + t.turn_index);
  }
  if (t.turn_id) bits.push("turn_id=" + t.turn_id);
  if (t.task_id) bits.push("child_task_id=" + t.task_id);
  if (t.routed && t.routed.length) bits.push("supervisor 路由=" + t.routed.join(","));
  const line = el("span", "mono", bits.join(" · "));
  meta.appendChild(line);
  if (convId) {
    meta.appendChild(el("span", "mono muted", "　conversation_id=" + convId));
  }
  return meta;
}

// U3-02：核心数字中文标签（population 与 rated 分母分列；不混用 M02）
const CORE_NUMBER_LABELS = {
  "cohort_delivered_valid_orders": "品类并集订单样本（已送达）",
  "rated_orders": "有评分订单数（M16 分母）",
  "unrated_orders": "无评分订单数",
  "m16_order_bad_review_rate": "订单差评率（M16，D04 评分 1–2 / 有评分订单）",
  // U3-03（RT-03 / RT-10）
  "m11_category_sales_contribution": "品类销售贡献",
  "m13_delivery_late_rate_naturaldays": "配送超时率（M13，按自然日；分母=有效配送日期订单）",
  "m01_monthly_goods_revenue_delivered_brl": "商品销售额（已送达）",
  "m02_valid_delivered_orders": "有效已送达订单数",
  "m04_avg_order_value_delivered_brl": "客单价",
  "m10_sales_mom_pct_goods_revenue": "商品销售额环比",
};
function coreNumberLabel(r) {
  const base = CORE_NUMBER_LABELS[r.metric_id] || r.metric_id;
  if (r.metric_id === "m16_order_bad_review_rate" && r.component === "numerator") {
    return "差评订单数（D04 评分 1–2，M16 分子）";
  }
  if (r.metric_id === "m16_order_bad_review_rate" && r.component === "denominator") {
    return "有评分订单数（M16 分母）";
  }
  if (r.metric_id === "m13_delivery_late_rate_naturaldays" && r.component === "numerator") {
    return "配送超时订单数（M13 分子）";
  }
  if (r.metric_id === "m13_delivery_late_rate_naturaldays" && r.component === "denominator") {
    return "有效配送日期订单数（M13 分母；非评分订单）";
  }
  if (r.metric_id === "m11_category_sales_contribution" && (r.unit === "ratio" || r.unit === "share")) {
    return "品类销售贡献占比（分母=全部品类总额）";
  }
  return base;
}

function effectiveCapability(t) {
  if (t.capability_effective) return t.capability_effective;
  // U3-01：默认入口解析轮的可读能力名
  if (t.capability === "mixed") return "mixed（Supervisor 组合路由）";
  return t.capability || "待路由";
}

function statusInfo(t) {
  if (t.kind === "pending") {
    return { text: "受理中（提交已接受，等待任务 ID…）", cls: "warn" };
  }
  if (t.status === "error") {
    return { text: "提交失败（服务端错误回执）", cls: "bad" };
  }
  if (t.error) {
    // 诚实错误回执（如 MODEL_UNAVAILABLE 等）——不得显示为完成
    return { text: "本轮失败（真实错误回执: " + (t.error.code || "") + "）",
             cls: "bad" };
  }
  const live = t.taskLive;
  const st = (live && live.state) || t.state || null;
  if (!t.task_id) {
    // 无 task_id 轮次：knowledge/research 直答或 unsupported 拒答
    if (t.capability === "unsupported" || t.refusal) {
      return { text: "已拒绝（不支持维度，诚实拒答，未创建任务）", cls: "warn" };
    }
    if (st === "failed") return { text: "失败（真实终态）", cls: "bad" };
    // U3-01：缺统计月份的澄清轮（未提交任务）——如实显示等待澄清，不标「已完成」
    if (st === "awaiting_clarification" || t.clarify_pending) {
      return { text: "等待澄清（缺少统计月份，本轮未提交任务；请按「YYYY年M月。」补充）",
               cls: "warn" };
    }
    if (t.capability === "knowledge" || (t.capability_effective || "").includes("knowledge")) {
      return { text: "知识解答完成（无 task_id 轮次）", cls: "ok" };
    }
    if (t.capability === "research" || (t.capability_effective || "").includes("research")) {
      return { text: "背景检索完成（无 task_id 轮次）", cls: "ok" };
    }
    if (t.answer_summary) return { text: "已完成（无 task_id 轮次）", cls: "ok" };
    return { text: "受理中（提交已接受，等待任务 ID…）", cls: "warn" };
  }
  const childRef = "child_task_id=" + t.task_id;
  if (st === "awaiting_clarification") {
    return { text: "等待澄清（执行已收口，等待补充；child_task_id=" + t.task_id + "）",
             cls: "warn" };
  }
  if (!TERMINAL_STATES.includes(st)) {
    const bits = [];
    if (t.cutoff) bits.push("已截止");
    if (live && live.cancel_requested) bits.push("已请求取消");
    if (bits.length) bits.push("子任务仍在收尾");
    else bits.push("执行中");
    return { text: bits.join(" · ") + "（" + childRef + "）", cls: "warn" };
  }
  const label = { succeeded: "已完成（真实终态）", failed: "失败（真实终态）",
                   cancelled: "已取消（真实终态）", interrupted: "已中断（真实终态）" }[st];
  return { text: label + "（" + childRef + "）",
           cls: st === "succeeded" ? "ok" : "bad" };
}

function paintTurn(t) {
  const d = t.dom;
  if (!d) return;
  // meta 行随真实回执刷新（turn_id/task_id/turn_index 在受理后逐项补齐）
  d.meta.textContent = "";
  d.meta.appendChild(renderMetaLine(t));
  const si = statusInfo(t);
  d.status.textContent = si.text;
  d.status.className = "status " + si.cls;

  // 截止/取消横幅（MF-6：未终态必显示已截止/已请求取消/子任务仍在收尾 + child 引用）
  const live = t.taskLive;
  const st = (live && live.state) || t.state || null;
  const terminal = TERMINAL_STATES.includes(st);
  const cutoffBits = [];
  if (t.cutoff) {
    cutoffBits.push("已截止（原因=" + cutoffReason(t.cutoff) + "）");
    if (live && live.cancel_requested && !terminal) {
      cutoffBits.push("已请求取消");
    }
    if (!terminal) cutoffBits.push("子任务仍在收尾（持续轮询至真实终态）");
    else cutoffBits.push("子任务真实终态=" + st);
    cutoffBits.push("引用 " + (t.task_id ? "child_task_id=" + t.task_id : "（任务 ID 未产生）"));
    d.cutoffBox.textContent = cutoffBits.join(" · ");
    d.cutoffBox.classList.remove("hidden");
  } else if (live && live.cancel_requested && !terminal) {
    d.cutoffBox.textContent = "已请求取消 · 子任务仍在收尾（持续轮询至真实终态）· 引用 child_task_id=" + t.task_id;
    d.cutoffBox.classList.remove("hidden");
  } else {
    d.cutoffBox.classList.add("hidden");
  }

  // 拒答面板（unsupported：无任务、诚实拒答）
  if (t.refusal) {
    d.refusal.textContent = "诚实拒答（不静默丢条件）：" +
      JSON.stringify(t.refusal, null, 1);
    d.refusal.classList.remove("hidden");
  } else {
    d.refusal.classList.add("hidden");
  }

  // 错误面板
  if (t.error) {
    d.errBox.textContent = "错误回执（诚实错误面）：" + (t.error.code || "") +
      " " + (t.error.detail_masked || "");
    d.errBox.classList.remove("hidden");
  } else if (live && live.error_message_masked &&
             TERMINAL_STATES.includes(st) && st !== "succeeded") {
    d.errBox.textContent = "真实原因（脱敏）：" + live.error_message_masked;
    d.errBox.classList.remove("hidden");
  } else {
    d.errBox.classList.add("hidden");
  }

  // U3-02：已验证核心数字表（服务端 guard.core_numbers；逐行携带 source_field）
  d.facts.textContent = "";
  if (t.core_numbers && t.core_numbers.length) {
    d.facts.appendChild(el("div", "chart-title", "已验证核心数字（FactRef，来自真实报告字段）"));
    const tbl = el("table", "data-table");
    const hd = el("tr");
    // U3-03：行身份品类（Top-N 每行 category）与 cohort 筛选集合分列展示
    for (const h of ["指标", "数值", "单位", "品类（行）", "品类集合（筛选）", "州/时期"]) hd.appendChild(el("th", "", h));
    tbl.appendChild(hd);
    for (const r of t.core_numbers) {
      const tr = el("tr");
      const cats = (r.filters && r.filters.categories) ? r.filters.categories.join("+") : "";
      tr.appendChild(el("td", "", coreNumberLabel(r)));
      // U3-03：比率按源字段 4dp 展示，并给出「约 N%」（由已验证值×100，不提高精度）
      const isRatio = r.unit === "ratio" || r.unit === "share";
      const pct = isRatio && Number.isFinite(Number(r.value)) && r.value !== ""
        ? "（约 " + (Number(r.value) * 100).toFixed(2) + "%）" : "";
      tr.appendChild(el("td", "", String(r.value) + pct));
      tr.appendChild(el("td", "", r.unit === "count" ? "订单数" : r.unit));
      tr.appendChild(el("td", "", r.category ? String(r.category) : "—"));
      tr.appendChild(el("td", "", cats || "—"));
      const states = r.filters && r.filters.states ? r.filters.states.join(",") + " · " : "";
      tr.appendChild(el("td", "", states + (r.period === "full_period" ? "全期" : String(r.period || ""))));
      tbl.appendChild(tr);
    }
    d.facts.appendChild(tbl);
  }

  // 回答文本（knowledge/research/supervisor）
  d.answer.textContent = t.answer_summary || "";
  if (t.task_id && t.taskLive && t.taskLive.progress_node) {
    d.answer.appendChild(el("div", "progress-note mono",
      "任务进度锚: progress_node=" + t.taskLive.progress_node +
      " @ seq=" + t.taskLive.progress_last_seq));
  }

  // 进度 chips（真实事件；按 seq 升序；无虚构）
  d.progress.textContent = "";
  if (t.task_id) {
    for (const ev of t.events) d.progress.appendChild(eventChip(ev));
    if (!t.events.length && !terminal) {
      d.progress.appendChild(el("span", "muted",
        "（暂无节点完成事件——受理中/等待首个节点完成）"));
    }
    if (t.events.length) {
      d.progress.appendChild(el("div", "progress-note",
        "共 " + t.events.length + " 条真实节点完成事件（seq 与后端 EventStore 一致）"));
    }
  }

  // 来源/引用面
  renderSources(t);

  // 操作按钮（仅真实已实现能力：取消 / 终止当前澄清）
  renderActions(t);

  // 澄清引导条随最新轮次状态实时更新（YYYY年M月。格式引导 + 终止当前澄清）
  renderClarifyBar();
}

function cutoffReason(cutoff) {
  if (!cutoff) return "";
  return cutoff.reason || (cutoff.cancel && cutoff.cancel.reason) || "unknown";
}

function eventChip(ev) {
  const label = EVENT_LABELS[ev.type] || ev.type;
  const chip = el("span", "chip ev",
    label + " · " + (NODE_LABELS[ev.node] || ev.node || "?") + " · #" + ev.seq);
  chip.dataset.seq = ev.seq;
  chip.dataset.nodeType = ev.node || "";
  chip.dataset.evType = ev.type || "";
  return chip;
}

function renderSources(t) {
  const d = t.dom;
  d.sources.textContent = "";
  const lines = [];
  const live = t.taskLive;
  if (live && live.result_ref) {
    lines.push("报告来源: " + live.result_ref +
      (live.report_sha256 ? " · report sha256=" + live.report_sha256.slice(0, 16) + "…" : ""));
  }
  for (const ref of t.verified_result_refs || []) {
    if (ref.child_task_id) {
      lines.push("已验证结果引用: child_task_id=" + ref.child_task_id +
        (ref.report_sha256 ? " · sha=" + String(ref.report_sha256).slice(0, 16) + "…" : ""));
    }
  }
  for (const ev of t.events) {
    if (ev.versions) {
      lines.push("数据版本: " + JSON.stringify(ev.versions));
      break;
    }
  }
  for (const b of t.background || []) {
    const bits = ["背景来源: " + (b.title || b.kind || "web")];
    if (b.url) bits.push(b.url);
    if (b.era) bits.push("era=" + b.era);
    if (b.claim_type) bits.push("claim_type=" + b.claim_type);
    lines.push(bits.join(" · "));
  }
  if (t.state === "succeeded" && t.task_id && !(t.dom.charts.childElementCount)) {
    // 报告/图表在 hydrateArtifacts 中渲染；此处不做占位假象
  }
  if (!lines.length) return;
  for (const ln of lines) d.sources.appendChild(el("div", "", ln));
}

function renderActions(t) {
  const d = t.dom;
  d.actions.textContent = "";
  const live = t.taskLive;
  const st = (live && live.state) || t.state || null;
  if (!t.task_id) return;
  const active = !TERMINAL_STATES.includes(st);
  const cancelBtn = el("button", "btn small danger");
  cancelBtn.classList.add("cancel");
  if (st === "awaiting_clarification") {
    cancelBtn.textContent = "终止当前澄清";          // MF-6 明确标注
  } else if (active) {
    cancelBtn.textContent = "取消当前任务";
  } else {
    return;   // 终态：无可用操作（不放未实现按钮）
  }
  cancelBtn.dataset.mode = st === "awaiting_clarification" ? "clarify" : "task";
  cancelBtn.addEventListener("click", async () => {
    cancelBtn.disabled = true;
    try {
      await api("/api/unified/cancel/" + t.task_id, { method: "POST" });
      pollTurn(t, 300);
    } catch (e) {
      showComposerError("取消失败: " + e.message);
    } finally {
      cancelBtn.disabled = false;
    }
  });
  d.actions.appendChild(cancelBtn);
}

function renderClarifyBar() {
  const bar = $("clarify-bar");
  bar.textContent = "";
  const last = S.turns.length ? S.turns[S.turns.length - 1] : null;
  const pending = last && (last.clarify_pending ||
    (last.taskLive && last.taskLive.state === "awaiting_clarification"));
  if (!pending) { bar.classList.add("hidden"); return; }
  bar.classList.remove("hidden");
  const msg = (last.pending_clarification && last.pending_clarification.message)
    || "上一轮等待澄清";
  bar.appendChild(el("span", "",
    "上一轮等待澄清（" + msg + "）。请按「YYYY年M月。」格式答复，例如「2018年5月。」"));
  const btn = el("button", "btn small danger", "终止当前澄清");
  const tid = last.task_id;
  if (tid) {
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        await api("/api/unified/cancel/" + tid, { method: "POST" });
        refreshCurrent();
      } catch (e) {
        showComposerError("终止失败: " + e.message);
      } finally { btn.disabled = false; }
    });
  } else {
    btn.disabled = true;
  }
  bar.appendChild(btn);
}

function showComposerError(msg) {
  const box = $("composer-error");
  box.textContent = msg;
  box.classList.remove("hidden");
  clearTimeout(box._t);
  box._t = setTimeout(() => box.classList.add("hidden"), 8000);
}

// ---------------------------------------------------------------- 轮询/订阅
function schedule(key, fn, ms) {
  clearTimeout(S.timers[key]);
  S.timers[key] = setTimeout(fn, ms);
}

function turnStillVisible(t) {
  return S.turns.some((x) => x.key === t.key);
}

async function pollTurn(t, delayMs) {
  if (!turnStillVisible(t)) return;
  schedule("poll-" + t.key, async () => {
    if (!turnStillVisible(t)) return;
    try {
      // ① 进行中提交：登记面轮询（受理中 → 任务 ID → 结果）
      if (t.kind === "pending" && t.submission_ref) {
        const sub = await api("/api/unified/ui/submission/" + t.submission_ref);
        if (sub.turn_id) {
          t.turn_id = sub.turn_id;
          t.dom.card.dataset.turnId = sub.turn_id;
        }
        if (sub.turn_index !== null && sub.turn_index !== undefined) {
          t.turn_index = sub.turn_index;
        }
        if (sub.task_id && !t.task_id) {
          t.task_id = sub.task_id;
          t.dom.card.dataset.taskId = t.task_id;
        }
        if (sub.task_live) t.taskLive = sub.task_live;
        if (sub.capability_effective) t.capability_effective = sub.capability_effective;
        if (sub.guard_status) t.guard_status = sub.guard_status;
        if (sub.cutoff) t.cutoff = sub.cutoff;
        if (sub.error) t.error = sub.error;
        if (sub.answer_summary) t.answer_summary = sub.answer_summary;
        if (sub.background) t.background = sub.background;
        if (sub.core_numbers) t.core_numbers = sub.core_numbers;
        if (sub.routed) t.routed = sub.routed;
        if (sub.status === "resolved" || sub.status === "error") {
          if (sub.status === "error") { t.status = "error"; paintTurn(t); return; }
          // 轮次已收口：从服务端历史取权威轮次（persisted truth）
          if (!t.task_id) { await refreshCurrent(); return; }
          t.kind = "submission";
        }
        paintTurn(t);
      }
      // ② 任务面：详情 + 事件尾随（真实进度源）
      if (t.task_id) {
        const detail = await api("/api/unified/ui/task/" + t.task_id);
        t.taskLive = detail;
        await tailEvents(t);
        paintTurn(t);
        const st = detail.state;
        const terminal = TERMINAL_STATES.includes(st);
        const keepPolling = !terminal &&
          !(st === "awaiting_clarification" && !detail.cancel_requested);
        if (keepPolling) {
          schedule("poll-" + t.key, () => pollTurn(t, 0), 1200);
        } else {
          refreshSidebarOnce(t);
          if (st === "succeeded") {
            await hydrateArtifacts(t);
            paintTurn(t);
          }
        }
      } else if (t.kind === "settled-turn" && !t.events.length) {
        // 历史 commerce 轮次（刷新恢复）：task_id 在 unified_turns 行上
        if (t.task_id) { /* 上面分支已处理 */ }
      }
    } catch (e) {
      if (e.status === 404) {
        // 任务尚未在磁盘登记（受理极早期）——稍后重试
        schedule("poll-" + t.key, () => pollTurn(t, 0), 1000);
      } else {
        schedule("poll-" + t.key, () => pollTurn(t, 0), 2500);
      }
    }
  }, delayMs || 0);
}

async function tailEvents(t) {
  // MF-4：按 last_seq 循环续传（无丢无重；DOM chip 与 EventStore 逐条一致）
  for (let loop = 0; loop < 5; loop++) {
    const res = await api("/api/unified/events/" + t.task_id +
      "?after_seq=" + t.lastSeq);
    const rows = res.events || [];
    if (!rows.length) break;
    const seen = new Set(t.events.map((e) => e.seq));
    for (const row of rows) {
      if (!seen.has(row.seq)) {
        t.events.push(row);
        t.lastSeq = Math.max(t.lastSeq, row.seq);
      }
    }
    t.events.sort((a, b) => a.seq - b.seq);
    if (rows.length < 200) break;
  }
}

async function hydrateArtifacts(t) {
  // MF-8：charts.json(chart_datasets) + report.json 原生渲染；不假定 PNG 存在
  const d = t.dom;
  if (!d || d.charts.childElementCount) return;
  const base = "/api/unified/conversations/" +
    (t.conversation_id || (S.current && S.current.conversation_id)) +
    "/tasks/" + t.task_id + "/artifacts/";
  try {
    const charts = await api(base + "charts.json");
    const datasets = charts.chart_datasets || [];
    for (const cd of datasets.slice(0, 6)) renderChart(d.charts, cd);
    if (!datasets.length) {
      d.charts.appendChild(el("div", "muted", "（本报告无图表数据集）"));
    }
  } catch (e) {
    d.charts.appendChild(el("div", "muted", "（charts.json 不可用: " + e.message + "）"));
  }
  try {
    const report = await api(base + "report.json");
    renderReportTables(d.charts, report);
  } catch (e) {
    d.charts.appendChild(el("div", "muted", "（report.json 不可用: " + e.message + "）"));
  }
}

function renderChart(container, cd) {
  const block = el("div", "chart-block");
  block.appendChild(el("div", "chart-title",
    (cd.title || cd.chart_id) + "（类型=" + cd.type + "）"));
  const series = (cd.series && cd.series[0]) || { points: [] };
  const pts = (series.points || []).filter((p) => p.value !== null &&
    p.value !== undefined);
  if (cd.type === "bar") {
    block.appendChild(barSvg(pts));
  } else {
    block.appendChild(pointsTable(pts));
  }
  if (cd.source && cd.source.sql_sha256) {
    block.appendChild(el("div", "muted", "SQL sha=" + cd.source.sql_sha256));
  }
  container.appendChild(block);
}

function barSvg(pts) {
  const NS = "http://www.w3.org/2000/svg";
  const rowH = 26, labelW = 190, valueW = 110;
  const width = 640;
  const height = Math.max(40, pts.length * rowH + 10);
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("width", String(width));
  svg.setAttribute("height", String(height));
  svg.setAttribute("role", "img");
  const max = Math.max(...pts.map((p) => Math.abs(Number(p.value) || 0)), 1);
  pts.forEach((p, i) => {
    const y = 8 + i * rowH;
    const label = document.createElementNS(NS, "text");
    label.setAttribute("x", "0");
    label.setAttribute("y", String(y + 13));
    label.setAttribute("fill", "#93a0b8");
    label.setAttribute("font-size", "11");
    label.textContent = String(p.label).slice(0, 24);
    svg.appendChild(label);
    const w = Math.max(2, (width - labelW - valueW - 10) *
      Math.abs(Number(p.value) || 0) / max);
    const rect = document.createElementNS(NS, "rect");
    rect.setAttribute("x", String(labelW));
    rect.setAttribute("y", String(y));
    rect.setAttribute("width", String(w));
    rect.setAttribute("height", "16");
    rect.setAttribute("fill", "#4f8cff");
    rect.setAttribute("rx", "3");
    svg.appendChild(rect);
    const val = document.createElementNS(NS, "text");
    val.setAttribute("x", String(width - valueW + 4));
    val.setAttribute("y", String(y + 13));
    val.setAttribute("fill", "#e6ecf7");
    val.setAttribute("font-size", "11");
    val.textContent = formatNum(p.value) +
      (p.exploratory ? "（exploratory）" : "");
    svg.appendChild(val);
  });
  return svg;
}

function formatNum(v) {
  const n = Number(v);
  if (!isFinite(n)) return String(v);
  return Math.abs(n) >= 100 ? n.toFixed(1) : String(Math.round(n * 1e4) / 1e4);
}

function pointsTable(pts) {
  const table = el("table", "data-table");
  const thead = el("thead");
  const hr = el("tr");
  for (const hname of ["label", "value", "metric_key"]) {
    hr.appendChild(el("th", "", hname));
  }
  thead.appendChild(hr);
  table.appendChild(thead);
  const tbody = el("tbody");
  for (const p of pts) {
    const tr = el("tr");
    tr.appendChild(el("td", "", String(p.label)));
    tr.appendChild(el("td", "", formatNum(p.value)));
    tr.appendChild(el("td", "", String(p.metric_key || "")));
    tbody.appendChild(tr);
  }
  table.appendChild(tbody);
  return table;
}

function renderReportTables(container, report) {
  const monthly = (report.stats || {}).monthly || {};
  const execs = monthly.executions || [];
  execs.slice(0, 4).forEach((ex, i) => {
    const cols = ex.columns || [];
    const rows = ex.rows || [];
    if (!cols.length || !rows.length) return;
    const block = el("div", "chart-block");
    block.appendChild(el("div", "chart-title",
      "report.json 核心表（stats.monthly.executions[" + i + "]，" +
      rows.length + " 行）"));
    const table = el("table", "data-table");
    const thead = el("thead");
    const hr = el("tr");
    for (const c of cols) hr.appendChild(el("th", "", String(c)));
    thead.appendChild(hr);
    table.appendChild(thead);
    const tbody = el("tbody");
    for (const row of rows.slice(0, 20)) {
      const tr = el("tr");
      for (const v of row) tr.appendChild(el("td", "", String(v)));
      tbody.appendChild(tr);
    }
    table.appendChild(tbody);
    block.appendChild(table);
    if (ex.sql_sha256) {
      block.appendChild(el("div", "muted", "SQL sha=" + ex.sql_sha256));
    }
    container.appendChild(block);
  });
}

// ---------------------------------------------------------------- 刷新当前会话
async function refreshCurrent() {
  if (!S.current) return;
  stopAllTimers();
  const [history, subs] = await Promise.all([
    api("/api/unified/conversations/" + S.current.conversation_id + "/history"),
    api("/api/unified/ui/submissions?conversation_id=" + S.current.conversation_id),
  ]);
  S.turns = mergeTurns(history.turns || [], subs.submissions || []);
  renderTurns();
  renderClarifyBar();
  await loadConversations();
  renderSidebar();
  for (const t of S.turns) pollTurn(t);
}

// ---------------------------------------------------------------- 发送
async function send() {
  const input = $("input");
  const q = input.value.trim();
  if (!q) return;
  const body = {
    query: q,
    capability: $("capability").value,
    mode: $("mode").value,
  };
  if (S.current && S.current.thread_id) {
    body.thread_id = S.current.thread_id;   // MF-2：显式传入已登记 thread_id
  }
  const tv = $("timeout").value;
  if (tv) {
    const n = parseInt(tv, 10);
    if (!Number.isInteger(n) || n < 1 || n > 180) {
      showComposerError("截止秒必须为 1..180 整数");
      return;
    }
    body.timeout_s = n;
  }
  $("send").disabled = true;
  try {
    const resp = await api("/api/unified/ask/async", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    $("composer-error").classList.add("hidden");
    input.value = "";
    localStorage.setItem("u1ui.hint", JSON.stringify(
      { conversation_id: resp.conversation_id, thread_id: resp.thread_id }));
    const isNewConv = !S.current ||
      S.current.conversation_id !== resp.conversation_id;
    if (isNewConv) {
      stopAllTimers();
      S.current = { conversation_id: resp.conversation_id,
                     thread_id: resp.thread_id, continuable: true };
      connectWS(resp.thread_id);
      S.turns = [];
      await loadConversations();
      renderSidebar();
      renderConvMeta();
    }
    const t = {
      key: "sub-" + resp.submission_ref, kind: "pending",
      submission_ref: resp.submission_ref,
      conversation_id: resp.conversation_id, thread_id: resp.thread_id,
      raw: q, capability: body.capability, mode: body.mode,
      events: [], lastSeq: 0, taskLive: null,
      created_at_utc: new Date().toISOString(),
    };
    S.turns.push(t);
    $("messages").appendChild(renderTurnCard(t));
    $("messages").scrollTop = $("messages").scrollHeight;
    pollTurn(t);
  } catch (e) {
    showComposerError("提交被拒绝（HTTP " + (e.status || "?") + "）：" + e.message);
  } finally {
    $("send").disabled = false;
  }
}

// ---------------------------------------------------------------- WebSocket
function connectWS(threadId) {
  if (S.ws) {
    try { S.ws.onclose = null; S.ws.close(); } catch (e) { /* 忽略 */ }
    S.ws = null;
  }
  clearTimeout(S.wsReconnectTimer);
  if (!threadId) { S.wsThread = null; return; }
  S.wsThread = threadId;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(proto + "://" + location.host + "/ws/" + threadId);
  S.ws = ws;
  ws.onmessage = (m) => {
    let data = null;
    try { data = JSON.parse(m.data); } catch (e) { return; }
    if (data && data.type === "monitor_event") {
      // 探针观测面：信封键 + 五事件名核验数据
      if (window.__UI_WS_LOG.length < 500) {
        window.__UI_WS_LOG.push({
          event: data.event, keys: Object.keys(data).sort(),
          submission_ref: (data.data || {}).submission_ref || null,
          seq: (data.data || {}).seq ?? null,
          task_id: (data.data || {}).task_id || null,
        });
      }
      const ref = (data.data || {}).submission_ref;
      const t = ref && S.turns.find((x) => x.submission_ref === ref);
      if (t) pollTurn(t, 150);   // WS 通知触发即时尾随（REST 为权威渲染源）
    }
  };
  ws.onclose = () => {
    if (S.wsThread === threadId) {
      S.wsReconnectTimer = setTimeout(() => connectWS(threadId), 2000);
    }
  };
}

// ---------------------------------------------------------------- 绑定
$("send").addEventListener("click", send);
$("input").addEventListener("keydown", (ev) => {
  if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); send(); }
});
$("new-conv").addEventListener("click", () => {
  stopAllTimers();
  S.current = null;
  S.turns = [];
  localStorage.removeItem("u1ui.hint");
  renderSidebar();
  renderWelcome();
  $("input").focus();
});

init();
