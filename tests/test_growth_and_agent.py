"""
tests/test_growth_and_agent.py
验证单位经济模型（50美元关税阶梯突变）与 AI Research Agent 工具调用闭环
"""

import pytest
from agent.research_agent import run_research_agent
from growth_engine.unit_economics import UnitEconomicsInput, calculate_unit_economics


def test_remessa_conforme_50_usd_tax_cliff():
    """验证 CIF 跨越 50 美元阈值时，税费出现符合政策的阶梯跳升"""
    # 汇率 5.0 方便心算：R$ 240 = $48 (<= $50), R$ 260 = $52 (> $50)
    low_inp = UnitEconomicsInput("bluetooth_earphones", "cross_border_b2c", retail_price_brl=240.0, usd_to_brl=5.0)
    high_inp = UnitEconomicsInput("bluetooth_earphones", "cross_border_b2c", retail_price_brl=260.0, usd_to_brl=5.0)

    res_low = calculate_unit_economics(low_inp)
    res_high = calculate_unit_economics(high_inp)

    assert "≤ $50" in res_low["tax_tier_note"]
    assert "> $50" in res_high["tax_tier_note"]
    assert res_high["cost_breakdown_brl"]["Import_Tax_关税及ICMS"] > res_low["cost_breakdown_brl"]["Import_Tax_关税及ICMS"]


def test_research_agent_end_to_end():
    """验证 AI Research Agent 完整调用 4 个确定性工具并返回结构化报告"""
    out = run_research_agent("智能手表在巴西的市场机会和LGPD合规要求是什么？")
    assert out["resolved_category"] == "smartwatches"
    assert len(out["tool_traces"]) == 4
    assert "NCM 85176272" in out["report_markdown"]