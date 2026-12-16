# M6-B3 候选架构 r2

- 数据流与 old→candidate 映射沿用 r1 `preparation/architecture.md`（只读）。
- r2 变更：
  - **trust_anchor**：m6_authority_v2 — 锚定 root 策略（空）→ TrustPolicy；production_trust()/FixtureTrust（仅测试）
  - **release**：候选 m4_release m6 段：verify/write/read_with_authority/move_current 均需 trust + 时钟
  - **metadata**：Doris *_PRIV、map 表键前缀、IV+CV 过滤分页、list-only 分页规则、parser_config identity、初始化阶段
  - **reader**：index_version 贯穿 adapter；重复/跨版本行拒绝
  - **selector/kb_reader**：不插 sys.path；显式 live repo 绑定
  - **cli**：生产 read 需受信 authority；apply/index 先 trust 再 phase gate
