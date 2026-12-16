# U2-04 正式48执行报告（turn39——执行失败轮如实交付）

- run_dir=formal_20261212T130134（root预绑定固定源v9；48/48执行0skip0error exit0）；**acceptance_pass=false（原值）**
- **根因=环境性限流**：05:03-05:05Z 上游通道 GLM_Sub_子逸 local RPM 20 exhausted——RT-09/RT-10/CE-01 MODEL_UNAVAILABLE 真实失败（guard=failed 零来源）；MT 窗内空答级联（published 但空文本，内容 fail 由原评分捕获）
- normal 21/32（差9）+ governance 16/16✓；must 空；非源码回归证据：同源码 B37/B38 局部全过+22 源 start==end 零漂移；唯一非限流 fail=CE03 两已知不可满足式
- pre-run 绑定=root 生成（3bb8d67f…启动前实算一致；本B未生成/未改/未替换）；22 项 live=archive=declared 全等；post-run link 已写（22 项始末全等）
- 证据树并集重建：**9273 文件/70 roots**（root retained 51树8173+B38 delta+本轮+归档v1-v9；rows逐文件SHA/bytes；absent空）
- B35 报告原字节归档 revisions/turn35_finalreport/（887f43ed…）；历史 full/partial/local 全保留；8772=pid14244 健康；8774 runner 自停释放
- **ready_for_review=false**——门槛未过完整交付失败，不另跑；root 处置环境恢复后另派预绑定轮；D 主终审待通过轮
