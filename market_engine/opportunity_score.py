"""
market_engine/opportunity_score.py
功能：
可解释市场机会评分模型 (Market Opportunity Score, MOS)
初始公式：MOS = 0.30 * S + 0.30 * G + 0.25 * C + 0.15 * K
特性：
1. 支持自定义权重
2. 缺失维度处理：若电商竞争维度 K 暂缺，绝不编造数值，自动按可用权重重新归一化，并明确输出数据覆盖率与置信度等级
3. 针对仅有 3 个品类的特点，采用“平滑基准归一化 (Benchmark-Anchored Scaling)”避免极端 0 分和 100 分失真
4. 合规复杂度单独作为独立标签展示，不混入 MOS 总分
"""

import numpy as np
import pandas as pd
from market_engine.import_analysis import calculate_cagr, get_category_comprehensive_metrics


DEFAULT_WEIGHTS = {
    "S": 0.30,  # 市场进口需求规模得分
    "G": 0.30,  # 市场增长得分
    "C": 0.25,  # 中国供应优势得分
    "K": 0.15,  # 竞争吸引力得分（待 Phase 4 电商数据接入后激活）
}

# 独立合规复杂度评估标签（不混入 MOS 分数）
COMPLIANCE_COMPLEXITY_TAGS = {
    "bluetooth_earphones": {
        "level": "Medium (中等)",
        "key_regulators": "ANATEL (蓝牙射频认证) + CDC (消费者保护法)",
    },
    "smartwatches": {
        "level": "High (较高)",
        "key_regulators": "ANATEL (无线射频) + LGPD/ANPD (健康与个人敏感数据合规)",
    },
    "wireless_routers": {
        "level": "High (较高)",
        "key_regulators": "ANATEL (Wi-Fi 多频段与网络安全测试) + Siscomex 进口许可",
    },
}


def benchmark_scale(value: float, low_anchor: float, high_anchor: float) -> float:
    """
    基准锚定归一化至 [0, 100]，避免样本仅 3 个品类时 Min-Max 造成一个 0 分一个 100 分的极端扭曲。
    """
    if value is None or np.isnan(value):
        return np.nan
    scaled = (value - low_anchor) / (high_anchor - low_anchor) * 100.0
    return float(np.clip(scaled, 5.0, 98.0))


def compute_market_opportunity_scores(
    weights: dict[str, float] | None = None,
    competition_scores: dict[str, float] | None = None,
) -> pd.DataFrame:
    """
    计算三大品类的可解释市场机会评分 (MOS)
    :param weights: 自定义权重字典 {"S": 0.3, "G": 0.3, "C": 0.25, "K": 0.15}
    :param competition_scores: 可选的外部竞争吸引力得分 {"bluetooth_earphones": 70.0, ...}，若为空则视为缺失
    """
    w = weights.copy() if weights else DEFAULT_WEIGHTS.copy()
    comp_map = competition_scores or {}

    df_metrics = get_category_comprehensive_metrics()

    # 提取 2022 - 2024 完整年度数据（2025 年 8 位 NCM 仅部分月份，用于最新动态参考，避免跨年口径偏差）
    df_2022 = df_metrics[df_metrics["year"] == 2022].set_index("category_id")
    df_2024 = df_metrics[df_metrics["year"] == 2024].set_index("category_id")
    df_2025 = df_metrics[df_metrics["year"] == 2025].set_index("category_id")

    results = []
    for cat_id in df_2024.index:
        row_24 = df_2024.loc[cat_id]
        row_22 = df_2022.loc[cat_id] if cat_id in df_2022.index else None
        row_25 = df_2025.loc[cat_id] if cat_id in df_2025.index else None

        # 1. S 维度原始指标：2024 年中国对巴西出口规模 (USD)
        scale_usd_2024 = float(row_24["china_ncm8_fob_usd"])
        # 锚定区间：$5M - $110M
        score_s = benchmark_scale(scale_usd_2024, low_anchor=5_000_000, high_anchor=110_000_000)

        # 2. G 维度原始指标：2022-2024 两年复合增长率 (CAGR) + 2024 同比增速加权
        cagr_22_24 = (
            calculate_cagr(float(row_22["china_ncm8_fob_usd"]), scale_usd_2024, years=2)
            if row_22 is not None
            else 0.0
        )
        yoy_2024 = float(row_24["ncm8_china_yoy"]) if not np.isnan(row_24["ncm8_china_yoy"]) else 0.0
        blended_growth = 0.6 * (cagr_22_24 or 0.0) + 0.4 * yoy_2024
        # 锚定区间：-25% 至 +65%
        score_g = benchmark_scale(blended_growth, low_anchor=-0.25, high_anchor=0.65)

        # 3. C 维度原始指标：中国供应优势（HS6 大类中国进口份额 + 2025 最新延续动能）
        hs6_china_share = float(row_24["china_share"]) if not np.isnan(row_24["china_share"]) else 0.5
        # 锚定区间：20% 至 90% 份额
        score_c = benchmark_scale(hs6_china_share, low_anchor=0.20, high_anchor=0.90)

        # 4. K 维度：竞争吸引力（若未传入真实电商竞争数据，严格设为 NaN，绝不编造）
        score_k = float(comp_map[cat_id]) if cat_id in comp_map else np.nan

        # 计算可用权重与缺失重归一化
        available_dims = {"S": score_s, "G": score_g, "C": score_c}
        if not np.isnan(score_k):
            available_dims["K"] = score_k

        used_weight_sum = sum(w[dim] for dim in available_dims)
        total_weight_sum = sum(w.values())
        data_coverage = used_weight_sum / total_weight_sum

        # 原始未归一化加权分 & 重归一化后可比综合分
        raw_weighted_score = sum(w[dim] * val for dim, val in available_dims.items())
        normalized_mos = raw_weighted_score / used_weight_sum if used_weight_sum > 0 else np.nan

        confidence = "High (100%)" if data_coverage >= 0.99 else f"Medium-High ({data_coverage*100:.0f}% - 缺电商竞争K维)"
        comp_info = COMPLIANCE_COMPLEXITY_TAGS.get(cat_id, {})

        results.append(
            {
                "category_id": cat_id,
                "category_name_cn": row_24["category_name_cn"],
                "ncm_code": row_24["ncm_code"],
                "china_export_2024_usd": round(scale_usd_2024, 2),
                "china_export_2025_latest_usd": round(float(row_25["china_ncm8_fob_usd"]), 2) if row_25 is not None else None,
                "cagr_2022_2024_pct": round((cagr_22_24 or 0.0) * 100.0, 2),
                "yoy_2024_pct": round(yoy_2024 * 100.0, 2),
                "hs6_china_share_pct": round(hs6_china_share * 100.0, 2),
                "score_S_scale": round(score_s, 1),
                "score_G_growth": round(score_g, 1),
                "score_C_china_adv": round(score_c, 1),
                "score_K_competition": round(score_k, 1) if not np.isnan(score_k) else None,
                "mos_normalized_score": round(normalized_mos, 2),
                "data_coverage_pct": round(data_coverage * 100.0, 1),
                "confidence_level": confidence,
                "compliance_complexity": comp_info.get("level", "Pending"),
                "key_regulators": comp_info.get("key_regulators", ""),
            }
        )

    df_res = pd.DataFrame(results).sort_values("mos_normalized_score", ascending=False).reset_index(drop=True)
    df_res["rank"] = df_res.index + 1
    return df_res


if __name__ == "__main__":
    df_scores = compute_market_opportunity_scores()
    print("=== 可解释市场机会评分结果 (MOS) ===")
    print(df_scores.to_string(index=False))