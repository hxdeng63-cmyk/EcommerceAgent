"""D06 传输安全回归（纯 mock；fixture 全为假单测数据，非业务数据；禁止真实 StreamLoad）。

运行：python -X utf8 tests/etl/test_transport_security.py
覆盖（D06-security-review-1 NB-04 修复）：真实 loader.stream_load 受控 mock、guard CLI 行为、
T4 修正括号、T6b 精确 hash、超时回收、错误净化、四边界（userinfo/缺省端口/非数字端口/解析异常）。
"""

from __future__ import annotations

import ast
import base64
import hashlib
import importlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "etl"))
import transport_doris as T  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), str(detail)))


# ---- T1：auth 不在 argv、仅 stdin（b64 形态，明文不出现） ----
cfg = T.build_stdin_config(
    "fake_user", "fake_pw_123", "lbl001", "ods_x", "http://fe:8030/api/commerce_dw/ods_x/_stream_load"
)
b64_fake = base64.b64encode(b"fake_user:fake_pw_123").decode()
cmd1, cmd2 = T.docker_cmds("/data/chunk.csv", "d06sl-t1-00000000")
check("T1_auth_not_in_argv", not any(("fake_pw_123" in c or b64_fake in c) for c in cmd1 + cmd2))
check("T1b_auth_only_in_stdin_config_b64", ("Authorization: Basic " + b64_fake) in cfg and "fake_pw_123" not in cfg)

# ---- T2：transport 模块 AST 断言无文件写/无 open（真实断言，非恒真） ----
src = (REPO / "etl/transport_doris.py").read_text(encoding="utf-8")
tree = ast.parse(src)
BAD_NAMES = {"open", "write_text", "write_bytes", "mkdir", "unlink", "touch"}
bad_calls = [
    n.func.id
    for n in ast.walk(tree)
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in BAD_NAMES
]
bad_attrs = [
    n.func.attr
    for n in ast.walk(tree)
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in BAD_NAMES
]
check("T2_no_file_io_api_calls", not bad_calls and not bad_attrs, f"{bad_calls + bad_attrs}")

# ---- T2b：docker_cmds 含有界 tmpfs + curl 硬超时 + 独立容器名（B2 事实） ----
check("T2b_bounded_tmpfs", "--tmpfs" in " ".join(cmd1) and "/tmp:rw,noexec,nosuid,size=1m" in " ".join(cmd1))
check(
    "T2c_curl_hard_timeouts",
    any(f"--max-time {T.CURL_MAX_TIME}" in c for c in cmd1)
    and any(f"--connect-timeout {T.CURL_CONNECT_TIMEOUT}" in c for c in cmd1),
)
check(
    "T2d_unique_container_name",
    "--name d06sl-t1-00000000" in " ".join(cmd1) and T.new_container_name("a") != T.new_container_name("a"),
)

# ---- T3：带 userinfo 的合法 BE 重定向 → 剥除重建 ----
v = T.validate_redirect("http://etl_user:secret@172.20.0.3:8040/api/commerce_dw/ods_x/_stream_load", "ods_x")
check("T3a_userinfo_stripped", v["ok"] and v["be_url"] == "http://172.20.0.3:8040/api/commerce_dw/ods_x/_stream_load")
check("T3b_checks_had_userinfo", v["checks"]["had_userinfo"] is True)
check("T3c_no_secret_in_result", "secret" not in json.dumps(v) and "etl_user" not in json.dumps(v))

