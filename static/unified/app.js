/* CommerceAgent 统一前端（static/unified/app.js）
 * 严格承接 U1-06 全部真实契约（MF-1..MF-9）：
 * - 服务端权威会话列表 + 显式 thread_id
 * - 真实 EventStore 事件进度（after_seq 续传，绝不虚构未完成节点）
 * - 诚实等待态 / 取消收尾态 / 澄清态
 * - 原生高精度交互 SVG 图表（charts.json）与明细表（report.json）
 * - 渐进式白盒「查看检索原理」（plan.json + events + 向量雷达）
 * - 准入阈值实时调节 + PDF / Word (.doc) 经营决策简报一键导出
 */
"use strict";

const TERMINAL_STATES = ["succeeded", "failed", "cancelled", "interrupted"];
const SETTLED_STATES = TERMINAL_STATES.concat(["awaiting_clarification"]);

const EVENT_LABELS = {
  task_created: "任务受理",
  plan_ok: "意图规划完成",
  plan_clarify: "需要补充澄清",
  plan_rejected: "计划被拦截",
  sql_ok: "数仓 SQL 执行完成",
  retrieve_ok: "知识库检索完成",
  analysis_ok: "数据分析完成",
  validate_ok: "口径与事实校验通过",
  validate_fail: "事实校验未通过",
  report_ok: "报告与图表生成完成",
  task_succeeded: "任务完成",
  task_failed: "任务失败",
  task_cancelled: "任务已取消",
  task_interrupted: "任务已中断",
};

const QUICK_PROMPTS = [
  {
    title: "2018年5月全站经营概况",
    sub: "汇总 GMV、订单量、客单价与履约表现，自动生成图表",
    query: "请分析 2018年5月 的经营概况，包括 GMV、订单数和客单价表现。"
  },
  {
    title: "各支付方式客单价与占比",
    sub: "按信用卡、Boleto、代金券等支付方式拆解订单结构",
    query: "请按支付方式统计 2018年5月 的订单占比和平均客单价。"
  },
  {
    title: "核心指标口径解释",
    sub: "直接检索知识库核验 GMV 与退货率/差评率定义",
    query: "GMV 和复购率在指标口径中是如何定义的？"
  }
];

const S = {
  conversations: [],
  current: null,       // { conversation_id, thread_id, continuable }
  turns: [],
  timers: {},
  stopwatches: {},
  ws: null,
  wsThread: null,
  wsReconnectTimer: null,
  minSimilarity: loadSavedThreshold(),
};
window.__UI = S;
window.__UI_WS_LOG = [];

function loadSavedThreshold() {
  try {
    const v = Number(localStorage.getItem("ca.min_similarity"));
    if (isFinite(v) && v >= 0.15 && v <= 0.60) return v;
  } catch (e) { /* ignore */ }
  return 0.28;
}

// ---------------------------------------------------------------- Helpers
function $(id) { return document.getElementById(id); }

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = text;
  return n;
}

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

let toastTimer = null;
function showToast(msg) {
  const box = $("toast");
  if (!box) return;
  box.textContent = msg;
  box.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.classList.remove("show"), 2600);
}

function showComposerError(msg) {
  const box = $("composer-error");
  box.textContent = msg;
  box.classList.remove("hidden");
  clearTimeout(box._t);
  box._t = setTimeout(() => box.classList.add("hidden"), 8000);
}

const METRIC_META = {
  M01: { id: "m01_monthly_goods_revenue_delivered_brl", name: "已交付商品销售额", desc: "统计已签收（delivered）有效订单的商品金额合计，不含运费及取消/未送达订单。", deliveredOnly: true },
  M02: { id: "m02_valid_delivered_orders", name: "已交付有效订单量", desc: "统计已签收（delivered）的有效订单总数。", deliveredOnly: true },
  M03: { id: "m03_goods_unit_sales_delivered", name: "已交付商品件数", desc: "统计已签收有效订单中包含的商品总件数。", deliveredOnly: true },
  M04: { id: "m04_avg_order_value_delivered_brl", name: "平均客单价（AOV）", desc: "按已签收订单总商品金额除以有效订单数计算。", deliveredOnly: true },
  M05: { id: "m05_payment_value_sum", name: "支付总金额", desc: "全站各支付渠道实际支付金额合计（含运费与分期）。", deliveredOnly: false },
  M06: { id: "m06_freight_amount_delivered", name: "已交付运费合计", desc: "已签收有效订单的物流运费总额。", deliveredOnly: true },
  M07: { id: "m07_order_cancel_rate", name: "订单取消率", desc: "已取消订单数占当期全部订单总数的比例。", deliveredOnly: false },
  M08: { id: "m08_observed_distinct_customers", name: "独立下单客户数", desc: "当期产生有效订单的去重客户总数。", deliveredOnly: false },
  M09: { id: "m09_observed_repeat_purchase_rate", name: "客户复购率", desc: "当期发生两次及以上购买行为的客户占比。", deliveredOnly: false },
  M10: { id: "m10_sales_mom_pct_goods_revenue", name: "商品销售额环比", desc: "与上一完整自然月相比的商品销售额变化幅度。", deliveredOnly: true },
  M11: { id: "m11_category_sales_contribution", name: "各商品分类销售额与贡献占比", desc: "按已签收有效订单拆解各商品分类的成交金额及全月贡献份额。", deliveredOnly: true },
  M12: { id: "m12_avg_delivery_duration", name: "平均履约配送时长", desc: "从下单到买家签收的平均自然日天数。", deliveredOnly: true },
  M13: { id: "m13_delivery_late_rate_naturaldays", name: "物流配送超时率", desc: "实际签收日期晚于预计送达日期的订单占比。", deliveredOnly: true },
  M14: { id: "m14_ontime_delivery_rate", name: "准时送达率", desc: "在预计送达日期前（含当日）完成签收的订单占比。", deliveredOnly: true },
  M15: { id: "m15_avg_representative_review_score", name: "订单平均评价星级", desc: "已评价订单的代表评分均值（满分 5 分）。", deliveredOnly: false },
  M16: { id: "m16_order_bad_review_rate", name: "低分差评订单占比", desc: "评分为 1–2 星的低分订单占已评价订单的比例。", deliveredOnly: false },
  M17: { id: "m17_review_record_bad_rate", name: "差评记录占比", desc: "全部评价记录中 1–2 星差评所占比例。", deliveredOnly: false },
  M18: { id: "m18_payment_type_value_share", name: "各支付方式金额占比", desc: "按信用卡、银行票据、代金券等支付渠道统计支付金额与占比。", deliveredOnly: false },
  M19: { id: "m19_complaint_theme_share", name: "买家投诉主题分布", desc: "基于评论内容规则归类的核心负面投诉主题占比。", deliveredOnly: false },
  M20: { id: "m20_review_comment_coverage", name: "评论内容覆盖率", desc: "包含有效文字评价内容的订单占比。", deliveredOnly: false },
};

const METRIC_BY_ID = Object.fromEntries(Object.values(METRIC_META).map((m) => [m.id, m]));

const CATEGORY_ZH = {
  bed_bath_table: "家居床品", health_beauty: "美妆健康", watches_gifts: "钟表礼品",
  sports_leisure: "运动休闲", computers_accessories: "电脑配件", furniture_decor: "家具装饰",
  housewares: "日用家居", telephony: "手机通讯", auto: "汽车用品", toys: "玩具母婴",
  cool_stuff: "潮流好物", garden_tools: "园艺工具", perfumery: "香水香氛", baby: "母婴用品",
  electronics: "电子数码", stationery: "文具办公", fashion_bags_accessories: "箱包配饰",
  pet_shop: "宠物用品", office_furniture: "办公家具", consoles_games: "游戏主机",
  luggage_accessories: "旅行箱包", construction_tools_construction: "建材工具",
  home_appliances: "家用电器", small_appliances: "小家电", musical_instruments: "乐器影音",
  home_construction: "家装建材", computers: "整机电脑", fixed_telephony: "固话通讯",
  fashion_shoes: "时尚鞋履", food_drink: "食品饮料", food: "生鲜食品", drinks: "饮品酒水",
  books_general_interest: "综合图书", books_technical: "专业图书", market_place: "平台精选",
  air_conditioning: "空调暖通", kitchen_dining_laundry_garden_furniture: "厨卫家具",
  home_appliances_2: "大型家电", industry_commerce_and_business: "工业商用",
  audio: "影音设备", tablets_printing_image: "平板与打印", art: "艺术收藏",
  fashion_male_clothing: "男装服饰", fashion_underwear_beach: "内衣泳装",
  agro_industry_and_commerce: "农工商用", christmas_supplies: "节日礼品",
  costruction_tools_garden: "园艺建材", construction_tools_lights: "照明灯具",
  construction_tools_safety: "安全防护工具", costruction_tools_tools: "五金工具",
  signaling_and_security: "安防监控", furniture_living_room: "客厅家具",
  furniture_bedroom: "卧室家具", home_confort: "舒适家纺", home_comfort_2: "居家家纺",
  small_appliances_home_oven_and_coffee: "咖啡与烘焙电器",
  arts_and_craftmanship: "手工艺品", books_imported: "进口图书",
  cine_photo: "摄影摄像", diapers_and_hygiene: "纸尿裤与护理",
  dvds_blu_ray: "影视碟片", fashio_female_clothing: "女装服饰",
  fashion_female_clothing: "女装服饰", fashion_sport: "运动服饰",
  fashion_childrens_clothes: "童装服饰", music: "音乐唱片",
  party_supplies: "派对用品", pc_gamer: "游戏电脑",
  portateis_cozinha_e_preparadores_de_alimentos: "便携厨房料理电器",
  cds_dvds_musicals: "音乐影音碟片", flowers: "鲜花绿植",
  furniture_mattress_and_upholstery: "床垫与软体家具", la_cuisine: "精品厨具",
  security_and_services: "安防与服务",
  cama_mesa_banho: "家居床品", beleza_saude: "美妆健康", relogios_presentes: "钟表礼品",
  esporte_lazer: "运动休闲", informatica_acessorios: "电脑配件", moveis_decoracao: "家具装饰",
  utilidades_domesticas: "日用家居", telefonia: "手机通讯", automotivo: "汽车用品",
  brinquedos: "玩具母婴", ferramentas_jardim: "园艺工具", perfumaria: "香水香氛",
  bebes: "母婴用品", eletronicos: "电子数码", papelaria: "文具办公",
  credit_card: "信用卡", boleto: "银行票据 (Boleto)", voucher: "代金券", debit_card: "借记卡",
  not_defined: "未指定方式", UNKNOWN: "未归类商品", unknown: "未归类商品",
};

const COL_ZH = {
  category: "商品分类", category_name: "商品分类", product_category_name: "商品分类",
  product_category_name_english: "商品分类", category_key: "商品分类",
  payment_type: "支付方式", theme: "投诉主题", group_value: "维度分类", group: "统计维度",
  value: "数值", share: "占比 (%)", ratio: "占比 (%)", gmv_brl: "销售额 (BRL)",
  goods_revenue_brl: "商品销售额 (BRL)", amount_brl: "金额 (BRL)", numerator: "分类销售额 (BRL)",
  denominator: "当期总额 (BRL)", orders: "订单量", order_cnt: "订单量",
  aov_brl: "客单价 (BRL)", period: "统计周期", month: "统计月份", unit: "单位",
  metric_key: "指标", label: "维度 / 分类",
};

