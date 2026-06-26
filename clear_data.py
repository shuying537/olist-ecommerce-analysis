"""
Olist 巴西电商数据预处理
========================
数据关系图（ER Diagram）：
  customers ──< orders ──< order_items >── products >── category_translation
                   │                         │
                   ├──< order_payments       └── sellers ──┐
                   └──< order_reviews                geolocation（通过 zip_code_prefix 关联 customer/seller）
"""

import pandas as pd
import os

from config import DATA_DIR, MYSQL_CONFIG

# ============================================================
# 1. 加载原始数据（同时做类型转换）
# ============================================================

def load_raw_data():
    """加载所有原始 CSV，返回字典 {表名: DataFrame}"""
    dfs = {}

    # --- 客户表 ---
    dfs["customers"] = pd.read_csv(
        os.path.join(DATA_DIR, "olist_customers_dataset.csv"),
        dtype={"customer_id": "string", "customer_unique_id": "string",
               "customer_zip_code_prefix": "string", "customer_city": "string",
               "customer_state": "category"}
    )

    # --- 订单表（日期列在读取时解析） ---
    date_cols = ["order_purchase_timestamp", "order_approved_at",
                 "order_delivered_carrier_date", "order_delivered_customer_date",
                 "order_estimated_delivery_date"]
    dfs["orders"] = pd.read_csv(
        os.path.join(DATA_DIR, "olist_orders_dataset.csv"),
        dtype={"order_id": "string", "customer_id": "string", "order_status": "category"},
        parse_dates=date_cols
    )

    # --- 订单商品表 ---
    dfs["order_items"] = pd.read_csv(
        os.path.join(DATA_DIR, "olist_order_items_dataset.csv"),
        dtype={"order_id": "string", "product_id": "string", "seller_id": "string"},
        parse_dates=["shipping_limit_date"]
    )

    # --- 支付表 ---
    dfs["order_payments"] = pd.read_csv(
        os.path.join(DATA_DIR, "olist_order_payments_dataset.csv"),
        dtype={"order_id": "string", "payment_type": "category",
               "payment_installments": "int16"}
    )

    # --- 评论表 ---
    dfs["order_reviews"] = pd.read_csv(
        os.path.join(DATA_DIR, "olist_order_reviews_dataset.csv"),
        dtype={"review_id": "string", "order_id": "string", "review_score": "int8"},
        parse_dates=["review_creation_date", "review_answer_timestamp"]
    )

    # --- 商品表 ---
    dfs["products"] = pd.read_csv(
        os.path.join(DATA_DIR, "olist_products_dataset.csv"),
        dtype={"product_id": "string", "product_category_name": "string"}
    )

    # --- 卖家表 ---
    dfs["sellers"] = pd.read_csv(
        os.path.join(DATA_DIR, "olist_sellers_dataset.csv"),
        dtype={"seller_id": "string", "seller_zip_code_prefix": "string",
               "seller_city": "string", "seller_state": "category"}
    )

    # --- 地理位置表 ---
    dfs["geolocation"] = pd.read_csv(
        os.path.join(DATA_DIR, "olist_geolocation_dataset.csv"),
        dtype={"geolocation_zip_code_prefix": "string", "geolocation_city": "string",
               "geolocation_state": "category"}
    )

    # --- 商品品类翻译表（注意处理 BOM 头） ---
    dfs["category_translation"] = pd.read_csv(
        os.path.join(DATA_DIR, "product_category_name_translation.csv"),
        dtype={"product_category_name": "string", "product_category_name_english": "string"},
        encoding="utf-8-sig"  # 自动去除 BOM
    )

    return dfs


# ============================================================
# 2. 缺失值处理
# ============================================================

def handle_missing_values(dfs):
    """
    各表缺失值策略：
    - orders 的日期空值：订单未走到该状态，保留 NaT 不填充
    - reviews 的评论文本：无评论时填空字符串
    - products 维度/重量空值（仅 2 行）：直接丢弃
    - products 品类空值（610 行）：这些行大部分字段也是空的，丢弃
    - geolocation 去重（同 zip_code_prefix 取第一条）
    """
    # --- 评论表：文本缺失 → 空字符串 ---
    dfs["order_reviews"]["review_comment_title"] = \
        dfs["order_reviews"]["review_comment_title"].fillna("")
    dfs["order_reviews"]["review_comment_message"] = \
        dfs["order_reviews"]["review_comment_message"].fillna("")

    # --- 商品表：品类为空的 610 行 → 丢弃 ---
    dfs["products"] = dfs["products"].dropna(subset=["product_category_name"])

    # --- 商品表：维度/重量为空的行（仅 2 行）→ 丢弃 ---
    dim_cols = ["product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm"]
    dfs["products"] = dfs["products"].dropna(subset=dim_cols)

    # --- 地理位置表：同 zip_code 保留第一条，大幅压缩 ---
    dfs["geolocation"] = dfs["geolocation"].drop_duplicates(
        subset=["geolocation_zip_code_prefix"], keep="first"
    ).reset_index(drop=True)

    return dfs


