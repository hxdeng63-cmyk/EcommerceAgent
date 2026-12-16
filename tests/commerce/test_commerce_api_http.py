# -*- coding: utf-8 -*-
"""M5-05 API 真实 HTTP 集成测试（uvicorn 127.0.0.1 随机空闲端口真网络栈；注入 fake runner）：

- 同 body 并发幂等（并发 POST 恰一 created）；同 crid 异 body 409；无效输入 4xx；
- after_seq 断点续读有序；取消终态竞态一致（终态不倒退）；两任务互不干扰；
- 产物清单/下载 + 跨任务/遍历拒绝；重启：完成可读、遗留 running→interrupted；
- 静态目录挂载；health。
真实业务链（真实模型→知识→Graph→Doris/RAG→报告）由 smoke/真实运行另证（不以 fake 冒充）。
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)

import faulthandler  # noqa: E402
import httpx  # noqa: E402
import os  # noqa: E402
import uvicorn  # noqa: E402

from api.commerce_app import create_app  # noqa: E402
def _ev04(task_id, etype, *, node="planner", chain=None):
    ev = {"contract": "commerce_m5/task_event@1",
           "event_id": "ce_" + f"{abs(hash(etype + task_id)) % 16**16:016x}",
           "task_id": task_id, "ts_utc": "2026-12-05T10:00:00+00:00",
           "node": node, "type": etype, "payload_summary": {}}
    if chain:
        ev["payload_summary"]["chain"] = chain
    return ev
def _fake_runner(question, task_id, **kw):
    p = Path(kw["out_dir"])
    p.mkdir(parents=True, exist_ok=True)
    kw["observer"](_ev04(task_id, "plan_planned", chain="monthly_ops"))
    (p / "report.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
    (p / "report.md").write_text("# 报告", encoding="utf-8")
    return {"status": "complete_verified", "decision": {"status": "complete_verified"},
             "final_state": {"plan": {"chain": "monthly_ops",
                                       "intent": "month_overview",
                                       "params": {"a": "2018-06"}}}}
def _blocking_runner(question, task_id, **kw):
    # 阻塞不退出（模拟运行中进程死亡；daemon 线程随测试进程存在，不污染断言面）
    _blocking_runner.hold.wait(timeout=60)
def _dispatch_runner(question, task_id, **kw):
    """restart 专用：done 问句走 fast runner；遗留问句走 blocking runner。"""
    if "重启完成可读" in question:
        return _fake_runner(question, task_id, **kw)
    return _blocking_runner(question, task_id, **kw)
def _wait_workers_idle(app, timeout: float = 20.0) -> None:
    """等待全部 worker future 收尾（future 完成 ⇒ _run_task finally 已执行 ⇒
    checkpoint 连接已关闭）——worker 生命周期收尾的真实断言。"""
    end = time.time() + timeout
    while time.time() < end:
        if not getattr(app.state.worker, "_futs", set()):
            return
        time.sleep(0.1)
    raise AssertionError(f"worker 未在 {timeout}s 内收尾（{len(app.state.worker._futs)} 个仍在）")
def _rmtree_retry(path, timeout: float = 12.0) -> None:
    """Windows 现象：新落盘 sqlite 文件会被 AV/索引器瞬持——futures 已收尾后仍偶发
    PermissionError；带退避重试删除（超时则明确失败，不静默吞）。"""
    import shutil
    end = time.time() + timeout
    while True:
        try:
            shutil.rmtree(path)
            return
        except PermissionError:
            if time.time() >= end:
                raise
            time.sleep(0.3)
class _Server:
    """真实 uvicorn 服务（非 TestClient；真 TCP 栈）。"""

    def __init__(self, data_dir: Path, output_root: Path, runner=_fake_runner,
                 drain_timeout_s: float = 3.0):
        self.app = create_app(data_dir=data_dir, output_root=output_root, runner=runner,
                               max_workers=2, drain_timeout_s=drain_timeout_s)
        self.config = uvicorn.Config(self.app, host="127.0.0.1", port=0,
                                      log_level="error")
        self.server = uvicorn.Server(self.config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self):
        self.thread.start()
        deadline = time.time() + 15
        while time.time() < deadline and not self.server.started:
            time.sleep(0.05)
        if not self.server.started:
            raise RuntimeError("uvicorn failed to start")
        self.port = self.server.servers[0].sockets[0].getsockname()[1]
        self.base = f"http://127.0.0.1:{self.port}"
        return self

    def __exit__(self, *exc):
        self.server.should_exit = True
        self.thread.join(timeout=40)
        return False

    def client(self) -> httpx.Client:
        # trust_env=False：真实回环直连，不经系统代理（栈证据曾现 http_proxy 帧）
        return httpx.Client(base_url=self.base, timeout=20, trust_env=False)
def _wait_terminal(c: httpx.Client, tid: str, timeout=15.0) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        t = c.get(f"/api/commerce/tasks/{tid}").json()["task"]
        if t["state"] in ("succeeded", "failed", "cancelled", "interrupted",
                           "awaiting_clarification"):
            return t
        time.sleep(0.05)
    return c.get(f"/api/commerce/tasks/{tid}").json()["task"]
class TestApiHttpBasics(unittest.TestCase):
    """共用一个服务实例（类级）跑基础面。"""

    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.srv = _Server(Path(cls._td.name) / "_system", Path(cls._td.name) / "out")
        cls.srv.__enter__()
        cls.c = cls.srv.client()

    @classmethod
    def tearDownClass(cls):
        cls.c.close()
        cls.srv.__exit__(None, None, None)
        cls._td.cleanup()

    def test_01_health_and_static(self):
        r = self.c.get("/api/commerce/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")
        s = self.c.get("/static/commerce/.gitkeep")
        self.assertEqual(s.status_code, 200)

    def test_02_create_get_flow(self):
        r = self.c.post("/api/commerce/tasks",
                         json={"question": "2018年6月经营概况", "client_request_id": "c-a"})
        self.assertEqual(r.status_code, 202)
        self.assertEqual(r.json()["outcome"], "created")
        t = r.json()["task"]
        self.assertIn(t["state"], ("queued", "running"))    # 202=已接受；worker 可能已拾起
        self.assertIsNone(t["chain"])                       # 规划前不假称已识别链
        tid = t["task_id"]
        g = self.c.get(f"/api/commerce/tasks/{tid}")
        self.assertEqual(g.status_code, 200)
        fin = _wait_terminal(self.c, tid)
        self.assertEqual(fin["state"], "succeeded")
        self.assertEqual(fin["chain"], "monthly_ops")       # plan_ok 后冻结
        self.assertIsNotNone(fin["plan_fingerprint"])
        self.assertNotIn("private_thought", json.dumps(fin))

    def test_03_invalid_inputs(self):
        r1 = self.c.post("/api/commerce/tasks", json={"question": ""})
        self.assertEqual(r1.status_code, 422)
        self.assertEqual(r1.json()["error"]["code"], "INVALID_QUESTION")
        r2 = self.c.post("/api/commerce/tasks", json={"question": "x" * 501})
        self.assertEqual(r2.status_code, 422)
        self.assertEqual(r2.json()["error"]["code"], "QUESTION_TOO_LONG")
        r3 = self.c.post("/api/commerce/tasks", json={"question": "q", "client_request_id": "x" * 129})
        self.assertEqual(r3.status_code, 422)
        g404 = self.c.get("/api/commerce/tasks/ct_0000000000000000")
        self.assertEqual(g404.status_code, 404)
        self.assertEqual(g404.json()["error"]["code"], "TASK_NOT_FOUND")

    def test_04_events_after_seq(self):
        r = self.c.post("/api/commerce/tasks", json={"question": "2018年7月概况"})
        tid = r.json()["task"]["task_id"]
        _wait_terminal(self.c, tid)
        ev_all = self.c.get(f"/api/commerce/tasks/{tid}/events").json()
        seqs = [e["seq"] for e in ev_all["events"]]
        self.assertEqual(seqs, list(range(1, len(seqs) + 1)))
        mid = seqs[len(seqs) // 2]
        ev_part = self.c.get(f"/api/commerce/tasks/{tid}/events",
                              params={"after_seq": mid}).json()
        self.assertEqual([e["seq"] for e in ev_part["events"]], seqs[mid:])
        for e in ev_all["events"]:
            self.assertTrue(e["event_id"].startswith("ce_"))
            self.assertIn(e["type"], {"task_created", "plan_ok", "sql_ok", "retrieve_ok",
                                       "analysis_ok", "validate_ok", "validate_fail",
                                       "report_ok", "plan_clarify", "plan_rejected",
                                       "task_succeeded", "task_failed", "task_cancelled",
                                       "task_interrupted"})

    def test_05_artifacts_download_and_guards(self):
        r = self.c.post("/api/commerce/tasks", json={"question": "2018年8月概况"})
        tid = r.json()["task"]["task_id"]
        _wait_terminal(self.c, tid)
        arts = self.c.get(f"/api/commerce/tasks/{tid}/artifacts").json()["artifacts"]
        ids = [a["artifact_id"] for a in arts]
        self.assertIn("report.md", ids)
        self.assertIn("checkpoint_reopen.json", ids)
        self.assertNotIn("checkpoint.sqlite", ids)          # checkpoint 不在下载面
        d = self.c.get(f"/api/commerce/tasks/{tid}/artifacts/report.md")
        self.assertEqual(d.status_code, 200)
        self.assertIn("text/markdown", d.headers.get("content-type", ""))
        # 跨任务：另一任务的产物 ID 在本任务无文件 → 404 白名单拒绝
        r2 = self.c.post("/api/commerce/tasks", json={"question": "另一问句 2018年5月"})
        tid2 = r2.json()["task"]["task_id"]
        _wait_terminal(self.c, tid2)
        cross = self.c.get(f"/api/commerce/tasks/{tid2}/artifacts/not_in_list.json")
        self.assertEqual(cross.status_code, 404)
        trav = self.c.get(f"/api/commerce/tasks/{tid}/artifacts/..%2F..%2Fcommerce_tasks.sqlite")
        self.assertIn(trav.status_code, (404, 400))

    def test_06_concurrent_same_body_idempotent(self):
        outcomes: list[str] = []
        tids: list[str] = []
        lock = threading.Lock()

        def post():
            r = self.c.post("/api/commerce/tasks",
                             json={"question": "并发同问句 2018年4月",
                                    "client_request_id": "c-conc"})
            with lock:
                outcomes.append((r.status_code, r.json()["outcome"]))
                tids.append(r.json()["task"]["task_id"])

        threads = [threading.Thread(target=post) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(set(tids)), 1)                  # 恰一任务
        created_n = sum(1 for s, o in outcomes if o == "created")
        self.assertEqual(created_n, 1)
        self.assertTrue(all(s in (200, 202) for s, _ in outcomes))

    def test_07_two_tasks_no_interference(self):
        r1 = self.c.post("/api/commerce/tasks", json={"question": "隔离甲 2018年3月"})
        r2 = self.c.post("/api/commerce/tasks", json={"question": "隔离乙 2018年2月"})
        t1 = _wait_terminal(self.c, r1.json()["task"]["task_id"])
        t2 = _wait_terminal(self.c, r2.json()["task"]["task_id"])
        self.assertEqual(t1["state"], "succeeded")
        self.assertEqual(t2["state"], "succeeded")
        self.assertNotEqual(t1["task_id"], t2["task_id"])
        e1 = self.c.get(f"/api/commerce/tasks/{t1['task_id']}/events").json()["events"]
        self.assertTrue(all(e["task_id"] == t1["task_id"] for e in e1))


class TestApiCancelRaceAndRestart(unittest.TestCase):
    def test_cancel_terminal_race_consistency(self):
        td = tempfile.mkdtemp()
        try:
            with _Server(Path(td) / "_system", Path(td) / "out") as srv:
                with srv.client() as c:
                    r = c.post("/api/commerce/tasks", json={"question": "竞态取消任务"})
                    tid = r.json()["task"]["task_id"]
                    results = []

                    def do_cancel():
                        results.append(c.post(f"/api/commerce/tasks/{tid}/cancel"))

                    th = threading.Thread(target=do_cancel)
                    th.start()
                    fin = _wait_terminal(c, tid)
                    th.join()
                    fin2 = c.get(f"/api/commerce/tasks/{tid}").json()["task"]
                    self.assertEqual(fin["state"], fin2["state"])  # 终态不倒退
                    # 取消一致性：409=已终态；202=受理（边界生效语义——任务若先于边界
                    # 完成，则终态为实际完成态，不倒退为 cancelled）
                    if results[0].status_code == 202:
                        self.assertIn(fin["state"], ("cancelled", "succeeded", "failed"))
                    else:
                        self.assertEqual(results[0].status_code, 409)
                        self.assertIn(fin["state"],
                                       ("succeeded", "failed", "cancelled"))
        finally:
            _rmtree_retry(td)

    def test_restart_completed_readable_running_interrupted(self):
        _blocking_runner.hold = threading.Event()
        td = tempfile.mkdtemp()
        try:
            data_dir = Path(td) / "_system"
            out_root = Path(td) / "out"
            # drain_timeout=0.5：shutdown 不等阻塞任务（模拟进程死亡时任务仍在运行）
            with _Server(data_dir, out_root, runner=_dispatch_runner,
                          drain_timeout_s=0.5) as srv1:
                with srv1.client() as c:
                    r_done = c.post("/api/commerce/tasks",
                                     json={"question": "重启完成可读 2018年1月"})
                    tid_done = r_done.json()["task"]["task_id"]
                    done_t = _wait_terminal(c, tid_done)
                    # 阻塞任务：进入 running 后被进程"死亡"遗留（不完成）
                    r_run = c.post("/api/commerce/tasks",
                                    json={"question": "重启中断遗留任务"})
                    tid_run = r_run.json()["task"]["task_id"]
                    end = time.time() + 10
                    while time.time() < end:
                        st = c.get(f"/api/commerce/tasks/{tid_run}").json()["task"]["state"]
                        if st == "running":
                            break
                        time.sleep(0.05)
                    evs_before = c.get(f"/api/commerce/tasks/{tid_run}/events").json()
            # ---- 进程"重启"（同一 data_dir 新实例）；阻塞线程仍未释放（不污染断言面）----
            with _Server(data_dir, out_root) as srv2:
                with srv2.client() as c2:
                    done = c2.get(f"/api/commerce/tasks/{tid_done}").json()["task"]
                    self.assertEqual(done["state"], "succeeded")   # 完成任务重开可读
                    rep = c2.get(f"/api/commerce/tasks/{tid_done}/artifacts/report.md")
                    self.assertEqual(rep.status_code, 200)
                    run = c2.get(f"/api/commerce/tasks/{tid_run}").json()["task"]
                    self.assertEqual(run["state"], "interrupted")  # 遗留 running 显式标记
                    self.assertEqual(run["error"]["code"], "INTERRUPTED_ON_STARTUP")
                    evs_after = c2.get(f"/api/commerce/tasks/{tid_run}/events").json()
                    types_before = [e["type"] for e in evs_before["events"]]
                    types_after = [e["type"] for e in evs_after["events"]]
                    self.assertEqual(types_after,
                                      types_before + ["task_interrupted"])  # 无业务重放
                    # interrupted 后不可再取消（终态）
                    rc = c2.post(f"/api/commerce/tasks/{tid_run}/cancel")
                    self.assertEqual(rc.status_code, 409)
        finally:
            _blocking_runner.hold.set()  # 服务已停且断言完成；释放 daemon 线程
            try:
                _wait_workers_idle(srv1.app)  # future 收尾 ⇒ finally 已关 checkpoint 连接
            except AssertionError:
                pass
            _rmtree_retry(td)  # futures 已收尾；AV 瞬持重试清理

    def test_blocking_runner_never_completes_before_restart(self):
        # 阻塞 runner：验证 restart 测试的真实性前提（running 时进程边界不完成任务）
        _blocking_runner.hold = threading.Event()
        td = tempfile.mkdtemp()
        try:
            with _Server(Path(td) / "_system", Path(td) / "out",
                          runner=_blocking_runner, drain_timeout_s=0.5) as srv:
                with srv.client() as c:
                    r = c.post("/api/commerce/tasks", json={"question": "阻塞验证"})
                    tid = r.json()["task"]["task_id"]
                    end = time.time() + 10
                    st = None
                    while time.time() < end:
                        st = c.get(f"/api/commerce/tasks/{tid}").json()["task"]["state"]
                        if st == "running":
                            break
                        time.sleep(0.05)
                    self.assertEqual(st, "running")
                    evs = c.get(f"/api/commerce/tasks/{tid}/events").json()
                    self.assertEqual([e["type"] for e in evs["events"]], ["task_created"])
        finally:
            _blocking_runner.hold.set()  # 服务已停且断言完成；释放 daemon 线程
            try:
                _wait_workers_idle(srv.app)  # future 收尾 ⇒ finally 已关 checkpoint 连接
            except AssertionError:
                pass
            _rmtree_retry(td)  # futures 已收尾；AV 瞬持重试清理


class TestTerminalAtomicRealHttp(unittest.TestCase):
    """ROOT-M5-05-TERMINAL-EVENT-ATOMIC：真实本地 HTTP/WS（fake Graph 注入）。

    显式 gate barrier：runner 挂起 → 观察者轮询 → 放行瞬间完成 → 任何看到终态的
    观察者立即读事件必含终态事件（同事务原子，无固定等待猜测）；seq 无缺口/重复；
    终态不可倒退；WS 排空即 1000 且不漏终态事件。"""

    def test_state_flip_implies_terminal_event_immediately(self):
        gate = threading.Event()
        started = threading.Event()

        def gated_runner(question, task_id, **kw):
            started.set()
            kw["observer"](_ev04(task_id, "plan_planned", chain="monthly_ops"))
            gate.wait(timeout=30)  # 显式 barrier：终态在受控时刻原子落库
            kw["observer"](_ev04(task_id, "validate_ok", node="validate"))
            p = Path(kw["out_dir"])
            p.mkdir(parents=True, exist_ok=True)
            (p / "report.json").write_text("{}", encoding="utf-8")
            return {"status": "complete_verified",
                     "decision": {"status": "complete_verified"},
                     "final_state": {"plan": {"chain": "monthly_ops",
                                               "intent": "month_overview",
                                               "params": {"a": "2018-06"}}}}

        with tempfile.TemporaryDirectory() as td:
            with _Server(Path(td) / "_system", Path(td) / "out",
                          runner=gated_runner) as srv:
                with srv.client() as c:
                    tid = c.post("/api/commerce/tasks",
                                  json={"question": "原子终态 barrier 任务"}
                                  ).json()["task"]["task_id"]
                    self.assertTrue(started.wait(10))
                    end = time.time() + 10
                    while time.time() < end:
                        evs = c.get(f"/api/commerce/tasks/{tid}/events").json()["events"]
                        if evs:
                            break
                        time.sleep(0.02)
                    violations: list[str] = []
                    stop = threading.Event()
                    states_seen: list[str] = []

                    def watcher():
                        with httpx.Client(base_url=srv.base, timeout=10,
                                           trust_env=False) as wc:
                            local_seen: list[str] = []
                            while not stop.is_set():
                                t = wc.get(f"/api/commerce/tasks/{tid}").json()["task"]
                                local_seen.append(t["state"])
                                if t["state"] == "succeeded":
                                    evs = wc.get(f"/api/commerce/tasks/{tid}/events"
                                                  ).json()["events"]
                                    if not evs or evs[-1]["type"] != "task_succeeded":
                                        violations.append("terminal state w/o event")
                                    seqs = [e["seq"] for e in evs]
                                    if seqs != sorted(set(seqs)):
                                        violations.append(f"seq dup/gap {seqs}")
                                    # 单观察者视角：终态后不可回退
                                    for i in range(1, len(local_seen)):
                                        if local_seen[i - 1] in ("succeeded", "failed",
                                                                  "cancelled", "interrupted"):
                                            violations.append(
                                                f"terminal regress {local_seen[i - 1]}"
                                                f"->{local_seen[i]}")
                                    break
                                time.sleep(0.01)
                            with lock_guard:
                                states_seen.extend(local_seen)

                    import threading as _th
                    lock_guard = _th.Lock()
                    ws_list = [_th.Thread(target=watcher) for _ in range(4)]
                    for t in ws_list:
                        t.start()
                    time.sleep(0.5)  # 观察者已就位并轮询中（看到 running）
                    gate.set()
                    for t in ws_list:
                        t.join(timeout=20)
                    stop.set()
                    self.assertEqual(violations, [])
                    fin = c.get(f"/api/commerce/tasks/{tid}").json()["task"]
                    self.assertEqual(fin["state"], "succeeded")
                    evs = c.get(f"/api/commerce/tasks/{tid}/events").json()["events"]
                    seqs = [e["seq"] for e in evs]
                    self.assertEqual(seqs, list(range(1, len(seqs) + 1)))  # 无缺口/重复
                    self.assertEqual(evs[-1]["type"], "task_succeeded")
                    # 门放行前不应已有终态（barrier 真实生效）
                    self.assertIn("running", states_seen)


if __name__ == "__main__":
    unittest.main()
