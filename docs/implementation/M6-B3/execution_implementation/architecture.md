# M6-B3 候选架构 r3（execution_implementation）

- 沿用 r1/r2 架构（只读）。r3 新增组件与数据流：
- **executor**：计划绑定 / 装载+回读 / RF 唯一 ID 分页 / mutation gate / post-GET 发布校验
- **provisioning**：root anchor 解析 / registry 成员 / 初始化驱动 / 原子发布
- **cli**：统一 in-process 入口；生产信任 = anchor；无 fixture 开关
- **tests**：实际 driver 正向合成链 + 全部负向探针（combined in-process runner）
