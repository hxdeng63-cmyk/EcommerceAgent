# D06 安全修复 round3 — `ready_for_security_check`

> 修 D06-security-review-1 B1-B4+NB-01/02/04；hold 保持 active；未运行真实 loader/StreamLoad；不称 G2/D06 完成。round2 报告（hash 不可复现）已 superseded。

## 修复映射

| 阻断 | 修复 | 测试证据 |
|---|---|---|
| B1 值脱敏绕过 | 小写匹配+扩集+递归 dict/list+userinfo URL 清除+ErrorURL 剥 query/fragment/userinfo；业务计数保留 | T6a/T6d/T6e/T6f |
| B2 容器无界窗口 | `--tmpfs /tmp:rw,noexec,nosuid,size=1m`+curl 硬超时（10/1740<宿主）+独立容器名+超时/早退精确 `docker rm -f` 回收（finally；结构化返回）；如实称容器临时层 | T2b/T2c/T2d/T8 |
| B3 损坏 JSON | run_c64…/manifest.json 尾/双逗号规整→可解析（before da2f54c095cde5a7→after 2c0c78fbdc1f8204；业务字段保留） | json.loads+业务校验 |
| B4 证据不可复现 | 全 hash 现算（full sha256，输入=文件字节）；凭据只报 gen3 代次/两形态/布尔/计数；zero_residual 仅对数据产物判定（JSON/MD 一致）；描述性 token 词单列非泄漏 | security_remediation_scan.json |
| NB-01/02 | 缺省端口拒绝；非数字端口/None 解析异常结构化拒绝；拒绝 checks 仅布尔/允许值 | T4_implicit_port/T4_non_numeric_port/T4_parse_error_none/T4_checks_only_allowed_or_bool |
| NB-04 | T2 改 AST 真断言；T4 括号修；T6b 精确 hash；**真实 loader.stream_load 受控 mock**（成功链/超时回收/非法重定向）+guard CLI 实测（hold 退出/无环境开关） | T7a-e/T8/T9/T10/T10b |

## 当前实测

- **测试：48/48 PASS**（`python -X utf8 tests/etl/test_transport_security.py`；全 mock 无真实网络）。
- **重扫**：数据产物 43 文件——gen3 两形态+raw meta **0 命中**（zero_residual=true，与本文一致）；描述性 81 文件唯一命中=测试断言字符串（非泄漏，单列）。
- **当前 hash**：transport/loader/tests/scan 四文件 full sha256 见 security_remediation.json.current_hashes（实测绑定）。

## 未验证（hold 下不可测）

真实 FE 307 线格式/端到端行为；ETL 用户 LOAD 权限明细（NB-05→root 授权窗口）；gen1/gen2 历史匹配（秘密不留存）。

## 边界

hold 文件未动；不改审批/global/已批证据/他人文件；不恢复业务装载；不再轮换。停等同一独立 flash 新轮复审。