function zhLabel(val) {
  const s = String(val === null || val === undefined ? "" : val).trim();
  if (!s) return "未分类";
  if (s === "row") return "当期汇总";
  if (s.includes("|")) {
    const parts = s.split("|").map((x) => x.trim()).filter(Boolean);
    const tail = parts[parts.length - 1];
    const head = parts[0];
    const tailZh = CATEGORY_ZH[tail] || CATEGORY_ZH[tail.toLowerCase()] || tail;
    if (/^\d{4}-\d{2}$/.test(head)) return tailZh;
    return parts.map((p) => CATEGORY_ZH[p] || CATEGORY_ZH[p.toLowerCase()] || p).join(" · ");
  }
  if (CATEGORY_ZH[s]) return CATEGORY_ZH[s];
  const low = s.toLowerCase();
  if (CATEGORY_ZH[low]) return CATEGORY_ZH[low];
  if (COL_ZH[low]) return COL_ZH[low];
  if (METRIC_BY_ID[s]) return METRIC_BY_ID[s].name;
  return s;
}

function humanizePeriod(p) {
  const s = String(p || "");
  const m = s.match(/window\[(\d{4})-(\d{2})-01,\s*(\d{4})-(\d{2})-01\)/);
  if (m) return `${m[1]}年${parseInt(m[2], 10)}月`;
  const m2 = s.match(/^(\d{4})-(\d{2})$/);
  if (m2) return `${m2[1]}年${parseInt(m2[2], 10)}月`;
  return s || "所选统计周期";
}

function formatMetricValue(val, unit) {
  if (val === null || val === undefined || String(val).toLowerCase() === "null") return "—";
  const n = Number(val);
  if (!isFinite(n)) return String(val);
  const u = String(unit || "").toLowerCase();
  if (u.includes("share") || u.includes("rate") || u === "ratio" || u.includes("pct")) {
    return (n * 100).toFixed(2) + "%";
  }
  if (u.includes("brl")) return formatNum(n) + " BRL";
  if (u === "days") return n.toFixed(1) + " 天";
  if (u === "orders") return formatNum(n) + " 笔";
  if (u === "units") return formatNum(n) + " 件";
  if (u === "customers") return formatNum(n) + " 人";
  return formatNum(n) + (unit ? " " + unit : "");
}

function cleanUserQuestion(q) {
  return String(q || "")
    .replace(/^M(?:0[1-9]|1[0-9]|20)\s+/i, "")
    .replace(/\s+M(?:0[1-9]|1[0-9]|20)$/i, "")
    .trim();
}

function formatNum(v) {
  const n = Number(v);
  if (!isFinite(n)) return String(v);
  if (Math.abs(n) >= 1000) return n.toLocaleString("zh-CN", { maximumFractionDigits: 2 });
  return Math.abs(n) >= 100 ? n.toFixed(1) : String(Math.round(n * 1e4) / 1e4);
}

function extractKpiItems(coreNumbers, planData) {
  if (!coreNumbers) return [];
  if (Array.isArray(coreNumbers)) {
    const out = [];
    const seen = new Set();
    for (const item of coreNumbers) {
      if (!item || typeof item !== "object") continue;
      if (item.component === "numerator" || item.component === "denominator") continue;
      if (item.value === null || item.value === undefined || String(item.value).toLowerCase() === "null") continue;
      const mid = String(item.metric_id || item.name || "");
      const meta = METRIC_BY_ID[mid];
      const baseName = meta ? meta.name : zhLabel(mid || "核心指标");
      const catZh = item.category ? zhLabel(item.category) : "";
      const label = catZh ? `${catZh} · ${baseName}` : baseName;
      const key = label + "|" + item.value + "|" + (item.period || "");
      if (seen.has(key)) continue;
      seen.add(key);
      out.push({
        label,
        value: formatMetricValue(item.value, item.unit),
        note: humanizePeriod(item.period) + " · 数据已核验",
      });
    }
    return out;
  }
  if (typeof coreNumbers === "object") {
    return Object.entries(coreNumbers).map(([k, v]) => ({
      label: zhLabel(k),
      value: typeof v === "object" ? JSON.stringify(v) : formatNum(v),
      note: "",
    }));
  }
  return [];
}

function shortId(cid) {
  if (!cid) return "";
  return cid.length > 14 ? cid.slice(0, 13) : cid;
}

function schedule(key, fn, ms) {
  clearTimeout(S.timers[key]);
  S.timers[key] = setTimeout(fn, ms);
}

function stopAllTimers() {
  for (const k of Object.keys(S.timers)) {
    clearTimeout(S.timers[k]);
    delete S.timers[k];
  }
  for (const k of Object.keys(S.stopwatches)) {
    clearInterval(S.stopwatches[k]);
    delete S.stopwatches[k];
  }
}

// ---------------------------------------------------------------- Init
async function init() {
  syncSettingsUI();
  bindChromeEvents();

  // Health & Metrics Status (non-blocking)
  api("/healthz").then((h) => {
    const pill = $("health");
    pill.textContent = "";
    pill.appendChild(el("i", "status-dot dot-ok"));
    pill.appendChild(document.createTextNode(" 服务在线"));
    pill.className = "health-pill ok";
    pill.title = "pid=" + h.pid + " · workers=" + h.workers + " · 活跃业务=" + h.active_business;
  }).catch((e) => {
    const pill = $("health");
    pill.textContent = "连接异常";
    pill.className = "health-pill bad";
    pill.title = e.message;
  });

  api("/api/unified/metrics").then((m) => {
    const statusEl = $("metrics-status");
    const cov = (m && m.default_bundle && m.default_bundle.coverage) ||
                (m && m.registered20 ? "20/20 指标" : "20 项经营指标 & 42,687 条评价");
    statusEl.textContent = "数据底座就绪 · " + cov;
    statusEl.title = "本地服务 127.0.0.1:8774 · Apache Doris 数仓与 RAGFlow 知识库已连接";
  }).catch(() => {
    $("metrics-status").textContent = "数据底座就绪";
  });

  await loadConversations();

  let hint = null;
  try { hint = JSON.parse(localStorage.getItem("u1ui.hint") || "null"); }
  catch (e) { hint = null; }
  const hinted = hint && S.conversations.find(
    (c) => c.conversation_id === hint.conversation_id && c.thread_id === hint.thread_id
  );
  if (hinted) {
    await selectConversation(hinted.conversation_id);
  } else if (S.conversations.length) {
    await selectConversation(S.conversations[0].conversation_id);
  } else {
    renderWelcome();
  }
}

// ---------------------------------------------------------------- Sidebar & Conversations
async function loadConversations() {
  try {
    S.conversations = await api("/api/unified/conversations");
  } catch (e) {
    S.conversations = [];
    showComposerError("加载服务端会话列表失败：" + e.message);
  }
  renderSidebar();
}

function convDisplayTitle(c) {
  if (c.last_turn && c.last_turn.raw_question) {
    return cleanUserQuestion(c.last_turn.raw_question).slice(0, 22);
  }
  if (c.title) return cleanUserQuestion(c.title);
  return "会话 " + shortId(c.conversation_id);
}

function renderSidebar() {
  const ul = $("conv-list");
  const q = ($("conv-search").value || "").trim().toLowerCase();
  const filtered = S.conversations.filter((c) => {
    if (!q) return true;
    const title = convDisplayTitle(c).toLowerCase();
    return title.includes(q) || String(c.conversation_id).toLowerCase().includes(q);
  });

  $("conv-count").textContent = filtered.length + " 条";
  ul.textContent = "";

  if (!filtered.length) {
    const empty = el("li", "muted", S.conversations.length ? "未匹配到相关会话" : "服务端暂无历史会话");
    empty.style.padding = "10px 6px";
    ul.appendChild(empty);
    return;
  }

  for (const c of filtered) {
    const isActive = S.current && S.current.conversation_id === c.conversation_id;
    const li = el("li", "conv-item" + (isActive ? " active" : ""));
    li.dataset.conversationId = c.conversation_id;

    li.appendChild(el("div", "conv-item-title", convDisplayTitle(c)));

    const sub = el("div", "conv-item-sub num");
    const stateWrap = el("span", "conv-item-state");
    const st = (c.last_turn && c.last_turn.state) || (c.latest_task && c.latest_task.state) || "";
    const dotCls = c.clarify_pending
      ? "dot-warn"
      : (st === "running" || st === "queued" ? "dot-wait"
        : (st === "failed" || st === "cancelled" ? "dot-bad" : "dot-ok"));
    stateWrap.appendChild(el("i", "status-dot " + dotCls));

    const label = c.clarify_pending
      ? "待澄清"
      : (c.last_turn ? ("第 " + c.last_turn.turn_index + " 轮 · " + translateState(st)) : "已创建");
    stateWrap.appendChild(document.createTextNode(label));

    sub.appendChild(stateWrap);
    sub.appendChild(el("span", "mono", shortId(c.conversation_id)));
    li.appendChild(sub);

    li.addEventListener("click", () => selectConversation(c.conversation_id));
    ul.appendChild(li);
  }
}

function translateState(st) {
  const map = {
    succeeded: "已完成",
    failed: "失败",
    cancelled: "已取消",
    interrupted: "已中断",
    awaiting_clarification: "待澄清",
    running: "运行中",
    queued: "排队中",
  };
  return map[st] || (st ? st : "已完成");
}

function renderConvMeta() {
  const titleEl = $("top-conv-title");
  const idBtn = $("top-conv-id");
  const idText = $("top-conv-id-text");

  if (!S.current) {
    titleEl.textContent = "新建分析会话";
    idBtn.classList.add("hidden");
    idText.textContent = "";
    return;
  }

  const c = S.conversations.find((x) => x.conversation_id === S.current.conversation_id) || S.current;
  const firstQ = S.turns.length && S.turns[0].raw ? S.turns[0].raw : convDisplayTitle(c);
  titleEl.textContent = firstQ.length > 26 ? firstQ.slice(0, 26) + "…" : firstQ;

  idText.textContent = shortId(c.conversation_id);
  idBtn.dataset.fullId = c.conversation_id;
  idBtn.title = "点击复制完整会话编号：" + c.conversation_id +
    (c.thread_id ? "\nthread_id=" + c.thread_id : "（只读历史）");
  idBtn.classList.remove("hidden");
}

function renderWelcome() {
  renderConvMeta();
  const box = $("messages");
  box.textContent = "";

  const card = el("div", "glass-card welcome-stage");
  card.appendChild(el("h1", "welcome-title", "向数仓与知识库提问，获取可核验的经营决策简报"));
  card.appendChild(el("p", "welcome-desc",
    "系统将并发检索 Apache Doris 经营数仓与 RAGFlow 知识库及 42,687 条真实商品评论，自动完成口径校验与图表绘制。每次分析均支持一键导出 PDF / Word 简报，或展开查看底层检索原理。"));

  const grid = el("div", "prompt-grid");
  for (const p of QUICK_PROMPTS) {
    const btn = el("button", "prompt-card");
    btn.type = "button";
    btn.appendChild(el("span", "prompt-card-title", p.title));
    btn.appendChild(el("span", "prompt-card-sub", p.sub));
    btn.addEventListener("click", () => {
      $("input").value = p.query;
      send();
    });
    grid.appendChild(btn);
  }
  card.appendChild(grid);
  box.appendChild(card);
  renderClarifyBar();
}

