# D06-security-review-2 — 独立 flash 安全复核 第2轮（业务装载可否恢复）

> **判定：`pass`**（scope = transport safety only）— 传输安全层批准。上一轮 B1–B4 与 NB-01/02/03/04 **全部修复并经独立实测复现**；可交由 root 依其职责决定是否解除安全 hold。
> 本复核**不解除 hold、不运行真实 loader/StreamLoad、不发布**；不构成 D06 全阶段审批/G2。
> 复核者：独立 DSH flash 安全复核者（非 root、未参与执行/修复）· 2026-12-03T21:26:30+08:00 · 第2轮＝**同 session 新回合**（原 worker_result 已 done，非新 job）

---

## 0. 身份与轮次

| 项 | 值 |
|---|---|
| dispatch 收据 | `docs/implementation/runtime/D06_security_flash_review_dispatch.json` · sha256 `7d84bd5844685a8bdf9a93455cfc674fef516993435e4efbfb8d9b75d29fb9f5`（字节未变） |
| 身份 | `hub-20-mx7jejv1` / `session-b8adac0a-a0ad-4ef3-a6ff-d4d01e4714ee` · flash · MiniMax-M3.1-Flash · yijing |
| 本轮请求补充 | `dispatch_supplements/D06_security_rereview_2_request.json` · sha256 `cf092a630f294abaf23bb7748c0a390db26503425853573c5197391ff4291c74`（session 字段与收据一致） |
| 上一轮归档 | `D06_security_review_1.json` `ccb950af…3eddd622` / `.md` `73432dc6…a70ef0`（仅承接 history，未沿用其测试结论） |
| 机器证据（Temp） | `d06_security_review_2_evidence_20261203.txt` · 9846 bytes · sha256 `a3e120f371945efb09995d6af03c12f7b40ff2fc45e66462543f266ddefc8b02`（9 节；仅路径/计数/布尔/hash） |
| 观察 | 目录枚举可见 `D06_security_review_completion.json`（319B, 20:56:19）但按路径读取报『未找到』——环境瞬态；身份绑定不依赖它 |

## 1. 当前指纹（全部重绑定，复核前后各测一次一致）

| 文件 | SHA256 |
|---|---|
| `etl/transport_doris.py` | `b337ac89b62da2b27a223ecd2fae75613d8639ba4efe502ea8c02a1e84af01b4` |
| `etl/d06_load_doris.py` | `90a31e520bf7ce4226375aa5915b1b2ce85f29f5a40e8aa42e52f8cf93460f59` |
| `tests/etl/test_transport_security.py` | `6ab1db12e57ea870d9673b541e95fe9c4d093f71275607abf2c1ccb43ad6364a` |
| `docs/…/security_remediation.json` | `edf5a4a890f62fb33b265794a8227a4a24fdb5d324d6b148d1342f350b820e87` |
| `docs/…/security_remediation.md` | `7790f3d13536f2f7943c3fe4d1782f32ae04c200785f51a78f9f271448112fce` |
| `docs/…/security_remediation_scan.json` | `e2ab52a06ae354451d591fd2e14f7cbebd69949fa295e35c09668bcf981548bf` |
| `docs/…/runtime/D06_security_hold.json` | `49f0b498b7d87d1b8e7183c1bb1f66e36f6c7c4f6f7d352756b199d7d2bc30f6`（未动） |
| 受影响 manifest | `2c0c78fbdc1f82046bc25baa281b749e6bf1aacdbad45d84b371e7ef1c84e45e` |

报告 `current_hashes` 四项与实测**逐一相符**。

## 2. 逐项复验结果