# ============================================================
# 3. 异常值处理 & 数据清洗
# ============================================================

def clean_outliers(dfs):
    """处理明显异常的数据"""
    # --- 支付表："not_defined"（仅 3 条）→ 归为 "other" ---
    mask = dfs["order_payments"]["payment_type"].isin(["not_defined"])
    if mask.any():
        # 先添加 "other" 类别，再赋值
        dfs["order_payments"]["payment_type"] = \
            dfs["order_payments"]["payment_type"].cat.add_categories(["other"])
        dfs["order_payments"].loc[mask, "payment_type"] = "other"
        dfs["order_payments"]["payment_type"] = \
            dfs["order_payments"]["payment_type"].cat.remove_unused_categories()

    # --- 商品表：尺寸 <= 0 的行标记为异常（如果有的话） ---
    for col in ["product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm"]:
        bad = dfs["products"][col] <= 0
        if bad.any():
            # 用中位数填充
            median_val = dfs["products"].loc[~bad, col].median()
            dfs["products"].loc[bad, col] = median_val

    # --- 订单金额：payment_value 为负的（如果有）→ 取绝对值 ---
    neg = dfs["order_payments"]["payment_value"] < 0
    if neg.any():
        dfs["order_payments"].loc[neg, "payment_value"] = \
            dfs["order_payments"].loc[neg, "payment_value"].abs()

    return dfs


# ============================================================
# 4. 创建主宽表（核心分析表）
# ============================================================

def create_wide_table(dfs):
    """
    以 order_items 为事实表，关联各维度表，生成分析就绪的宽表。
    关系链：
      order_items ─┬─ orders ─── customers ─── geolocation (by zip)
                   ├─ products ── category_translation
                   └─ sellers ─── geolocation (by zip)
    再左连支付汇总、评论
    """
    # --- 支付汇总（一个订单多笔支付的聚合） ---
    pay_agg = dfs["order_payments"].groupby("order_id", observed=True).agg(
        total_payment=("payment_value", "sum"),
        payment_count=("payment_sequential", "max"),
        payment_types=("payment_type", lambda x: "|".join(sorted(x.unique()))),
        max_installments=("payment_installments", "max")
    ).reset_index()

    # --- 商品关联品类翻译 ---
    products_with_cat = dfs["products"].merge(
        dfs["category_translation"], on="product_category_name", how="left"
    )

    # --- 客户关联地理（zip_code 前缀匹配） ---
    customers = dfs["customers"].merge(
        dfs["geolocation"],
        left_on="customer_zip_code_prefix",
        right_on="geolocation_zip_code_prefix",
        how="left"
    )

    # --- 卖家关联地理 ---
    sellers = dfs["sellers"].merge(
        dfs["geolocation"],
        left_on="seller_zip_code_prefix",
        right_on="geolocation_zip_code_prefix",
        how="left"
    )

    # --- 订单关联客户 ---
    orders = dfs["orders"].merge(
        customers, on="customer_id", how="left"
    )

    # --- 逐步构建宽表：order_items → orders → products → sellers → payments → reviews ---
    wide = dfs["order_items"].merge(orders, on="order_id", how="left")
    wide = wide.merge(products_with_cat, on="product_id", how="left")
    wide = wide.merge(sellers, on="seller_id", how="left", suffixes=("_customer_geo", "_seller_geo"))
    wide = wide.merge(pay_agg, on="order_id", how="left")
    wide = wide.merge(
        dfs["order_reviews"][["order_id", "review_score", "review_creation_date"]],
        on="order_id", how="left"
    )

    # --- 派生特征 ---
    # 实际配送天数
    wide["delivery_days"] = (
        wide["order_delivered_customer_date"] - wide["order_purchase_timestamp"]
    ).dt.days

    # 是否延期（实际 > 预估）
    wide["delivery_delayed"] = (
        wide["order_delivered_customer_date"] > wide["order_estimated_delivery_date"]
    )

    # 延期天数
    wide["delay_days"] = (
        wide["order_delivered_customer_date"] - wide["order_estimated_delivery_date"]
    ).dt.days
    wide.loc[wide["delay_days"] < 0, "delay_days"] = 0

    # 订单年月
    wide["order_year_month"] = wide["order_purchase_timestamp"].dt.to_period("M")

    # 订单星期几
    wide["order_dayofweek"] = wide["order_purchase_timestamp"].dt.dayofweek

    # 是否有评论
    wide["has_review"] = wide["review_score"].notna()

    return wide


