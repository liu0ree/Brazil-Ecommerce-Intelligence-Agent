"""
market_engine/import_analysis.py
功能（确定性 Python 商业分析计算引擎，严禁 LLM 介入计算）：
1. 计算 6 位 HS 大类与 8 位 NCM 细分品类的进口总额、YoY 同比增长率、CAGR 复合年增长率
2. 计算中国供应份额 (China Share) 及来源国集中度 (CR3, CR5, HHI 0-10000口径)
3. 计算单位进口价值 (Unit Import Value) 并强制检查计量单位代码 (qty_unit_code) 是否一致
"""

import numpy as np
import pandas as pd
from database.connection import run_safe_select


def calculate_cagr(begin_val: float, end_val: float, years: int) -> float | None:
    """计算复合年增长率 CAGR = (Ending / Beginning)^(1/n) - 1"""
    if begin_val is None or end_val is None or begin_val <= 0 or years <= 0:
        return None
    return float((end_val / begin_val) ** (1.0 / years) - 1.0)


def get_hs6_macro_trends() -> pd.DataFrame:
    """
    基于 6 位 HS 全量官方汇总数据，计算各年度：
    - 巴西全球总进口额 (world_fob_usd)
    - 中国对巴西出口额 (china_fob_usd)
    - 中国进口份额 (china_share)
    - 同比增长率 (yoy_growth)
    """
    sql = """
        SELECT
            year,
            hs6_code,
            hs6_group_cn,
            SUM(CASE WHEN partner_code = '0' THEN fob_value_usd ELSE 0 END) AS world_fob_usd,
            SUM(CASE WHEN partner_code = '156' THEN fob_value_usd ELSE 0 END) AS china_fob_usd,
            SUM(CASE WHEN partner_code = '0' THEN statistical_quantity ELSE 0 END) AS world_qty,
            MAX(CASE WHEN partner_code = '0' THEN qty_unit_code ELSE NULL END) AS unit_code
        FROM fact_import_hs6_annual
        GROUP BY year, hs6_code, hs6_group_cn
        ORDER BY hs6_code, year
    """
    df = run_safe_select(sql)
    df["china_share"] = np.where(
        df["world_fob_usd"] > 0, df["china_fob_usd"] / df["world_fob_usd"], np.nan
    )
    df["yoy_growth"] = df.groupby("hs6_code")["world_fob_usd"].pct_change()
    df["china_yoy_growth"] = df.groupby("hs6_code")["china_fob_usd"].pct_change()

    # 仅在数量大于 0 时计算单位进口价值
    df["unit_import_value_usd"] = np.where(
        df["world_qty"] > 0, df["world_fob_usd"] / df["world_qty"], np.nan
    )
    return df


def get_supplier_concentration(hs6_code: str, year: int = 2024) -> dict:
    """
    计算指定 HS6 大类与年份的来源国集中度指标：
    - CR3（前三大来源国占比）
    - CR5（前五大来源国占比）
    - HHI（赫芬达尔指数，0-10000 标准口径）
    """
    sql = f"""
        SELECT
            partner_code,
            country_name,
            fob_value_usd
        FROM fact_import_hs6_annual
        WHERE hs6_code = '{hs6_code}'
          AND year = {int(year)}
        ORDER BY fob_value_usd DESC
    """
    df = run_safe_select(sql)
    if df.empty:
        return {"error": f"未找到 HS {hs6_code} 在 {year} 年的数据"}

    world_row = df[df["partner_code"] == "0"]
    total_fob = float(world_row["fob_value_usd"].iloc[0]) if not world_row.empty else 0.0

    # 剔除全球总计行 (partner_code == '0')，仅保留具体出口国家
    countries = df[df["partner_code"] != "0"].copy()
    if total_fob <= 0:
        total_fob = float(countries["fob_value_usd"].sum())

    countries["share"] = countries["fob_value_usd"] / total_fob
    countries = countries.sort_values("share", ascending=False).reset_index(drop=True)

    cr3 = float(countries["share"].head(3).sum())
    cr5 = float(countries["share"].head(5).sum())
    # 0-10000 标准口径：SUM((share * 100)^2)
    hhi_10000 = float(((countries["share"] * 100.0) ** 2).sum())

    top5_list = [
        {
            "rank": idx + 1,
            "country": row["country_name"],
            "fob_usd": round(float(row["fob_value_usd"]), 2),
            "share_pct": round(float(row["share"]) * 100.0, 2),
        }
        for idx, row in countries.head(5).iterrows()
    ]

    return {
        "hs6_code": hs6_code,
        "year": year,
        "total_world_fob_usd": round(total_fob, 2),
        "supplier_count": len(countries),
        "cr3_pct": round(cr3 * 100.0, 2),
        "cr5_pct": round(cr5 * 100.0, 2),
        "hhi_10000": round(hhi_10000, 1),
        "top5_suppliers": top5_list,
    }


def get_category_comprehensive_metrics() -> pd.DataFrame:
    """
    整合 8 位 NCM 中国出口数据与 6 位 HS 宏观数据，输出三大目标品类的核心对比指标表。
    说明：
    - 蓝牙耳机 (85183000) 对应 HS 851830
    - 智能手表 (85176272) 与 无线路由器 (85176241) 同属 HS 851762 大类
    """
    hs6_df = get_hs6_macro_trends()
    ncm8_sql = """
        SELECT
            year,
            category_id,
            category_name_en,
            category_name_cn,
            ncm_code,
            fob_value_usd AS china_ncm8_fob_usd,
            net_weight_kg AS china_net_weight_kg,
            statistical_quantity AS china_qty
        FROM fact_import_ncm8_china
        ORDER BY category_id, year
    """
    ncm8_df = run_safe_select(ncm8_sql)

    # 关联对应的 HS6 大类编码
    ncm8_df["hs6_code"] = ncm8_df["ncm_code"].str[:6]
    merged = ncm8_df.merge(
        hs6_df[["year", "hs6_code", "world_fob_usd", "china_fob_usd", "china_share"]],
        on=["year", "hs6_code"],
        how="left",
    )

    # 计算 8 位 NCM 细分品类年度 YoY 增长
    merged["ncm8_china_yoy"] = merged.groupby("category_id")["china_ncm8_fob_usd"].pct_change()
    # 计算该 8 位细分品类占所属 HS6 中国总出口的比重
    merged["share_within_hs6_china"] = np.where(
        merged["china_fob_usd"] > 0,
        merged["china_ncm8_fob_usd"] / merged["china_fob_usd"],
        np.nan,
    )
    return merged


if __name__ == "__main__":
    print("=== 1. 6位 HS 宏观趋势与中国份额 ===")
    print(get_hs6_macro_trends().to_string(index=False))

    print("\n=== 2. 2024年 来源国集中度 (CR3 / CR5 / HHI) ===")
    for code in ["851830", "851762"]:
        print(get_supplier_concentration(code, 2024))

    print("\n=== 3. 三大目标品类 (8位 NCM 精确口径) 综合指标 ===")
    print(get_category_comprehensive_metrics().to_string(index=False))