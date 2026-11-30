"""
pipelines/ncm_pipeline.py
功能：
1. 从巴西 Siscomex 官方接口获取最新全量 NCM 商品分类字典 (JSON) 并落盘至 data/raw/
2. 将全量 NCM 扁平化为结构化 CSV 保存至 data/processed/ncm_full_catalog.csv
3. 基于关键词与税则章节规则，为三大目标品类筛选候选 NCM 编码，生成待审核映射表 config/ncm_candidates_review.csv
"""

from datetime import datetime
import json
from pathlib import Path
import re
import pandas as pd
import requests
import urllib3

# 禁用部分巴西政府网站 SSL 证书链校验告警（仍优先尝试正常验证）
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# 项目路径配置
BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
CONFIG_DIR = BASE_DIR / "config"

SISCOMEX_NCM_URL = "https://portalunico.siscomex.gov.br/classif/api/publico/nomenclatura/download/json"


def ensure_directories() -> None:
    """确保所需目录存在"""
    for d in [RAW_DIR, PROCESSED_DIR, CONFIG_DIR]:
        d.mkdir(parents=True, exist_ok=True)


def fetch_official_ncm_json() -> dict:
    """从 Siscomex 官方公开接口下载最新全量 NCM 分类字典"""
    print(f"[1/4] 正在请求 Siscomex 官方 NCM 接口: {SISCOMEX_NCM_URL}")
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) BrazilEcommerceAgent/1.0",
        "Accept": "application/json",
    }

    try:
        resp = requests.get(SISCOMEX_NCM_URL, headers=headers, timeout=60)
        resp.raise_for_status()
    except requests.exceptions.SSLError:
        print("      SSL 证书链校验异常，切换为兼容模式重试...")
        resp = requests.get(
            SISCOMEX_NCM_URL, headers=headers, timeout=60, verify=False
        )
        resp.raise_for_status()

    data = resp.json()

    # 保存原始 JSON 文件，保证数据可追溯
    raw_file = RAW_DIR / "siscomex_ncm_raw.json"
    with open(raw_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"      原始 NCM JSON 已保存至: {raw_file}")
    return data


def parse_ncm_records(raw_data: dict) -> pd.DataFrame:
    """解析 JSON 结构并过滤出有效的 8 位商品编码"""
    print("[2/4] 正在解析全量 NCM 编码表...")
    nomenclaturas = raw_data.get("Nomenclaturas", [])
    if not nomenclaturas:
        raise ValueError(
            "未在返回的 JSON 中找到 'Nomenclaturas' 字段，接口结构可能已变更。"
        )

    df = pd.DataFrame(nomenclaturas)

    # 标准化列名
    rename_map = {
        "Codigo": "ncm_code_raw",
        "Descricao": "official_description_pt",
        "Data_Inicio": "valid_from",
        "Data_Fim": "valid_to",
        "Tipo_Ato_Ini": "act_type_ini",
        "Numero_Ato_Ini": "act_num_ini",
        "Ano_Ato_Ini": "act_year_ini",
    }
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})

    # 清理 HTML 标签（官方描述中常包含 <i> 或 - 等格式字符）
    df["official_description_pt"] = (
        df["official_description_pt"]
        .astype(str)
        .apply(lambda x: re.sub(r"<[^>]+>", "", x).strip())
    )

    # 提取纯数字编码，筛出 8 位叶子节点 NCM 编码（外贸统计以 8 位编码为准）
    df["ncm_code"] = (
        df["ncm_code_raw"].astype(str).str.replace(".", "", regex=False).str.strip()
    )
    df_8digit = df[df["ncm_code"].str.match(r"^\d{8}$")].copy()

    # 保存全量 8 位 NCM 字典
    catalog_file = PROCESSED_DIR / "ncm_full_catalog.csv"
    df_8digit.to_csv(catalog_file, index=False, encoding="utf-8-sig")
    print(
        f"      解析完成：共提取 {len(df_8digit)} 条 8 位 NCM 编码，已保存至 {catalog_file}"
    )
    return df_8digit


