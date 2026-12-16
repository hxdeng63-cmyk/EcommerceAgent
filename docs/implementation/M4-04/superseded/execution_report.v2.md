# M4-04 执行报告 v2（M4-04 候选约束索引与检索）

- 报告版本：**2**（v1 已字节归档 superseded/；权威=execution_report.json，本 MD 为机械生成视图）；generated_at=2026-12-04T15:18:09+08:00
- ready_for_review=**True**；awaiting root 派不同会话 flash 独立审批；NOT self-approved；不自开 M4-05
- 执行者：04 同会话续办（origin `hub-2-mx8hm9eq` / session `session-da2c37a1-8b36-4e57-91d3-f82b45f0edfc` / pro/glm-5.3-flash/yijing）

## transport 收口（root 定点补充）

- **真实反例更正**：root 隔离实测（sha `a5cbc25bc93cc080…`）：socket.setdefaulttimeout(0.05) 下 SDK get 对 0.25s fakeHTTP 仍 200/0.25s；显式 requests timeout 才有界——v1 '30s 有界（socket 意义为真）'表述被推翻，辅助 advisory v2 已自纠，本轮按反例语义实现并测试锁定
- **实例级适配**：实例级覆写 RAGFlow 五个传输方法（SDK 全模块经 self.rag 实例方法发请求→全链生效；不改 SDK 包/类/全局）；timeout=(10,30) 显式 per-request，(0,30] 硬上限；专用 Session trust_env=False（代理截胡防线）
- **GET**：重试≤3（仅传输类错误）+总预算 45s；**变更型 POST/PUT/PATCH/DELETE 不暗重试**：超时/中断→TransportUnknownOutcome（结果未知），由 reconcile/受控审计回读后决定重发
- **脱敏**：错误仅类型/状态/去 query URL；注册 secret/Bearer/键值形态全掩码；零 headers/keys/raw auth 错误出模块
- **fake HTTP 负控 12 项**：GET 次数/预算、POST 恰 1 次命中、EOF/超时脱敏零泄露、实例作用域（SDK 类未被改）；全部短超时隔离，不等真实 30s、零模型调用
- 全局 socket.setdefaulttimeout 已从 build/retrieval 路径移除（grep 验证）；corpus/index identity、dataset/doc/chunk **零重建零重嵌**（run2 kept=800/added=0 复用证明）

## NB01-03 收口与索引构建（同 v1，续版有效）

- NB01/NB02/NB03 closed（消费者逐行判据/归档字节自证/corpus_version 链绑定；单测锁定）
- dataset `m4_review_corpus_v1`（162c16d3d4de4b49b5b2ac6491170773）800 文档×1 logical chunk；ES 实测 q_1024_vec dims=1024、业务 chunk 存储向量 len=**1024**
- pointer seq=2（单调）+ gate 绑定 corpus_version/manifest/seq/d6 + journal released；受控快照审计 800/唯一/单版本

## 构建实录叙事 v2（以机器实录为准）

- **首次 EOF 失败**（root 旁存）：`runtime/M4-04_observed_build_attempts/40b66df910f42dc3.json`（sha `40b66df9…`）+ observation 记录；gate 保持 closed 拒读
- **中间走廊机器实录**：kept=57 / added=743 / stray_deleted=742——**文档有 chunk 数≠已验证 logical mapping 数**（good=review_key/order/score/正文 sha 四重校验；parser 残留按内容校验删除）
- **终态权威**：run2 kept=800/added=0/stray=0 + RAGFlow 800/800 + index_map 审计 800 + mapping 逐键核验 800 键
- 续传=transport-only：同 identity/dataset/doc/chunk，未重嵌 800/未重建 KB

## 检索（候选约束先行；v2 复验通过）

- 适配后真实复验：P1_zh=True / P1_pt=True；**G4** 候选外干扰=102、证据全在候选内且非空；空候选/未知键短路；无效 doc_ids 0 返回；漂移拒（INDEX_NOT_ACTIVE）；注入扫描 0 命中
- 覆盖率仅批次范围：{"category_single": 71, "category_multi": 132, "purchase_ym": 53, "delivered_only": 716, "window": 53}；只称已索引候选范围 TopK

## 测试与命令

- tests/m4 全套 **95/95 OK**（02 22 + 03 corpus 45 + 04 retrieval 16 + transport 12）
- 命令/失败迭代如实记录（fake 服务器三类修复：handler 构造/路径前缀归一/query 剥离；适配器 Session trust_env 代理防线）——详见 JSON

## 偏差（如实）

- 03 绑定件 docs/implementation/M4-03/m4_corpus_verify.json 被 04 兼容回归覆写
- index run1 完成实录被 run2 同文件覆写（快照复制晚于覆写）

## 边界（未执行/未改动）

- 不动 03 已批语料/reports/review/注册表/v2 视图与全部 02 面（pinned SHA 校验通过）
- 不动 M4-01 probe dataset（2doc/3chunk 实测保持）；不动旧电商 KB/助手；不改 D6 pointer/gate/ETL
- G4 未放行：不输出带评论证据的业务综合结论；05 阶段才可经已批读投影消费
- reranker 未配置不用（不伪称重排）；metadata_condition 不用（inconclusive）
- translation/topics 不做；检索覆盖率仅批次范围口径
- 不写 reviews/global HANDOFF/catalog/rootledger；不派子 agent；不改模型/provider 绑定
- 凭据零打印零 argv（ES/RAGFlow/Doris 凭据仅进程内存读取；Authorization 仅白名单摘要）
- 不改第三方 SDK 包/其它服务/provider/model 绑定（适配仅本实例属性层，测试锁定）
- transport-only 跟进未重嵌 800/未重建 KB/未改 identity/dataset/doc/chunk（run2 kept=800/added=0 证明）
- 03 已批 corpus/模块（除已授权归档升级件）零改动；原 02 文件/D6/D7 保护零改动

## pinned 字节校验（含 root 旁存件）

| 路径 | sha256（前16） | match |
|---|---|---|
| docs/implementation/M4-04/superseded_M4-03/services/m4_release.py | `cc9bba73989fd692…` | True |
| docs/implementation/M4-04/superseded_M4-03/tests/m4/test_corpus_release.py | `908c109c09c22360…` | True |
| services/m4_corpus_client.py | `e9a523697bd3b8bb…` | True |
| data/processed/m4_reviews/corpus_manifest.json | `575822ec5910f849…` | True |
| knowledge/generated/m4/release/manifests/corpus__9b660bc6.json | `575822ec5910f849…` | True |
| docs/implementation/runtime/M4_sdk_timeout_counterexample.json | `a5cbc25bc93cc080…` | True |
| docs/implementation/runtime/M4-04_observed_build_attempts/40b66df910f42dc3.json | `40b66df910f42dc3…` | True |