| 项 | 结果 | 关键实测证据 |
|---|---|---|
| **B1** 值脱敏绕过 | **fixed_verified** | 小写标记集：TOKEN=/accesskey=/SessionID=/Cookie:/PASSWORD= 全落 `<redacted:sensitive-marker>`；递归 dict/list 全脱敏；userinfo URL 清除；ErrorURL → `http://172.20.0.3:8040/api/_log`（query/fragment/userinfo 全剥） |
| **B2** 容器无界窗口 | **fixed_verified** | 两步均 `--tmpfs /tmp:rw,noexec,nosuid,size=1m`；`--connect-timeout 10 --max-time 1740`(<宿主1800)；`--name d06sl-{label}-{uuid8}` 唯一；**真实 loader mock 四路径各 1 次精确名 `docker rm -f`**：成功链/超时/早退/**异常(ValueError)** —— finally 在异常路径仍回收 |
| **B3** manifest 损坏 | **fixed_verified** | json.loads 成功；batch_id/run_id/tables/events 完整，chunk_sha256(64)/rows_converted(99441)/label 保留；token 全 0 命中；sha256 与报告 after 相符，before 与我第1轮实测值相符（哈希链可复现） |
| **B4** 证据可复现 | **fixed_verified_with_residual** | 4 项 current_hashes 复现；凭据改以代次(gen3)+形态+布尔+计数表述、**无凭据哈希输出**；数据产物扫描 **43 文件/455,869,652 字节/0 命中/0 无效JSON** → 与报告 `43`+`zero_residual=true` **精确相符** |
| **NB-01** 缺省端口 | **fixed_verified** | `http://172.20.0.3/…` → `port_not_whitelisted`、be_url=null；不再出现 `:None` |
| **NB-02** 端口解析 | **fixed_verified** | 非数字端口→`port_not_whitelisted`；None/畸形 IPv6→`url_parse_error`；无异常、拒绝对象仅白名单常量+布尔 |
| **NB-03** ErrorURL | **fixed_with_edge_residual** | 正常形态 query/fragment/userinfo 全剥（N2 边缘除外） |
| **NB-04** 测试强度 | **fixed_verified** | T2 AST 真断言；T4 括号修正；T6b 精确 hash；**T7/T8/T9 真 import 并调用 loader.stream_load**（非复刻）；T10 真实 CLI 子进程空 env 验 hold；**独立重跑 48/48**（venv-commerce 与 .venv 均 rc=0） |
| **G1** guard 未被削弱 | **pass** | AST：main() 首条语句即 `check_root_hold()`；loader/transport 无 `environ`/`getenv`；CLI 实跑 rc=1、stderr『held by root』、**43 个数据文件零变更** → **guard 重构为函数化+import 零 I/O 未削弱 CLI/main 阻断**；模块可 import 是受控 mock 的设计后果（导入本身零 I/O），**非 CLI 路径旁路** |
| **G2** 纯 import 零 I/O | **pass** | 插桩导入：`write_opens=[]`、`net_connects=[]`、`subprocess_calls=[]` |
| **S1** 凭据残留 | **pass** | 全范围（无大小上限）296+ 文件/1.8GB，Basic b64 与原始 user:password 两形态 **0 命中**；零哈希输出 |
| **A1** 只读 Doris | **partial** | ETL 凭据鉴权成功；grants 1 条；BE 172.20.0.3:8040 / FE 172.20.0.2:8030（别名 `fe`）与白名单一致；旧 label 0 行；无孤儿 curlimage 容器。LOAD 权限明细按指示留待授权窗口 |

## 3. 阻断项：**无**（本轮未发现新的安全阻断项）

上一轮 4 项阻断全部修复并复现；残余均为功能健壮性/证据卫生，不重开凭据落盘或原始头持久化风险。

## 4. 非阻断项（7）

| ID | 级别 | 内容 |
|---|---|---|
| **N1** | low-med | `_scrub_str` 对畸形 IPv6 抛未捕获 `ValueError`（`strip_url_parts` 有 try/except 而它没有，loader 亦未包裹）→ 该 chunk 装载崩溃（**fail-closed：无落盘、容器仍由 finally 回收**）。属可用性非泄漏。修法：`_scrub_str` 包 try/except。 |
| **N2** | low | ErrorURL 端口非数字时 `strip_url_parts` 回退原串 → query 保留（NB-03 边缘）。修法：构造式重建而非回退原串。 |
| **N3** | low | `ERROR_KEYS` 未含 `cleanup` → 超时错误结果丢弃结构化回收凭证，仅剩 note 断言（回收动作本身已实测发生）。另测试 T5 允许键集与实现不一致。 |
| **N4** | low | cmd1/cmd2 共用同一 `--name`（docker 名称唯一性 + 异步自动删除的理论竞态）。**本环境实测两次同名顺序运行均成功、无残留 → 未复现**；命中则 cmd2 启动失败并 fail-closed。 |
| **N5** | low | 报告命令 `python -X utf8 tests/…` 在 PATH 默认解释器（miniconda）rc=1（缺 mysql.connector，**响亮失败非静默跳过**）；两个项目 venv 均 48/48。修法：注明解释器或把 mysql 依赖延迟导入。 |
| **N6** | low | 扫描 JSON 仍混留 round-2 旧字段（顶层 executed_at/phase、gen2 凭据哈希、同路径重复、`rescan_zero.zero_residual=false`）；round-3 数据在新键，superseded 声明在同目录他件 → 机器消费者若只读扫描文件会读到 stale 的 `false`。 |
| **N7** | info | 脱敏标记集仍为启发式：`session=raw`、`jwt=abc` 未覆盖（sessionid/session_id 已覆盖）。 |

## 5. 明确未验证（未冒称已跑）

真实 FE 307 线格式与端到端 StreamLoad 行为、ETL 用户 LOAD/STREAM LOAD 权限明细、真实 loader 端到端执行、gen1/gen2 代次历史残留、功能性全量 ETL/DQ/对账/发布回退 —— 均按 root 指示留待解 hold 后的完整 D06 如实验证。hold 解除与 D06/D07 推进由 root 决定。

## 6. 客观定性澄清

- 容器 scratch 是**容器临时层**（`--rm` 即毁）+ 1M 有界 tmpfs + curl 硬超时 + 精确名 finally 回收 → **非宿主持久证据**，本复核未将其定性为永久泄漏。
- 测试 fixture（`fake_user`/`fake_pw_123`/`u:p`）为**假数据**，未计为真实泄漏。
- 描述性命中（transport/loader 源码模板与 docstring、测试断言串、dispatch_supplements 请求文本）逐个核验 `contains_cred_form=false`，属描述性文本。
- 假 credential 不作真实 secret；未新增任何凭据哈希到审查文档。

## 7. 本复核写入边界（已自证）

仅写 `docs/implementation/reviews/D06_security_review.json` 与 `.md`；临时脚本与证据全在系统 Temp；未改源码/数据/配置/凭据/报告/hold/global/主 D06_review；未运行真实 loader、未执行真实 StreamLoad、未发布；未递归派发子代理；他人（主 pro）并行更新一律只读绑定当前字节、不回退。凭据值全程零打印（文档与工具输出仅路径/计数/布尔/hash）。