def extract_category_candidates(df_ncm: pd.DataFrame) -> pd.DataFrame:
    """
    基于税则章节（Chapter 85 & 91）和葡萄牙语官方关键词筛选候选 NCM 编码。
    所有筛选结果均标记为 pending_review，等待人工复核确认。
    """
    print("[3/4] 正在为三大消费电子品类筛选候选 NCM 编码...")

    # 定义三大品类的检索规则（葡语关键词 + 常见海关归类前4位章节）
    category_rules = [
        {
            "category_id": "bluetooth_earphones",
            "category_name_en": "Bluetooth Earphones",
            "category_name_cn": "蓝牙耳机",
            "chapter_prefixes": ("8518",),
            "keywords": [
                "auscultador",
                "fone",
                "ouvido",
                "microfone",
                "sem fio",
                "bluetooth",
            ],
            "rule_note": "第8518章：音频设备及耳机/耳塞子目",
        },
        {
            "category_id": "smartwatches",
            "category_name_en": "Smartwatches",
            "category_name_cn": "智能手表",
            "chapter_prefixes": ("8517", "9102"),
            "keywords": [
                "relógio",
                "pulso",
                "vestível",
                "transcepção",
                "dados",
                "rádio",
                "bluetooth",
            ],
            "rule_note": "第8517.62无线收发设备与第9102电子手表交叉归类子目",
        },
        {
            "category_id": "wireless_routers",
            "category_name_en": "Wireless Routers",
            "category_name_cn": "无线路由器",
            "chapter_prefixes": ("8517",),
            "keywords": [
                "roteador",
                "rede",
                "sem fio",
                "transcepção",
                "comutação",
                "wlan",
                "wi-fi",
            ],
            "rule_note": "第8517.62通信网络路由与无线接入设备子目",
        },
    ]

    candidates = []
    retrieved_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for rule in category_rules:
        # 过滤目标税则章节
        subset = df_ncm[df_ncm["ncm_code"].str.startswith(rule["chapter_prefixes"])].copy()

        # 关键词匹配（不区分大小写）
        pattern = "|".join(rule["keywords"])
        matched = subset[
            subset["official_description_pt"].str.contains(
                pattern, case=False, na=False
            )
        ].copy()

        for _, row in matched.iterrows():
            candidates.append(
                {
                    "category_id": rule["category_id"],
                    "category_name_en": rule["category_name_en"],
                    "category_name_cn": rule["category_name_cn"],
                    "ncm_code": row["ncm_code"],
                    "ncm_code_formatted": row.get("ncm_code_raw", row["ncm_code"]),
                    "official_description_pt": row["official_description_pt"],
                    "valid_from": row.get("valid_from", ""),
                    "valid_to": row.get("valid_to", ""),
                    "mapping_confidence": "medium",
                    "review_status": "pending_review",
                    "mapping_reason": rule["rule_note"],
                    "source_id": "SISCOMEX_NCM_OFFICIAL",
                    "retrieved_at": retrieved_time,
                }
            )

    df_candidates = pd.DataFrame(candidates)
    out_file = CONFIG_DIR / "ncm_candidates_review.csv"
    df_candidates.to_csv(out_file, index=False, encoding="utf-8-sig")

    print(
        f"[4/4] 候选编码筛选完成！共生成 {len(df_candidates)} 条候选记录，保存至: {out_file}"
    )
    print("\n各品类候选编码数量统计：")
    print(df_candidates.groupby(["category_id", "category_name_cn"]).size())
    return df_candidates


def main():
    ensure_directories()
    raw_json = fetch_official_ncm_json()
    df_ncm = parse_ncm_records(raw_json)
    extract_category_candidates(df_ncm)
    print("\n[DONE] NCM 字典拉取与候选映射表生成成功！请打开 config/ncm_candidates_review.csv 进行人工审核。")


if __name__ == "__main__":
    main()