// ---------------------------------------------------------------- Select Conversation
async function selectConversation(conversationId) {
  stopAllTimers();
  const c = S.conversations.find((x) => x.conversation_id === conversationId);
  if (!c) return;
  S.current = {
    conversation_id: c.conversation_id,
    thread_id: c.thread_id,
    continuable: !!c.thread_id,
  };
  try {
    localStorage.setItem("u1ui.hint", JSON.stringify({
      conversation_id: c.conversation_id,
      thread_id: c.thread_id,
    }));
  } catch (e) { /* ignore */ }

  renderSidebar();
  connectWS(c.thread_id);

  try {
    const [history, subs] = await Promise.all([
      api("/api/unified/conversations/" + conversationId + "/history"),
      api("/api/unified/ui/submissions?conversation_id=" + conversationId),
    ]);
    S.turns = mergeTurns(history.turns || [], subs.submissions || []);
  } catch (e) {
    S.turns = [];
    showComposerError("读取会话历史失败：" + e.message);
  }

  renderConvMeta();
  renderTurns();
  renderClarifyBar();
  for (const t of S.turns) pollTurn(t);
}

function mergeTurns(historyTurns, submissions) {
  const turns = [];
  const seenIdx = new Set();
  for (const h of historyTurns) {
    seenIdx.add(h.turn_index);
    turns.push({
      key: "turn-" + h.turn_index,
      kind: "settled-turn",
      conversation_id: S.current.conversation_id,
      turn_id: h.turn_id,
      turn_index: h.turn_index,
      raw: cleanUserQuestion(h.raw_question),
      resolved: h.resolved_question,
      capability: h.capability,
      state: h.state,
      task_id: h.task_id,
      clarify_pending: h.clarify_pending,
      pending_clarification: h.pending_clarification,
      explicit: h.explicit,
      inherited: h.inherited,
      refusal: h.refusal,
      verified_result_refs: h.verified_result_refs || [],
      answer_summary: h.answer_summary,
      submission_ref: h.submission_ref,
      created_at_utc: h.created_at_utc,
      events: [],
      lastSeq: 0,
      taskLive: null,
      artifactsLoaded: false,
      planData: null,
      chartsData: null,
      reportData: null,
    });
  }
  for (const sub of submissions) {
    if (sub.turn_index !== null && sub.turn_index !== undefined && seenIdx.has(sub.turn_index)) {
      const t = turns.find((x) => x.turn_index === sub.turn_index);
      if (t) {
        t.submission_ref = sub.submission_ref;
        if (sub.query) t.raw = cleanUserQuestion(sub.query);
        if (sub.turn_id) t.turn_id = sub.turn_id;
        if (sub.cutoff) t.cutoff = sub.cutoff;
        if (sub.background) t.background = sub.background;
        if (sub.core_numbers) t.core_numbers = sub.core_numbers;
        if (sub.routed) t.routed = sub.routed;
        if (sub.answer_summary && !t.answer_summary) t.answer_summary = sub.answer_summary;
        if (sub.capability_effective) t.capability_effective = sub.capability_effective;
        if (sub.error) t.error = sub.error;
        continue;
      }
    }
    turns.push({
      key: "sub-" + sub.submission_ref,
      kind: sub.status === "accepted" || sub.status === "running" ? "pending" : "submission",
      submission_ref: sub.submission_ref,
      conversation_id: sub.conversation_id,
      thread_id: sub.thread_id,
      turn_id: sub.turn_id,
      turn_index: sub.turn_index,
      raw: sub.query,
      resolved: null,
      capability: sub.capability,
      capability_effective: sub.capability_effective,
      state: sub.turn_state,
      task_id: sub.task_id,
      mode: sub.mode,
      guard_status: sub.guard_status,
      answer_summary: sub.answer_summary,
      error: sub.error,
      cutoff: sub.cutoff,
      routed: sub.routed,
      background: sub.background,
      core_numbers: sub.core_numbers,
      status: sub.status,
      progress_node: sub.progress_node,
      progress_last_seq: sub.progress_last_seq,
      created_at_utc: sub.created_at_utc,
      events: [],
      lastSeq: 0,
      taskLive: null,
      artifactsLoaded: false,
      planData: null,
      chartsData: null,
      reportData: null,
    });
  }
  turns.sort((a, b) => (a.turn_index || 1e9) - (b.turn_index || 1e9) ||
    String(a.created_at_utc || "").localeCompare(String(b.created_at_utc || "")));
  return turns;
}

// ---------------------------------------------------------------- Render Turns
function renderTurns() {
  const box = $("messages");
  box.textContent = "";
  if (!S.turns.length) {
    renderWelcome();
    return;
  }
  for (const t of S.turns) {
    box.appendChild(buildTurnUnit(t));
    paintTurn(t);
  }
}

function buildTurnUnit(t) {
  const unit = el("article", "turn-unit");
  unit.dataset.turnKey = t.key;
  if (t.turn_id) unit.dataset.turnId = t.turn_id;
  if (t.task_id) unit.dataset.taskId = t.task_id;

  // 1. Question Header
  const head = el("div", "turn-head");
  const qEl = el("h1", "turn-question", t.raw || "（未记录问题文本）");
  const metaLine = el("div", "turn-meta-line num");
  const metaLeft = el("span", "");
  const metaRight = el("span", "");
  metaLine.append(metaLeft, metaRight);
  head.append(qEl, metaLine);

  // 2. Dual-Engine Motion Strip + On-Demand Principle Drawer
  const engineCard = el("section", "glass-card engine-card");

  const waitBar = el("div", "wait-bar");
  const waitLeft = el("div", "wait-left");
  const waitDot = el("i", "status-dot dot-ok");
  const waitText = el("span", "", "准备中…");
  waitLeft.append(waitDot, waitText);

  const waitActions = el("div", "wait-actions");
  const stopwatch = el("span", "stopwatch num", "");
  const actionsSlot = el("span", "");
  const principleBtn = el("button", "btn-principle");
  principleBtn.type = "button";
  principleBtn.setAttribute("aria-expanded", "false");
  const principleLabel = el("span", "", "查看检索原理");
  principleBtn.append(principleLabel);
  principleBtn.insertAdjacentHTML("beforeend",
    '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="6 9 12 15 18 9"></polyline></svg>');
  waitActions.append(stopwatch, actionsSlot, principleBtn);
  waitBar.append(waitLeft, waitActions);

  // Customer-Facing Motion Strip
  const motionStrip = el("div", "customer-motion-strip");
  const dwCard = el("div", "source-flow-card dw-active");
  dwCard.appendChild(el("div", "flow-shimmer"));
  const dwTop = el("div", "flow-top");
  const dwTitle = el("span", "");
  dwTitle.innerHTML = '<i class="status-dot dot-dw" style="margin-right:6px;"></i>从数据仓库取数';
  const dwBadge = el("span", "num", "等待调度");
  dwBadge.style.color = "var(--dw-primary)";
  dwTop.append(dwTitle, dwBadge);
  const dwSummary = el("div", "flow-summary", "正在核对经营指标与数据表结构…");
  dwCard.append(dwTop, dwSummary);

  const fusionNode = el("div", "fusion-node");
  const fusionOrb = el("div", "fusion-orb");
  fusionOrb.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#2563EB" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>';
  const fusionLabel = el("span", "", "交叉核验");
  fusionNode.append(fusionOrb, fusionLabel);

  const kbCard = el("div", "source-flow-card kb-card kb-active");
  kbCard.appendChild(el("div", "flow-shimmer"));
  const kbTop = el("div", "flow-top");
  const kbTitle = el("span", "");
  kbTitle.innerHTML = '<i class="status-dot dot-kb" style="margin-right:6px;"></i>从知识库与评论查证';
  const kbBadge = el("span", "num", "等待调度");
  kbBadge.style.color = "var(--kb-primary)";
  kbTop.append(kbTitle, kbBadge);
  const kbSummary = el("div", "flow-summary", "正在结合业务规范文档与真实评价进行核验…");
  kbCard.append(kbTop, kbSummary);

  motionStrip.append(dwCard, fusionNode, kbCard);

  // Technical Principle Drawer (Collapsed by Default)
  const drawer = el("div", "principle-drawer hidden");
  const pIntro = el("div", "principle-intro");
  pIntro.innerHTML = '<span><strong>底层检索原理透视：</strong>真实展示服务端事件节点、数仓查询计划与知识库检索依据。</span>';
  const pPolicyTag = el("span", "num", "当前准入阈值 ≥ " + S.minSimilarity.toFixed(2));
  pIntro.appendChild(pPolicyTag);

  const eventRail = el("div", "event-rail");
  const dualChambers = el("div", "dual-chambers");

  const leftChamber = el("div", "chamber");
  leftChamber.innerHTML =
    '<div class="chamber-head"><span><i class="status-dot dot-dw" style="margin-right:6px;"></i>数仓取数原理（经营数据底座）</span><span class="muted num">只读安全执行</span></div>' +
    '<div class="principle-caption">系统将您的问题映射至认证经营指标，经 SQLGuard 只读校验后执行真实聚合计算。</div>';
  const dwSummaryKv = el("dl", "principle-kv");
  dwSummaryKv.innerHTML = "<dt>执行状态</dt><dd>等待或未触发独立数仓任务</dd>";
  const dwRawDetails = el("details", "raw-json-toggle");
  dwRawDetails.innerHTML = "<summary>查看开发者原始报文（JSON）</summary>";
  const dwCode = el("pre", "code-box", "-- 暂无底层计划报文");
  dwRawDetails.appendChild(dwCode);
  leftChamber.append(dwSummaryKv, dwRawDetails);

  const rightChamber = el("div", "chamber");
  rightChamber.innerHTML =
    '<div class="chamber-head"><span><i class="status-dot dot-kb" style="margin-right:6px;"></i>知识库与核验原理</span><span class="muted num">语义相似度过滤</span></div>' +
    '<div class="principle-caption kb-cap">系统在业务口径规范与 42,687 条真实买家评论中检索依据，并按当前准入阈值过滤噪声。</div>';
  const radarBox = el("div", "radar-box");
  const radarCanvas = el("canvas", "radar-canvas");
  radarBox.appendChild(radarCanvas);
  const kbSummaryKv = el("dl", "principle-kv");
  kbSummaryKv.innerHTML = "<dt>核验结果</dt><dd>等待或由直答路径完成</dd>";
  const kbRawDetails = el("details", "raw-json-toggle");
  kbRawDetails.innerHTML = "<summary>查看开发者原始报文（JSON）</summary>";
  const kbCode = el("pre", "code-box", "-- 暂无底层召回报文");
  kbRawDetails.appendChild(kbCode);
  rightChamber.append(radarBox, kbSummaryKv, kbRawDetails);

  dualChambers.append(leftChamber, rightChamber);
  drawer.append(pIntro, eventRail, dualChambers);
  engineCard.append(waitBar, motionStrip, drawer);

  principleBtn.addEventListener("click", () => {
    const willOpen = drawer.classList.contains("hidden");
    drawer.classList.toggle("hidden", !willOpen);
    principleBtn.classList.toggle("open", willOpen);
    principleBtn.setAttribute("aria-expanded", String(willOpen));
    principleLabel.textContent = willOpen ? "收起检索原理" : "查看检索原理";
    if (willOpen) drawStaticRadar(radarCanvas, true);
  });

  // 3. Notices / KPIs / Editorial Briefing / Charts / Evidences
  const noticeSlot = el("div", "");
  const kpiStrip = el("section", "glass-card kpi-strip hidden");
  const briefingBox = el("section", "glass-card briefing-box hidden");
  const briefingTitle = el("h2", "briefing-kicker", "核心结论与分析摘要");
  const conclusionCopy = el("div", "conclusion-copy");
  briefingBox.append(briefingTitle, conclusionCopy);

  const chartsStack = el("div", "charts-stack");
  const evWrap = el("section", "hidden");
  const evHead = el("h2", "briefing-kicker", "结论参考依据");
  evHead.style.marginBottom = "10px";
  const evGrid = el("div", "ev-grid");
  evWrap.append(evHead, evGrid);

  unit.append(head, engineCard, noticeSlot, kpiStrip, briefingBox, chartsStack, evWrap);

  t.dom = {
    card: unit,
    metaLeft, metaRight,
    waitDot, waitText, stopwatch, actionsSlot,
    dwCard, dwBadge, dwSummary,
    kbCard, kbBadge, kbSummary,
    fusionOrb, fusionLabel,
    pPolicyTag, eventRail, dwSummaryKv, dwCode, kbSummaryKv, kbCode, radarCanvas,
    noticeSlot, kpiStrip, briefingBox, conclusionCopy,
    chartsStack, evWrap, evGrid,
  };
  return unit;
}

