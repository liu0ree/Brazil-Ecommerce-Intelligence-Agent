"""
app/Home.py
Brazil E-commerce Intelligence Agent - 主入口与市场研究总览 (Page 1: Overview)
"""

import sys
from pathlib import Path

# 确保项目根目录在 sys.path 中，方便直接导入 market_engine 与 database 模块
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
import pandas as pd
from database.connection import init_database, DB_PATH
from market_engine.import_analysis import get_category_comprehensive_metrics, get_hs6_macro_trends
from market_engine.opportunity_score import compute_market_opportunity_scores

st.set_page_config(
    page_title="Brazil E-commerce Intelligence Agent",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# 如果数据库尚未初始化，自动构建
if not DB_PATH.exists():
    init_database()

# 侧边栏全局信息
with st.sidebar:
    st.title("🇧🇷 Brazil Intel Agent")
    st.caption("AI-powered Market Opportunity & Compliance Assessment")
    st.divider()
    st.markdown("**当前研究范围 (Phase 1-3 MVP)**")
    st.markdown("- **目标市场**: 巴西 (Brazil)")
    st.markdown("- **目标品类**: 蓝牙耳机、智能手表、无线路由器")
    st.markdown("- **核心数据源**: UN Comtrade & Siscomex 官方贸易统计")
    st.divider()
    st.info("💡 **统计口径提示**：本系统展示的 FOB 金额为巴西官方海关进口需求代理指标，不等同于本地终端零售 GMV。")

# 主页面标题
st.title("巴西跨境电商市场机会与合规智能分析系统")
st.markdown("##### Brazil E-commerce Intelligence Agent — Executive Overview")

# 加载确定性引擎计算结果
df_mos = compute_market_opportunity_scores()
df_hs6 = get_hs6_macro_trends()
df_cat = get_category_comprehensive_metrics()

# 顶部核心指标卡片 (2024 完整年度基准)
st.subheader("1. 核心市场基准概览 (2024 完整年度)")
col1, col2, col3, col4 = st.columns(4)

top_cat = df_mos.iloc[0]
total_cn_2024 = df_mos["china_export_2024_usd"].sum()
hs6_2024_world = df_hs6[df_hs6["year"] == 2024]["world_fob_usd"].sum()

with col1:
    st.metric(
        label="首选推荐进入品类 (Rank #1)",
        value=top_cat["category_name_cn"],
        delta=f"MOS 评分: {top_cat['mos_normalized_score']} / 100",
    )
with col2:
    st.metric(
        label="三大品类中国对巴出口总额 (2024)",
        value=f"${total_cn_2024 / 1e6:,.2f}M",
        delta="8位 NCM 精确税目汇总",
    )
with col3:
    st.metric(
        label="相关 HS6 大类巴西全球总进口 (2024)",
        value=f"${hs6_2024_world / 1e9:,.2f}B",
        delta="HS 851830 + HS 851762",
    )
with col4:
    st.metric(
        label="当前模型数据覆盖率",
        value=f"{top_cat['data_coverage_pct']}%",
        delta="待接入电商竞争 K 维 (15%)",
        delta_color="off",
    )

st.divider()

# 第二部分：三大品类市场机会评估总表
st.subheader("2. 三大消费电子品类机会评估矩阵 (默认权重)")
st.markdown(
    "计算公式：`MOS = 0.30 × S (进口需求规模) + 0.30 × G (需求增长动能) + 0.25 × C (中国供应优势) + 0.15 × K (竞争吸引力)`"
)

display_cols = [
    "rank",
    "category_name_cn",
    "ncm_code",
    "china_export_2024_usd",
    "cagr_2022_2024_pct",
    "yoy_2024_pct",
    "hs6_china_share_pct",
    "mos_normalized_score",
    "compliance_complexity",
]
rename_cols = {
    "rank": "综合排名",
    "category_name_cn": "商品品类",
    "ncm_code": "巴西 NCM 编码",
    "china_export_2024_usd": "2024中国对巴出口(USD)",
    "cagr_2022_2024_pct": "22-24复合增速(%)",
    "yoy_2024_pct": "2024同比增长(%)",
    "hs6_china_share_pct": "所属大类中国份额(%)",
    "mos_normalized_score": "MOS归一化得分",
    "compliance_complexity": "合规复杂度(独立标签)",
}

df_show = df_mos[display_cols].rename(columns=rename_cols)
st.dataframe(
    df_show.style.format(
        {
            "2024中国对巴出口(USD)": "${:,.0f}",
            "22-24复合增速(%)": "{:+.2f}%",
            "2024同比增长(%)": "{:+.2f}%",
            "所属大类中国份额(%)": "{:.2f}%",
            "MOS归一化得分": "{:.2f}",
        }
    ),
    use_container_width=True,
    hide_index=True,
)

# 第三部分：数据来源与研究局限性声明
st.divider()
st.subheader("3. 数据溯源与统计口径声明 (Data Governance & Limitations)")
c_left, c_right = st.columns(2)
with c_left:
    st.markdown(
        """
        **已接入权威数据源（一级官方数据）**：
        - **商品分类映射**：巴西 Siscomex 官方 NCM 分类字典（人工审核锁定 `85183000`、`85176272`、`85176241`）。
        - **宏观与国别贸易**：联合国 UN Comtrade 官方数据库（覆盖 2022–2025 年度巴西进口统计）。
        """
    )
with c_right:
    st.markdown(
        """
        **当前版本数据边界与局限性**：
        - **口径差异**：`85183000` 同时包含有线与无线耳机；`85176272` 含少量低速蓝牙物联网收发模组。
        - **缺失维度处理**：目前尚未接入巴西本土电商平台（Mercado Livre 等）商品价格带与评价数据，因此 `K` 维未编造数值，系统已自动按可用权重（85%）重新归一化。
        """
    )