"""
agent/research_agent.py
功能：
Brazil E-commerce Intelligence Agent 核心研究助手编排层
架构特点：
1. 严格遵循“大模型与确定性计算解耦”原则：所有市场规模、增速、MOS 评分、税费利润与法规文号
   均由底层确定性工具模块 (market_engine / rag_engine / growth_engine) 计算返回。
2. 支持双模运行：
   - 离线确定性投研合成模式（无需任何外部 API Key 即可开箱即用，零幻觉）
   - 若检测到环境变量 LLM_API_KEY，可无缝调用兼容 OpenAI 协议的大模型进行自然语言润色总结
"""

import os
import json
from dataclasses import asdict
import requests
from market_engine.import_analysis import get_category_comprehensive_metrics, get_supplier_concentration
from market_engine.opportunity_score import compute_market_opportunity_scores
from rag_engine.compliance_checker import generate_compliance_assessment
from growth_engine.unit_economics import UnitEconomicsInput, calculate_unit_economics


def detect_target_category(question: str) -> str:
    """从自然语言问题中识别目标品类"""
    q = question.lower()
    if any(k in q for k in ["手表", "手环", "穿戴", "smartwatch", "85176272"]):
        return "smartwatches"
    if any(k in q for k in ["路由", "wifi", "wi-fi", "router", "85176241"]):
        return "wireless_routers"
    # 默认聚焦综合排名第一的蓝牙耳机
    return "bluetooth_earphones"


def detect_business_mode(question: str) -> str:
    """从自然语言问题中识别履约模式"""
    q = question.lower()
    if any(k in q for k in ["一般贸易", "b2b", "海运", "批量", "siscomex"]):
        return "general_trade_b2b"
    if any(k in q for k in ["海外仓", "本地仓", "full", "local"]):
        return "local_fulfillment"
    return "cross_border_b2c"


