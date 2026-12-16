# M7 人工标注规范 / 已暴露样例确认包 — review_packet.md

- packet_id: `m7_human_calibration_v1`
- 身份：**human_confirmed=false · gold_status=AWAITING_HUMAN_INPUT · agent_prepared=true · exposed_cases=true · counts_as_heldout=false**
- 这些样例来自 M4 语义标签支持集 P1–P10，其查询与相关集早已公开（见 acceptance cases.json 的 blind_test_statement），**不是留出集、不是盲评**。
- 本包**不含任何人工标签**；每例的 label / topic_tags / evidence_or_reason / note 全部留空，等待真实人员填写。旧 AI 判断、模型互审、计划同意或「继续」均不算人工确认。
- 本包**不含任何 SQL 数值 gold**；SQL 数值正确性属于独立源 oracle，人工只确认问题含义/口径与候选评论的相关性。
- 样例数：12（规则：pair_id 自然序前 4 个有真实候选的 pair；每 pair 取源中第一个非空 query；candidate_keys 字典序前 3 个可在 candidate_members 找到且有非空已脱敏正文的唯一候选；上限 12）。
- 中文直译为本包准备 agent 用自身语言能力生成的 **AI 辅助直译**，仅供参考；葡语原文为准；译文不暗示任何相关/不相关判断。

## 标注规则（待确认）

1. **相关**：候选评论的已脱敏正文**本身**表达了该 query 所问的语义（对本单的投诉/赞扬）。结构化过滤命中（评分档/物流/月份/州吻合）**不构成**相关。
2. 同义不同表述按语义判，不按词面命中判；query 为中文而评论为葡语属正常跨语言情形。
3. 无法判断时选**不确定**并在 evidence_or_reason 写明原因（例如：文本含糊、缺少要素、语义边界）。源策略对自动标注设 default_on_uncertain=0（不相关）；人工是否沿用该默认，请一并确认。
4. 只依据给出的原文/译文与上下文判断，不参考任何模型推荐、排序或旧判断。
5. 规则出处：cases.json `$.relevance_policy.definition`（agent_assisted、human_confirmed=false）与技术方案 15.1/15.4（人工金标、金标不完备性须说明、自动评估不能替代人工核验）。

## 样例

### HC001

- **pair_id**：P1
- **query（源中第一个非空 query，zh）**：包裹早就超过承诺送达日期还没送到，而且商家不给任何解释、联系也不回复
  - 同 pair 另一语种 query（源中实际存在，供参考，pt）：O prazo de entrega já passou há tempo, a encomenda não chegou e a loja não dá satisfação nem responde o contato
- **structured_filter**：`score_band=bad; logistics=late; purchase_ym=2018-03`
- **candidate_key**：`rk_012b61c7593e34f5_023231`
- **评论原文（葡语，已脱敏，节选 ≤300 字符，未截断，副本未额外掩码）**：
  > Empresa sem credibilidade.
- **AI 辅助中文直译（agent lead 自身语言能力生成；AI 辅助、非人工；仅供参考，原文为准，不暗示标签）**：
  > 公司没有信誉。
- **源中上下文（仅源中实际存在的非敏感字段）**：score=1 · band=bad · lg=late · state=RJ · ym=2018-03
- **来源**：cases.json `$.cases[0]`（query `$.cases[0].queries[0].query`；filter `$.cases[0].structured_filter`；key `$.cases[0].candidate_keys[12]`）；candidate_members.json `$.P1[12]`（text `$.P1[12].text`）；源文件 SHA 见 source_manifest.json

**标注（全部空白，待真实人员填写）**

- label（相关 / 不相关 / 不确定）：
- topic_tags（可选）：
- evidence_or_reason：
- note：

### HC002

- **pair_id**：P1
- **query（源中第一个非空 query，zh）**：包裹早就超过承诺送达日期还没送到，而且商家不给任何解释、联系也不回复
  - 同 pair 另一语种 query（源中实际存在，供参考，pt）：O prazo de entrega já passou há tempo, a encomenda não chegou e a loja não dá satisfação nem responde o contato
