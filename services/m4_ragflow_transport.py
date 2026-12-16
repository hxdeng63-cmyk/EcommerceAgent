# -*- coding: utf-8 -*-
"""M4 RAGFlow 实例级有界传输适配器（04 所有权；不改第三方 SDK 文件、不猴补全局）。

事实基线（root 隔离反例 runtime/M4_sdk_timeout_counterexample.json + 已装包源码）：
- socket.setdefaulttimeout 对 requests/urllib3 请求**无约束力**：requests 未获显式 timeout 时
  归一 TimeoutSauce(connect=None, read=None)，urllib3 显式 sock.settimeout(None) 覆盖全局默认。
- 因此唯一有界手段 = per-request 显式 timeout；本模块在 RAGFlow **实例**上覆写 5 个传输方法
  （SDK 全部模块经 self.rag 实例方法发请求，覆写即全链生效），不改 SDK 包/其它服务/全局配置。

策略：
- timeout=(connect, read)，均 (0,30] 硬上限（TransportPolicy 校验）。
- GET（只读）：可重试 attempts≤get_max_attempts（默认 3），指数退避，总预算 get_total_budget_s；
  仅对 Timeout/ConnectionError 重试；HTTP 状态码原样透传（调用方/SDK 决定语义）。
- POST/PUT/PATCH/DELETE（变更型）：**不自动重试**；超时/连接中断 → TransportUnknownOutcome
  （结果未知：必须回读/幂等 reconcile 验证后由调用方决定是否重发——m4_build_index 的
  reconcile 与受控快照审计即承担该角色）。
- 错误脱敏：异常消息经 mask_transport_detail（注册秘密精确替换 + header/键值形态掩码 +
  URL 去 query），零 Authorization/key/原始 auth 错误正文出本模块。
- 不承担业务幂等：transport 只保证有界与语义分类；幂等由调用方（reconcile/审计）保证。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Optional
from urllib.parse import urlsplit

import requests
from ragflow_sdk import RAGFlow

TRANSPORT_HARD_CAP_S = 30.0


class TransportError(RuntimeError):
    """脱敏后的传输层错误（不含 auth/header/query/原始 provider 错误正文）。"""

    def __init__(self, code: str, masked: str):
        super().__init__(f"{code}: {masked}")
        self.code = code
        self.masked = masked


class TransportUnknownOutcome(TransportError):
    """变更型请求超时/连接中断：服务端是否已执行**未知**——禁止据此自动重发；
    调用方必须回读/幂等 reconcile 验证后再决定。"""


@dataclass
class TransportPolicy:
    connect_timeout_s: float = 10.0
    read_timeout_s: float = 30.0
    get_max_attempts: int = 3
    get_backoff_s: tuple = (0.2, 0.5)
    get_total_budget_s: float = 45.0
    sleep: Callable[[float], None] = time.sleep
    extra_mask_values: list = field(default_factory=list)

    def __post_init__(self):
        for name in ("connect_timeout_s", "read_timeout_s"):
            v = float(getattr(self, name))
            if not (0 < v <= TRANSPORT_HARD_CAP_S):
                raise ValueError(f"{name}={v} 必须在 (0,{TRANSPORT_HARD_CAP_S}] 秒（root 反例："
                                 "socket 全局默认无约束力，只有显式 per-request timeout 才有界）")
        if int(self.get_max_attempts) < 1:
            raise ValueError("get_max_attempts 必须 ≥1")
        if float(self.get_total_budget_s) <= 0:
            raise ValueError("get_total_budget_s 必须 >0")


def _mask_url(url: str) -> str:
    try:
        sp = urlsplit(url)
        return f"{sp.scheme}://{sp.netloc}{sp.path}"
    except Exception:
        return "<url>"


def mask_transport_detail(text: str, extra_values: Optional[list] = None) -> str:
    """传输错误脱敏：注册秘密精确替换 + 敏感键赋值/Bearer/Cookie 形态掩码 + URL 去 query。"""
    import sys
    from pathlib import Path
    services = Path(__file__).resolve().parent
    if str(services) not in sys.path:
        sys.path.insert(0, str(services))
    import m4_llm_client as llmc
    out = llmc.mask_secrets(str(text), extra_values or [])
    # Bearer/Cookie 已由 llmc 补防线覆盖；这里再去 URL query（防 token 入 URL 形态）
    try:
        import re
        out = re.sub(r"(https?://[^?\s]+)\?[^\s]*", r"\1?…", out)
    except Exception:
        pass
    return out


def make_bounded_ragflow(api_key: str, base_url: str, policy: Optional[TransportPolicy] = None,
                         version: str = "v1") -> RAGFlow:
    """构造实例级有界 RAGFlow 客户端：仅覆写该实例的 5 个传输方法（不改 SDK 类/包）。

    SDK 全部模块（DataSet/Document/Chunk/Chunk update…）都经 self.rag.<method> 发请求，
    实例覆写即全链生效（含 rf.retrieve 的 POST /retrieval 查询路径）。"""
    pol = policy or TransportPolicy()
    rf = RAGFlow(api_key=api_key, base_url=base_url, version=version)
    timeout = (pol.connect_timeout_s, pol.read_timeout_s)
    headers = rf.authorization_header
    # 专用 Session：trust_env=False（不读系统/环境代理——root 环境实测 WinINET 代理会截胡本机请求；
    # 01 阶段 F1 结论）。代理豁免与超时均实例内生效，不改任何全局配置。
    session = requests.Session()
    session.trust_env = False

    def _one(method: str, path: str, *, json=None, params=None, stream=False, files=None):
        url = rf.api_url + path
        return session.request(method, url, json=json, params=params, headers=headers,
                                stream=stream, files=files, timeout=timeout)

    def _bounded(method: str, path: str, *, json=None, params=None, stream=False, files=None):
        retryable = method == "GET"
        attempts = int(pol.get_max_attempts) if retryable else 1
        started = time.monotonic()
        last: Optional[TransportError] = None
        masked_extra = pol.extra_mask_values + [api_key]
        for i in range(attempts):
            if retryable and i > 0:
                remained = pol.get_total_budget_s - (time.monotonic() - started)
                if remained <= 0:
                    raise TransportError("GET_BUDGET_EXCEEDED",
                                          mask_transport_detail(f"attempts={i} elapsed_exceeds_"
                                                                 f"budget={pol.get_total_budget_s}s",
                                                                 masked_extra))
                pol.sleep(min(pol.get_backoff_s[i - 1] if i - 1 < len(pol.get_backoff_s)
                               else pol.get_backoff_s[-1], max(remained, 0)))
            try:
                return _one(method, path, json=json, params=params, stream=stream, files=files)
            except requests.Timeout as e:
                last = TransportError("HTTP_TIMEOUT",
                                       mask_transport_detail(f"{type(e).__name__} "
                                                              f"timeout={timeout} "
                                                              f"url={_mask_url(getattr(getattr(e, 'request', None), 'url', '') or '')}",
                                                              masked_extra))
                if not retryable:
                    raise TransportUnknownOutcome(
                        f"{method}_UNKNOWN_OUTCOME",
                        last.masked + "（变更型请求结果未知：回读/幂等 reconcile 后再决定重发）") from None
            except requests.RequestException as e:
                req_url = getattr(getattr(e, "request", None), "url", "") or ""
                last = TransportError("HTTP_TRANSPORT",
                                       mask_transport_detail(f"{type(e).__name__} "
                                                              f"url={_mask_url(req_url)}（传输中断已脱敏）",
                                                              masked_extra))
                if not retryable:
                    raise TransportUnknownOutcome(
                        f"{method}_UNKNOWN_OUTCOME",
                        last.masked + "（变更型请求结果未知：回读/幂等 reconcile 后再决定重发）") from None
        raise last if last is not None else TransportError("HTTP_TRANSPORT", "exhausted")

    rf.get = lambda path, params=None, json=None: _bounded("GET", path, params=params, json=json)  # noqa: E731
    rf.post = lambda path, json=None, stream=False, files=None: _bounded(  # noqa: E731
        "POST", path, json=json, stream=stream, files=files)
    rf.delete = lambda path, json: _bounded("DELETE", path, json=json)  # noqa: E731
    rf.put = lambda path, json: _bounded("PUT", path, json=json)  # noqa: E731
    rf.patch = lambda path, json: _bounded("PATCH", path, json=json)  # noqa: E731
    rf.m4_transport_policy = pol  # 观测面（attempts/budget 由调用方按需审计）
    return rf
