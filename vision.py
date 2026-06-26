"""
Olist 巴西电商数据可视化
========================
三张核心图表：
  1. 用户活跃时段分布 — 工作日 vs 周末 × 24 小时热力图
  2. 复购率趋势 — 月度复购率 + 新客数的双轴折线图
  3. 品类销售额排行 — 水平条形图 Top 15
"""

import os
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import matplotlib.dates as mdates
import seaborn as sns
from sqlalchemy import create_engine

from config import MYSQL_CONFIG

# ============================================================
# 0. 全局配置
# ============================================================

# 中文渲染
CHINESE_FONT = "Microsoft YaHei"
plt.rcParams["font.sans-serif"] = [CHINESE_FONT, "SimHei", "SimSun", "Noto Sans SC"]
plt.rcParams["axes.unicode_minus"] = False
sns.set_style("whitegrid")
sns.set_palette("Set2")

# 输出路径
OUTPUT_DIR = "output_charts"

# 配色
COLORS = {
    "primary":   "#3B82F6",
    "secondary": "#10B981",
    "accent":    "#F59E0B",
    "danger":    "#EF4444",
    "purple":    "#8B5CF6",
    "dark":      "#1E293B",
}

os.makedirs(OUTPUT_DIR, exist_ok=True)


def _get_engine():
    """延迟创建数据库连接（仅在实际查询时调用）"""
    return create_engine(
        f"mysql+pymysql://{MYSQL_CONFIG['user']}:{MYSQL_CONFIG['password']}"
        f"@{MYSQL_CONFIG['host']}:{MYSQL_CONFIG['port']}/{MYSQL_CONFIG['database']}"
        f"?charset={MYSQL_CONFIG['charset']}"
    )


# ============================================================
# 图表 1：用户活跃时段分布（工作日 vs 周末 × 每小时）
# ============================================================

