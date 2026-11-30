"""
growth_engine/unit_economics.py
功能：
巴西跨境电商单位经济模型 (Unit Economics) 与税务成本确定性测算引擎
严格依据巴西联邦税务局 (Receita Federal) Remessa Conforme 阶梯税制与一般贸易清关结构建模，
严禁 LLM 自行估算税费或利润率。
"""

from dataclasses import dataclass, asdict
import pandas as pd


@dataclass
class UnitEconomicsInput:
    category_id: str
    fulfillment_mode: str          # "cross_border_b2c" 或 "local_fulfillment"
    retail_price_brl: float        # 巴西终端含税售价 (BRL)
    usd_to_brl: float = 5.75       # 美元兑巴西雷亚尔汇率
    cogs_usd: float = 8.0          # 中国采购出厂成本 (USD)
    intl_shipping_usd: float = 3.5 # 国际头程物流及保险费 (USD)
    platform_commission_rate: float = 0.16  # 电商平台佣金率 (如 Mercado Livre 约 14%-17%)
    local_delivery_brl: float = 18.0        # 巴西本地尾程派送费 (BRL，仅本地仓模式)
    icms_tax_rate: float = 0.17             # 巴西州际流转税 ICMS (基础 17%，部分州 20%)
    b2b_composite_tax_rate: float = 0.42    # 一般贸易批量清关综合税负率 (II+IPI+PIS/COFINS+ICMS 估算)
    marketing_acos_rate: float = 0.08       # 站内广告投放占比 (ACOS)
    return_loss_rate: float = 0.06          # 退货及逆向物流损耗预提 (依据 CDC 7天无理由退货规则)


def calculate_unit_economics(inp: UnitEconomicsInput) -> dict:
    """
    确定性计算单件商品的税务成本、净收入、毛利与投资回报率 (ROI)
    """
    if inp.retail_price_brl <= 0 or inp.usd_to_brl <= 0:
        raise ValueError("终端售价与汇率必须大于 0")

    retail_price_usd = inp.retail_price_brl / inp.usd_to_brl
    cogs_brl = inp.cogs_usd * inp.usd_to_brl
    intl_shipping_brl = inp.intl_shipping_usd * inp.usd_to_brl

    # 1. 税务计算逻辑
    if inp.fulfillment_mode == "cross_border_b2c":
        # 跨境直邮小包 (Remessa Conforme)：计税基数为 CIF (商品声明价 + 国际运费)
        # 简化假设：申报价值等于终端未税商品价值（或按终端售价折算）
        cif_usd = retail_price_usd
        if cif_usd <= 50.0:
            # 50 美元以下档：20% 联邦进口税 (II) + ICMS
            import_duty_usd = cif_usd * 0.20
            tax_tier_note = "CIF ≤ $50 优惠档 (20% 联邦税 + ICMS)"
        else:
            # 超过 50 美元档：60% 联邦进口税 - 20 美元固定抵扣 + ICMS
            import_duty_usd = max(0.0, cif_usd * 0.60 - 20.0)
            tax_tier_note = "CIF > $50 高税档 (60% 联邦税减 $20 抵扣 + ICMS)"

        # 巴西 ICMS 采用价内税计算方式：ICMS = (CIF + II) / (1 - icms_rate) * icms_rate
        base_after_ii = cif_usd + import_duty_usd
        icms_usd = (base_after_ii / (1.0 - inp.icms_tax_rate)) * inp.icms_tax_rate
        total_tax_usd = import_duty_usd + icms_usd
        total_tax_brl = total_tax_usd * inp.usd_to_brl
        effective_local_delivery_brl = 0.0  # 直邮已含在国际小包运费中
    else:
        # 一般贸易批量备货本地仓 (Local Fulfillment)
        landed_cost_usd = inp.cogs_usd + inp.intl_shipping_usd
        total_tax_usd = landed_cost_usd * inp.b2b_composite_tax_rate
        total_tax_brl = total_tax_usd * inp.usd_to_brl
        effective_local_delivery_brl = inp.local_delivery_brl
        tax_tier_note = f"一般贸易批量清关复合税负 (按到岸成本 {inp.b2b_composite_tax_rate*100:.0f}% 估算)"

    # 2. 平台佣金、广告与售后损耗 (BRL)
    commission_brl = inp.retail_price_brl * inp.platform_commission_rate
    marketing_brl = inp.retail_price_brl * inp.marketing_acos_rate
    return_provision_brl = inp.retail_price_brl * inp.return_loss_rate

    # 3. 总成本与单件净利润
    total_cost_brl = (
        cogs_brl
        + intl_shipping_brl
        + total_tax_brl
        + effective_local_delivery_brl
        + commission_brl
        + marketing_brl
        + return_provision_brl
    )
    net_profit_brl = inp.retail_price_brl - total_cost_brl
    net_profit_usd = net_profit_brl / inp.usd_to_brl
    net_margin_pct = (net_profit_brl / inp.retail_price_brl) * 100.0
    roi_pct = (net_profit_brl / (cogs_brl + intl_shipping_brl)) * 100.0

    # 健康度评估标签
    if net_margin_pct >= 18.0:
        viability = "Healthy (利润健康，具备规模化投放空间)"
    elif net_margin_pct >= 5.0:
        viability = "Marginal (微利边缘，需严格控制退货率与广告ACOS)"
    else:
        viability = "Unprofitable (亏损风险，建议调整定价或切换履约模式)"

    return {
        "category_id": inp.category_id,
        "fulfillment_mode": inp.fulfillment_mode,
        "retail_price_brl": round(inp.retail_price_brl, 2),
        "retail_price_usd": round(retail_price_usd, 2),
        "tax_tier_note": tax_tier_note,
        "cost_breakdown_brl": {
            "COGS_采购成本": round(cogs_brl, 2),
            "Intl_Shipping_头程物流": round(intl_shipping_brl, 2),
            "Import_Tax_关税及ICMS": round(total_tax_brl, 2),
            "Local_Delivery_本地尾程": round(effective_local_delivery_brl, 2),
            "Platform_Fee_平台佣金": round(commission_brl, 2),
            "Marketing_广告投放": round(marketing_brl, 2),
            "Return_Provision_退货损耗预提": round(return_provision_brl, 2),
        },
        "total_cost_brl": round(total_cost_brl, 2),
        "net_profit_brl": round(net_profit_brl, 2),
        "net_profit_usd": round(net_profit_usd, 2),
        "net_margin_pct": round(net_margin_pct, 2),
        "roi_pct": round(roi_pct, 2),
        "viability_assessment": viability,
    }


def simulate_price_sensitivity(base_inp: UnitEconomicsInput, price_points_brl: list[float]) -> pd.DataFrame:
    """批量模拟不同终端定价下的净利润与税阶突变效应（观察 $50 关税悬崖）"""
    rows = []
    for p in price_points_brl:
        test_inp = UnitEconomicsInput(**{**asdict(base_inp), "retail_price_brl": p})
        res = calculate_unit_economics(test_inp)
        rows.append(
            {
                "零售价(BRL)": res["retail_price_brl"],
                "折合美元(USD)": res["retail_price_usd"],
                "税费成本(BRL)": res["cost_breakdown_brl"]["Import_Tax_关税及ICMS"],
                "单件净利润(BRL)": res["net_profit_brl"],
                "净利润率(%)": res["net_margin_pct"],
                "税制区间说明": res["tax_tier_note"],
            }
        )
    return pd.DataFrame(rows)