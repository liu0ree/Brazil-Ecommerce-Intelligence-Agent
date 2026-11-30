"""
app/pages/2_Opportunity_Comparison.py
Page 5: Opportunity Comparison - 可解释市场机会评分 (MOS) 与权重敏感性分析
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
import plotly.graph_objects as go
import pandas as pd
from market_engine.opportunity_score import compute_market_opportunity_scores

st.set_page_config(page_title="Opportunity Comparison | Brazil Intel", page_icon="⚖️", layout="wide")

st.title("⚖️ 三大品类市场机会评分与权重敏感性模拟")
st.markdown(
    "调整下方各维度权重，观察不同战略偏好（如“规模优先型” vs “高增长优先型”）下三大品类的综合得分与优先级变化。"
)

# 权重交互滑块
with st.expander("🎛️ 自定义评分权重设置 (默认: S=0.30, G=0.30, C=0.25, K=0.15)", expanded=True):
    w_col1, w_col2, w_col3, w_col4 = st.columns(4)
    with w_col1:
        w_s = st.slider("S: 市场需求规模权重", min_value=0.0, max_value=1.0, value=0.30, step=0.05)
    with w_col2:
        w_g = st.slider("G: 市场增长动能权重", min_value=0.0, max_value=1.0, value=0.30, step=0.05)
    with w_col3:
        w_c = st.slider("C: 中国供应优势权重", min_value=0.0, max_value=1.0, value=0.25, step=0.05)
    with w_col4:
        w_k = st.slider("K: 竞争吸引力权重 (当前缺失)", min_value=0.0, max_value=1.0, value=0.15, step=0.05)

    total_w = w_s + w_g + w_c + w_k
    if total_w == 0:
        st.error("权重总和不能为 0，请至少为一个维度分配权重。")
        st.stop()

    st.caption(
        f"当前设定总权重 = {total_w:.2f}。由于电商竞争维度 (K) 暂缺，系统自动基于可用维度 (S, G, C) 进行比例重归一化，严禁编造缺失值。"
    )

custom_weights = {"S": w_s, "G": w_g, "C": w_c, "K": w_k}
df_mos = compute_market_opportunity_scores(weights=custom_weights)

st.divider()

# 左右分栏：雷达图 + 详细拆解表
left_col, right_col = st.columns([1, 1.2])

with left_col:
    st.subheader("多维度能力雷达图 (0-100 基准锚定得分)")
    fig_radar = go.Figure()
    categories_radar = ["需求规模 (S)", "增长动能 (G)", "中国供应优势 (C)"]

    for _, row in df_mos.iterrows():
        vals = [row["score_S_scale"], row["score_G_growth"], row["score_C_china_adv"]]
        fig_radar.add_trace(
            go.Scatterpolar(
                r=vals + [vals[0]],
                theta=categories_radar + [categories_radar[0]],
                fill="toself",
                name=f"#{row['rank']} {row['category_name_cn']} ({row['mos_normalized_score']}分)",
            )
        )

    fig_radar.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
        showlegend=True,
        height=420,
    )
    st.plotly_chart(fig_radar, use_container_width=True)

with right_col:
    st.subheader("各维度得分与合规壁垒对照")
    for _, row in df_mos.iterrows():
        with st.container(border=True):
            c_title, c_score = st.columns([3, 1])
            c_title.markdown(f"### #{row['rank']} {row['category_name_cn']} (`NCM {row['ncm_code']}`)")
            c_score.metric("MOS 综合分", f"{row['mos_normalized_score']}")

            st.markdown(
                f"- **分项得分**：规模 `S = {row['score_S_scale']}` | 增长 `G = {row['score_G_growth']}` | 中国优势 `C = {row['score_C_china_adv']}` | 竞争 `K = 暂缺`"
            )
            st.markdown(
                f"- **合规复杂度（独立评估）**：`{row['compliance_complexity']}` — {row['key_regulators']}"
            )
            st.caption(f"数据置信度: {row['confidence_level']}")