# D06-security-review-1 — 独立 flash 安全复核（业务装载可否恢复）

> **判定：`fail`** — 不批准此刻解除 root 安全 hold / 恢复业务装载。
> **Scope：transport safety only。** 不构成 D06 全阶段审批/G2；功能性全量 ETL / DQ / 发布回退均未完成、不在本次判定内。
> 复核者：独立 DSH flash 安全复核者（非 root、未参与 D06 执行/修复）· 2026-12-03T20:51:21+08:00

---

## 0. 复核者身份与独立性

| 项 | 值 |
|---|---|
| 身份收据 | `docs/implementation/runtime/D06_security_flash_review_dispatch.json` · sha256 `7d84bd5844685a8bdf9a93455cfc674fef516993435e4efbfb8d9b75d29fb9f5` |
| dispatch_id / session_id | `hub-20-mx7jejv1` / `session-b8adac0a-a0ad-4ef3-a6ff-d4d01e4714ee` |
| 档位 / 模型 / provider | flash / MiniMax-M3.1-Flash / yijing |
| 独立性 | 与主执行者 `session-82c25d25-4600-4dba-af08-0bef6fad90ec`（turn37 已结束，`ready_for_security_check`）分离；未参与 D06 执行或本轮修复 |
| 机器证据（Temp） | `d06_security_review_evidence_20261203.txt` · 11818 bytes · sha256 `64b4c679cbd167442f6046bce9ffc9345df3b2efb18a16966470a990f4d87b35`（8 节；仅路径/计数/hash，无秘密值） |

**判定要点**：核心的「凭据落盘 / 原始头与 stdout 持久化」风险已**独立验证为关闭**；但存在 **4 项阻断项**（其中 B1 为可实证的控制绕过、B2 为无界容器残留窗口），且修复/扫描报告自身的证据数字**不可复现**，故不能签核恢复装载。四项阻断均为小改动，无需重构。

---

## 1. 绑定指纹（完整 SHA256，复核前后各测一次，结果一致）

| 文件 | SHA256 | 角色 |
|---|---|---|
| `etl/transport_doris.py` | `6f9355547552b41a98a80d789792e3ff87419b0156e2bcae66fb89ab8668c97f` | 受审：安全传输模块 |
| `etl/d06_load_doris.py` | `7d88527d4232da4f3ccdb7e0baf0d9cfe0af6ca29f6f78e1612907a94384f032` | 受审：loader（含 root guard） |
| `tests/etl/test_transport_security.py` | `ace5854186129faadbea724b0955c08c46c65210e7555dd48c672ccd5d3fd8aa` | 受审：25 项 mock 测试 |
| `docs/implementation/D06/security_remediation.json` | `3a60b4b5bd3d9504ee9e5c1beb8b406aee408c4d3c1a4c937afd6cc192fc21f7` | 受审：修复报告 |
| `docs/implementation/D06/security_remediation.md` | `d54cd18a51c4f1f11c9fa5c60ff8dcf80ef2a8254aed5b67b73110075c6d5a37` | 受审：修复报告（人读） |
| `docs/implementation/D06/security_remediation_scan.json` | `beb700f70c1c811307c56264f004d45955e0b5263686860856597a5cdb69f648` | 受审：扫描报告 |
| `docs/implementation/runtime/D06_security_hold.json` | `49f0b498b7d87d1b8e7183c1bb1f66e36f6c7c4f6f7d352756b199d7d2bc30f6` | root 安全 hold（只读） |
| `docs/implementation/runtime/D06_security_flash_review_dispatch.json` | `7d84bd5844685a8bdf9a93455cfc674fef516993435e4efbfb8d9b75d29fb9f5` | 身份收据 |
| `docs/implementation/D06/execution_report.json` | `9eb980272acfb17c391bd81dc7927bc18837885f8d3aee7aaa8c7c1063b5100d` | 上下文（只读） |
| `data/warehouse_runs/b_8f61fb4d2d721259/run_c64ea534b528/manifest.json` | `da2f54c095cde5a74f363e05eee04193dc4383a990ca16a593dc25c7d03b677f` | 唯一被脱敏改写的受控 manifest |

