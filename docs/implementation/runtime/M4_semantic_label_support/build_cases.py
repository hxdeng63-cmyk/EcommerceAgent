# -*- coding: utf-8 -*-
"""cases.json 构建器（silver 标签草案）。判定由本辅助会话基于源脱敏文本逐条给出；
evidence 仅摘录 sanitized_text 原文片段（真实逐字）。不 import 被测检索/分析模板。"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import gen_candidates as gc  # 同目录纯源生成器（自带 filter 定义与确定性排序）

REPO = Path(r"E:\python\code\MultiAgent")
MANIFEST = REPO / "data/processed/m4_reviews/corpus_manifest.json"
MAP = REPO / "data/processed/m4_reviews/review_key_map.jsonl"

K = "rk_012b61c7593e34f5_"

QUERIES = {
    "P1": {
        "theme": "超期未送达且商家不解释/不回应",
        "zh": "包裹早就超过承诺送达日期还没送到，而且商家不给任何解释、联系也不回复",
        "pt": "O prazo de entrega já passou há tempo, a encomenda não chegou e a loja não dá satisfação nem responde o contato",
    },
    "P2": {
        "theme": "发错货/收到的商品与订单不符",
        "zh": "收到的东西和我下单买的不一样，商家发错货了",
        "pt": "O que recebi não é o produto que eu comprei no pedido, a loja mandou outro errado",
    },
    "P3": {
        "theme": "到货即破损/缺陷，无法正常使用",
        "zh": "包裹到手时商品就已经有破损或缺陷，没法正常使用",
        "pt": "O produto chegou com defeito ou danificado, não funciona direito",
    },
    "P4": {
        "theme": "多件订单只送达一部分（数量缺失）",
        "zh": "一单买了好几件东西，结果只送到了其中一部分，其余的没到",
        "pt": "Comprei vários itens no mesmo pedido e chegou apenas uma parte, o resto não veio",
    },
    "P5": {
        "theme": "取消订单/退款没有下文或被单方取消",
        "zh": "申请取消订单或要求退款，一直没有下文，或者被平台单方取消却不见退款",
        "pt": "Pedi o cancelamento do pedido ou o reembolso e nunca tive retorno, ou cancelaram por conta deles e o dinheiro não voltou",
    },
    "P6": {
        "theme": "包裹卡在邮局需自取/未投递到家",
        "zh": "包裹卡在邮局一直没送到家，得自己去取，或者根本不知道去哪取",
        "pt": "A encomenda parou nos correios e não chegou em casa, precisei ir buscar e não sabia onde retirar",
    },
    "P7": {
        "theme": "提前/很快送达（正面物流）",
        "zh": "商品比预计送达时间提前就送到了，物流非常快",
        "pt": "A entrega chegou bem antes do prazo previsto, foi muito rápida",
    },
    "P8": {
        "theme": "难例：配送出问题但买家整体满意",
        "zh": "配送出了岔子，比如延迟或者一直没送到，但买家整体评价仍然是满意的",
        "pt": "Teve um problema na entrega, como atraso ou produto não recebido, mas no geral o cliente ficou satisfeito",
    },
    "P9": {
        "theme": "与描述/宣传不符（成色/规格/尺寸/包装）",
        "zh": "收到的东西和页面描述或宣传对不上，比如成色、规格、尺寸或包装与宣传不一致",
        "pt": "O produto recebido não corresponde ao anunciado, como estado, tamanho ou embalagem diferentes da descrição",
    },
    "P10": {
        "theme": "难例（否定）：仅外包装受损而商品完好",
        "zh": "商品本身完好无损，只是外包装有点压痕或破损",
        "pt": "O produto está intacto, apenas a embalagem externa veio um pouco amassada ou danificada",
    },
}

# 每候选 (key_tail, relevant 0/1, 判词, evidence=仅 relevant 提供逐字片段)
J = {
    "P1": [
        ("038737", 0, "仅说还没收到，未涉及商家不作解释/不回应", None),
        ("091341", 0, "追问何时到货，无不回应语义", None),
        ("027100", 0, "只抱怨送货极慢，无商家不解释要素", None),
        ("028098", 0, "仅'未收到'两字", None),
        ("068007", 1, "未送达且联系后商家不给任何说法", "Produto não entregue e loja não deu satisfação após contato."),
        ("088291", 0, "超期未收（生日已过），但未提商家不回应", None),
        ("051719", 0, "未收到，无不回应要素", None),
        ("073770", 0, "未收到+恼火，但未说商家不回应", None),
        ("045540", 0, "只骂邮局且认为卖家无责（边界案，保守判0）", None),
        ("076518", 1, "超期一周且发消息商家无回应", "enviei mensagem à empresa e não tive resposta"),
        ("072258", 0, "只说最近配送常延迟", None),
        ("048807", 0, "归因邮局罢工，无商家不回应", None),
        ("023231", 0, "泛指公司没信誉，无配送/回应语义", None),
        ("065163", 0, "仅等待收货", None),
        ("053975", 0, "仅'配送延迟'", None),
        ("055407", 0, "已付款未收到，无不回应要素", None),
    ],
    "P2": [
        ("049581", 0, "正文为好评（评分与文本矛盾样例）", None),
        ("046832", 0, "好评", None),
        ("008788", 0, "未送达，非发错货", None),
        ("009245", 0, "中性好评", None),
        ("096535", 0, "缺一件（数量缺失），非发错", None),
        ("063632", 1, "收到错误商品", "Não recebi o produto que eu comprei"),
        ("087123", 0, "到货破损", None),
        ("017485", 0, "买二到一（数量）", None),
        ("012231", 0, "只到一半（数量）", None),
        ("009970", 0, "质量差", None),
        ("063407", 0, "沟通渠道问题", None),
        ("044260", 1, "买的车用脚垫发成 CrossFox 轮胎罩", "comprei tapetes para meu carro e chegou uma capa para pneu do CrossFox"),
        ("013759", 1, "收到的商品颜色发错", "recibi meu produto com à cor errada"),
    ],
    "P3": [
        ("022207", 1, "到货即有缺陷", "O produto foi entregue com defeito"),
        ("003402", 0, "缺件", None),
        ("046045", 0, "未收到", None),
        ("034504", 1, "到手即缺陷：新贴膜无法贴合使用", "Película nova já não aderiu por completo"),
        ("094063", 0, "尺寸发错（非破损/缺陷）", None),
        ("088023", 0, "嫌配送慢", None),
        ("027143", 0, "外包装被拆封+短线缺失，商品本身损坏未述（边界案记入 uncertain）", None),
    ],
    "P4": [
        ("043249", 0, "包装压痕/包材差", None),
        ("064996", 1, "买二洗发水只到一", "comprei dois shampoos e só recebi um"),
        ("069262", 1, "整套灯具缺一件", "FALTANDO UMA LUMINÁRIA PENDENTE DE COR BRANCA"),
        ("086967", 0, "两个墨盒故障", None),
        ("070325", 0, "规格不符+退货难", None),
        ("055702", 1, "毛巾只到一套", "Veio só um conjunto das toalhas, o resto não veio"),
        ("025654", 1, "买二只到便宜的一件", "recebi 1 caixa com a nota fiscal dos 2 produtos, porém com apenas 1 produto"),
        ("070964", 0, "发错货", None),
        ("087894", 0, "尺寸与网站不符", None),
        ("072039", 1, "买二只到一", "comprei dois produtos mais recebi apenas um"),
    ],
    "P5": [
        ("093929", 1, "因无货申请取消订单", "pedi o cancelamento da compra,após informada que não havia deste produto no estoque."),
        ("025445", 0, "下单后缺货，未提取消/退款", None),
        ("089926", 1, "被单方取消且追问退款", "cancelado unilateralmente pela lojas lannister e agora ele é entregue? E o meu reembolso????"),
        ("014816", 0, "等包裹（分期已付款）", None),
        ("030962", 0, "超月未送达", None),
        ("028121", 0, "未收到", None),
        ("003025", 0, "未收到+邮件无回，无退款/取消语义", None),
        ("081180", 0, "未送达无解释", None),
    ],
    "P6": [
        ("068028", 0, "超期未收到（非自取语义）", None),
        ("000762", 0, "打印墨色淡", None),
        ("083922", 0, "好评（干扰样例）", None),
        ("048501", 0, "未收到无法评价", None),
        ("017666", 0, "实物与照片不符", None),
        ("095225", 0, "太慢", None),
        ("055651", 1, "没送到家、自己去找", "Não chegou ate minha casa\nTive que ir buscar"),
        ("053696", 1, "货仍滞留邮局未收到", "o mesmo se encontra no correio ainda"),
        ("097965", 1, "未收到且无取件指引", "Não recebi o produto e tão pouco orientação de onde retirá-lo"),
        ("065593", 0, "首次未收到（无自取语义）", None),
        ("073744", 0, "货件被抢（配送异常但非自取/滞留语义；边界案记入 uncertain）", None),
    ],
    "P7": [
        ("022927", 1, "早于名义期限送达", "O produto foi entregue antes do prazo nominal"),
        ("075836", 1, "配送超快", "Adorei a compra, entrega super rápida."),
        ("073489", 0, "泛好评", None),
        ("088627", 1, "赞扬配送敏捷", "Agradeço a atenção com o pedido e agilidade na entrega"),
        ("020391", 1, "提前于期限送达", "entrega feita ate mesmo antes do prazo"),
        ("007790", 1, "配送很快且早于期限", "Entrega muito rápida antes do prazo"),
        ("052477", 0, "满足需求（无物流语义）", None),
        ("012816", 0, "泛好评", None),
        ("076820", 0, "泛好评", None),
    ],
    "P8": [
        ("040381", 0, "自己选错型号+退换无回，非配送问题", None),
        ("059742", 0, "纯好评", None),
        ("079901", 0, "纯好评", None),
        ("075838", 0, "明确说没遇到问题", None),
        ("098062", 0, "纯好评", None),
        ("085569", 0, "纯好评", None),
        ("069901", 1, "至今未收到但仍平和等待解决（5 分）", "Não recebi o produto até hoje dia 28-03-18. Mais fico aguardando uma solução"),
        ("095586", 1, "期限与颜色不符但'喜欢就没抱怨'", "Prazo de entrega e cor diferente da que eu escolhi, mas como gostei nao reclamei"),
        ("030850", 0, "纯好评", None),
        ("087569", 0, "提前送达（反向干扰）", None),
        ("073496", 0, "纯好评", None),
        ("001108", 0, "提前送达（反向干扰）", None),
        ("097656", 0, "付款分期争议", None),
        ("093793", 0, "准点收到", None),
        ("022105", 0, "纯好评", None),
        ("028859", 0, "纯好评", None),
        ("010872", 0, "赞配送快（非问题）", None),
        ("029191", 0, "产品脆弱+未送上门且明确不满（不满足'整体满意'）", None),
        ("068334", 1, "因邮局延迟少给一星，但产品优秀整体满意", "demorou chegar, no entanto, o atraso foi por conta dos correios"),
        ("038072", 1, "三次投递未遇人、待指引（整体语气平和；边界注记）", "Houve 3 tentativas de entrega mas eu não me encontrava no momento"),
        ("089427", 0, "纯好评", None),
        ("033781", 0, "纯好评", None),
        ("040350", 0, "准点且如所订购", None),
        ("044992", 0, "正考虑取消（不满）", None),
        ("071114", 0, "准点好评", None),
    ],
    "P9": [
        ("057832", 0, "运费慢（物流，非描述不符）", None),
        ("063589", 1, "收到的是用过品，与新品宣传不符", "Recebi o produto usado estou tentando trocar porém sem êxito"),
        ("056119", 1, "包装与宣传的版本明显不同", "A embalagem bem diferente do anunciado"),
        ("013741", 0, "缺件", None),
        ("002209", 0, "做工差（质量，非不符）", None),
        ("085495", 1, "枕套尺寸与宣传规格不符", "as fronhas não vestem um travesseiro 70 x 50"),
        ("014844", 0, "到货破损", None),
    ],
    "P10": [
        ("095903", 0, "赞产品与提前送达", None),
        ("036889", 0, "发错+退货麻烦", None),
        ("067398", 0, "正确且提前", None),
        ("044378", 0, "准点好评", None),
        ("070063", 0, "正确准点", None),
        ("027596", 0, "快且质量好", None),
        ("017682", 0, "如宣传+提前", None),
        ("070001", 0, "提前送达", None),
        ("023191", 0, "运输致商品缺陷（商品受损，与本查询相反的干扰）", None),
        ("092935", 0, "准点", None),
        ("034170", 0, "泛好评", None),
        ("035681", 0, "泛好评", None),
        ("066171", 0, "强调包装完好（反向干扰）", None),
        ("022273", 0, "赞网站", None),
        ("079670", 0, "完美+包装好（反向干扰）", None),
        ("020326", 1, "外盒略压痕但商品完好", "A caixa do produto veio o pouco amassada mais o produto intacto"),
        ("087945", 0, "泛好评", None),
        ("081015", 0, "包装好无缺陷（反向干扰）", None),
        ("058049", 0, "提前送达", None),
        ("061323", 0, "与宣传一致", None),
        ("032612", 0, "泛好评", None),
        ("093518", 0, "新品带盒", None),
        ("034241", 0, "如约", None),
        ("033599", 0, "未测试+提前送达", None),
        ("059858", 0, "泛好评", None),
        ("088578", 0, "买二到一", None),
        ("030403", 0, "泛好评", None),
        ("014373", 0, "商品侧边生锈（商品问题，非仅包装）", None),
        ("095435", 0, "提前送达", None),
        ("077205", 0, "功能正常", None),
        ("027102", 0, "泛好评", None),
        ("061618", 0, "尺寸偏小", None),
        ("078442", 0, "提前送达", None),
        ("004848", 0, "包装很好（反向干扰）", None),
        ("027131", 0, "快", None),
        ("079767", 0, "提前+包装好", None),
        ("068453", 0, "泛好评", None),
        ("022267", 0, "服务好评", None),
        ("078414", 0, "礼物满意+提前", None),
        ("067223", 0, "完美状态+分批提醒建议", None),
        ("092862", 0, "提前送达", None),
    ],
}


def main():
    rows = gc.load()
    manifest_sha = hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
    map_sha = hashlib.sha256(MAP.read_bytes()).hexdigest()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    corpus_version = manifest["corpus_version"]

    cases = []
    for pid in sorted(QUERIES):
        flt = gc.FILTERS[pid]
        cands = gc.candidates(rows, flt)
        cand_keys = [c["key"] for c in cands]
        judged = {}
        for tail, rel, reason, ev in J[pid]:
            judged[K + tail] = {"relevant": rel, "reason": reason, "evidence": ev}
        missing = [k for k in cand_keys if k not in judged]
        extra = [k for k in judged if k not in cand_keys]
        if missing or extra:
            raise SystemExit(f"{pid} judgment/membership mismatch missing={missing} extra={extra}")
        relevant = [k for k in cand_keys if judged[k]["relevant"] == 1]
        for k in relevant:
            assert judged[k]["evidence"], f"{pid} {k} relevant without evidence"
        cases.append({
            "pair_id": pid,
            "theme": QUERIES[pid]["theme"],
            "structured_filter": flt,
            "candidate_selection": "deterministic: all corpus rows matching structured_filter, ordered by sha256(m4-corpus-seed-20261204|review_key) ascending",
            "candidate_keys": cand_keys,
            "relevant_keys": relevant,
            "judgments": judged,
            "uncertain_or_disputed": [f"{K}{t}" for t, rel, reason, _ev in J[pid] if "边界" in reason],
            "queries": [
                {"lang": "zh", "query": QUERIES[pid]["zh"]},
                {"lang": "pt", "query": QUERIES[pid]["pt"]},
            ],
        })

    doc = {
        "policy_version": "m4-semantic-label-policy-v1",
        "status": "awaiting_final_corpus_gate",
        "label_source": "agent_assisted",
        "human_confirmed": False,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "freeze_note": "冻结由 root 以实际观察与文件 hash 的 attestation 记录确认；created_at 为构建时的系统 UTC 时钟读数、文件 mtime 为文件系统记录，均不作为冻结证明；04/06 执行者不得在看到检索返回后修改 expected",
        "time_metadata": {
            "time_source": "system_clock_utc_and_os_file_stat",
            "source_original_file_mtime_utc": (
                datetime.fromtimestamp(
                    (HERE / "cases.json").stat().st_mtime, tz=timezone.utc
                ).isoformat(timespec="seconds")
                if (HERE / "cases.json").exists() else None
            ),
            "metadata_corrected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "attestation_note": "mtime 只是文件系统记录；真正冻结由 root 稍后的 hash attestation 确认",
        },
        "input_binding": {
            "corpus_manifest_sha256": manifest_sha,
            "review_key_map_sha256": map_sha,
            "corpus_version": corpus_version,
            "sanitized_version": manifest["identity"]["sanitize"]["sanitized_version"],
            "selection_rule_id": manifest["identity"]["selection_rule_id"],
            "seed": manifest["identity"]["seed"],
        },
        "candidate_universe_note": "全部 800 条本批样本仅为本次评测的候选宇宙（structured_filter 在其中切片），不是全数仓召回标签；任何覆盖率/召回结论仅限该宇宙",
        "relevance_policy": {
            "definition": "relevant=1 当且仅当该候选的 sanitized_text 本身表达了查询所问的语义（对本单的投诉/赞扬）；结构化过滤命中不直接构成相关；同义不同表述按语义判，不按词面命中判",
            "default_on_uncertain": 0,
            "bilingual_pairs_share_relevant": True,
        },
        "cases": cases,
    }
    out = HERE / "cases.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"cases={len(cases)} total_judgments={sum(len(c['judgments']) for c in cases)} relevant_total={sum(len(c['relevant_keys']) for c in cases)} -> {out}")


if __name__ == "__main__":
    main()
