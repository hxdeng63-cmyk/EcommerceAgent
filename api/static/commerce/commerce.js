/* commerce 06 前端（M5-06；仅安全 DOM；零 innerHTML；断线只补历史不重发 POST）。
   接口权威 = config/contracts/commerce_m5/api_envelope.contract.json。 */
(function () {
  "use strict";
  var BASE = "/api/commerce";
  var LS_KEY = "commerce_m5_ui_state_v1";
  var TERMINAL = { succeeded: 1, failed: 1, cancelled: 1, interrupted: 1 };
  var state = { taskId: null, lastSeq: 0, crid: null, ws: null, wsTries: 0,
                 pollTimer: null, clarifyTimer: null, closedClean: false, gen: 0 };

  function bumpGen() { state.gen = (state.gen || 0) + 1; return state.gen; }
  function stale(gen) { return gen !== state.gen; }
  function stopTransports() {
    // 关闭旧任务的所有传输（WS/轮询/澄清轮询）；回调以 gen 失配自弃
    if (state.ws) { var w = state.ws; state.ws = null;
      w.onclose = null; w.onmessage = null; w.onerror = null;
      try { w.close(); } catch (e) { /* 已关 */ } }
    if (state.pollTimer) { clearInterval(state.pollTimer); state.pollTimer = null; }
    if (state.clarifyTimer) { clearInterval(state.clarifyTimer); state.clarifyTimer = null; }
    setConn("未连接", false);
  }

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) { e.className = cls; }
    if (text !== undefined && text !== null) { e.textContent = text; }
    return e;
  }
  function fmtNum(v, suffix) {
    if (v === null || v === undefined) { return "NULL（无数据）"; }
    var n = Number(v);
    if (!isFinite(n)) { return String(v); }
    var s = (Math.abs(n) >= 100 ? n.toFixed(2) : n.toFixed(4)).replace(/\.?0+$/, "");
    return s + (suffix || "");
  }
  function setMsg(text) { $("ask-msg").textContent = text || ""; }
  function banner(text, isFail) {
    var b = $("report-status");
    b.textContent = text || "";
    b.classList.toggle("fail", !!isFail);
    b.hidden = !text;
  }
  function saveState() {
    localStorage.setItem(LS_KEY, JSON.stringify(
      { taskId: state.taskId, lastSeq: state.lastSeq, crid: state.crid }));
  }
  function loadState() {
    try { return JSON.parse(localStorage.getItem(LS_KEY) || "null"); } catch (e) { return null; }
  }
  function api(method, path, body) {
    var opt = { method: method, headers: { "Accept": "application/json" } };
    if (body !== undefined) { opt.headers["Content-Type"] = "application/json";
      opt.body = JSON.stringify(body); }
    return fetch(BASE + path, opt).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (j) {
        return { http: res.status, json: j };
      });
    });
  }

  /* ---------- 时间线 ---------- */
  function renderEvent(ev) {
    var tl = $("timeline");
    var empty = tl.querySelector("li.empty");
    if (empty) { empty.remove(); }
    var li = el("li");
    var b = el("b", null, "seq " + ev.seq + " · " + (ev.type || ev.kind || "?")
                + (ev.node ? " @" + ev.node : ""));
    li.appendChild(b);
    var p = ev.payload || {};
    var bits = [];
    if (ev.state) { bits.push("state=" + ev.state); }
    if (p.chain) { bits.push("chain=" + p.chain); }
    if (p.plan_id) { bits.push("plan_id=" + p.plan_id); }
    if (ev.ts_utc) { bits.push(ev.ts_utc.slice(11, 19)); }
    if (bits.length) { li.appendChild(el("span", "hint", " " + bits.join(" · "))); }
    tl.appendChild(li);
  }

  function applyEvents(events) {
    (events || []).forEach(function (ev) {
      if (ev.seq > state.lastSeq) { state.lastSeq = ev.seq; renderEvent(ev); }
    });
    saveState();
  }

  /* ---------- 状态展示 ---------- */
  function showTask(task, reuseNote) {
    $("task-line").textContent = "当前任务：" + task.task_id
      + " · 状态：" + task.state + (task.chain ? " · 链：" + task.chain : "")
      + " · 提交：" + (task.created_at_utc || "");
    if (reuseNote) {
      var rb = $("reuse-banner");
      rb.textContent = "已恢复已有任务（未重复执行）。" + reuseNote;
      rb.hidden = false;
    }
    var cancelable = (task.state === "queued" || task.state === "running"
                       || task.state === "awaiting_clarification");
    $("btn-cancel").disabled = !cancelable;
    if (task.state === "succeeded") { finalSync(task); }
    else if (task.state === "awaiting_clarification") { onClarify(task); }
    else if (task.state === "failed") { onFailed(task); }
    else if (task.state === "cancelled" || task.state === "interrupted") {
      banner("任务已" + (task.state === "cancelled" ? "取消" : "标记为中断") +
             "。提交相同的问题可恢复查看原任务；补充或调整问题后提交为新请求。", true);
    }
  }

  function onClarify(task) {
    // 任务级单例有界轮询：同任务已渲染过澄清即不再重启；已有 timer 则复用（tries 累计有界）
    if (state.clarifyShownFor === task.task_id) { return; }
    if (state.clarifyTimer && state.clarifyTaskId === task.task_id) { return; }
    if (state.clarifyTimer) { clearInterval(state.clarifyTimer); state.clarifyTimer = null; }
    state.clarifyTaskId = task.task_id;
    banner("任务需要澄清（awaiting_clarification）。正在读取澄清内容……");
    var myGen = state.gen;
    var tries = 0, max = 20;  // 有界轮询：产物可能晚于状态迁移（404=尚未就绪，继续等待）
    var timer = setInterval(function () {
      if (stale(myGen)) { clearInterval(timer); return; }
      tries += 1;
      if (tries > max) {
        clearInterval(timer); state.clarifyTimer = null;
        banner("澄清内容尚未生成（已等待 " + tries + " 次）。请稍后刷新页面读取；任务仍处于等待澄清状态。", true);
        return;
      }
      fetch(BASE + "/tasks/" + task.task_id + "/artifacts/plan.json").then(function (res) {
        if (stale(myGen)) { clearInterval(timer); return; }
        if (res.status === 200) {
          clearInterval(timer); state.clarifyTimer = null;
          res.json().then(function (plan) {
            if (stale(myGen)) { return; }  // 响应体阶段防旧任务覆写
            state.clarifyShownFor = task.task_id;
            var box = el("div");
            box.appendChild(el("p", "banner", "需要澄清：请补充后重新提交（补充后为新请求）。"));
            (plan.clarifications || []).forEach(function (c) {
              box.appendChild(el("p", "hint", c.message || c.code || ""));
            });
            var rb = $("result-body");
            rb.textContent = "";
            rb.appendChild(box);
            banner("任务等待澄清中。补充信息后请提交新的问题表述（原任务保留可查）。");
          });
        } else if (tries >= max) {
          clearInterval(timer); state.clarifyTimer = null;
          banner("澄清内容尚未生成（已等待 " + tries + " 次）。请稍后刷新页面读取；任务仍处于等待澄清状态。", true);
        }
      });
    }, 600);
    state.clarifyTimer = timer;
  }

  function onFailed(task) {
    var myGen = state.gen;
    var text = "任务失败";
    var reason = task.rejected_reason || (task.error && task.error.code);
    if (reason) { text += "：" + reason; }
    if (task.error && task.error.message_masked) { text += "（" + task.error.message_masked + "）"; }
    banner(text + "。提交相同的问题可恢复原任务；补充或调整问题后提交为新请求。", true);
    fetch(BASE + "/tasks/" + task.task_id + "/artifacts/decision.json").then(function (res) {
      if (stale(myGen) || task.task_id !== state.taskId) { return; }
      if (res.status !== 200) { return; }
      res.json().then(function (d) {
        if (stale(myGen) || task.task_id !== state.taskId) { return; }
        var rb = $("result-body");
        rb.textContent = "";
        rb.appendChild(el("p", "banner fail",
          "执行未产出报告" + (d.rejected_reason ? "（原因：" + d.rejected_reason + "）" : "") +
          "。请调整问题表述后重新提交为新请求。"));
      });
    }).catch(function () { /* decision.json 不存在则仅显示任务态 */ });
  }

  /* ---------- 报告渲染（仅消费已核产物） ---------- */
  function kvRow(dl, k, v, empty) {
    dl.appendChild(el("dt", null, k));
    dl.appendChild(el("dd", empty ? "empty" : null, empty ? "暂无" : v));
  }

  function renderReport(report, charts) {
    var rb = $("result-body");
    rb.textContent = "";
    banner("报告状态：" + report.status + "（生成于 " + report.generated_at_utc + "）",
            report.status !== "complete_verified");

    var versions = $("versions");
    versions.textContent = "";
    var dv = report.data_versions || {};
    kvRow(versions, "数据版本", dv.d6_data_version, !dv.d6_data_version);
    kvRow(versions, "语料版本", dv.corpus_version, !dv.corpus_version);
    kvRow(versions, "索引版本", dv.index_version, !dv.index_version);
    // BF-2：知识版本结构化回填（kb_version + 发布 seq + manifest hash；缺失按 empty 规则『暂无』）
    var kbParts = [];
    if (dv.kb_version) { kbParts.push(dv.kb_version); }
    if (dv.kb_release_seq !== undefined && dv.kb_release_seq !== null) { kbParts.push("seq=" + dv.kb_release_seq); }
    if (dv.kb_manifest_sha256) { kbParts.push("manifest " + String(dv.kb_manifest_sha256).slice(0, 16) + "…"); }
    kvRow(versions, "知识版本", kbParts.length ? kbParts.join(" / ") : null, !kbParts.length);

    var lim = $("limits");
    lim.hidden = false;
    lim.textContent = "局限与口径声明：" + ((report.limitations || []).join("；") || "暂无");

    // ---- 指标卡 ----
    var stats = report.stats || {};
    var cards = el("div", "cards");
    function card(title, obj, suffix) {
      var v = obj && obj.value;
      var c = el("div", "card");
      c.appendChild(el("h3", null, title));
      var val = el("p", v === null || v === undefined ? "val empty" : "val",
                    v === null || v === undefined ? "NULL（无数据）" : fmtNum(v, suffix));
      c.appendChild(val);
      if (obj && obj.denominator !== undefined && obj.denominator !== null) {
        c.appendChild(el("p", "sub", "分母 n=" + obj.denominator));
      }
      if (obj && obj.exploratory) { c.appendChild(el("span", "badge expl", "低样本·探索性")); }
      cards.appendChild(c);
    }
    if (report.chain === "logistics_bad_review") {
      // 字段形状=已批 report builder 实测（stats.late/on_time.bad_review_rate_m16_d04 含
      // numerator/denominator/rate_4dp/unrated/exploratory/unit；delta 已批字段不自行计算）
      function rateOf(g) { return ((stats[g] || {}).bad_review_rate_m16_d04) || {}; }
      function rateCard(title, o) {
        var c = el("div", "card");
        c.appendChild(el("h3", null, title));
        if (o.value === null || o.value === undefined) {
          c.appendChild(el("p", "val empty", "NULL（无数据）"));
        } else {
          c.appendChild(el("p", "val", fmtNum(Number(o.value) * 100) + "%"));
          c.appendChild(el("p", "sub", "原始比例 " +
            (o.rate_4dp !== undefined && o.rate_4dp !== null ? o.rate_4dp : String(o.value))));
        }
        if (o.numerator !== undefined && o.denominator !== undefined) {
          c.appendChild(el("p", "sub", "分子/分母 " + o.numerator + "/" + o.denominator));
        }
        if (o.unrated !== undefined && o.unrated !== null) {
          c.appendChild(el("p", "sub", "未评分 " + o.unrated));
        }
        if (o.exploratory) { c.appendChild(el("span", "badge expl", "低样本·探索性")); }
        cards.appendChild(c);
      }
      var late = rateOf("late");
      var onT = rateOf("on_time");
      rateCard("超时差评率", late);
      rateCard("准时差评率", onT);
      // 差值：消费已批 delta.percentage_points_late_minus_on_time（单位 percentage_points），不自行计算
      var dpp = ((stats.delta || {}).percentage_points_late_minus_on_time) || {};
      var gapC = el("div", "card");
      gapC.appendChild(el("h3", null, "差值（超时−准时）"));
      gapC.appendChild(el("p", (dpp.value === null || dpp.value === undefined) ? "val empty" : "val",
        (dpp.value === null || dpp.value === undefined) ? "NULL（无数据）" : fmtNum(dpp.value)));
      gapC.appendChild(el("p", "sub", "单位：" + (dpp.unit || "percentage_points")));
      cards.appendChild(gapC);
      var ords = stats.orders || {};
      card("超时合格订单（全组）", ords.late_orders_full || { value: null }, " 单");
      card("准时合格订单（全组）", ords.on_time_orders_full || { value: null }, " 单");
      // 未评分：实际字段=组内 late.unrated / on_time.unrated（无顶层 stats.unrated）
      card("超时组未评分", late.unrated !== undefined && late.unrated !== null
        ? { value: late.unrated } : { value: null });
      card("准时组未评分", onT.unrated !== undefined && onT.unrated !== null
        ? { value: onT.unrated } : { value: null });
    } else {
      var ex0 = (((stats.monthly || {}).executions) || [])[0];
      if (ex0 && ex0.rows && ex0.rows.length && ex0.columns) {
        var cols = ex0.columns;
        var revIdx = cols.findIndex(function (c) {
          return ["revenue", "month_total", "amount"].indexOf(String(c).toLowerCase()) >= 0; });
        (ex0.rows || []).slice(0, 4).forEach(function (r, i) {
          var ymLabel = Array.isArray(r) && r[0] !== undefined ? String(r[0]) : ("第 " + (i + 1) + " 行");
          card(ymLabel + " · " + (revIdx >= 0 ? cols[revIdx] : cols[0]),
                { value: revIdx >= 0 ? r[revIdx] : null },
                revIdx >= 0 && String(cols[revIdx]).toLowerCase().indexOf("revenue") >= 0 ? " BRL" : "");
        });
      } else {
        card("月度指标", { value: null });
      }
    }
    rb.appendChild(cards);

    // ---- 图表（只消费已核 charts.json chart_datasets；按 type 渲染） ----
    (charts || []).forEach(function (ch) {
      var box = el("div", "chart");
      box.appendChild(el("h3", null, ch.title + "（" + (ch.source && ch.source.dataset_ref || "report.json") + "）"));
      (ch.series || []).forEach(function (s) {
        if (ch.type === "table") {
          var t = el("table", "tbl");
          var th = el("thead"); var hr = el("tr");
          ["name", "label", "值"].forEach(function (h) { hr.appendChild(el("th", null, h)); });
          th.appendChild(hr); t.appendChild(th);
          var tb = el("tbody");
          s.points.forEach(function (pt) {
            var tr = el("tr");
            tr.appendChild(el("td", null, s.name));
            tr.appendChild(el("td", null, pt.label));
            tr.appendChild(el("td", pt.value === null || pt.value === undefined ? "empty" : null,
              pt.value === null || pt.value === undefined ? "NULL" : fmtNum(pt.value)));
            tb.appendChild(tr);
          });
          t.appendChild(tb); box.appendChild(t);
          return;
        }
        var maxV = 0, hasNull = false;
        s.points.forEach(function (pt) {
          if (pt.value === null || pt.value === undefined) { hasNull = true; }
          else { maxV = Math.max(maxV, Math.abs(Number(pt.value))); }
        });
        s.points.forEach(function (pt) {
          var row = el("div", "bar-row");
          row.appendChild(el("span", "bar-label", pt.label));
          var track = el("div", "bar-track");
          if (pt.value === null || pt.value === undefined) {
            track.appendChild(el("span", "bar-fill", "")).style.width = "2px";
            track.style.opacity = ".35";
          } else {
            var f = el("div", "bar-fill");
            f.style.width = (maxV ? Math.max(2, Math.abs(Number(pt.value)) / maxV * 100) : 2) + "%";
            track.appendChild(f);
          }
          row.appendChild(track);
          row.appendChild(el("span", "bar-val",
            (pt.value === null || pt.value === undefined ? "NULL" : fmtNum(pt.value))
            + (pt.exploratory ? " ·探索性" : "")
            + (pt.n_denominator !== null && pt.n_denominator !== undefined ? " （n=" + pt.n_denominator + "）" : "")));
          box.appendChild(row);
        });
      });
      rb.appendChild(box);
    });

    // ---- monthly 执行表 / 物流证据表 ----
    if (report.chain === "monthly_ops") {
      ((stats.monthly || {}).executions || []).forEach(function (ex, i) {
        rb.appendChild(el("h3", null, "查询 " + (i + 1)));
        var t = el("table", "tbl");
        var thead = el("thead"); var trh = el("tr");
        (ex.columns || []).forEach(function (cn) { trh.appendChild(el("th", null, String(cn))); });
        thead.appendChild(trh); t.appendChild(thead);
        var tb = el("tbody");
        (ex.rows || []).slice(0, 12).forEach(function (r) {
          var tr = el("tr");
          (ex.columns || []).forEach(function (cn, j) {
            var v = Array.isArray(r) ? r[j] : r[cn];
            tr.appendChild(el("td", v === null || v === undefined ? "empty" : null,
                               v === null || v === undefined ? "NULL" : String(v)));
          });
          tb.appendChild(tr);
        });
        t.appendChild(tb); rb.appendChild(t);
        var ref = (report.sql_refs || [])[i];
        if (ref && ref.sha256) { rb.appendChild(el("p", "hint", "SQL 引用校验值：" + ref.sha256)); }
      });
    }

    var ev = report.evidence || {};
    var cites = ev.review_citations || [];
    rb.appendChild(el("h3", null, "评论证据（已核引用，点击查看原文）"));
    var cov = ev.coverage || {};
    // 覆盖分列：实际字段=candidates_total_incl_empty_text / indexed_candidates / coverage_ratio_raw
    var covTxt = "全量候选（含空正文）："
      + (cov.candidates_total_incl_empty_text !== undefined && cov.candidates_total_incl_empty_text !== null
          ? cov.candidates_total_incl_empty_text : "—")
      + "；已索引（≤800 样本内）："
      + (cov.indexed_candidates !== undefined && cov.indexed_candidates !== null
          ? cov.indexed_candidates : "—");
    if (cov.coverage_ratio_raw !== undefined && cov.coverage_ratio_raw !== null) {
      covTxt += "；覆盖率（原始比例）：" + String(cov.coverage_ratio_raw).slice(0, 10);
    }
    rb.appendChild(el("p", "hint", covTxt));
    if (!cites.length) {
      rb.appendChild(el("p", "empty", "暂无评论引用。"));
    } else {
      var t = el("table", "tbl"); var thead = el("thead"); var trh = el("tr");
      ["review_key", "评分", "订单号"].forEach(function (h) { trh.appendChild(el("th", null, h)); });
      thead.appendChild(trh); t.appendChild(thead);
      var tb = el("tbody");
      cites.forEach(function (c, i) {
        var tr = el("tr", "clickable"); tr.tabIndex = 0;
        tr.setAttribute("role", "button");
        tr.setAttribute("aria-label", "查看评论来源 " + c.review_key);
        tr.appendChild(el("td", null, c.review_key));
        tr.appendChild(el("td", null, String(c.raw_review_score)));
        tr.appendChild(el("td", null, c.order_id));
        tr.addEventListener("click", function () { openSource(c, report); });
        tr.addEventListener("keydown", function (k) {
          if (k.key === "Enter" || k.key === " ") { openSource(c, report); k.preventDefault(); } });
        tb.appendChild(tr);
      });
      t.appendChild(tb); rb.appendChild(t);
    }

    // ---- MD 预览（纯文本展示，不执行任何 HTML） ----
    fetch(BASE + "/tasks/" + report.task_id + "/artifacts/report.md").then(function (res) {
      if (res.status === 200) {
        res.text().then(function (txt) {
          if (report.task_id !== state.taskId) { return; }
          rb.appendChild(el("h3", null, "报告文本预览（纯文本）"));
          rb.appendChild(el("pre", "md", txt));
        });
      }
    });
    var md = $("btn-md");
    md.href = BASE + "/tasks/" + report.task_id + "/artifacts/report.md";
    md.hidden = false; md.classList.remove("disabled");
    $("md-hint").textContent = "受控产物接口提供；文件校验值见 artifacts 列表。";
  }

  /* ---------- 来源抽屉 ---------- */
  var lastFocus = null;
  function openSource(c, report) {
    lastFocus = document.activeElement;
    var dv = report.data_versions || {};
    var dl = $("source-fields");
    dl.textContent = "";
    kvRow(dl, "葡语原文", c.text_pt, !c.text_pt);
    kvRow(dl, "review_key", c.review_key, !c.review_key);
    kvRow(dl, "订单号", c.order_id, !c.order_id);
    kvRow(dl, "原始评分", String(c.raw_review_score), c.raw_review_score === undefined);
    kvRow(dl, "文档 / 分块", (c.doc_id || "—") + " / " + (c.chunk_id || "—"), false);
    kvRow(dl, "来源内容校验值", c.content_sha256, !c.content_sha256);
    kvRow(dl, "索引 / 数据 / 脱敏版本",
      [c.index_version, c.source_data_version, c.sanitized_version].map(function (v) {
        return v ? String(v).slice(0, 16) + "…" : "—"; }).join(" / "), false);
    (report.sql_refs || []).slice(0, 2).forEach(function (r, i) {
      kvRow(dl, "SQL 引用校验值 " + (i + 1), r.sha256 || r.ref || "—", false);
    });
    $("drawer-backdrop").hidden = false;
    $("source-drawer").hidden = false;
    $("btn-drawer-close").focus();
  }
  function closeDrawer() {
    $("drawer-backdrop").hidden = true;
    $("source-drawer").hidden = true;
    if (lastFocus && lastFocus.focus) { lastFocus.focus(); }
  }
  $("btn-drawer-close").addEventListener("click", closeDrawer);
  $("drawer-backdrop").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", function (ev) {
    if ($("source-drawer").hidden) { return; }
    if (ev.key === "Escape") { closeDrawer(); }
  });

  /* ---------- WS / 轮询 ---------- */
  function setConn(text, live) {
    var c = $("conn-state");
    c.textContent = text;
    c.classList.toggle("live", !!live);
  }
  function wsOpen(taskId) {
    if (state.ws) { try { state.ws.close(); } catch (e) { /* 已关 */ } }
    var myGen = state.gen;
    var proto = location.protocol === "https:" ? "wss://" : "ws://";
    var ws = new WebSocket(proto + location.host + BASE + "/tasks/" + taskId
                             + "/events?after_seq=" + state.lastSeq);
    state.ws = ws;
    ws.onopen = function () {
      if (stale(myGen)) { return; }
      state.wsTries = 0; setConn("实时已连接", true);
    };
    ws.onmessage = function (m) {
      if (stale(myGen) || taskId !== state.taskId) { return; }
      try {
        var ev = JSON.parse(m.data);
        if (ev.error) { setConn("事件流错误", false); return; }
        applyEvents([ev]);
        if (ev.payload && ev.payload.state) {
          GET_task_and_show(taskId, false);
        }
      } catch (e) { /* 非 JSON 忽略 */ }
    };
    ws.onclose = function (ev2) {
      if (stale(myGen) || taskId !== state.taskId) { return; }  // 旧任务断开不写新任务 UI
      state.ws = null;
      setConn(ev2.code === 1000 ? "连接已关闭（终态排空）" : "连接断开", false);
      GET_task_and_show(taskId);  // 关闭≠产物就绪，统一走任务态判定
      if (ev2.code !== 1000 && state.wsTries < 3) {
        state.wsTries += 1;
        setTimeout(function () { if (!stale(myGen) && state.taskId === taskId) { wsOpen(taskId); } },
                    1000 * state.wsTries);  // 断线重连只补历史（after_seq），绝不重发 POST
      } else {
        startPolling(taskId);  // 降级轮询（有界）
      }
    };
    ws.onerror = function () { if (!stale(myGen)) { setConn("连接异常", false); } };
  }

  function startPolling(taskId) {
    if (state.pollTimer) { return; }
    var myGen = state.gen;
    var tries = 0, max = 150;  // 2s × 150 = 5 分钟有界
    setConn("轮询模式", true);
    state.pollTimer = setInterval(function () {
      if (stale(myGen) || taskId !== state.taskId) {
        clearInterval(state.pollTimer); state.pollTimer = null; return;
      }
      tries += 1;
      if (tries > max) { clearInterval(state.pollTimer); state.pollTimer = null;
        setConn("轮询已达上限，请刷新", false); return; }
      api("GET", "/tasks/" + taskId + "/events?after_seq=" + state.lastSeq).then(function (r) {
        if (stale(myGen)) { return; }
        if (r.http === 200) { applyEvents(r.json.events); }
        GET_task_and_show(taskId);  // 终态→finalSync 渲染报告
        if (r.http === 200 && !r.json.has_more) {
          api("GET", "/tasks/" + taskId).then(function (r2) {
            var t = (r2.json || {}).task;
            if (t && TERMINAL[t.state]) { clearInterval(state.pollTimer); state.pollTimer = null; }
          });
        }
      });
    }, 2000);
  }

  function GET_task_and_show(taskId, allowFinal) {
    var myGen = state.gen;
    api("GET", "/tasks/" + taskId).then(function (r) {
      if (stale(myGen) || taskId !== state.taskId) { return; }  // 旧任务回调不覆写新任务
      if (r.http !== 200) {
        if (r.http === 404) { banner("任务不存在（404）。", true); }
        return;
      }
      var task = r.json.task;
      showTask(task, null);
      if (TERMINAL[task.state]) {
        setConn("已结束（" + task.state + "）", false);  // NB-3：终态徽标如实，不再滞留轮询文案
        if (allowFinal !== false) { finalSync(task); }
      }
    });
  }

  function finalSync(task) {
    var myGen = state.gen;
    if (state.clarifyTimer) { clearInterval(state.clarifyTimer); state.clarifyTimer = null; }
    api("GET", "/tasks/" + task.task_id + "/artifacts").then(function (r) {
      if (stale(myGen) || task.task_id !== state.taskId) { return; }
      var names = {};
      ((r.json || {}).artifacts || []).forEach(function (a) { names[a.artifact_id] = a; });
      if (task.state === "succeeded") {
        if (!names["report.json"]) {
          banner("报告产物尚未就绪（task=succeeded 但无 report.json）。请稍后刷新。", true);
          return;
        }
        fetch(BASE + "/tasks/" + task.task_id + "/artifacts/report.json").then(function (res) {
          res.json().then(function (report) {
            if (stale(myGen) || task.task_id !== state.taskId) { return; }
            if (!names["charts.json"]) { renderReport(report, []); return; }
            fetch(BASE + "/tasks/" + task.task_id + "/artifacts/charts.json").then(function (r2) {
              r2.json().then(function (charts) {
                if (stale(myGen) || task.task_id !== state.taskId) { return; }
                // 权威根键=chart_datasets（已批 15 任务实测；charts.charts 为 v2 取键错误，保留兼容分支）
                var datasets = Array.isArray(charts) ? charts
                  : (Array.isArray(charts.chart_datasets) ? charts.chart_datasets
                    : (Array.isArray(charts.charts) ? charts.charts : []));
                renderReport(report, datasets);
              });
            });
          });
        });
      } else if (task.state === "awaiting_clarification") {
        if (!state.clarifyTimer) { onClarify(task); }
      } else if (task.state === "failed") {
        if ($("report-status").hidden) { onFailed(task); }
      }
    });
  }

  /* ---------- 提交/取消 ---------- */
  function submit() {
    var q = $("question").value.trim();
    if (!q) { setMsg("请输入问题。"); return; }
    $("btn-submit").disabled = true;
    setMsg("");
    stopTransports(); bumpGen();  // 新请求：清旧传输 + 世代失效（旧回调全部自弃）
    var crid = "ui-" + Date.now() + "-" + Math.random().toString(36).slice(2, 10);
    api("POST", "/tasks", { question: q, client_request_id: crid }).then(function (r) {
      $("btn-submit").disabled = false;
      var j = r.json || {};
      if (r.http === 202 || r.http === 200) {
        var task = j.task;
        state.taskId = task.task_id; state.lastSeq = 0; state.crid = crid;
        $("timeline").textContent = "";
        $("result-body").textContent = "";
        $("result-body").appendChild(el("p", "empty", "任务已受理，等待真实节点事件……"));
        $("reuse-banner").hidden = true; $("report-status").hidden = true;
        saveState();
        if (j.outcome === "dedup_existing") {
          showTask(task, j.reuse_note || "该问题已有任务，直接恢复查看。");
          state.lastSeq = 0;  // 补全历史事件
          api("GET", "/tasks/" + task.task_id + "/events?after_seq=0").then(function (r2) {
            if (r2.http === 200) { applyEvents(r2.json.events); }
            GET_task_and_show(task.task_id, true);
          });
        } else {
          showTask(task, null);
        }
        wsOpen(task.task_id);
      } else if (r.http === 409) {
        setMsg("提交冲突（CLIENT_REQUEST_ID_CONFLICT）：" + ((j.error || {}).message_masked || "同一请求键已被不同内容使用。"));
      } else if (r.http === 422) {
        setMsg("输入无效（" + ((j.error || {}).code || "INVALID_QUESTION") + "）："
                + ((j.error || {}).message_masked || ""));
      } else {
        setMsg("提交失败（HTTP " + r.http + "）。");
      }
    }).catch(function () {
      $("btn-submit").disabled = false;
      setMsg("网络错误：无法连接分析服务（本页仅使用本机受控接口）。");
    });
  }

  function cancelTask() {
    if (!state.taskId) { return; }
    $("btn-cancel").disabled = true;
    api("POST", "/tasks/" + state.taskId + "/cancel").then(function (r) {
      var j = r.json || {};
      if (r.http === 202) {
        var t = j.task || {};
        banner("取消请求已受理：当前状态=" + t.state
                + (t.state === "running" ? "（running 仅登记取消意向，在节点边界生效）" : ""));
        GET_task_and_show(state.taskId, false);
      } else if (r.http === 409) {
        banner("任务已是终态，无法取消（TASK_TERMINAL）。", true);
      } else {
        banner("取消失败（HTTP " + r.http + "）。", true);
      }
      $("btn-cancel").disabled = false;
    });
  }

  /* ---------- 恢复/初始化 ---------- */
  function init() {
    $("btn-submit").addEventListener("click", submit);
    $("btn-cancel").addEventListener("click", cancelTask);
    var prev = loadState();
    if (prev && prev.taskId) {
      state.taskId = prev.taskId; state.lastSeq = prev.lastSeq || 0; state.crid = prev.crid;
      $("task-line").textContent = "当前任务：" + prev.taskId + "（刷新恢复中……）";
      api("GET", "/tasks/" + prev.taskId).then(function (r) {
        var t = (r.json || {}).task;
        if (r.http !== 200 || !t) {
          $("task-line").textContent = "上次任务不可恢复（不存在或已清理）。";
          localStorage.removeItem(LS_KEY);
          return;
        }
        api("GET", "/tasks/" + prev.taskId + "/events?after_seq=0").then(function (r2) {
          if (r2.http === 200) {
            $("timeline").textContent = "";
            state.lastSeq = 0; applyEvents(r2.json.events);
          }
          showTask(t, "页面刷新后已恢复该任务，事件按 seq 补齐；不会重复提交。");
          if (!TERMINAL[t.state]) { wsOpen(prev.taskId); }
        });
      });
    }
  }
  init();
})();