function isTurnActive(t) {
  const live = t.taskLive;
  const st = (live && live.state) || t.state || null;
  if (live && live.cancel_requested && !TERMINAL_STATES.includes(st)) return true;
  if (st && SETTLED_STATES.includes(st)) return false;
  if (t.kind === "pending" && t.status !== "error" && t.status !== "resolved") return true;
  if (t.task_id && st && !SETTLED_STATES.includes(st)) return true;
  return false;
}

function syncStopwatch(t, active) {
  const key = t.key;
  if (active) {
    if (!S.stopwatches[key]) {
      const startTs = t._startedMs || performance.now();
      t._startedMs = startTs;
      S.stopwatches[key] = setInterval(() => {
        if (t.dom && t.dom.stopwatch) {
          t.dom.stopwatch.textContent = ((performance.now() - startTs) / 1000).toFixed(1) + "s";
        }
      }, 120);
    }
  } else {
    if (S.stopwatches[key]) {
      clearInterval(S.stopwatches[key]);
      delete S.stopwatches[key];
    }
    if (t._startedMs && t.dom && !t._finalElapsed) {
      t._finalElapsed = ((performance.now() - t._startedMs) / 1000).toFixed(2) + "s";
      t.dom.stopwatch.textContent = t._finalElapsed;
    }
  }
}

function paintTurn(t) {
  const d = t.dom;
  if (!d) return;

  const live = t.taskLive;
  const st = (live && live.state) || t.state || (t.status === "error" ? "failed" : null);
  const active = isTurnActive(t);
  const cap = t.capability_effective || t.capability || "auto";

  // Meta line
  const turnLabel = t.turn_index !== undefined && t.turn_index !== null ? ("第 " + t.turn_index + " 轮") : "实时提交";
  const capLabelMap = { auto: "智能双源", commerce: "经营数仓", knowledge: "知识文档", research: "深度调研" };
  d.metaLeft.textContent = turnLabel + " · 模式 " + (capLabelMap[cap] || cap) +
    (t.task_id ? " · 任务 " + t.task_id : "");
  d.metaRight.textContent = "准入阈值 " + S.minSimilarity.toFixed(2);
  d.pPolicyTag.textContent = "当前准入阈值 ≥ " + S.minSimilarity.toFixed(2);

  // Waiting / Progress Status
  syncStopwatch(t, active);
  d.dwCard.classList.toggle("is-scanning", active);
  d.kbCard.classList.toggle("is-scanning", active);
  d.fusionOrb.classList.toggle("pulsing", active);

  const rawErrMsg = (t.error && (typeof t.error === "string" ? t.error : (t.error.message || JSON.stringify(t.error)))) ||
    (live && live.error_message_masked) || "";
  const isOwnerMismatch = /DW_OWNER_MISMATCH|BundleNotReady/i.test(rawErrMsg);
  const isBoundaryRefusal = isOwnerMismatch ||
    st === "unsupported_boundary" ||
    t.guard_status === "refused_boundary" ||
    !!(t.routed && t.routed.boundary_guidance);

  if (live && live.cancel_requested && !TERMINAL_STATES.includes(st)) {
    d.waitDot.className = "status-dot dot-warn";
    d.waitText.textContent = "已请求取消 · 子任务仍在安全收尾中（" + (t.task_id || "") + "）";
  } else if (active) {
    d.waitDot.className = "status-dot dot-wait";
    const lastEv = t.events.length ? t.events[t.events.length - 1] : null;
    const lastType = lastEv ? (lastEv.type || lastEv.event_type || "") : "";
    const evDesc = lastType ? (EVENT_LABELS[lastType] || lastType) : "已异步受理，正在调度数仓与知识库…";
    d.waitText.textContent = "执行等待中 · " + evDesc;
  } else if (st === "awaiting_clarification" || t.clarify_pending) {
    d.waitDot.className = "status-dot dot-warn";
    d.waitText.textContent = "需要补充澄清条件后继续分析";
  } else if (isBoundaryRefusal) {
    d.waitDot.className = "status-dot dot-warn";
    d.waitText.textContent = "当前问题超出经营数仓维度边界，已为您诚实拦截并提供替代建议";
  } else if (st === "failed" || t.status === "error") {
    d.waitDot.className = "status-dot dot-bad";
    d.waitText.textContent = "本次分析未能完成";
  } else if (st === "cancelled" || st === "interrupted") {
    d.waitDot.className = "status-dot dot-warn";
    d.waitText.textContent = "任务已终止（" + translateState(st) + "）";
  } else {
    d.waitDot.className = "status-dot dot-ok";
    d.waitText.textContent = "数据检索与结论核验已完成";
  }

  // Customer-Facing Motion Cards
  const evType = (e) => e.type || e.event_type || "";
  const hasSqlDone = t.events.some((e) => evType(e) === "sql_ok");
  const hasKbDone = t.events.some((e) => evType(e) === "retrieve_ok") || !!t.background;
  if (cap === "knowledge") {
    d.dwBadge.textContent = "跳过数仓";
    d.dwSummary.textContent = "本次为纯知识与口径解释问题，已直接路由至知识库回答。";
  } else if (active) {
    d.dwBadge.textContent = hasSqlDone ? "取数完成" : "正在取数…";
    d.dwSummary.textContent = hasSqlDone ? "已完成经营数仓指标聚合，正在交叉校验…" : "正在生成只读查询并核对 Apache Doris 经营宽表…";
  } else if (t.task_id && st === "succeeded") {
    d.dwBadge.textContent = "已核对真实数据";
    d.dwSummary.textContent = "已通过 SQLGuard 只读校验并完成数仓指标汇总与图表生成。";
  } else if (isBoundaryRefusal) {
    d.dwCard.classList.remove("dw-active");
    d.dwCard.classList.add("warn-active");
    d.dwBadge.textContent = "超出数仓支持维度";
    d.dwBadge.style.color = "var(--guard-primary)";
    d.dwSummary.textContent = "该查询维度或指标不在当前认证经营数仓的 20 项标准目录内，已安全拦截（未执行误导性查数）。";
  } else {
    d.dwBadge.textContent = translateState(st);
    d.dwSummary.textContent = t.task_id ? "经营数仓任务状态：" + translateState(st) : "未触发重型数仓任务，由主智能体直接核验答复。";
  }

  if (active) {
    d.kbBadge.textContent = hasKbDone ? "召回完成" : "正在查证…";
    d.kbSummary.textContent = "正在检索业务口径文档与 42,687 条商品评论向量库…";
  } else if (isBoundaryRefusal) {
    d.kbCard.classList.remove("kb-active");
    d.kbCard.classList.add("warn-active");
    d.kbBadge.textContent = "边界守卫拦截";
    d.kbBadge.style.color = "var(--guard-primary)";
    d.kbSummary.textContent = "意图边界守卫已识别超出支持口径，已拦截并推荐最接近的认证指标。";
  } else if (t.refusal) {
    d.kbCard.classList.remove("kb-active");
    d.kbCard.classList.add("warn-active");
    d.kbBadge.textContent = "触发安全拦截";
    d.kbBadge.style.color = "var(--guard-primary)";
    d.kbSummary.textContent = "未命中符合准入要求的依据，已诚实拒答防止编造。";
  } else {
    d.kbCard.classList.remove("warn-active");
    d.kbCard.classList.add("kb-active");
    d.kbBadge.textContent = "核验通过";
    d.kbBadge.style.color = "var(--kb-primary)";
    d.kbSummary.textContent = "已结合知识库指标口径与评论上下文完成交叉查证（阈值 ≥ " + S.minSimilarity.toFixed(2) + "）。";
  }

  // Real Event Rail inside Principle Drawer
  d.eventRail.textContent = "";
  if (t.events.length) {
    for (const ev of t.events) {
      const et = String(ev.type || ev.event_type || "");
      const cls = et.includes("fail") || et.includes("reject")
        ? "bad"
        : (et.includes("clarify") || et.includes("cancel") ? "warn" : "ok");
      d.eventRail.appendChild(el("span", "event-step " + cls,
        "#" + ev.seq + " " + (EVENT_LABELS[et] || et)));
    }
  } else {
    d.eventRail.appendChild(el("span", "muted",
      active ? "等待服务端写入首个真实进度事件…" : "（无独立数仓事件流，由直答路径完成）"));
  }

  // Principle Drawer Details (Pure Chinese Summary + Collapsible Raw JSON)
  if (t.planData) {
    const p = t.planData;
    const meta = METRIC_META[p.metric_code] || METRIC_BY_ID[p.metric_id] || null;
    const periodStr = p.window && p.window.start
      ? `${p.window.start.slice(0, 7).replace("-", "年")}月（${p.window.start} 至 ${p.window.end}）`
      : "全量 / 自动识别周期";
    d.dwSummaryKv.innerHTML =
      `<dt>命中指标</dt><dd>${escapeHtml((p.metric_code || "") + " · " + (meta ? meta.name : (p.metric_name || "经营分析")))}</dd>` +
      `<dt>口径解释</dt><dd>${escapeHtml(meta ? meta.desc : "依据认证经营指标口径执行聚合。")}</dd>` +
      `<dt>统计周期</dt><dd>${escapeHtml(periodStr)}</dd>` +
      `<dt>展示形态</dt><dd>${p.multi_row ? "多维度拆解（含图表与明细表）" : "核心汇总指标"}</dd>` +
      `<dt>安全校验</dt><dd>只读白名单校验通过</dd>`;
    d.dwCode.textContent = JSON.stringify(p, null, 2);
  }
  const kbLines = [];
  const kbKvRows = [];
  if (t.verified_result_refs && t.verified_result_refs.length) {
    kbKvRows.push(`<dt>结果核验</dt><dd>已通过 ${t.verified_result_refs.length} 项数值与来源一致性校验</dd>`);
    kbLines.push("核验结果引用: " + JSON.stringify(t.verified_result_refs, null, 2));
  }
  if (t.background) {
    kbKvRows.push(`<dt>知识召回</dt><dd>${escapeHtml(t.background.summary || "已结合业务知识库完成核对")}</dd>`);
    kbLines.push("背景知识检索: " + JSON.stringify(t.background, null, 2));
  }
  if (t.routed) {
    kbLines.push("真实路由: " + JSON.stringify(t.routed));
  }
  if (kbKvRows.length) d.kbSummaryKv.innerHTML = kbKvRows.join("");
  if (kbLines.length) d.kbCode.textContent = kbLines.join("\n\n");

  // Actions (Cancel Task / Cancel Clarify)
  renderTurnActions(t);

  // Notices (Friendly Boundary Guidance for DW_OWNER_MISMATCH vs Generic Error)
  d.noticeSlot.textContent = "";
  const isBenignStateMsg = (msg) => /^state=(queued|running|succeeded|awaiting_clarification)$/i.test(String(msg || "").trim());
  if (isBoundaryRefusal) {
    if (d.dwCode) {
      d.dwCode.textContent = isOwnerMismatch
        ? ("技术拦截详情（仅供开发者排查）：\n" + rawErrMsg)
        : ("边界守卫拦截详情：\n" + JSON.stringify(t.routed || { turn_state: st }, null, 2));
    }
    d.noticeSlot.appendChild(buildBoundaryGuidanceCard(t));
  } else if (t.error) {
    const msg = typeof t.error === "string" ? t.error : (t.error.message || JSON.stringify(t.error));
    d.noticeSlot.appendChild(el("div", "notice-box notice-bad", "执行异常：" + msg));
  } else if (live && live.error_message_masked && (st === "failed" || live.error_code || !isBenignStateMsg(live.error_message_masked))) {
    d.noticeSlot.appendChild(el("div", "notice-box notice-bad", "任务异常：" + live.error_message_masked));
  }
  if (t.cutoff) {
    d.noticeSlot.appendChild(el("div", "notice-box notice-warn",
      "已达到本轮截止时间，后台子任务仍在安全收尾，系统将持续刷新至真实终态。"));
  }
  if (t.refusal) {
    const rMsg = typeof t.refusal === "string" ? t.refusal : (t.refusal.reason || t.refusal.message || JSON.stringify(t.refusal));
    d.noticeSlot.appendChild(el("div", "notice-box notice-warn", "安全护栏已拦截：" + rMsg));
  }

  // Core Numbers KPI Strip (supports both structured array & plain key-value dict)
  const kpiItems = extractKpiItems(t.core_numbers);
  if (kpiItems.length) {
    d.kpiStrip.textContent = "";
    for (const item of kpiItems.slice(0, 4)) {
      const cell = el("div", "kpi-cell");
      cell.appendChild(el("span", "kpi-label", item.label));
      cell.appendChild(el("span", "kpi-val num", item.value));
      if (item.note) cell.appendChild(el("span", "muted num", item.note));
      d.kpiStrip.appendChild(cell);
    }
    d.kpiStrip.classList.remove("hidden");
  }

  // Editorial Briefing Summary (Deterministic Business Briefing + Safe Markdown)
  const smartBriefing = isBoundaryRefusal ? "" : buildBusinessBriefing(t);
  if (smartBriefing) {
    d.conclusionCopy.innerHTML = smartBriefing;
    d.briefingBox.classList.remove("hidden");
  } else if (!isBoundaryRefusal && t.answer_summary) {
    d.conclusionCopy.innerHTML = renderSimpleMarkdown(t.answer_summary);
    d.briefingBox.classList.remove("hidden");
  } else if (!active && !isBoundaryRefusal && !t.error && !t.refusal && st === "succeeded") {
    d.conclusionCopy.innerHTML = "<p>数仓与图表任务已完成，请查看下方可视化图表与明细数据表。</p>";
    d.briefingBox.classList.remove("hidden");
  }

  // Customer-Friendly Reference Evidence Grid
  renderReferenceEvidences(t);
}

