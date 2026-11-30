"""
database/connection.py
功能：
1. 初始化并连接本地 DuckDB 分析数据库 (data/processed/brazil_intel.duckdb)
2. 将清洗后的 Parquet 事实表与 CSV 维度表注册为标准 SQL 表，供分析引擎与后续 AI Agent 安全查询
"""

from pathlib import Path
import duckdb
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BASE_DIR / "config"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
DB_PATH = PROCESSED_DIR / "brazil_intel.duckdb"


def get_connection(read_only: bool = False) -> duckdb.DuckDBPyConnection:
    """获取 DuckDB 数据库连接"""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(DB_PATH), read_only=read_only)


def init_database() -> None:
    """构建核心维度表与事实表"""
    con = get_connection(read_only=False)

    # 1. 创建维度表：dim_ncm_mapping
    ncm_csv = CONFIG_DIR / "ncm_mapping.csv"
    if ncm_csv.exists():
        con.execute(f"""
            CREATE OR REPLACE TABLE dim_ncm_mapping AS
            SELECT * FROM read_csv_auto('{ncm_csv.as_posix()}', types={{'ncm_code': 'VARCHAR'}});
        """)

    # 2. 创建维度表：dim_product_category（基于审核通过的品类去重提取）
    con.execute("""
        CREATE OR REPLACE TABLE dim_product_category AS
        SELECT DISTINCT
            category_id,
            category_name_en,
            category_name_cn,
            'Consumer Electronics' AS parent_category,
            'active' AS active_status
        FROM dim_ncm_mapping
        WHERE review_status = 'approved';
    """)

    # 3. 创建事实表：fact_import_hs6_annual（6位 HS 全量国家年度汇总）
    hs6_pq = PROCESSED_DIR / "fact_import_hs6_annual.parquet"
    if hs6_pq.exists():
        con.execute(f"""
            CREATE OR REPLACE TABLE fact_import_hs6_annual AS
            SELECT * FROM read_parquet('{hs6_pq.as_posix()}');
        """)

    # 4. 创建事实表：fact_import_ncm8_china（8位 NCM 中国对巴西出口明细）
    ncm8_pq = PROCESSED_DIR / "fact_import_ncm8_china.parquet"
    if ncm8_pq.exists():
        con.execute(f"""
            CREATE OR REPLACE TABLE fact_import_ncm8_china AS
            SELECT * FROM read_parquet('{ncm8_pq.as_posix()}');
        """)

    tables = con.execute("SHOW TABLES").fetchall()
    print(f"[DB OK] DuckDB 数据库初始化完成: {DB_PATH}")
    print(f"        已注册数据表: {[t[0] for t in tables]}")
    con.close()


def run_safe_select(sql: str) -> pd.DataFrame:
    """安全只读查询接口（严格限制仅允许 SELECT / WITH 查询，禁止写操作）"""
    cleaned = sql.strip().upper()
    if not (cleaned.startswith("SELECT") or cleaned.startswith("WITH")):
        raise PermissionError("安全策略拦截：仅允许执行只读 SELECT / WITH 查询语句。")
    forbidden = ["DROP ", "DELETE ", "UPDATE ", "INSERT ", "ALTER ", "CREATE ", "TRUNCATE "]
    if any(kw in cleaned for kw in forbidden):
        raise PermissionError("安全策略拦截：查询中包含禁止的 DDL/DML 关键字。")

    con = get_connection(read_only=True)
    try:
        return con.execute(sql).df()
    finally:
        con.close()


if __name__ == "__main__":
    init_database()