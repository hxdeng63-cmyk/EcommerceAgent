# ADR-002：D06 导入 label 配方与批次身份数据（root 衔接落实）

- 状态：Accepted（装载步骤因 D06_security_hold 暂停——本 ADR 为设计记录，运行证据待 hold 移除后补）
- 日期：2026-12-03

## 决策

1. **label 配方**：`{batch_id}_{table}_{chunk_index:03d}`——batch_id 已含快照+转换代次，故天然避免跨表标签碰撞；同批重跑同 label → Label Already Exists(FINISHED) → 幂等跳过。
2. **batch 身份**：`b_{raw16}_{etl8}`——raw16=九类实际文件 sha256 确定性序列化的 raw_snapshot_hash 前 16；etl8=装载器脚本 hash 前 8（转换代次）。同输入同代码重试身份不变；ETL 语义变更→新批次可重导（真实演练：source_row_no 列加入触发新代次）。
3. **data_version** = sha256(json{raw_snapshot_hash, metrics_contract_sha256, ddl_template_sha256, etl_semantic_sha256})——绑定已批指标/清洗契约、静态 DDL 模板与 ETL 代码；不含运行时间/凭据/随机 run_id/报告。
4. **长期幂等**：批次 manifest（data/warehouse_runs/{batch}/{run}/manifest.json）承担；run_id 每次尝试独立；中断以 INTERRUPTED 标记+chunk/label 留存恢复。
5. **发布**：维护窗口切 active_data_version+白名单视图；非天然原子——失败保留旧活跃版本；**首次发布无旧活跃版本时入口关闭**（如实记录）。
6. **凭据**：仅 stdin（curl --config -，docker -i）；FE 307 头容器 tmpfs→进程内存；manifest 只存 redirect 六项脱敏。D02 smoke 仅导入路线参考，不替代通用加载器/幂等/发布实测。

## 后果

- 转换代次变更会新建批次（旧批次数据由显式 TRUNCATE 重建流程管理——开发期；发布后走版本回退）。
- DQ08/完整跨系统 DQ09 留索引阶段；本项不标全部十项 DQ 通过。
