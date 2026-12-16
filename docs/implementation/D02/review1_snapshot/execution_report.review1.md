# D02 执行报告 — 部署并验证最小 Doris 环境（M0 后半 + G0 前提）

> 状态：`ready_for_review`（停等 root 派独立审批；不自批、不开始 D03）。执行窗口：2026-12-03 12:0x–12:4x（Asia/Shanghai）。
> 机器可读版：[execution_report.json](execution_report.json)；冒烟证据：[doris_smoke_evidence.json](doris_smoke_evidence.json)。

## 0. 前置核验

D01 最新独立审批 **pass（D01-review-3）**；D01 execution_report.json（hash 在 precondition_and_resources.json）status=ready_for_review；执行与审批回合均已结束 → 依赖成立。

## 1. 版本与镜像锁（官方当期实测，禁止 latest）

| 项 | 值 | 来源 |
|---|---|---|
| 稳定版本 | **4.1.5-release**（2026-10-15 发布） | api.github.com/repos/apache/doris/releases 实测（4.1 线最新；无 pre-release） |
| FE 镜像 | `apache/doris:fe-4.1.5`，ID/RepoDigest `sha256:bd0149d76fd0…9305c` | docker image inspect |
| BE 镜像 | `apache/doris:be-4.1.5`，ID/RepoDigest `sha256:10d282e1bd68…b9a11` | docker image inspect |
| 拓扑 | 1 FE + 1 BE 开发环境（不宣称分布式加速/高可用） | — |

镜像 ID == RepoDigest（apache/doris 官方 CI 推送），逐字记录于 execution_report.json.version_lock。

## 2. 部署（独立项目 commerce-doris）

- `deploy/doris/docker-compose.yml`（config 验证 exit 0）；网络 `172.20.0.0/24` 静态 IP（FE .2 / BE .3）；端口仅绑 `127.0.0.1:8030/9030/8040`；命名卷 `doris-fe-meta/doris-be-storage`（位于 C 盘 docker_data.vhdx——D01 B-05 修正口径）；内存限 3g/7g；conf 以可写挂载（镜像入口需追加 enable_fqdn_mode 等，`:ro` 会导致 init 失败——迭代实录见 §5）。
- 入口契约三轮实测修正（全部留痕于 execution_report.failures_and_iterations）：缺 FE_SERVERS/FE_ID → SERVERS 主机名格式拒（镜像仅接受 IP）→ BE 需 `FE_SERVERS`+`BE_ADDR=ip:9050`（ELECTION 模式；entry_point.sh validate_environment 源码级核对）。
- BE 由镜像脚本自动 `ADD BACKEND`（经 mysql 到 FE），未手工注册。

## 3. 验收结果（doris_smoke_evidence.json 8 相位全 pass）

| 验收项 | 结果 |
|---|---|
| 1 FE/1 BE 存活 | SHOW FRONTENDS/BACKENDS Alive=1/1；SELECT VERSION=4.1.5-release(实测串在 evidence) |
| SQL 可复现 | CREATE DATABASE/TABLE/USER/GRANT 全部经 MySQL 协议实测 |
| 小批导入可复现 | Stream Load（同网络 ETL runner `curlimages/curl:8.10.1`，`--location-trusted` 指向自有 BE）Status=Success、NumberLoadedRows=5 |
| 只读拒写 | commerce_app INSERT 实测被拒（错误串在 evidence；GRANT 仅 SELECT_PRIV；SHOW GRANTS FOR 输出留档） |
| 重启持久化 | `compose restart fe be` 后 probe 5 行仍在、BE Alive |
| 既有服务未破坏 | RAGFlow 栈（ragflow-cpu/es01/nats/kvrocks/minio/mysql/nginx）与 Dify 栈（api/worker/web/sandbox/weaviate/redis/db_postgres）全部 Up 25h（初版检测逻辑按前缀误判，已修正并注明） |
| D01 仍成立 | 前置快照 precondition_and_resources.json（本轮复测：vhdx 36.49 GiB、C 余 227.3 GB、Docker 8C/19.53 GiB、RAM 34.1 GB 总量、计划端口全空闲） |

- 凭据纪律：密码运行时生成→仅写 `deploy/doris/.env.local`（`.gitignore` 已加）；`config/doris.example.yaml` 全空值；容器内 mysql 密码走 `MYSQL_PWD` env、curl 凭据走容器 env 注入——宿主命令行/报告/日志零凭据。
- Stream Load 网络验证：FE 307 重定向至 BE 时 curl 默认丢 Authorization → 改 `--location-trusted`（仅指向自有 BE，非盲目转发）；ETL 侧=runner 容器实测、应用侧=宿主 MySQL 协议实测。

## 4. 资源与 OOM

docker stats（稳态）：FE 1.13GiB/3GiB（CPU 19.6%）、BE 890MiB/7GiB（CPU 9.5%）；导入批 5 行极小；全程无 OOMKilled。D02 容量预算按 D01 双口径（镜像/卷=C 盘 vhdx；bind=E 盘）。

## 5. 失败与迭代（全部留痕）

入口参数三轮（缺参→主机名拒→BE_ADDR 契约）；conf `:ro` 修复；GRANT 语法两轮（4.x：`SELECT_PRIV,LOAD_PRIV`；`SHOW GRANTS`）；Stream Load NOT_AUTHORIZED 定位为 curl 重定向丢凭据；doris_smoke 脚本自身三处笔误（compose 传参、装饰器掩蔽、sh 转义）——均未触碰业务代码/他人服务。

## 6. 未执行/边界

- 多 BE/HA、全量导入（D06）、root 全局文档/HANDOFF/catalog/reviews：未做（root 负责）。
- G0 由独立审批 pass 后 root 宣告；未开始 D03；未递归派发。
