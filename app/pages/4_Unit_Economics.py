"""
app/pages/4_Unit_Economics.py
Page 4: Unit Economics - 巴西跨境定价、50美元关税悬崖与净利润敏感性模拟器
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
import plotly.express as px
import pandas as pd
from growth_engine.unit_economics import (
    UnitEconomicsInput,
    calculate_unit_economics,
    simulate_price_sensitivity,
)

st.set_page_config(page_title="Unit Economics | Brazil Intel", page_icon="💰", layout="wide")

st.title("💰 巴西跨境电商单位经济模型 (UE) 与税务模拟器")
st.markdown(
    "精确模拟 **Remessa Conforme 50 美元关税阶梯** 与 **一般贸易本地仓备货** 下的单件成本结构、净利润及保本售价。"
)

col_p1, col_p2, col_p3 = st.columns(3)
with col_p1:
    cat_id = st.selectbox(
        "目标品类",
        options=["bluetooth_earphones", "smartwatches", "wireless_routers"],
        format_func=lambda x: {"bluetooth_earphones": "蓝牙耳机", "smartwatches": "智能手表", "wireless_routers": "无线路由器"}[x],
    )
    mode = st.selectbox(
        "物流与清关模式",
        options=["cross_border_b2c", "local_fulfillment"],
        format_func=lambda x: {"cross_border_b2c": "跨境直邮小包 (Remessa Conforme)", "local_fulfillment": "一般贸易备货本地仓 (Local Full)"}[x],
    )

with col_p2:
    retail_brl = st.number_input("巴西终端含税零售价 (BRL)", min_value=20.0, max_value=3000.0, value=149.0, step=10.0)
    usd_brl = st.number_input("USD/BRL 汇率", min_value=3.0, max_value=10.0, value=5.75, step=0.05)
    cogs_usd = st.number_input("中国出厂采购成本 COGS (USD)", min_value=1.0, max_value=500.0, value=7.5, step=0.5)

with col_p3:
    ship_usd = st.number_input("国际头程物流及保费 (USD)", min_value=0.5, max_value=100.0, value=3.2, step=0.5)
    comm_rate = st.slider("平台佣金率 (%)", min_value=5, max_value=25, value=16) / 100.0
    ret_rate = st.slider("CDC 7天无理由退货损耗预提 (%)", min_value=0, max_value=20, value=6) / 100.0

inp = UnitEconomicsInput(
    category_id=cat_id,
    fulfillment_mode=mode,
    retail_price_brl=retail_brl,
    usd_to_brl=usd_brl,
    cogs_usd=cogs_usd,
    intl_shipping_usd=ship_usd,
    platform_commission_rate=comm_rate,
    return_loss_rate=ret_rate,
)
res = calculate_unit_economics(inp)

st.divider()

# 核心财务指标卡片
m1, m2, m3, m4 = st.columns(4)
m1.metric("终端售价折合美元", f"${res['retail_price_usd']:.2f} USD", res["tax_tier_note"].split("(")[0])
m2.metric("单件进口关税 + ICMS", f"R$ {res['cost_breakdown_brl']['Import_Tax_关税及ICMS']:.2f}")
m3.metric("单件净利润", f"R$ {res['net_profit_brl']:.2f}", f"${res['net_profit_usd']:.2f} USD")
m4.metric("净利润率 (Net Margin)", f"{res['net_margin_pct']:.2f}%", f"ROI: {res['roi_pct']:.1f}%")

st.info(f"**商业可行性评估**：{res['viability_assessment']} | 当前适用税制：`{res['tax_tier_note']}`")

st.divider()

# 左右分栏：成本结构拆解 + 50美元关税悬崖敏感性曲线
c_left, c_right = st.columns(2)

with c_left:
    st.subheader("1. 单件成本结构拆解 (BRL)")
    df_cost = pd.DataFrame(
        [{"成本项": k, "金额(BRL)": v} for k, v in res["cost_breakdown_brl"].items() if v > 0]
    )
    fig_pie = px.pie(df_cost, names="成本项", values="金额(BRL)", hole=0.4, title="单件成本构成占比")
    st.plotly_chart(fig_pie, use_container_width=True)

with c_right:
    st.subheader("2. 定价敏感性与 $50 关税悬崖模拟")
    # 生成从 80 BRL 到 420 BRL 的价格测试序列
    test_prices = [float(p) for p in range(80, 440, 20)]
    df_sens = simulate_price_sensitivity(inp, test_prices)
    fig_sens = px.line(
        df_sens,
        x="零售价(BRL)",
        y="净利润率(%)",
        markers=True,
        title="不同零售定价下的净利润率走势 (观察 CIF=$50 跳税点)",
    )
    fig_sens.add_hline(y=0, line_dash="dash", line_color="red")
    # 标注 50 美元对应的雷亚尔价格线
    cliff_brl = 50.0 * usd_brl
    fig_sens.add_vline(x=cliff_brl, line_dash="dot", line_color="orange", annotation_text=f"$50 税阶分界线 (R${cliff_brl:.0f})")
    st.plotly_chart(fig_sens, use_container_width=True)