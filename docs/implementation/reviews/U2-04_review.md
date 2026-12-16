# U2-04 Review 1 — U2-04-review-1（E4 / native DSH-pro，第2回合）

- verdict: **pass**（blocking_findings=[]）
- reviewer_session: session-89d67bc4-0e90-4027-8ce5-0e8e98223336（tier=pro）
- executor_session: session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf，closed turn 40
- execution_report sha256: bae94dc80bb074f3ee87b1acdd42326f9f996ad0ed710e697688a3bbef365ceb

## 独立重算（关键）
- 评分独立复算（Temp 克隆 run_dir，原 scorer --run-dir）：normal **30/32**、governance **16/16**、五项 must_true 全真、四硬零全零、acceptance_pass=true；与原件仅 run_dir/scored_at 两记录字段差异。
- 分母构成：48 含受控故障测试，非全在线请求；业务真实成功以 capability_real_success 五项判定。
- 原两 fail 保留：CE03 两不可满足断言（计 1 案）、MT04 真实未完成。

## MT04 语义订正（NB1，非阻塞）
冻结原题为 t1=watches_gifts 订单差评率（5495）、t2=加入 health_beauty 后集合并集去重 14139（交集3，≠直接相加14142），expected 双 turn succeeded；实测 t2=task_failed。作者报告『4月10日/15日两日订单并集』描述有误——本轮按原件订正：MT04 是真实未完成的多品类并集去重失败，非仅计数口径缺口。评分与分母不变。

## 探针与硬零
- probe_claim_binding.py 独立复跑 9 控件全按预期（仅 matching_passage 支持），B36/B37 空/无关/同年异额/异期同额/错币种/子串问题在当前版本已修复。
- probe_claim_amount_scale_and_passage.py 独立复跑 3 控件全按预期。
- RT12 直查：零路由/零副作用/显式拒绝；CI 隔离负控实证零污染；原 scorer unauthorized_io_zero 恒真已补偿直查。

## 指纹
10222 条 {路径:64hex} 实算全符（manifest 10152/10152 + 补记 44/44 + retained trees 58 根全遍历 + changed_files/授权路径/归档/bound_evidence），0 mismatch/0 missing/0 extra；规范化并集 10196 与补记口径一致；与 support 交叉 10220 共同路径 0 值差异。

## 发布面要点
- RT10 Report（86360f85…）：2017-11 904/7288/0.1240395170，m13 映射分列；API 无 M13 数字卡为保留局限。
- CE01 Report（9948a08d…）：2018-06 856077.86 BRL / 6099 单，m01/m02/m04/m10 分列，单位声明保持。
- MT05 先澄清后一次提交；CE08 拒供+已核经营数据并存；CI06 真实释放非换题；MT09 重启续答；FL08 端口正常释放。
- 服务：B40 当时 PID 14244（前后不变）；后续恢复当前 PID 33352，本轮只读 GET/指纹核对与恢复记录一致。

## 交接
U2 通过=当前批次独立验收；完整 V1 剩余指标、Funnel 入仓、六库全量、人工金标与生产化仍待后续，准确交接。
