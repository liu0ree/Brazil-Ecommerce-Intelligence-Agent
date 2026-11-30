"""
tests/test_market_engine.py
验证 DuckDB 安全查询、核心外贸指标公式与 MOS 评分引擎的准确性与边界处理
"""

import numpy as np
import pytest
from database.connection import init_database, run_safe_select
from market_engine.import_analysis import (
    calculate_cagr,
    get_category_comprehensive_metrics,
    get_hs6_macro_trends,
    get_supplier_concentration,
)
from market_engine.opportunity_score import compute_market_opportunity_scores


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    init_database()


def test_sql_injection_and_write_protection():
    """验证只读查询接口拦截 DDL/DML 危险语句"""
    with pytest.raises(PermissionError):
        run_safe_select("DROP TABLE fact_import_hs6_annual;")
    with pytest.raises(PermissionError):
        run_safe_select("DELETE FROM dim_ncm_mapping;")


def test_cagr_formula():
    """验证 CAGR 复合年增长率计算精度"""
    # 100 -> 121 经过 2 年，CAGR 必须严格等于 10%
    res = calculate_cagr(100.0, 121.0, 2)
    assert res == pytest.approx(0.10, rel=1e-6)
    assert calculate_cagr(0.0, 100.0, 2) is None


def test_hs6_macro_trends_integrity():
    """验证 6 位 HS 宏观趋势数据完整性与份额合理性"""
    df = get_hs6_macro_trends()
    assert not df.empty
    assert (df["world_fob_usd"] > 0).all()
    # 中国份额必须在 0 到 1 之间
    valid_shares = df["china_share"].dropna()
    assert ((valid_shares >= 0.0) & (valid_shares <= 1.0)).all()


def test_supplier_concentration_bounds():
    """验证 CR3/CR5/HHI 数学边界"""
    res = get_supplier_concentration("851830", 2024)
    assert 0 <= res["cr3_pct"] <= res["cr5_pct"] <= 100.0
    assert 0 < res["hhi_10000"] <= 10000.0


def test_mos_scoring_missing_k_handling():
    """验证当电商竞争维度 K 缺失时，MOS 引擎不编造 K 值并正确重归一化"""
    df_mos = compute_market_opportunity_scores()
    assert len(df_mos) == 3
    # 确认 K 列全为空 (None/NaN)，未编造数据
    assert df_mos["score_K_competition"].isna().all()
    # 确认数据覆盖率为 85.0% (0.30 + 0.30 + 0.25)
    assert (df_mos["data_coverage_pct"] == 85.0).all()
    # 确认归一化总分在合理区间
    assert ((df_mos["mos_normalized_score"] >= 0) & (df_mos["mos_normalized_score"] <= 100)).all()