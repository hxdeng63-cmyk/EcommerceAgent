# -*- coding: utf-8 -*-
"""M4-04 caller 级未知变更结局测试（真实 _build_chunks 源码；隔离 stub；零服务/凭据/业务数据）。

场景（root ROOT-M4-04-POST-UNKNOWN + 辅助补丁语义）：
  normal                    正常成功（1 POST，1 chunk，returned id 采纳）
  commit_then_response_loss 服务端已提交但响应丢失 → 有界回读恰 1 good → 采纳真实 ID，不再 POST
  unknown_without_commit    未知且未提交 → 回读 0 good → fail-closed（CHUNK_ADD_UNKNOWN_OUTCOME），不补发
  readback_multiple         回读时并发出现多条 good → fail-closed（不在未知态内删除/补发）
  content_drift_unknown     未知 + 已提交内容漂移 → 回读 good=0 → CHUNK_ADD_UNKNOWN_OUTCOME
  drift_clean_commit        漂移被正常提交（无未知）→ 终态 sha 核验拒（CHUNK_RECONCILE_FAILED）
  definitive_failure        确定失败（服务端持续明确拒绝）→ 准确分类有界重试 3 次后 CHUNK_ADD_FAILED
边界：回读有界（未知路径恰 1 次额外 list_chunks，无重试循环）。
"""
from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/indexing"))
sys.path.insert(0, str(REPO / "services"))

import m4_build_index as builder  # noqa: E402
from m4_ragflow_transport import TransportUnknownOutcome  # noqa: E402

KEY = "rk_012b61c7593e34f5_000000"
TEXT = "Synthetic state-machine fixture; never uploaded."
ORDER = "a" * 32


def _content(*, text: str = TEXT, key: str = KEY) -> str:
    return f"review_key: {key} | order_id: {ORDER} | score: 1\n{text}"


class _Doc:
    """行为化 stub：mode 驱动 add_chunk/list_chunks 的提交/异常/回读语义。"""

    def __init__(self, mode: str):
        self.name = builder._doc_name(KEY)
        self.id = "synthetic-doc"
        self.run, self.progress = "DONE", 1.0
        self.chunks: list = []
        self.events: list[str] = []
        self.adds = 0
        self.mode = mode
        self._readback_injected = False

    def list_chunks(self, **kwargs):
        self.events.append("list_chunks")
        # 回读期并发注入：未知后首次 list_chunks 时出现 2 条额外 good
        if (self.mode == "readback_multiple" and self.adds >= 1
                and len(self.chunks) == 1 and not self._readback_injected):
            self._readback_injected = True
            self.chunks.append(types.SimpleNamespace(id="concurrent-1", content=_content()))
            self.chunks.append(types.SimpleNamespace(id="concurrent-2", content=_content()))
        return list(self.chunks)

    def add_chunk(self, content, important_keywords):
        self.adds += 1
        self.events.append(f"add_chunk_{self.adds}")
        body = content
        if self.mode in ("content_drift_unknown", "drift_clean_commit"):
            body = _content(text="drifted body")
        chunk = types.SimpleNamespace(id=f"synthetic-chunk-{self.adds}", content=body)
        committed = self.mode != "unknown_without_commit"
        if committed:
            self.chunks.append(chunk)
        if self.adds == 1 and self.mode in ("commit_then_response_loss", "unknown_without_commit",
                                             "readback_multiple", "content_drift_unknown"):
            raise TransportUnknownOutcome("POST_UNKNOWN", "synthetic lost response")
        if self.mode == "definitive_failure":
            raise RuntimeError("server 500 definitive rejection")
        return chunk

    def delete_chunks(self, ids):
        self.events.append("delete_chunks")
        self.chunks = [c for c in self.chunks if c.id not in ids]


def _run(mode: str):
    doc = _Doc(mode)

    class Dataset:
        def list_documents(self, **kwargs):
            return [doc]

    class Ragflow:
        def list_datasets(self, **kwargs):
            return [Dataset()]

    corpus = {"records": {KEY: {"order_id": ORDER, "review_score": 1}},
              "rows": {KEY: {"sanitized_text": TEXT}}}
    error = None
    mapping = None
    try:
        mapping = builder._build_chunks(corpus, Ragflow(), Dataset(), "synthetic-dataset", [])
    except Exception as exc:  # noqa: BLE001
        error = {"type": type(exc).__name__, "code": getattr(exc, "code", None)}
    return doc, mapping, error


class TestUnknownOutcome(unittest.TestCase):
    def test_normal_success(self):
        doc, mapping, err = _run("normal")
        self.assertIsNone(err)
        self.assertEqual(doc.adds, 1)
        self.assertEqual(len(doc.chunks), 1)
        self.assertEqual(mapping[KEY]["chunk_id"], "synthetic-chunk-1")

    def test_commit_then_response_loss_adopts_readback_no_second_post(self):
        doc, mapping, err = _run("commit_then_response_loss")
        self.assertIsNone(err)
        self.assertEqual(doc.adds, 1)                      # 无第二 POST
        self.assertEqual(len(doc.chunks), 1)               # 恰 1 chunk（无重复 mutation）
        self.assertEqual(mapping[KEY]["chunk_id"], "synthetic-chunk-1")  # 采纳真实提交 ID
        self.assertNotIn("add_chunk_2", doc.events)
        readbacks = [i for i, e in enumerate(doc.events)
                     if e == "list_chunks" and i > doc.events.index("add_chunk_1")]
        self.assertEqual(len(readbacks), 2)                # 回读 1 次 + 终态核验 1 次（有界）

    def test_unknown_without_commit_failclosed_no_resend(self):
        doc, mapping, err = _run("unknown_without_commit")
        self.assertIsNotNone(err)
        self.assertEqual(err["code"], "CHUNK_ADD_UNKNOWN_OUTCOME")
        self.assertEqual(doc.adds, 1)                      # 不盲目补发（语义不确定不假定未提交）
        self.assertEqual(len(doc.chunks), 0)

    def test_readback_multiple_good_failclosed(self):
        doc, mapping, err = _run("readback_multiple")
        self.assertIsNotNone(err)
        self.assertEqual(err["code"], "CHUNK_ADD_UNKNOWN_OUTCOME")
        self.assertEqual(doc.adds, 1)
        self.assertEqual(len(doc.chunks), 3)               # 未知态内不删除、不补发

    def test_content_drift_unknown_failclosed(self):
        doc, mapping, err = _run("content_drift_unknown")
        self.assertIsNotNone(err)
        self.assertEqual(err["code"], "CHUNK_ADD_UNKNOWN_OUTCOME")
        self.assertEqual(doc.adds, 1)

    def test_drift_clean_commit_caught_by_final_check(self):
        doc, mapping, err = _run("drift_clean_commit")
        self.assertIsNotNone(err)
        self.assertEqual(err["code"], "CHUNK_RECONCILE_FAILED")  # 终态 sha 核验拒（干净提交的漂移）
        self.assertEqual(doc.adds, 1)

    def test_definitive_failure_bounded_retry_classified(self):
        doc, mapping, err = _run("definitive_failure")
        self.assertIsNotNone(err)
        self.assertEqual(err["code"], "CHUNK_ADD_FAILED")   # 准确分类：确定失败
        self.assertEqual(doc.adds, 3)                        # 有界重试 3 次（0/2/5s）


if __name__ == "__main__":
    unittest.main()
