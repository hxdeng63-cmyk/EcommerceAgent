# D06 独立审批记录（review_id=D06-review-1）

- **判定 verdict：`pass`**
- 评审角色：独立 DSH 审批子 Agent（非 root；未参与 D06 执行或修复，不修改执行产物）
- 身份收据：`docs/implementation/runtime/D06_flash_review_dispatch.json` → job `hub-23-mx7vova3` / session `session-213f5a9a-41e0-4e80-875c-0c6467674e9e` / tier `flash` / provider `yijing` / model `MiniMax-M3.1-Flash`
- 受审执行者：docs/implementation/runtime/D06_final_executor_pro_dispatch.json → job `hub-22-mx7sfjz1` / session `session-d51472b8-38a8-4c2d-af53-d91cbf630cad` / tier `pro` / provider `yijing` / model `glm-5.3-flash`
- 评审时间：2026-12-04T02:53:44+08:00

## 判定含义

本阶段（D06 全量导入加分层 ETL 加质量门禁加发布与回退）的验收项全部经独立复算通过，无阻断项。阶段门禁结论为 pass；不代表整个项目上线，也不覆盖 DQ08 评论索引、DQ09 完整跨系统对账与 SQL Agent 链路（G2 通过前不连接）。

## 受审版本

| 字段 | 值 |
|---|---|
| active_data_version | `b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37` |
| physical_db | `commerce_dw_cand_gb1bc516f5a49_r01` |
| physical_generation_id | `rehearsal_b` |
| batch_id | `b_8f61fb4d2d721259_ebecf682` |
| manifest_run_id | `run_f336828313cc` |
| dq10_rerun_run_id | `run_99850d6c5a8a` |
| policy_version | `comparability-policy-v2-conservative-tail` |
| gate_state | `open` |
| pointer_file | `docs/implementation/D06/active_data_version.json` |
| results_file | `docs/implementation/D06/d06_results.json` |
| dq10_file | `docs/implementation/D06/dq10_result_b.json` |
| journal_file | `docs/implementation/D06/release_journal.json` |

> 本判定绑定 fingerprints 中的 docs/implementation/D06/execution_report.json 哈希 fb16b8d6…；该文件或任一绑定文件变更后本 pass 不自动沿用，须重新评审

## 关键指纹（fingerprints）

