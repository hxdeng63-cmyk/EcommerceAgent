# D02 执行报告（第 3 轮·review-3 订正版）— B-08/B-09 报告字段定点订正

> 状态：`ready_for_review`（停等同一独立审查者文档增量审批；不自批、不进入 D03）。
> **本轮为纯报告订正**：环境/脚本/凭据/功能零改动、零重跑；B-06/B-07 已由 review-3 独立证实闭合；
> 旧版报告归档为 `execution_report.review3_pre_correction.json/.md`（superseded，仅历史）。

## 修复对照

| 阻断 | 订正与证据 |
|---|---|
| B-08 双重结论并存 | `fixes.B-02_backend_address` 整体重建：**path/route=最终 via_fe_307（唯一权威）**；两步执行写实（FE 307 探测→六项校验→剥 userinfo 重建→直连加载）；`fe_proxy_observation`、`fe_proxy_observation_removed`、旧 note/root_compact_route **已物理删除**；顶层 compact_addendum 已删除（历史在 superseded 副本）；failures_and_iterations 重写并注明早期 200=无 Expect 的 FAILED、『代理』解释作废 |
| B-09 哈希绑定失效 | `fixes.B-03_response_archived` 由磁盘真实文件重算：**447B / sha256 `33f37ad900f7d9dd9840052b079cebf41f6defd66ada7895040aebc307903d78`**（=evidence.response_sha256；第2轮旧值已作废，见 superseded 归档）；**18 项 fields 清单回填**（fields_count=18；Label=d02_smoke2_135932a801，TxnId=8014） |
| N-01/N-02 | run 映射单一权威=n_items.N-01_run_archive_mapping（各轮真实 started/finished/overall；失败轮仅历史不用于验收；最终验收对象仅 r3_final=当前 evidence）；18 字段同时回填 B-03.fields |

## 最终轮事实（唯一验收对象 r3_final：13:59:31→13:59:45 pass）

- FE 探测 **307**（Expect:100-continue）→ Location 六项校验全过 → userinfo 剥离重建 → 直连 BE（172.20.0.3:8040）载入 **5 行**（label `d02_smoke2_135932a801` 回显一致）
- FE Alive=1 / BE Alive=1；只读拒写 ✓；restart 后 BE Alive=1 / rows=5
- 响应归档 docs\implementation\D02\artifacts\d02_streamload_resp_be_direct.json（447B / `33f37ad900f7d9dd9840052b079cebf41f6defd66ada7895040aebc307903d78`，18 字段）

## 复现

`scripts/smoke/doris_smoke.py` 本轮未改未跑（防证据漂移）；历史各轮归档见 n_items.N-01_run_archive_mapping。

## 边界

**G0 待独立审批 pass 后由 root 宣告**；未开始 D03；未改 reviews/全局文档/模型绑定；凭据零打印零落盘。