def run_research_agent(user_question: str) -> dict:
    """
    执行一次完整的“意图解析 -> 多工具调用 -> 证据汇总 -> 投研结论生成”流程
    返回包含工具调用轨迹 (tool_traces) 与最终结构化报告的字典
    """
    cat_id = detect_target_category(user_question)
    mode_id = detect_business_mode(user_question)
    tool_traces = []

    # Tool 1: 调用市场机会评分引擎
    df_mos = compute_market_opportunity_scores()
    cat_mos = df_mos[df_mos["category_id"] == cat_id].iloc[0].to_dict()
    tool_traces.append(
        {
            "tool_name": "market_engine.compute_market_opportunity_scores",
            "status": "success",
            "key_output": f"{cat_mos['category_name_cn']} 综合排名 #{cat_mos['rank']}, MOS={cat_mos['mos_normalized_score']}, 2024中国对巴出口=${cat_mos['china_export_2024_usd']:,.0f}",
        }
    )

    # Tool 2: 调用来源国集中度引擎
    hs6 = str(cat_mos["ncm_code"])[:6]
    conc_data = get_supplier_concentration(hs6, 2024)
    tool_traces.append(
        {
            "tool_name": f"market_engine.get_supplier_concentration(hs6={hs6}, year=2024)",
            "status": "success",
            "key_output": f"巴西全球进口总额=${conc_data['total_world_fob_usd']:,.0f}, CR3={conc_data['cr3_pct']}%, HHI={conc_data['hhi_10000']}",
        }
    )

    # Tool 3: 调用法规合规预审引擎
    comp_report = generate_compliance_assessment(cat_id, mode_id, user_question)
    reg_codes = [r["regulation_code"] for r in comp_report["matched_regulations"]]
    tool_traces.append(
        {
            "tool_name": "rag_engine.generate_compliance_assessment",
            "status": "success",
            "key_output": f"命中 {len(reg_codes)} 项核心法规: {', '.join(reg_codes)}",
        }
    )

    # Tool 4: 调用默认基准单位经济测算引擎
    preset_params = {
        "bluetooth_earphones": UnitEconomicsInput("bluetooth_earphones", mode_id, retail_price_brl=139.0, cogs_usd=6.5, intl_shipping_usd=3.0),
        "smartwatches": UnitEconomicsInput("smartwatches", mode_id, retail_price_brl=229.0, cogs_usd=13.5, intl_shipping_usd=3.5),
        "wireless_routers": UnitEconomicsInput("wireless_routers", mode_id, retail_price_brl=259.0, cogs_usd=15.0, intl_shipping_usd=5.0),
    }
    ue_res = calculate_unit_economics(preset_params[cat_id])
    tool_traces.append(
        {
            "tool_name": "growth_engine.calculate_unit_economics",
            "status": "success",
            "key_output": f"基准售价 R${ue_res['retail_price_brl']} (${ue_res['retail_price_usd']}) -> 单件净利 R${ue_res['net_profit_brl']} (净利率 {ue_res['net_margin_pct']}%)",
        }
    )

    # 确定性结构化投研结论合成（零幻觉模板）
    synthesis_md = f"""### 📊 巴西跨境电商智能投研简报：{cat_mos['category_name_cn']} (`NCM {cat_mos['ncm_code']}`)

#### 1. 市场需求与竞争格局结论
- **综合机会评级**：当前在三大消费电子品类中排名 **第 {cat_mos['rank']} 位**，MOS 归一化综合得分为 **{cat_mos['mos_normalized_score']} / 100**（数据覆盖率 {cat_mos['data_coverage_pct']}%）。
- **进口规模与增速**：2024 年中国对该品类出口巴西金额达 **${cat_mos['china_export_2024_usd']:,.0f}**（2022–2024 复合年增长率 **{cat_mos['cagr_2022_2024_pct']:+.2f}%**，2024 同比增长 **{cat_mos['yoy_2024_pct']:+.2f}%**）。
- **供应链集中度**：所属 HS `{hs6}` 大类 2024 年巴西全球总进口额为 **${conc_data['total_world_fob_usd']:,.0f}**，前三大来源国集中度 **CR3 = {conc_data['cr3_pct']}%**，赫芬达尔指数 **HHI = {conc_data['hhi_10000']}**。

#### 2. 准入合规与监管壁垒预审 (`{comp_report['business_mode_label']}`)
- **合规门槛评级**：**{comp_report['compliance_risk_tier']}**
- **核心依据法规**：{'; '.join(reg_codes)}
- **关键前置动作**：
"""
    for item in comp_report["consolidated_checklist"][:4]:
        synthesis_md += f"  - **[{item['authority']}]** {item['action_item']}\n"

    synthesis_md += f"""
#### 3. 单位经济模型 (UE) 基准测算
- **测算假设**：终端含税零售价 **R$ {ue_res['retail_price_brl']}**（约 **${ue_res['retail_price_usd']} USD**），适用税制：`{ue_res['tax_tier_note']}`。
- **盈利表现**：单件总成本 **R$ {ue_res['total_cost_brl']}**（其中关税及 ICMS 占 **R$ {ue_res['cost_breakdown_brl']['Import_Tax_关税及ICMS']}**），单件净利润 **R$ {ue_res['net_profit_brl']}**，净利润率 **{ue_res['net_margin_pct']}%**（{ue_res['viability_assessment']}）。

> **口径与边界提示**：本简报所有数据均由本地 DuckDB 与确定性计算引擎实时生成，FOB 进口额为海关需求代理指标；如后续接入美客多实时竞品数据，将进一步激活 15% 竞争吸引力 (`K`) 维度。
"""

    # 可选增强：若环境变量配置了 LLM_API_KEY，调用外部大模型进行高层战略解读补充
    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").strip()
    model_name = os.getenv("LLM_MODEL", "deepseek-chat").strip()

    llm_used = False
    if api_key:
        try:
            prompt = (
                f"你是一名资深跨境电商战略与投研分析师。请严格基于以下确定性计算工具返回的数据回答用户问题，严禁编造任何新数字：\n"
                f"用户问题：{user_question}\n\n工具事实依据：\n{synthesis_md}"
            )
            resp = requests.post(
                f"{base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model_name,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                },
                timeout=30,
            )
            if resp.status_code == 200:
                llm_text = resp.json()["choices"][0]["message"]["content"]
                synthesis_md = llm_text
                llm_used = True
        except Exception:
            pass

    return {
        "question": user_question,
        "resolved_category": cat_id,
        "resolved_mode": mode_id,
        "llm_enhanced": llm_used,
        "tool_traces": tool_traces,
        "report_markdown": synthesis_md,
        "raw_evidence": {
            "mos": cat_mos,
            "concentration": conc_data,
            "unit_economics": ue_res,
        },
    }