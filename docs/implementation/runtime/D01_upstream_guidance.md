# D01 原上游执行路径核对

root根据独立只读explorer源码发现提供本说明，供执行pro修B-01，不代替独立审批。没有运行模型/数据库或修改业务代码。

真实入口：api/server.py:89 -> agent/main_agent.py:71 run_deep_agent -> :135 get_main_agent -> :44 create_deep_agent -> :151 astream -> tools/markdown_tools.py generate_markdown。当前requests直连脚本不证明该路径。

最小完整入口可在新的smoke脚本中、独立进程内包装agent.main_agent.create_deep_agent，仅为验收注入受限工具/空子代理/末尾AgentMiddleware，随后调用原run_deep_agent；仍使用原agent.llm.model、真实DeepAgents图和原generate_markdown工具。不修改原业务文件，不将替代脚本称为原入口。若仅直接构造图调用ainvoke，须明确只是原模型+框架+工具，不宣称完整业务入口已运行。

重要：本机DeepAgents 0.4.3即使tools=[generate_markdown],subagents=[]，仍加入通用子Agent、filesystem/task/todo middleware。真正白名单须在末尾middleware的awrap_model_call过滤request.tools仅generate_markdown，在awrap_tool_call拒绝任何其他工具，并校验固定filename/path/次数。不能仅靠提示词或subagents=[]声明受限。原resolve_path允许绝对路径，所以必须验证目标文件位于本阶段固定测试目录。

run_deep_agent会初始化data/checkpoints.db，并捕获异常；在smoke独立进程中将checkpoint连接限定到新的实际SQLite测试文件（真实保存器，不mock成功），保存路径/大小证据，原业务checkpoint不改。输出上下文用api.context.set_session_context/reset_session_context，精确签名以本地源码为准。协程返回不代表成功。

固定任务示例：给定定义“交付订单数按order_status=delivered的order_id去重，按下单日期统计，不计取消或未交付，不把明细或支付记录当订单数”，要求调用generate_markdown，filename=upstream_framework_smoke.md，path为空；不搜索、不查询数据库、不调用PDF。输入完全非敏感。

成功同时具备：真实AIMessage的generate_markdown工具调用、对应ToolMessage、最后模型响应、固定目录内由原工具生成的非空Markdown；记录事件、运行标识、模型元数据/usage、包版本、文件hash与异常。脚本不得自己write_text来伪造工具产物。

依赖：实际原入口eager imports除deepagents/langchain/langgraph/openai/httpx外，还需PyYAML、aiosqlite、langgraph-checkpoint-sqlite、fastapi、mysql-connector-python、ragflow-sdk、tavily-python、python-dotenv等；按本机原.venv实际可运行版本建立新上游锁。只读发现版本deepagents0.4.3、langchain1.2.10、langgraph1.0.9、aiosqlite0.22.1、checkpoint-sqlite3.0.3，必须重新核对实际包元数据后使用，不能盲填。Tavily导入时需已有key但不得打印或发出搜索。生成Markdown不需要PDF转换。