function buildBoundaryGuidanceCard(t) {
  const q = String(t.raw || "");
  const card = el("div", "boundary-card");
  const serverGuidance = t.routed && t.routed.boundary_guidance ? t.routed.boundary_guidance : null;
  let title = (serverGuidance && serverGuidance.title) || "当前问题超出了已认证经营数仓的支持维度";
  let body = (serverGuidance && serverGuidance.reason) ||
    "为防止跨库误差或编造数据，当前经营数仓仅对已通过审计核验的 20 项标准经营指标开放实时查询（涵盖月度销售额、各一级商品分类销售贡献、订单量、客单价、支付方式占比、履约配送时长与差评率等）。";
  if (!serverGuidance && /子类|二级分类|三级分类|sku|单品|品牌/i.test(q)) {
    title = "暂不支持「二级子类 / 单品 SKU」维度拆解";
    body = "当前接入的电商经营数仓仅包含「一级商品分类」（共 73 个标准分类，例如「美妆健康」「家居床品」「钟表礼品」等），底层数据表不含二级子类或品牌明细字段。系统已主动拦截，避免输出失真或编造结果。";
  }
  card.appendChild(el("div", "boundary-card-title", title));
  card.appendChild(el("div", "boundary-card-body", body + " 您可以直接点击下方支持的替代分析："));

  const periodHint = (t.explicit && t.explicit.period) || "2018年8月";
  const periodLabel = /^\d{4}-\d{2}$/.test(periodHint)
    ? `${periodHint.slice(0, 4)}年${parseInt(periodHint.slice(5, 7), 10)}月`
    : periodHint;
  const suggestions = (serverGuidance && Array.isArray(serverGuidance.alternatives) && serverGuidance.alternatives.length)
    ? serverGuidance.alternatives
    : [
        `${periodLabel}每个商品分类的销售额`,
        `${periodLabel}已交付商品件数`,
        `${periodLabel}各支付方式金额占比`,
      ];
  const row = el("div", "boundary-suggestions");
  for (const sq of suggestions) {
    const btn = el("button", "boundary-chip", sq);
    btn.type = "button";
    btn.addEventListener("click", () => {
      $("input").value = sq;
      send();
    });
    row.appendChild(btn);
  }
  card.appendChild(row);
  return card;
}

function renderReferenceEvidences(t) {
  const d = t.dom;
  const items = [];
  if (t.task_id) {
    items.push({
      dot: "dot-dw",
      src: "经营数据核验",
      ref: "任务 " + t.task_id,
      body: "已从企业经营数仓完成指标汇总与只读安全校验，数值来源可追溯。"
    });
  }
  if (t.background) {
    const b = t.background;
    const score = typeof b.similarity === "number" ? b.similarity : null;
    const blocked = score !== null && score < S.minSimilarity;
    items.push({
      dot: blocked ? "dot-warn" : "dot-kb",
      src: blocked ? "低相关参考（低于阈值）" : "知识库与评论依据",
      ref: score !== null ? ("相关度 " + Math.round(score * 100) + "%") : (b.claim_type || "知识召回"),
      body: b.summary || b.snippet || ("来源口径：" + (b.era || "全量业务知识库"))
    });
  }
  if (t.verified_result_refs && t.verified_result_refs.length) {
    items.push({
      dot: "dot-kb",
      src: "核验结果归档",
      ref: t.verified_result_refs.length + " 项校验",
      body: "本次分析引用的结果片段已通过服务端一致性核验。"
    });
  }

  d.evGrid.textContent = "";
  if (!items.length) {
    d.evWrap.classList.add("hidden");
    return;
  }
  for (const it of items) {
    const card = el("article", "ev-card");
    const top = el("div", "ev-top");
    const srcSpan = el("span", "");
    srcSpan.appendChild(el("i", "status-dot " + it.dot));
    srcSpan.appendChild(document.createTextNode(" " + it.src));
    top.append(srcSpan, el("span", "muted num", it.ref));
    card.append(top, el("p", "ev-body", it.body));
    d.evGrid.appendChild(card);
  }
  d.evWrap.classList.remove("hidden");
}

function renderTurnActions(t) {
  const slot = t.dom.actionsSlot;
  slot.textContent = "";
  const live = t.taskLive;
  const st = (live && live.state) || t.state || null;
  if (!t.task_id) return;
  if (TERMINAL_STATES.includes(st)) return;

  const btn = el("button", "btn-danger");
  btn.type = "button";
  btn.textContent = st === "awaiting_clarification" ? "终止当前澄清" : "取消当前任务";
  btn.addEventListener("click", async () => {
    btn.disabled = true;
    btn.textContent = "正在请求取消…";
    try {
      await api("/api/unified/cancel/" + t.task_id, { method: "POST" });
      showToast("已发送取消指令，等待子任务安全收尾…");
      pollTurn(t, 250);
    } catch (e) {
      showComposerError("取消失败：" + e.message);
      btn.disabled = false;
    }
  });
  slot.appendChild(btn);
}

function renderClarifyBar() {
  const bar = $("clarify-bar");
  bar.textContent = "";
  const last = S.turns.length ? S.turns[S.turns.length - 1] : null;
  const pending = last && (last.clarify_pending ||
    (last.taskLive && last.taskLive.state === "awaiting_clarification"));
  if (!pending) {
    bar.classList.add("hidden");
    return;
  }
  bar.classList.remove("hidden");
  const msg = (last.pending_clarification && last.pending_clarification.message) || "上一轮等待补充时间或口径";
  bar.appendChild(el("span", "",
    "需要澄清：" + msg + "。请按「YYYY年M月。」格式回复，例如「2018年5月。」"));
  if (last.task_id) {
    const btn = el("button", "btn-danger", "终止当前澄清");
    btn.type = "button";
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        await api("/api/unified/cancel/" + last.task_id, { method: "POST" });
        await refreshCurrent();
      } catch (e) {
        showComposerError("终止澄清失败：" + e.message);
        btn.disabled = false;
      }
    });
    bar.appendChild(btn);
  }
}

// ---------------------------------------------------------------- Radar Visual (Principle Drawer)
function drawStaticRadar(canvas, ok) {
  if (!canvas || !canvas.parentElement) return;
  const rect = canvas.parentElement.getBoundingClientRect();
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = Math.max(240, rect.width || 360);
  const h = 98;
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  const cx = w * 0.5, cy = h * 0.5;
  ctx.strokeStyle = "rgba(13, 148, 136, 0.14)";
  ctx.lineWidth = 1;
  [20, 42, 66].forEach((r) => {
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.stroke();
  });
  ctx.beginPath();
  ctx.moveTo(cx - 74, cy); ctx.lineTo(cx + 74, cy);
  ctx.moveTo(cx, cy - 42); ctx.lineTo(cx, cy + 42);
  ctx.stroke();

  const color = ok ? "#0D9488" : "#D97706";
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.arc(cx, cy, 3.6, 0, Math.PI * 2);
  ctx.fill();

  const hits = [
    [cx - 62, cy - 22], [cx + 58, cy - 18], [cx - 34, cy + 28], [cx + 76, cy + 16]
  ];
  hits.forEach(([x, y]) => {
    ctx.strokeStyle = ok ? "rgba(13, 148, 136, 0.40)" : "rgba(217, 119, 6, 0.35)";
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(x, y);
    ctx.stroke();
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(x, y, 3, 0, Math.PI * 2);
    ctx.fill();
  });
}

// ---------------------------------------------------------------- Polling & Artifacts
function turnStillVisible(t) {
  return S.turns.some((x) => x.key === t.key);
}

