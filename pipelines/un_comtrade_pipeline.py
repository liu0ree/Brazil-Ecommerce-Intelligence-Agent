"""
pipelines/un_comtrade_pipeline.py
功能：
1. 调用联合国 UN Comtrade 官方公开 API (无需 API Key) 获取巴西真实进口贸易数据
2. 内置全异常自动重试（处理 SSLEOFError / Timeout / 429 限流）与本地逐次请求缓存（断点续传）
3. 主表一 (fact_import_hs6_annual.parquet): 6位 HS 官方全量国家年度汇总（零分页截断，精准计算总量、YoY、CAGR、CR3/CR5/HHI）
4. 主表二 (fact_import_hs6_monthly.parquet): 6位 HS 官方月度汇总（支持同月对齐 YoY 与季节性分析）
5. 辅助拆分表 (fact_import_ncm8_china.parquet): 8位 NCM 精确税目下中国 (156) 对巴西出口明细（用于拆分 851762 下的智能手表 vs 无线路由器）
"""

from datetime import datetime
from pathlib import Path
import time
import pandas as pd
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BASE_DIR / "config"
RAW_DIR = BASE_DIR / "data" / "raw"
CACHE_DIR = RAW_DIR / "comtrade_cache"
PROCESSED_DIR = BASE_DIR / "data" / "processed"

TARIFFLINE_ANNUAL_URL = "https://comtradeapi.un.org/public/v1/previewTariffline/C/A/HS"
HS_ANNUAL_URL = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
HS_MONTHLY_URL = "https://comtradeapi.un.org/public/v1/preview/C/M/HS"
REFS_PARTNER_URL = "https://comtradeapi.un.org/files/v1/app/reference/partnerAreas.json"

BRAZIL_M49_CODE = "76"


def fetch_partner_mapping() -> dict:
    """拉取 UN Comtrade 官方贸易伙伴代码字典"""
    print("[1/4] 正在加载 UN Comtrade 官方国家/地区代码参考表...")
    cache_file = CACHE_DIR / "partner_areas.json"
    fallback = {
        "0": "World",
        "156": "China",
        "842": "USA",
        "704": "Viet Nam",
        "410": "Rep. of Korea",
        "158": "Other Asia, nes",
        "276": "Germany",
        "392": "Japan",
        "484": "Mexico",
        "764": "Thailand",
        "458": "Malaysia",
        "699": "India",
    }
    try:
        if cache_file.exists():
            import json
            data = json.loads(cache_file.read_text(encoding="utf-8")).get("results", [])
        else:
            resp = requests.get(REFS_PARTNER_URL, timeout=30)
            resp.raise_for_status()
            cache_file.write_text(resp.text, encoding="utf-8")
            data = resp.json().get("results", [])

        mapping = {str(item["id"]): item["text"] for item in data if "id" in item and "text" in item}
        mapping["0"] = "World"
        print(f"      成功加载 {len(mapping)} 个贸易伙伴国家代码映射。")
        return mapping
    except Exception as e:
        print(f"      [WARN] 国家参考表拉取异常 ({e})，使用内置核心映射。")
        return fallback


def query_with_cache_and_retry(cache_key: str, url: str, params: dict, desc: str) -> pd.DataFrame:
    """带本地 CSV 缓存与全异常（SSL断流/超时/429限流）自动重试的请求器"""
    cache_path = CACHE_DIR / f"{cache_key}.csv"
    if cache_path.exists():
        df_cached = pd.read_csv(cache_path, dtype=str)
        print(f"      [CACHE] {desc}: 读取本地缓存 ({len(df_cached)} 条)")
        return df_cached

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) BrazilEcommerceAgent/1.0",
        "Connection": "close",  # 避免长连接复用引发的 SSL EOF 异常
    }

    for attempt in range(1, 6):
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=60)
            if resp.status_code == 200:
                records = resp.json().get("data", [])
                df = pd.DataFrame(records)
                df.to_csv(cache_path, index=False, encoding="utf-8-sig")
                print(f"      -> {desc}: 成功获取 {len(df)} 条")
                time.sleep(3.5)
                return df
            elif resp.status_code == 429:
                wait_sec = 5 * attempt
                print(f"      [RATE LIMIT] {desc} 触发限流，等待 {wait_sec} 秒后重试 ({attempt}/5)...")
                time.sleep(wait_sec)
            else:
                print(f"      [WARN] {desc} 返回 HTTP {resp.status_code}: {resp.text[:150]}")
                time.sleep(3.5)
                return pd.DataFrame()
        except requests.exceptions.RequestException as e:
            wait_sec = 3 * attempt
            print(f"      [NET RETRY] {desc} 网络/SSL波动 ({type(e).__name__})，{wait_sec} 秒后重试 ({attempt}/5)...")
            time.sleep(wait_sec)

    print(f"      [ERR] {desc} 多次重试后仍失败，已跳过。")
    return pd.DataFrame()