- **structured_filter**：`score_band=bad; logistics=late; purchase_ym=2018-03`
- **candidate_key**：`rk_012b61c7593e34f5_027100`
- **评论原文（葡语，已脱敏，节选 ≤300 字符，未截断，副本未额外掩码）**：
  > Nao volto a comprar com esta loja , demorando uma vida a enttega deste produto
- **AI 辅助中文直译（agent lead 自身语言能力生成；AI 辅助、非人工；仅供参考，原文为准，不暗示标签）**：
  > 不会再在这家店买了，这个产品的送货拖了很久才送到〔原文 enttega 应为 entrega（送货），笔误〕
- **源中上下文（仅源中实际存在的非敏感字段）**：score=1 · band=bad · lg=late · state=SP · ym=2018-03
- **来源**：cases.json `$.cases[0]`（query `$.cases[0].queries[0].query`；filter `$.cases[0].structured_filter`；key `$.cases[0].candidate_keys[2]`）；candidate_members.json `$.P1[2]`（text `$.P1[2].text`）；源文件 SHA 见 source_manifest.json

**标注（全部空白，待真实人员填写）**

- label（相关 / 不相关 / 不确定）：
- topic_tags（可选）：
- evidence_or_reason：
- note：

### HC003

- **pair_id**：P1
- **query（源中第一个非空 query，zh）**：包裹早就超过承诺送达日期还没送到，而且商家不给任何解释、联系也不回复
  - 同 pair 另一语种 query（源中实际存在，供参考，pt）：O prazo de entrega já passou há tempo, a encomenda não chegou e a loja não dá satisfação nem responde o contato
- **structured_filter**：`score_band=bad; logistics=late; purchase_ym=2018-03`
- **candidate_key**：`rk_012b61c7593e34f5_028098`
- **评论原文（葡语，已脱敏，节选 ≤300 字符，未截断，副本未额外掩码）**：
  > Não recebido
- **AI 辅助中文直译（agent lead 自身语言能力生成；AI 辅助、非人工；仅供参考，原文为准，不暗示标签）**：
  > 未收到
- **源中上下文（仅源中实际存在的非敏感字段）**：score=1 · band=bad · lg=late · state=SP · ym=2018-03
- **来源**：cases.json `$.cases[0]`（query `$.cases[0].queries[0].query`；filter `$.cases[0].structured_filter`；key `$.cases[0].candidate_keys[3]`）；candidate_members.json `$.P1[3]`（text `$.P1[3].text`）；源文件 SHA 见 source_manifest.json

**标注（全部空白，待真实人员填写）**

- label（相关 / 不相关 / 不确定）：
- topic_tags（可选）：
- evidence_or_reason：
- note：

### HC004

- **pair_id**：P2
- **query（源中第一个非空 query，zh）**：收到的东西和我下单买的不一样，商家发错货了
  - 同 pair 另一语种 query（源中实际存在，供参考，pt）：O que recebi não é o produto que eu comprei no pedido, a loja mandou outro errado
- **structured_filter**：`score_band=bad; logistics=on_time; purchase_ym=2018-07`
- **candidate_key**：`rk_012b61c7593e34f5_008788`
- **评论原文（葡语，已脱敏，节选 ≤300 字符，未截断，副本未额外掩码）**：
  > Produto não entregue
  > Não chegou o produto poderiam enviar algum e-mail explicando
- **AI 辅助中文直译（agent lead 自身语言能力生成；AI 辅助、非人工；仅供参考，原文为准，不暗示标签）**：
  > 产品未送达
  > 产品没到，他们本可以发一封邮件解释一下
- **源中上下文（仅源中实际存在的非敏感字段）**：score=1 · band=bad · lg=on_time · state=SP · ym=2018-07
- **来源**：cases.json `$.cases[2]`（query `$.cases[2].queries[0].query`；filter `$.cases[2].structured_filter`；key `$.cases[2].candidate_keys[2]`）；candidate_members.json `$.P2[2]`（text `$.P2[2].text`）；源文件 SHA 见 source_manifest.json

**标注（全部空白，待真实人员填写）**

- label（相关 / 不相关 / 不确定）：
- topic_tags（可选）：
- evidence_or_reason：
- note：

