"""
app/pages/1_Market_Trends.py
Page 2: Market Trends - 巴西进口趋势、中国供应份额与来源国集中度分析
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
import plotly.express as px
import pandas as pd
from market_engine.import_analysis import (
    get_category_comprehensive_metrics,
    get_hs6_macro_trends,
    get_supplier_concentration,
)

st.set_page_config(page_title="Market Trends | Brazil Intel", page_icon="📈", layout="wide")

st.title("📈 巴西进口需求趋势与供应来源国结构")
st.markdown("基于 **UN Comtrade 官方贸易统计** 的确定性指标计算与交叉分析。")

df_cat = get_category_comprehensive_metrics()
df_hs6 = get_hs6_macro_trends()

# 交互筛选器
col_f1, col_f2 = st.columns([2, 1])
with col_f1:
    selected_years = st.multiselect(
        "选择观察年份 (注：2025年8位NCM为部分月份累计口径)",
        options=sorted(df_cat["year"].unique().tolist()),
        default=[2022, 2023, 2024, 2025],
    )
with col_f2:
    conc_year = st.selectbox("来源国集中度分析基准年份", options=[2024, 2023, 2022], index=0)

df_filtered = df_cat[df_cat["year"].isin(selected_years)].copy()

st.divider()

# 图表 1 & 图表 2：8位 NCM 中国对巴西出口趋势对比
st.subheader("1. 三大目标品类：中国对巴西出口金额演变 (8位 NCM 精确口径)")
c1, c2 = st.columns(2)

with c1:
    fig_bar = px.bar(
        df_filtered,
        x="year",
        y="china_ncm8_fob_usd",
        color="category_name_cn",
        barmode="group",
        title="各年度中国对巴西出口额对比 (FOB USD)",
        labels={
            "year": "年份",
            "china_ncm8_fob_usd": "出口金额 (USD)",
            "category_name_cn": "商品品类",
        },
        text_auto=".2s",
    )
    fig_bar.update_xaxes(type="category")
    st.plotly_chart(fig_bar, use_container_width=True)

with c2:
    df_yoy = df_filtered.dropna(subset=["ncm8_china_yoy"]).copy()
    df_yoy["yoy_pct"] = df_yoy["ncm8_china_yoy"] * 100.0
    fig_line = px.line(
        df_yoy,
        x="year",
        y="yoy_pct",
        color="category_name_cn",
        markers=True,
        title="各品类中国出口同比增长率走势 (YoY %)",
        labels={
            "year": "年份",
            "yoy_pct": "同比增长率 (%)",
            "category_name_cn": "商品品类",
        },
    )
    fig_line.add_hline(y=0, line_dash="dash", line_color="gray")
    fig_line.update_xaxes(type="category")
    st.plotly_chart(fig_line, use_container_width=True)

st.divider()

# 第二部分：6位 HS 宏观大类来源国集中度分析
st.subheader(f"2. 巴西进口来源国集中度与 Top 5 供应国 ({conc_year} 年)")
tab1, tab2 = st.tabs(["🎧 耳机大类 (HS 851830)", "⌚📡 智能穿戴与无线路由大类 (HS 851762)"])

for tab, hs_code in zip([tab1, tab2], ["851830", "851762"]):
    with tab:
        conc = get_supplier_concentration(hs_code, conc_year)
        if "error" in conc:
            st.warning(conc["error"])
        else:
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("巴西全球总进口额", f"${conc['total_world_fob_usd']/1e6:,.2f}M")
            m2.metric("CR3 (前3大来源国份额)", f"{conc['cr3_pct']}%")
            m3.metric("CR5 (前5大来源国份额)", f"{conc['cr5_pct']}%")
            m4.metric("HHI 集中度指数 (0-10000)", f"{conc['hhi_10000']}")

            df_top5 = pd.DataFrame(conc["top5_suppliers"])
            fig_pie = px.bar(
                df_top5,
                x="share_pct",
                y="country",
                orientation="h",
                title=f"HS {hs_code} 前五大进口来源国市场份额 (%)",
                labels={"share_pct": "占巴西进口总额比例 (%)", "country": "来源国家/地区"},
                text="share_pct",
            )
            fig_pie.update_layout(yaxis={"categoryorder": "total ascending"})
            st.plotly_chart(fig_pie, use_container_width=True)

st.divider()

# 第三部分：明细数据表与 CSV 导出
st.subheader("3. 底层计算数据明细与导出")
st.dataframe(df_filtered, use_container_width=True, hide_index=True)

csv_bytes = df_filtered.to_csv(index=False).encode("utf-8-sig")
st.download_button(
    label="📥 导出当前筛选数据 (CSV)",
    data=csv_bytes,
    file_name="brazil_import_trends_filtered.csv",
    mime="text/csv",
)