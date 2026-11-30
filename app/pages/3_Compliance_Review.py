"""
app/pages/3_Compliance_Review.py
Page 3: Compliance Review - 巴西跨境电商法规知识库检索与合规预审工作台
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
import pandas as pd
from rag_engine.compliance_checker import (
    CATEGORY_LABELS,
    MODE_LABELS,
    generate_compliance_assessment,
)

st.set_page_config(page_title="Compliance Review | Brazil Intel", page_icon="🛡️", layout="wide")

st.title("🛡️ 巴西跨境电商法规知识库与合规预审系统")
st.markdown(
    "基于 **ANATEL、ANPD (LGPD)、Receita Federal (Remessa Conforme / Siscomex) 与 SENACON (CDC)** 官方监管框架，"
    "为不同品类与履约路径生成带官方文号溯源的合规尽调清单。"
)

# 筛选与检索控制区
col1, col2 = st.columns(2)
with col1:
    selected_cat = st.selectbox(
        "1. 选择目标出口商品品类",
        options=list(CATEGORY_LABELS.keys()),
        format_func=lambda x: CATEGORY_LABELS[x],
    )
with col2:
    selected_mode = st.selectbox(
        "2. 选择业务进入与物流履约模式",
        options=list(MODE_LABELS.keys()),
        format_func=lambda x: MODE_LABELS[x],
    )

custom_q = st.text_input(
    "3. 输入具体合规关注点或关键词（可选，支持中/英/葡关键词排序）",
    placeholder="例如：ANATEL 认证、50美元关税、锂电池、健康数据隐私、7天退货...",
)

report = generate_compliance_assessment(selected_cat, selected_mode, custom_q)

st.divider()

# 顶部合规概览卡片
m1, m2, m3 = st.columns([2, 1, 1.5])
m1.metric("综合准入合规门槛", report["compliance_risk_tier"].split("(")[0].strip(), report["compliance_risk_tier"])
m2.metric("适用核心监管法规数", f"{report['matched_regulation_count']} 项")
m3.metric("涉及巴西监管机构", " / ".join(report["authorities_involved"]))

st.divider()

# 左右分栏：左侧待办尽调清单，右侧官方条文原文依据与边界
left_col, right_col = st.columns([1.1, 1.2])

with left_col:
    st.subheader("✅ 落地执行前合规核查清单 (Actionable Checklist)")
    df_check = pd.DataFrame(report["consolidated_checklist"])
    if not df_check.empty:
        st.dataframe(
            df_check[["authority", "regulation_code", "action_item"]].rename(
                columns={
                    "authority": "监管机构",
                    "regulation_code": "依据法规文号",
                    "action_item": "前置核查与执行动作",
                }
            ),
            use_container_width=True,
            hide_index=True,
        )
        csv_data = df_check.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            label="📥 导出合规核查清单 (CSV)",
            data=csv_data,
            file_name=f"compliance_checklist_{selected_cat}_{selected_mode}.csv",
            mime="text/csv",
        )

with right_col:
    st.subheader("📜 匹配官方监管条文与适用边界 (Evidence & Citations)")
    for reg in report["matched_regulations"]:
        with st.expander(f"[{reg['regulation_code']}] {reg['title']}", expanded=True):
            st.markdown(f"- **发布机构**: {reg['authority']}")
            st.markdown(f"- **生效日期与状态**: `{reg['effective_date']}` | `{reg['version_status']}`")
            st.markdown(f"- **核心监管要求**: {reg['summary_cn']}")
            st.info(f"**适用边界说明**: {reg['boundary_note']}")
            st.markdown(f"🔗 [官方监管门户参考链接]({reg['official_url']})")

st.divider()
st.warning(report["disclaimer"])