### HC005

- **pair_id**：P2
- **query（源中第一个非空 query，zh）**：收到的东西和我下单买的不一样，商家发错货了
  - 同 pair 另一语种 query（源中实际存在，供参考，pt）：O que recebi não é o produto que eu comprei no pedido, a loja mandou outro errado
- **structured_filter**：`score_band=bad; logistics=on_time; purchase_ym=2018-07`
- **candidate_key**：`rk_012b61c7593e34f5_009245`
- **评论原文（葡语，已脱敏，节选 ≤300 字符，未截断，副本未额外掩码）**：
  > bom
  > ok
- **AI 辅助中文直译（agent lead 自身语言能力生成；AI 辅助、非人工；仅供参考，原文为准，不暗示标签）**：
  > 好
  > 可以
- **源中上下文（仅源中实际存在的非敏感字段）**：score=2 · band=bad · lg=on_time · state=ES · ym=2018-07
- **来源**：cases.json `$.cases[2]`（query `$.cases[2].queries[0].query`；filter `$.cases[2].structured_filter`；key `$.cases[2].candidate_keys[3]`）；candidate_members.json `$.P2[3]`（text `$.P2[3].text`）；源文件 SHA 见 source_manifest.json

**标注（全部空白，待真实人员填写）**

- label（相关 / 不相关 / 不确定）：
- topic_tags（可选）：
- evidence_or_reason：
- note：

### HC006

- **pair_id**：P2
- **query（源中第一个非空 query，zh）**：收到的东西和我下单买的不一样，商家发错货了
  - 同 pair 另一语种 query（源中实际存在，供参考，pt）：O que recebi não é o produto que eu comprei no pedido, a loja mandou outro errado
- **structured_filter**：`score_band=bad; logistics=on_time; purchase_ym=2018-07`
- **candidate_key**：`rk_012b61c7593e34f5_009970`
- **评论原文（葡语，已脱敏，节选 ≤300 字符，未截断，副本未额外掩码）**：
  > produto de ma qualidade
  > loja pode até ser boa, porem o produto e de ma qualidade
- **AI 辅助中文直译（agent lead 自身语言能力生成；AI 辅助、非人工；仅供参考，原文为准，不暗示标签）**：
  > 产品质量差
  > 店家也许还不错，但是产品质量差〔原文 ma 应为 má（差），缺重音〕
- **源中上下文（仅源中实际存在的非敏感字段）**：score=2 · band=bad · lg=on_time · state=MG · ym=2018-07
- **来源**：cases.json `$.cases[2]`（query `$.cases[2].queries[0].query`；filter `$.cases[2].structured_filter`；key `$.cases[2].candidate_keys[9]`）；candidate_members.json `$.P2[9]`（text `$.P2[9].text`）；源文件 SHA 见 source_manifest.json

**标注（全部空白，待真实人员填写）**

- label（相关 / 不相关 / 不确定）：
- topic_tags（可选）：
- evidence_or_reason：
- note：

### HC007

- **pair_id**：P3
- **query（源中第一个非空 query，zh）**：包裹到手时商品就已经有破损或缺陷，没法正常使用
  - 同 pair 另一语种 query（源中实际存在，供参考，pt）：O produto chegou com defeito ou danificado, não funciona direito
- **structured_filter**：`score_band=bad; logistics=on_time; purchase_ym=2018-02`
- **candidate_key**：`rk_012b61c7593e34f5_003402`
- **评论原文（葡语，已脱敏，节选 ≤300 字符，未截断，副本未额外掩码）**：
  > Foi entregue apenas um dos itens. O segundo não foi.
- **AI 辅助中文直译（agent lead 自身语言能力生成；AI 辅助、非人工；仅供参考，原文为准，不暗示标签）**：
  > 只送到了其中一件商品。第二件没有送到。
- **源中上下文（仅源中实际存在的非敏感字段）**：score=1 · band=bad · lg=on_time · state=GO · ym=2018-02
- **来源**：cases.json `$.cases[3]`（query `$.cases[3].queries[0].query`；filter `$.cases[3].structured_filter`；key `$.cases[3].candidate_keys[1]`）；candidate_members.json `$.P3[1]`（text `$.P3[1].text`）；源文件 SHA 见 source_manifest.json

