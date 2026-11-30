"""
tests/test_rag_engine.py
验证法规知识库结构完整性、元数据过滤精度与合规预审输出规范
"""

from rag_engine.compliance_checker import generate_compliance_assessment
from rag_engine.retriever import load_regulations, retrieve_regulations


def test_regulation_knowledge_base_schema():
    """验证所有法规条文均包含必须的溯源字段"""
    docs = load_regulations()
    assert len(docs) >= 7
    required_keys = {
        "doc_id",
        "authority",
        "regulation_code",
        "title",
        "effective_date",
        "applicable_categories",
        "applicable_modes",
        "official_url",
        "summary_cn",
        "actionable_checklist",
        "boundary_note",
    }
    for d in docs:
        assert required_keys.issubset(set(d.keys()))


def test_category_specific_filtering():
    """验证路由器网络安全法仅匹配路由器，不误报给蓝牙耳机"""
    earphone_regs = retrieve_regulations(category_id="bluetooth_earphones", business_mode="all")
    earphone_codes = [r["regulation_code"] for r in earphone_regs]
    assert not any("740/2020" in c for c in earphone_codes)

    router_regs = retrieve_regulations(category_id="wireless_routers", business_mode="all")
    router_codes = [r["regulation_code"] for r in router_regs]
    assert any("740/2020" in c for c in router_codes)


def test_compliance_assessment_output():
    """验证合规预审报告生成结构完整且包含免责声明"""
    rep = generate_compliance_assessment("smartwatches", "cross_border_b2c", "LGPD 隐私")
    assert rep["matched_regulation_count"] >= 3
    assert len(rep["consolidated_checklist"]) >= 5
    assert "不构成正式法律或税务执业意见" in rep["disclaimer"]