def fetch_hs6_annual(partner_map: dict) -> pd.DataFrame:
    """拉取 6 位 HS 官方全量国家年度汇总（零分页截断）"""
    print("\n[2/4] 正在拉取 6 位 HS 官方全量国家年度汇总 (2022-2025)...")
    dfs = []
    for yr in ["2022", "2023", "2024", "2025"]:
        for hs6 in ["851830", "851762"]:
            params = {
                "reporterCode": BRAZIL_M49_CODE,
                "period": yr,
                "cmdCode": hs6,
                "partner2Code": "0",
                "motCode": "0",
                "customsCode": "C00",
                "flowCode": "M",
            }
            df_sub = query_with_cache_and_retry(
                f"hs6_ann_{yr}_{hs6}", HS_ANNUAL_URL, params, f"{yr}年 | HS {hs6} 全量国家年度"
            )
            if not df_sub.empty:
                dfs.append(df_sub)

    if not dfs:
        raise RuntimeError("6位 HS 年度接口未获取到任何数据，请检查网络连接后重新运行。")

    df_raw = pd.concat(dfs, ignore_index=True)
    df = pd.DataFrame()
    yr_col = df_raw["refYear"] if "refYear" in df_raw.columns else df_raw["period"]
    df["year"] = pd.to_numeric(yr_col, errors="coerce").astype("Int64")
    df["hs6_code"] = df_raw["cmdCode"].astype(str).str.strip()
    df["partner_code"] = df_raw["partnerCode"].astype(str).str.strip()
    df["country_name"] = df["partner_code"].map(partner_map).fillna("Partner_" + df["partner_code"])

    val_col = df_raw["fobvalue"] if "fobvalue" in df_raw.columns else df_raw["primaryValue"]
    df["fob_value_usd"] = pd.to_numeric(val_col, errors="coerce").fillna(0.0)
    df["net_weight_kg"] = pd.to_numeric(df_raw["netWgt"], errors="coerce").fillna(0.0) if "netWgt" in df_raw.columns else 0.0
    df["statistical_quantity"] = pd.to_numeric(df_raw["qty"], errors="coerce").fillna(0.0) if "qty" in df_raw.columns else 0.0
    df["qty_unit_code"] = df_raw["qtyUnitCode"].astype(str) if "qtyUnitCode" in df_raw.columns else ""

    hs6_names = {
        "851830": "耳机大类 (HS 851830)",
        "851762": "无线通信及智能穿戴路由大类 (HS 851762)",
    }
    df["hs6_group_cn"] = df["hs6_code"].map(hs6_names)
    df["source_id"] = "UN_COMTRADE_HS6_ANNUAL"
    df["retrieved_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    out_path = PROCESSED_DIR / "fact_import_hs6_annual.parquet"
    df.to_parquet(out_path, index=False)
    print(f"      -> 6位 HS 年度表已保存至: {out_path} (共 {len(df)} 行)")
    return df


def fetch_hs6_monthly(partner_map: dict) -> pd.DataFrame:
    """拉取 6 位 HS 官方月度汇总（2022-2025，覆盖全球 World=0 与中国 China=156）"""
    print("\n[3/4] 正在拉取 6 位 HS 官方月度汇总 (2022-2025, 全球总计与中国)...")
    dfs = []
    for yr in ["2022", "2023", "2024", "2025"]:
        periods = ",".join([f"{yr}{m:02d}" for m in range(1, 13)])
        for hs6 in ["851830", "851762"]:
            params = {
                "reporterCode": BRAZIL_M49_CODE,
                "period": periods,
                "cmdCode": hs6,
                "partnerCode": "0,156",
                "partner2Code": "0",
                "motCode": "0",
                "customsCode": "C00",
                "flowCode": "M",
            }
            df_sub = query_with_cache_and_retry(
                f"hs6_mon_{yr}_{hs6}", HS_MONTHLY_URL, params, f"{yr}年 | HS {hs6} 月度趋势"
            )
            if not df_sub.empty:
                dfs.append(df_sub)

    if not dfs:
        print("      [WARN] 月度接口暂未返回数据，跳过月度表生成。")
        return pd.DataFrame()

    df_raw = pd.concat(dfs, ignore_index=True)
    df = pd.DataFrame()
    df["period"] = df_raw["period"].astype(str).str.strip()
    df["year"] = df["period"].str[:4].astype("Int64")
    df["month"] = df["period"].str[4:6].astype("Int64")
    df["hs6_code"] = df_raw["cmdCode"].astype(str).str.strip()
    df["partner_code"] = df_raw["partnerCode"].astype(str).str.strip()
    df["country_name"] = df["partner_code"].map(partner_map).fillna("Partner_" + df["partner_code"])

    val_col = df_raw["fobvalue"] if "fobvalue" in df_raw.columns else df_raw["primaryValue"]
    df["fob_value_usd"] = pd.to_numeric(val_col, errors="coerce").fillna(0.0)
    df["net_weight_kg"] = pd.to_numeric(df_raw["netWgt"], errors="coerce").fillna(0.0) if "netWgt" in df_raw.columns else 0.0
    df["statistical_quantity"] = pd.to_numeric(df_raw["qty"], errors="coerce").fillna(0.0) if "qty" in df_raw.columns else 0.0

    hs6_names = {
        "851830": "耳机大类 (HS 851830)",
        "851762": "无线通信及智能穿戴路由大类 (HS 851762)",
    }
    df["hs6_group_cn"] = df["hs6_code"].map(hs6_names)
    df["source_id"] = "UN_COMTRADE_HS6_MONTHLY"
    df["retrieved_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    out_path = PROCESSED_DIR / "fact_import_hs6_monthly.parquet"
    df.to_parquet(out_path, index=False)
    print(f"      -> 6位 HS 月度表已保存至: {out_path} (共 {len(df)} 行)")
    return df


def fetch_ncm8_china_split(df_approved: pd.DataFrame) -> pd.DataFrame:
    """拉取 8 位 NCM 精确税目下中国 (156) 对巴西出口明细（用于精准区分三大细分品类）"""
    print("\n[4/4] 正在拉取 8 位 NCM 精确税目中国 (156) 出口明细 (2022-2025)...")
    dfs = []
    for _, row in df_approved.iterrows():
        ncm = row["ncm_code"]
        cname = row["category_name_cn"]
        for yr in ["2022", "2023", "2024", "2025"]:
            params = {
                "reporterCode": BRAZIL_M49_CODE,
                "period": yr,
                "cmdCode": ncm,
                "partnerCode": "156",
                "flowCode": "M",
            }
            df_sub = query_with_cache_and_retry(
                f"ncm8_cn_{yr}_{ncm}", TARIFFLINE_ANNUAL_URL, params, f"{yr} | 中国->{cname}({ncm})"
            )
            if not df_sub.empty:
                dfs.append(df_sub)

    if not dfs:
        print("      [WARN] 8位 NCM 中国明细暂未返回数据。")
        return pd.DataFrame()

    df_raw = pd.concat(dfs, ignore_index=True)
    df = pd.DataFrame()
    yr_col = df_raw["refYear"] if "refYear" in df_raw.columns else df_raw["period"]
    df["year"] = pd.to_numeric(yr_col, errors="coerce").astype("Int64")
    df["ncm_code"] = df_raw["cmdCode"].astype(str).str.strip().str.zfill(8)
    df["partner_code"] = df_raw["partnerCode"].astype(str).str.strip()
    df["country_name"] = "China"

    val_col = df_raw["fobvalue"] if "fobvalue" in df_raw.columns else df_raw["primaryValue"]
    df["fob_value_usd"] = pd.to_numeric(val_col, errors="coerce").fillna(0.0)
    df["net_weight_kg"] = pd.to_numeric(df_raw["netWgt"], errors="coerce").fillna(0.0) if "netWgt" in df_raw.columns else 0.0
    df["statistical_quantity"] = pd.to_numeric(df_raw["qty"], errors="coerce").fillna(0.0) if "qty" in df_raw.columns else 0.0

    # 聚合运输方式拆分行
    agg_df = (
        df.groupby(["year", "ncm_code", "partner_code", "country_name"], as_index=False)
        .agg({"fob_value_usd": "sum", "net_weight_kg": "sum", "statistical_quantity": "sum"})
    )
    agg_df = agg_df.merge(
        df_approved[["ncm_code", "category_id", "category_name_en", "category_name_cn"]],
        on="ncm_code",
        how="inner",
    )
    agg_df["source_id"] = "UN_COMTRADE_TARIFFLINE_8DIGIT_CN"
    agg_df["retrieved_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    out_path = PROCESSED_DIR / "fact_import_ncm8_china.parquet"
    agg_df.to_parquet(out_path, index=False)
    print(f"      -> 8位 NCM 中国明细汇总表已保存至: {out_path} (共 {len(agg_df)} 行)")
    return agg_df


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    partner_map = fetch_partner_mapping()
    df_map = pd.read_csv(CONFIG_DIR / "ncm_mapping.csv", dtype={"ncm_code": str})
    df_approved = df_map[df_map["review_status"] == "approved"].copy()

    df_hs6_ann = fetch_hs6_annual(partner_map)
    fetch_hs6_monthly(partner_map)
    df_ncm_cn = fetch_ncm8_china_split(df_approved)

    print("\n" + "=" * 65)
    print("核验摘要 A：6位 HS 官方全量口径 - 巴西全球总进口 (World) FOB 美元金额")
    wd = df_hs6_ann[df_hs6_ann["partner_code"] == "0"]
    if not wd.empty:
        piv_w = wd.groupby(["year", "hs6_group_cn"])["fob_value_usd"].sum().unstack(fill_value=0)
        print(piv_w.map(lambda x: f"${x:,.0f}"))

    if not df_ncm_cn.empty:
        print("\n核验摘要 B：8位 NCM 精确税目 - 中国 (China) 对巴西出口 FOB 美元金额")
        piv_c = df_ncm_cn.groupby(["year", "category_name_cn"])["fob_value_usd"].sum().unstack(fill_value=0)
        print(piv_c.map(lambda x: f"${x:,.0f}"))
    print("=" * 65)


if __name__ == "__main__":
    main()