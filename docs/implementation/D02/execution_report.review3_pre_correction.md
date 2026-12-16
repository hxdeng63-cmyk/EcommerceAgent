# D02 执行报告（第 3 轮）— D02-review-2（B-06/B-07）定点退修

> 状态：`ready_for_review`（停等同一独立审查者按新哈希复审；不自批、不进入 D03）。
> 本轮仅修 B-06（凭据落盘）与 B-07（FE 行为结论订正）及 N-01/N-02 元数据；环境未重建；**最终轮完整 8 相位 pass，FE 探测实测 307**。

## 修复对照

| 阻断 | 修复与证据 |
|---|---|
| B-01 label | 显式发送 label 头（curl --config stdin）→ 服务端 Label 原样回显并落盘：sent=server=`d02_smoke2_135932a801` match=True；幂等语义未验证已标注（D06 不得默认） |
| B-02 backend 地址/FE 行为 | 【B-07 订正】FE 无 Expect→200 FAILED 拒绝信封（非代理）；**带 Expect:100-continue→实测 307+Location→六项校验（scheme/host/port/path/query/fragment 全过）→剥 userinfo 重建无认证 BE URL→直连真实载入 5 行**；FE→BE 可达性单列成立；原始 Location/头不落盘（归档头已 scrub） |
| B-03 导入响应归档 | 完整 **18 字段**响应 JSON 落盘：`docs/implementation/D02/artifacts/d02_streamload_resp_be_direct.json`（**447B / sha256 `33f37ad900f7d9dd9840052b079cebf41f6defd66ada7895040aebc307903d78`**；TxnId=8014） |
| B-04 backends_alive | 回填实测：restart 后 **BE Alive = 1**、rows=5（json/md 一致） |
| B-05 可重跑 | 每轮 DROP+CREATE 自有探针表；断言=本轮写入量；run1/run2/最终轮（FE307+直连 BE）均 8/8 pass |

## 凭据处置（B-06 订正后）

- **订正**：round1『无真实令牌落盘』表述**作废**——中间调试 cfg 曾把含令牌 config 落盘（2 文件，review-2 证实可鉴权）。
- 两 cfg Authorization 已替换 [REDACTED]（原 sha256 留档 b06_residue_redaction_record.json，与 review-2 fingerprints 一致）；中间调试 config 此后一律 stdin，不再落盘。
- **轮换#2 完成**：old_auth_ok=False / new_auth_ok=True（仅布尔输出）；新值仅存 .env.local（ignored）。
- **全树扫描**（33 文件；模式=当前口令/其 Base64/通用 Basic b64）：唯一命中=deploy/doris/.env.local（合法存放处）；交付物树命中 **0**。

## N-01/N-02 元数据

- run 归档各指各轮：review1_snapshot/=round1 fail 快照；run1.json=round2 第 1 成功轮；prev.json=自动轮替上一轮；**doris_smoke_evidence.json=最终轮（复审对象）**。
- 响应 fields 实际 **18 字段**全录（archive=d02_streamload_resp_be_direct.json）；root 空口令为非阻断边界项，本轮不改。

## 关键结果（最终轮）

- FE Alive=1 / BE Alive=1；version_comment=doris-4.1.5-release-917b20be838
- ETL 直连 BE 载入 **5 行**（label_match=True；TxnId=8014）
- 应用侧 5 行；只读拒写=True；重启后 BE Alive=1 / rows=5

## 复现

`scripts/smoke/doris_smoke.py` 最终轮 8/8 pass（历史轮次归档见 N-01 映射）。轮替链：review1_snapshot/（fail 轮）→ run1.json（第 1 成功轮）→ doris_smoke_evidence.json（最终轮）；.prev 自动轮替。

## 边界

**G0 待独立审批 pass 后由 root 宣告**；未开始 D03；未改全局文档/审批/模型绑定；未递归派发；凭据零打印零落盘（本报告不含任何密码值）。
