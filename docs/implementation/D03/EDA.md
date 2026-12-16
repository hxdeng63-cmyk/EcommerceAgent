# D03 EDA — 九表画像与关联核验（M1·round2 订正版）

> 生成：2026-12-03T15:16:14+08:00；数据集版本 `b3fefce7bcb20ab2…`（方法：sha256("|".join(f"{table}={sha256}" for table in sorted(tables))，与实现逐字一致）。
> round2：B-01 订正（customers_without_orders 集合差修正）+ N-01..N-05 元数据；stats/keys/EDA/报告由本轮同一脚本重跑生成。

## 1. 规范输入与行数

| 表 | 逻辑行 | 完全重复 | 编码 |
|---|---|---|---|
| customers | 99,441 | 0 | utf-8（无 BOM） |
| geolocation（**规范输入**） | 1,000,163 | 261,831 | utf-8（无 BOM） |
| orders | 99,441 | 0 | utf-8（无 BOM） |
| order_items | 112,650 | 0 | utf-8（无 BOM） |
| order_payments | 103,886 | 0 | utf-8（无 BOM） |
| order_reviews | 99,224 | 0 | utf-8（无 BOM） |
| products | 32,951 | 0 | utf-8（无 BOM） |
| sellers | 3,095 | 0 | utf-8（无 BOM） |
| category_translation | 71 | 0 | **utf-8-sig（BOM 存在，读取剥离——实测标注）** |

bytes/SHA256 全量见 data/manifests/table_manifests.json。

## 2. geolocation 唯一规范输入（review 确认结论保持）

完整 CSV 与五分片顺序敏感+多重集合双口径完全等价（0 独有行）→ canonical=complete、part1..5 excluded、禁止同时导入。

## 3. 冲突画像与规范维度候选（建议）

zip 前导零 geolocation 245,733 / customers 23,995 / sellers 1,027（样例实测填入：['01003', '01004', '01005']…）；(zip+state) 19,023 组；多 city 8,554；多坐标 17,781；跨州 zip 8；界外 31。方案：median 中心+众数 city（并列字典序）+冲突保留 flag；事实表经 zip_prefix+state 关联。

## 4. 关联基数与孤儿（B-01 订正后）

| 关系 | 孤儿 | 反向 |
|---|---|---|
| orders→customers | **0** | **customers_without_orders = 0**（cust_ids − cust_in_orders；每 customer_id 恰 1 订单，双向一致） |
| items→orders | 0 | orders_without_items=775 |
| payments→orders | 0 | orders_without_payments=1 |
| reviews→orders | 0 | orders_without_reviews=768 |
| items→products/sellers | 0/0 | — |

customer_unique_id 96,096（2,997 多 id，最多 17）；review_id 重复 789 值（寻址=review_key）；未译 2 类。

## 5. DS02 review_key（review 确认结论保持）

源 hash16=`012b61c7593e34f5`；全量复算 99,224/99,224，key/pair 零不匹配；mapping 直接复用、不读评论明文。

## 6. 时间覆盖、按状态观察期与截尾

- 全局观察期 2016-09-04 21:15:19 → 2018-10-17 17:30:18；尾部 2018-09=16、2018-10=4。
- **按状态观察期（N-04）**：delivered 96,478（max **2018-08-29**）——尾部 2018-09/10 的 20 单全为未送达状态，与截尾自洽；全表见 eda_stats.orders_observation_by_status。
- **shipping_limit_date 超观察期（N-05）**：4 行、最大 2020-04-09 22:35:08——保留+标记；D04 裁决，不静默删除。
- 仅看 MAX 日期不能证明整月完整；公开样本不视作企业全量。

## 7. 异常路径（每项保留/隔离/解释）

见 keys_orphans_conflicts.anomaly_handling_paths（含 N-05 新增行）。

## 8. 营销两表（范围外登记）与 D04/D05 衔接

同 round1（已批覆盖登记）；全部实测为 D04 口径与 D05 建模输入；未定清洗规则明确为建议。
