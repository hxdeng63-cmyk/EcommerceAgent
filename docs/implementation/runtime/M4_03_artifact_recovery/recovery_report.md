# M4-03 m4_corpus_verify.json 历史字节取证报告（not_recovered）

状态：**not_recovered（取证恢复/未恢复口径，非审批结论）**。目标：`docs/implementation/M4-03/m4_corpus_verify.json` 原件 2113B / SHA256 `7c9c74e480ac70ea0305ee8c544012d99543cb46b817143206cb9d3460de71db`（03 review 绑定；04 复跑后现文件已为 `c0c60a19…` 覆写）。时间：2026-12-04T07:52:00Z（系统 UTC 实读）。

## 检查范围（严格限定）
| 档案 | seq 范围 | 范围内记录 | tool/result |
|---|---|---|---|
| session-da2c37a1…（03 执行 turn1） | 5..595 | 591 | 117 |
| session-f3cb5fad…（03 独立审批 turn1） | 5..276 | 272 | 57 |

仅处理 `type=tool/result` 公开返回；`tool/call` 只看名称/目标文件指示用于定位（两档案共 11 条 call 引用了文件名：exec seq 295/340/527/534/541/546/568；review seq 90/105/229/234）。assistant/message、analysis、compaction、auth、私有 analysis 一律未读未输出。解码：miniconda python zstandard 0.25.0 只读流式（venv 无包、未安装）。

## 尝试与结果
- 允许变换穷举：原文直取、行号包装剥离（多形态）、LF/CRLF 与尾换行组合、BOM、字面 `\n \" \t` 还原、`\uXXXX` 解码、含 corpus_version 常量（`9b660bc6…`）的内嵌平铺 JSON 子串抽取。
- 穷举量：pass2 全公开 tool/result ≥300 字符串 **227** 条 + pass3 常量锚定 **13** 条 + pass1 文件名候选 **30** 条——**无一与目标 SHA 字节级全等**。
- 命中引用的返回逐一分类（head 实证）：`m4_corpus_verify.py` 脚本源码读取（exec seq296）、build/load 摘要、selection_stats 读取、dml_probe 摘要、SHOW GRANTS 片段、corpus pointer JSON（exec seq436/441/523/530/542/564）；M4-03 目录列表（review seq25）、sanitized_version 预期行（seq136）、保护哈希清单（seq178）、secret 扫描输出（seq183）。**均非目标 JSON 逐字全文。**

## 结论
限定公开记录内，目标文件的逐字全文从未经公开工具原样返回（或不存在字节等价可复原副本）。因此：**不写** `m4_corpus_verify.original_bytes.json`（无全等字节，绝不冒称恢复）；当前 M4-03 文件与一切阶段产物未触碰。本结论仅覆盖上述两档案与 seq 范围的公开返回，不构成"全机绝对不存在"断言；B01 注释由 root 与原 flash 依 hash 决定。扫描脚本留存自有 Temp/m4_03_recovery/（scan_sessions.py / scan2_sessions.py / scan3_sessions.py；扫描原始记录未改写）。
