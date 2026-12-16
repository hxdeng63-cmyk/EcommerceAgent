# 开发机默认入口

已完成 MC07F revision3 独立审批、root 登记及真实激活。访问：<http://127.0.0.1:8774/unified>。

新会话默认使用已签 Doris 514 数仓、`commerce-kb-514-v1` 知识库及批准的评论索引组合，指标覆盖 M01–M20。旧会话保留旧组合，不自动迁移。原五个会话、四条历史记录及五条旧 alias 映射保留。

可以在页面新建会话输入：

- `M18 2018-06`：实际已验证，返回四类支付方式的金额与份额。
- `解释 M01 口径`：实际已验证，返回新版知识库依据。检索内容可能截断，答案会标注证据不足。

在仓库根目录启动和停止服务：

```powershell
& ops/unified/start_unified.ps1 -Model glm-5.4
& ops/unified/stop_unified.ps1
```

服务已经运行时无需重复启动。保持默认 `output/unified/conversations` 与 `output/unified/_runtime` 路径；本版本尚未支持任意 runtime_dir 布局。模型配置和私有只读连接资料由既有本机配置提供，不写入此文档。

验收原件见 [root 激活核验](../runtime/MC-07F_root_activation_verification.json)、[实现独立签收](../runtime/MC-07F_root_adoption.json)、[独立审批](independent_review_r3/review.json)。全套二十指标真实候选资格证据按原始 SHA 复用，root 最终激活后另测一次真实数值请求和一次知识请求。

当前仍有两个展示问题：`/api/unified/metrics` 的顶层旧摘要显示 8/20，嵌套 `default_bundle` 才是实际经过审批和源验证的 20/20 状态；支付金额的回答摘要沿用 ratio 单位及“品类”标签，原始报告的金额字段与支付类型正确。两项记录在 root 核验的 B5 待修清单。

完整 V1.0.0 尚未验收。M6 分析工具、有效评论扩容、六类知识覆盖、复合场景集成，以及 M7 人工确认、独立评估、消融和最终 RC 继续进行。当前启动入口不等于这些项目已经完成。生产部署不属于本轮交付。