**标注（全部空白，待真实人员填写）**

- label（相关 / 不相关 / 不确定）：
- topic_tags（可选）：
- evidence_or_reason：
- note：

### HC008

- **pair_id**：P3
- **query（源中第一个非空 query，zh）**：包裹到手时商品就已经有破损或缺陷，没法正常使用
  - 同 pair 另一语种 query（源中实际存在，供参考，pt）：O produto chegou com defeito ou danificado, não funciona direito
- **structured_filter**：`score_band=bad; logistics=on_time; purchase_ym=2018-02`
- **candidate_key**：`rk_012b61c7593e34f5_022207`
- **评论原文（葡语，已脱敏，节选 ≤300 字符，未截断，副本未额外掩码）**：
  > O produto foi entregue com defeito. O prazo de 48 horas já passou e não recebi nenhuma ligação.
- **AI 辅助中文直译（agent lead 自身语言能力生成；AI 辅助、非人工；仅供参考，原文为准，不暗示标签）**：
  > 产品送来时就有缺陷。48 小时的期限已经过了，我没有接到任何电话。
- **源中上下文（仅源中实际存在的非敏感字段）**：score=1 · band=bad · lg=on_time · state=SP · ym=2018-02
- **来源**：cases.json `$.cases[3]`（query `$.cases[3].queries[0].query`；filter `$.cases[3].structured_filter`；key `$.cases[3].candidate_keys[0]`）；candidate_members.json `$.P3[0]`（text `$.P3[0].text`）；源文件 SHA 见 source_manifest.json

**标注（全部空白，待真实人员填写）**

- label（相关 / 不相关 / 不确定）：
- topic_tags（可选）：
- evidence_or_reason：
- note：

### HC009

- **pair_id**：P3
- **query（源中第一个非空 query，zh）**：包裹到手时商品就已经有破损或缺陷，没法正常使用
  - 同 pair 另一语种 query（源中实际存在，供参考，pt）：O produto chegou com defeito ou danificado, não funciona direito
- **structured_filter**：`score_band=bad; logistics=on_time; purchase_ym=2018-02`
- **candidate_key**：`rk_012b61c7593e34f5_027143`
- **评论原文（葡语，已脱敏，节选 ≤300 字符，未截断，副本未额外掩码）**：
  > A caixa do produto veio violada e não descrição da compra não informa que o cabo usb não vem junto.
- **AI 辅助中文直译（agent lead 自身语言能力生成；AI 辅助、非人工；仅供参考，原文为准，不暗示标签）**：
  > 产品的包装盒送来时已被拆开〔violada：被拆封/破损〕，而且商品描述里没有说明不含 USB 数据线。
- **源中上下文（仅源中实际存在的非敏感字段）**：score=1 · band=bad · lg=on_time · state=SP · ym=2018-02
- **来源**：cases.json `$.cases[3]`（query `$.cases[3].queries[0].query`；filter `$.cases[3].structured_filter`；key `$.cases[3].candidate_keys[6]`）；candidate_members.json `$.P3[6]`（text `$.P3[6].text`）；源文件 SHA 见 source_manifest.json

**标注（全部空白，待真实人员填写）**

- label（相关 / 不相关 / 不确定）：
- topic_tags（可选）：
- evidence_or_reason：
- note：

### HC010

- **pair_id**：P4
- **query（源中第一个非空 query，zh）**：一单买了好几件东西，结果只送到了其中一部分，其余的没到
  - 同 pair 另一语种 query（源中实际存在，供参考，pt）：Comprei vários itens no mesmo pedido e chegou apenas uma parte, o resto não veio
- **structured_filter**：`score_band=bad; logistics=on_time; purchase_ym=2017-11`
- **candidate_key**：`rk_012b61c7593e34f5_025654`
- **评论原文（葡语，已脱敏，节选 ≤300 字符，未截断，副本未额外掩码）**：
  > Comprei 2 produtos e recebi 1 caixa com a nota fiscal dos 2 produtos, porém com apenas 1 produto, o mais barato. Mandei email para a loja responsável, mas não obtive resposta...
