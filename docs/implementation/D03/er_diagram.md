# D03 ER 图（实测基数；规范关联方案）

> 原则：事实表（orders/items/payments/reviews）不直连原多对多 geolocation；一律经 `zip_prefix+state` 规范维度候选（建议，D04/D05 采用）。

```mermaid
erDiagram
    CUSTOMERS ||--o{ ORDERS : "customer_id (1:1 每 order；customer_unique_id 非唯一)"
    ORDERS ||--o{ ORDER_ITEMS : "order_id (1:N 实测 112650/99441)"
    ORDERS ||--o{ ORDER_PAYMENTS : "order_id (1:N 实测 103886/99441；连续付款序)"
    ORDERS ||--o{ ORDER_REVIEWS : "order_id (1:0..N；review_id 有重复 789 值，源行寻址用 DS02 review_key)"
    ORDER_ITEMS }o--|| PRODUCTS : "product_id"
    ORDER_ITEMS }o--|| SELLERS : "seller_id"
    PRODUCTS }o--o| CATEGORY_TRANSLATION : "product_category_name (71 译名；products 73 类中 2 类未译)"
    CUSTOMERS }o--|| DIM_GEO_ZIP_STATE : "customer_zip_code_prefix + state (规范维度候选)"
    SELLERS }o--|| DIM_GEO_ZIP_STATE : "seller_zip_code_prefix + state (规范维度候选)"
    DIM_GEO_ZIP_STATE {
        string zip_prefix "字符串保留前导零"
        string state
        float robust_center_lat "组内去重坐标 median（建议）"
        float robust_center_lng
        string city "组内众数；并列取字典序（建议）"
        string conflict_flag "未知/冲突保留标记（建议）"
    }
```