def plot_active_heatmap():
    """
    从 orders 表按 HOUR × 周类型统计订单数，绘制热力图。
    """
    query = """
    SELECT
        HOUR(order_purchase_timestamp) AS h,
        CASE WHEN DAYOFWEEK(order_purchase_timestamp) IN (1, 7)
             THEN 'Weekend' ELSE 'Weekday' END AS day_type,
        COUNT(*) AS order_cnt
    FROM olist_orders
    WHERE order_status = 'delivered'
    GROUP BY 1, 2
    ORDER BY 1, 2
    """
    df = pd.read_sql(query, _get_engine())

    # 透视成 2行×24列
    matrix = df.pivot(index="day_type", columns="h", values="order_cnt")
    # 确保列齐
    matrix = matrix.reindex(columns=range(24), fill_value=0)
    matrix = matrix.reindex(["Weekday", "Weekend"])

    # 画图
    fig, ax = plt.subplots(figsize=(16, 4.5))

    sns.heatmap(
        matrix,
        annot=True,
        fmt="d",
        cmap="YlOrRd",
        linewidths=0.5,
        linecolor="white",
        cbar_kws={"label": "Order Count"},
        ax=ax,
        annot_kws={"size": 9},
    )

    ax.set_title("User Activity by Hour & Day Type", fontsize=16, fontweight="bold", pad=16)
    ax.set_xlabel("Hour of Day", fontsize=12)
    ax.set_ylabel("")
    ax.set_yticklabels(["Weekday", "Weekend"], rotation=0)

    fig.tight_layout()
    path = os.path.join(OUTPUT_DIR, "chart1_active_heatmap.png")
    fig.savefig(path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  [OK] chart1_active_heatmap.png")
    return path


# ============================================================
# 图表 2：复购率趋势（双轴：复购率折线 + 新客数柱状图）
# ============================================================

def plot_repurchase_trend():
    """
    从 analysis_monthly_repurchase_rate 读取数据，
    绘制复购率趋势 + 月度新客/复购用户堆叠柱状图。
    """
    query = """
    SELECT `year_month`, `total_users`, `new_users`,
           `repurchase_users`, `repurchase_rate_pct`
    FROM analysis_monthly_repurchase_rate
    ORDER BY `year_month`
    """
    df = pd.read_sql(query, _get_engine())
    df["ym"] = pd.to_datetime(df["year_month"] + "-01")
    df = df[df["ym"] >= "2017-01-01"]  # 过滤掉 2016 年零星数据

    # 双面板：上方折线（复购率），下方堆叠柱状图（用户构成）
    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(16, 8),
        gridspec_kw={"height_ratios": [1, 1.2]},
        sharex=True
    )

    # ---------- 上：复购率折线 ----------
    ax1.plot(
        df["ym"], df["repurchase_rate_pct"],
        color=COLORS["primary"], marker="o", linewidth=2.5,
        markersize=6, markerfacecolor="white", markeredgewidth=2,
        label="Repurchase Rate (%)"
    )
    ax1.fill_between(
        df["ym"], df["repurchase_rate_pct"],
        alpha=0.12, color=COLORS["primary"]
    )

    # 标注首尾 & 峰值
    max_idx = df["repurchase_rate_pct"].idxmax()
    ax1.annotate(
        f"{df.loc[max_idx, 'repurchase_rate_pct']:.2f}%",
        xy=(df.loc[max_idx, "ym"], df.loc[max_idx, "repurchase_rate_pct"]),
        xytext=(0, 12), textcoords="offset points",
        fontsize=10, fontweight="bold", color=COLORS["primary"],
        ha="center",
        arrowprops=dict(arrowstyle="->", color=COLORS["primary"], lw=1.2)
    )

    ax1.set_ylabel("Repurchase Rate (%)", fontsize=12)
    ax1.set_title("Monthly Repurchase Rate Trend", fontsize=16, fontweight="bold", pad=12)
    ax1.legend(loc="upper left", fontsize=10)
    ax1.set_ylim(0, df["repurchase_rate_pct"].max() * 1.35)
    ax1.grid(axis="y", alpha=0.4)

    # ---------- 下：新客 vs 复购 堆叠柱状图 ----------
    ax2.bar(
        df["ym"], df["new_users"],
        color=COLORS["secondary"], label="New Users", width=20,
        alpha=0.85
    )
    ax2.bar(
        df["ym"], df["repurchase_users"],
        bottom=df["new_users"], color=COLORS["accent"],
        label="Repurchase Users", width=20, alpha=0.85
    )

    ax2.set_xlabel("Month", fontsize=12)
    ax2.set_ylabel("User Count", fontsize=12)
    ax2.legend(loc="upper left", fontsize=10)
    ax2.grid(axis="y", alpha=0.4)

    # X 轴格式化
    ax2.xaxis.set_major_locator(mdates.MonthLocator())
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    plt.setp(ax2.xaxis.get_majorticklabels(), rotation=45, ha="right")

    fig.tight_layout()
    path = os.path.join(OUTPUT_DIR, "chart2_repurchase_trend.png")
    fig.savefig(path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  [OK] chart2_repurchase_trend.png")
    return path


# ============================================================
# 图表 3：品类销售额排行 Top 15
# ============================================================

def plot_category_ranking():
    """
    从 analysis_category_full_ranking 读取全部品类，
    绘制横向条形图排名。
    """
    query = """
    SELECT `category`, `total_revenue`, `order_count`,
           `items_sold`, `avg_price`, `avg_review_score`,
           `revenue_rank`
    FROM analysis_category_full_ranking
    ORDER BY `total_revenue` DESC
    """
    df = pd.read_sql(query, _get_engine())

    # Top 15 用于主图
    top15 = df.head(15).iloc[::-1]  # 反转以自下而上绘图

    fig, ax = plt.subplots(figsize=(14, 7))

    # 颜色渐变（按销售额比例）
    norm = plt.Normalize(top15["total_revenue"].min(), top15["total_revenue"].max())
    colors = plt.cm.RdYlGn(norm(top15["total_revenue"].values))

    bars = ax.barh(top15["category"], top15["total_revenue"], color=colors, edgecolor="white", linewidth=0.6)

    # 数值标签
    for bar, val in zip(bars, top15["total_revenue"]):
        ax.text(
            bar.get_width() + 8000, bar.get_y() + bar.get_height() / 2,
            f"¥{val:,.0f}",
            va="center", fontsize=9.5, fontweight="bold", color=COLORS["dark"]
        )

    # 右侧标注均价
    ax2_top = ax.twiny()
    ax2_top.set_xlim(ax.get_xlim())
    # 只在特定位置显示均价
    for i, (_, row) in enumerate(top15.iterrows()):
        ax.text(
            ax.get_xlim()[1] * 0.97, i,
            f"Avg ¥{row['avg_price']:.0f}",
            va="center", ha="right", fontsize=8, color="#64748B", style="italic"
        )

    ax.set_xlabel("Total Revenue (BRL)", fontsize=12)
    ax.set_title("Top 15 Product Categories by Revenue", fontsize=16, fontweight="bold", pad=12)
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"¥{x/1000:,.0f}K"))

    fig.tight_layout()
    path = os.path.join(OUTPUT_DIR, "chart3_category_ranking.png")
    fig.savefig(path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  [OK] chart3_category_ranking.png")
    return path


# ============================================================
# Bonus：组合仪表盘（三图合一）
# ============================================================

def plot_dashboard():
    """
    将三张图组合成一张仪表盘大图。
    """
    import matplotlib.gridspec as gridspec

    fig = plt.figure(figsize=(22, 14))
    gs = gridspec.GridSpec(2, 2, figure=fig, hspace=0.35, wspace=0.28,
                           height_ratios=[1, 1.1])

    # ---- 左上：活跃热力图 (简化版) ----
    ax1 = fig.add_subplot(gs[0, :])  # 横跨两列

    query = """
    SELECT
        HOUR(order_purchase_timestamp) AS h,
        CASE WHEN DAYOFWEEK(order_purchase_timestamp) IN (1, 7)
             THEN 'Weekend' ELSE 'Weekday' END AS day_type,
        COUNT(*) AS order_cnt
    FROM olist_orders
    WHERE order_status = 'delivered'
    GROUP BY 1, 2
    """
    df_heat = pd.read_sql(query, _get_engine())
    matrix = df_heat.pivot(index="day_type", columns="h", values="order_cnt")
    matrix = matrix.reindex(columns=range(24), fill_value=0).reindex(["Weekday", "Weekend"])

    sns.heatmap(
        matrix, annot=True, fmt="d", cmap="YlOrRd",
        linewidths=0.4, linecolor="white",
        cbar_kws={"label": "Orders", "shrink": 0.92},
        ax=ax1, annot_kws={"size": 8.5}
    )
    ax1.set_title("A. User Activity by Hour & Day Type", fontsize=15, fontweight="bold", loc="left")
    ax1.set_xlabel("Hour of Day")
    ax1.set_yticklabels(["Weekday", "Weekend"], rotation=0)

    # ---- 左下：复购率趋势 ----
    ax2 = fig.add_subplot(gs[1, 0])

    query2 = """
    SELECT `year_month`, `new_users`, `repurchase_users`, `repurchase_rate_pct`
    FROM analysis_monthly_repurchase_rate
    ORDER BY `year_month`
    """
    df_rep = pd.read_sql(query2, _get_engine())
    df_rep["ym"] = pd.to_datetime(df_rep["year_month"] + "-01")
    df_rep = df_rep[df_rep["ym"] >= "2017-01-01"]

    ax2_twin = ax2.twinx()
    ax2.fill_between(df_rep["ym"], df_rep["repurchase_rate_pct"],
                     alpha=0.2, color=COLORS["primary"])
    ax2.plot(df_rep["ym"], df_rep["repurchase_rate_pct"],
             color=COLORS["primary"], marker="o", linewidth=2, markersize=5,
             markerfacecolor="white", markeredgewidth=1.5)

    ax2_twin.bar(df_rep["ym"], df_rep["new_users"],
                 color=COLORS["secondary"], alpha=0.5, width=18)
    ax2_twin.bar(df_rep["ym"], df_rep["repurchase_users"],
                 bottom=df_rep["new_users"], color=COLORS["accent"],
                 alpha=0.5, width=18, label="Repurchase")

    ax2.set_title("B. Repurchase Rate & User Mix", fontsize=15, fontweight="bold", loc="left")
    ax2.set_ylabel("Repurchase Rate (%)", color=COLORS["primary"])
    ax2_twin.set_ylabel("User Count")
    ax2.tick_params(axis="y", colors=COLORS["primary"])

    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    plt.setp(ax2.xaxis.get_majorticklabels(), rotation=45, ha="right")

    # ---- 右下：品类排行 ----
    ax3 = fig.add_subplot(gs[1, 1])

    query3 = """
    SELECT `category`, `total_revenue`, `avg_price`
    FROM analysis_category_full_ranking
    ORDER BY `total_revenue` DESC
    LIMIT 15
    """
    df_cat = pd.read_sql(query3, _get_engine()).iloc[::-1]

    norm = plt.Normalize(df_cat["total_revenue"].min(), df_cat["total_revenue"].max())
    colors = plt.cm.RdYlGn(norm(df_cat["total_revenue"].values))
    ax3.barh(df_cat["category"], df_cat["total_revenue"],
             color=colors, edgecolor="white", linewidth=0.5)

    for i, (_, row) in enumerate(df_cat.iterrows()):
        ax3.text(row["total_revenue"] + 6000, i,
                 f"¥{row['total_revenue']:,.0f}  (avg ¥{row['avg_price']:.0f})",
                 va="center", fontsize=8.2, color=COLORS["dark"])

    ax3.set_title("C. Top 15 Categories by Revenue", fontsize=15, fontweight="bold", loc="left")
    ax3.set_xlabel("Total Revenue (BRL)")
    ax3.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"¥{x/1000:.0f}K"))

    # 总标题
    fig.suptitle("Olist E-commerce Data Analysis Dashboard",
                 fontsize=20, fontweight="bold", y=0.985)
    fig.text(0.5, 0.01, "Data: Olist Brazilian E-commerce (2016.09–2018.10)  |  "
             "Charts generated with Matplotlib + Seaborn",
             ha="center", fontsize=10, color="#94A3B8", style="italic")

    path = os.path.join(OUTPUT_DIR, "chart_dashboard.png")
    fig.savefig(path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  [OK] chart_dashboard.png")
    return path


# ============================================================
# 主入口
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("Olist 电商数据可视化")
    print("=" * 60)

    print("\n[1/4] 用户活跃时段热力图...")
    plot_active_heatmap()

    print("[2/4] 复购率趋势图...")
    plot_repurchase_trend()

    print("[3/4] 品类销售额排行...")
    plot_category_ranking()

    print("[4/4] 组合仪表盘...")
    plot_dashboard()

    print(f"\n全部图表已保存至: {OUTPUT_DIR}/")
    print("  - chart1_active_heatmap.png")
    print("  - chart2_repurchase_trend.png")
    print("  - chart3_category_ranking.png")
    print("  - chart_dashboard.png")
