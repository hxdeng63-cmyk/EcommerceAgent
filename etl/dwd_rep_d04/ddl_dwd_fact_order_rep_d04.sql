  `rep_review_score` double NULL COMMENT 'D04 代表评分（DV-02）：score_valid=1 的评论按 NULL-answer-last ASC → review_answer_timestamp DESC → review_key DESC 取 rn=1；无有效评论为 NULL。与 m4_v_order_scope.rep_review_score_d04 同序',
  `rep_review_score_max` double NULL COMMENT '诊断列（DV-02）：订单全部评论的 MAX(review_score)，即旧 rep_review_score 口径；仅诊断，不用于 M16',
