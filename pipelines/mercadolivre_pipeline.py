"""
pipelines/mercadolivre_pipeline.py
功能：
1. 请求巴西最大电商平台 Mercado Livre (站点 MLB) 公开商品搜索 API
2. 采集三大目标品类（蓝牙耳机、智能手表、无线路由器）的真实在售商品样本
3. 提取并清洗商品标题、价格 (BRL)、品牌、物流履约类型 (Full仓/自发货)、是否跨境商品 (CBT) 与卖家等级
4. 落盘保存至 data/raw/ml_products_raw.json 与 data/processed/fact_ecommerce_products.parquet
"""

from datetime import datetime
from pathlib import Path
import json
import time
import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"

ML_SEARCH_URL = "https://api.mercadolibre.com/sites/MLB/search"

# 三大品类的巴西葡萄牙语标准搜索词
CATEGORY_QUERIES = [
    {
        "category_id": "bluetooth_earphones",
        "category_name_cn": "蓝牙耳机",
        "query_pt": "fone de ouvido bluetooth",
    },
    {
        "category_id": "smartwatches",
        "category_name_cn": "智能手表",
        "query_pt": "smartwatch",
    },
    {
        "category_id": "wireless_routers",
        "category_name_cn": "无线路由器",
        "query_pt": "roteador wifi",
    },
]


def extract_brand(attributes: list[dict]) -> str:
    """从 Mercado Livre 商品属性列表中提取品牌 (BRAND)"""
    if not isinstance(attributes, list):
        return "Unbranded/Generic"
    for attr in attributes:
        if attr.get("id") == "BRAND":
            val = attr.get("value_name")
            if val and str(val).strip():
                return str(val).strip()
    return "Unbranded/Generic"


def fetch_ml_category_products(cat_info: dict, limit: int = 50, pages: int = 2) -> list[dict]:
    """分页拉取指定品类的公开商品搜索结果"""
    cat_id = cat_info["category_id"]
    cat_cn = cat_info["category_name_cn"]
    q_pt = cat_info["query_pt"]

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
        "Accept": "application/json",
    }

    collected = []
    for page in range(pages):
        offset = page * limit
        params = {
            "q": q_pt,
            "limit": limit,
            "offset": offset,
        }
        print(f"      正在请求 [{cat_cn}] 第 {page+1}/{pages} 页 (offset={offset}, q='{q_pt}')...")
        resp = requests.get(ML_SEARCH_URL, params=params, headers=headers, timeout=30)

        if resp.status_code == 403:
            raise PermissionError(
                f"Mercado Livre API 返回 403 Forbidden（WAF 拦截当前网络出口 IP）。响应片段: {resp.text[:200]}"
            )
        resp.raise_for_status()

        data = resp.json()
        results = data.get("results", [])
        if not results:
            break

        for item in results:
            shipping = item.get("shipping") or {}
            seller = item.get("seller") or {}
            seller_rep = seller.get("seller_reputation") or {}

            collected.append(
                {
                    "platform": "Mercado Livre Brazil (MLB)",
                    "category_id": cat_id,
                    "category_name_cn": cat_cn,
                    "search_query_pt": q_pt,
                    "item_id": item.get("id"),
                    "title": item.get("title"),
                    "price_brl": item.get("price"),
                    "original_price_brl": item.get("original_price"),
                    "currency_id": item.get("currency_id", "BRL"),
                    "brand": extract_brand(item.get("attributes", [])),
                    "condition": item.get("condition"),
                    "available_quantity": item.get("available_quantity"),
                    "logistic_type": shipping.get("logistic_type"),  # fulfillment = 官方Full仓
                    "free_shipping": shipping.get("free_shipping"),
                    "is_cross_border": item.get("international_delivery_mode") not in (None, "none", ""),
                    "official_store_id": item.get("official_store_id"),
                    "seller_id": seller.get("id"),
                    "power_seller_status": seller_rep.get("power_seller_status"),
                    "permalink": item.get("permalink"),
                    "source_id": "MERCADOLIVRE_PUBLIC_SEARCH_API",
                    "retrieved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
        time.sleep(1.5)

    return collected


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    print("[1/3] 开始采集 Mercado Livre 巴西站 (MLB) 三大品类在售商品样本...")
    all_items = []
    for cat in CATEGORY_QUERIES:
        items = fetch_ml_category_products(cat, limit=50, pages=2)
        print(f"      -> [{cat['category_name_cn']}] 成功获取 {len(items)} 条商品记录")
        all_items.extend(items)

    # 保存原始 JSON 快照
    raw_json_path = RAW_DIR / "ml_products_raw.json"
    raw_json_path.write_text(json.dumps(all_items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[2/3] 原始快照已保存至: {raw_json_path} (共 {len(all_items)} 条)")

    # 清洗去重并落盘为 Parquet
    df = pd.DataFrame(all_items)
    df = df.drop_duplicates(subset=["category_id", "item_id"]).copy()
    df["price_brl"] = pd.to_numeric(df["price_brl"], errors="coerce")
    df = df[df["price_brl"] > 0].reset_index(drop=True)

    parquet_path = PROCESSED_DIR / "fact_ecommerce_products.parquet"
    df.to_parquet(parquet_path, index=False)
    print(f"[3/3] 清洗去重完成！有效商品记录 {len(df)} 条，已保存至: {parquet_path}")

    print("\n初步价格带统计 (BRL 巴西雷亚尔)：")
    summary = df.groupby("category_name_cn")["price_brl"].agg(
        样本数="count",
        最低价="min",
        P25分位=lambda x: x.quantile(0.25),
        中位数="median",
        P75分位=lambda x: x.quantile(0.75),
        最高价="max",
    )
    print(summary.round(2))


if __name__ == "__main__":
    main()