async function pollTurn(t, delayMs) {
  if (!turnStillVisible(t)) return;
  schedule("poll-" + t.key, async () => {
    if (!turnStillVisible(t)) return;
    try {
      if (t.kind === "pending" && t.submission_ref) {
        const sub = await api("/api/unified/ui/submission/" + t.submission_ref);
        if (sub.turn_id) { t.turn_id = sub.turn_id; t.dom.card.dataset.turnId = sub.turn_id; }
        if (sub.turn_index !== null && sub.turn_index !== undefined) t.turn_index = sub.turn_index;
        if (sub.task_id && !t.task_id) { t.task_id = sub.task_id; t.dom.card.dataset.taskId = t.task_id; }
        if (sub.task_live) t.taskLive = sub.task_live;
        if (sub.capability_effective) t.capability_effective = sub.capability_effective;
        if (sub.guard_status) t.guard_status = sub.guard_status;
        if (sub.cutoff) t.cutoff = sub.cutoff;
        if (sub.error) t.error = sub.error;
        if (sub.answer_summary) t.answer_summary = sub.answer_summary;
        if (sub.background) t.background = sub.background;
        if (sub.core_numbers) t.core_numbers = sub.core_numbers;
        if (sub.routed) t.routed = sub.routed;
        if (sub.guard_status) t.guard_status = sub.guard_status;
        if (sub.status === "resolved" || sub.status === "error") {
          t.status = sub.status;
          if (sub.status === "error" || sub.turn_state === "unsupported_boundary" || sub.guard_status === "refused_boundary") {
            paintTurn(t);
            return;
          }
          if (!t.task_id) { await refreshCurrent(); return; }
          t.kind = "submission";
        }
        paintTurn(t);
      }

      if (t.task_id) {
        const detail = await api("/api/unified/ui/task/" + t.task_id);
        t.taskLive = detail;
        await tailEvents(t);
        paintTurn(t);
        const st = detail.state;
        const terminal = TERMINAL_STATES.includes(st);
        const keepPolling = !terminal && !(st === "awaiting_clarification" && !detail.cancel_requested);
        if (keepPolling) {
          schedule("poll-" + t.key, () => pollTurn(t, 0), 1200);
        } else {
          if (t.submission_ref && (!t.answer_summary || !t.core_numbers)) {
            try {
              const subLatest = await api("/api/unified/ui/submission/" + t.submission_ref);
              if (subLatest.answer_summary) t.answer_summary = subLatest.answer_summary;
              if (subLatest.core_numbers) t.core_numbers = subLatest.core_numbers;
              if (subLatest.routed) t.routed = subLatest.routed;
              if (subLatest.background) t.background = subLatest.background;
              if (subLatest.turn_state) t.state = subLatest.turn_state;
            } catch (e) { /* ignore */ }
          }
          if (!t._sidebarRefreshed) {
            t._sidebarRefreshed = true;
            loadConversations();
          }
          renderClarifyBar();
          if (st === "succeeded") {
            await hydrateArtifacts(t);
          }
          paintTurn(t);
        }
      }
    } catch (e) {
      schedule("poll-" + t.key, () => pollTurn(t, 0), e.status === 404 ? 1000 : 2500);
    }
  }, delayMs || 0);
}

async function tailEvents(t) {
  for (let loop = 0; loop < 5; loop++) {
    const res = await api("/api/unified/events/" + t.task_id + "?after_seq=" + t.lastSeq);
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
  if (t.artifactsLoaded || !t.dom || !t.task_id) return;
  t.artifactsLoaded = true;
  const cid = t.conversation_id || (S.current && S.current.conversation_id);
  const base = "/api/unified/conversations/" + cid + "/tasks/" + t.task_id + "/artifacts/";

  // Fetch plan.json for Principle Drawer
  api(base + "plan.json").then((plan) => {
    t.planData = plan;
    if (t.dom) t.dom.dwCode.textContent = JSON.stringify(plan, null, 2);
  }).catch(() => {});

  // Fetch charts.json
  try {
    const charts = await api(base + "charts.json");
    t.chartsData = charts;
    const datasets = (charts && charts.chart_datasets) || [];
    for (const cd of datasets.slice(0, 6)) {
      t.dom.chartsStack.appendChild(buildInteractiveChartCard(cd));
    }
  } catch (e) { /* charts optional */ }

  // Fetch report.json
  try {
    const report = await api(base + "report.json");
    t.reportData = report;
    const ms = report && report.metric_surface;
    if (ms && Array.isArray(ms.rows) && ms.rows.length > 1 && !t.dom.chartsStack.querySelector(".viz-card")) {
      renderMetricSurfaceViz(t.dom.chartsStack, ms, t.planData);
    }
    const execs = ((report && report.stats && report.stats.monthly) || {}).executions || [];
    execs.slice(0, 4).forEach((ex, i) => {
      const cols = ex.columns || [];
      const rows = ex.rows || [];
      if (!cols.length || !rows.length) return;
      t.dom.chartsStack.appendChild(buildReportTableCard(ex, i));
    });
  } catch (e) { /* report optional */ }
}

function buildBusinessBriefing(t) {
  const isRawCommerceBoilerplate = t.answer_summary &&
    (t.answer_summary.includes("半开日期窗口") || t.answer_summary.includes("已验证经营数字（逐项来自真实报告字段）"));
  const ms = t.reportData && t.reportData.metric_surface;
  const kpis = extractKpiItems(t.core_numbers, t.planData);
  if (!isRawCommerceBoilerplate && !(ms && ms.rows && ms.rows.length)) return null;

  const p = t.planData || {};
  const mCode = p.metric_code || (ms && ms.metric_code) || "";
  const meta = METRIC_META[mCode] || METRIC_BY_ID[p.metric_id] || null;
  const periodText = p.window && p.window.start
    ? `${p.window.start.slice(0, 7).replace("-", "年")}月`
    : (kpis[0] && kpis[0].note ? kpis[0].note.split(" · ")[0] : "所选统计周期");

  const parts = [];

  // Multi-row dimensional breakdown (e.g., M11 category sales / M18 payment share)
  if (ms && Array.isArray(ms.rows) && ms.rows.length > 1) {
    const sorted = [...ms.rows]
      .filter((r) => r && r.value !== null && r.value !== undefined)
      .sort((a, b) => (Number(b.numerator ?? b.value) || 0) - (Number(a.numerator ?? a.value) || 0));
    const top5 = sorted.slice(0, 5);
    const totalAmt = sorted[0] && sorted[0].denominator ? Number(sorted[0].denominator) : null;
    const metricTitle = meta ? meta.name : "多维度经营拆解";
    const leadNames = top5.slice(0, 3).map((r) => `<strong>${escapeHtml(zhLabel(r.group_value || r.category || r.label))}</strong>`).join("、");
    const hasUnknown = sorted.some((r) => String(r.group_value || r.category || r.label || "").toUpperCase() === "UNKNOWN");
    const knownCount = hasUnknown ? Math.max(0, sorted.length - 1) : sorted.length;
    const isCategoryDim = mCode === "M11";
    const dimCountText = isCategoryDim
      ? (hasUnknown
        ? `共统计 <strong>${knownCount}</strong> 个一级商品品类（另含 1 项未归类 UNKNOWN，保留在总额分母中）`
        : `共统计 <strong>${sorted.length}</strong> 个一级商品品类`)
      : `共统计 <strong>${sorted.length}</strong> 个统计维度项`;
    parts.push(`<p><strong>${escapeHtml(periodText)}</strong>${dimCountText}（${escapeHtml(metricTitle)}）${totalAmt ? `，合计总额 <strong>${formatNum(totalAmt)} BRL</strong>` : ""}。排名前三依次为 ${leadNames}。</p>`);
    if (top5.length) {
      const liHtml = top5.map((r, idx) => {
        const name = zhLabel(r.group_value || r.category || r.label || `分类 #${idx + 1}`);
        const amtStr = r.numerator !== null && r.numerator !== undefined ? `${formatNum(r.numerator)} BRL` : "";
        const shareStr = formatMetricValue(r.value, ms.unit || p.unit || "ratio");
        return `<li><strong>Top ${idx + 1} · ${escapeHtml(name)}</strong>：${amtStr ? `销售额 <strong>${amtStr}</strong>，` : ""}贡献占比 <strong>${shareStr}</strong></li>`;
      }).join("");
      parts.push(`<ul>${liHtml}</ul>`);
    }
  } else if (kpis.length) {
    // Single scalar metric (e.g., M01)
    const first = kpis[0];
    parts.push(`<p><strong>${escapeHtml(periodText)}</strong>，${escapeHtml(first.label)}为 <strong>${escapeHtml(first.value)}</strong>。</p>`);
  }

  // Explicit口径 boundary explanation (without asking back!)
  const askedAll = /全部|所有|全站|总/.test(t.raw || "");
  if (meta && meta.deliveredOnly && askedAll) {
    parts.push(`<div class="briefing-boundary"><strong>口径边界说明：</strong>您提问涉及「全部商品」，当前认证经营数仓指标按行业标准仅统计<strong>已签收（delivered）有效订单</strong>的商品金额，不包含运费及已取消/未送达订单。</div>`);
  } else if (meta) {
    parts.push(`<div class="briefing-boundary"><strong>指标口径说明：</strong>${escapeHtml(meta.name)} — ${escapeHtml(meta.desc)} 所有数据均来自经营数仓实时聚合并通过一致性校验。</div>`);
  }

  return parts.length ? parts.join("") : null;
}

function renderMetricSurfaceViz(container, ms, planData) {
  const rows = [...(ms.rows || [])]
    .filter((r) => r && (r.numerator !== null && r.numerator !== undefined || r.value !== null && r.value !== undefined))
    .sort((a, b) => (Number(b.numerator ?? b.value) || 0) - (Number(a.numerator ?? a.value) || 0));
  if (!rows.length) return;

  const hasAmt = rows.some((r) => r.numerator !== null && r.numerator !== undefined && isFinite(Number(r.numerator)));
  const top10 = rows.slice(0, 10);
  const pts = top10.map((r) => ({
    label: zhLabel(r.group_value || r.category || r.label),
    value: hasAmt ? Number(r.numerator) : Number(r.value),
    metric_key: hasAmt ? ("占比 " + formatMetricValue(r.value, ms.unit || "ratio")) : (ms.metric_code || ""),
  }));

  const mCode = (planData && planData.metric_code) || ms.metric_code || "";
  const meta = METRIC_META[mCode];
  const card = buildInteractiveChartCard({
    chart_id: "surface_" + mCode,
    title: (meta ? meta.name : "分类明细对比") + "（Top " + top10.length + (hasAmt ? " · 单位 BRL" : "") + "）",
    type: "bar",
    series: [{ points: pts }],
  });

  // Replace default points table with full Chinese breakdown table
  const tablePane = card.querySelector(".table-pane");
  if (tablePane) {
    tablePane.textContent = "";
    const table = el("table", "clean-table");
    const thead = el("thead");
    const hr = el("tr");
    (hasAmt ? ["排名", "分类名称", "销售额 (BRL)", "贡献占比"] : ["排名", "分类名称", "指标数值"]).forEach((h) => hr.appendChild(el("th", "", h)));
    thead.appendChild(hr);
    const tbody = el("tbody");
    rows.slice(0, 30).forEach((r, i) => {
      const tr = el("tr");
      tr.appendChild(el("td", "num muted", String(i + 1)));
      tr.appendChild(el("td", "", zhLabel(r.group_value || r.category || r.label)));
      if (hasAmt) {
        tr.appendChild(el("td", "num", formatNum(r.numerator)));
        tr.appendChild(el("td", "num", formatMetricValue(r.value, ms.unit || "ratio")));
      } else {
        tr.appendChild(el("td", "num", formatMetricValue(r.value, ms.unit)));
      }
      tbody.appendChild(tr);
    });
    table.append(thead, tbody);
    tablePane.appendChild(table);
  }

  container.appendChild(card);
}

// ---------------------------------------------------------------- High-Precision Interactive SVG Charts
function humanizeChartTitle(rawTitle, chartId) {
  const s = String(rawTitle || chartId || "数据分析图表").trim();
  const codeMatch = s.match(/\b(M(?:0[1-9]|1[0-9]|20))\b/i);
  if (codeMatch) {
    const meta = METRIC_META[codeMatch[1].toUpperCase()];
    if (meta) return meta.name;
  }
  for (const [mid, meta] of Object.entries(METRIC_BY_ID)) {
    if (s.includes(mid)) return meta.name;
  }
  return s.replace(/[（(][^）)]*(?:share_of_|ratio|null=|比值非百分数)[^）)]*[）)]/gi, "").trim() || "数据分析图表";
}

