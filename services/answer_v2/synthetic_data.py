"""Offline synthetic warehouse, e-commerce knowledge base, and local public corpus.

STRICTLY FOR OFFLINE SYNTHETIC REGRESSION TESTS ONLY.
In `runtime_mode == "real"`, AnswerV2Engine HARD-REJECTS SyntheticPublicCorpus
(Decision D4a) and uses RealDorisWarehouseAdapter + RealRagflowKnowledgeAdapter.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from services.answer_v2.models import EvidenceItem

CATEGORY_NAMES: dict[str, str] = {
    "H": "家居",
    "D": "数码",
    "TOTAL": "全品类汇总",
}


@dataclass(frozen=True)
class WarehouseRecord:
    source_id: str
    category: str
    category_name: str
    month: str
    qty: int | None
    unit_price: int | float | None

    @property
    def sales(self) -> int | float | None:
        if self.qty is None or self.unit_price is None:
            return None
        return self.qty * self.unit_price


@dataclass(frozen=True)
class CategoryCalc:
    category: str
    category_name: str
    before_qty: int | None
    before_price: int | float | None
    after_qty: int | None
    after_price: int | float | None
    before: int | float | None
    after: int | float | None
    delta: int | float | None
    delta_pct: float | None
    volume: int | float | None
    price: int | float | None
    missing_reasons: tuple[str, ...]
    evidence_ids: tuple[str, ...]


def _fmt_signed_num(val: int | float) -> str:
    if isinstance(val, int) or (isinstance(val, float) and val.is_integer()):
        iv = int(val)
        return f"+{iv}" if iv > 0 else str(iv)
    return f"+{val:.2f}" if val > 0 else f"{val:.2f}"


class SyntheticWarehouse:
    """In-memory deterministic synthetic warehouse for complete & missing scenarios."""

    def __init__(
        self,
        records_provider: Callable[[str], dict[tuple[str, str], WarehouseRecord]] | None = None,
    ) -> None:
        self._records_provider = records_provider

    def get_records(self, scenario: str) -> dict[tuple[str, str], WarehouseRecord]:
        if scenario not in ("complete", "missing"):
            raise ValueError(f"Unsupported scenario: {scenario!r}")
        if self._records_provider is not None:
            return self._records_provider(scenario)
        d06_price = 180 if scenario == "complete" else None
        rows = [
            WarehouseRecord("H-05", "H", "家居", "2026-05", 100, 100),
            WarehouseRecord("H-06", "H", "家居", "2026-06", 80, 110),
            WarehouseRecord("D-05", "D", "数码", "2026-05", 50, 200),
            WarehouseRecord("D-06", "D", "数码", "2026-06", 60, d06_price),
        ]
        return {(r.category, r.month): r for r in rows}

    def calc_category(self, category: str, scenario: str) -> CategoryCalc:
        if category not in ("H", "D"):
            raise ValueError(f"Invalid leaf category: {category!r}")
        recs = self.get_records(scenario)
        r_before = recs[(category, "2026-05")]
        r_after = recs[(category, "2026-06")]

        before = r_before.sales
        after = r_after.sales
        delta = (after - before) if (before is not None and after is not None) else None
        delta_pct = round((delta / before) * 100.0, 2) if (delta is not None and before) else None

        volume = (
            (r_after.qty - r_before.qty) * r_before.unit_price
            if (r_after.qty is not None and r_before.qty is not None and r_before.unit_price is not None)
            else None
        )
        price = (
            r_after.qty * (r_after.unit_price - r_before.unit_price)
            if (r_after.qty is not None and r_after.unit_price is not None and r_before.unit_price is not None)
            else None
        )

        missing: list[str] = []
        if r_before.unit_price is None:
            missing.append(f"{r_before.source_id}（{r_before.category_name} {r_before.month}）单价未知")
        if r_after.unit_price is None:
            missing.append(
                f"{r_after.source_id}（{r_after.category_name} {r_after.month}）单价未知（已知销量 {r_after.qty} 件，按口径不补零、不沿用上月单价）"
            )

        return CategoryCalc(
            category=category,
            category_name=r_before.category_name,
            before_qty=r_before.qty,
            before_price=r_before.unit_price,
            after_qty=r_after.qty,
            after_price=r_after.unit_price,
            before=before,
            after=after,
            delta=delta,
            delta_pct=delta_pct,
            volume=volume,
            price=price,
            missing_reasons=tuple(missing),
            evidence_ids=(r_before.source_id, r_after.source_id),
        )

    def calc_total(self, scenario: str) -> tuple[CategoryCalc, CategoryCalc, CategoryCalc]:
        h = self.calc_category("H", scenario)
        d = self.calc_category("D", scenario)

        before = (h.before + d.before) if (h.before is not None and d.before is not None) else None
        after = (h.after + d.after) if (h.after is not None and d.after is not None) else None
        delta = (after - before) if (before is not None and after is not None) else None
        delta_pct = round((delta / before) * 100.0, 2) if (delta is not None and before) else None
        volume = (h.volume + d.volume) if (h.volume is not None and d.volume is not None) else None
        price = (h.price + d.price) if (h.price is not None and d.price is not None) else None

        missing = list(h.missing_reasons) + list(d.missing_reasons)
        total = CategoryCalc(
            category="TOTAL",
            category_name="全品类汇总",
            before_qty=(h.before_qty + d.before_qty)
            if (h.before_qty is not None and d.before_qty is not None)
            else None,
            before_price=None,
            after_qty=(h.after_qty + d.after_qty) if (h.after_qty is not None and d.after_qty is not None) else None,
            after_price=None,
            before=before,
            after=after,
            delta=delta,
            delta_pct=delta_pct,
            volume=volume,
            price=price,
            missing_reasons=tuple(missing),
            evidence_ids=h.evidence_ids + d.evidence_ids,
        )
        return h, d, total

    def evidence_for_category(self, category: str, scenario: str, months: tuple[str, ...]) -> list[EvidenceItem]:
        recs = self.get_records(scenario)
        items: list[EvidenceItem] = []
        for m in months:
            r = recs[(category, m)]
            if r.unit_price is None:
                detail = (
                    f"{r.category_name}({r.category}) {r.month}：销量 {r.qty} 件，单价未知（缺失），"
                    "销售额无法计算（不补零、不沿用上月单价）"
                )
            else:
                detail = (
                    f"{r.category_name}({r.category}) {r.month}：销量 {r.qty} 件 × 单价 {r.unit_price} 元 = "
                    f"销售额 {r.sales} 元（人民币）"
                )
            items.append(
                EvidenceItem(
                    id=r.source_id,
                    source=f"synthetic_warehouse:{r.source_id}",
                    detail=detail,
                )
            )
        return items

    def evidence_for_manager_summary(self, scenario: str, months: tuple[str, ...]) -> list[EvidenceItem]:
        _h, _d, total = self.calc_total(scenario)
        items: list[EvidenceItem] = []
        if "2026-05" in months:
            items.append(
                EvidenceItem(
                    id="SUM-2026-05",
                    source="synthetic_warehouse:summary",
                    detail=f"2026-05 全品类汇总销售额 {total.before} 元（人民币；仅汇总视图，按权限隐藏品类明细）",
                )
            )
        if "2026-06" in months:
            if total.after is None:
                detail = (
                    "2026-06 全品类汇总：存在部分品类单价缺失，6月完整汇总销售额与价格贡献不可计算"
                    "（按口径不补零、不沿用旧价；按权限隐藏品类明细）"
                )
            else:
                pct_str = f"{total.delta_pct:+.2f}%" if total.delta_pct is not None else "N/A"
                delta_str = _fmt_signed_num(total.delta) if total.delta is not None else "N/A"
                vol_str = _fmt_signed_num(total.volume) if total.volume is not None else "N/A"
                price_str = _fmt_signed_num(total.price) if total.price is not None else "N/A"
                detail = (
                    f"2026-06 全品类汇总销售额 {total.after} 元（人民币；较5月 {delta_str} 元 / {pct_str}；"
                    f"按品类先量后价汇总：量贡献 {vol_str} 元、价贡献 {price_str} 元；"
                    "仅汇总视图，按权限隐藏品类明细）"
                )
            items.append(
                EvidenceItem(
                    id="SUM-2026-06",
                    source="synthetic_warehouse:summary",
                    detail=detail,
                )
            )
        return items


@dataclass(frozen=True)
class KnowledgeEntry:
    id: str
    title: str
    source: str
    keywords: tuple[str, ...]
    detail: str
    published_at: str
    retrieved_at: str


class SyntheticKnowledgeBase:
    """Offline general e-commerce knowledge base (deterministic retrieval)."""

    ENTRIES: tuple[KnowledgeEntry, ...] = (
        KnowledgeEntry(
            id="KB-PV-01",
            title="销售额价量拆解口径与归因边界",
            source="local_synthetic_kb:ecommerce_analytics_handbook",
            keywords=("价量", "量价", "拆解", "价格贡献", "销量贡献", "先量后价", "公式", "为什么下降", "归因", "算术"),
            detail=(
                "按品类先量后价固定基期拆解：量贡献=(新量-旧量)×旧价，价贡献=新量×(新价-旧价)，"
                "两者之和严格等于销售额变动。注意：价量拆解只是会计恒等式，只能描述金额变动结构，不能直接等同于业务因果原因；"
                "需结合流量、转化、折扣、SKU结构与库存等证据验证假设。"
            ),
            published_at="2026-03-15",
            retrieved_at="2026-12-26",
        ),
        KnowledgeEntry(
            id="KB-GMV-02",
            title="电商销售额与GMV常见口径",
            source="local_synthetic_kb:ecommerce_metric_definitions",
            keywords=(
                "gmv",
                "销售额",
                "成交额",
                "口径",
                "怎么算",
                "定义",
                "收入",
                "净销售额",
                "退货",
                "取消单",
                "统计口径",
                "白皮书",
            ),
            detail=(
                "电商销售额（商品成交额）基础计算为销量×成交单价；实际分析需明确统计口径（下单GMV、支付GMV或已交付净销售额）、"
                "是否含运费/优惠券以及币种与时间基准。单月数据存在缺失字段时，不得补零或沿用上期价格冒充完整汇总。"
            ),
            published_at="2026-04-01",
            retrieved_at="2026-12-26",
        ),
        KnowledgeEntry(
            id="KB-AOV-03",
            title="客单价（AOV）与件单价/连带率关系",
            source="local_synthetic_kb:ecommerce_metric_definitions",
            keywords=("客单价", "aov", "件单价", "连带率", "单价", "均价", "结构变化", "商品结构"),
            detail=(
                "客单价(AOV)=成交总额/有效订单数=件单价×件单量(连带率)。均价下降可能源于主动促销降价，也可能源于低价SKU占比提升"
                "（结构效应），二者对毛利影响截然不同，需下钻SKU价格带与折扣率区分。"
            ),
            published_at="2026-04-10",
            retrieved_at="2026-12-26",
        ),
        KnowledgeEntry(
            id="KB-FUNNEL-04",
            title="电商转化漏斗与复购率基础框架",
            source="local_synthetic_kb:ecommerce_growth_playbook",
            keywords=("转化率", "漏斗", "流量", "曝光", "点击", "加购", "复购率", "留存", "下单转化", "获客"),
            detail=(
                "电商增长漏斗遵循 销售额=流量(UV)×转化率(CVR)×客单价(AOV)。"
                "复购率指统计周期内重复购买（二次及以上有效下单）的客户数占全部有效下单客户数的比例（复购客户数/总下单客户数），"
                "用于衡量老客留存与粘性；销量下滑排查应同时拆解曝光→点击→加购→支付各环节转化损耗，并区分新客获客波动与老客复购率变化。"
            ),
            published_at="2026-05-02",
            retrieved_at="2026-12-26",
        ),
        KnowledgeEntry(
            id="KB-PROMO-05",
            title="大促以价换量与提价弹性权衡",
            source="local_synthetic_kb:ecommerce_pricing_guide",
            keywords=("促销", "折扣", "以价换量", "提价", "价格弹性", "毛利", "618", "大促", "满减", "降价"),
            detail=(
                "高价格弹性商品降价常带来销量提升但可能因单价降幅过大拖累销售额或毛利；"
                "提价策略若超出消费者心理阈值则易出现量缩价升。评估效果须同步监控毛利率、补贴成本与活动后回落。"
            ),
            published_at="2026-05-20",
            retrieved_at="2026-12-26",
        ),
        KnowledgeEntry(
            id="KB-MIX-06",
            title="品类结构效应与辛普森悖论",
            source="local_synthetic_kb:ecommerce_analytics_handbook",
            keywords=("品类结构", "结构效应", "辛普森", "汇总", "权重", "品类", "下钻", "抵消"),
            detail=(
                "不同品类单价量级差异较大时，不能直接用全站总销量与全站平均单价做整体价量拆解，否则会混入品类结构效应；"
                "正确做法是按品类先分别拆解量价，再汇总各品类的量贡献与价贡献。"
            ),
            published_at="2026-05-28",
            retrieved_at="2026-12-26",
        ),
    )

    def search(self, query: str, *, top_k: int = 2) -> list[KnowledgeEntry]:
        q_lower = str(query or "").lower()
        scored: list[tuple[int, KnowledgeEntry]] = []
        for entry in self.ENTRIES:
            score = 0
            for kw in entry.keywords:
                if kw.lower() in q_lower:
                    score += 3 if len(kw) >= 3 else 2
            title_hits = sum(1 for ch in set(re.findall(r"[\u4e00-\u9fff]", entry.title)) if ch in q_lower)
            score += title_hits
            if score > 0:
                scored.append((score, entry))
        scored.sort(key=lambda x: (-x[0], x[1].id))
        if not scored:
            return [self.ENTRIES[0], self.ENTRIES[1]][:top_k]
        return [item for _, item in scored[:top_k]]


@dataclass(frozen=True)
class PublicDoc:
    id: str
    topic: str
    source: str
    published_at: str
    retrieved_at: str
    stance: str
    detail: str


class SyntheticPublicCorpus:
    """Offline local synthetic public materials (STRICTLY FOR OFFLINE UNIT TESTS ONLY)."""

    DOCS: tuple[PublicDoc, ...] = (
        PublicDoc(
            id="PUB-D1",
            topic="digital",
            source="星河电商研究院《2026年Q2线上消费电子快报》（本地合成公开样本）",
            published_at="2026-07-05",
            retrieved_at="2026-12-26",
            stance="认为2026年6月线上数码均价明显下调、以价换量特征突出",
            detail="样本测算2026年6月大促期间线上数码品类均价环比回落约 6%–10%，订单量上升但客单承压。",
        ),
        PublicDoc(
            id="PUB-D2",
            topic="digital",
            source="蓝鲸零售观察《2026年中家电数码价格监测》（本地合成公开样本）",
            published_at="2026-07-12",
            retrieved_at="2026-12-26",
            stance="认为头部品牌数码成交均价基本持平、降价集中在中小品牌清库",
            detail="平台抽样显示2026年6月头部品牌数码均价波动在 ±1% 以内，明显降价仅见于中小品牌清库存与渠道补贴款。",
        ),
        PublicDoc(
            id="PUB-H1",
            topic="home",
            source="云帆家居产业周刊《2026年6月线上家居景气度》（本地合成公开样本）",
            published_at="2026-07-03",
            retrieved_at="2026-12-26",
            stance="认为2026年6月线上家居单量环比走弱、客单价结构上移",
            detail="调研显示受消费前置与淡季切换影响，2026年6月线上家居单量环比回落约 10%–18%，但中高端件占比抬升拉高均价。",
        ),
        PublicDoc(
            id="PUB-H2",
            topic="home",
            source="澄明消费指数《2026夏季家居渠道追踪》（本地合成公开样本）",
            published_at="2026-07-15",
            retrieved_at="2026-12-26",
            stance="认为整体线上家居销量基本平稳、波动主要源于渠道迁移",
            detail="追踪样本指出2026年6月全网家居销量环比变动在 ±3% 内，头部货架波动主要来自直播渠道分流而非整体需求萎缩。",
        ),
        PublicDoc(
            id="PUB-M1",
            topic="macro",
            source="青藤零售数据中心《2026年6月电商大盘月报》（本地合成公开样本）",
            published_at="2026-07-08",
            retrieved_at="2026-12-26",
            stance="认为2026年6月电商大盘GMV环比微降 1%–3%",
            detail="按支付口径统计，2026年6月综合电商大盘成交额环比下降 1%–3%，促销补贴压低平均成交价。",
        ),
        PublicDoc(
            id="PUB-M2",
            topic="macro",
            source="拓维度电商观察《2026年6月大促复盘简报》（本地合成公开样本）",
            published_at="2026-07-18",
            retrieved_at="2026-12-26",
            stance="认为2026年6月电商大盘发货口径环比增长 2%–4%",
            detail="按发货口径测算，2026年6月综合电商成交额环比小幅增长 2%–4%，与支付口径分歧主要源于预售确收时点与退货扣除方式不同。",
        ),
    )

    def search(self, query: str, *, allowed_topics: tuple[str, ...] = ("macro", "home", "digital")) -> list[PublicDoc]:
        q_lower = str(query or "").lower()
        selected_topics: list[str] = []
        if ("家居" in q_lower or re.search(r"(?<![a-z0-9_-])h(?![a-z0-9_-])", q_lower)) and "home" in allowed_topics:
            selected_topics.append("home")
        if (
            "数码" in q_lower or "电子" in q_lower or re.search(r"(?<![a-z0-9_-])d(?![a-z0-9_-])", q_lower)
        ) and "digital" in allowed_topics:
            selected_topics.append("digital")
        if not selected_topics:
            if "macro" in allowed_topics:
                selected_topics.append("macro")
            elif allowed_topics:
                selected_topics.append(allowed_topics[0])
        out: list[PublicDoc] = []
        for topic in selected_topics:
            out.extend([d for d in self.DOCS if d.topic == topic])
        return out
