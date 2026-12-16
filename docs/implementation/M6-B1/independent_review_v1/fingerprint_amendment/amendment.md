# M6-B1 review-1 指纹补正（fingerprint amendment）

- reviewer_session: `session-cc8eb927-dd3c-4f36-b519-df74dcfee266`，actual_turn=2（原业务审批 actual_turn=1 保留：149/149、37 条控制 SQL、51 tests、原 PASS 均按 SHA 复用，本轮重复业务 SQL=0、重复测试=0）
- 原审批：`review.json` sha256=`28a688d4ee4c45a3ecd7491ca521f86b9dc68732a6cda1e07b6624f42e90102b`（未改动）；`review.md` `1cb6e81d3167…`；`fingerprints.txt` `3653035cec80…`
- correction_kind=`artifact_fingerprint_only`；verdict=**PASS**；original_verdict_reaffirmed=True

## 唯一不一致条目
`Temp/mc_root/M6_B1_review1_live/freeze_verify_result.json`
- 登记（expected）：`67c751d8d4a3fe5f3a5e7485d43654093059c75a1539c7694bd7ae1a81007236`
- 当前（actual）：`130be540e6675e3cd61eb48a769c16ba39129ceeab9514a90d357c61a8db7f36`

## 原因（字节级证明）
该文件是审批者自己的探针产物（`verify_freeze.py` 写出的冻结核验 JSON），唯一可变字段是 `elapsed_sec`。
`build_review.py` 于 00:39:24 登记 62 条指纹（当时文件 `elapsed_sec=1.23`，SHA 即登记值）；随后审批者在 actual1 的"最终冻结复验"一步**再次运行 `verify_freeze.py`**（00:39:49.389 重写，`elapsed_sec=1.13`），使登记值不再描述该文件。这是审批者流程错误：登记了可变探针产物的指纹后又改写了它。

证明：在当前 bytes 中仅替换 `elapsed_sec` token 为 `1.23`，所得 SHA-256 = `67c751d8d4a3fe5f3a5e7485d43654093059c75a1539c7694bd7ae1a81007236`，与登记值完全相等（SHA-256 原像匹配，候选空间 i/100, i∈0..12000）。登记版本与当前版本的顶层差异键仅为 `['elapsed_sec']`，全部业务字段相同。原始 bytes 已恢复为 `freeze_verify_result.recovered_67c751d8d4a3.json`（未覆盖 E: 上的当前文件；当前 bytes 另存证据副本 `freeze_verify_result.current_130be540e667.json`）。

## 只读复核（新脚本 `amendment_check.py`，结果 `amendment_check_result.json` 不含任何时间可变字段，两次运行 SHA 相同）
- 62 条登记指纹 vs 当前：61 一致，1 不一致（即上条）。
- 38/2124/16/9 现值：38/38、2124/2124、16/16、9/9，scope↔manifest 见证映射一致；三份权威原件 SHA 一致 → product_sources_unchanged=True。
- 原业务证据按 SHA 复用：`independent_checks_result.json`（149 项/37 条 SQL，failed=0）、`children_result.json`（51 tests OK，CLI 子进程 exit 0）均与登记 SHA 一致。
- original_files_preserved=True（本轮 62 路径与三份原件前后 SHA 零变化；本轮写入仅限本目录）。

## corrected_fingerprints
完整 62 条 path→sha256 见 `amendment.json`；仅上述 1 条由登记值改为当前值 `130be540e6675e3cd61eb48a769c16ba39129ceeab9514a90d357c61a8db7f36`，其余 61 条与原登记完全相同。

## 边界
不自批 root、未改 scope/指针/任何原件；作者 actual2 继续停写；stopped_writing=true。root 核后才最终签收。