修复报告声明的 `sha256_16`（transport `6f9355547552b41a` / loader `7d88527d4232da4f` / test `ace5854186129faa`）与实测**逐一相符**。

---

## 2. 核对结果一览（13 项）

| ID | 核对项 | 结果 | 关键证据 |
|---|---|---|---|
| C01 | 真实 reviewer 身份收据 | **pass** | 收据可读且与本会话身份一致 |
| C02 | 有效定义无后覆盖不安全旧实现 | **pass** | AST：`stream_load`/`label_state`/`main` 各 1 处；全仓仅此一份 loader 定义 |
| C03 | 认证经 stdin + `docker -i`，非 argv/工作区 cfg | **pass** | `curl --config -` + `input=`；两命令均含 `-i`；argv 无凭据；无 `.cfg/.hdr` 挂载 |
| C04 | 原始 Location 不写宿主持久证据 | **pass** | 受控 279 文件：`Location:` 行 0、`.hdr` 0、`.cfg` 0；全仓无 curl 凭据持久化模式 |
| C05 | userinfo 先校验 owned host/port/path/scheme 且无 query/fragment 再剥除重建 | **pass** | 接受路径剥除后 `be_url` 无凭据；拒绝路径不含 userinfo/raw location；白名单与真实 BE（172.20.0.3:8040）/ FE 别名 `fe` 一致 |
| C06 | 异常/返回/manifest/日志无 raw stdout/header/query/认证值 | **partial** | 写入面数据流为白名单；但脱敏可绕过（B1）、ErrorURL 含 query（NB-03） |
| C07 | JSON 响应脱敏明确 redacted + 原 bytes hash | **pass** | `sanitized=True`；hash 与 `sha256(原字节)` 实测**相等**；白名单外字段剔除 |
| C08 | 失败/timeout 清理或受控 tmpfs 真实合理 | **fail** | 无 `--tmpfs`（报告称 tmpfs 与事实不符）；curl 无 `--max-time`；宿主超时 kill 客户端不回收容器 → 孤儿容器可无界留存原始 Location。**该 scratch 属容器临时层、非宿主持久证据，不定性为永久泄漏** |
| C09 | 实跑 25 项 mock 测试并评估覆盖 | **partial** | 独立实跑 **25/25 PASS，exit 0**（假 fixture，非业务实测）；覆盖强度不足见 NB-04 |
| C10 | hold 阻止真实 loader | **pass** | 实测立即 `SystemExit`（exit 1），无业务 I/O、无网络调用 |
| C11 | 只读核对受控产物/ignored 配置的 secret 匹配 | **pass** | 当前凭据两形态（Basic b64 与原始 `user:password`）均 **0/279** 命中；零打印 |
| C12 | 只读核对新 ETL 凭据可用与权限 | **partial** | 鉴权成功（SELECT 1）；SHOW GRANTS 1 条；BE/FE 与白名单一致；旧 label 0 行。权限明细不可只读确认（NB-05） |
| C13 | 绑定证据可复现 | **fail** | 报告内部哈希/计量不可复现（B3、B4） |

---

## 3. 阻断项（4，解除 hold 前须关闭）

**B1（medium）值级脱敏可被绕过 → 认证值仍可能经响应字段落入 manifest**
`SENSITIVE_MARKERS` 为大小写敏感字面子串集。实测未被脱敏：`Message='TOKEN=abcdef'`、`'AccessKey=AKIA123'`、`'SESSIONID=zzz'`、`'Cookie: sid=1'`（仅小写 `token=` 被脱敏）；非字符串值完全绕过：`Message={'password':'leak'}` 原样落盘。直接命中 hold 要求「persist only allowed sanitized evidence」。
*修法*：大小写不敏感 + 扩充标记集（token/session/cookie/accesskey/apikey/signature/sig/key/authz/bearer…）+ 对 dict/list 递归 + 命中整值替换为 `<redacted:reason>`。

