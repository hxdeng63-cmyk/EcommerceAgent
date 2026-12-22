"""M4-01 独立 LLM 客户端（能力核验专用；不修改受保护的 agent/llm.py 与任何 provider 配置）。

设计约束（M4-01 派发）：
- 凭据只从既有私有配置在内存读取；禁止明文进入命令参数/stdout/JSON/MD/请求响应原始日志。
- 真实请求 header/body 只输出白名单摘要；第三方 raw error 脱敏（保留类型/状态码/必要 host/path）。
- 真实外部 API 超时 ≤30s、有界重试；不做任何代理/端点/模型配置的持久化修改。

配置事实（2026-12-04 实测）：
- 仓库 .env 仅含 OPENAI_API_KEY / MYSQL_* / RAGFLOW_API_KEY（无 OPENAI_BASE_URL / LLM_QWEN_MAX）。
- D01 真实成功链路（docs/implementation/D01/upstream_smoke_log.json）记录 model=glm-5.3-flash，
  进程环境由派发 shell 提供；HANDOFF.md L17 记录 AxonHub 端点 https://axonhub.yijingcv.cn/v1。
  二者为「既有实际配置的文档化事实」，非本模块发明。
"""

from __future__ import annotations

import json
import re
import socket
import time
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

REPO = Path(__file__).resolve().parents[1]

# 与 scripts/smoke/monthly_query.py run_nl_eval L83 完全相同的两份 env 文件与顺序
ENV_FILES = (REPO / "deploy/doris/.env.local", REPO / ".env")

# 文档化回退来源（非凭据；真实 key 仍只来自 .env OPENAI_API_KEY）
FALLBACK_BASE_URL = "https://axonhub.yijingcv.cn/v1"
FALLBACK_BASE_URL_SOURCE = "HANDOFF.md L17（D01 已实测环境记录，2026-12-03）"
FALLBACK_MODEL = "glm-5.3-flash"
FALLBACK_MODEL_SOURCE = (
    "docs/implementation/D01/upstream_smoke_log.json 字段 model（os.environ 实测）"
    "+ docs/implementation/D07/nl_intent_eval.json 字段 model_ref"
)

_SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"ragflow-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]{8,}", re.IGNORECASE),
    re.compile(r"Basic\s+[A-Za-z0-9+/=]{12,}", re.IGNORECASE),
    re.compile(r"(?i)cookie:\s*[^\r\n\"']{8,}"),
)

# 敏感键赋值形态（password=xxx 等）：保留键名、仅掩码值
_KEYVAL_PAT = re.compile(r"(?i)((?:password|passwd|pwd|secret|token|api[_-]?key|sessionid)\s*[=:]\s*)[^\"'\s,;}{]{8,}")

# 已知实际私密值内存注册表（主防线：精确值替换；前缀正则仅补防）
_REGISTERED_SECRETS: list[str] = []


def register_secret(value: str) -> bool:
    """注册实际私密值到内存（进程生命周期内）；返回是否注册。值不落盘不打印。"""
    if value and isinstance(value, str) and len(value) >= 6 and value not in _REGISTERED_SECRETS:
        _REGISTERED_SECRETS.append(value)
        return True
    return False


def registered_count() -> int:
    return len(_REGISTERED_SECRETS)


def load_private_secrets_from_env(path: Path, keys: list | None = None) -> dict:
    """从既有私有配置读 secret 值并注册到内存；返回 {类别(key名): 是否注册}（不含值）。
    keys=None 时只注册「秘密命名」键（PASSWORD/SECRET/TOKEN/API_KEY/CREDENTIAL/PRIVATE_KEY），
    HOST/PORT/USER/DATABASE/URL 等非秘密配置不入注册表（防误脱敏/误计数）。值不落盘不打印。"""
    loaded: dict = {}
    if not path.exists():
        return loaded
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if keys is not None:
                if k not in keys:
                    continue
            # 全部键记录注册布尔值（False=非凭据键被排除，便于审计/回归断言）；值不落盘不打印
            loaded[k] = register_secret(v) if is_secret_named_key(k) else False
    return loaded


SECRET_NAMED_KEY_RE = re.compile(r"(?i)(password|passwd|secret|token|api[_-]?key|credential|private[_-]?key)")

# 非凭据限定词：含 TOKEN 但实为配置模式量/限额的键不入注册表（NB-06）
NON_CREDENTIAL_KEY_RE = re.compile(r"(?i)(limit|mode|timeout|budget|count|max[_-]?tokens|interval)")


def is_secret_named_key(key: str) -> bool:
    """秘密命名键判定：凭据词位命中 且 无非凭据限定词。
    RERANK_TOKEN_LIMIT_MODE/MAX_TOKENS 类配置不注册；ACCESS_TOKEN/API_KEY/PASSWORD 等仍注册。"""
    return bool(SECRET_NAMED_KEY_RE.search(str(key))) and not bool(NON_CREDENTIAL_KEY_RE.search(str(key)))


