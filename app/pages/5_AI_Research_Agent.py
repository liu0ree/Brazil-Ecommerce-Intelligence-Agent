"""
app/pages/5_AI_Research_Agent.py
Page 5: AI Research Agent - 带确定性工具调用轨迹的巴西跨境研究助手
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
from agent.research_agent import run_research_agent

st.set_page_config(page_title="AI Research Agent | Brazil Intel", page_icon="🤖", layout="wide")

st.title("🤖 Brazil E-commerce Intelligence Research Agent")
st.markdown(
    "输入您的商业研究问题，系统将自动调度 **DuckDB 市场计算引擎、法规 RAG 检索器与单位经济测算模型**，"
    "生成可溯源、零数字幻觉的结构化投研回答。"
)

# 快捷预设问题按钮
st.markdown("**快捷投研问题示例（点击一键提问）：**")
q_col1, q_col2, q_col3 = st.columns(3)
preset_q = None
if q_col1.button("🎧 蓝牙耳机进入巴西的市场机会与税费利润如何？"):
    preset_q = "蓝牙耳机通过跨境直邮小包进入巴西的市场机会、ANATEL合规要求与利润率如何？"
if q_col2.button("⌚ 智能手表高增长背后的 LGPD 数据合规风险是什么？"):
    preset_q = "分析智能手表在巴西的增长趋势，以及一般贸易本地仓模式下的 LGPD 数据隐私与认证合规要求。"
if q_col3.button("📡 为什么无线路由器成品出口在下滑？有什么准入壁垒？"):
    preset_q = "分析无线路由器中国出口下滑的原因，以及 ANATEL 网络安全强制规范与海外仓备货成本。"

user_input = st.text_input(
    "或输入自定义研究问题：",
    value=preset_q if preset_q else "",
    placeholder="例如：对比智能手表与蓝牙耳机的巴西市场机会及 50 美元关税影响...",
)

if st.button("🚀 生成可溯源投研报告", type="primary") or preset_q:
    query_to_run = preset_q if preset_q else user_input
    if not query_to_run.strip():
        st.warning("请输入研究问题或点击上方快捷示例按钮。")
    else:
        with st.spinner("正在调度本地 DuckDB 市场引擎、法规检索器与单位经济模拟器..."):
            result = run_research_agent(query_to_run)

        st.divider()

        # 展示确定性工具调用链（核心工程亮点）
        with st.expander("🛠️ 查看底层确定性工具调用轨迹 (Deterministic Tool Execution Trace)", expanded=True):
            for idx, trace in enumerate(result["tool_traces"], 1):
                st.markdown(f"**Step {idx} — `{trace['tool_name']}`** ✅")
                st.caption(f"返回证据: {trace['key_output']}")

        st.divider()

        # 渲染最终投研报告
        st.markdown(result["report_markdown"])