# ---- T4：非白名单拒绝（修正括号）+ 拒绝对象不含 raw location/恶意 host/path 原文 ----
cases = {
    "https": ("https://172.20.0.3:8040/api/commerce_dw/ods_x/_stream_load", "scheme_not_http"),
    "bad_host": ("http://10.0.0.9:8040/api/commerce_dw/ods_x/_stream_load", "host_not_whitelisted"),
    "bad_port": ("http://172.20.0.3:9999/api/commerce_dw/ods_x/_stream_load", "port_not_whitelisted"),
    "bad_path": ("http://172.20.0.3:8040/api/other/_stream_load", "path_mismatch"),
    "query": ("http://172.20.0.3:8040/api/commerce_dw/ods_x/_stream_load?x=1", "query_present"),
    "fragment": ("http://172.20.0.3:8040/api/commerce_dw/ods_x/_stream_load#f", "fragment_present"),
    # NB-01：缺省端口（未显式 8040）按白名单拒绝，不臆作
    "implicit_port": ("http://172.20.0.3/api/commerce_dw/ods_x/_stream_load", "port_not_whitelisted"),
    # NB-02：非数字端口结构化拒绝
    "non_numeric_port": ("http://172.20.0.3:notaport/api/commerce_dw/ods_x/_stream_load", "port_not_whitelisted"),
    # 四边界扩展：解析异常输入
    "empty_scheme": ("://bad", "scheme_not_http"),
    "userinfo_bad_host": ("http://u:p@10.9.9.9:1/x", "host_not_whitelisted"),
}
for name, (loc, want) in cases.items():
    v = T.validate_redirect(loc, "ods_x")
    guard_ok = (not v["ok"]) and (v["reason"] == want) and ("location" not in str(v))
    check(f"T4_{name}", guard_ok, f"reason={v['reason']}")
    check(f"T4_{name}_no_raw", (loc not in json.dumps(v)) and not v["ok"], "拒绝对象不含原始 location")
# NB-02 真异常输入：None → url_parse_error
v_none = T.validate_redirect(None, "ods_x")
check("T4_parse_error_none", (not v_none["ok"]) and v_none["reason"] == "url_parse_error")
REASONS = {
    "scheme_not_http",
    "host_not_whitelisted",
    "port_not_whitelisted",
    "path_mismatch",
    "query_present",
    "fragment_present",
    "url_parse_error",
    None,
}
allowed_vals = {"http", "172.20.0.3", 8040, False, True, None} | REASONS
v_bad = T.validate_redirect("http://10.0.0.9:9999/evil?x=1", "ods_x")
vals = set()


def _walk(o):
    if isinstance(o, dict):
        for x in o.values():
            _walk(x)
    elif isinstance(o, list):
        for x in o:
            _walk(x)
    else:
        vals.add(o)


_walk(v_bad)
check(
    "T4_checks_only_allowed_or_bool",
    all((x in allowed_vals) or isinstance(x, bool) for x in vals),
    f"unexpected values: {sorted(map(str, vals - allowed_vals))}",
)

# ---- T5：错误构造白名单 ----
e = T.error_result(
    "FE_REQUEST_FAILED",
    stage="fe_probe",
    note="curl non-zero exit",
    **{"stdout_tail": "SHOULD_NOT_APPEAR", "query": "x=1"},
)
check(
    "T5_error_whitelist_keys",
    set(e.keys()) <= {"Status", "note", "reason", "stage", "redirect_checks", "error_key", "cleanup"}
    and "SHOULD_NOT_APPEAR" not in json.dumps(e),
)