**B2（medium）头文件 scratch 非 tmpfs、无硬超时、宿主超时后不回收容器**
`cmd1` 实测无 `--tmpfs`（头写入容器可写层 `/tmp/h.txt`）；curl 无 `--max-time/--connect-timeout`；宿主 `timeout=1800` 仅 kill docker CLI，容器可继续运行致 `rm -f /tmp/h.txt` 永不执行 → 含 userinfo 的原始 Location 在孤儿容器可写层**无界留存**。当前 `docker ps -a` 无孤儿 curlimage 容器（仅时点观察）。定性：容器临时层 + `--rm` 自动销毁，**非宿主持久证据、非永久泄漏**；但报告与 docstring 的「tmpfs / finally cleanup」表述与事实不符。
*修法*：`--tmpfs /tmp:rw,noexec,nosuid,size=1m`（或 `--read-only` + 专用 tmpfs）+ curl `--max-time/--connect-timeout` + `TimeoutExpired` 分支以容器名 `docker rm -f` 回收 + 更正报告/docstring。

**B3（low-medium，证据完整性）唯一修复产物为损坏 JSON；扫描报告残留计量自相矛盾且错归**
`run_c64ea534b528/manifest.json` 第 21 行为 `"Status": "FE_REQUEST_FAILED",,`（双逗号）→ `json.loads` 失败（JSONDecodeError: line 21 column 37）；受控范围其余 JSON 全部有效。安全实质达标（该文件 tail/头/凭据 token 均 0 命中），但审计件不可机读。扫描报告：`zero_residual=false` 与 `.md`「复扫零残留」矛盾；同一路径被列两次；所列「残留」文件实测 tail 键名 0 命中——真正含该键名者为 D06 报告与 `transport_doris.py` 的**说明文字**（描述性文本，非泄漏）。
*修法*：重新生成可解析 JSON（保持业务字段与已脱敏状态）并修正扫描报告计量与重复路径。

**B4（low-medium，可审计性）绑定证据的内部哈希不可复现**
修复报告声明 manifest `after_sha256_16=ea30de8dc80ddd37`，实测 `da2f54c095cde5a7`（文件 mtime 早于报告写入 → 非事后改动）；扫描报告的凭据匹配哈希 `fde3679e12497a30` / `c1dc02e39d5d2db2` 对当前 ignored 配置的 **11 种口径无一匹配**（实测 `dd8e897bfe108b18` / `0e6f47ed23f61cd8` / `31c21dbf773798eb` / `6b734e93f9aa79c5` …）。最可能解释：扫描针对**上一轮口令**、其后又发生轮换。若如此，则该次零残留针对已作废口令，而**当前口令的零残留已由本复核独立重建**（0/279，两形态）——属可审计性缺陷而非泄漏。
*修法*：以可复现定义重述这些数字，并标注所用凭据代次与当前凭据代次。

---

## 4. 非阻断项（5，建议随恢复一并处理）

- **NB-01** Location 省略显式端口时重建出畸形 URL：`http://172.20.0.3:None/api/…`（`ok=True` 但 URL 畸形）。当前 Doris 通常带端口 → 功能缺陷非安全缺陷；触发概率因禁止真实 StreamLoad 而无法确认。*修*：统一 `port_val = u.port or ALLOWED_BE_PORT`。
- **NB-02** 非数字端口抛未捕获 `ValueError`（`u.port` 属性），loader 调用点无 try/except → 运行中崩溃（无泄漏、manifest 不落盘）。*修*：归一为 `reason='port_not_whitelisted'` 并加保护。
- **NB-03** `ErrorURL`（含 `?file=…&label=…`）白名单放行并落盘 manifest：运维诊断所需且不含凭据，但字面与「manifest 无 query」相邻 → 属明示白名单取舍，需在报告中声明。
- **NB-04** 回归套件断言强度不足、真实 loader 零覆盖：(a) `T2_no_file_writes` 为 `check(..., True, …)` **恒真断言**，`_WriteSpy` 定义后从未使用；(b) `T4_*` 因 `(A and B and C) or (want in str(v))` 优先级使 `'location' not in str(v)` 守卫失效（实质由同级 `T4_*_no_raw_location` 兜住）；(c) `T6b` 仅校验 hash 长度 64，未锁定与原字节相等（该性质由本复核实测成立）；(d) `T7`「mock 全链路」是**测试内复刻** `loader.stream_load`（因模块级 guard 无法 import）→ 真实 `etl/d06_load_doris.stream_load`（委托、URL 替换、超时/错误分支、manifest 组装）**不被任何测试覆盖**。
- **NB-05** ETL 用户 LOAD 权限明细无法只读确认：Doris 4.1.5 `SHOW GRANTS` 仅返回身份行，`SHOW ALL GRANTS` 对 ETL 用户 Access denied，root 视图 `SHOW GRANTS FOR` 同样仅身份行 → 属 Doris 接口限制，非本次修复引入。

