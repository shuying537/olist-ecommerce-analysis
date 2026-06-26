# Olist Brazilian E-Commerce Data Analysis

> 基于 Olist 巴西电商公开数据集的完整数据分析项目 — 涵盖 **ETL 清洗 → MySQL 入库 → 多表 SQL 分析 → Matplotlib 可视化** 全流程。

[![Python 3.10+](https://img.shields.io/badge/Python-3.10-blue.svg)](https://www.python.org/)
[![MySQL 8.0](https://img.shields.io/badge/MySQL-8.0-orange.svg)](https://www.mysql.com/)
[![Pandas](https://img.shields.io/badge/Pandas-2.x-150458.svg)](https://pandas.pydata.org/)
[![Matplotlib](https://img.shields.io/badge/Matplotlib-3.x-11557c.svg)](https://matplotlib.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 📂 项目结构

```
电商/
├── data/                          # 原始 CSV 数据（9 张表，约 100MB）
│   ├── olist_customers_dataset.csv
│   ├── olist_geolocation_dataset.csv
│   ├── olist_order_items_dataset.csv
│   ├── olist_order_payments_dataset.csv
│   ├── olist_order_reviews_dataset.csv
│   ├── olist_orders_dataset.csv
│   ├── olist_products_dataset.csv
│   ├── olist_sellers_dataset.csv
│   └── product_category_name_translation.csv
│
├── clear_data.py                  # ETL 预处理脚本（Pandas）
├── sql查询脚本.sql                # 多表 JOIN 分析（7 张结果表）
├── vision.py                      # 数据可视化（Matplotlib + Seaborn）
│
├── output_charts/                 # 可视化输出
│   ├── chart1_active_heatmap.png
│   ├── chart2_repurchase_trend.png
│   ├── chart3_category_ranking.png
│   └── chart_dashboard.png
│
├── 文件结果表/                    # SQL 分析结果 CSV 导出
│   ├── analysis_user_order_frequency.csv
│   ├── analysis_monthly_active_users.csv
│   ├── analysis_repurchase_rate.csv
│   ├── analysis_monthly_repurchase_rate.csv
│   ├── analysis_top10_category_by_revenue.csv
│   ├── analysis_top10_category_by_volume.csv
│   └── analysis_category_full_ranking.csv
│
├── 局部截取_20260625_211656.png   # 数据关系 ER 图
└── README.md
```

## 🗄️ 数据模型

Olist 数据集包含 **9 张原始表**，涵盖 2016.09 ~ 2018.10 期间巴西电商平台约 10 万笔订单的完整链路：

```
                    ┌─────────────────┐
                    │   geolocation   │ (邮政编码地理信息，100 万行→去重后 1.9 万行)
                    └────────┬────────┘
                             │ zip_code_prefix
            ┌────────────────┼────────────────┐
            │                │                │
   ┌────────┴────────┐  ┌───┴───────────┐    │
   │   customers     │  │    sellers    │    │
   │  (99,441 行)    │  │  (3,095 行)   │    │
   └────────┬────────┘  └───┬───────────┘    │
            │ customer_id    │ seller_id      │
   ┌────────┴────────┐      │                │
   │     orders      │      │                │
   │   (99,441 行)   │      │                │
   └──┬──────┬───────┘      │                │
      │      │              │                │
      │  ┌───┴────────┐     │                │
      │  │  payments  │     │                │
      │  │ (103,886 行)│     │                │
      │  └────────────┘     │                │
      │                     │                │
      │  ┌──────────────────┴────────┐       │
      │  │     order_items           │       │
      │  │      (112,650 行)         │       │
      │  └──────────┬───────────────┘       │
      │             │ product_id            │
      │     ┌───────┴──────────┐            │
      │     │    products      │            │
      │     │   (32,951 行)    │            │
      │     └───────┬──────────┘            │
      │             │ product_category_name  │
      │     ┌───────┴────────────────────┐   │
      │     │  category_translation     │   │
      │     │       (71 行)              │   │
      │     └────────────────────────────┘   │
      │                                      │
      └──────────┐                           │
                 │                           │
          ┌──────┴──────────┐                │
          │    reviews      │                │
          │   (99,224 行)   │                │
          └─────────────────┘                │
                                             │
          ┌──────────────────────────────────┘
          │ 关联键
          │ · customers ↔ orders: customer_id
          │ · orders ↔ order_items: order_id
          │ · order_items ↔ products: product_id
          │ · order_items ↔ sellers: seller_id
          │ · products ↔ category_translation: product_category_name
          │ · orders ↔ payments: order_id
          │ · orders ↔ reviews: order_id
          │ · customers/sellers ↔ geolocation: zip_code_prefix
          └──────────────────────────────────
```

## 🚀 快速开始

### 环境要求

- Python 3.10+
- MySQL 8.0+
- Git (optional)

### 1. 安装依赖

```bash
pip install pandas pymysql sqlalchemy matplotlib seaborn
```

### 2. 配置 MySQL

确保 MySQL 服务已启动，修改 `clear_data.py` 中的连接配置：

```python
MYSQL_CONFIG = {
    "user": "root",
    "password": "your_password",
    "host": "localhost",
    "port": 3306,
    "database": "systemstudent",
}
```

### 3. 运行 ETL 预处理 + 导入 MySQL

```bash
python clear_data.py
```

**处理流程：**

| 步骤 | 内容 | 输出 |
|------|------|------|
| Step 1 | 加载 9 张原始 CSV | 类型优化、日期解析 |
| Step 2 | 缺失值处理 | 空评论文本→空字符串、空品类产品剔除 |
| Step 3 | 异常值清洗 | `not_defined` 支付类型→`other`、非正尺寸填充 |
| Step 4 | 构建分析宽表 | **113,314 行 × 52 列**（order_item 粒度全关联） |
| Step 5-7 | 多维汇总 | 订单/商品/卖家/品类/RFM 客户分群 |

### 4. 运行 SQL 分析

```bash
mysql -u root -p systemstudent < sql查询脚本.sql
```

生成 **7 张分析结果表**（详见下方 [分析结果](#-分析结果)）。

### 5. 运行可视化

```bash
python vision.py
```

图表输出至 `output_charts/` 目录。

---

## 📊 分析结果

### 1. 用户下单频次分布

| 频次 | 用户数 | 占比 |
|------|--------|------|
| 1 次 | 93,099 | 96.88% |
| 2 次 | 2,745 | 2.86% |
| 3-5 次 | 241 | 0.25% |
| 6-10 次 | 10 | 0.01% |
| 10+ 次 | 1 | 0.00% |

> **整体复购率仅 3.12%**，绝大部分用户为一次性购买。

### 2. 月活用户 (MAU) 趋势

- **MAU 峰值**：2017年11月（7,183 人），月营收 ¥1,153,528
- 平台在 2017 年经历了快速增长（MAU 从 1,000 → 7,000+），2018 年维持在 6,000~7,000 区间

### 3. 复购率趋势

- 复购率从 2017 年初的 <1% 稳步提升至 2018 年中的 ~3%
- 2018年9~10月数据不完整（仅14笔/4笔订单），忽略该异常值

### 4. 畅销品类 Top 10

#### 按销售额

| 排名 | 品类（英文） | 销售额 (BRL) | 均价 | 评分 |
|------|-------------|-------------|------|------|
| 1 | health_beauty | ¥1,237,440 | ¥130 | 4.19 |
| 2 | watches_gifts | ¥1,167,247 | ¥199 | 4.07 |
| 3 | bed_bath_table | ¥1,037,178 | ¥93 | 3.92 |
| 4 | sports_leisure | ¥960,189 | ¥113 | 4.17 |
| 5 | computers_accessories | ¥896,243 | ¥116 | 3.98 |
| 6 | furniture_decor | ¥718,345 | ¥87 | 3.95 |
| 7 | housewares | ¥617,837 | ¥91 | 4.11 |
| 8 | cool_stuff | ¥612,072 | ¥164 | 4.19 |
| 9 | auto | ¥580,263 | ¥140 | 4.12 |
| 10 | toys | ¥472,110 | ¥117 | 4.21 |

#### 按销量

| 排名 | 品类 | 售出件数 |
|------|------|----------|
| 1 | bed_bath_table | 10,953 |
| 2 | health_beauty | 9,465 |
| 3 | sports_leisure | 8,431 |
| 4 | furniture_decor | 8,160 |
| 5 | computers_accessories | 7,644 |

### 5. RFM 客户分群

| 分层 | 客户数 | 占比 | 平均消费 (BRL) |
|------|--------|------|----------------|
| 高价值客户 | 15,309 | 16.0% | ¥264.52 |
| 重要客户 | 49,826 | 52.2% | ¥150.69 |
| 一般客户 | 23,986 | 25.1% | ¥77.06 |
| 低价值客户 | 6,299 | 6.6% | ¥39.05 |

---

## 📈 可视化图表

| 图表 | 内容 | 文件 |
|------|------|------|
| A | 24小时×工作日/周末 订单热力图 | `chart1_active_heatmap.png` |
| B | 月度复购率 + 新客/复购用户构成 | `chart2_repurchase_trend.png` |
| C | 品类销售额 Top 15 横向条形图 | `chart3_category_ranking.png` |
| Dashboard | 三图合一组合仪表盘 | `chart_dashboard.png` |

### 关键洞察

- **活跃高峰**：工作日上午 10:00-15:00 (UTC) 下单最集中，周末整体偏低
- **复购爬坡**：平台复购率逐月提升但整体偏低，建议加强会员运营和复购激励
- **品类集中**：Top 3 品类贡献了约 25% 的总销售额，health_beauty 和 watches_gifts 是利润核心

---

## 🛠️ 技术栈

| 层级 | 技术 | 用途 |
|------|------|------|
| 数据清洗 | Pandas | 类型转换、缺失值/异常值处理、多表关联 |
| 数据存储 | MySQL 8.0 | 15 张规范化表（原始+汇总），索引优化 |
| 数据分析 | SQL (MySQL) | CTE、窗口函数、多表 JOIN 聚合 |
| 可视化 | Matplotlib + Seaborn | 热力图、双轴折线图、水平条形图 |

---

## 📝 License

MIT License — 数据来源 [Olist Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) on Kaggle。

---

> 🤖 This project was built with [Claude Code](https://claude.com/claude-code)