# ---- T6：响应脱敏（B1 大小写不敏感/递归/嵌套）+ 精确 hash ----
fake_be = (
    '{"Status":"Success","Message":"done TOKEN=abcdef and AccessKey=AKIA123 SESSIONID=zzz",'
    '"NumberLoadedRows":10,"ErrorURL":"http://u:p@172.20.0.3:8040/api/_log?file=x&label=y",'
    '"extra_signature":"abc123token","nested":{"Cookie":["sid=1","ok"],"Msg":{"password":"leak"}}}'
)
s = T.sanitize_load_response(fake_be)
check("T6a_case_insensitive_scrub", s["Message"] == "<redacted:sensitive-marker>", s.get("Message", ""))
check("T6b_original_hash_exact", s["original_bytes_sha256"] == hashlib.sha256(fake_be.encode("utf-8")).hexdigest())
check("T6c_whitelist_only", "extra_signature" not in s and "nested" not in s)
check("T6d_errorurl_stripped", s["ErrorURL"] == "http://172.20.0.3:8040/api/_log")
check("T6e_counts_meaningful", s["NumberLoadedRows"] == 10 and s["Status"] == "Success", "业务状态/计数保留（不全丢）")
scrubbed = T._scrub_value({"A": ["TOKEN=1", {"b": "Bearer xyz", "c": 5}], "d": "clean"})
check(
    "T6f_recursive_scrub",
    scrubbed["A"][0] == "<redacted:sensitive-marker>"
    and scrubbed["A"][1]["b"] == "<redacted:sensitive-marker>"
    and scrubbed["A"][1]["c"] == 5
    and scrubbed["d"] == "clean",
)

# ---- T7：真实 loader.stream_load 受控 mock（guard 为 main 首行，import 无 I/O） ----
sys.modules.pop("d06_load_doris", None)
d06 = importlib.import_module("d06_load_doris")
calls = {"rm": [], "runs": []}


class FakeProc:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def make_fake_runner(first_stdout, second_stdout):
    state = {"n": 0}

    def fake_run(cmd, input=None, **k):
        calls.setdefault("argvs", []).append(list(cmd))
        calls.setdefault("stdins", []).append(input or "")
        calls["stdin"] = input or ""
        calls["runs"].append(cmd[-1][:40])
        state["n"] += 1
        if state["n"] == 1:
            return FakeProc(first_stdout)
        return FakeProc(second_stdout)

    return fake_run


real_subprocess_run = d06.subprocess.run
loc307 = (
    "CURL_EXIT=0\nHTTP/1.1 307 FOUND\r\n"
    "Location: http://etl:secret@172.20.0.3:8040/api/commerce_dw_cand/ods_x/_stream_load\r\n"
)
try:
    d06.subprocess.run = make_fake_runner(loc307, '{"Status":"Success","NumberLoadedRows":7}')
    cfgf = {"DORIS_ETL_USER": "fake_user", "DORIS_ETL_PASSWORD": "fake_pw_123"}
    j = d06.stream_load("ods_x", Path("/data/c.csv"), "lbl007", None, cfgf, Path("/tmp/unused"), db="commerce_dw_cand")
finally:
    d06.subprocess.run = real_subprocess_run
check("T7a_real_loader_success_chain", j["Status"] == "Success" and j["NumberLoadedRows"] == 7)
argvs = calls.get("argvs", [])
check(
    "T7b_argv_clean",
    len(argvs) >= 2 and all("fake_pw_123" not in json.dumps(a) and b64_fake not in json.dumps(a) for a in argvs[:2]),
)
stdins = calls.get("stdins", [])
check(
    "T7c_stdin_has_b64_auth_both_steps",
    len(stdins) >= 2
    and all(("Authorization: Basic " + b64_fake) in (s or "") for s in stdins[:2])
    and all("fake_pw_123" not in (s or "") for s in stdins[:2]),
    f"steps={len(stdins)} lens={[len(s or chr(45)) for s in stdins[:2]]}",
)
check("T7d_sanitized_and_via", j.get("sanitized") is True and "secret" not in json.dumps(j))
joined2 = " ".join(" ".join(a) for a in calls.get("argvs", [])[:2])
check(
    "T7e_tmpfs_and_name_in_argv",
    "--tmpfs" in joined2 and "--name d06sl-" in joined2,
    f"steps={len(calls.get('argvs', []))}",
)

# ---- T8：超时 → 精确名 docker rm -f 回收 + 结构化错误 ----
rm_calls = []
real_T_cleanup = T.cleanup_container


def fake_cleanup(name):
    rm_calls.append(name)
    return {"cleanup_container": name, "exit_code": 0, "recovered": True}