---

## 5. 无法独立验证的事项（如实标注，未冒称已跑）

- **真实 loader 端到端行为**：禁止真实 StreamLoad 且 hold 保持 active → 未运行；以静态数据流 + AST + mock 覆盖替代。
- **FE 307 实际 Location 线格式**（是否含显式端口、是否含 userinfo）：观测需真实 StreamLoad → NB-01 的现实触发概率未知。
- **ETL 用户 LOAD/STREAM LOAD 权限明细**：Doris 接口不暴露（NB-05）。
- **旧口令拒绝**：按要求旧秘密不留存，未独立重试；不要求保留旧秘密。
- **round1 之前的历史副本**：超出约定受控扫描范围，未全盘搜索（避免越界）。
- **功能性全量 ETL / DQ / 对账 / 发布回退 / RSS 采样**：未完成、不在判定内。
- **hold 解除与 D06/D07 推进**：由 root 依真实 `worker_result` 与回合边界决定；本复核不推进。

---

## 6. 客观定性澄清（避免误判方向）

- 容器临时 scratch **不是**宿主持久证据：本次复核**未**将其定性为「永久泄漏」；问题在于「tmpfs」表述不实 + 无硬超时导致暴露窗口无上限（B2）。
- 测试中的 `fake_user` / `fake_pw_123` / `10.0.0.9` 等为**假 fixture**，**不**计为真实凭据命中。
- `security_remediation.json/.md` 与 `transport_doris.py` 中出现的 `stdout_tail` / `headers_tail` / `Authorization` 字样为**禁止性说明文字**，非落盘凭据或原始头。
- 仓库范围内 `agent/llm.py`、`api/server.py`、`prompt/prompts.yml`、`tools/db_tools.py`、`tools/ragflow_tools.py` 处于他人修改状态 —— 本复核未触碰、未回退。

---

## 7. 本复核的写入边界（已自证）

- 仅写 `docs/implementation/reviews/D06_security_review.json` 与 `.md`；其余文件零改动。
- 临时脚本全部位于系统 Temp（`d06_sec_review_*.py`、`d06_security_review_evidence_20261203.txt`），未写入仓库。
- 未清/未改 hold；未运行/恢复业务 loader；未执行真实 StreamLoad；未发布 active 版本。
- 未修改 `etl/`、`tests/`、`data/`、`deploy/`、`config/`、global 文档或主 `D06_review`。
- 凭据值全程零打印：工具输出与本文档仅出现路径/计数/hash/布尔。
- 未递归派发子代理。

---

## 8. 建议的最小闭环（供 root 排期，本复核不执行）

1. B1：脱敏改大小写不敏感 + 递归。
2. B2：`--tmpfs` + curl `--max-time` + 超时回收容器 + 更正「tmpfs」表述。
3. B3：重新生成可解析 manifest + 修正扫描报告残留计量。
4. B4：以可复现定义重述哈希并标注凭据代次。
5. NB-04：补真实 loader 级用例 + 修正 T2/T4/T6b 断言强度。
6. 复跑 25 项测试与本复核证据脚本（Temp），由 root 收取真实 `worker_result` 与回合边界后决定 hold。

**结论重申：`fail`（transport safety only）。** 凭据落盘类风险已关闭；B1/B2 为恢复前必须关闭的控制缺口，B3/B4 为必须修正的证据缺陷。功能性全量 ETL / DQ / 发布回退仍未完成。