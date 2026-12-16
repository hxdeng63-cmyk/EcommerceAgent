# 数据源条目 07 — TIC Domicílios 2018（个体）官方微数据指标知识库

> 状态：`ready_for_review`（DS-07-review-1 fail 退修后按 required_fixes 修正的增量重送版本；待增量复审）。
> 核验日期：**2026-12-02（Asia/Shanghai）**。所有数字为 scripts/data_collection/07_tic_domicilios.py 实测结果（本轮重算，修复 PESO 权重解析缺陷）。

## 1. 来源与获取（全部官方 NIC.br/Cetic.br，live 可达）

| 文件 | 说明 | 字节 |
|---|---|---:|
| ticdom_2018_individuos_base_de_microdados_v1.0.csv | **2018 个体微数据 v1.0**（UTF-8 BOM、分号分隔、含 PESO 权重列） | 12,183,845 |
| ticdom_2018_individuos_dicionario_de_variaveis_v1.1.xlsx | 变量字典 v1.1（自标识 "TIC Domicílios 2018 / 22/08/2019"） | 28,143 |
| ticdom_2018_domicilios_individuos_questionario.pdf | 2018 问卷（31 页；p12 MÓDULO H 跳转定义） | 561,667 |
| ticdom_2018_relatorio_metodologico_v1.0.pdf | 方法报告（18 页；含 PROCEDIMENTOS DE PONDERAÇÃO 权重章节） | 232,693 |
| page_snapshots/×4 | 2018 individuos 节页（H 码枚举）、H2/H14 展开页、归档页（hash/live 双验证） | — |

## 2. 权重与基数纪律（DS-07-review-1 F1/F2/F3 修复）

- **PESO 为巴西小数逗号格式**（如 9353,20097801902）——初版脚本 `to_numeric+fillna(0)` 曾静默清零 20,480/20,544 行权重（F1，已修复）：现逗号→点解析，**20,544/20,544 行全部有效（fail-fast）**；PESO 合计 180,182,476（≈10+ 人口量级，与官方一致）。
- **基数分列**：H2 分母 = **C3=1（最近 3 个月互联网使用者）**——官方 H2 展开页公布表基数口径，复算 **34.47% ≈ 官方 TOTAL Sim 34%** ✓；H13_A..E 分母 = **"compraram OU realizaram serviços" 应答基数（官方 H14 公布表口径，7,272 人）**——调查期跨 1S18 结束与 2S18 初。
- 同名 md 头部与 JSON 产物由同一重算生成（F3 修复：旧手写 n 与 JSON 不一致问题消除，全部以本轮实测为准）。

## 3. 实测指标（8 条；修正后复算值，官方公布表对账）

| metric_code | 主题 | 分母 | 加权占比 | 官方公布 TOTAL Sim | 未加权 n(flag1/base) |
|---|---|---|---:|---:|---|
| TICDOM2018_H2_buy_online | **消费**：网购者 | 互联网用户（C3=1） | **34.47%** | 34% | 4,152/12,708 |
| TICDOM2018_H8_A_payment_credit_card | **支付**：信用卡 | 网购者（多选） | **68.76%** | — | 2,842/4,238 |
| TICDOM2018_H8_D_payment_on_delivery | 支付/物流：货到付款 | 网购者（多选） | 18.49%* | — | — |
| TICDOM2018_H13_A_problem | 支付问题 | 购买或使用服务应答者 | **7.43%** | 7% | — |
| TICDOM2018_H13_B_problem | **物流**：配送问题 | 同上 | **13.06%** | 13% | 879/7,274 |
| TICDOM2018_H13_C_problem | 质量（投诉类） | 同上 | **11.03%** | 11% | 745/7,274 |
| TICDOM2018_H13_D_problem | 其他交易问题 | 同上 | **38.93%** | 39% | 2,749/7,265 |
| TICDOM2018_H13_E_online_complaints | **投诉**：网上投诉 | 同上 | **18.99%** | 19% | 1,247/7,258 |

（*H8_D 为 18.49% 系修正后重算值；表中"—"处 n 以 indicators.json 为准。多选系列合计可>100%。官方公布值来自官方展开页 TOTAL 行（H2=34%、SITUAÇÕES VIVENCIADAS 列 7/13/11/39/19），复算与公布对账 delta ≤0.93pp。）

抽样误差未计算（方法报告 PDF 在案）；PESO 加权人数为权重尺度相对规模（未做官方人口总量校准），主口径=加权占比；分母纪律（互联网用户/网购者/购买或使用服务应答者）严格分列。

## 4. 编号命名空间（语义映射，如实分列）

- **published_indicator_code**（官网发布编号）：H2=网购者指标 ✓；**H14=POR SITUAÇÕES VIVENCIADAS（网购问题/投诉指标）**——2018 官方页实测存在 ✓（调研候选属实）。
- **questionnaire_variable**（2018 微数据变量）：H2=网购标志 ✓；**H13_A..E=支付/配送/质量/其他问题与网上投诉**；**H14_A..D=卖出渠道（venda）**——微数据命名空间 H14≠发布指标 H14（**命名空间错位**为真实事实，双方均有官方证据，未冒称官方错误）。
- 调研候选 **H5 在 2018 官方枚举不存在**（如实记录）；H6 存在但映射未核，未建卡。

## 5. 知识卡

cards/×5：范围与因果约束方法卡 + 4 张事实卡（消费/支付/物流/投诉，自写中文概括，引文 0 条，本轮数值已随重算更新）。约束：国家调查口径≠Olist 平台用户；无共享实体键；不把调查占比当 Olist 指标；微数据不上传。

## 6. 复现命令

```powershell
.\.venv\Scripts\python.exe scripts\data_collection\07_tic_domicilios.py                 # 下载+微数据加权计算
.\.venv\Scripts\python.exe scripts\data_collection\07_tic_domicilios.py --validate-only # 离线重建（hash 对收据校验）
```

依赖：pandas + openpyxl（既有）。F1 修复含 fail-fast 权重解析（拒绝静默清零）与官方公布表回归对账（官方值写入校验）。

## 7. 局限

1. PESO 加权人数为权重尺度相对规模；抽样误差未计算（方法报告在案）。
2. H2/H13 基数口径按官方公布表显式选择（C3=1 / H13 应答者），与其他可能口径（如 C3∪J3=32.62%）已在开发中比较并排除。
3. H14 语义映射（发布编号 vs 微数据变量）按官方证据分列；未冒称官方错误。
4. 许可：官方调查资料（NIC.br/Cetic.br）；微数据公开下载供研究；再分发许可未声明 → unknown；微数据不上传。

## 8. 审批

- 执行代理：ds-pro/pro worker（本会话）。DS-07-review-1 fail（F1 权重解析缺陷/F2 分母错标/F3 md-json 不一致）→ 按.required_fixes 修正（fail-fast 解析、官方表对账、分母改官方口径、md-json 同步重算）。
- 状态：`ready_for_review`，交同一独立审查者（session-f4a379c5…）增量复审；不进入第 08 项。
