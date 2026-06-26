-- ============================================================
-- Olist 电商数据分析 SQL 查询脚本
-- 数据库：systemstudent
-- 分析维度：用户下单频次 / 月活(MAU) / 复购率 / 畅销品类 Top 10
-- ============================================================

SET NAMES utf8mb4;
USE systemstudent;


-- ============================================================
-- 1. 用户下单频次分布
-- ============================================================
DROP TABLE IF EXISTS analysis_user_order_frequency;

CREATE TABLE analysis_user_order_frequency AS
SELECT
    `freq_bucket`,
    COUNT(*) AS `user_count`,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 2) AS `pct`
FROM (
    SELECT
        c.customer_unique_id,
        COUNT(DISTINCT o.order_id) AS `order_cnt`,
        CASE
            WHEN COUNT(DISTINCT o.order_id) = 1 THEN '1 time'
            WHEN COUNT(DISTINCT o.order_id) = 2 THEN '2 times'
            WHEN COUNT(DISTINCT o.order_id) BETWEEN 3 AND 5 THEN '3-5 times'
            WHEN COUNT(DISTINCT o.order_id) BETWEEN 6 AND 10 THEN '6-10 times'
            ELSE '10+ times'
        END AS `freq_bucket`
    FROM olist_orders o
    JOIN olist_customers c ON o.customer_id = c.customer_id
    GROUP BY c.customer_unique_id
) t
GROUP BY `freq_bucket`
ORDER BY
    CASE `freq_bucket`
        WHEN '1 time' THEN 1 WHEN '2 times' THEN 2
        WHEN '3-5 times' THEN 3 WHEN '6-10 times' THEN 4
        ELSE 5
    END;

SELECT '1. User Order Frequency Distribution' AS `result`;
SELECT * FROM analysis_user_order_frequency;


-- ============================================================
-- 2. 月活用户 (MAU) — 每月有多少独立客户下单
-- ============================================================
DROP TABLE IF EXISTS analysis_monthly_active_users;

CREATE TABLE analysis_monthly_active_users AS
SELECT
    DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS `year_month`,
    COUNT(DISTINCT c.customer_unique_id) AS `mau`,
    COUNT(DISTINCT o.order_id) AS `order_count`,
    ROUND(COALESCE(SUM(p.total_payment), 0), 2) AS `monthly_revenue`
FROM olist_orders o
JOIN olist_customers c ON o.customer_id = c.customer_id
LEFT JOIN (
    SELECT `order_id`, SUM(`payment_value`) AS `total_payment`
    FROM olist_order_payments
    GROUP BY `order_id`
) p ON o.order_id = p.order_id
WHERE o.order_status = 'delivered'
GROUP BY `year_month`
ORDER BY `year_month`;

SELECT '2. Monthly Active Users (MAU)' AS `result`;
SELECT * FROM analysis_monthly_active_users;


-- ============================================================
-- 3. 复购率分析
-- ============================================================

-- 3a. 整体复购率
DROP TABLE IF EXISTS analysis_repurchase_rate;

CREATE TABLE analysis_repurchase_rate AS
WITH user_order_counts AS (
    SELECT
        c.customer_unique_id,
        COUNT(DISTINCT o.order_id) AS `total_orders`
    FROM olist_orders o
    JOIN olist_customers c ON o.customer_id = c.customer_id
    GROUP BY c.customer_unique_id
),
overall AS (
    SELECT
        COUNT(*) AS `total_users`,
        SUM(CASE WHEN `total_orders` >= 2 THEN 1 ELSE 0 END) AS `repurchase_users`
    FROM user_order_counts
)
SELECT
    `total_users`,
    `repurchase_users`,
    `total_users` - `repurchase_users` AS `single_purchase_users`,
    ROUND(`repurchase_users` * 100.0 / `total_users`, 2) AS `repurchase_rate_pct`
FROM overall;

SELECT '3a. Overall Repurchase Rate' AS `result`;
SELECT * FROM analysis_repurchase_rate;


-- 3b. 按月复购率
DROP TABLE IF EXISTS analysis_monthly_repurchase_rate;

CREATE TABLE analysis_monthly_repurchase_rate AS
WITH user_first_order AS (
    SELECT
        c.customer_unique_id,
        MIN(o.order_purchase_timestamp) AS `first_order_date`
    FROM olist_orders o
    JOIN olist_customers c ON o.customer_id = c.customer_id
    GROUP BY c.customer_unique_id
),
monthly_users_raw AS (
    SELECT DISTINCT
        DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS `year_month`,
        c.customer_unique_id,
        uf.first_order_date
    FROM olist_orders o
    JOIN olist_customers c ON o.customer_id = c.customer_id
    JOIN user_first_order uf ON c.customer_unique_id = uf.customer_unique_id
)
SELECT
    `year_month`,
    COUNT(DISTINCT `customer_unique_id`) AS `total_users`,
    SUM(CASE WHEN `first_order_date` >= STR_TO_DATE(CONCAT(`year_month`, '-01'), '%Y-%m-%d')
                  AND `first_order_date` < DATE_ADD(STR_TO_DATE(CONCAT(`year_month`, '-01'), '%Y-%m-%d'), INTERVAL 1 MONTH)
             THEN 1 ELSE 0 END) AS `new_users`,
    SUM(CASE WHEN `first_order_date` < STR_TO_DATE(CONCAT(`year_month`, '-01'), '%Y-%m-%d')
             THEN 1 ELSE 0 END) AS `repurchase_users`,
    ROUND(
        SUM(CASE WHEN `first_order_date` < STR_TO_DATE(CONCAT(`year_month`, '-01'), '%Y-%m-%d')
             THEN 1 ELSE 0 END) * 100.0
        / COUNT(DISTINCT `customer_unique_id`), 2
    ) AS `repurchase_rate_pct`
