"""
pipelines/comexstat_api_pipeline.py
功能：
1. 调用巴西 MDIC Comex Stat 官方 REST API (https://api-comexstat.mdic.gov.br/general)
2. 仅查询 config/ncm_mapping.csv 中审核通过 (approved) 的目标 NCM 编码
3. 按年份、月份、NCM编码、来源国拉取真实进口金额 (VL_FOB)、净重 (KG_LIQUIDO) 与统计数量 (QT_ESTAT)
4. 落盘保存至 data/raw/comexstat_api_import_raw.csv 与 data/processed/fact_import_trade.parquet
"""

from datetime import datetime
from pathlib import Path
import pandas as pd
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BASE_DIR / "config"
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"

COMEXSTAT_API_URL = "https://api-comexstat.mdic.gov.br/general"


def load_approved_ncms() -> pd.DataFrame:
    """读取人工审核通过的 NCM 映射表"""
    mapping_file = CONFIG_DIR / "ncm_mapping.csv"
    if not mapping_file.exists():
        raise FileNotFoundError(f"未找到映射配置文件: {mapping_file}")

    df_map = pd.read_csv(mapping_file, dtype={"ncm_code": str})
    df_approved = df_map[df_map["review_status"] == "approved"].copy()
    print(f"[1/4] 已加载 {len(df_approved)} 个审核通过的 NCM 编码:")
    for _, r in df_approved.iterrows():
        print(f"      - {r['ncm_code']} : {r['category_name_cn']} ({r['category_id']})")
    return df_approved


def query_comexstat_api(ncm_codes: list[str], start_ym: str = "2023-01", end_ym: str = "2026-09") -> pd.DataFrame:
    """调用 Comex Stat 官方 POST 查询接口获取按月、按国家、按NCM汇总的真实进口数据"""
    print(f"[2/4] 正在请求 Comex Stat 官方 API ({start_ym} 至 {end_ym})...")

    # Comex Stat 官方前端标准请求体结构
    payload = {
        "flow": "import",
        "monthDetail": True,
        "period": {
            "from": start_ym,
            "to": end_ym
        },
        "filters": [
            {
                "filter": "ncm",
                "values": [int(code) for code in ncm_codes]
            }
        ],
        "details": ["ncm", "country"],
        "metrics": ["metricFOB", "metricKG", "metricStatistic"],
        "language": "pt"
    }

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Origin": "https://comexstat.mdic.gov.br",
        "Referer": "https://comexstat.mdic.gov.br/"
    }

    resp = requests.post(
        COMEXSTAT_API_URL,
        json=payload,
        headers=headers,
        timeout=90,
        verify=False
    )

    if resp.status_code != 200:
        print(f"[ERR] HTTP 状态码: {resp.status_code}")
        print(f"      服务器返回详情: {resp.text[:500]}")
        resp.raise_for_status()

    res_json = resp.json()

    # 提取返回的数据列表
    records = res_json.get("data", {}).get("list", [])
    if not records:
        raise ValueError(f"API 返回数据为空，请检查响应结构: {str(res_json)[:500]}")

    df = pd.DataFrame(records)
    raw_out = RAW_DIR / "comexstat_api_import_raw.csv"
    df.to_csv(raw_out, index=False, encoding="utf-8-sig")
    print(f"[3/4] 成功拉取 {len(df)} 条真实月度进口明细！原始快照已保存至: {raw_out}")
    return df


def clean_and_save_parquet(df_raw: pd.DataFrame, df_approved: pd.DataFrame) -> pd.DataFrame:
    """标准化字段并关联品类信息，输出为高性能 Parquet 表"""
    print("[4/4] 正在清洗字段并生成 fact_import_trade.parquet ...")
    print(f"      API 原始返回列名: {list(df_raw.columns)}")

    df = df_raw.copy()

    # 兼容映射 API 返回字段名到标准数据库字段
    col_map = {
        "year": "year",
        "monthNumber": "month",
        "coNcm": "ncm_code",
        "noNcmpt": "official_ncm_desc_pt",
        "coPais": "country_code",
        "noPaispt": "country_name_pt",
        "noPaisen": "country_name_en",
        "metricFOB": "fob_value_usd",
        "metricKG": "net_weight_kg",
        "metricStatistic": "statistical_quantity",
    }
    df = df.rename(columns={k: v for k, v in col_map.items() if k in df.columns})

    # 统一数据类型
    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    if "month" in df.columns:
        df["month"] = pd.to_numeric(df["month"], errors="coerce").astype("Int64")

    for num_col in ["fob_value_usd", "net_weight_kg", "statistical_quantity"]:
        if num_col in df.columns:
            df[num_col] = pd.to_numeric(df[num_col], errors="coerce").fillna(0.0)

    if "ncm_code" in df.columns:
        df["ncm_code"] = df["ncm_code"].astype(str).str.strip().str.zfill(8)

    # 关联品类映射表
    df = df.merge(
        df_approved[["ncm_code", "category_id", "category_name_en", "category_name_cn"]],
        on="ncm_code",
        how="inner"
    )

    # 记录数据源追踪信息
    df["source_id"] = "COMEXSTAT_OFFICIAL_API"
    df["retrieved_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 保存为 Parquet
    parquet_file = PROCESSED_DIR / "fact_import_trade.parquet"
    df.to_parquet(parquet_file, index=False)

    print(f"[DONE] 清洗完成！共 {len(df)} 条标准记录已保存至: {parquet_file}")
    print("\n各品类累计进口金额概览 (FOB USD):")
    summary = df.groupby(["year", "category_name_cn"])["fob_value_usd"].sum().unstack(fill_value=0)
    print(summary.map(lambda x: f"${x:,.0f}"))
    return df


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    df_approved = load_approved_ncms()
    ncm_list = df_approved["ncm_code"].tolist()

    df_raw = query_comexstat_api(ncm_list, start_ym="2023-01", end_ym="2026-09")
    clean_and_save_parquet(df_raw, df_approved)


if __name__ == "__main__":
    main()