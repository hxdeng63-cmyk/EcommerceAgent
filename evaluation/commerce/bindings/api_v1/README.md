# evaluation/commerce/bindings/api_v1/

M5 API transport binding v1——**仅运输字段/路径映射与源绑定**；非人工金标、非 07 runner/评分器、不产出成绩。

- `binding.json`：40 case IDs 的 transport 映射（24 normal + 8 澄清/超范围 plan 层 + 2 边界经正常 transport + 6 fault harness_pending）；body 仅 question/client_request_id 白名单；C14 消费约定内嵌（awaiting 元数据可空/澄清经 plan.json 有界等待/WS close≠产物就绪/S1 无 force 重跑）。
- `manifest.json`：源绑定（冻结 cases/manifest/oracle/adoption + 已批 05 API 契约与 app/router/worker/store/tx/events/serve + 05-review-1 + 9 CSV 原样引用）；不绑动态台账/PID/current demo 8765。
- `resolution.json`：旧 adoption `api_binding_pending=true` 为历史不可改；本文件说明 normal transport 已绑定、fault harness/grader/UI 仍待 07。
- `validate_bindings.py`：机械核（40 ID 完整唯一/24+8+8/源 SHA/body 白名单/冻结零改动/pending 如实）。

## formal run namespace（07 首轮前必读）
serve 模板见 binding.json serve_recipe：独立 `--data-dir/--output-dir/owned port`（demo 8765 非 formalrun）；PID/URL/时刻以启动实印 JSON 记录，模板不预填。首轮逐例必须核 `outcome=created`（全状态同问句去重：换 crid 不重执行——dedup 即命名空间污染信号）。

生成：2026-12-05T12:00:26+00:00