def secret_variants(value: str) -> list[str]:
    """生成同一 secret 的合理出现形态（原始/JSON转义/URL编码/Base64/userinfo组合），全部只在内存。"""
    import base64
    import urllib.parse

    variants = [value]
    try:
        variants.append(json.dumps(value)[1:-1])  # JSON 转义形态
    except Exception:  # noqa: BLE001
        pass
    try:
        variants.append(urllib.parse.quote(value, safe=""))
    except Exception:  # noqa: BLE001
        pass
    try:
        variants.append(base64.b64encode(value.encode("utf-8")).decode("ascii"))
    except Exception:  # noqa: BLE001
        pass
    return [v for v in variants if v and len(v) >= 6]


def count_secret_occurrences(text: str, value: str) -> int:
    """只读计数：value 各形态在文本中的出现次数总和（不输出任何值）。"""
    if not value:
        return 0
    n = 0
    for form in secret_variants(value):
        n += text.count(form)
    return n


def parse_env_files(paths=ENV_FILES) -> dict:
    """逐字复刻 monthly_query.py run_nl_eval 的 env 文件解析（只返回键名给调用方打印）。"""
    cfg: dict[str, str] = {}
    for envf in paths:
        if envf.exists():
            for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    cfg.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return cfg


def mask_secrets(text: str, extra_values: list | None = None) -> str:
    """脱敏：已知实际私密值（内存注册）精确替换为主防线；prefix/Basic/Cookie/敏感键赋值形态为补防线。"""
    out = str(text)
    for v in list(_REGISTERED_SECRETS) + list(extra_values or []):
        if v:
            out = out.replace(v, "***MASKED***")
    for pat in _SECRET_PATTERNS:
        out = pat.sub("***MASKED***", out)
    out = _KEYVAL_PAT.sub(lambda m: m.group(1) + "***MASKED***", out)
    return out


SENSITIVE_KEY_RE = re.compile(
    r"(?i)(password|passwd|pwd|secret|token|api[_-]?key|authorization|cookie|credential"
    r"|user_key|private[_-]?key|access[_-]?key|session)"
)


def is_sensitive_key(key: str) -> bool:
    """已知 string 键上的敏感字段判定（用于公开 JSON 的键级删除）。"""
    return bool(SENSITIVE_KEY_RE.search(str(key)))


def auth_summary(api_key: str) -> dict:
    """Authorization 头白名单摘要：只暴露「存在性 + 长度 + 前缀类别」，绝不含值。"""
    if not api_key:
        return {"present": False}
    return {"present": True, "length": len(api_key), "scheme": "Bearer"}


def sanitize_error(exc: BaseException, host: str, path: str, secrets: list) -> dict:
    """第三方异常脱敏：保留类型/状态码/必要 host/path；消息经掩码并截断。"""
    status = getattr(getattr(exc, "response", None), "status_code", None)
    if status is None:
        code = getattr(exc, "code", None)
        status = code if isinstance(code, int) else None
    msg = mask_secrets(f"{type(exc).__name__}: {exc}", secrets)
    return {
        "error_type": type(exc).__name__,
        "http_status": status,
        "host": host,
        "path": path,
        "message_masked": msg[:300],
    }


def resolve_config() -> dict:
    """解析当前真实配置层次：env 文件 → 文档化回退（来源逐项记录）。"""
    cfg = parse_env_files()
    return {
        "env_files_parsed": [str(p) for p in ENV_FILES],
        "env_key_names_found": sorted(cfg.keys()),  # 只暴露键名
        "openai_api_key_present": bool(cfg.get("OPENAI_API_KEY")),
        "openai_base_url_in_env_files": cfg.get("OPENAI_BASE_URL"),
        "llm_model_in_env_files": cfg.get("LLM_QWEN_MAX"),
        "resolved_base_url": cfg.get("OPENAI_BASE_URL") or FALLBACK_BASE_URL,
        "resolved_base_url_source": (
            "env files OPENAI_BASE_URL" if cfg.get("OPENAI_BASE_URL") else FALLBACK_BASE_URL_SOURCE
        ),
        "resolved_model": cfg.get("LLM_QWEN_MAX") or FALLBACK_MODEL,
        "resolved_model_source": ("env files LLM_QWEN_MAX" if cfg.get("LLM_QWEN_MAX") else FALLBACK_MODEL_SOURCE),
    }


