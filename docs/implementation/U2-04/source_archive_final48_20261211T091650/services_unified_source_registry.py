# -*- coding: utf-8 -*-
"""U2-03 只读来源 registry helper（新文件；白名单 doc_id 面）。

仅服务于研究能力的已核原件事实读取：
- registry=docs/implementation/U2-03/source_registry.json（逐字段自原件核验）；
- lookup(doc_id) 白名单精确匹配；未知/缺参→None（诚实拒绝，不开放任意文件）；
- 事实摘要与指标为自写（短引文纪律）；含 content_sha256/发布/更新/事件期/原URL/
  存档URL/采集时刻；不读 evaluation/oracles；不开放目录遍历。
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

_REGISTRY_PATH = Path(__file__).resolve().parents[1] / "docs/implementation/U2-03/source_registry.json"
_lock = threading.Lock()
_cache: dict | None = None


def _load() -> dict:
    global _cache
    with _lock:
        if _cache is None:
            _cache = json.loads(_REGISTRY_PATH.read_text(encoding="utf-8"))
        return _cache


def known_doc_ids() -> list[str]:
    return sorted((_load().get("docs") or {}).keys())


def lookup(doc_id: str) -> dict | None:
    """白名单精确读取（doc_id 必须精确匹配 registry 键）。"""
    if not isinstance(doc_id, str) or "/" in doc_id or "\\" in doc_id or ".." in doc_id:
        return None
    docs = _load().get("docs") or {}
    entry = docs.get(doc_id)
    if not isinstance(entry, dict):
        return None
    out = json.loads(json.dumps(entry, ensure_ascii=False))  # 深拷贝防改
    out["doc_id"] = doc_id
    return out


def citation_view(doc_id: str) -> dict | None:
    """HTTP/模型面的紧凑引用视图（值/单位/期/定位/SHA/URL/发布/事件期/采集时刻）。"""
    e = lookup(doc_id)
    if e is None:
        return None
    return {
        "doc_id": doc_id,
        "publisher": e.get("publisher"),
        "content_sha256": e.get("content_sha256"),
        "original_url": e.get("original_url"),
        "archive_url": e.get("archive_url"),
        "published_at": e.get("published_at"),
        "updated_at": e.get("updated_at"),
        "event_period": e.get("event_period"),
        "retrieved_at": e.get("retrieved_at"),
        "facts": e.get("facts") or [],
        "limitations": e.get("limitations"),
    }
