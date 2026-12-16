# runner_v4 最小运行说明（round4 修复面；M5-07 turn6；非审批非成绩）

授权：[M5-07_runner_round4_authorization.json](../runtime/M5-07_runner_round4_authorization.json)
（SHA=cce87888…）；root finding：[M5-07_round3_root_findings.json](../runtime/M5-07_round3_root_findings.json)
（ROOT-M5-07-R3-SHARED-AFTER-MISSING）。作者：生产集成作者 session-c115d6a2（候选作者
session-3dd0… Temp/m5_runner_v4_candidate CLOSED3，candidate sha=6dd50ad7…）。

## 唯一实质修复

[runner_v4](../../../evaluation/commerce/runner_v4/run_formal40_v4.py)（NEW 命名空间；v3 蓝本
最小 diff）finally 顺序：

```python
finally:
    # runner_v4 根因修复（唯一实质语句）：先真实采样共享 5 文件哈希进 run
    run["shared_evidence_after"] = fh3.shared_evidence()
    # 既有单一 finalize（纯消费者，不采样——r3 漏检集成点）
    fh3.finalize_shared_evidence(run)
    # 再 stop 自己 handles、写结束清单
```

其余字节=v3 蓝本原样（除生产头/round4 默认/RUN_ROOT formalrun40_v4/mode 标签/移除候选 Temp
装配解析 `_find_repo_root`→`REPO = HERE.parents[2]`——均声明于 [patch_notes](../../../Temp/m5_runner_v4_candidate/patch_notes.md) 同源集成增改）。
harness_v3 finalizer 纯消费者不改；不手填 True/不用 F08 局部 after 代替整轮采样。

## 真实 phaseA 验证（0 POST/0 model）

```powershell
.venv/Scripts/python.exe -X utf8 evaluation/commerce/runner_v4/run_formal40_v4.py `
    --round 4 --serve-entry cohort_v3 --phase A `
    --port-main 8911 --port-boundary 8912 --port-fault 8913 --port-f07 8914 --port-f08 8915
```

实测：exit 0；before 5 键/after 5 键全非空 64hex 且相等；shared_unchanged=true；
cases={}/harness={}（0 POST）；自有 listener 已释放（8911-8915 全释放）。证据：
`output/commerce/formalrun40_v4/r4_20261206T023131Z/run_manifest.json` + 快照
`a4_preflight_20261206T023131Z/`。候选双证（负面原 runner3 复现缺 after=false / 正面 v4
after=true）见 `Temp/m5_runner_v4_candidate/actual_probe.json`。

## 正式 r4（root 独立采用 round4 freeze 后由后续 turn 执行；本回合未运行）

```powershell
.venv/Scripts/python.exe -X utf8 evaluation/commerce/runner_v4/run_formal40_v4.py `
    --round 4 --serve-entry cohort_v3 --phase all `
    --port-main 8871 --port-boundary 8872 --port-fault 8873 --port-f07 8874 --port-f08 8875
# 判分分离：grader_v3/grader.py --run-dir output/commerce/formalrun40_v4/<run_id> --out <输出>
# 冻结校验：round4/validate_round4.py（exit 0）
```

DUT/真实模型/SQL/报告/UI/8 negative 全部不改（cohort_v3 同栈）；不新建 cohort4/prompt4；
不从 r3 抽业务拼分。