| 相对路径 | sha256 |
|---|---|
| `docs/implementation/D06/execution_report.json` | `fb16b8d6902d6106ec68eb31fbb94daf116c49221f26fb57fe40c99783032a26` |
| `docs/implementation/D06/execution_report.md` | `b898f9af208b71489354233e6df945f0321b6b887c1b499d692c1692907d4ba9` |
| `docs/implementation/D06/d06_results.json` | `05451567559bf088f0e387f33cfddf46f4d46f8e1f03550edfb82a39d4e2c07a` |
| `docs/implementation/D06/dq10_result_b.json` | `b5e195c5b9b7f6afdd4e01eb123a69361166311050bcf54d0ff7ed9e01ee410c` |
| `docs/implementation/D06/release_journal.json` | `621c216b9a74cd885af1389fd770a69789fa4d8bbc156d82333fde9a00e4317a` |
| `docs/implementation/D06/release_journal_rolledback_evidence.json` | `b320cbb45f0d87e608303efd0bc0dbc421ebdd6a753b53a4b35dabe0f88d9754` |
| `docs/implementation/D06/release_gate.json` | `577d10e76a759728e00407663f43792181636e343d13fbc99343831ac36b0afd` |
| `docs/implementation/D06/release_gate_rolledback_evidence.json` | `4883bd13efbd9d1608376f38de8808f885f946697ff392ce3d6c86875b1d2f9b` |
| `docs/implementation/D06/active_data_version.json` | `60ac1c35b788acb44825c77f696a2bc74882d7e009241926844e9b6d14882a62` |
| `docs/implementation/D06/baseline_a_readonly.json` | `01f792cf438ddb22e771e3b331f9fe3842759d7c4abdba297123c6c15172347f` |
| `docs/implementation/D06/rehearsal_recovery_verification.json` | `d2bc75494dbbd9ede17e9f4aea4f30c1d5934e809ae2018b8997da1e0c0ec59e` |
| `docs/implementation/D06/final_canonical_verification.json` | `cc68495611723db6579616a557c62fa0156b013ae410a3ba8b365f2bb6b40dc1` |
| `docs/implementation/D06/infra_conf_regen.json` | `c66880c458aee591730f1e61489df992f2a85e5d7e6beb381f823d2c75c3ccb7` |
| `docs/implementation/runtime/D06_final_executor_pro_dispatch.json` | `db145dd5b60fa240d8184e413b544f14f25b2ce77b717f8a1d101a7872e04e99` |
| `docs/implementation/runtime/D06_executor_pro_completion.json` | `ad350364aed31a22663d5c91f50722ad3e82b945c69037d6c7f57308c337d063` |
| `docs/implementation/runtime/D06_identity_stability_probe.json` | `b1adb5e0e73da154e7c1786b1876fb2e26ee46520445b4f9ebac595d2f76e13b` |
| `data/warehouse_runs/b_8f61fb4d2d721259_ebecf682/run_f336828313cc/manifest.json` | `f57a6cff9634d8cb88f82cb58d7bd7dd7b9035f521832058dcaf5a97daa17e2c` |
| `data/warehouse_runs/b_8f61fb4d2d721259_ebecf682/run_99850d6c5a8a/manifest.json` | `93ec0149e91a33f1a90d7aefb4b2c873cf8a00d61113dc38bda8210363a29980` |
| `etl/d06_load_doris.py` | `ebecf682509083e43678a5aeacc837297dcf190e7f6420d2d018bcc119af9d79` |
| `etl/d06_transform_dq.py` | `12ac80ee5675a9f0ee129e3d16eaa3e6442cdda49333681f66a10a6cd1102c20` |
| `etl/d06_release.py` | `a2d41b65b9e7efaf373fc4e9f19bbbed7b4f8cb6f52fe028178d1978d7e73add` |
| `etl/d06_dq10.py` | `fedcca046219a3ea6f77e8bb244d3e83248000f0c22123970647110da0f9affb` |
| `etl/identity_d06.py` | `36dd3cfd12b7e65790172f2be376db33aeff1d42776b6f352f79ebc07bbff9b8` |
| `etl/transport_doris.py` | `0d1e082c2166eb02cd3bf11e7660568e58ecb075a102c3a10b61ef592d80a447` |
| `tests/etl/test_transport_security.py` | `32dbe4d2508351d7697957bc621b429c1946139d07ebb70fe5eb49f81179e5e0` |
| `tests/etl/test_d06_lifecycle.py` | `33e2cc817ef841b4cc14625edfd1497f981014a61f307063d22e758f12f518d0` |
| `deploy/doris/conf/fe.conf` | `d1b3c084d66b029ec0a323e8292a634baec18fa4d7c80a55f3b6a4c548731006` |
| `deploy/doris/conf/be.conf` | `1b83a2a71c3772243f00d3a1afc373b3a7025d4fa2200c8ba76909fcbb2cbc65` |

## 逐条验收（C01–C28）

