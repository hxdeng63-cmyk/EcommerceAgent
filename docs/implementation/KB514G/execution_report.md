# KB514G 执行报告（恢复发布：新 namespace 53 条已真实发布 / embedding / 三类检索通过）

- `producer_session=session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`；`actual_turn=10`；nativePro `yijing/glm-5.4/pro`（root 授权 prompt 所给）。
- `self_approved=false`；`ready_for_review=true`；`stopped_writing=true`。
- **`kb_published=true` / `real_embedding=true` / `real_retrieval=true`**（三项分别按证据，见下）。`default_activation=false`；`local_default_metric_coverage=8/20`；`local_release_approved=false`；`local_release=false`；`full_project_complete=false`。
- 成功的含义**仅限**：新 namespace 的 53 条知识实际发布、embedding、三类检索通过。默认入口、会话选择、本机组合激活另由 root 联调批准。M6 六类 / 评论扩容仍未齐。

## 发布前（全部新验）

- 四份输入 SHA 一致；grant 85 个 witness 全量一致。
- 容器 `docker-ragflow-cpu-1` 身份/镜像/运行态与 grant 一致；`/etc/hosts` SHA == `dcd3d085…`；**无任何新网络变化**。
- 双命名 DNS：AliDNS `223.5.5.5` 与 DNSPod `119.29.29.29` 均仍含 `47.238.75.100`（任一缺失即停的规则满足）。
- TLS：宿主侧 TLSv1.3 / DigiCert 链 / `check_hostname`；**容器侧** `openssl s_client -verify_return_error -verify_hostname` → `Verify return code: 0 (ok)`，`curl --resolve` → `ssl_verify_result=0`。未用任何 insecure 选项。容器确实有 openssl 3.0.13 / curl 8.5.0——纠正我前轮"无工具"的说法（前轮只查了 perl/python）。
- 状态：dataset `92dbbfea…` 唯一、仍 1 doc / 0 chunk；首 doc 名与候选首条的内容地址（`…_364740d7fb43.md`）一致；无 current/gate；journal == 钉住的前缀；旧 KB 28/28、M4 800/800；候选 `released=false`/`id=null`；产品 preflight 读真实 root approval 通过（53 条）。

## 单次发布（一次调用，`allow_create=False`，不注入、不重试）

`published`，seq 1，dataset `92dbbfea…`（复用既有），**52 新 doc + 53 chunk**（复用 1 doc），**0 删除**，59 秒。105 次 POST 全 HTTP 200 / JSON code 0。容器日志窗 **0 条 "add chunk failed"**（上次失败时正是这一行）。 Grant 上限（52 新 doc / 53 chunk）均在范围内。

在注入客户端实例上加了**只读**观测（包装实例自身的 get/post/delete，非全局 SDK/类补丁，不改请求/响应），只记 method/path（无 query）/status/json code/脱敏 message，不记 headers/body/secret。

## 发布后核验（GET 实核，`all_ok=true`）

- 远端公开计数 **53 doc / 53 chunk**；**每 entry ↔ 唯一 doc ↔ 唯一 chunk**，53/53 条 header 为产品格式且 **body sha == content_sha256**；doc 名 / doc id / chunk id 均唯一；0 不符。
- 旧 KB 28/28、M4 800/800 不变；0 删除。
- 产品链：`load_bundle` 53 条；`authoritative_tuple` / `verify_pin_strong` 通过（DW 514 库+版本、kb_seq 1、索引 b80e9cc0/162c16d3）。
- promoted manifest `released=true`、`dataset_id==真实返回 ID`、`approval_id=root-approval-KB514C-…`；current released、gate open。
- 候选原件未改（`released=false`/`id=null`，sha == grant witness）；journal 前缀逐字保留。

**journal 4 行**：line1 = 上次失败的 `publish_start`（字节 == 归档 source_before）；line2–4 = 本次 `publish_start → remote_done → activated`。两次都 seq=1，因为上次没完成——正确行为，append-only，前缀未改写。

## 真实检索（8 题，CommerceKnowledgeV2 真实向量）

- **8/8 status ok 且非空；8/8 expected entry 在返回集内，sha/doc 绑定/provenance 正确**。metric 3 / schema 2 / method 3，每类≥1 正确命中。
- 覆盖：M19 主题占比分母与 coverage、M07 取消率、M10 可比性条件；`dwd_fact_order` 代表评分列与粒度、`dwd_fact_order_item`；代表评分规则、KB 范围与边界（8/20）、查询目录边界。
- **如实记录**：严格 "top-1 + 术语" 判据为 6/8。两条 schema 查询的 top-1 是前缀歧义排序——`dwd_fact_order` 查询的 top-1 为 `dwd_fact_review`，`dwd_fact_order_item` 查询的 top-1 为 `dwd_fact_order`（其正文不含 item 字串）；expected entry 已在返回集合内。属排序细节，不是完整性/正确性问题。未超 8 次预算，未补查。未借旧 KB / SQL 填命中；旧 index 800 不是新全量。

## 未变与保留

候选 53、approval、KB 源码（MCE 并行 5 managed 变化不属本批 source drift，未触）、旧 KB/M4、失败历史（partial journal line1、KB514D/E 材料、singlepublish1 次证据）均保留未删。无 live 会话 / 默认激活 / DB / 源码 / profile 变化；本 grant 无新网络变化；凭据仅经既有工厂内存使用。

## 下一步

root 冻结后交真实独立 Pro 替补会话做真实只读 + 限实际 query 核验。**未获 root 签收，不宣称新版可默认启用。**
