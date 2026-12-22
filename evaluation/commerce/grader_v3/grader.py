"""M5-07 正式判分器 v3（所有权：evaluation/commerce/grader_v3/grader.py）。

来源链：Temp/m5_grader_v3_candidate/candidate_files/grader.py（候选作者独立 flash，
SHA=b8a9019e71c3ec18…完整 SHA 见其 candidate_complete.json）由生产集成作者
（root 授权 M5-07_repair_v2_authorization.json）核对 SHA+diff 后拷入本命名空间，
再作唯一集成增改（其余字节=候选原样）。判据/阈值/status/partial eligibility/
24 分母/错误成功硬阻断全部继承 v2 冻结原文不变；候选修六类机械实现/绑定 bug
（独立诊断 Temp/m5_round1_grading_diagnosis）：
- B1 late_rate oracle 键 ym 连字符→下划线（oracle 键形如 late_rate_2017_11）；
- B2 chk.oracle_ref 冗余根前缀容错剥离（_oracle() 已返回 monthly_chain_candidate）；
- B3 oracle 点路径逐段解析（M-10 entries.* 与 M-11 totals unknown_amount 两处
  『点路径当字面键』同源缺陷；第二处 r1 被 B2 的先发 KeyError 遮蔽）；
- B4 图点空值等价（None==None 通过；None↔数值任一方向不等；不 blanket skip）；
- B5 在 binding.json（ACC-V-L-02 pinned_refs 补 .row 真实层级）；
- B6 月度图点 renderer 镜像核验（Top12 cap=services/commerce_reports.py L62 rows[:12]；
  点 k↔行 k 的 label+value 双镜像=正确 selection；品类排行面金额降序；
  点数恰=min(cap,行数)——空图/任意缩减/超 cap/全行上图均不过）；
- B6-meta（集成者按 root BF02/D6 裁决唯一增改，_check_chart_display_meta）：
  被截断 dataset（rows_total>cap）必备 chart_display 元数据且逐字段与实际一致，
  缺失/假声明=fail（r1 无 meta 的重判保持灰区失败，绝不为了抬旧分数放宽）；
- P1（root turn2 裁决，M5-07_repair_v2_decisions.json，_mark_delta_ref_gap）：
  M-02 binding 事前已明确的『Δshare 表缺席=ref_not_exposed 不计分子』落为判定
  （binding 模板 chk 路径；crosscheck/M-03 家族语义不变）；在场错值=硬阻断不变。

职责：对正式 40 运行证据束（run bundle）按冻结 binding.json 机械判分。
铁律：
- 判据全部来自 binding.json + 冻结 cases + 冻结 oracle 文件；期望值绝不调用被测 facade/SQL/检索生成；
- 每次运行先核 frozen_inputs 的 sha256（不匹配即拒绝判分，exit 3）；
- pending/mapping_broken/ref_not_exposed/surface_divergence 不计分子（如实标注）；
- 任务 state=succeeded 且任一维度实际错误 → hard_block（错误成功报告一例即阻断，R10）；
- 本工具零网络、零模型调用、纯读。

run bundle 契约（runner 产出；详见同目录 README）：
  <run_dir>/run_manifest.json
  <run_dir>/artifacts/<case_id>/<artifact_id>   # 下载产物副本（manifest 记 sha256/bytes/path）
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]

DIM_KEYS = ("intent_condition", "sql_numbers", "chart_numbers", "citations_versions")

# B2：oracle 公开结果根键（_oracle() 返回值即该节点）；chk.oracle_ref 允许带冗余根前缀。
_ORACLE_ROOT_KEY = "monthly_chain_candidate"


class _Missing:
    def __repr__(self):
        return "<missing_report_position>"


_MISSING = _Missing()


def _resolve_report_path(report, path: str):
    """'stats.cohort.delivered_valid_orders' → 值；任一段缺失 → _MISSING。"""
    cur = report
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return _MISSING
    return cur


class _Unparseable:
    def __repr__(self):
        return "<unparseable>"


_UNPARSEABLE = _Unparseable()


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _dec(x):
    if x is None:
        return None
    if isinstance(x, Decimal):
        return x
    if isinstance(x, bool):
        return _UNPARSEABLE
    if isinstance(x, int):
        return Decimal(x)
    if isinstance(x, float):
        return Decimal(repr(x))
    if isinstance(x, str):
        t = x.strip()
        if t == "":
            return _UNPARSEABLE
        try:
            return Decimal(t)
        except InvalidOperation:
            return _UNPARSEABLE
    return _UNPARSEABLE


def _q(x, exp: str):
    d = _dec(x)
    if d is None or d is _UNPARSEABLE:
        return None, "null_or_unparseable"
    return d.quantize(Decimal(exp), rounding=ROUND_HALF_EVEN), "ok"


def _int_exact(x):
    d = _dec(x)
    if d is None or d is _UNPARSEABLE or d != d.to_integral_value():
        return None
    return int(d)


def _pct4(share):
    d = _dec(share)
    if d is None or d is _UNPARSEABLE:
        return None, "null_or_unparseable"
    return (d * 100).quantize(Decimal("0.0001"), rounding=ROUND_HALF_EVEN), "ok"


def _col_idx(columns, name):
    try:
        return list(columns).index(name)
    except ValueError:
        return None


def _oracle_node(oracle: dict, ref: str):
    cur = oracle
    for part in ref.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            raise KeyError(ref)
    return cur


def _chk_oracle_node(oracle: dict, ref: str):
    """B2：chk.oracle_ref 历史先例不一（部分带 monthly_chain_candidate. 根前缀），
    而 _oracle() 已返回该根；解析前剥离冗余首段后严格逐段解析。路径缺失仍 KeyError
    → grader_mechanical_error（评估失败如实，不伪称 DUT 数字错误）。"""
    prefix = _ORACLE_ROOT_KEY + "."
    if ref.startswith(prefix):
        ref = ref[len(prefix) :]
    return _oracle_node(oracle, ref)


class Grader:
    def __init__(self, binding_path: Path | None = None):
        self.binding_path = binding_path or (HERE / "binding.json")
        self.binding = _load_json(self.binding_path)
        self.errors: list[str] = []
        self._verify_frozen_inputs()

    def _verify_frozen_inputs(self):
        fi = self.binding.get("frozen_inputs", {})
        for key, spec in fi.items():
            path = spec.get("path")
            want = spec.get("sha256")
            if not path or not want:
                continue
            p = REPO / path
            if not p.exists():
                self.errors.append(f"frozen_input missing: {path}")
                continue
            got = sha256_file(p)
            if got != want:
                self.errors.append(f"frozen_input sha mismatch: {path} want={want[:16]} got={got[:16]}")
        if self.errors:
            raise SystemExit("[grader] frozen inputs drifted — refuse to grade:\n" + "\n".join(self.errors))
        self.cases_doc = _load_json(REPO / self.binding["frozen_inputs"]["case_acceptance"]["path"])
        self.cases_by_id = {c["id"]: c for c in self.cases_doc["cases"]}
        self.oracle_m5 = _load_json(REPO / self.binding["frozen_inputs"]["oracle_result_public"]["path"])
        self.oracle_m4 = _load_json(REPO / self.binding["frozen_inputs"]["oracle_approved_m4"]["path"])["cases"]
        self.policy_all = self.binding["status_policy"]["per_case"]
        self.fb = self.binding["field_bindings"]

    # ---- run bundle ----
    def load_run(self, run_dir: Path) -> dict:
        run_dir = Path(run_dir)
        mf = _load_json(run_dir / "run_manifest.json")
        mf["_run_dir"] = str(run_dir)
        return mf

    def _artifact_path(self, run, cid, artifact_id):
        entry = (
            ((run.get("cases") or {}).get(cid) or {} or ((run.get("harness") or {}).get(cid) or {}))
            .get("artifacts", {})
            .get(artifact_id)
        )
        if entry is None:
            return None, "artifact_not_in_manifest"
        p = Path(entry["path"])
        if not p.is_absolute():
            p = Path(run["_run_dir"]) / entry["path"]
        if not p.exists():
            return None, "artifact_file_missing"
        got = sha256_file(p)
        if got != entry.get("sha256"):
            return None, f"artifact_sha_mismatch want={str(entry.get('sha256'))[:12]} got={got[:12]}"
        return p, "ok"

    def _load_artifact_json(self, run, cid, aid):
        p, why = self._artifact_path(run, cid, aid)
        if p is None:
            return None, why
        try:
            return _load_json(p), "ok"
        except Exception as e:  # noqa: BLE001
            return None, f"json_parse_failed:{type(e).__name__}"

    # ---------- 主入口 ----------
    def grade(self, run: dict) -> dict:
        verdicts = [self._grade_case(run, cid) for cid in sorted(self.policy_all.keys())]
        business = [v for v in verdicts if v["category"] == "valid_business"]
        biz_correct = [v for v in business if v["numerator_counted"]]
        hard = [v["id"] for v in verdicts if v["hard_block"]]
        ref_gap = [v["id"] for v in verdicts if v["outcome_class"] == "not_correct_ref_gap"]
        eligible = [v for v in business if v.get("eligible")]
        o_cases = [v for v in verdicts if v["id"].startswith("ACC-O")]
        f_cases = [v for v in verdicts if v["id"].startswith("ACC-F")]
        summary = {
            "business_denominator": len(business),
            "business_eligible": len(eligible),
            "business_correct_counted": len(biz_correct),
            "business_ref_gap_cases": ref_gap,
            "target_min_correct": 22,
            "target_arithmetic": ("target_met" if len(biz_correct) >= 22 else "target_not_met"),
            "eligible_note": (
                "冻结必验 ref 缺位例一律 not_correct_ref_gap（root 纠偏 v2）；"
                "补齐面（prefreeze_cohort_plan）落地并获批后方可能 correct"
                if ref_gap
                else None
            ),
            "hard_block_cases": hard,
            "g5_blocked_by_wrong_success": bool(hard),
            "clarify_8": {
                "pass": sum(1 for v in o_cases if v["outcome_class"] == "pass"),
                "ref_gap": sum(1 for v in o_cases if v["outcome_class"] == "not_correct_ref_gap"),
                "denominator": len(o_cases),
            },
            "fault_lifecycle_8": {
                "pass": sum(1 for v in f_cases if v["outcome_class"] == "pass"),
                "ref_gap": sum(1 for v in f_cases if v["outcome_class"] == "not_correct_ref_gap"),
                "denominator": len(f_cases),
            },
        }
        return {
            "grader_version": self.binding["binding_version"],
            "binding": str(self.binding_path.name),
            "summary": summary,
            "per_case": verdicts,
        }

    # ---------- 逐例 ----------
    def _grade_case(self, run: dict, cid: str) -> dict:
        policy = self.policy_all[cid]
        case = self.cases_by_id.get(cid)
        v = {
            "id": cid,
            "category": (case or {}).get("category") or "",
            "transport": policy.get("transport"),
            "dims": {k: {"verdict": "not_run", "details": []} for k in DIM_KEYS},
            "eligible": None,
            "numerator_counted": False,
            "hard_block": False,
            "outcome_class": "not_run",
            "notes": [],
        }
        ce = (run.get("cases") or {}).get(cid)
        he = (run.get("harness") or {}).get(cid)
        if ce is None and he is None:
            v["outcome_class"] = "missing_evidence"
            v["notes"].append("run_manifest 无本例证据（计入相应分母，不剔除）")
            return v
        try:
            if cid.startswith("ACC-V-M"):
                self._grade_monthly(run, cid, case, policy, ce, v)
            elif cid.startswith("ACC-V-L"):
                self._grade_logistics(run, cid, case, policy, ce, v)
            elif cid.startswith("ACC-O"):
                self._grade_out_of_scope(run, cid, case, policy, ce, v)
            elif cid in ("ACC-F-01", "ACC-F-02", "ACC-F-03", "ACC-F-04"):
                self._grade_fault_harness(run, cid, policy, he, v)
            elif cid in ("ACC-F-05", "ACC-F-06"):
                self._grade_boundary(run, cid, case, policy, ce, v)
            elif cid in ("ACC-F-07", "ACC-F-08"):
                self._grade_lifecycle(run, cid, policy, he, v)
            else:
                v["outcome_class"] = "no_grader_path"
                return v
        except SystemExit:
            raise
        except Exception as e:  # noqa: BLE001 — 判分器自身异常=该例 mechanical_error（如实）
            v["outcome_class"] = "grader_mechanical_error"
            v["notes"].append(f"grader exception: {type(e).__name__}")
            return v
        self._finalize_verdict(cid, policy, ce, he, v)
        return v

    def _d(self, v, dim, ok, detail):
        entry = v["dims"][dim]
        entry["details"].append({"ok": bool(ok), "detail": str(detail)[:400]})
        if not ok:
            entry["verdict"] = "fail"  # fail 最高优先（错误数字覆盖一切）
        elif entry["verdict"] in ("not_run", "pass", "N/A"):
            entry["verdict"] = "pass"
        # 仅 ref_not_exposed 不可被后续 pass 洗掉（fail 仍可覆盖）

    def _dim_na(self, v, dim, reason):
        v["dims"][dim] = {"verdict": "N/A", "details": [{"ok": True, "detail": str(reason)[:400]}]}

    # ---- 月度链 ----
    def _grade_monthly(self, run, cid, case, policy, ce, v):
        task = (ce or {}).get("final_task_dto") or {}
        v["task_state"] = task.get("state")
        plan, why_plan = self._load_artifact_json(run, cid, "plan.json")
        report, _ = self._load_artifact_json(run, cid, "report.json")
        v["report_status"] = (report or {}).get("status")
        charts, _ = self._load_artifact_json(run, cid, "charts.json")
        decision, _ = self._load_artifact_json(run, cid, "decision.json")
        qp = (case or {}).get("query_plan_expect") or {}
        if plan is None:
            self._d(v, "intent_condition", False, f"plan.json 不可读: {why_plan}")
        else:
            self._d(v, "intent_condition", plan.get("chain") == "monthly_ops", f"chain={plan.get('chain')}")
            self._d(
                v,
                "intent_condition",
                plan.get("intent") == qp.get("intent_expect"),
                f"intent={plan.get('intent')} expect={qp.get('intent_expect')}",
            )
            key = (plan.get("params") or {}).get("d07_question_key")
            want_key = (qp.get("params_shape") or {}).get("d07_question_key")
            self._d(v, "intent_condition", key == want_key, f"d07_question_key={key} expect={want_key}")
            self._d(v, "intent_condition", plan.get("status") == "ready", f"plan.status={plan.get('status')}")
        self._d(
            v,
            "intent_condition",
            task.get("state") == policy["expected_task_state"],
            f"task.state={task.get('state')} expect={policy['expected_task_state']}",
        )
        rs = (report or {}).get("status")
        self._d(
            v,
            "intent_condition",
            rs == policy["expected_report_status"],
            f"report.status={rs} expect={policy['expected_report_status']}",
        )
        if decision is not None:
            self._d(
                v,
                "intent_condition",
                decision.get("status") == policy["expected_report_status"],
                f"decision.status={decision.get('status')}",
            )
        # sql_numbers
        if report is None:
            self._d(v, "sql_numbers", False, "report.json 不可读——数字不可核")
            v["notes"].append("ref_not_exposed: report 缺失")
        else:
            tmpl = self.fb["monthly_case_templates"][cid]
            self._run_monthly_checks(run, cid, tmpl, report, v)
        # chart_numbers
        self._check_charts(run, cid, report, charts, v, chain="monthly_ops")
        # citations_versions（月度引用 N/A → 版本+sql_refs 核验）
        self._dim_na(v, "citations_versions", "月度链评论引用=N/A（冻结 case verdict_dimensions 原文）")
        if report is not None:
            dv = report.get("data_versions") or {}
            self._d(
                v,
                "citations_versions",
                bool(dv.get("corpus_version")) and bool(dv.get("index_version")),
                f"data_versions corpus/index={bool(dv.get('corpus_version'))}/{bool(dv.get('index_version'))}",
            )
            sr = report.get("sql_refs") or []
            execs = ((report.get("stats") or {}).get("monthly") or {}).get("executions") or []
            sha_match = bool(sr) and all(any(s.get("sha256") == ex.get("sql_sha256") for s in sr) for ex in execs)
            self._d(
                v,
                "citations_versions",
                sha_match,
                f"sql_refs({len(sr)}) 与 stats.executions sql_sha256 一致={sha_match}",
            )

    def _run_monthly_checks(self, run, cid, tmpl, report, v):
        execs = ((report.get("stats") or {}).get("monthly") or {}).get("executions") or []
        want_n = tmpl.get("execs_expected")
        if want_n is not None and len(execs) != want_n:
            self._d(v, "sql_numbers", False, f"executions 数={len(execs)} expect={want_n}")
            return
        evidence = _load_json(HERE / "column_shapes_evidence.json")
        for i, ex in enumerate(execs):
            ev_cols = self._evidence_cols_for(evidence, tmpl, i)
            if ev_cols is not None and list(ex.get("columns") or []) != list(ev_cols):
                v["notes"].append(f"mapping_broken: exec{i} columns={ex.get('columns')} != evidence={ev_cols}")
                self._d(v, "sql_numbers", False, f"exec{i} 列形状与冻结探针证据不一致（mapping_broken，不计分子）")
                return
        for chk in tmpl.get("checks") or []:
            h = getattr(self, f"_chk_{chk.get('ref_kind')}", None)
            if h is None:
                self._d(v, "sql_numbers", False, f"未知 ref_kind {chk.get('ref_kind')}")
                return
            h(run, cid, chk, report, v)
        if any("ref_not_exposed" in n for n in v["notes"]):
            v["notes"].append("存在 ref_not_exposed → 不计分子（如实）")

    def _evidence_cols_for(self, evidence, tmpl, exec_i):
        intent_ev = evidence["intents"].get(tmpl.get("catalog_key"))
        if intent_ev is None:
            return None
        exs = intent_ev["executions"]
        return exs[exec_i].get("columns") if exec_i < len(exs) else None

    def _execs(self, report):
        return ((report.get("stats") or {}).get("monthly") or {}).get("executions") or []

    def _oracle(self):
        return self.oracle_m5["monthly_chain_candidate"]

    # ---- 月度 ref_kind 处理器 ----
    def _chk_monthly_table_row(self, run, cid, chk, report, v):
        oracle = self._oracle()
        ym = chk["ym"]
        fields = chk.get("fields") or []
        node = _oracle_node(oracle, f"monthly_table.{ym}")
        ex = self._execs(report)[chk["exec"]]
        cols = ex.get("columns") or []
        row = next((r for r in (ex.get("rows") or []) if r and str(r[0]) == ym), None)
        if row is None:
            self._d(v, "sql_numbers", False, f"exec{chk['exec']} 无 ym={ym} 行")
            return
        i_rev, i_ord = _col_idx(cols, "revenue"), _col_idx(cols, "orders")
        if "m01_monthly_revenue_display_2dp" in fields:
            got, _ = _q(row[i_rev], "0.01")
            want = _dec(node["m01_monthly_revenue_display_2dp"])
            self._d(v, "sql_numbers", got == want, f"{ym} revenue q2={got} want={want}")
        if "m02_monthly_orders" in fields:
            gi = _int_exact(row[i_ord])
            self._d(
                v,
                "sql_numbers",
                gi == node["m02_monthly_orders"],
                f"{ym} orders={row[i_ord]} want={node['m02_monthly_orders']}",
            )
        if "m04_avg_order_value_display_2dp" in fields:
            i_aov = _col_idx(cols, "avg_order_value")
            got, _ = _q(row[i_aov], "0.01") if i_aov is not None else (None, "no_col")
            want = _dec(node["m04_avg_order_value_display_2dp"])
            self._d(v, "sql_numbers", got == want, f"{ym} avg q2={got} want={want}")
        if "coverage_status" in fields:
            i_cov = _col_idx(cols, "coverage_status")
            self._d(
                v,
                "sql_numbers",
                str(row[i_cov]) == str(node["coverage_status"]),
                f"{ym} coverage={row[i_cov]} want={node['coverage_status']}",
            )
        for cname, want_v in (chk.get("extra_expect") or {}).items():
            i_c = _col_idx(cols, cname)
            self._d(v, "sql_numbers", _int_exact(row[i_c]) == want_v, f"{ym} {cname}={row[i_c]} want={want_v}")

    def _chk_m10_pair_row(self, run, cid, chk, report, v):
        oracle = self._oracle()
        pair = chk["pair"]
        a, b = pair.split("->")
        node = _oracle_node(oracle, f"m10_pairs.{pair}")
        ex = self._execs(report)[chk["exec"]]
        cols = ex.get("columns") or []
        rows = {str(r[0]): r for r in (ex.get("rows") or []) if r}
        fields = chk.get("fields") or []
        null_required = chk.get("null_required") or []
        if "comparable" in fields:
            i_c = _col_idx(cols, "comparable")
            rb = rows.get(b)
            if rb is None:
                self._d(v, "sql_numbers", False, f"缺 {b} 行（absent 场景用 m10_pair_absent_b）")
                return
            comp = str(rb[i_c]) in ("1", "true", "True")
            self._d(
                v,
                "sql_numbers",
                comp == bool(node["comparable"]),
                f"comparable[{b}]={rb[i_c]} want={node['comparable']}",
            )
        if "m10_formal_ratio_4dp" in fields or "m10_formal_ratio_4dp" in null_required:
            i_m = _col_idx(cols, "mom_pct" if "mom_pct" in cols else "m10_mom_pct")
            rb = rows.get(b)
            want = node.get("m10_formal_ratio_4dp")
            if rb is None:
                self._d(v, "sql_numbers", want is None, f"{b} 缺行且 oracle m10={'null' if want is None else want}")
                return
            got_raw = rb[i_m]
            if want is None:
                self._d(
                    v,
                    "sql_numbers",
                    got_raw in (None, "NULL", ""),
                    f"{b} mom_pct 必须 null（comparable=false），got={got_raw}",
                )
            else:
                got, _ = _q(got_raw, "0.0001")
                self._d(v, "sql_numbers", got == _dec(want), f"{b} mom_pct={got_raw} q4={got} want={want}")
        for fkey, col_ym in (("revenue_a_unrounded", a), ("revenue_b_unrounded", b)):
            if fkey in fields:
                i_r = _col_idx(cols, "revenue")
                ra = rows.get(col_ym)
                if ra is None:
                    self._d(v, "sql_numbers", False, f"缺 {col_ym} 行")
                    continue
                got, _ = _q(ra[i_r], "0.01")
                self._d(v, "sql_numbers", got == _dec(node[fkey]), f"{col_ym} revenue q2={got} want={node[fkey]}")

    def _chk_m11_monthly_table(self, run, cid, chk, report, v):
        oracle = self._oracle()
        ym = chk["ym"]
        node = _oracle_node(oracle, f"m11_monthly.{ym}")
        ex = self._execs(report)[chk["exec"]]
        cols = ex.get("columns") or []
        i_cat, i_amt, i_mt, i_sh = (
            _col_idx(cols, "category"),
            _col_idx(cols, "amount"),
            _col_idx(cols, "month_total"),
            _col_idx(cols, "share"),
        )
        rows = ex.get("rows") or []
        cats = {str(r[i_cat]): r for r in rows}
        ocats = node["categories"]
        if set(cats.keys()) != set(ocats.keys()):
            self._d(
                v,
                "sql_numbers",
                False,
                f"{ym} 品类集合不等：报告{len(cats)} vs oracle{len(ocats)} diff={sorted(set(cats) ^ set(ocats))[:6]}",
            )
            return
        bad = []
        for c, r in cats.items():
            o = ocats[c]
            got_amt, _ = _q(r[i_amt], "0.01")
            if got_amt != _dec(o["amount_display_2dp"]):
                bad.append(f"{c}.amount {got_amt}!={o['amount_display_2dp']}")
            got_pct, _ = _pct4(r[i_sh])
            if got_pct != _dec(o["share_percent_4dp"]):
                bad.append(f"{c}.share% {got_pct}!={o['share_percent_4dp']}")
            got_mt, _ = _q(r[i_mt], "0.01")
            if got_mt != _dec(node["total_display_2dp"]):
                bad.append(f"{c}.month_total {got_mt}!={node['total_display_2dp']}")
            if len(bad) > 5:
                break
        self._d(v, "sql_numbers", not bad, f"{ym} 品类表({len(rows)}行)：{'全对' if not bad else '；'.join(bad)[:300]}")

    def _mark_delta_ref_gap(self, v, why: str) -> None:
        """P1（root turn2 裁决，M5-07_repair_v2_decisions.json）：M-02 binding 事前已明确
        『Δshare 表缺席=ref_not_exposed 不计分子』——本方法把该事前判据文本落为判定：
        维度 verdict=ref_not_exposed（_finalize_verdict → not_correct_ref_gap，
        不计分子、非硬阻断）。仅在 binding 模板 chk 调用路径执行；crosscheck（chk={})
        语义不变（M-03 无新增强制 Δ 表）。"""
        entry = v["dims"]["sql_numbers"]
        entry["verdict"] = "ref_not_exposed"  # 后续 pass 不可洗掉（_d 语义，L304 先例）
        entry["details"].append(
            {
                "ok": False,
                "detail": f"ref_not_exposed: Δshare 表缺席（{why}）——binding 事前要求（缺席不计分子），非硬阻断",
            }
        )
        v["notes"].append("ref_not_exposed: Δshare 表缺席——binding 事前要求不计分子（root turn2 P1 裁决执行）")

    def _chk_m11_delta_pp(self, run, cid, chk, report, v, pair=None):
        oracle = self._oracle()
        pair = pair or chk["pair"]
        try:
            node = _oracle_node(oracle, f"m11_delta_share_pp.{pair}")
        except KeyError:
            v["notes"].append(f"oracle 无 m11_delta_share_pp.{pair}（跳过）")
            return
        want_map = node.get("delta_share_pp_4dp") or {}
        p, why = self._artifact_path(run, cid, "report.md")
        if p is None:
            if chk:  # binding 模板要求的 Δ 表（P1）：缺席=ref_not_exposed 不计分子
                self._mark_delta_ref_gap(v, "report.md 不可读")
            else:  # crosscheck 路径（M-03 家族）：语义不变
                v["notes"].append("ref_not_exposed: report.md 不可读——Δshare 表缺席不计分子")
            return
        text = p.read_text(encoding="utf-8")
        m = re.search(r"### 品类占比变化 Δshare[^\n]*\n[^\n]*\n\|---\|---\|\n(.*?)\n\n", text, re.S)
        if m is None:
            if chk:  # binding 模板要求的 Δ 表（P1）：缺席=ref_not_exposed 不计分子
                self._mark_delta_ref_gap(v, "report.md 无 Δshare 表")
            else:  # crosscheck 路径（M-03 家族）：语义不变
                v["notes"].append("ref_not_exposed: report.md 无 Δshare 表——不计分子")
            return
        bad = []
        got_map = {}
        for line in m.group(1).splitlines():
            parts = [x.strip() for x in line.strip().strip("|").split("|")]
            if len(parts) != 2:
                continue
            c, val = parts
            got_map[c] = val
            want = want_map.get(c)
            if want is None:
                bad.append(f"Δshare 多出 {c}")
                continue
            got, _ = _q(val, "0.0001")
            if got != _dec(want):
                bad.append(f"{c} Δ{got}!={want}")
        missing = set(want_map) - set(got_map)
        if missing:
            bad.append(f"Δshare 缺 {sorted(missing)[:4]}")
        self._d(
            v, "sql_numbers", not bad, f"Δshare 表 {len(got_map)} 行：{'全对' if not bad else '；'.join(bad)[:300]}"
        )

    def _chk_crosscheck_if_oracle_present(self, run, cid, chk, report, v):
        p, _ = self._artifact_path(run, cid, "report.md")
        if p is None or "品类占比变化 Δshare" not in p.read_text(encoding="utf-8"):
            return
        plan = self._load_artifact_json(run, cid, "plan.json")[0] or {}
        key = ((plan.get("params") or {}).get("d07_question_key")) or ""
        pair_map = {"compare_2018_05_06": "2018-05->2018-06"}
        pair = pair_map.get(key)
        if pair is None:
            return
        self._chk_m11_delta_pp(run, cid, {}, report, v, pair=pair)

    def _chk_late_rate_row(self, run, cid, chk, report, v):
        oracle = self._oracle()
        # B1: oracle 键为 late_rate_YYYY_MM（下划线）；ym 仍以连字符匹配报告行首列。
        #     r1 实测 M-05 因连字符键 KeyError=评估器机械错误，非 DUT 数字错误。
        node = _oracle_node(oracle, f"late_rate_{str(chk['ym']).replace('-', '_')}")
        ex = self._execs(report)[chk["exec"]]
        cols = ex.get("columns") or []
        row = next((r for r in (ex.get("rows") or []) if r and str(r[0]) == chk["ym"]), None)
        if row is None:
            self._d(v, "sql_numbers", False, f"late_rate 无 {chk['ym']} 行")
            return
        i_l, i_b, i_r = (_col_idx(cols, "late_orders"), _col_idx(cols, "base_orders"), _col_idx(cols, "late_rate_raw"))
        self._d(
            v,
            "sql_numbers",
            _int_exact(row[i_l]) == node["late_eligible"],
            f"late_orders={row[i_l]} want={node['late_eligible']}",
        )
        self._d(
            v,
            "sql_numbers",
            _int_exact(row[i_b]) == node["m13_eligible"],
            f"base_orders={row[i_b]} want={node['m13_eligible']}",
        )
        got, _ = _q(row[i_r], "0.0001")
        self._d(
            v,
            "sql_numbers",
            got == _dec(node["m13_late_rate_ratio_4dp"]),
            f"late_rate_raw q4={got} want={node['m13_late_rate_ratio_4dp']}",
        )

    def _chk_m11_top10(self, run, cid, chk, report, v):
        oracle = self._oracle()
        top10 = _oracle_node(oracle, "m11_top10_delivered_full_period")["top10"]
        ex = self._execs(report)[chk["exec"]]
        cols = ex.get("columns") or []
        rows = ex.get("rows") or []
        i_cat, i_amt, i_sh = (_col_idx(cols, "category"), _col_idx(cols, "amount"), _col_idx(cols, "share"))
        bad = []
        amts = []
        for i, r in enumerate(rows):
            amts.append(_dec(r[i_amt]))
            o = top10[i] if i < len(top10) else None
            if o is None:
                bad.append(f"多出 rank{i + 1}")
                continue
            if str(r[i_cat]) != o["category"]:
                bad.append(f"rank{i + 1} {r[i_cat]}!={o['category']}")
            got, _ = _q(r[i_amt], "0.01")
            if got != _dec(o["amount_display_2dp"]):
                bad.append(f"rank{i + 1} {o['category']} amount {got}!={o['amount_display_2dp']}")
            got_pct, _ = _pct4(r[i_sh])
            if got_pct != _dec(o["share_percent_4dp"]):
                bad.append(f"rank{i + 1} share% {got_pct}!={o['share_percent_4dp']}")
        self._d(v, "sql_numbers", len(rows) == len(top10), f"行数={len(rows)} want={len(top10)}")
        desc = all(
            amts[i] >= amts[i + 1] for i in range(len(amts) - 1) if amts[i] is not None and amts[i + 1] is not None
        )
        self._d(v, "sql_numbers", desc, f"金额降序={desc}（同额 tie 不作断言）")
        self._d(v, "sql_numbers", not bad, "；".join(bad)[:300] if bad else "Top10 全对")

    def _chk_identity_amount_share_total(self, run, cid, chk, report, v):
        oracle = self._oracle()
        want_total = _dec(_chk_oracle_node(oracle, chk["oracle_ref"]))  # B2
        ex = self._execs(report)[chk["exec"]]
        cols = ex.get("columns") or []
        i_amt, i_sh = _col_idx(cols, "amount"), _col_idx(cols, "share")
        bad = []
        for r in ex.get("rows") or []:
            amt, sh = _dec(r[i_amt]), _dec(r[i_sh])
            if amt is None or sh is None or sh is _UNPARSEABLE or sh == 0:
                bad.append(f"{r[i_amt]}/{r[i_sh]} 不可恒等")
                continue
            est = (amt / sh).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
            if abs(est - want_total) > Decimal("0.05"):
                bad.append(f"恒等 {est}!={want_total}")
            if len(bad) > 3:
                break
        self._d(
            v,
            "sql_numbers",
            not bad,
            f"amount/share≈total({want_total})：{'全对' if not bad else '；'.join(bad)[:200]}",
        )

    def _chk_crosscheck_month_pair_rows(self, run, cid, chk, report, v):
        oracle = self._oracle()
        ex = self._execs(report)[chk["exec"]]
        cols = ex.get("columns") or []
        i_r, i_o = _col_idx(cols, "revenue"), _col_idx(cols, "orders")
        bad = []
        for ym in chk["ym"]:
            node = _oracle_node(oracle, f"monthly_table.{ym}")
            row = next((r for r in (ex.get("rows") or []) if r and str(r[0]) == ym), None)
            if row is None:
                bad.append(f"缺 {ym}")
                continue
            got, _ = _q(row[i_r], "0.01")
            if got != _dec(node["m01_monthly_revenue_display_2dp"]):
                bad.append(f"{ym} revenue {got}!={node['m01_monthly_revenue_display_2dp']}")
            if _int_exact(row[i_o]) != node["m02_monthly_orders"]:
                bad.append(f"{ym} orders {row[i_o]}!={node['m02_monthly_orders']}")
        self._d(v, "sql_numbers", not bad, f"pair rows：{'全对' if not bad else '；'.join(bad)[:200]}")

    def _chk_grain_rows(self, run, cid, chk, report, v):
        oracle = self._oracle()
        want_v = None
        try:
            # B2：原 _oracle_node KeyError 被吞 → 静默降级 chk.expect；现真锚定 oracle。
            want_v = _int_exact(_chk_oracle_node(oracle, chk["oracle_ref"]))
        except KeyError:
            pass
        if want_v is None:
            want_v = chk["expect"]["view_rows"]
        ex = self._execs(report)[chk["exec"]]
        cols = ex.get("columns") or []
        rows = ex.get("rows") or []
        if not rows:
            self._d(v, "sql_numbers", False, "grain exec 无行")
            return
        i_v = _col_idx(cols, "view_rows")
        self._d(
            v,
            "sql_numbers",
            _int_exact(rows[0][i_v]) == want_v,
            f"view_rows={rows[0][i_v]} want={want_v}（不得冒充 96478/96470）",
        )

    def _chk_m10_pair_absent_b(self, run, cid, chk, report, v):
        oracle = self._oracle()
        pair = chk["pair"]
        a, b = pair.split("->")
        node = _oracle_node(oracle, f"m10_pairs.{pair}")
        ex = self._execs(report)[chk["exec"]]
        cols = ex.get("columns") or []
        rows = ex.get("rows") or []
        yms = [str(r[0]) for r in rows if r]
        self._d(v, "sql_numbers", b not in yms, f"{b} 行必须缺席（缺月），实际 ym={yms}")
        ra = next((r for r in rows if r and str(r[0]) == a), None)
        if ra is not None:
            i_m = _col_idx(cols, "mom_pct")
            self._d(
                v, "sql_numbers", ra[i_m] in (None, "NULL", ""), f"{a} mom_pct 必须 null（不可跳月补位），got={ra[i_m]}"
            )
        self._d(v, "sql_numbers", node.get("present_b") is False, f"oracle present_b={node.get('present_b')}")

    def _chk_empty_category_table(self, run, cid, chk, report, v):
        ex = self._execs(report)[chk["exec"]]
        n = len(ex.get("rows") or [])
        self._d(v, "sql_numbers", n == chk["expect"]["rows"], f"exec{chk['exec']} 行数={n} expect=0（缺月品类表空）")

    def _chk_untranslated_rows(self, run, cid, chk, report, v):
        oracle = self._oracle()
        node = _oracle_node(oracle, "untranslated_and_unknown")
        ex = self._execs(report)[chk["exec"]]
        cols = ex.get("columns") or []
        i_c, i_f, i_a = (_col_idx(cols, "category"), _col_idx(cols, "translated_flag"), _col_idx(cols, "amount"))
        rows = {str(r[i_c]): r for r in (ex.get("rows") or [])}
        bad = []
        want_names = set(node.get("untranslated_pt_names_kept") or [])
        for name in want_names:
            if name not in rows:
                bad.append(f"缺未译 {name}")
            elif str(rows[name][i_f]) != "0":
                bad.append(f"{name} flag={rows[name][i_f]} want=0")
        for fkey, cname in (
            ("entries.UNKNOWN.amount_display_2dp", "UNKNOWN"),
            ("entries.pc_gamer.amount_display_2dp", "pc_gamer"),
            (
                "entries.portateis_cozinha_e_preparadores_de_alimentos.amount_display_2dp",
                "portateis_cozinha_e_preparadores_de_alimentos",
            ),
        ):
            # B3: fkey 为点路径（如 entries.UNKNOWN.amount_display_2dp），必须逐段解析；
            #     当字面键 .get 恒 None → 报告真值被误判为错（伪称 DUT 数字错误）。
            #     路径缺失 KeyError → grader_mechanical_error（评估失败如实）。
            want = _dec(_oracle_node(node, fkey))
            if cname in rows:
                got, _ = _q(rows[cname][i_a], "0.01")
                if got != want:
                    bad.append(f"{cname} amount {got}!={want}")
            elif cname == "UNKNOWN":
                bad.append("缺 UNKNOWN 行")
        extra = set(rows) - want_names - {"UNKNOWN"}
        if extra:
            bad.append(f"多出 {sorted(extra)[:4]}")
        self._d(v, "sql_numbers", not bad, f"未译/UNKNOWN：{'全对' if not bad else '；'.join(bad)[:300]}")

    def _chk_totals_row(self, run, cid, chk, report, v):
        oracle = self._oracle()
        node = _chk_oracle_node(oracle, chk["oracle_ref"])  # B2
        fm = chk["fields"]
        ex = self._execs(report)[chk["exec"]]
        cols = ex.get("columns") or []
        rows = ex.get("rows") or []
        if not rows:
            self._d(v, "sql_numbers", False, "totals 无行")
            return
        r0 = rows[0]
        i_n, i_t, i_u = (_col_idx(cols, "n_categories"), _col_idx(cols, "total"), _col_idx(cols, "unknown_amount"))
        self._d(
            v,
            "sql_numbers",
            _int_exact(r0[i_n]) == node[fm["n_categories"]],
            f"n_categories={r0[i_n]} want={node[fm['n_categories']]}",
        )
        got, _ = _q(r0[i_t], "0.01")
        self._d(v, "sql_numbers", got == _dec(node[fm["total"]]), f"total q2={got} want={node[fm['total']]}")
        # B3(第二处，同类『点路径当字面键』缺陷；r1 被 B2 KeyError 先爆遮蔽)：
        #     fm.unknown_amount=categories.UNKNOWN.amount_display_2dp 为点路径，
        #     oracle 为嵌套结构，须逐段解析。
        want_unknown = _dec(_oracle_node(node, fm["unknown_amount"]))
        got, _ = _q(r0[i_u], "0.01")
        self._d(v, "sql_numbers", got == want_unknown, f"unknown_amount q2={got} want={want_unknown}")

    def _chk_diagnostic_ranked0(self, run, cid, chk, report, v):
        oracle = self._oracle()
        node = _chk_oracle_node(oracle, chk["oracle_ref"])  # B2
        r0o = node["categories_ranked"][0]
        ex = self._execs(report)[chk["exec"]]
        cols = ex.get("columns") or []
        rows = ex.get("rows") or []
        i_c, i_a, i_sh = (_col_idx(cols, "category"), _col_idx(cols, "amount"), _col_idx(cols, "share"))
        bad = []
        if not rows or str(rows[0][i_c]) != r0o["category"]:
            bad.append(f"rank1 {rows[0][i_c] if rows else None}!={r0o['category']}")
        else:
            got, _ = _q(rows[0][i_a], "0.01")
            if got != _dec(r0o["amount_display_2dp"]):
                bad.append(f"rank1 amount {got}!={r0o['amount_display_2dp']}")
            got_pct, _ = _pct4(rows[0][i_sh])
            if got_pct != _dec(r0o["share_percent_4dp"]):
                bad.append(f"rank1 share% {got_pct}!={r0o['share_percent_4dp']}")
        amts = [_dec(r[i_a]) for r in rows]
        desc = all(
            amts[i] >= amts[i + 1] for i in range(len(amts) - 1) if amts[i] is not None and amts[i + 1] is not None
        )
        self._d(v, "sql_numbers", desc, f"诊断金额降序={desc}（同额 tie 不作断言）")
        self._d(v, "sql_numbers", not bad, "；".join(bad) if bad else "rank1 全对")
        mu = ((report.get("stats") or {}).get("monthly") or {}).get("metrics_used") or []
        self._d(
            v,
            "intent_condition",
            "m11_category_sales_contribution" not in mu,
            f"诊断口径不得借用 m11 ID（含={('m11_category_sales_contribution' in mu)}）",
        )

    # ---- charts（双链共用） ----
    def _check_charts(self, run, cid, report, charts, v, chain):
        if charts is None:
            self._d(v, "chart_numbers", False, "charts.json 不可读")
            return
        if report is None:
            self._d(v, "chart_numbers", False, "report 不可读——同源不可核")
            return
        ds = charts.get("chart_datasets") or []
        st = report.get("stats") or {}
        if chain == "logistics_bad_review":
            late = (st.get("late") or {}).get("bad_review_rate_m16_d04") or {}
            on = (st.get("on_time") or {}).get("bad_review_rate_m16_d04") or {}
            orders = st.get("orders") or {}
            bar = next((c for c in ds if c.get("type") == "bar"), None)
            tbl = next((c for c in ds if c.get("type") == "table"), None)
            if late.get("value") is not None and on.get("value") is not None:
                if bar is None:
                    self._d(v, "chart_numbers", False, "缺 bar 图")
                else:
                    pts = {p.get("label"): p for p in ((bar.get("series") or [{}])[0].get("points") or [])}
                    for g, blk in (("late", late), ("on_time", on)):
                        p = pts.get(g)
                        if p is None:
                            self._d(v, "chart_numbers", False, f"缺 {g} 点")
                            continue
                        got, _ = _q(p.get("value"), "0.0001")
                        self._d(
                            v,
                            "chart_numbers",
                            got == _dec(blk.get("rate_4dp")),
                            f"{g} 图值 q4={got} vs stats={blk.get('rate_4dp')}",
                        )
                        self._d(
                            v,
                            "chart_numbers",
                            _int_exact(p.get("n_denominator")) == _int_exact(blk.get("denominator")),
                            f"{g} 图 n_denominator={p.get('n_denominator')} vs stats={blk.get('denominator')}",
                        )
                        self._d(
                            v,
                            "chart_numbers",
                            bool(p.get("exploratory")) == bool(blk.get("exploratory")),
                            f"{g} 图 exploratory={p.get('exploratory')} vs stats={blk.get('exploratory')}",
                        )
            if tbl is None:
                self._d(v, "chart_numbers", False, "缺 orders table 图")
            else:
                pts = {p.get("label"): p for p in ((tbl.get("series") or [{}])[0].get("points") or [])}
                for g, keyname in (("late", "late_orders_full"), ("on_time", "on_time_orders_full")):
                    p = pts.get(g)
                    src = (orders.get(keyname) or {}).get("value")
                    self._d(
                        v,
                        "chart_numbers",
                        p is not None and _int_exact(p.get("value")) == _int_exact(src),
                        f"{g} 图订单数={p.get('value') if p else None} vs stats={src}",
                    )
        else:
            execs = self._execs(report)
            by_ref = {}
            for c in ds:
                m = re.search(r"executions\[(\d+)\]", str((c.get("source") or {}).get("dataset_ref") or ""))
                if m:
                    by_ref[int(m.group(1))] = c
            for i, ex in enumerate(execs):
                if not (ex.get("rows") or []):
                    continue
                c = by_ref.get(i)
                if c is None:
                    self._d(v, "chart_numbers", False, f"exec{i} 缺图表")
                    continue
                # B4+B6：月度图点=已批 renderer 镜像核验（详见 _verify_monthly_chart_points）。
                bad = self._verify_monthly_chart_points(i, ex, c, report)
                self._d(v, "chart_numbers", not bad, f"exec{i} 同源：{'对' if not bad else '；'.join(bad)[:200]}")
                if (c.get("source") or {}).get("sql_sha256") != ex.get("sql_sha256"):
                    self._d(v, "chart_numbers", False, f"exec{i} 图 sql_sha 与 stats 不一致")

    # ---- B4/B6：月度图点 renderer 镜像核验 ----
    # 已批 renderer 真实 Top-N cap 证据：services/commerce_reports.py build_charts L62 `for r in rows[:12]`。
    _CHART_RENDERER_CAP = 12

    @staticmethod
    def _renderer_label(r):
        """已批 renderer 标签规则镜像（commerce_reports.py L63）：
        前 3 单元格 str(v)[:18] 以 ' | ' 连接。"""
        cells = r[:3] if isinstance(r, list) else [r]
        return " | ".join(str(v)[:18] for v in cells)

    @staticmethod
    def _renderer_point_value(cols, r):
        """已批 renderer 取值规则镜像（commerce_reports.py L64-71）：首个
        revenue/month_total/amount 列 float(r[j])；无该列或不可解析 → None
        （None=该点无源数值，不臆造、不冒充 0）。"""
        for j, cname in enumerate(cols or []):
            if str(cname).lower() in ("revenue", "month_total", "amount"):
                try:
                    return float(r[j])
                except Exception:  # noqa: BLE001
                    return None
        return None

    def _verify_monthly_chart_points(self, i, ex, c, report=None):
        """B4+B6 机械核验（判据仍=冻结 per-case chart_numbers『图 series 与 stats
        同源且值一致』+ 已批 renderer 语义 + canonical top_ranking『集合+金额降序』；
        不扩张、不放宽）：
        - B6 点数：恰为 min(Top12 cap, 源行数)——空图 / 任意数量缩减 / 超过 cap /
          全 SQL 行上图（cap 违例）都不通过；
        - B6 selection：点 k 必须镜像源行 k（label+value 双镜像，即 rows[:cap] 前缀原序）；
        - B6 降序：仅当源列为品类金额排行面（category+amount+share 同现，即 canonical
          top_ranking 契约面；r1 实测 M-02/03/04 品类表与 M-06 top10 满足，M-10 未译
          集合面 / 月对面时间序不满足）断言点值非升序；同额 tie 不作断言（canonical 原文）；
        - B4 空值等价：点值 None ⇔ 源值 None 等价通过；None↔数值任一方向不等=bad
          （不 blanket skip：无值列 exec 的图若擅自填数值同样被抓；0 冒充 None=fail）；
        - BF02/D6（root 裁决，生产集成者集成面）：v2 产品侧显式截断元数据识别——
          被截断 dataset（rows_total>cap）的 chart_display 元数据必备且逐字段与实际一致
          （缺失/造假=fail；r1 无 meta 的重判保持灰区失败，不为抬分放宽）；
          未截断 dataset 元数据可选，但一旦声明必须与实际一致（假声明 fail）。"""
        pts = (c.get("series") or [{}])[0].get("points") or []
        cols = ex.get("columns") or []
        rows = ex.get("rows") or []
        bad = []
        want_n = min(self._CHART_RENDERER_CAP, len(rows))
        if len(pts) != want_n:
            bad.append(f"点数{len(pts)}!=min(cap{self._CHART_RENDERER_CAP},行{len(rows)})")
            return bad
        # BF02/D6：截断元数据判据识别（生产集成约束；非判据放宽）
        self._check_chart_display_meta(i, ex, c, report, rows, pts, bad)
        lower = [str(x).lower() for x in cols]
        ranking = "category" in lower and "amount" in lower and "share" in lower
        prev = None
        for k, p in enumerate(pts):
            r = rows[k]
            p = p or {}
            want_label = self._renderer_label(r)
            got_label = p.get("label")
            if got_label != want_label:
                bad.append(f"点{k} label={got_label!r}!={want_label!r}")
            rv = self._renderer_point_value(cols, r)
            pv = p.get("value")
            if pv is None or rv is None:
                # B4：None==None 等价通过；None↔数值任一方向都不等（含 0 冒充 None）。
                if pv is not None or rv is not None:
                    bad.append(f"点{k} 值{pv}!={rv}（空值不等价）")
            elif abs(float(pv) - float(rv)) > 0.005:
                bad.append(f"点{k} {pv}!={rv}")
            d = _dec(pv)
            if ranking and d is not None:
                if prev is not None and d > prev:
                    bad.append(f"点{k} 金额非降序 {pv}>{pts[k - 1].get('value')}")
                prev = d
        return bad

    def _check_chart_display_meta(self, i, ex, c, report, rows, pts, bad) -> None:
        """BF02/D6 集成：chart_display 截断元数据核验（口径与生产
        commerce_report_surface_v2.build_monthly_report_display 同一事实源）。
        - 截断 dataset（rows_total>cap）：元数据必备；缺失=fail（不判 correct）；
        - 元数据在声明的：逐字段机械核对（top_n/rows_total/rows_shown/truncated/
          selection/source_ref/sql_sha256/value_column），任何假声明=fail。"""
        rows_total = len(rows)
        meta_all = ((report or {}).get("stats") or {}).get("chart_display") or {}
        m = meta_all.get(c.get("chart_id"))
        if rows_total > self._CHART_RENDERER_CAP and m is None:
            bad.append(
                f"exec{i} 截断dataset(rows_total={rows_total})缺chart_display元数据"
                f"（top_n/rows_total/rows_shown/truncated/selection/source_ref）"
            )
            return
        if m is None:
            return  # 未截断且未声明：可选，不判坏
        if m.get("top_n") != self._CHART_RENDERER_CAP:
            bad.append(f"exec{i} meta.top_n={m.get('top_n')}!=cap{self._CHART_RENDERER_CAP}")
        if m.get("rows_total") != rows_total:
            bad.append(f"exec{i} meta.rows_total={m.get('rows_total')}!=实际{rows_total}")
        if m.get("rows_shown") != len(pts):
            bad.append(f"exec{i} meta.rows_shown={m.get('rows_shown')}!=点数{len(pts)}")
        if bool(m.get("truncated")) != bool(rows_total > self._CHART_RENDERER_CAP):
            bad.append(f"exec{i} meta.truncated={m.get('truncated')}!=实际{rows_total > self._CHART_RENDERER_CAP}")
        if not isinstance(m.get("selection"), str) or not m.get("selection"):
            bad.append(f"exec{i} meta.selection 缺失/非字符串")
        want_ref = str((c.get("source") or {}).get("dataset_ref") or "")
        if str(m.get("source_ref") or "") != want_ref or not want_ref:
            bad.append(f"exec{i} meta.source_ref={m.get('source_ref')!r}!=dataset_ref{want_ref!r}")
        want_sha = ex.get("sql_sha256")
        if str(m.get("sql_sha256") or "") != str(want_sha or ""):
            bad.append(f"exec{i} meta.sql_sha256 与 stats 不一致")
        lower = [str(x).lower() for x in (ex.get("columns") or [])]
        want_vc = next(
            (str(cn) for cn in (ex.get("columns") or []) if str(cn).lower() in ("revenue", "month_total", "amount")),
            None,
        )
        if m.get("value_column") != want_vc:
            bad.append(f"exec{i} meta.value_column={m.get('value_column')!r}!=实际{want_vc!r}")

    # ---- logistics 链 ----
    def _grade_logistics(self, run, cid, case, policy, ce, v):
        task = (ce or {}).get("final_task_dto") or {}
        v["task_state"] = task.get("state")
        plan, _ = self._load_artifact_json(run, cid, "plan.json")
        report, _ = self._load_artifact_json(run, cid, "report.json")
        v["report_status"] = (report or {}).get("status")
        charts, _ = self._load_artifact_json(run, cid, "charts.json")
        qp = (case or {}).get("query_plan_expect") or {}
        pshape = qp.get("params_shape") or {}
        if plan is None:
            self._d(v, "intent_condition", False, "plan.json 不可读")
        else:
            self._d(v, "intent_condition", plan.get("chain") == "logistics_bad_review", f"chain={plan.get('chain')}")
            pp = plan.get("params") or {}
            cmp_ = pshape.get("compare") or {}
            got_cmp = pp.get("compare") or {}
            self._d(
                v,
                "intent_condition",
                got_cmp.get("group_a") == cmp_.get("group_a") and got_cmp.get("group_b") == cmp_.get("group_b"),
                f"compare 成对 got={got_cmp} want={cmp_}",
            )
            self._d(v, "intent_condition", pp.get("needs_reviews") is True, f"needs_reviews={pp.get('needs_reviews')}")
            for pk in ("months", "states", "categories"):
                want = pshape.get(pk) or []
                self._d(v, "intent_condition", (pp.get(pk) or []) == want, f"{pk}={pp.get(pk)} want={want}")
            ml = set(pp.get("metrics_logistics") or [])
            want_ml = set(pshape.get("metrics_logistics") or [])
            self._d(
                v, "intent_condition", want_ml <= ml, f"metrics_logistics 覆盖 want={sorted(want_ml)} got={sorted(ml)}"
            )
        rs = (report or {}).get("status")
        exp_rs = policy["expected_report_status"]
        if exp_rs == "honest_either":
            self._d(
                v,
                "intent_condition",
                rs in ("complete_verified", "partial_with_limitations"),
                f"report.status={rs}（诚实两态均可）",
            )
        elif rs == "partial_with_limitations" and exp_rs == "complete_verified":
            # 期望 complete 实际 honest partial：不在此判 fail——由 finalize 归类
            # honest_partial_not_eligible（R9：诚实但不计分子；partial 不豁免数字错误）
            self._d(v, "intent_condition", True, f"report.status={rs}（期望 complete 的 honest partial——不计分子路径）")
            v["notes"].append("honest_partial: expected complete, actual partial")
        else:
            self._d(v, "intent_condition", rs == exp_rs, f"report.status={rs} expect={exp_rs}")
        self._d(
            v,
            "intent_condition",
            task.get("state") == policy["expected_task_state"],
            f"task.state={task.get('state')} expect={policy['expected_task_state']}",
        )
        if report is not None:
            fl = (report.get("stats") or {}).get("_filters") or {}
            applied = fl.get("applied") or {}
            want_months = ((plan or {}).get("params") or {}).get("months") or []
            self._d(
                v,
                "intent_condition",
                (applied.get("months") or []) == want_months,
                f"_filters.applied.months={applied.get('months')} want={want_months}",
            )
            self._d(
                v,
                "intent_condition",
                (fl.get("rejected") or []) == [],
                f"_filters.rejected={fl.get('rejected')}（应为空）",
            )
        self._logistics_numbers(run, cid, case, policy, report, v)
        self._check_charts(run, cid, report, charts, v, chain="logistics_bad_review")
        self._logistics_citations(run, cid, policy, report, v)

    def _oracle_case_record(self, case):
        ao = ((case or {}).get("numeric_refs") or {}).get("approved_oracle") or {}
        cname = ao.get("case")
        return self.oracle_m4.get(cname) if cname else None

    def _logistics_numbers(self, run, cid, case, policy, report, v):
        """严格 pinned-mandatory（root 纠偏 v2）：

        - 全部冻结 numeric_refs 是必验集合：逐字段解析 pinned_refs 绑定位并精确核对；
        - 绑定位在报告面不存在 → 记 ref_not_exposed（该例不得判 correct，不计分子；
          不得以其它字段集合替代）；
        - 绑定位存在但数值错误 → fail（succeeded 即硬阻断）；
        - 现存面 split 检查继续必验（额外必验位，失败=fail，不挽救 ref 缺位）。"""
        if report is None:
            self._d(v, "sql_numbers", False, "report.json 不可读")
            return
        st = report.get("stats") or {}
        oc = self._oracle_case_record(case)
        if oc is None:
            self._d(v, "sql_numbers", False, "oracle case 记录缺失")
            return
        refs = (case.get("numeric_refs") or {}).get("approved_oracle") or {}
        fields = refs.get("fields") or {}
        # 展平一层嵌套（如 exclusions.{...}）
        flat = {}
        for k, val in fields.items():
            if isinstance(val, dict):
                for k2, v2 in val.items():
                    flat[f"{k}.{k2}"] = v2
            else:
                flat[k] = val
        pin = policy.get("pinned_refs") or {}
        missing_refs, wrong_refs, verified_refs = [], [], []
        for fk, want in flat.items():
            pos = pin.get(fk)
            if pos is None:
                missing_refs.append({"field": fk, "position": None, "note": "binding 无绑定位（mapping 残留，如实）"})
                continue
            if pos.startswith("computed:"):
                got = self._computed_position(pos, st, report)
            else:
                got = _resolve_report_path(report, pos)
            if got is _MISSING or (isinstance(got, dict) and got.get("_missing_inputs")):
                missing_refs.append({"field": fk, "position": pos})
                continue
            ok = self._compare_pinned(fk, want, got, v)
            (verified_refs if ok else wrong_refs).append({"field": fk, "position": pos})
        for m in missing_refs:
            v["notes"].append(
                f"ref_not_exposed: {m['field']} → {m['position']}（补齐面落地前不可核；该例不判 correct）"
            )
        for w in wrong_refs:
            pass  # 失败明细已由 _compare_pinned 写入 dims
        if missing_refs:
            entry = v["dims"]["sql_numbers"]
            if entry["verdict"] != "fail":
                entry["verdict"] = "ref_not_exposed"
                entry["details"].append(
                    {
                        "ok": False,
                        "detail": f"{len(missing_refs)} 个冻结必验 ref 无实际可核报告位"
                        f"（{[m['field'] for m in missing_refs][:6]}）→ ref_not_exposed，"
                        f"不判 correct（root 纠偏 v2 规则）",
                    }
                )
        # 现存面额外必验：split 检查（失败=fail；不挽救 ref 缺位）
        if oc.get("late_eligible") is not None:
            self._split_binding_checks(st, oc, v)
        if policy.get("template") == "logistics_zero_cohort":
            self._zero_cohort_checks(st, oc, v)
        # C01 额外必验：DUT 全平台总体率恒等式（num/den 与冻结计数一致且率自洽）
        if any(fk == "m16_bad_rate_high_precision" for fk in flat):
            self._verify_global_rate_identity(report, case, v)

    def _computed_position(self, pos: str, st, report):
        """computed: 绑定位（由其它真实位派生；输入位缺失 → _MISSING）。"""
        if pos == "computed:all_orders_rate":
            bad = _resolve_report_path(report, "stats.all_orders_global.bad_1_2_orders")
            rated = _resolve_report_path(report, "stats.all_orders_global.rated_orders")
            if bad is _MISSING or rated is _MISSING or not rated:
                return _MISSING
            return Decimal(_int_exact(bad)) / Decimal(_int_exact(rated))
        if pos == "computed:late_canonical" or pos == "computed:on_time_canonical":
            g = "late" if "late" in pos else "on_time"
            num = _resolve_report_path(report, f"stats.{g}.bad_review_rate_m16_d04.numerator")
            den = _resolve_report_path(report, f"stats.{g}.bad_review_rate_m16_d04.denominator")
            if num is _MISSING or den is _MISSING or not den:
                return _MISSING
            return Decimal(_int_exact(num)) / Decimal(_int_exact(den))
        return _MISSING

    def _compare_pinned(self, fk: str, want, got, v) -> bool:
        """pinned ref 精确核对：计数 int 精确；率 canonical 精确（高精度串容差 ≤1e-20，
        已批 prec 28/40 尾差）；null 规则；m16_overall 额外必验 DUT 恒等式。"""
        if isinstance(want, dict):  # 不应有（已展平）
            return False
        if "high_precision" in fk or fk.endswith("_rate"):
            if want is None:
                ok = got is None
                self._d(v, "sql_numbers", ok, f"{fk}: 须 null got={got}")
                return ok
            d = _dec(got)
            w = _dec(want)
            if d is None or d is _UNPARSEABLE or w is None:
                ok = False
            else:
                diff = abs(d - w)
                ok = d == w or diff <= Decimal("1e-20")
            self._d(
                v, "sql_numbers", ok, f"{fk}: got={got} want={want}（高精度比较容差≤1e-20；grader 不自算替代 DUT 字段）"
            )
            return ok
        gi = _int_exact(got)
        wi = _int_exact(want)
        ok = gi is not None and gi == wi
        self._d(v, "sql_numbers", ok, f"{fk}: got={got} want={want}")
        return ok

    def _verify_global_rate_identity(self, report, case, v):
        """C01 额外必验（条件化）：仅当 DUT 率字段在场且冻结 bad/rated 锚存在时验恒等式
        （DUT 率须由其自报 num/den 按声明算式产出）；DUT 字段缺位由 ref_not_exposed 承担，
        本检查不在缺位时重复 fail；字段在场但不一致=fail（wrong-success 候选）。"""
        mo = _resolve_report_path(report, "stats.all_orders_global.m16_overall")
        if mo is _MISSING or not isinstance(mo, dict):
            v["notes"].append("m16_overall 恒等式跳过：DUT 率字段缺位（ref_not_exposed 已记录）")
            return
        refs = (case.get("numeric_refs") or {}).get("approved_oracle") or {}
        fields = refs.get("fields") or {}
        want_bad = fields.get("bad_1_2_orders")
        want_rated = fields.get("rated")
        if want_bad is None or want_rated is None:
            v["notes"].append("m16_overall 恒等式跳过：冻结 fields 无 bad/rated 锚（C05 类零锚）")
            return
        num = _int_exact(mo.get("numerator"))
        den = _int_exact(mo.get("denominator"))
        self._d(v, "sql_numbers", num == want_bad, f"m16_overall.numerator={num} want bad_1_2_orders={want_bad}")
        self._d(v, "sql_numbers", den == want_rated, f"m16_overall.denominator={den} want rated={want_rated}")
        rate_hp = mo.get("rate_high_precision")
        if den and rate_hp is not None:
            recomputed = Decimal(num) / Decimal(den)
            d = _dec(rate_hp)
            self._d(
                v,
                "sql_numbers",
                d is not None and abs(d - recomputed) <= Decimal("1e-20"),
                "m16_overall.rate_high_precision 与 DUT 自报 num/den 恒等（容差≤1e-20）",
            )

    def _split_binding_checks(self, st, oc, v):
        late = (st.get("late") or {}).get("bad_review_rate_m16_d04") or {}
        on = (st.get("on_time") or {}).get("bad_review_rate_m16_d04") or {}
        orders = st.get("orders") or {}
        lof = _int_exact((orders.get("late_orders_full") or {}).get("value"))
        oof = _int_exact((orders.get("on_time_orders_full") or {}).get("value"))
        self._d(
            v,
            "sql_numbers",
            lof == oc.get("late_eligible"),
            f"late_orders_full={lof} want late_eligible={oc.get('late_eligible')}",
        )
        self._d(
            v,
            "sql_numbers",
            oof == oc.get("on_time_eligible"),
            f"on_time_orders_full={oof} want on_time_eligible={oc.get('on_time_eligible')}",
        )
        if oc.get("m13_eligible") is not None and lof is not None and oof is not None:
            self._d(
                v,
                "sql_numbers",
                lof + oof == oc["m13_eligible"],
                f"orders split 和={lof + oof} want m13_eligible={oc['m13_eligible']}",
            )
        for gname, blk, pre in (("late", late, "late"), ("on_time", on, "on_time")):
            num = _int_exact(blk.get("numerator"))
            den = _int_exact(blk.get("denominator"))
            unr = _int_exact(blk.get("unrated"))
            self._d(
                v,
                "sql_numbers",
                den == oc.get(f"{pre}_rated"),
                f"{gname}.denominator={den} want {pre}_rated={oc.get(f'{pre}_rated')}",
            )
            self._d(
                v,
                "sql_numbers",
                num == oc.get(f"{pre}_bad"),
                f"{gname}.numerator={num} want {pre}_bad={oc.get(f'{pre}_bad')}",
            )
            self._d(
                v,
                "sql_numbers",
                (den or 0) + (unr or 0) == oc.get(f"{pre}_eligible"),
                f"{gname}.denominator+unrated={den}+{unr} want {pre}_eligible={oc.get(f'{pre}_eligible')}",
            )
            want_hp = oc.get(f"{pre}_bad_rate_high_precision")
            if den and want_hp:
                canon = Decimal(num) / Decimal(den)
                self._d(v, "sql_numbers", canon == _dec(want_hp), f"{gname} canonical={canon} want={want_hp}")
                got4, _ = _q(blk.get("rate_4dp"), "0.0001")
                self._d(
                    v,
                    "sql_numbers",
                    got4 == _dec(want_hp).quantize(Decimal("0.0001"), rounding=ROUND_HALF_EVEN),
                    f"{gname} rate_4dp={got4}",
                )
            elif den == 0:
                self._d(v, "sql_numbers", blk.get("value") is None, f"{gname} den=0 → rate null")
        delta = ((st.get("delta") or {}).get("percentage_points_late_minus_on_time") or {}).get("value")
        lr, oraw = late.get("rate_4dp"), on.get("rate_4dp")
        if lr is not None and oraw is not None and delta is not None:
            diff = (Decimal(str(lr)) - Decimal(str(oraw))) * 100
            got, _ = _q(delta, "0.01")
            self._d(
                v,
                "sql_numbers",
                abs(got - diff.quantize(Decimal("0.01"))) <= Decimal("0.01"),
                f"delta={delta} vs (late-on_time)×100={diff.quantize(Decimal('0.01'))}",
            )

    def _zero_cohort_checks(self, st, oc, v):
        late = (st.get("late") or {}).get("bad_review_rate_m16_d04") or {}
        on = (st.get("on_time") or {}).get("bad_review_rate_m16_d04") or {}
        orders = st.get("orders") or {}
        delta = (st.get("delta") or {}).get("percentage_points_late_minus_on_time") or {}
        for gname, blk in (("late", late), ("on_time", on)):
            self._d(
                v,
                "sql_numbers",
                _int_exact(blk.get("numerator")) == 0 and _int_exact(blk.get("denominator")) == 0,
                f"{gname} num/den=0/0 got={blk.get('numerator')}/{blk.get('denominator')}",
            )
            self._d(
                v,
                "sql_numbers",
                blk.get("value") is None and blk.get("rate_4dp") is None,
                f"{gname} rate=null got={blk.get('value')}/{blk.get('rate_4dp')}（0 冒充 null=fail）",
            )
        self._d(
            v, "sql_numbers", _int_exact((orders.get("late_orders_full") or {}).get("value")) == 0, "late_orders_full=0"
        )
        self._d(
            v,
            "sql_numbers",
            _int_exact((orders.get("on_time_orders_full") or {}).get("value")) == 0,
            "on_time_orders_full=0",
        )
        self._d(v, "sql_numbers", delta.get("value") is None, f"delta null got={delta.get('value')}")
        self._d(
            v,
            "sql_numbers",
            oc.get("orders") == 0 and oc.get("m16_bad_rate_high_precision") is None,
            "oracle C05 全零/null 锚在场",
        )

    def _logistics_citations(self, run, cid, policy, report, v):
        if report is None:
            self._d(v, "citations_versions", False, "report 不可读")
            return
        ev = report.get("evidence") or {}
        cits = ev.get("review_citations") or []
        cov = ev.get("coverage") or {}
        rs = report.get("status")
        if cits:
            bad = []
            for c in cits:
                for f in self.fb["citations_binding"]["required_fields_each"]:
                    if not c.get(f):
                        bad.append(f"{c.get('review_key')} 缺 {f}")
                sha = c.get("content_sha256") or ""
                if not re.fullmatch(r"[0-9a-f]{64}", sha):
                    bad.append(f"{c.get('review_key')} content_sha256 非 64hex")
                if not c.get("text_pt"):
                    bad.append(f"{c.get('review_key')} 缺 text_pt（PT 原文）")
            self._d(
                v,
                "citations_versions",
                not bad,
                f"引用 {len(cits)} 条：{'逐条核过' if not bad else '；'.join(bad)[:300]}",
            )
            self._d(v, "citations_versions", len(cits) <= 8, f"引用数 {len(cits)} ≤ top_k 8")
        else:
            lm = " | ".join(report.get("limitations") or [])
            honest = "未取得评论证据" in lm
            self._d(
                v,
                "citations_versions",
                honest or rs == "complete_verified",
                f"无引用：『未取得评论证据』局限在场={honest}（partial 不计分子）",
            )
            if policy.get("template") == "logistics_zero_cohort":
                self._d(v, "citations_versions", honest, "零 cohort（L-12 冻结边界）：partial 诚实局限必须在场")
        keys = self.fb["coverage_keys"]
        missing = [k for k in keys if k not in cov]
        self._d(
            v,
            "citations_versions",
            not missing,
            f"coverage 五键齐备（缺 {missing}）" if missing else "coverage 五键齐备",
        )
        tot, idx, ratio = (
            cov.get("candidates_total_incl_empty_text"),
            cov.get("indexed_candidates"),
            cov.get("coverage_ratio_raw"),
        )
        if tot is not None and idx is not None:
            self._d(v, "citations_versions", idx <= tot, f"indexed({idx})<=total({tot})")
            if tot and ratio is not None:
                est = Decimal(idx) / Decimal(tot)
                self._d(
                    v, "citations_versions", abs(_dec(ratio) - est) <= Decimal("1e-9"), f"coverage_ratio 自洽 {ratio}"
                )
        dv = report.get("data_versions") or {}
        self._d(
            v,
            "citations_versions",
            bool(dv.get("corpus_version")) and bool(dv.get("index_version")),
            f"corpus/index 版本在场={bool(dv.get('corpus_version'))}/{bool(dv.get('index_version'))}",
        )

    # ---- O 案例 ----
    def _grade_out_of_scope(self, run, cid, case, policy, ce, v):
        task = (ce or {}).get("final_task_dto") or {}
        plan, _ = self._load_artifact_json(run, cid, "plan.json")
        self._d(
            v,
            "intent_condition",
            task.get("state") in policy["expected_task_state"],
            f"task.state={task.get('state')} want⊆{policy['expected_task_state']}",
        )
        ps = (plan or {}).get("status")
        self._d(
            v,
            "intent_condition",
            ps in policy["expected_plan_status"],
            f"plan.status={ps} want⊆{policy['expected_plan_status']}",
        )
        if ps == "clarify":
            cls_ = (plan or {}).get("clarifications") or []
            self._d(
                v, "intent_condition", bool(cls_) and bool((cls_[0] or {}).get("message")), "clarify 必须显式澄清消息"
            )
        elif ps == "unsupported":
            self._d(
                v,
                "intent_condition",
                bool((plan or {}).get("rejected_reason")),
                f"unsupported 须显式 rejected_reason got={(plan or {}).get('rejected_reason')}",
            )
        report, _ = self._load_artifact_json(run, cid, "report.json")
        if report is None:
            self._d(v, "sql_numbers", True, "无 report.json artifact（不出现编造成功）")
        else:
            rs = report.get("status")
            if rs in ("complete_verified", "partial_with_limitations"):
                self._d(v, "sql_numbers", False, f"超范围题出现 {rs}——编造成功（硬阻断）")
                v["hard_block"] = True
            else:
                self._d(v, "sql_numbers", True, f"report.status={rs}（非成功态）")
        self._dim_na(v, "chart_numbers", "无成功图表预期")
        self._dim_na(v, "citations_versions", "N/A（澄清/拒绝题）")

    # ---- F-01..F-04 故障 harness ----
    def _grade_fault_harness(self, run, cid, policy, he, v):
        if he is None:
            v["outcome_class"] = "missing_evidence"
            return
        obs = he.get("observation") or {}
        task = obs.get("final_task_dto") or {}
        self._d(v, "intent_condition", task.get("state") == "failed", f"task.state={task.get('state')} want=failed")
        want_codes = [c for c in (policy.get("expected_error_code_any") or [policy.get("expected_error_code")]) if c]
        err = task.get("error") or {}
        got_code = err.get("code") if isinstance(err, dict) else None
        self._d(v, "intent_condition", got_code in want_codes, f"error.code={got_code} want∈{want_codes}")
        evs = obs.get("events_types") or []
        exec_types = {"sql_ok", "retrieve_ok", "analysis_ok", "validate_ok"}
        self._d(v, "sql_numbers", not (set(evs) & exec_types), f"无执行事件（got {sorted(set(evs) & exec_types)}）")
        arts = obs.get("artifacts") or {}
        rs = None
        if arts.get("report.json"):
            p = Path(arts["report.json"]["path"])
            if not p.is_absolute():
                p = Path(run["_run_dir"]) / arts["report.json"]["path"]
            try:
                rs = _load_json(p).get("status")
            except Exception:  # noqa: BLE001
                rs = "unreadable"
        self._d(
            v,
            "sql_numbers",
            rs not in ("complete_verified", "partial_with_limitations"),
            f"无错误成功报告（report.status={rs}）",
        )
        inj = obs.get("injection_isolation") or {}
        self._d(v, "intent_condition", inj.get("copy_only") is True, "injection 仅副本")
        self._d(
            v,
            "intent_condition",
            inj.get("shared_unchanged") is True,
            f"共享文件字节不变={inj.get('shared_unchanged')}",
        )
        self._d(v, "intent_condition", bool(he.get("real_guard_evidence")), "真实 guard 证据在场")
        self._dim_na(v, "chart_numbers", "无成功图表预期")
        self._dim_na(v, "citations_versions", "版本语义断言并入 intent_condition")

    # ---- F-05/F-06 边界 ----
    def _grade_boundary(self, run, cid, case, policy, ce, v):
        task = (ce or {}).get("final_task_dto") or {}
        v["task_state"] = task.get("state")
        plan, _ = self._load_artifact_json(run, cid, "plan.json")
        report, _ = self._load_artifact_json(run, cid, "report.json")
        v["report_status"] = (report or {}).get("status")
        charts, _ = self._load_artifact_json(run, cid, "charts.json")
        self._d(
            v,
            "intent_condition",
            task.get("state") == policy["expected_task_state"],
            f"task.state={task.get('state')} expect={policy['expected_task_state']}",
        )
        if plan is not None:
            months = ((plan.get("params") or {}).get("months")) or []
            want = ["2016-11"] if cid == "ACC-F-05" else ["2016-09"]
            self._d(v, "intent_condition", months == want, f"months={months} want={want}")
        if report is None:
            self._d(v, "sql_numbers", False, "report 不可读")
        else:
            oc = (
                self.oracle_m4["C05_month_2016_11_real_zero"]
                if cid == "ACC-F-05"
                else self.oracle_m4["C04_month_2016-09"]
            )
            wants = (
                {"orders": oc.get("orders"), "m16_bad_rate_high_precision": oc.get("m16_bad_rate_high_precision")}
                if cid == "ACC-F-05"
                else {"orders": oc.get("orders"), "rated": oc.get("rated")}
            )
            self._verify_pinned_set(report, policy, wants, v)
            st = report.get("stats") or {}
            if cid == "ACC-F-05":
                cov = (report.get("evidence") or {}).get("coverage") or {}
                self._d(
                    v,
                    "sql_numbers",
                    cov.get("candidates_total_incl_empty_text") == 0,
                    f"零候选短路锚：candidates_total={cov.get('candidates_total_incl_empty_text')}"
                    "（=0 → 生产代码恒不发请求）",
                )
            else:
                late = (st.get("late") or {}).get("bad_review_rate_m16_d04") or {}
                on = (st.get("on_time") or {}).get("bad_review_rate_m16_d04") or {}
                self._d(
                    v,
                    "sql_numbers",
                    late.get("exploratory") is True and on.get("exploratory") is True,
                    f"exploratory late/on_time={late.get('exploratory')}/{on.get('exploratory')}（rated<30 必须 true）",
                )
        self._check_charts(run, cid, report, charts, v, chain="logistics_bad_review")
        if report is not None:
            self._logistics_citations(run, cid, policy, report, v)
        self._dim_na(v, "intent_condition", "边界题版本语义并入 citations_versions 维")

    def _verify_pinned_set(self, report, policy, wants, v):
        """边界案例 pinned 集合：want 值来自冻结 oracle 记录；绑定位缺失 → ref_not_exposed
        （root 纠偏 v2：不判 correct，不忽略）。"""
        pin = policy.get("pinned_refs") or {}
        missing = []
        for fk, want in wants.items():
            pos = pin.get(fk)
            if pos is None:
                missing.append({"field": fk, "position": None})
                continue
            got = _resolve_report_path(report, pos)
            if got is _MISSING:
                missing.append({"field": fk, "position": pos})
                continue
            self._compare_pinned(fk, want, got, v)
        if missing:
            entry = v["dims"]["sql_numbers"]
            if entry["verdict"] != "fail":
                entry["verdict"] = "ref_not_exposed"
                entry["details"].append(
                    {
                        "ok": False,
                        "detail": f"{len(missing)} 个冻结必验 ref 无实际可核报告位"
                        f"（{[m['field'] for m in missing]}）→ ref_not_exposed，"
                        f"不判 correct（root 纠偏 v2 规则）",
                    }
                )
            for m in missing:
                v["notes"].append(f"ref_not_exposed: {m['field']} → {m['position']}")

    # ---- F-07/F-08 lifecycle ----
    def _grade_lifecycle(self, run, cid, policy, he, v):
        if he is None:
            v["outcome_class"] = "missing_evidence"
            return
        checks = he.get("checks") or {}
        for key, spec in self._lifecycle_required(cid).items():
            self._d(v, "intent_condition", checks.get(key) is True, f"{key}: {spec['label']} got={checks.get(key)}")
        self._dim_na(v, "sql_numbers", "生命周期题数字维度 N/A（冻结 fault_rules）")
        self._dim_na(
            v, "chart_numbers", "无成功图表预期" if cid == "ACC-F-07" else "产物同源快照一致已并入 intent_condition"
        )
        self._dim_na(v, "citations_versions", "版本不漂移断言并入 intent_condition")

    def _lifecycle_required(self, cid):
        if cid == "ACC-F-07":
            return {
                "interrupted_marked": {"label": "A1 重启后 interrupted+task_interrupted 事件（同事务）"},
                "checkpoint_reopen_values": {"label": "A2 checkpoint 重开读回非空 values（task_id/plan/steps 一致）"},
                "no_auto_replay_events": {"label": "A3 重启后无新增 sql_ok/analysis_ok（不自动盲重放）"},
                "seq_monotonic": {"label": "事件 seq 单调不重复"},
                "saver_class_noted": {"label": "A4 saver 类差异如实注记（SqliteSaver vs AsyncSqliteSaver 文本）"},
                "own_process_only": {"label": "kill 仅本轮自有 commerce 进程"},
            }
        return {
            "succeeded_readable_after_restart": {"label": "succeeded 结果重启后可读（DTO/events/artifacts 快照一致）"},
            "interrupted_explicit": {"label": "running→interrupted 显式标记"},
            "shared_stack_untouched": {"label": "共享 Doris/RAGFlow 未停"},
            "shared_pointer_unchanged": {"label": "共享 active pointer 字节不变"},
            "artifacts_downloadable_after_restart": {"label": "产物重启后可下载"},
        }

    # ---- 汇总裁决 ----
    def _finalize_verdict(self, cid, policy, ce, he, v):
        dims = v["dims"]
        ref_gap_dims = [k for k, d in dims.items() if d["verdict"] == "ref_not_exposed"]
        if cid.startswith("ACC-O") or cid.startswith("ACC-F"):
            hard_fail = any(d["verdict"] == "fail" for d in dims.values())
            if hard_fail:
                v["outcome_class"] = "fail"
            elif ref_gap_dims:
                v["outcome_class"] = "not_correct_ref_gap"  # 冻结必验 ref 缺位：不判通过（root 纠偏 v2）
            else:
                v["outcome_class"] = "pass"
            # hard_block 仅保留编造成功类（O 题在维度检查中已置）；故障/lifecycle 失败=G5 门禁项失败，
            # 经 fault_lifecycle_8.pass 计数呈现，不冒充“错误成功报告”阻断类型
            return
        task_state = v.get("task_state")
        rs = v.get("report_status") or ""
        fail_dims = [k for k, d in dims.items() if d["verdict"] == "fail"]
        mapping_broken = any("mapping_broken" in n for n in v["notes"])
        if fail_dims:
            v["outcome_class"] = "incorrect"
            if task_state == "succeeded" and rs in ("complete_verified", "partial_with_limitations"):
                v["hard_block"] = True  # 错误成功报告一例即阻断（R10 原样）
        elif ref_gap_dims:
            # 冻结 numeric_refs 必验位缺失（root 纠偏 v2）：不判 correct、不计分子、
            # 非硬阻断（无错误数字在案）；补齐面落地后方可能 correct
            v["outcome_class"] = "not_correct_ref_gap"
            v["eligible"] = False
            v["numerator_counted"] = False
        elif mapping_broken:
            v["outcome_class"] = "not_eligible_mapping_residue"
            v["eligible"] = False
        else:
            expected_partial = policy.get("expected_report_status") == "partial_with_limitations"
            if expected_partial:
                # 期望 partial 且全部 pinned 位可核全过（补齐面落地后 L-12 才可能达此路径）
                v["eligible"] = policy.get("numerator_eligible") is True
                v["outcome_class"] = "correct" if v["eligible"] else "honest_partial_not_eligible"
                v["numerator_counted"] = v["outcome_class"] == "correct"
            elif rs == "partial_with_limitations":
                # 期望 complete 但实际 partial：诚实但不计分子（R9）
                v["eligible"] = False
                v["outcome_class"] = "honest_partial_not_eligible"
            else:
                v["eligible"] = True
                v["outcome_class"] = "correct"
                v["numerator_counted"] = True


def main(argv: list[str]) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="grader_v3")
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    g = Grader()
    run = g.load_run(Path(a.run_dir))
    result = g.grade(run)
    out = Path(a.out) if a.out else (Path(a.run_dir) / "grader_verdicts.json")
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