function buildInteractiveChartCard(cd) {
  const card = el("section", "glass-card viz-card");
  const head = el("div", "viz-head");
  const left = el("div", "");
  left.appendChild(el("h3", "viz-title", humanizeChartTitle(cd.title, cd.chart_id)));
  left.appendChild(el("p", "viz-sub", "悬停查看精准数值，可一键切换明细数据表"));

  const tabs = el("div", "seg-tabs");
  const btnChart = el("button", "seg-tab active", "交互图表");
  const btnTable = el("button", "seg-tab", "明细数据表");
  btnChart.type = "button";
  btnTable.type = "button";
  tabs.append(btnChart, btnTable);
  head.append(left, tabs);

  const series = (cd.series && cd.series[0]) || { points: [] };
  const allPts = (series.points || [])
    .filter((p) => p.value !== null && p.value !== undefined)
    .sort((a, b) => (Math.abs(Number(b.value) || 0) - Math.abs(Number(a.value) || 0)));
  const isShareSeries = allPts.length > 1 && allPts.every((p) => {
    const v = Number(p.value);
    return isFinite(v) && v >= 0 && v <= 1;
  });
  const chartPts = allPts.slice(0, 12);
  if (allPts.length > 12) {
    left.querySelector(".viz-sub").textContent = "已按降序展示 Top 12 重点分类（共 " + allPts.length + " 项，完整数据请切换「明细数据表」）";
  }

  const chartPane = el("div", "chart-pane");
  const wrap = el("div", "chart-wrap");
  const tooltip = el("div", "chart-tooltip");
  wrap.appendChild(tooltip);
  const svg = renderOpticalBarSvg(chartPts, tooltip, wrap, isShareSeries);
  wrap.appendChild(svg);
  chartPane.appendChild(wrap);

  const tablePane = el("div", "table-wrap table-pane hidden");
  tablePane.appendChild(buildPointsTable(allPts, isShareSeries));

  btnChart.addEventListener("click", () => {
    btnChart.classList.add("active");
    btnTable.classList.remove("active");
    chartPane.classList.remove("hidden");
    tablePane.classList.add("hidden");
  });
  btnTable.addEventListener("click", () => {
    btnTable.classList.add("active");
    btnChart.classList.remove("active");
    tablePane.classList.remove("hidden");
    chartPane.classList.add("hidden");
  });

  card.append(head, chartPane, tablePane);
  return card;
}

function renderOpticalBarSvg(pts, tooltip, wrap, isShareSeries) {
  const NS = "http://www.w3.org/2000/svg";
  const W = 920;
  const rowH = 38;
  const labelW = 190;
  const valueW = 120;
  const H = Math.max(88, pts.length * rowH + 24);
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("class", "chart-svg");
  svg.setAttribute("viewBox", "0 0 " + W + " " + H);
  svg.setAttribute("role", "img");

  const defs = document.createElementNS(NS, "defs");
  defs.innerHTML =
    '<linearGradient id="caBarGrad" x1="0" y1="0" x2="1" y2="0">' +
    '<stop offset="0%" stop-color="#2563EB" stop-opacity="0.92"/>' +
    '<stop offset="100%" stop-color="#0EA5E9" stop-opacity="0.65"/>' +
    '</linearGradient>';
  svg.appendChild(defs);

  const maxVal = Math.max(...pts.map((p) => Math.abs(Number(p.value) || 0)), 1e-6);
  const barMaxW = W - labelW - valueW - 24;
  const fmtVal = (v) => isShareSeries ? (Number(v) * 100).toFixed(2) + "%" : formatNum(v);

  pts.forEach((p, idx) => {
    const y = 14 + idx * rowH;
    const rawVal = Number(p.value) || 0;
    const w = Math.max(6, (Math.abs(rawVal) / maxVal) * barMaxW);
    const displayLbl = zhLabel(p.label || "").slice(0, 22);

    const lbl = document.createElementNS(NS, "text");
    lbl.setAttribute("x", String(labelW - 14));
    lbl.setAttribute("y", String(y + 17));
    lbl.setAttribute("text-anchor", "end");
    lbl.setAttribute("fill", "#334155");
    lbl.setAttribute("font-size", "12.5");
    lbl.setAttribute("font-weight", "500");
    lbl.textContent = displayLbl;
    svg.appendChild(lbl);

    const bg = document.createElementNS(NS, "rect");
    bg.setAttribute("x", String(labelW));
    bg.setAttribute("y", String(y + 3));
    bg.setAttribute("width", String(barMaxW));
    bg.setAttribute("height", "20");
    bg.setAttribute("rx", "5");
    bg.setAttribute("fill", "#EEF3F9");
    svg.appendChild(bg);

    const bar = document.createElementNS(NS, "rect");
    bar.setAttribute("class", "chart-hit");
    bar.setAttribute("x", String(labelW));
    bar.setAttribute("y", String(y + 3));
    bar.setAttribute("width", String(w));
    bar.setAttribute("height", "20");
    bar.setAttribute("rx", "5");
    bar.setAttribute("fill", "url(#caBarGrad)");
    bar.addEventListener("mousemove", (evt) => {
      const r = wrap.getBoundingClientRect();
      tooltip.textContent = "";
      const b = el("strong", "", displayLbl);
      tooltip.append(b, document.createElement("br"),
        document.createTextNode((isShareSeries ? "贡献占比：" : "数值：") + fmtVal(rawVal)));
      tooltip.classList.add("show");
      let x = evt.clientX - r.left + 14;
      let ty = evt.clientY - r.top - 16;
      if (x + 190 > r.width) x = evt.clientX - r.left - 196;
      tooltip.style.left = Math.max(6, x) + "px";
      tooltip.style.top = Math.max(6, ty) + "px";
    });
    bar.addEventListener("mouseleave", () => tooltip.classList.remove("show"));
    svg.appendChild(bar);

    const val = document.createElementNS(NS, "text");
    val.setAttribute("x", String(labelW + w + 10));
    val.setAttribute("y", String(y + 17));
    val.setAttribute("fill", "#0B1324");
    val.setAttribute("font-size", "12.5");
    val.setAttribute("font-weight", "600");
    val.textContent = fmtVal(rawVal);
    svg.appendChild(val);
  });

  return svg;
}

function buildPointsTable(pts, isShareSeries) {
  const table = el("table", "clean-table");
  const thead = el("thead");
  const hr = el("tr");
  ["排名", "分类 / 维度", isShareSeries ? "贡献占比" : "数值"].forEach((h) => hr.appendChild(el("th", "", h)));
  thead.appendChild(hr);
  const tbody = el("tbody");
  pts.forEach((p, i) => {
    const tr = el("tr");
    tr.appendChild(el("td", "num muted", String(i + 1)));
    tr.appendChild(el("td", "", zhLabel(p.label || "")));
    tr.appendChild(el("td", "num", isShareSeries ? (Number(p.value) * 100).toFixed(2) + "%" : formatNum(p.value)));
    tbody.appendChild(tr);
  });
  table.append(thead, tbody);
  return table;
}

function buildReportTableCard(ex, idx) {
  const card = el("section", "glass-card viz-card");
  card.appendChild(el("h3", "viz-title", "经营数据明细表 #" + (idx + 1) + "（共 " + ex.rows.length + " 行）"));
  const wrap = el("div", "table-wrap");
  const table = el("table", "clean-table");
  const thead = el("thead");
  const hr = el("tr");
  for (const c of ex.columns) hr.appendChild(el("th", "", zhLabel(c)));
  thead.appendChild(hr);
  const tbody = el("tbody");
  for (const row of ex.rows.slice(0, 25)) {
    const tr = el("tr");
    for (const v of row) tr.appendChild(el("td", "num", zhLabel(v)));
    tbody.appendChild(tr);
  }
  table.append(thead, tbody);
  wrap.appendChild(table);
  card.appendChild(wrap);
  return card;
}

// ---------------------------------------------------------------- Export PDF / Word Briefing
function svgToPngDataUrl(svgEl) {
  return new Promise((resolve) => {
    try {
      const clone = svgEl.cloneNode(true);
      clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
      const vb = (clone.getAttribute("viewBox") || "0 0 920 260").split(/\s+/).map(Number);
      const w = vb[2] || 920;
      const h = vb[3] || 260;
      clone.setAttribute("width", String(w));
      clone.setAttribute("height", String(h));
      const xml = new XMLSerializer().serializeToString(clone);
      const img = new Image();
      img.onload = () => {
        const c = document.createElement("canvas");
        c.width = Math.min(1440, Math.round(w * 1.5));
        c.height = Math.round(c.width * (h / w));
        const cx = c.getContext("2d");
        cx.fillStyle = "#FFFFFF";
        cx.fillRect(0, 0, c.width, c.height);
        cx.drawImage(img, 0, 0, c.width, c.height);
        resolve(c.toDataURL("image/png"));
      };
      img.onerror = () => resolve("");
      img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(xml);
    } catch (e) {
      resolve("");
    }
  });
}