- **AI 辅助中文直译（agent lead 自身语言能力生成；AI 辅助、非人工；仅供参考，原文为准，不暗示标签）**：
  > 我买了 2 件商品，收到了 1 个盒子，里面有 2 件商品的发票，但只有 1 件商品，是便宜的那件。我给负责的店家发了邮件，但没有得到回复……
- **源中上下文（仅源中实际存在的非敏感字段）**：score=1 · band=bad · lg=on_time · state=SP · ym=2017-11
- **来源**：cases.json `$.cases[4]`（query `$.cases[4].queries[0].query`；filter `$.cases[4].structured_filter`；key `$.cases[4].candidate_keys[6]`）；candidate_members.json `$.P4[6]`（text `$.P4[6].text`）；源文件 SHA 见 source_manifest.json

**标注（全部空白，待真实人员填写）**

- label（相关 / 不相关 / 不确定）：
- topic_tags（可选）：
- evidence_or_reason：
- note：

### HC011

- **pair_id**：P4
- **query（源中第一个非空 query，zh）**：一单买了好几件东西，结果只送到了其中一部分，其余的没到
  - 同 pair 另一语种 query（源中实际存在，供参考，pt）：Comprei vários itens no mesmo pedido e chegou apenas uma parte, o resto não veio
- **structured_filter**：`score_band=bad; logistics=on_time; purchase_ym=2017-11`
- **candidate_key**：`rk_012b61c7593e34f5_043249`
- **评论原文（葡语，已脱敏，节选 ≤300 字符，未截断，副本未额外掩码）**：
  > Nao gostei do pacote, veio todo amassado, mal embalado
- **AI 辅助中文直译（agent lead 自身语言能力生成；AI 辅助、非人工；仅供参考，原文为准，不暗示标签）**：
  > 我不喜欢这个包裹，送来时整个压瘪了，包装得很差
- **源中上下文（仅源中实际存在的非敏感字段）**：score=2 · band=bad · lg=on_time · state=SP · ym=2017-11
- **来源**：cases.json `$.cases[4]`（query `$.cases[4].queries[0].query`；filter `$.cases[4].structured_filter`；key `$.cases[4].candidate_keys[0]`）；candidate_members.json `$.P4[0]`（text `$.P4[0].text`）；源文件 SHA 见 source_manifest.json

**标注（全部空白，待真实人员填写）**

- label（相关 / 不相关 / 不确定）：
- topic_tags（可选）：
- evidence_or_reason：
- note：

### HC012

- **pair_id**：P4
- **query（源中第一个非空 query，zh）**：一单买了好几件东西，结果只送到了其中一部分，其余的没到
  - 同 pair 另一语种 query（源中实际存在，供参考，pt）：Comprei vários itens no mesmo pedido e chegou apenas uma parte, o resto não veio
- **structured_filter**：`score_band=bad; logistics=on_time; purchase_ym=2017-11`
- **candidate_key**：`rk_012b61c7593e34f5_055702`
- **评论原文（葡语，已脱敏，节选 ≤300 字符，未截断，副本未额外掩码）**：
  > Veio só um conjunto das toalhas, o resto não veio das coisas
- **AI 辅助中文直译（agent lead 自身语言能力生成；AI 辅助、非人工；仅供参考，原文为准，不暗示标签）**：
  > 只来了一套毛巾，其余的东西没有到
- **源中上下文（仅源中实际存在的非敏感字段）**：score=1 · band=bad · lg=on_time · state=RS · ym=2017-11
- **来源**：cases.json `$.cases[4]`（query `$.cases[4].queries[0].query`；filter `$.cases[4].structured_filter`；key `$.cases[4].candidate_keys[5]`）；candidate_members.json `$.P4[5]`（text `$.P4[5].text`）；源文件 SHA 见 source_manifest.json

**标注（全部空白，待真实人员填写）**

- label（相关 / 不相关 / 不确定）：
- topic_tags（可选）：
- evidence_or_reason：
- note：
