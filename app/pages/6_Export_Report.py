"""
app/pages/6_Export_Report.py
Page 6: Export Report - 完整商业分析与合规研究报告预览及一键下载
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
from market_engine.opportunity_score import compute_market_opportunity_scores
from report_generator.builder import generate_full_market_report, save_report_to_disk

st.set_page_config(page_title="Export Report | Brazil Intel", page_icon="📄", layout="wide")

st.title("📄 商业分析与合规研究报告自动生成中心")
st.markdown("一键汇总当前 DuckDB 数据库计算指标、MOS 排名、法规预审结论与单位经济测算，支持在线预览与文件导出。")

col_btn1, col_btn2, _ = st.columns([1.2, 1.2, 2])
report_md = generate_full_market_report()
df_mos = compute_market_opportunity_scores()

with col_btn1:
    st.download_button(
        label="📥 下载完整研究报告 (Markdown)",
        data=report_md.encode("utf-8"),
        file_name="Brazil_Ecommerce_Market_Compliance_Report.md",
        mime="text/markdown",
        type="primary",
    )

with col_btn2:
    st.download_button(
        label="📊 下载核心评分与指标表 (CSV)",
        data=df_mos.to_csv(index=False).encode("utf-8-sig"),
        file_name="Brazil_Category_MOS_Summary.csv",
        mime="text/csv",
    )

if st.button("💾 同步保存报告至本地 outputs/ 目录"):
    saved_path = save_report_to_disk()
    st.success(f"已成功归档至本地路径：`{saved_path}`")

st.divider()
st.subheader("📑 报告实时预览")
with st.container(border=True):
    st.markdown(report_md)