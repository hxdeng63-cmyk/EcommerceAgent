import os

import httpx
from dotenv import find_dotenv, load_dotenv
from langchain.chat_models import init_chat_model

# 加载配置文件
# find_dotenv() 确保找到 .env文件 递归查询当前项目文件夹
load_dotenv(find_dotenv())

# AxonHub 网关 TLS 握手偶发中断：传输层先做连接级重试，
# 再叠加 openai SDK 层的 max_retries，双保险。
_http_client = httpx.Client(
    transport=httpx.HTTPTransport(retries=8),
    timeout=httpx.Timeout(600.0, connect=15.0),
)
_http_async_client = httpx.AsyncClient(
    transport=httpx.AsyncHTTPTransport(retries=8),
    timeout=httpx.Timeout(600.0, connect=15.0),
)
model = init_chat_model(
    model=os.getenv("LLM_QWEN_MAX"),
    model_provider="openai",
    max_retries=5,
    http_client=_http_client,
    http_async_client=_http_async_client,
)
