# 交付订单数指标定义

**唯一标记：D01FW-9027**

**日期：2025-06-10**

## 指标定义

交付订单数 = 按 `order_status='delivered'` 的 `order_id` 去重计数，按订单下单日期统计。

## 统计口径说明

1. 仅统计订单状态为已交付（`order_status='delivered'`）的订单；
2. 以 `order_id` 去重计数，每个订单只计一次；
3. 按订单下单日期（下单时间所属日期）归属统计；
4. 取消或未交付的订单一律不计入；
5. 订单明细（items）与支付记录不得当作订单数参与统计。

---

> 来源：原上游 deepagents 图内 generate_markdown 于 2026-12-03T11:36:11+08:00 生成（trial=sqlite；engine=C:\Users\ADMINI~1\AppData\Local\Temp\d01_venv_up\Scripts\python.exe）；sha256=f2444320998f6292a083b5a3bacea23f199143d7f5c8dfcdbf45df4d195e93e6。D01 smoke 复制留存。