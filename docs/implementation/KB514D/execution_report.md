# KB514D 执行报告（真实发布尝试：未成功，如实分列）

- 身份：`producer_session=session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`；`actual_turn=7`；nativePro `yijing/glm-5.4/pro`（root 授权 prompt 所给）。独立 Flash 下一 `actual_turn=8` 只读复验。
- 状态：`self_approved=false`；`ready_for_review=true`；`stopped_writing=true`；**`kb_published=false`**；**`real_embedding=false`**；**`real_retrieval=false`**；`published_current_or_gate=false`；`runtime_compatibility_approved=false`；`local_release=false`；`full_project_complete=false`；`default_chat20=8/20`；G4 未由本任务批准。本机开发交付，未涉及生产部署。

## 结论

单次授权发布在**首条 chunk 添加**处被 RAGFlow 拒绝：`CHUNK_ADD_FAILED code=500`（`entry=metric:expansion:m01_monthly_goods_revenue_delivered_brl`）。产品按协议 fail-closed：无重试、无删除、无激活、未改网络配置。按 grant 的单次发布限制，本次不再尝试。

三项必须分别报：**KB 未发布**（无 current/gate，无 released bundle）；**向量化未发生**（0 个 chunk 被接受）；**检索未执行**（无可检索内容，不借旧 KB 或 SQL 回填）。

## 发布前（全部满足）

- 三份输入 SHA 一致（KB514C 签收、发布 grant、root 批准件）；grant 39 个 witness 全部字节一致。
- 产品 preflight 读取的是 **root 签发的真实批准件** `root-approval-KB514C-aa057a638ecd0f3b`（固定 approval_path）；未使用 synthetic approval；作者未写、未改批准件。
- 只读基线：开发机 RAGFlow 6 个 dataset；目标名 `commerce_kb_514_commerce-kb-514-v1` **不存在**（0 命中）；旧 KB 28/28；M4 评论索引 800/800。

## 单次发布（一次调用，无 crash 注入，未用 CLI publish 分支）

`KnowledgeReleaseV2(BundleSpec(...), rf=真实有界客户端).publish(allow_create=True)`，耗时 0.97s，结果 `REFUSED CHUNK_ADD_FAILED code=500`。

**远端已写（partial，保留未删）**：
- 目标 dataset 已创建：`92dbbfeae0744c30a1b65faed1b192e6`，唯一、名称精确。
- 已上传 1 个 doc（首条 entry）；**0 个 chunk**。

**远端未动**：旧 KB 28/28、M4 800/800 不变；0 次 DELETE；未改共享模型/provider/base URL。

**namespace**：仅 `release/journal.jsonl` 一条 `publish_start`（seq 1，绑定该 dataset）；无 `current`、无 `gate`、无 promoted 文件、无 `releases/`。这表示有发布尝试记录，**不代表**开发机默认已切换（默认未切换）。

## 根因评估（如实区分）

- **已验证**：服务端对首条 `add_chunks` 返回 HTTP `code=500`；产品正确停止。
- **未验证**：服务端 500 的具体 message 没有被产品保留（错误只带 code），现有 artifacts 无法判定原因；**不猜测**。
- **仅假设**：旧 KB 的同形 `add_chunk` 调用曾成功，差异可能在本候选正文长度/内容——未验证（单次限制下未重试）。

## 完整性

grant witness 39/39、protected645 645/645 字节一致；候选 5 文件与批准件未改；49 draft 未改（`publish_ready=false`）；无源码改动；E 内无新字节码；未打开 live 会话库；hosts 文件 mtime 2026-07-09 未动；凭据经既有 `make_client` 内存使用，未复制/哈希/输出。

## 交 root

1. 由独立 Flash 下一回合只读复验 partial 状态（dataset `92dbbfea…`：1 doc / 0 chunk；journal 仅 `publish_start`；旧数据不变）。
2. 如需再次发布须另发 grant（本 grant 单次已用）。
3. 建议先定位 `add_chunks` 500 的服务端原因（需单独授权的隔离试验 dataset；不得对本 dataset 做 DELETE）。
4. partial dataset 保留在开发机，未删除。
