# KB514F 执行报告（容器 hosts 单域追加：已应用并验证）

- `producer_session=session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`；`actual_turn=9`；nativePro `yijing/glm-5.4/pro`（root 授权 prompt 所给）。
- `self_approved=false`；`ready_for_review=true`；`stopped_writing=true`；`kb_published=false`；`real_embedding=false`；`real_retrieval=false`；`default_chat20=8/20`；`local_release=false`；`full_project_complete=false`。
- **`network_ready=true`**——含义仅限：容器层 DNS 阻塞已解除，`getent` 现在只把 `api.siliconflow.cn` 解析到已验证公网 IP。**这不等于发布可用**：本批禁止 embedding/retrieve/publish，仍未测。
- 结果：**已改变**（`changed=true`），**回滚未触发**（`rollback_triggered=false`）。

## 做了什么

对 `docker-ragflow-cpu-1`（镜像 `sha256:7b19d2fa…`，与 grant 一致，未重启/未重建）的 `/etc/hosts` **就地追加** 70 字节（同 inode，不重命名——该文件是 Docker bind-mount）：

```
# CommerceAgent KB514F dev-temporary
47.238.75.100 api.siliconflow.cn
```

| | 字节 | SHA256 | uid/gid/mode | inode |
|---|---|---|---|---|
| before | 249 | `d2b3a79f…85e4d0` | 0/0/644 | 476621 |
| after | 319 | `dcd3d085…38b78` | 0/0/644 | 476621 |

写前再核 before SHA 一致；写后：after SHA 与预期一致、**前 249 字节逐字等于 before**、uid/gid/mode/inode 全部不变、未触碰其它文件。before 字节与元数据已存 `Temp/kb514_author/KB514F/hosts_before.bin` / `.meta.json`。

## 前置条件（全部新验）

- **P1 身份**：容器 id / 镜像 / 运行态一致；未重启、未重建、未动共享服务。
- **P2 双独立 DNS**：AliDNS `223.5.5.5` 与 DNSPod `119.29.29.29` 直连 UDP 均返回 `[47.238.75.100, 47.83.139.152]`（含 grant IP），各重复 4 次稳定。另用 Google / Cloudflare / Quad9 / OpenDNS 四家独立 corroborate，答案完全一致。无解析器返回不含 grant IP 的答案 → **无冲突**，未替换 IP。
- **P3 TLS**：`47.238.75.100:443` + SNI `api.siliconflow.cn`，TLSv1.3，`check_hostname=True`、`CERT_REQUIRED`，DigiCert 链，SAN `*.siliconflow.cn` 覆盖该域；**未使用任何 insecure 选项**。
- **P4 hosts 现状**：无该域既有映射；工具齐备；root 可写。

**一处如实说明**：第一轮 DoH 探测里 `doh.pub` 返回了不同的地址对（`139.224.190.37` / `8.153.154.229`），我的脚本按更严格读法判为 conflict，我**在写入前停下**，只读地在 6 家解析器上刻画差异后再决定。判定依据：两家 grant 指名解析器 + 四家独立解析器一致；`doh.pub` 经宿主代理出口（`127.0.0.1:7897`）拿到的是 SLB 的另一边缘地址池，而 DNSPod 自身 UDP 返回 grant 对——不是权威冲突。AliDNS DoH 经宿主出口 HTTP 400（请求路径产物，非 DNS 事实）。全部记录供独立复核。

## 后置条件

- `getent hosts api.siliconflow.cn` → **`47.238.75.100`**（单一答案）；`getent ahostsv4` 同；**无 `198.18/15`**。
- SSRF 守卫与 TLS 校验**原样保留**（未绕过、未改配置）。
- **容器内 TLS 探针未测**：镜像无 `IO::Socket::SSL`、无 python3，grant 禁止装包。宿主侧对该 IP+SNI+CA 链的 TLS 已通过。

## 未变

旧 KB 28/28、M4 800/800、partial dataset `92dbbfea…` 1 doc / 0 chunk、候选 53、approval、KB 源码、namespace journal——全部未改。Clash/Mihomo、Windows hosts/DNS/代理、容器重启/重建/装包：均 0。grant 62 witness 前后均无漂移。

## 恢复

`Temp/kb514_author/KB514F/restore_hosts.py`（`--dry-run` 已验证：eligible、未写）。条件式：仅当容器/镜像一致且当前文件 **等于本次 after SHA** 时，同 inode 截断写回归档 before 字节并 `chmod 644`；若文件已被他人改动则拒绝覆盖。

## 开发临时映射说明

- **依赖**：RAGFlow 容器对 `api.siliconflow.cn` 的 embedding 现在依赖这行静态映射。若 SiliconFlow 把 `47.238.75.100` 轮换出 SLB，embedding 会再次失败（症状：向该 IP 的连接错误）。
- **失效处置**：重跑双源 DNS 核验；若该 IP 已不在权威答案里，先恢复（删映射），再凭新 grant 用新验证的 IP 重新规划——**不要**无 grant 原地改 IP。
- **容器重建限制**：`/etc/hosts` 是 bind-mount 自容器目录；`docker restart` 保留，但 `docker rm` / `compose up --force-recreate` 会重新生成 `/etc/hosts`，映射丢失，需凭新 grant 重做。故意未持久化到 compose/DNS。
- **范围**：仅开发机 `docker-ragflow-cpu-1`。

## 下一步

root → 独立 Flash（actual 10）只读核验。**恢复发布需另签 grant**（本批未授权）。
