# -*- coding: utf-8 -*-
"""KB514G-review-1 helper: inspect SDK Chunk attrs and print candidate entry bodies (local read only) for probe design."""
import json, pathlib, inspect
from ragflow_sdk import RAGFlow
from ragflow_sdk.modules.chunk import Chunk
print("Chunk attrs:", [a for a in dir(Chunk) if not a.startswith('_')][:30])
src = inspect.getsource(RAGFlow.retrieve); print(src[1400:2200])
B = pathlib.Path(r"E:\python\code\MultiAgent\knowledge\generated\commerce_kb_514\bundles\commerce-kb-514-v1")
E = {e["entry_id"]: e for e in json.loads((B / "entries.json").read_text(encoding="utf-8"))}
def show(eid, n=3):
    e = E[eid]; lines = e["body"].split("\n"); print(f"--- {eid} ({len(lines)} lines) sha={e['content_sha256'][:12]}"); print("\n".join(l[:230] for l in lines[:n]))
for k in ["schema:dwd514:dim_date", "schema:dwd514:dim_product", "schema:dwd514:ods_category_translation", "schema:dwd514:dim_category", "schema:dwd514:dim_geo_zip_state", "schema:dwd514:bridge_order_category", "schema:dwd514:ods_geolocation"]: show(k, 4)
for k in ["metric:expansion:m12_avg_delivery_duration", "metric:expansion:m13_delivery_late_rate_naturaldays", "metric:expansion:m09_observed_repeat_purchase_rate", "metric:expansion:m18_payment_type_value_share"]: show(k, 6)
for k in ["method:kb514:m16_cohort_caliber", "method:kb514:candidate_indexed_scope"]: show(k, 6)