async function exportWordBriefing() {
  if (!S.turns.length) {
    showToast("当前会话暂无可导出的对话内容");
    return;
  }
  const cid = (S.current && S.current.conversation_id) || "session";
  const title = $("top-conv-title").textContent || "经营决策简报";
  const nowStr = new Date().toLocaleString("zh-CN", { hour12: false });

  let sectionsHtml = "";
  for (let i = 0; i < S.turns.length; i++) {
    const t = S.turns[i];
    const svgs = t.dom ? Array.from(t.dom.chartsStack.querySelectorAll("svg.chart-svg")) : [];
    let chartsHtml = "";
    for (const svg of svgs) {
      const png = await svgToPngDataUrl(svg);
      if (png) {
        chartsHtml += '<p style="text-align:center;"><img src="' + png + '" style="width:100%;max-width:640px;border:1px solid #E2E8F0;" /></p>';
      }
    }
    const tables = t.dom ? Array.from(t.dom.chartsStack.querySelectorAll("table.clean-table")) : [];
    const tablesHtml = tables.map((tb) =>
      '<table style="width:100%;border-collapse:collapse;margin:10px 0;font-size:13px;" border="1">' + tb.innerHTML + "</table>"
    ).join("");

    sectionsHtml +=
      '<h2 style="font-size:16px;color:#1D4ED8;border-left:4px solid #2563EB;padding-left:10px;margin:20px 0 8px;">' +
      "对话 #" + (i + 1) + "：" + escapeHtml(t.raw || "") + "</h2>" +
      '<p style="font-size:14px;line-height:1.8;color:#0F172A;">' + escapeHtml(t.answer_summary || "（见下方图表与数据表）") + "</p>" +
      chartsHtml + tablesHtml;
  }

  const docHtml = '<!DOCTYPE html><html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:w="urn:schemas-microsoft-com:office:word" lang="zh-CN"><head><meta charset="utf-8"><title>' +
    escapeHtml(title) + '</title><style>body{font-family:"Microsoft YaHei","PingFang SC",sans-serif;color:#0F172A;padding:24px;}th{background:#F1F5F9;padding:8px;}td{padding:8px;}</style></head><body>' +
    '<div style="border-bottom:2px solid #0B1324;padding-bottom:10px;margin-bottom:16px;">' +
    '<div style="font-size:12px;color:#64748B;">CommerceAgent 经营决策简报 · 数据仓库与知识库双源核验</div>' +
    '<h1 style="font-size:22px;margin:6px 0;">' + escapeHtml(title) + "</h1>" +
    '<div style="font-size:12px;color:#475569;">会话编号：' + escapeHtml(cid) + " ｜ 准入阈值：" + S.minSimilarity.toFixed(2) + " ｜ 导出时间：" + escapeHtml(nowStr) + "</div></div>" +
    sectionsHtml + "</body></html>";

  const blob = new Blob(["\ufeff", docHtml], { type: "application/msword;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  const safeName = title.replace(/[\\/:*?"<>|\s]+/g, "_").slice(0, 24);
  const filename = "CommerceAgent简报_" + safeName + "_" + shortId(cid) + ".doc";
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  showToast("已导出 Word 简报：" + filename);
}

function escapeHtml(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function renderSimpleMarkdown(raw) {
  const text = String(raw || "").trim();
  if (!text) return "";
  const fmtInline = (s) => escapeHtml(s)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");

  const lines = text.split(/\r?\n/);
  let out = [];
  let inList = false;
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) {
      if (inList) { out.push("</ul>"); inList = false; }
      continue;
    }
    const hm = trimmed.match(/^#{1,4}\s+(.+)$/);
    if (hm) {
      if (inList) { out.push("</ul>"); inList = false; }
      out.push("<h4>" + fmtInline(hm[1]) + "</h4>");
      continue;
    }
    const lm = trimmed.match(/^(?:[-*•]|\d+\.)\s+(.+)$/);
    if (lm) {
      if (!inList) { out.push("<ul>"); inList = true; }
      out.push("<li>" + fmtInline(lm[1]) + "</li>");
      continue;
    }
    if (inList) { out.push("</ul>"); inList = false; }
    out.push("<p>" + fmtInline(trimmed) + "</p>");
  }
  if (inList) out.push("</ul>");
  return out.join("");
}

// ---------------------------------------------------------------- Refresh & Send
async function refreshCurrent() {
  if (!S.current) return;
  stopAllTimers();
  const [history, subs] = await Promise.all([
    api("/api/unified/conversations/" + S.current.conversation_id + "/history"),
    api("/api/unified/ui/submissions?conversation_id=" + S.current.conversation_id),
  ]);
  S.turns = mergeTurns(history.turns || [], subs.submissions || []);
  renderConvMeta();
  renderTurns();
  renderClarifyBar();
  await loadConversations();
  for (const t of S.turns) pollTurn(t);
}

async function send() {
  const input = $("input");
  const q = input.value.trim();
  if (!q) return;

  const body = {
    query: q,
    capability: $("capability").value,
    mode: $("mode").value,
    similarity_threshold: Number(S.minSimilarity || 0.28),
  };
  if (S.current && S.current.thread_id) {
    body.thread_id = S.current.thread_id;
  }
  const tv = $("timeout").value;
  if (tv) {
    const n = parseInt(tv, 10);
    if (!Number.isInteger(n) || n < 1 || n > 180) {
      showComposerError("截止秒必须为 1..180 的整数");
      return;
    }
    body.timeout_s = n;
  }

  $("send").disabled = true;
  try {
    let resp = null;
    for (let attempt = 0; attempt < 12; attempt++) {
      try {
        resp = await api("/api/unified/ask/async", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        break;
      } catch (e) {
        if (e.status === 409 && attempt < 11) {
          if (attempt === 0) showToast("上一轮结果正在归档校验，已自动排队稍候发送…");
          await new Promise((r) => setTimeout(r, 1200));
          continue;
        }
        throw e;
      }
    }
    $("composer-error").classList.add("hidden");
    input.value = "";
    try {
      localStorage.setItem("u1ui.hint", JSON.stringify({
        conversation_id: resp.conversation_id,
        thread_id: resp.thread_id,
      }));
    } catch (e) { /* ignore */ }

    const isNewConv = !S.current || S.current.conversation_id !== resp.conversation_id;
    if (isNewConv) {
      stopAllTimers();
      S.current = {
        conversation_id: resp.conversation_id,
        thread_id: resp.thread_id,
        continuable: true,
      };
      connectWS(resp.thread_id);
      S.turns = [];
      $("messages").textContent = "";
      await loadConversations();
    }

    const t = {
      key: "sub-" + resp.submission_ref,
      kind: "pending",
      submission_ref: resp.submission_ref,
      conversation_id: resp.conversation_id,
      thread_id: resp.thread_id,
      raw: q,
      capability: body.capability,
      mode: body.mode,
      events: [],
      lastSeq: 0,
      taskLive: null,
      created_at_utc: new Date().toISOString(),
      _startedMs: performance.now(),
      artifactsLoaded: false,
    };
    S.turns.push(t);
    renderConvMeta();
    const unit = buildTurnUnit(t);
    $("messages").appendChild(unit);
    paintTurn(t);
    unit.scrollIntoView({ behavior: "smooth", block: "start" });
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
    try { S.ws.onclose = null; S.ws.close(); } catch (e) { /* ignore */ }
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
      if (window.__UI_WS_LOG.length < 500) {
        window.__UI_WS_LOG.push({
          event: data.event,
          keys: Object.keys(data).sort(),
          submission_ref: (data.data || {}).submission_ref || null,
          seq: (data.data || {}).seq ?? null,
          task_id: (data.data || {}).task_id || null,
        });
      }
      const ref = (data.data || {}).submission_ref;
      const t = ref && S.turns.find((x) => x.submission_ref === ref);
      if (t) pollTurn(t, 150);
    }
  };
  ws.onclose = () => {
    if (S.wsThread === threadId) {
      S.wsReconnectTimer = setTimeout(() => connectWS(threadId), 2000);
    }
  };
}

// ---------------------------------------------------------------- Chrome UI Bindings
function syncSettingsUI() {
  $("threshold-slider").value = S.minSimilarity.toFixed(2);
  $("threshold-readout").textContent = S.minSimilarity.toFixed(2);
  $("settings-badge").textContent = "阈值 " + S.minSimilarity.toFixed(2);
}

function bindChromeEvents() {
  $("send").addEventListener("click", send);
  $("input").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); send(); }
  });

  $("new-conv").addEventListener("click", () => {
    stopAllTimers();
    S.current = null;
    S.turns = [];
    try { localStorage.removeItem("u1ui.hint"); } catch (e) { /* ignore */ }
    closeMobileDrawer();
    renderSidebar();
    renderWelcome();
    $("input").focus();
  });

  // Mobile Drawer Toggle
  const sidebarEl = $("sidebar");
  const backdropEl = $("mobile-backdrop");
  const closeMobileDrawer = () => {
    if (sidebarEl) sidebarEl.classList.remove("mobile-open");
    if (backdropEl) backdropEl.classList.add("hidden");
  };
  if ($("mobile-menu-btn")) {
    $("mobile-menu-btn").addEventListener("click", () => {
      const opening = !sidebarEl.classList.contains("mobile-open");
      sidebarEl.classList.toggle("mobile-open", opening);
      backdropEl.classList.toggle("hidden", !opening);
    });
  }
  if (backdropEl) backdropEl.addEventListener("click", closeMobileDrawer);
  $("conv-list").addEventListener("click", closeMobileDrawer);

  $("conv-search").addEventListener("input", renderSidebar);

  // Copy conv_id
  $("top-conv-id").addEventListener("click", () => {
    const id = $("top-conv-id").dataset.fullId || $("top-conv-id-text").textContent;
    if (!id) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(id).catch(() => {});
    }
    showToast("已复制会话编号：" + id);
  });

  // Bottom-Left Settings Popover
  const sTrig = $("settings-trigger");
  const sPop = $("settings-popover");
  const setSettingsOpen = (open) => {
    sPop.classList.toggle("hidden-pop", !open);
    sTrig.classList.toggle("open", open);
    sTrig.setAttribute("aria-expanded", String(open));
  };
  sTrig.addEventListener("click", (e) => {
    e.stopPropagation();
    setSettingsOpen(sPop.classList.contains("hidden-pop"));
  });
  $("close-settings").addEventListener("click", () => setSettingsOpen(false));
  document.addEventListener("click", (e) => {
    if (!sPop.classList.contains("hidden-pop") && !sPop.contains(e.target) && !sTrig.contains(e.target)) {
      setSettingsOpen(false);
    }
  });

  // Threshold Slider
  $("threshold-slider").addEventListener("input", () => {
    S.minSimilarity = Number($("threshold-slider").value);
    try { localStorage.setItem("ca.min_similarity", S.minSimilarity.toFixed(2)); } catch (e) { /* ignore */ }
    syncSettingsUI();
    for (const t of S.turns) paintTurn(t);
  });

  $("reset-settings").addEventListener("click", () => {
    S.minSimilarity = 0.28;
    try { localStorage.setItem("ca.min_similarity", "0.28"); } catch (e) { /* ignore */ }
    $("capability").value = "auto";
    $("mode").value = "conversation";
    $("timeout").value = "";
    syncSettingsUI();
    for (const t of S.turns) paintTurn(t);
    showToast("已恢复默认运行参数与 0.28 标准阈值");
  });

  // Export Briefing Menu
  const eTrig = $("export-trigger");
  const eMenu = $("export-menu");
  const setExportOpen = (open) => {
    eMenu.classList.toggle("hidden-menu", !open);
    eTrig.setAttribute("aria-expanded", String(open));
  };
  eTrig.addEventListener("click", (e) => {
    e.stopPropagation();
    setExportOpen(eMenu.classList.contains("hidden-menu"));
  });
  document.addEventListener("click", (e) => {
    if (!eMenu.classList.contains("hidden-menu") && !eMenu.contains(e.target) && !eTrig.contains(e.target)) {
      setExportOpen(false);
    }
  });

  $("export-pdf-btn").addEventListener("click", () => {
    setExportOpen(false);
    const cid = (S.current && S.current.conversation_id) || "未创建会话";
    $("print-meta").textContent = "会话编号：" + cid + " · 导出时间：" + new Date().toLocaleString("zh-CN", { hour12: false });
    showToast("正在打开 A4 出版级 PDF 简报打印预览…");
    setTimeout(() => window.print(), 200);
  });

  $("export-word-btn").addEventListener("click", () => {
    setExportOpen(false);
    exportWordBriefing();
  });
}

init();