# ============================================================
# 5. 订单级汇总表
# ============================================================

def create_order_summary(wide):
    """从宽表聚合成订单级汇总"""
    order_summary = wide.groupby("order_id", observed=True).agg(
        customer_id=("customer_id", "first"),
        order_status=("order_status", "first"),
        order_purchase_timestamp=("order_purchase_timestamp", "first"),
        order_delivered_customer_date=("order_delivered_customer_date", "first"),
        order_estimated_delivery_date=("order_estimated_delivery_date", "first"),
        customer_city=("customer_city", "first"),
        customer_state=("customer_state", "first"),
        item_count=("order_item_id", "count"),
        unique_products=("product_id", "nunique"),
        unique_sellers=("seller_id", "nunique"),
        total_price=("price", "sum"),
        total_freight=("freight_value", "sum"),
        total_payment=("total_payment", "first"),
        payment_types=("payment_types", "first"),
        max_installments=("max_installments", "first"),
        review_score=("review_score", "first"),
        delivery_days=("delivery_days", "first"),
        delivery_delayed=("delivery_delayed", "first"),
        delay_days=("delay_days", "first"),
        order_year_month=("order_year_month", "first"),
        order_dayofweek=("order_dayofweek", "first"),
    ).reset_index()

    return order_summary


# ============================================================
# 6. 商品级汇总表
# ============================================================

def create_product_summary(wide, dfs):
    """从宽表聚合成商品级汇总"""
    product_summary = wide.groupby("product_id", observed=True).agg(
        product_category_name=("product_category_name", "first"),
        product_category_name_english=("product_category_name_english", "first"),
        times_ordered=("order_id", "nunique"),
        total_quantity=("order_item_id", "count"),
        avg_price=("price", "mean"),
        min_price=("price", "min"),
        max_price=("price", "max"),
        total_revenue=("price", "sum"),
        avg_freight=("freight_value", "mean"),
        avg_review_score=("review_score", "mean"),
        review_count=("has_review", "sum"),
    ).reset_index()

    # 补上产品本身的维度信息
    product_dim = dfs["products"][["product_id", "product_weight_g",
                                    "product_length_cm", "product_height_cm",
                                    "product_width_cm", "product_photos_qty"]]
    product_summary = product_summary.merge(product_dim, on="product_id", how="left")

    return product_summary


# ============================================================
# 7. 卖家级汇总表
# ============================================================

def create_seller_summary(wide):
    """从宽表聚合成卖家级汇总"""
    seller_summary = wide.groupby("seller_id", observed=True).agg(
        seller_city=("seller_city", "first"),
        seller_state=("seller_state", "first"),
        total_orders=("order_id", "nunique"),
        total_items=("order_item_id", "count"),
        unique_products=("product_id", "nunique"),
        unique_customers=("customer_id", "nunique"),
        total_revenue=("price", "sum"),
        avg_price=("price", "mean"),
        avg_freight=("freight_value", "mean"),
        avg_review_score=("review_score", "mean"),
        avg_delivery_days=("delivery_days", "mean"),
        delay_rate=("delivery_delayed", "mean"),  # 延期比例
    ).reset_index()

    return seller_summary


# ============================================================
# 8. 品类级汇总表
# ============================================================

def create_category_summary(wide):
    """从宽表聚合成品类级汇总"""
    cat_summary = wide.groupby(
        ["product_category_name", "product_category_name_english"], observed=True
    ).agg(
        total_orders=("order_id", "nunique"),
        total_items=("order_item_id", "count"),
        unique_products=("product_id", "nunique"),
        unique_sellers=("seller_id", "nunique"),
        total_revenue=("price", "sum"),
        avg_price=("price", "mean"),
        avg_freight=("freight_value", "mean"),
        avg_review_score=("review_score", "mean"),
        avg_delivery_days=("delivery_days", "mean"),
        delay_rate=("delivery_delayed", "mean"),
    ).reset_index()

    cat_summary["revenue_rank"] = cat_summary["total_revenue"].rank(ascending=False)

    return cat_summary