class TimeoutProc(Exception):
    pass


def timeout_run(cmd, input=None, **k):
    raise subprocess.TimeoutExpired(cmd=cmd[0], timeout=1)


try:
    d06.subprocess.run = timeout_run
    T.cleanup_container = fake_cleanup
    jt = d06.stream_load("ods_x", Path("/data/c.csv"), "lbl008", None, cfgf, Path("/tmp/unused"), db="commerce_dw_cand")
finally:
    d06.subprocess.run = real_subprocess_run
    T.cleanup_container = real_T_cleanup
check(
    "T8_timeout_recovery_exact_name",
    jt["Status"] == "FE_TIMEOUT" and len(rm_calls) == 1 and rm_calls[0].startswith("d06sl-lbl008-"),
)
check("T8b_no_raw_output_in_error", "stdout_tail" not in json.dumps(jt) and "headers_tail" not in json.dumps(jt))


# ---- T9：LOCATION_INVALID 经真实 loader（checks 仅布尔/允许值） ----
def bad_loc_run(cmd, input=None, **k):
    if "-D /tmp/h.txt" in cmd[-1]:
        return FakeProc("CURL_EXIT=0\nHTTP/1.1 307 FOUND\r\nLocation: http://10.0.0.9:9999/evil?x=1#f\r\n")
    return FakeProc("{}")


try:
    d06.subprocess.run = bad_loc_run
    jb = d06.stream_load("ods_x", Path("/data/c.csv"), "lbl009", None, cfgf, Path("/tmp/unused"), db="commerce_dw_cand")
finally:
    d06.subprocess.run = real_subprocess_run
check(
    "T9_invalid_structured",
    jb["Status"] == "LOCATION_INVALID"
    and jb.get("reason") == "host_not_whitelisted"
    and "10.0.0.9" not in json.dumps(jb)
    and "/evil" not in json.dumps(jb)
    and "x=1" not in json.dumps(jb),
)

# ---- T10：guard——hold 存在时 CLI 立即退出（monkeypatch 模块 REPO 至临时结构；不触真实 runtime） ----
with tempfile.TemporaryDirectory() as td:
    tdpath = Path(td)
    (tdpath / "docs/implementation/runtime").mkdir(parents=True)
    (tdpath / "docs/implementation/runtime/D06_security_hold.json").write_text('{"status":"test"}', encoding="utf-8")
    real_repo = d06.REPO
    try:
        d06.REPO = tdpath
        try:
            d06.check_root_hold()
            guard_hit = False
        except SystemExit as se:
            guard_hit = "held by root" in str(se)
    finally:
        d06.REPO = real_repo
check("T10_guard_exit_when_hold_present", guard_hit)
check("T10b_guard_no_env_condition", "environ" not in (REPO / "etl/d06_load_doris.py").read_text(encoding="utf-8"))

# ---- T10c：真实 CLI 入口隔离（Temp 镜像原 script 字节+假 hold→真 main 立即退出；不触真实 runtime/不装载） ----
with tempfile.TemporaryDirectory() as td2:
    mirror = Path(td2) / "etl"
    mirror.mkdir(parents=True)
    src_script = REPO / "etl/d06_load_doris.py"
    (mirror / "d06_load_doris.py").write_bytes(src_script.read_bytes())
    hold_path = Path(td2) / "docs/implementation/runtime"
    hold_path.mkdir(parents=True)
    (hold_path / "D06_security_hold.json").write_text('{"status": "test-mirror"}', encoding="utf-8")
    r_cli = subprocess.run(
        [sys.executable, "-X", "utf8", str(mirror / "d06_load_doris.py")], capture_output=True, text=True, timeout=60
    )
check(
    "T10c_real_cli_mirror_hold_exit", r_cli.returncode != 0 and "held by root" in (r_cli.stderr or r_cli.stdout or "")
)


