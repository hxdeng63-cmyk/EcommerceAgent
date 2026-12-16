# U1-02 执行报告 rev2（turn6 定点修复轮）

- 继承独立 FAIL：`U1-02-review-1.json`=`e372bcbe…`（B1 blocking + NF1-NF6）；同一 Flash C 会话复审。非自我批准。
- 会话 `session-0ff5c6be…` 第 **6** 实际回合（前次 CLOSED5=A5，已归档 `execution_report.rev1.json/.md`=`b9a3cc8f…`/`9c70f621…`；root 55 文件快照未触碰）。

## 逐发现修复（1-8/10 项全部完成并验证）

| 项 | 修复 | 验证 |
|---|---|---|
| **B1** owner 预算绑定 | submit 增 capability_call_id/turn_budget/turn_deadline → task 维度不可变 owner 绑定（首个提交者；alias/并行/后续 turn 不偷账）；`_effective_runner` 按 task 绑定构造 charged planner；require 路径缺预算 fail-closed（interrupted+零排程）；provider 全局闭包弃用 | M1（production 分支 stub 捕获：budget=OWNER、child 同一；alias 不偷账；直连 4 实例逐笔 charged）+ 真实运行 owner 字段实证 |
| **NF1** 预算/允许面 | 中间件 handler 前 `charge_tool_call`（12，第13零IO）；task 入口 `charge_capability_submit`（C2/K1/R1，第二次 K/R 入口前拒）；显式白名单（未知 canary 零 IO）；显式 StateBackend | M2（顺序/并发批次计数准确；canary/入口拒全过） |
| **NF2** 新有界传输 | Commerce 自有 httpx 接缝（不再 super 旧 connect30）；connect≤5、read≤30 随剩余收敛；逐笔脱敏日志（started/result/role/turn/child/charged，失败入账） | M1_d 4 实例 transport_error 逐笔 + 真实运行 2 笔 ReadTimeout 逐笔持久化 |
| **NF3** 整轮 180s | 工厂缺省共享唯一时钟；中间件截止门（过期 tool/task 零 IO）；等待无 ≥5 下限；在途真实标识（worker_future_done）；Tavily 协作等待+不可强停如实标注 | M3（过期零 IO；等待中过期→cancel_requested+running+future 未完→最终真实收口） |
| **NF5** call ID | submit 接收并注册同一 ID 进 links；summary=真实 links ID；owner/alias 分列 | M4 + 真实运行 summary==links |
| **NF6** 协议 | to_openai_messages 完整 assistant.tool_calls/tool_call_id/name；真实请求负载批量关联实证 | M5 |
| **NF4** 逐笔持久化 | 类级 ALL_HTTP_ATTEMPTS/ALL_ATTEMPT_LOGS + 每 turn charges 全量入 run JSON | 3 个运行 JSON 逐笔在案 |
| **item7 allowed_fetch** | urljoin 相对跳转/逐跳公网校验/流式 1MB 截断标注/content-type 白名单/read 随剩余/诚实错误 | 代码重写 + M3 过期零网络（未对真实私网发探针） |
| **NF1继承(统计)** | addendum=a61f3125… 继续附 | 本轮独立分母见下 |

## 回归（无退化，新 rev 输出不覆写旧证据）

U1-01 核心 **27/27**、收口 **11/11** 全过（副本探针，输出重定向至本轮 evidence）。

## 真实运行（今日 3 次，全部保留；独立分母）

| 运行 | 结果 |
|---|---|
| 20261209T103829 | commerce 提交→planner **2×ReadTimeout**（charged/逐笔持久）；knowledge embedding 域名 fake-ip 真实失败；Tavily timeout 形参探针缺陷 |
| 20261209T104243 | commerce 4 轮未派发→supervisor 桶耗尽（促成一轮派发纪律）；**knowledge 完成**（真实工具链）；research 第 3 次派发入口拒（NF1 行为） |
| 20261209T104608 | **commerce 正确派发**+owner 绑定+links 同 ID+**2 笔 charged ReadTimeout**；knowledge/research supervisor 首聊 ReadTimeout |

## ⚠ 真实上游阻塞（如实报告 root；按令不强行重试）

1. **axonhub 今日间歇 read>30s**：commerce planner（8.6k prompt）两笔 30.3s ReadTimeout；另一运行小 prompt 亦超时。30s 为契约硬界、单次尝试无隐藏重试——上游波动非代码路径（12-07 同链路成功史留档）。
2. **本机 DNS fake-ip**：api.siliconflow.cn→198.18.0.63 → KB 语义检索真实失败；已诚实降级 registry+manifest 并显式标注（12-07 语义成功史留档）。

二者均为外部/环境依赖；**约定语义在失败路径同样成立**（单次尝试、发送前扣账、失败已计、不改写、逐笔日志）。上游恢复后按同一探针补跑绿证即可，无需新代码。

**ready_for_review = false**（第 1-8/10 项完成；第 9 项三能力绿色完成被真实上游阻塞——如实报 root 裁决：等待恢复补跑，或交同一 C 以成功史+失败史裁量）。停写，结束 turn6。
