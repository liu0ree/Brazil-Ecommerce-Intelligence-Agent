"""
rag_engine/compliance_checker.py
功能：
根据选定的【商品品类】、【业务进入模式】与【可选补充问题】，
生成结构化的巴西跨境电商合规预审报告与待办核查清单。
"""

from rag_engine.retriever import retrieve_regulations

CATEGORY_LABELS = {
    "bluetooth_earphones": "蓝牙耳机 (NCM 85183000)",
    "smartwatches": "智能手表 (NCM 85176272)",
    "wireless_routers": "无线路由器 (NCM 85176241)",
}

MODE_LABELS = {
    "cross_border_b2c": "跨境电商零售直邮小包 (Cross-border B2C / Remessa Conforme)",
    "general_trade_b2b": "一般贸易批量出口清关 (General Trade B2B / Siscomex)",
    "local_fulfillment": "巴西本地海外仓 / 平台官方仓备货 (Local Fulfillment / Full)",
}


def generate_compliance_assessment(
    category_id: str,
    business_mode: str,
    custom_query: str = "",
) -> dict:
    """
    生成指定品类与商业模式的确定性合规预审清单
    """
    matched_docs = retrieve_regulations(
        category_id=category_id,
        business_mode=business_mode,
        query=custom_query,
        top_k=10,
    )

    all_checklist_items = []
    for doc in matched_docs:
        for step in doc.get("actionable_checklist", []):
            all_checklist_items.append(
                {
                    "authority": doc["authority"].split("(")[0].strip(),
                    "regulation_code": doc["regulation_code"],
                    "action_item": step,
                    "official_url": doc["official_url"],
                }
            )

    # 根据监管覆盖数量与特殊条款判定综合合规难度
    authorities_involved = sorted(list({d["authority"].split("(")[0].strip() for d in matched_docs}))
    if category_id in ("smartwatches", "wireless_routers") or business_mode in ("general_trade_b2b", "local_fulfillment"):
        risk_tier = "High (高合规门槛 - 需前置认证与本地资质安排)"
    else:
        risk_tier = "Medium (中等合规门槛 - 需重点把控射频认证与50美元税阶)"

    return {
        "category_id": category_id,
        "category_label": CATEGORY_LABELS.get(category_id, category_id),
        "business_mode": business_mode,
        "business_mode_label": MODE_LABELS.get(business_mode, business_mode),
        "compliance_risk_tier": risk_tier,
        "matched_regulation_count": len(matched_docs),
        "authorities_involved": authorities_involved,
        "matched_regulations": matched_docs,
        "consolidated_checklist": all_checklist_items,
        "disclaimer": (
            "合规声明：本预审清单基于巴西政府公开颁布的现行有效法规整理，仅作为商业进入前期合规研究与尽职调查参考，"
            "不构成正式法律或税务执业意见。具体清关税率与认证测试周期请以巴西持牌报关行及 ANATEL 指定 OCD 实验室最新评估为准。"
        ),
    }


if __name__ == "__main__":
    res = generate_compliance_assessment("smartwatches", "cross_border_b2c", "数据隐私与50美元关税")
    print(f"品类: {res['category_label']} | 模式: {res['business_mode_label']}")
    print(f"合规风险等级: {res['compliance_risk_tier']} | 命中法规数: {res['matched_regulation_count']}")
    for r in res["matched_regulations"]:
        print(f"  - [{r['regulation_code']}] {r['title']}")