# ============================================================
# 9. RFM 客户分群
# ============================================================

def create_customer_rfm(wide):
    """
    计算客户 RFM 指标：
    - Recency: 距最近一次购买的天数
    - Frequency: 订单数
    - Monetary: 总实付金额（来自 payments 表，而非商品标价）
    """
    # 以数据集最后日期作为「今天」
    today = wide["order_purchase_timestamp"].max()

    # 先按 (customer_unique_id, order_id) 聚合到订单粒度，
    # 取每笔订单的实付金额 total_payment（避免因宽表 order_item 粒度导致重复累加）
    order_rfm = wide.groupby(["customer_unique_id", "order_id"], observed=True).agg(
        last_purchase=("order_purchase_timestamp", "max"),
        total_payment=("total_payment", "first"),  # 同订单各行 payment 相同，取 first
        review_score=("review_score", "first"),
        customer_city=("customer_city", "first"),
        customer_state=("customer_state", "first"),
    ).reset_index()

    # 再按 customer_unique_id 聚合
    rfm = order_rfm.groupby("customer_unique_id").agg(
        last_purchase=("last_purchase", "max"),
        order_count=("order_id", "nunique"),
        total_spent=("total_payment", "sum"),      # 实付金额求和
        avg_review_score=("review_score", "mean"),
        customer_city=("customer_city", "first"),
        customer_state=("customer_state", "first"),
    ).reset_index()

    rfm["recency_days"] = (today - rfm["last_purchase"]).dt.days

    # RFM 打分（分 4 档）
    rfm["R_score"] = pd.qcut(rfm["recency_days"], q=4, labels=[4, 3, 2, 1]).astype("int8")
    rfm["F_score"] = pd.qcut(rfm["order_count"].rank(method="first"), q=4, labels=[1, 2, 3, 4]).astype("int8")
    rfm["M_score"] = pd.qcut(rfm["total_spent"], q=4, labels=[1, 2, 3, 4]).astype("int8")
    rfm["RFM_score"] = rfm["R_score"] + rfm["F_score"] + rfm["M_score"]

    # 客户分层
    def rfm_segment(score):
        if score >= 10:
            return "高价值客户"
        elif score >= 7:
            return "重要客户"
        elif score >= 5:
            return "一般客户"
        else:
            return "低价值客户"

    rfm["segment"] = rfm["RFM_score"].apply(rfm_segment)

    return rfm


# ============================================================
# 10. 导入 MySQL（systemstudent 数据库）
# ============================================================

def import_to_mysql(result):
    """
    将预处理结果导入 MySQL systemstudent 数据库。
    导入 9 张原始表 + 5 张汇总表，共 14 张表。
    使用 olist_ 前缀避免与现有表冲突。
    """
    from sqlalchemy import create_engine

    engine = create_engine(
        f"mysql+pymysql://{MYSQL_CONFIG['user']}:{MYSQL_CONFIG['password']}"
        f"@{MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}/{MYSQL_CONFIG['database']}"
        f"?charset={MYSQL_CONFIG['charset']}"
    )

    # ---- 9 张原始表 ----
    raw_tables = {
        "olist_customers":       result["raw"]["customers"],
        "olist_geolocation":     result["raw"]["geolocation"],
        "olist_orders":          result["raw"]["orders"],
        "olist_order_items":     result["raw"]["order_items"],
        "olist_order_payments":  result["raw"]["order_payments"],
        "olist_order_reviews":   result["raw"]["order_reviews"],
        "olist_products":        result["raw"]["products"],
        "olist_sellers":         result["raw"]["sellers"],
        "olist_category_trans":  result["raw"]["category_translation"],
    }

    # ---- 5 张汇总表 ----
    summary_tables = {
        "olist_wide":             result["wide"],
        "olist_order_summary":    result["order_summary"],
        "olist_product_summary":  result["product_summary"],
        "olist_seller_summary":   result["seller_summary"],
        "olist_category_summary": result["category_summary"],
        "olist_customer_rfm":     result["customer_rfm"],
    }

    all_tables = {**raw_tables, **summary_tables}

    for table_name, df in all_tables.items():
        # 数据类型转换（MySQL 不直接兼容的类型）
        df_out = df.copy()

        # Period → string（如 order_year_month）
        for col in df_out.columns:
            if hasattr(df_out[col], "cat") and not df_out[col].dtype.name.startswith("category"):
                pass  # 不是 category 类型，跳过
            if isinstance(df_out[col].dtype, pd.CategoricalDtype):
                df_out[col] = df_out[col].astype("string")
            # 检测 Period 类型列
            if hasattr(df_out[col].dtype, "kind") and df_out[col].dtype.kind == "O":
                # 检查第一个非空值是否是 Period
                sample = df_out[col].dropna()
                if len(sample) > 0:
                    val = sample.iloc[0]
                    if isinstance(val, pd.Period):
                        df_out[col] = df_out[col].astype("string")

        # datetime → NaT 替换为 None（MySQL 用 NULL）
        for col in df_out.select_dtypes(include=["datetime64[ns]", "datetime64[ns, UTC]"]).columns:
            df_out[col] = df_out[col].where(df_out[col].notna(), None)

        # 将列名中的特殊字符替换（安全性）
        df_out.columns = [c.replace(" ", "_").replace("-", "_") for c in df_out.columns]

        # 写入 MySQL（小于 10 万行直接写，超过则分批）
        row_count = len(df_out)
        print(f"  写入 {table_name:<30s} ({row_count:>8d} rows)...", end=" ")

        if row_count <= 100000:
            df_out.to_sql(
                table_name, engine, if_exists="replace", index=False,
                method="multi", chunksize=5000
            )
        else:
            # 大表分批写入
            chunk_size = 20000
            for i, start in enumerate(range(0, row_count, chunk_size)):
                chunk = df_out.iloc[start:start + chunk_size]
                if i == 0:
                    chunk.to_sql(table_name, engine, if_exists="replace", index=False)
                else:
                    chunk.to_sql(table_name, engine, if_exists="append", index=False)
        print("OK")

    engine.dispose()
    print(f"\n共 {len(all_tables)} 张表已导入 systemstudent 数据库。")


