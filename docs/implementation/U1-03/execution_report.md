# U1-03 执行报告 rev3（turn13：用户授权选项 A 目录扩展；12/12 例 91/91 全 PASS）

- 会话 `session-0ff5c6be…` 第 **13** 实际回合。**用户授权（选项 A）**：在 U1-03 自有模块面实现 `month_overview_2018_07` 受控目录键扩展，专门解决 U1-03-review-1 唯一阻塞 U1-03-R1-B1。非自我批准。

## 选项 A 实现（零保护字节改动 + 零新 SQL）

[agent/unified/catalog_ext.py](agent/unified/catalog_ext.py)（`a50e6274…`）：运行期内存注册（幂等+形状守卫+授权元数据审计），三个既有冻结代码的**运行期读取点**同时生效：
1. **Planner 上下文**：`capability_context→_catalog_month_sets()` 读 `QUESTION_CATALOG` → planner 识别新键；
2. **执行器路由**：`MonthlyAnalyzer.answer(question_key)` / `nodes._resolve_monthly_key` → **同一冻结 `SQL_MONTH_OVERVIEW` 固定文本**（`%(a)s` 仅绑定 2018-07）经 `execute_approved`（sql_guard AST/白名单+批准账户）只读执行 `ads_v_sales_overview` 视图——零任意 SQL；
3. **计划契约闸**：冻结契约 JSON 的运行期内存副本 `_QP_CONTRACT` 的 `d07_question_key.enum` 追加。

**保护字节保证**：monthly_analysis.py / 契约 JSON / planner.py / schemas.py / nodes.py / commerce_contracts.py 磁盘 SHA 全部实测在案未变，且 `u1_gate baseline pass 645 exit 0`（任一保护字节改动即失败）。仅 U1 对话路径生效（conversation.py 会话面初始化幂等调用，注册审计面随 worker 输出）。

## 最终验收（完整 12 例，`20261209T160050`）

**91/91 checks 全 PASS**（[multiturn_result.json](docs/implementation/U1-03/probes/evidence/multiturn/20261209T160050/multiturn_result.json)=`90b5d691…`）：

| 例 | 结果 |
|---|---|
| MT-01/02/03/04/06 | ✅ 真实 Doris：-0.1243/0.6056338…/0.0938177…/0.1369636…/0.1145216…/14139 并集/0.1656534954… |
| MT-05 | ✅✅ 真实澄清不猜月份+跟进补齐 0.0999176954…（CLARIFY-PERMIT） |
| MT-07/09 | ✅✅ coref 绑定；MT-09 真实子进程重启续接 |
| MT-08 | ✅✅ knowledge 路由（kb_manifest SHA 实核） |
| MT-10 | ✅✅ seller_state unsupported 显式拒答（继承来源可审计） |
| MT-11 | ✅✅✅ 同题复用同 task 同 sha 零新 SQL；交错✅恢复✅（fixture 分类如实） |
| **MT-12** | ✅✅ T1=856077.86/6099/140.36；**T2 经授权扩展键真实 Doris=867953.46/6159/140.92**（plan ready、key=month_overview_2018_07，task=ct_cd3efd7baca0435d，report=`1ff41269…`） |

**零退化**：机制 17/17（catalog_ext 接入后复跑）；U1-01/U1-02 回归 27+11+20（turn11 全绿）；baseline pass 645。

## 交付 SHA

- 新/演进：`catalog_ext.py=a50e6274…`、`conversation.py=10be625f…`（prev `cad7e293…`）、worker=`8a95708c…`
- 证据：机制=`74e1f385…`、scratch 扩展端到端=`d07c2512…`（report=`a2e90b16…`）、**最终 12 例绑定=`90b5d691…`**
- rev1（`e0e0f40a…`/`fa2071fb…`）与 rev2（`f19f3198…`/`cfcab502…`）原字节保留
- 本报告：execution_report.json（= [rev3 副本](docs/implementation/U1-03/execution_report.rev3.json) 等字节）/ md

**ready_for_review = true**——12/12 例全过（真实数值逐例核验）、条件来源可审计、重启/交错/恢复实证、零保护字节改动、零新 SQL、选项 A 授权面完整可审计。停写，结束 turn 13，待同一独立 Flash C 复审；不进 U1-04。
