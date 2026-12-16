# MC-07B2 定点复审 r2（review_id `MC-07B2-review-recovery-r2`）

**verdict = PASS**（本轮 24 项检查 24 过；无阻断发现）

- 复审会话 `session-cb43a812-8eb3-4d34-9993-3f1dd86506cc`（actual_turn 2，native_tier pro；provider null / model glm-5.4 为 harness 声明，待 root 核填）；作者会话 `session-b99909a4-f626-4589-ad20-0b92c54829a8`（actual_turn 2）
- r3 停止清单 SHA256 `92ef5dc367512fd5829f3b5175df09de8e5a8ac54a3dac6709154513a5fa6837`，32 件逐件实算全等；报告 SHA256 `67b93612c62fec9655e485b4d7375c8319b9e3b3e4c29ce40c0edd2fcd7fdf69`
- 两源已变：适配器 9a0f6ef8→bc70c72d、测试 8174c647→7f5a0e1c；旧字节归档件 = 第一轮冻结值；旧 36 中 34 非源件现仍未变；第一轮 48 件未动

## B1 修复核验

- AST：模块级 48 节点仅 `_validate` 变化、无增删（SQL 生成/输出/lineage/常量/import 相同）→ 第一轮业务/身份/SQL 结论按历史实测复用，不称本轮重测。
- 四形式 `20180601`/`2018-W23`/`2018-W23-1`/`2018-W01-1` × M01、M10(month)、M11(month) × start/end = 24 条：全部显式 `window_invalid`、factory0、无非守卫 ValueError（group 均合法，未被 group 错误掩盖）。
- 类型/真实日历（2018-02-30）/`start<end`/月对齐/格式先于对齐 共 22 条保持原码；规范日期 7 例到达同一工厂恰 1 次；真实 `M01 2018-06-01..2018-07-01`（month）= **856077.86 / 6099**。
- 测试：TestParamGuards 13/13（4 新增 + 9 既有守卫测试），零写/零删/零越界；其余 16 个未变测试未重跑。

## N1 修正点（真实 SELECT）

- 2018-06：65 行，无未译 PT，UNKNOWN(-1) 保留，month_total [856077.86]；share 逐行与已签 D07 SELECT 体精确同值；残差 3.100e-09 ≤ 65×1e-10。
- 2017-04：58 行，`pc_gamer`(flag 0) 保留，month_total [340669.68]；残差 2.700e-09 ≤ 58×1e-10（DECIMAL scale-10 量化界，非浮点误差，未放宽容差）。
- M10 字面 SQL scale-6 与已签 DWS 10 位的区别沿第一轮披露；产品数值未降精度，本轮未重查。

## 非阻断 / 局限

- **R2-N1 AUTHOR_SCRATCH_SLIP_OUTSIDE_ALLOWED_DIR_SELF_REPORTED**：作者自报一次预跑单测输出短暂写到 revision3 允许目录之外并立即删除。复审核实：该路径现不存在；其历史内容与影响复审方无法核实。“净零残留”是作者陈述，不据此认定未越界；该局部日志偏差不等同于改保护规则事故，产品/冻结面未受影响（32 件全等、34 旧非源未变）。
- **R2-N2 VALIDATE_ORDER_GROUP_BEFORE_WINDOW_UNCHANGED**：group 检查先于 window（原设计未变）：group 非法且日期非规范时码为 group_not_supported_for_metric，仍为显式码且 factory0；本轮负向一律用合法 group，日期拒绝不被掩盖。
- **R2-N3 ROUND1_DISCLOSURES_CARRIED_NOT_REMEASURED**：M10 派生字段以 Python float 计算：参考策略 SQL 字面执行的 DECIMAL scale-6（截断）与已签 DWS decimal(38,10) 的区别沿第一轮真审披露；产品 mom_pct 与已签 DWS 逐月 10 位相等，产品数值没有降精度，产品未改。share 为 Doris DECIMAL 除法 scale 10（求和残差为量化残差，非浮点误差）；sql_guard 在连接之后执行（execute=0）；M11 类目过滤位于 JOIN ON；mom_pct 为比值命名。相关代码 AST 未变，本轮未重测。

- 第一轮 125 项检查中的数值/口径/身份/参数/SQL 守卫结论为历史实测（适配器 sha 9a0f6ef8…），本轮未重新实测；复用依据=复审方独立 AST 复核：模块级 48 节点仅 _validate 变化、无增删。
- 两源自第一轮已变（适配器 9a0f6ef8→bc70c72d，测试 8174c647→7f5a0e1c）；旧字节由 root 归档于 MC-07B2_revision3_source，复审核实等于第一轮冻结值；不称旧源码当前未变。
- 本轮真实 SELECT 仅 6 次（M01 六月；M11 六月/2017-04/pc_gamer；已签 D07 SELECT 体字面执行 2 次）；其余数值均为第一轮历史实测。
- 只实跑 TestParamGuards 13 个（4 新增 + 9 既有守卫测试）；其余 16 个未变测试未重跑（AST 与第一轮逐字相同，沿用第一轮 25/25）；未运行 TestIdentityGuardIsolated（其 FIXTURE 指向作者 revision3 目录）。
- 作者 r3 focused 探针（37 负向/13 检查）与 ast_proof 仅只读查阅、未复跑；同一面由复审方独立脚本覆盖。
- 旧 11342 件未重哈希；本轮实算=r3 冻结 32 件+停止清单+报告+归档两源+旧 36 清单中 34 非源件+复审方第一轮 48 件。
- 复审方原生路由会话内不可观测：provider=null，model 取 harness 声明值，由 root 核填；live 库为既有开发 Doris 候选库 commerce_dw_cand_g514423729791。

## 指纹

`review.json.fingerprints` 为纯映射（真实绝对路径 → sha256，共 55 条）：含本轮自有脚本与结果、第一轮复用依据、r3 冻结面/新报告/两源及归档旧字节；新 JSON/MD 不列自身哈希，由 root 停写后核。

**范围**：复审结论仅覆盖 core8 候选只读适配器（固定 514 候选）的严格 ISO 日期守卫修复；不签默认 20/聊天/KB/V1；是否签收与 registry20 推进由 root 决定。