# ============================================================
# 11. 主流程：一键执行全部预处理
# ============================================================

def preprocess():
    """
    主入口：执行全部预处理步骤，返回所有清洗后的 DataFrame。
    返回一个字典，包含：
      - raw:           原始数据字典
      - wide:          核心分析宽表（order_items 粒度）
      - order_summary: 订单级汇总
      - product_summary: 商品级汇总
      - seller_summary:  卖家级汇总
      - category_summary: 品类级汇总
      - customer_rfm:    RFM 客户分层
    """
    print("=" * 60)
    print("Step 1/7: 加载原始数据...")
    dfs = load_raw_data()
    for k, v in dfs.items():
        print(f"  {k:<25s} {v.shape[0]:>8d} rows × {v.shape[1]:>3d} cols")

    print("\nStep 2/7: 缺失值处理...")
    dfs = handle_missing_values(dfs)

    print("Step 3/7: 异常值清洗...")
    dfs = clean_outliers(dfs)

    print("Step 4/7: 构建分析宽表...")
    wide = create_wide_table(dfs)
    print(f"  宽表形状: {wide.shape}")

    print("Step 5/7: 订单级汇总...")
    order_summary = create_order_summary(wide)
    print(f"  订单数: {len(order_summary)}")

    print("Step 6/7: 商品/卖家/品类汇总...")
    product_summary = create_product_summary(wide, dfs)
    seller_summary = create_seller_summary(wide)
    category_summary = create_category_summary(wide)
    print(f"  商品数: {len(product_summary)}")
    print(f"  卖家数: {len(seller_summary)}")
    print(f"  品类数: {len(category_summary)}")

    print("Step 7/7: RFM 客户分群...")
    customer_rfm = create_customer_rfm(wide)
    print(f"  客户数: {len(customer_rfm)}")
    print(f"  客户分层分布:\n{customer_rfm['segment'].value_counts().to_string()}")

    print("\n" + "=" * 60)
    print("预处理完成！")

    return {
        "raw": dfs,
        "wide": wide,
        "order_summary": order_summary,
        "product_summary": product_summary,
        "seller_summary": seller_summary,
        "category_summary": category_summary,
        "customer_rfm": customer_rfm,
    }


# ============================================================
# 运行入口
# ============================================================
if __name__ == "__main__":
    # 设置显示选项
    pd.set_option("display.max_columns", 100)
    pd.set_option("display.width", 200)
    pd.set_option("display.float_format", lambda x: f"{x:.2f}")

    result = preprocess()

    # ---- 导入 MySQL ----
    print("=" * 60)
    print("导入数据到 MySQL (systemstudent)...")
    print("=" * 60)
    import_to_mysql(result)
