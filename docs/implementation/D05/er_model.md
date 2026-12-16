# D05 ER / 粒度图（commerce_dw）

```mermaid
erDiagram
    ODS_ORDERS ||--o| DWD_FACT_ORDER : "order_id（预聚合 1:1）"
    ODS_ORDER_ITEMS ||--o{ DWD_FACT_ORDER_ITEM : "明细行粒度"
    ODS_ORDER_ITEMS ||--o{ DWD_FACT_ORDER : "预聚合"
    ODS_ORDER_PAYMENTS ||--o{ DWD_FACT_PAYMENT : "支付行粒度"
    ODS_ORDER_REVIEWS ||--o{ DWD_FACT_REVIEW : "评价行粒度（review_key）"
    ODS_ORDER_PAYMENTS ||--o{ DWD_FACT_ORDER : "预聚合"
    ODS_ORDER_REVIEWS ||--o{ DWD_FACT_ORDER : "预聚合"
    ODS_ORDER_PAYMENTS ||--o{ DWD_FACT_ORDER : "预聚合（payment_rows/amount_sum）"
    ODS_ORDER_REVIEWS ||--o{ DWD_FACT_ORDER : "预聚合（rep_review_score/review_rows；review_key 寻址）"
    DWD_FACT_ORDER }o--|| DIM_CUSTOMER : "customer_id"
    DWD_FACT_ORDER }o--|| DIM_DATE : "purchase 月/日"
    DWD_FACT_ORDER }o--|| DIM_GEO_ZIP_STATE : "customer zip+state（规范维度；先规范后关联）"
    ODS_ORDER_ITEMS }o--|| DIM_PRODUCT : "product_id"
    ODS_ORDER_ITEMS }o--|| DIM_SELLER : "seller_id"
    DIM_PRODUCT }o--o| DIM_CATEGORY : "category（未译保留原名+flag；UNKNOWN=空品类）"
    DWD_FACT_ORDER ||--o{ BRIDGE_ORDER_CATEGORY : "order×category 金额"
    DWD_FACT_ORDER ||--o{ BRIDGE_ORDER_SELLER : "order×seller 金额"
    BRIDGE_ORDER_CATEGORY }o--|| DIM_GEO_ZIP_STATE : "（经订单客户；禁止地理多对多直连事实）"
    BRIDGE_ORDER_CATEGORY ||--o{ ADS_V_CATEGORY_RANKING : "ADS"
    DWD_FACT_ORDER ||--o{ DWS_SALES_MONTHLY : "月聚合（ADS/V1.0 §7.3 精确上月环比）"
    DWD_FACT_ORDER ||--o{ DWS_LOGISTICS_MONTHLY : "物流月聚合（分子分母保留）"
    V_ORDER_LOGISTICS ||--o{ DWS_LOGISTICS_MONTHLY : "自然日 lag"
```

粒度声明：DWD=订单粒度（预聚合无扇出，已实测）；桥=订单×类别/订单×商家（金额可加、订单数不可跨组求和）；DWS=月；ADS=视图非物化。