# ---- T11：release 状态机 mock（非业务数据；全 mock 无 I/O）----
# D06 lifecycle v2 API 兼容更新：SWITCH_VIEWS=4（直接引用主库物理表的稳定视图）；
# ads_v_sales_overview 定义引用主库视图 dws_sales_monthly，经传递依赖跟随候选，
# 不单独切换（依赖图校验做传递解析）；journal 记录全部 5 视图旧定义+sha。
sys.path.insert(0, str(REPO / "etl"))
import d06_release as R  # noqa: E402

_t11_base = {
    "dws_sales_monthly": "dws_sales_monthly_v1",
    "dws_logistics_monthly": "dws_logistics_monthly_v1",
    "v_order_logistics": "dwd_fact_order",
    "ads_v_category_ranking": "bridge_order_category",
}
old_defs = {
    v: (
        f"CREATE VIEW `{v}`\n(`c1`,`c2`) AS SELECT `internal`.`commerce_dw`.`{b}`.`c1`, "
        f"`internal`.`commerce_dw`.`{b}`.`c2` FROM `internal`.`commerce_dw`.`{b}`;"
    )
    for v, b in _t11_base.items()
}
old_defs["ads_v_sales_overview"] = (
    "CREATE VIEW `ads_v_sales_overview`\n(`c1`,`c2`) AS SELECT "
    "`internal`.`commerce_dw`.`dws_sales_monthly`.`c1`, `internal`.`commerce_dw`.`dws_sales_monthly`.`c2` "
    "FROM `internal`.`commerce_dw`.`dws_sales_monthly`;"
)
journal = R.build_journal(old_defs, {"active_data_version": None})
exec_log = []


def ok_ddl(sql):
    exec_log.append(sql)


_fail_armed = {"armed": True}


def fail_ddl(sql):
    exec_log.append(sql)
    if _fail_armed["armed"]:
        _fail_armed["armed"] = False
        raise RuntimeError("injected failure (mock)")


plan = R.plan_release({"state": "switching"}, "dvx", "cand_db")
check("T11a_fail_closed_on_unconverged", (not plan["ok"]) and "fail-closed" in plan["reason"])
r_ok = R.apply_switch({**R.build_journal(old_defs, None), "state": "switching"}, "cand_db", "dvx", ok_ddl)
check(
    "T11b_switch_views_transitive_follow",
    r_ok["ok"]
    and r_ok["journal"]["state"] == "released"
    and len(exec_log) == len(R.SWITCH_VIEWS)
    and all("cand_db" in s for s in exec_log)
    and "ads_v_sales_overview" not in " ".join(exec_log),
    f"ddl_count={len(exec_log)}",
)
exec_log2 = []
r_fail = R.apply_switch(
    {**R.build_journal(old_defs, {"active_data_version": "old"}), "state": "switching"}, "cand_db", "dvx", fail_ddl
)
_t11c_views = r_fail["restored"]["views_restored"]
_t11c_ptr = r_fail["restored"]["pointer_restored"]
check(
    "T11c_failure_restores_old_defs",
    (not r_fail["ok"]) and set(R.STABLE_VIEWS) <= set(_t11c_views) and _t11c_ptr == {"active_data_version": "old"},
    f"views={_t11c_views} ptr={_t11c_ptr}",
)
check("T11d_journal_persists_old_defs_sha", all("sha256" in m for m in journal["old_view_defs"].values()))

# ---- T12：identity 三项 fixture（Temp 假文件；明确非业务数据） ----
import tempfile  # noqa: E402

import identity_d06 as I  # noqa: E402