FROM monthly_users_raw
GROUP BY `year_month`
ORDER BY `year_month`;

SELECT '3b. Monthly Repurchase Rate' AS `result`;
SELECT * FROM analysis_monthly_repurchase_rate;


-- ============================================================
-- 4. 畅销品类 Top 10
-- ============================================================

-- 4a. 按销售额 Top 10
DROP TABLE IF EXISTS analysis_top10_category_by_revenue;

CREATE TABLE analysis_top10_category_by_revenue AS
SELECT
    COALESCE(pct.product_category_name_english, p.product_category_name) AS `category`,
    p.product_category_name AS `category_pt`,
    COUNT(DISTINCT oi.order_id) AS `order_count`,
    COUNT(oi.order_item_id) AS `items_sold`,
    ROUND(SUM(oi.price), 2) AS `total_revenue`,
    ROUND(AVG(oi.price), 2) AS `avg_price`,
    ROUND(AVG(rev.review_score), 2) AS `avg_review_score`
FROM olist_order_items oi
JOIN olist_products p ON oi.product_id = p.product_id
LEFT JOIN olist_category_trans pct ON p.product_category_name = pct.product_category_name
JOIN olist_orders o ON oi.order_id = o.order_id AND o.order_status = 'delivered'
LEFT JOIN olist_order_reviews rev ON oi.order_id = rev.order_id
GROUP BY COALESCE(pct.product_category_name_english, p.product_category_name),
         p.product_category_name
ORDER BY `total_revenue` DESC
LIMIT 10;

SELECT '4a. Top 10 Categories by Revenue' AS `result`;
SELECT * FROM analysis_top10_category_by_revenue;


-- 4b. 按销量（售出件数） Top 10
DROP TABLE IF EXISTS analysis_top10_category_by_volume;

CREATE TABLE analysis_top10_category_by_volume AS
SELECT
    COALESCE(pct.product_category_name_english, p.product_category_name) AS `category`,
    COUNT(oi.order_item_id) AS `items_sold`,
    COUNT(DISTINCT oi.order_id) AS `order_count`,
    ROUND(SUM(oi.price), 2) AS `total_revenue`,
    ROUND(AVG(oi.price), 2) AS `avg_price`
FROM olist_order_items oi
JOIN olist_products p ON oi.product_id = p.product_id
LEFT JOIN olist_category_trans pct ON p.product_category_name = pct.product_category_name
JOIN olist_orders o ON oi.order_id = o.order_id AND o.order_status = 'delivered'
GROUP BY COALESCE(pct.product_category_name_english, p.product_category_name)
ORDER BY `items_sold` DESC
LIMIT 10;

SELECT '4b. Top 10 Categories by Volume' AS `result`;
SELECT * FROM analysis_top10_category_by_volume;


-- 4c. 品类完整排名（全 71 品类，含多维排名）
DROP TABLE IF EXISTS analysis_category_full_ranking;

CREATE TABLE analysis_category_full_ranking AS
SELECT
    ROW_NUMBER() OVER (ORDER BY SUM(oi.price) DESC) AS `revenue_rank`,
    ROW_NUMBER() OVER (ORDER BY COUNT(oi.order_item_id) DESC) AS `volume_rank`,
    ROW_NUMBER() OVER (ORDER BY COUNT(DISTINCT oi.order_id) DESC) AS `order_rank`,
    COALESCE(pct.product_category_name_english, p.product_category_name) AS `category`,
    p.product_category_name AS `category_pt`,
    COUNT(DISTINCT oi.order_id) AS `order_count`,
    COUNT(oi.order_item_id) AS `items_sold`,
    ROUND(SUM(oi.price), 2) AS `total_revenue`,
    ROUND(AVG(oi.price), 2) AS `avg_price`,
    ROUND(AVG(rev.review_score), 2) AS `avg_review_score`
FROM olist_order_items oi
JOIN olist_products p ON oi.product_id = p.product_id
LEFT JOIN olist_category_trans pct ON p.product_category_name = pct.product_category_name
JOIN olist_orders o ON oi.order_id = o.order_id AND o.order_status = 'delivered'
LEFT JOIN olist_order_reviews rev ON oi.order_id = rev.order_id
GROUP BY COALESCE(pct.product_category_name_english, p.product_category_name),
         p.product_category_name
ORDER BY `total_revenue` DESC;

SELECT '4c. Full Category Ranking (71 categories)' AS `result`;
SELECT * FROM analysis_category_full_ranking LIMIT 20;


-- ============================================================
-- 汇总：所有结果表一览
-- ============================================================
SELECT '===== Summary: All Analysis Tables =====' AS ` `;
SELECT TABLE_NAME, TABLE_ROWS,
       ROUND(DATA_LENGTH / 1024 / 1024, 2) AS `size_mb`
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = 'systemstudent'
  AND TABLE_NAME LIKE 'analysis_%'
ORDER BY TABLE_NAME;