| id | 期望 | 实际 | 结果 | 证据路径 |
|---|---|---|---|---|
| C01 | 评审身份收据 = docs/implementation/runtime/D06_flash_review_dispatch.json；记录真实 job/session/tier/provider/model | 收据 hub-23-mx7vova3 / session-213f5a9a-41e0-4e80-875c-0c6467674e9e / tier=flash / provider=yijing / model=MiniMax-M3.1-Flash，与本会话模型一致；未借用 D06_final_executor_pro_dispatch.json(hub-22/session-d51472b8/tier=pro/model=glm-5.3-flash) 的身份 | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v25_report_integrity.json` |
| C02 | execution_report.json 为合法 UTF-8 JSON；其声明的 16 个证据文件哈希可复现 | 19870 bytes，sha256=fb16b8d6902d6106ec68eb31fbb94daf116c49221f26fb57fe40c99783032a26；UTF-8 严格解码通过、无乱码；16/16 证据文件哈希一致；report.final_state 与 active_data_version.json / release_gate.json 一致 | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v25_report_integrity.json` |
| C03 | 按 D03 已批逐文件证据重算 9 个源文件 SHA256（含唯一 canonical geo 的内容 hash）并逐项比对 | 9/9 与 data/manifests/table_manifests.json 的 tables[*].sha256 一致（含 geo b514f6fc991b9566…；D03 selected_files.geolocation 为 canonical 路径而非 hash，属已批形态，未改动）；CSV 感知逻辑行数 9/9 与 manifest 一致 | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v20_d03_binding.json, C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v03_sources.json` |
| C04 | 逐表比对源 CSV 与候选库行多重集（内容摘要 sum/xor + 计数；空串/NULL 统一规范化） | 9/9 表多重集相等：orders 99441、items 112650、payments 103886、reviews 99224、customers 99441、products 32951、sellers 3095、geolocation 1000163、category_translation 71；无多余行、无缺失行 | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v06_content_ods_orders.json 等 9 份` |
| C05 | 独立按 500000 行窗口重算 geo 分片边界并与 run_f336828313cc/chunks 逐片比对 | 3 片 = [0,500000)、[500000,1000000)、[1000000,1000163)，逐片与源切片完全一致，连续覆盖无重叠；库内 (prefix,lat,lng) 多重集与源相等（组 720154=720154、行 1000163=1000163、摘要一致、差异 0） | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v09_geo.json` |
| C06 | source_row_no 为 0 基稠密唯一；review_key 为零基代理键而非依赖 review_id | items/payments/reviews 的 source_row_no 均 0..N-1 稠密唯一且逐行内容与源同序匹配（mismatch=0）；review_key = rk_源hash16_gi06d 全部匹配且唯一（源 review_id 仅 98410 唯一/99224 行，故必须用代理键） | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v08_trace.json` |
| C07 | 源内嵌换行行与空串字段在装载后逐字节等价；NULL/空串策略如实统计 | 源 reviews 含 3852 行内嵌换行、145903 个空串字段；库内 reviews 摘要与源完全相等（换行与空串均保真）；空串按列类型映射为 Doris 默认空字段即 NULL（orders 4908 变 4908 NULL；products 2448 变 1838 NULL + 610 空串 varchar/text） | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v03_sources.json, C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v06_content_ods_order_reviews.json` |
| C08 | items 明细金额合计与桥表合计在分位上相等（full 与 delivered 两个口径） | full 13591643.70 = 13591643.70；delivered 13221498.11 = 13221498.11（独立 SQL 重算，与执行报告 DQ03 一致）；DWS 与事实 23 个月 revenue/orders 零差异 | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v11_dq34.json` |
| C09 | 各事实/维度/桥表主键唯一性直接计数 | 0 冲突：dwd_fact_order 99441/99441、fact_item 112650/112650、fact_payment 103886/103886、fact_review 99224/99224（review_key）、bridge_cat 99470/99470、bridge_seller 100010/100010、dws 两表 23/23、dim_date 791、dim_category 73、dim_product 32951、dim_customer 99441、dim_seller 3095、dim_geo 19023 均 c==k | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v26_keyconflicts.json, C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v10_dq.json` |
| C10 | 订单到客户、明细到商品、明细到订单 三类左连接孤儿计数 | oc=0、ip=0、io=0（独立重算，与 DQ02 一致） | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v10_dq.json` |
| C11 | DWS 月表与事实重算逐月 revenue(分)/orders 比对 | 23 个月全部一致，diff_months=[]，only_dws=[]，only_fact=[] | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v11_dq34.json` |
| C12 | 按 registry 规则：必要日期缺失/不可解析/实际签收早于下单排除；排除数守恒且 late<=base | delivered_total 96478；miss_est 0、miss_del 8、time_anomaly 0；base 96470；late 6534；96470+8=96478 且 0<=6534<=96470。与 runtime/D06_m13_guidance_correction.json 口径一致（8 为实际签收字段缺失，预计日期缺失 0） | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v10_dq.json` |
| C13 | 按订单计算 payment 减 items.price+freight 的绝对差分桶，且桶总数等于订单数 | buckets equal_0=98092 / lt_1=326 / b_1_10=151 / b_10_100=454 / gte_100=417 / null_items=0；orders_with_payments=99440；桶合计 99440 等于订单数（内部守恒成立，非支付等于明细的相等假设） | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v10_dq.json` |
| C14 | 同批次重跑（loader + transform 两遍）后 23 物理表全字段多重集不变 | DQ10 结果 status=pass、diffs=[]、transform 两遍 exit 0；候选库 23 对象内容与 A 候选逐表一致；ODS 重跑后无变化由 DQ10 的 loader_rerun_ods_diff=[] 与我的源对库多重集比对共同支持 | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v16_m10_approved.json, C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v04_idempotency.json` |
| C15 | label=batch+table+chunk_index；LAE 或超时时先查原事务状态再决定，禁止换随机 label；同批重跑不得增量叠加 | 真实 LAE 已实测：DQ10 重跑(--rounds 1) 对同一 batch/label 得到 FE 真实响应 LABEL_ALREADY_EXISTS 并 relate to txn 20364 status VISIBLE，走 label_state_queried 后 skip_reload，11/11 跳过；跨 run label 集合与 chunk 摘要完全一致；库内行数未叠加 | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v04_idempotency.json` |
| C16 | 按 D04 已批准口径独立计算 Doris 侧 9 metric_id，并与 MySQL 实算及 D04 已批 oracle 三方比对 | 9/9 相等：m01 13221498.11；m02 96478；m04 注册精度 2dp 相等（MySQL 137.041586 / Doris 137.041585，原始差 1e-6）；m01_monthly 23 月零差异；m11 1273 行 cat_rev 与 share 零差异；m13 late 6534/base 96470/excl 8/0；m15 98673 单代表 avg 4.0864；x01 99224 行 avg 4.0864；m10 见 C17 | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v13_mysql_oracle.json, C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v14_doris_oracle.json, C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v15_compare.json` |
| C17 | M10 比对基准须为 comparability-policy-v2-conservative-tail 的已批 oracle，且 23 个月逐月一致 | 基准=D04/v1_source_m10.json + m10_policy_v2_results.json(policy_version=comparability-policy-v2-conservative-tail)；Doris 23 个月 revenue/comparable/mom_pct(4dp)/coverage_status 全部一致，可比链 17 个月完全相同；2018-08 保持 tail_coverage_unverified 且 mom_pct=null。附带观察：MySQL 侧 6 位小数再取 4 位会使 2017-07 出现 0.1414 与已批 0.1415 的双重进位差，属 D04 MySQL 侧舍入，非 D06 缺陷（Doris 与已批源侧 oracle 一致） | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v16_m10_approved.json` |
| C18 | 注入失败点后须非零退出、旧活跃版本保留、指针与门禁回滚恢复，最终发布成功 | failpoint 发布 exit 4（fail_closed，converged=true，恢复 dws_logistics_monthly 与 dws_sales_monthly，pointer_restored）；recover --direction rollback exit 0（restored 空，幂等）；合法发布 exit 0（released，4 切换 + 1 跟随）；显式回退 exit 0（4 视图恢复 + pointer_restored + gate=closed）；最终发布 exit 0（gate=open，pointer=B，live_graph consistent） | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v25_report_integrity.json; 9 份日志 sha256 逐一复算一致` |
| C19 | 全部 5 视图（含 ads_v_sales_overview 传递跟随）的完整依赖终点必须同为本次候选的物理表 | 独立解析实库 SHOW CREATE VIEW：dws_sales_monthly 到候选 dws_sales_monthly_v1；dws_logistics_monthly 到候选 dws_logistics_monthly_v1；v_order_logistics 到候选 dwd_fact_order；ads_v_category_ranking 到候选 bridge_order_category；ads_v_sales_overview 经 commerce_dw.dws_sales_monthly 到候选 dws_sales_monthly_v1。5/5 终点均在 commerce_dw_cand_gb1bc516f5a49_r01（4 直接 + 1 传递） | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v02_views.json` |
| C20 | A 全程只读；最终复核 23 表行数与内容摘要及列集合与已批基线一致 | 23/23 表 rows + content_sha256 + columns_hashed 与 baseline_a_readonly.json 完全一致；10 项 key_metrics 全部一致；A 与 B 两候选逐表内容（仅排除 batch_id）23/23 完全相同，差异解释为批次身份列，符合 ADR-002 | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v17_A_immutable.json, C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v21b_AB_diff_batchid_only.json` |
| C21 | 本阶段不得连接 SQL Agent | etl 下 *.py 中 SQL Agent 引用数=0；未建立任何 Agent 链路连接（执行报告 boundaries_not_claimed.agent_chain 亦如实声明） | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v18_security_sweep.json` |
| C22 | DQ08 评论索引与完整跨系统 DQ09 属后续索引阶段，本项不得标为已通过 | quality_gates_current.dq 仅 8 项（DQ01-07 与 DQ01_geo_content_integrity_double），DQ10 单列；DQ08/DQ09 在 boundaries_not_claimed 中明示未执行；全文无全部十项通过的表述 | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v25_report_integrity.json` |
| C23 | 测试须隔离：不得意外触发真实装载或业务写入；loader CLI 与真实函数 mock 覆盖须保留 | 静态确认 tests/etl/test_transport_security.py 唯一 subprocess.run 为 Temp 镜像 CLI（镜像内先写假 hold，check_root_hold 首行 SystemExit）；无 .main() 直调、无 DB 连接。独立实跑：transport 57/57 PASS(exit 0)、lifecycle 86/86 PASS(exit 0)（含 T12a 同输入稳定、T12b 与 T12c geo 漂移阻断、T12d 契约变化改身份） | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v25_report_integrity.json; 复跑输出 exit 0` |
| C24 | 传输语义不回退；产物与日志不得残留认证值 | 9 份执行日志 sha256 全部复算一致且无凭据样式命中；112 个 D06/runtime/manifest 产物文件按当前 DORIS_ETL_PASSWORD 与 DORIS_APP_PASSWORD 实际值扫描：0 命中；transport 模块仍强制 stdin 凭据、host/port 白名单、url userinfo 剥离、有界 tmpfs、精确容器回收 | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v18_security_sweep.json` |
| C25 | 原 MySQL 只读；源文件不删改；历史候选库保留可追溯 | MySQL 仅 SELECT（8 张 olist_* 行数与源 CSV 完全一致：99441/112650/103886/99224/99441/32951/3095/71）；9 源文件 hash 未变；集群仍保留 19 个历史候选库（含 g961ea14、g92b4a74、g70bb02e2 与 A gd6028d62）未删除；主库 commerce_dw 仍 34 对象（D05 样本 + 6 个 D02 探针），D06 未写入主库 | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v22_dbs.json` |
| C26 | 同输入重试身份不变；仅 geo 内容变化身份改变并触发源漂移阻断；契约或 ETL 语义变化身份改变 | identity_d06.candidate_db 连续两次返回同 db/dv（b1bc516f…，stable=true）；geo 漂移使 precheck all_match=false 且候选被拒（transport T12b/T12c 独立 PASS）；契约变化产生新身份（transport T12d PASS）；manifest.identity_inputs 绑定 raw_snapshot_hash 与指标/覆盖/oracle/m13 契约、DDL 模板、6 个 ETL 语义 hash，均与当前文件一致 | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v19_identity.json` |
| C27 | FE 堆参数生效、配置可读、无 BOM、原值保留、无重复 priority_networks、只重启本项目 FE/BE | 实库进程参数 java -Xms1024m -Xmx2048m（InitialHeapSize=1GiB、MaxHeapSize=2GiB）；容器内 fe.conf 与 be.conf 为 UTF-8 无 BOM、LF、端口/网络/存储原值保留、priority_networks 单一生效行；FE/BE RestartCount=0、内存 3g/7g 不变、镜像 4.1.5 不变；FE http 200 存活 | **pass** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v24_lineendings.json` |
| C28 | 当前结果与清单须有唯一权威指针；旧结果须显式 superseded，不得继续自称 current | 当前指针唯一：active_data_version.json + release_gate.json + release_journal.json 三者 DV 与库一致，并与实库视图图一致；d06_results.json 与 dq10_result_b.json 为 current，历史件已改名 *_superseded.json。但 docs/implementation/D06/d06_progress.json 仍自称 state_now 且写 g961ea14 与旧 release.py 哈希，未标 superseded（见 NB-03） | **pass_with_finding** | `C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v25_report_integrity.json` |

## 阻断项（blocking_findings）

无。全部 28 条验收项均经独立复算/实跑通过。

## 非阻断项（non_blocking_findings）

### NB-01（high-non_blocking）loader --rounds 2 的第 2 轮为本地合成 LAE，且持久 manifest 将其标注为 FE 响应
- **实际**：etl/d06_load_doris.py 第 285-286 行在 rnd 大于 1 时直接构造 Status=Label Already Exists 与 ExistingJobStatus=FINISHED，不发 Doris 请求；随后第 297-306 行把状态改写为 Success 并写入 label_state_queried=FINISHED（FE 响应）。权威 manifest run_f336828313cc 中 9 个表的第 2 轮分片因此带有不实的 FE 响应出处标注，execution_report 也把 round2 11/11 LAE skip 作为幂等证据列出。
- **为何不阻断**：该轮无数据影响（第 2 轮实际加载 0 行，库内行数与源完全一致）；幂等与不增量叠加这一验收属性已由真实 FE 响应独立证明：DQ10 重跑 run_99850d6c5a8a 对同一 label 得到真实 LABEL_ALREADY_EXISTS（txn 20364，status VISIBLE）并走查询原事务后 skip_reload（见 C15），且跨 run label 集合与 chunk 摘要一致。
- **须修正**：下一版报告须如实区分本地模拟轮与真实 LAE 轮；manifest 不得再把合成轮标为 FE 响应（或显式标注 simulated=true）。若 D07/D08 拟把该批 manifest 第 2 轮条目当作已向 FE 复核原事务的证据，则须先完成该修正。
- **证据**：`C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v04_idempotency.json; etl/d06_load_doris.py 第 285-306 行`

### NB-02（medium-non_blocking）infra_conf_regen.json 记录的 fe.conf 新版哈希与字节数不可复现
- **实际**：证据文件记 fe.conf new 为 2903 bytes / sha256 957deb57bcd4f4966c7b20cd070cfbb09297473f486a678473430bfd560b441e；仓库 deploy/doris/conf/fe.conf 实为 2753 bytes / d1b3c084d66b029ec0a323e8292a634baec18fa4d7c80a55f3b6a4c548731006，容器内生效副本为 2678 bytes / d79f3d81ac3475204f20176a1efe09d6b6329e0ef866292650eb7b1d2337ecd5。记录值与两者均不符；be.conf 的记录值 1b83a2a7…（4848 bytes）与仓库及容器完全一致。
- **为何不阻断**：实质要求已独立实测成立：容器内配置 UTF-8 无 BOM、LF、端口与网络与存储原值保留、priority_networks 单一生效行、FE 进程实参 -Xms1024m -Xmx2048m、RestartCount=0（见 C27）；不影响数据、发布状态或安全性。
- **须修正**：将 infra_conf_regen.json 的 fe.conf 记录更新为实际值并区分仓库副本与容器生效副本，或显式标注该条目已被取代。
- **证据**：`C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v23_conf_diff.json, C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v24_lineendings.json`

### NB-03（low-non_blocking）d06_progress.json 仍自称 state_now 且内容已过期
- **实际**：该文件（turn 48，00:24）仍以 state_now 描述 B 已装载为 g961ea140620f_r01/run_4ecaad028f52，并记录旧的 d06_release.py 哈希 cb0a14f276ed319d…，与最终 active=B(b1bc516f…) 及 release.py a2d41b65… 矛盾；未改名、未标 superseded。
- **为何不阻断**：execution_report 的 real_faults_and_fixes 已如实披露该文件曾经的不实声明；当前权威指针唯一，历史结果件均已改名 *_superseded.json。
- **须修正**：将 d06_progress.json 标记为 superseded 或改名，以满足旧字段不得继续自称 current 的报告一致性约束。
- **证据**：`C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v25_report_integrity.json; docs/implementation/D06/d06_progress.json`

### NB-04（low-non_blocking）本批 manifest 未纳入 Doris 基础设施配置哈希与运行 profile
- **实际**：manifest.identity_inputs 仅含 raw_snapshot_hash、指标/覆盖/oracle/m13 契约、DDL 模板与 6 个 ETL 语义 hash；不含 fe.conf 与 be.conf 的前后哈希及当前运行 profile（root 衔接补充曾要求纳入本批 manifest）。
- **为何不阻断**：data_version 的数据语义绑定完整且已复算一致；配置不参与数据内容，不影响本阶段任何验收项或已发布快照的内容正确性。
- **须修正**：若要让 active_data_version 同时充当环境指纹，须在后续修订中把配置哈希纳入身份输入；否则应在 manifest 中显式声明其只覆盖数据语义。
- **证据**：`C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v19_identity.json; data/warehouse_runs/b_8f61fb4d2d721259_ebecf682/run_f336828313cc/manifest.json`

### NB-05（low-non_blocking）仓库 fe.conf 为 CRLF，而容器生效副本为 LF
- **实际**：deploy/doris/conf/fe.conf 2753 bytes 含 75 处 CRLF；容器内 /opt/apache-doris/fe/conf/fe.conf 2678 bytes 全部为 LF，两者文本逐行相同。
- **为何不阻断**：实际生效的是 LF 版本（满足 UTF-8 无 BOM/LF 要求），且 compose 明确不再 bind-mount conf（注释亦说明 CRLF 会破坏 bash 解析），不存在被 CRLF 覆盖的运行路径。
- **须修正**：仓库工作副本统一为 LF，消除仓库副本与部署件不一致导致的误判风险。
- **证据**：`C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v24_lineendings.json`

### NB-06（low-non_blocking）首次发布失败（无旧活跃版本）分支未单独实测
- **实际**：已实测的失败路径（failpoint 发布与显式回退）均存在旧活跃版本 A，验证了失败时恢复旧定义加指针复原加门禁关闭；首次发布即失败且无旧活跃版本、入口保持关闭这一分支未单独触发实测。
- **为何不阻断**：发布器对未收敛或校验失败一律 fail-closed（独立回归 lifecycle 覆盖 fail_closed 分支，缺 manifest 的 CLI 发布实测返回非零），失败时 release_gate 记录 gate_state=closed。
- **须修正**：可在后续阶段补一条空指针首次发布失败演练以补全覆盖。
- **证据**：`C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23/v25_report_integrity.json; docs/implementation/D06/release_gate_rolledback_evidence.json`

## 未验证 / 不在本阶段范围

- DQ08 评论索引（本阶段不执行，属后续索引阶段）
- DQ09 完整跨系统与知识库对账（本阶段不执行）
- SQL Agent 链路（G2 通过前不连接；本阶段未连接）
- 冷启动或空集群 bootstrap 未实测（执行报告已如实标注）
- D07 客户端对 active_data_version 与白名单视图契约的真实消费与校验（属下一阶段）
- 本次评审未复现历史 4 次 FE 重启的成因，仅确认本阶段 FE 与 BE RestartCount=0；不声称重启全为 OOM

## 审查历史

### 第 1 轮 — 2026-12-04T02:53:44+08:00
- 评审者：/root 派发的独立 DSH flash 子 Agent（hub-23-mx7vova3 / session-213f5a9a-41e0-4e80-875c-0c6467674e9e / tier=flash / provider=yijing / model=MiniMax-M3.1-Flash）
- 事件：D06 全量导入与质量门禁独立审批第 1 轮
- 受审产物：docs/implementation/D06/execution_report.json、.md、d06_results.json、dq10_result_b.json、release_journal.json、release_journal_rolledback_evidence.json、release_gate.json、release_gate_rolledback_evidence.json、active_data_version.json、baseline_a_readonly.json、manifest(run_f336828313cc, run_99850d6c5a8a)、etl/*、tests/etl/*、deploy/doris/conf/*、源 CSV 九类、Doris 候选库与主库、MySQL deep_search
- 方法：逐项独立重算与重跑：9 源 SHA256 与行数、9 表内容多重集、geo 分片与多重集、追踪列、DQ01-07、DWS 对账、9 metric oracle（MySQL 实算与 Doris 与 D04 已批 oracle）、M10 policy-v2、A 不可变、A/B 差异、5 视图端点、发布与回退日志、隔离测试静态分析后实跑、凭据残留扫描、身份三证
- 结论：pass
- 阻断 0 项 / 非阻断 6 项
- 备注：本轮未修改任何执行产物；仅写入 docs/implementation/reviews/D06_review.json 与 .md；核验脚本与明细留在系统临时目录

### 第 0 轮 — 2026-12-03T20:34~21:31+08:00
- 评审者：独立 DSH flash 安全专项评审
- 事件：D06 安全专项先后 2 轮（D06_security_review_1.json 与 D06_security_review_2.json）；结论仅覆盖安全修复放行，非本阶段整体验收
- 结论：安全专项放行（非 D06 全量导入验收结论）
- 备注：该放行发生在 root hold 生效期间；本轮 hold 已不存在、代码已变更、发布已发生，故不复用其结论：相关安全项已按当前代码与当前发布状态重新独立核验（见 C24）

## 独立核验明细（系统临时目录，非仓库产物）

- 目录：`C:/Users/ADMINI~1/AppData/Local/Temp/d06_review_hub23`
- 文件哈希（34 份）：

| 文件 | sha256 |
|---|---|
| v01_doris_structure.json | `3a41a234d1fe3a09a09dc0e8dcb3dcc4ed40d5f0af9da6c99ce720e73129fb58` |
| v02_views.json | `17a7bfdff9d2433e4a7428c9ca207e4ecb4ee048f4be23d05dc0352f3ed4296f` |
| v03_sources.json | `e21b119441a985d69b874b5b9841c82b316d74e2fb30ee441f3fbab423064a5e` |
| v04_idempotency.json | `563af3c99c4912056dd9f6f97cdb8fbf16ac98b1e0abee2c76e690f94afaa846` |
| v05_schema.json | `d5bd53bf557ecb7b4568acd64061a5913ee5d119f888091813d39275306eb2ba` |
| v06_content_ods_category_translation.json | `1a71938c0c437ce3279d67d0fe4f36e383912a9342bc9e9750acb12cd3ede218` |
| v06_content_ods_customers.json | `2f1f4969a8188f061430dba7ec4f37067c19513a5f07fc1ad75e9f06bd3bcd13` |
| v06_content_ods_order_items.json | `0278885d2f53eacaac2f67979298bda6778c209e1aca31a0c2303b4b55f5de95` |
| v06_content_ods_order_payments.json | `26edd6fe09c6bfe904e4f523490eb6cc62e0b0b32cc82dc8b36bb69b02141c9d` |
| v06_content_ods_order_reviews.json | `24b8c5516ee7719eb71a583b6c216719f9a47c894f21489d8144a543e2c3c44a` |
| v06_content_ods_orders.json | `3e903836c7e3b2d8cbea68942f44135e9b76cbb9b4580de7182b57eb936156ca` |
| v06_content_ods_products.json | `7114516b172b727830171d33eeecefeecb89b13e544d517792bc421cdecb9d3e` |
| v06_content_ods_sellers.json | `07ff59db27f9bbba48ac9e48dfc550cd902a8660f64395a668188b2a66f60886` |
| v07_diff_ods_order_reviews.json | `96bc129a5bddc673922a07fe28159e3494c0bae004006c735a159623c5dc5e3c` |
| v07_diff_ods_products.json | `13bb4070faf849d94acace1a8da0ac998973e2d010dfff384599ea375eaea80e` |
| v08_trace.json | `f2ad1ce1e0a801fd3d39f45330191e4622f1cb712f376dc3823142b812afd5c0` |
| v09_geo.json | `ff4b3ee67218c1d6e9d767a60592da781a0a4a28103a1e27a063c5520a4d7514` |
| v10_dq.json | `3403b212791a39ae88f9fa0ebbec174e029bc24a5a43caae0b53b5a0d6a1bbd2` |
| v11_dq34.json | `9a0ebc80a7508a606ae8c8f84b924b67070b2cf1cf7ccf1a25fb77a4fedfd93e` |
| v13_mysql_oracle.json | `714efe570b2e7cca7344786e5b2cf093495de3f108f92900c6115a62cfc89d4a` |
| v14_doris_oracle.json | `ab0ff00430abb0be5e64794f6adc69843e095cfdf066f9338ff0fb075387f4b3` |
| v15_compare.json | `3b909b8f9d791b7eb893e66fc1ad4ba4a2419980ddc19e7b0b35282a89800ed3` |
| v16_m10_approved.json | `e3fb099761a1d3f8217df5b763cbca7c37f72381a629bca72363d1e23514e5b7` |
| v17_A_immutable.json | `8b77144199f7af1b911f7bab6743bd4cb660a7b05d1218aa93ef11461ad51354` |
| v18_security_sweep.json | `1d2677e5a66e128aa66c2858f69714d287e40c2256a46d0883de22cd783867f8` |
| v19_identity.json | `b01d32453e75a9596ed729b17a97102726c93adc0986bcd2ea85f630ed45b5d2` |
| v20_d03_binding.json | `d04b87e049ff63bb9006740983c295f484eb030ff137b64803f53b759b3aaed4` |
| v21_AB_diff.json | `9e8c9623817e3134324fa8942aef00150ad2b9104a26c7d270230cdd7ba22bfc` |
| v21b_AB_diff_batchid_only.json | `9e8c9623817e3134324fa8942aef00150ad2b9104a26c7d270230cdd7ba22bfc` |
| v22_dbs.json | `de5dd1f854d5a64d45daf78d8a216bbaa5aa7b3ff8fa266dfce76c5ed6643a53` |
| v23_conf_diff.json | `cc528afe97783b8ec28fbc295824f5efdbb48b76c6c6c621af99c6a9baf395f7` |
| v24_lineendings.json | `4343f27c9abeeda376cd8f3fd8fc8fa5c19336c9bf4d30e47b4457ca1ab83d0d` |
| v25_report_integrity.json | `399f450d469b3beee5b06a628e90ff53d6c3f8bfdbaccb5d4306f764acb34ba7` |
| v26_keyconflicts.json | `c6065ca906b131a2ab99fa95bc730ae2d503fa0c494618843815025b84f6fc4d` |

## 评审边界

- 仅审 D06 当前阶段；未修改任何执行产物、源文件、数据库或已批件
- 对 schema、源数据与业务表全程只读，未做任何写入；未运行会覆盖已批 D05 工件的装载器
- 未重启 Docker Desktop 或任何其他栈；仅只读 docker exec 与 docker inspect
- 在静态确认隔离后才运行 tests/etl/test_transport_security.py 与 tests/etl/test_d06_lifecycle.py；未在仓库创建或移除 root 真实 hold
- 不启动下一阶段，不自行宣告整个项目上线