with tempfile.TemporaryDirectory() as td3:
    repo_f = Path(td3)
    for d in ("big_data", "data/manifests", "config/metrics", "docs/implementation/D04", "etl"):
        (repo_f / d).mkdir(parents=True)
    _logical = {
        "olist_customers_dataset.csv": "customers",
        "olist_geolocation_dataset.csv": "geolocation",
        "olist_orders_dataset.csv": "orders",
        "olist_order_items_dataset.csv": "order_items",
        "olist_order_payments_dataset.csv": "order_payments",
        "olist_order_reviews_dataset.csv": "order_reviews",
        "olist_products_dataset.csv": "products",
        "olist_sellers_dataset.csv": "sellers",
        "product_category_name_translation.csv": "category_translation",
    }
    _content = {
        "olist_customers_dataset.csv": "A",
        "olist_geolocation_dataset.csv": "G",
        "olist_orders_dataset.csv": "O",
        "olist_order_items_dataset.csv": "I",
        "olist_order_payments_dataset.csv": "P",
        "olist_order_reviews_dataset.csv": "R",
        "olist_products_dataset.csv": "P2",
        "olist_sellers_dataset.csv": "S",
        "product_category_name_translation.csv": "T",
    }
    for n, c in _content.items():
        (repo_f / "big_data" / n).write_bytes(c.encode())

    def _sf(pp):
        return hashlib.sha256(Path(pp).read_bytes()).hexdigest()

    _sel = {lg: _sf(repo_f / "big_data" / n) for n, lg in _logical.items() if lg != "geolocation"}
    _tbl = {lg: {"sha256": _sf(repo_f / "big_data" / n)} for n, lg in _logical.items()}
    (repo_f / "data/manifests/table_manifests.json").write_text(
        json.dumps({"dataset_version_block": {"selected_files": _sel}, "tables": _tbl}), encoding="utf-8"
    )
    (repo_f / "config/metrics/commerce_metrics_v1.json").write_text("{}", encoding="utf-8")
    (repo_f / "docs/implementation/D04/monthly_coverage_status.json").write_text("{}", encoding="utf-8")
    _rt = repo_f / "docs/implementation/runtime"
    _rt.mkdir(parents=True, exist_ok=True)
    (_rt / "D06_D04_oracle_map.json").write_text("{}", encoding="utf-8")
    (_rt / "D06_m13_guidance_correction.json").write_text("{}", encoding="utf-8")
    _wd = repo_f / "warehouse/sql/doris"
    _wd.mkdir(parents=True, exist_ok=True)
    (_wd / "ddl_commerce_dw.sql").write_text("-- ddl", encoding="utf-8")
    for mod in ("d06_load_doris.py", "d06_transform_dq.py", "transport_doris.py", "identity_d06.py"):
        (repo_f / "etl" / mod).write_bytes(b"x = 1\n")
    db1, dv1, _ = I.candidate_db(repo_f)
    db1b, dv1b, _ = I.candidate_db(repo_f)
    check("T12a_same_input_stable", db1 == db1b and dv1 == dv1b)
    (repo_f / "big_data/olist_geolocation_dataset.csv").write_bytes(b"G2")
    pre2 = I.precheck_sources(repo_f)
    check("T12b_geo_drift_precheck_fails", not pre2["all_match"])
    drifted = False
    try:
        I.candidate_db(repo_f)
    except SystemExit:
        drifted = True
    check("T12c_drift_candidate_rejected", drifted)
    (repo_f / "big_data/olist_geolocation_dataset.csv").write_bytes(b"G")
    (repo_f / "config/metrics/commerce_metrics_v1.json").write_text('{"v": 2}', encoding="utf-8")
    db3, dv3, _ = I.candidate_db(repo_f)
    check("T12d_contract_change_new_identity", db3 != db1 and dv3 != dv1)

fails = [r2 for r2 in RESULTS if not r2[1]]
for name, ok, d in RESULTS:
    print(("PASS " if ok else "FAIL ") + name + ((" | " + d) if (d and not ok) else ""))
print(json.dumps({"total": len(RESULTS), "passed": len(RESULTS) - len(fails), "failed": len(fails)}))
sys.exit(1 if fails else 0)