def reachability_probe(base_url: str, timeout_s: float = 15.0) -> dict:
    """传输层诊断：直连 TCP / urllib 默认代理路径 / urllib 强制直连，全部有界、无凭据。"""
    from urllib.parse import urlsplit

    parts = urlsplit(base_url)
    host, port = parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)
    out: dict[str, Any] = {"host": host, "port": port}

    # a1 直连 TCP
    t0 = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            out["tcp_direct"] = {"ok": True, "latency_ms": int((time.monotonic() - t0) * 1000)}
    except Exception as e:  # noqa: BLE001
        out["tcp_direct"] = {"ok": False, "error": mask_secrets(f"{type(e).__name__}: {e}")}

    # a2 urllib 默认路径（Windows 下读取注册表 WinINET 代理——D07 NL eval 同路径）
    probe_url = base_url.rstrip("/") + "/models"
    req = urllib.request.Request(probe_url, method="GET")  # 无凭据 GET
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            out["urllib_default_proxy_path"] = {
                "ok": True,
                "http_status": resp.status,
                "latency_ms": int((time.monotonic() - t0) * 1000),
            }
    except Exception as e:  # noqa: BLE001
        out["urllib_default_proxy_path"] = {
            "ok": False,
            "error": mask_secrets(f"{type(e).__name__}: {e}"),
            "url_path": "/models",
        }

    # a3 urllib 强制直连（绕过一切代理）
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req2 = urllib.request.Request(probe_url, method="GET")
    t0 = time.monotonic()
    try:
        with opener.open(req2, timeout=timeout_s) as resp:
            out["urllib_forced_direct"] = {
                "ok": True,
                "http_status": resp.status,
                "latency_ms": int((time.monotonic() - t0) * 1000),
            }
    except Exception as e:  # noqa: BLE001
        out["urllib_forced_direct"] = {
            "ok": False,
            "error": mask_secrets(f"{type(e).__name__}: {e}"),
            "url_path": "/models",
        }

    proxies = urllib.request.getproxies()
    out["urllib_getproxies"] = {k: mask_secrets(v) for k, v in proxies.items()}
    return out


def chat_completion(
    base_url: str,
    model: str,
    messages: list,
    api_key: str,
    *,
    timeout_s: float = 30.0,
    max_attempts: int = 2,
    temperature: float = 0.0,
    max_tokens: int = 200,
) -> dict:
    """OpenAI 兼容 chat/completions 真实请求（httpx 直连；有界重试；输出白名单摘要）。"""
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    record: dict[str, Any] = {
        "url_path": "/chat/completions",
        "host": urlsplit(url).hostname,
        "request_summary": {
            "model": model,
            "messages_count": len(messages),
            "messages_total_chars": sum(len(str(m.get("content") or "")) for m in messages),
            "headers_whitelist": {"Content-Type": "application/json", "Authorization": auth_summary(api_key)},
            "temperature": temperature,
            "max_tokens": max_tokens,
            "timeout_s": timeout_s,
            "transport": "httpx direct (trust_env=False)",
        },
        "attempts": [],
        "request_count": 0,
    }
    secrets = [api_key]
    with httpx.Client(trust_env=False, timeout=timeout_s) as client:
        for attempt in range(1, max_attempts + 1):
            record["request_count"] += 1
            t0 = time.monotonic()
            try:
                resp = client.post(url, json=payload, headers=headers)
                attempt_rec = {
                    "attempt": attempt,
                    "http_status": resp.status_code,
                    "latency_ms": int((time.monotonic() - t0) * 1000),
                }
                if resp.status_code == 200:
                    body = resp.json()
                    choice = (body.get("choices") or [{}])[0]
                    msg_obj = choice.get("message") or {}
                    record["ok"] = True
                    attempt_rec.update(
                        {
                            "content": msg_obj.get("content"),
                            "finish_reason": choice.get("finish_reason"),
                            "usage": body.get("usage"),
                            "model_returned": body.get("model"),
                            "response_id_present": bool(body.get("id")),
                        }
                    )
                    record["attempts"].append(attempt_rec)
                    record["content"] = msg_obj.get("content")
                    record["usage"] = body.get("usage")
                    record["model_returned"] = body.get("model")
                    return record
                # 非 200：脱敏记录（保留状态码；body 不入日志，仅掩码后的 message 字段）
                try:
                    err_body = resp.json()
                    msg_txt = str(err_body.get("error") or err_body.get("message") or "")
                except Exception:  # noqa: BLE001
                    msg_txt = "<non-json body; suppressed>"
                attempt_rec["error"] = mask_secrets(msg_txt, secrets)[:300]
                record["attempts"].append(attempt_rec)
            except Exception as e:  # noqa: BLE001
                record["attempts"].append(
                    {
                        "attempt": attempt,
                        "latency_ms": int((time.monotonic() - t0) * 1000),
                        "error": sanitize_error(e, record["host"], "/chat/completions", secrets),
                    }
                )
    record["ok"] = False
    return record


def extract_json_object(text: str) -> dict | None:
    """从模型回复中提取首个 JSON 对象（与 D07 NL eval 的 {…} 截取同思路）。"""
    if not text:
        return None
    m, j = text.find("{"), text.rfind("}")
    if m < 0 or j <= m:
        return None
    try:
        return json.loads(text[m : j + 1])
    except ValueError:
        return None
