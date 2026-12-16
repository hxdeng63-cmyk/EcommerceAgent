# ADR-003：D06 候选隔离=独立候选库 commerce_dw_cand（工程调整记录）

- 状态：Accepted（root 允许的 ADR 工程调整——独立候选库已实施且有隔离优势；非形式返工）
- 日期：2026-12-03

## 决策
1. 目标映射唯一：loader 连接/stream endpoint/label_state/transform/DQ 全部显式 `commerce_dw_cand`；发布=主库 5 稳定视图定义切换为跨库指向 cand 候选表（视图名/入口不变）。
2. 白名单：loader/transform `ALLOWED_DB={commerce_dw_cand}`；`--schema` 其余值 SystemExit 拒绝；主库 commerce_dw 硬拒绝 TRUNCATE/重装。
3. transport：validate_redirect 按 `被批准 db+table` 精确路径（/api/commerce_dw_cand/<table>/_stream_load）。
4. 凭据 stdin/有界 tmpfs/curl 硬超时/精确容器回收/响应净化——零回退。
5. 失败/旧 cand 装载记录为 excluded 未发布（保留审计），不批量删库。
6. D07 兼容：SQLAgent 仅按主库视图 GRANT（5 稳定视图）——cand 库不向 app 开放；切换后视图定义已指 cand，GRANT 面不变。

## 后果
- 跨库视图依赖主库→cand 存活；回退=恢复视图原定义（journal 持久 old 定义）。
- 单库方案（23 候选表重命名映射）作废——避免与 dws_*_v1 重名/旧试跑状态混淆。
