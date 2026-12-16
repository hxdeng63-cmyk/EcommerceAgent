# D01 执行报告 — 固定环境与执行基线（M0 前半）

> 状态：`ready_for_review`（停等 root 派独立审批；不自批、不开始 D02）。执行时刻：2026-12-03 08:55–09:12（Asia/Shanghai）。
> 机器可读版：[execution_report.json](execution_report.json)。

## 1. 前置核验（通过）

十项当前审批全部 pass（approval_summary 10/10 + 各 reviews 顶层 verdict 实读：04 r3、05 r2、06 r4、07 r4、08 r1、09 r3、10 r1）。未重复下载/重写已批资料。

## 2. 完成工作与真实结果

| 工作项 | 实际命令（摘要） | 真实结果 | 产物 |
|---|---|---|---|
| 基线快照 | git status/rev-parse（只读）+ 全量 sha256 | 13 行 porcelain；5 个他人既有修改文件已逐个 hash；未 reset/stash/commit | environment_report.json |
| 已批源指针 | big_data 14 CSV + 扩展 12 文件 hash | 全录入（含 DS09 活跃 2017 247MB） | input_sources.json |
| 磁盘/容器 | docker info/ps/images/inspect、docker system df、wsl -l -v、netstat、ext4.vhdx 定位 | 17 容器/47 监听；**容器真实数据盘=C 盘 WSL ext4.vhdx（28.4GB），预算随 C 盘非 E 盘** | environment_report*.json |
| RAGFlow 镜像 | docker image inspect | `infiniflow/ragflow:nightly` = `sha256:7b19d2fa2327…`（2026-11-29 构建；现状记录，**未拉取/未替换**） | 同上 |
| 隔离环境 | python -m venv .venv-commerce；pip install 5 锚点包 | exit 0；原 .venv 未动 | .venv-commerce/ |
| 依赖锁 | pip freeze → 锁 → 独立环境实测 | **pip check 0 冲突 + 关键 import 全过 + 锚点在锁** → reproducible=True | requirements-commerce.lock.txt + venv_commerce_install_log.json |
| 上游最小任务 | scripts/smoke/upstream_smoke.py（.venv-commerce 运行） | **真实调用成功**：HTTP 200 / content 74 字 / usage 在案（success 判据见 log；仅 import 不算成功） | upstream_smoke_result.md + upstream_smoke_log.json |
| RAGFlow 闭环 | 独立测试 dataset API（建/传/解析/检索） | dataset `f3c22511…` + doc `419c2d9c…`；chunk_count=1/progress=1；**检索命中标记 D01SMOKE-7391**；既有知识库未改 | ragflow_smoke_result.json |
| DSH 入口持久化 | 逐字节副本 + README | sha256 与源一致（`F9E561F5…`）；保留 receipt/UTF-8/超时不重投纪律；无 provider/model 路由 | ops/dsh/ |
| 未改写核验 | input_sources 26 项重哈希 + git 复读 | mismatch=[]；git 13→16 行的 +3 全为本项新增（ops/、.venv-commerce/、锁文件） | integrity_verification.json |

## 3. 失败与过程注记（全部为 D01 工具脚本层，未触碰业务代码）

1. 采集/装锁脚本自身笔误两处（run() 返回类型、freeze 截断）——修复后以最终输出为准。
2. 上游为推理型模型：首跑 max_tokens=300 被推理耗尽（finish=length，content 空）→ 800 后真实产出；已记录 model_note。
3. RAGFlow 文档状态字段本版本为 chunk_count/progress（run 为空）→ 按进度判完成；检索命中独立证实。
4. 首次建测试 dataset 因取 id 笔误中断，遗留同名测试 dataset 已删除（清理记录在结果 json）。

## 4. 未执行/不适用

- PDF 链路：按任务声明不作为本项门禁，未执行。
- Doris/G0：D02 范围。
- `DSH执行任务/D01_execute.txt`：不存在（目录缺失），以 root 派发文本为准。
- 全局 HANDOFF/catalog/reviews/模型绑定：按纪律未改（root 负责）。

## 5. 给独立审批者的核验入口

1. 复核 environment_report*.json（git/磁盘/容器/RAGFlow digest——建议重跑 `docker image inspect infiniflow/ragflow:nightly --format {{.Id}}` 对照）。
2. 重建验证：`requirements-commerce.lock.txt` 在干净 venv 实际安装 → pip check → 关键 import。
3. 上游：读 upstream_smoke_result.md 与 log（success 判据、usage、双 sha256）；可重跑 scripts/smoke/upstream_smoke.py 复现。
4. RAGFlow：用 ragflow_smoke_result.json 的 dataset/doc id 自行检索验证（token D01SMOKE-7391）。
5. 未改写：对 input_sources.json 26 项重哈希 + git porcelain 对照 integrity_verification.json。

## 6. 边界

本阶段**未宣告 G0**（Doris 存储在 D02 验证）；未改全局文档/绑定；未递归派发。本回合到此结束，停等 root 派发独立审批；如 fail，仅修具体阻断项并保存差异后交同一独立审查者复审。
