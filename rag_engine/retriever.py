"""
rag_engine/retriever.py
功能：
巴西跨境电商官方合规法规知识库检索器 (轻量级本地 RAG 检索层)
特性：
1. 严格结构化元数据过滤：按目标品类 (category_id) 与商业模式 (business_mode) 精准锁定适用条文
2. 结合自然语言查询词的相关性打分（支持中/英/葡核心监管关键词匹配）
3. 严禁编造条文：所有返回片段 100% 附带 doc_id、官方机构、法规文号、生效日期、官方链接与适用边界
"""

from pathlib import Path
import json
import re

BASE_DIR = Path(__file__).resolve().parent.parent
REG_JSON_PATH = BASE_DIR / "data" / "regulations" / "official_regulations.json"


def load_regulations() -> list[dict]:
    """加载本地结构化官方合规条文库"""
    if not REG_JSON_PATH.exists():
        raise FileNotFoundError(f"未找到法规知识库文件: {REG_JSON_PATH}")
    return json.loads(REG_JSON_PATH.read_text(encoding="utf-8"))


def retrieve_regulations(
    category_id: str | None = None,
    business_mode: str | None = None,
    query: str = "",
    top_k: int = 5,
) -> list[dict]:
    """
    检索与当前品类、运营模式及用户问题最相关的官方合规条文
    :param category_id: 'bluetooth_earphones' | 'smartwatches' | 'wireless_routers' | None
    :param business_mode: 'cross_border_b2c' | 'general_trade_b2b' | 'local_fulfillment' | None
    :param query: 自然语言提问（如 "蓝牙耳机 50美元 关税" 或 "ANATEL 认证"）
    :param top_k: 返回条文数量上限
    """
    docs = load_regulations()
    filtered = []

    for doc in docs:
        # 1. 元数据硬过滤：品类匹配
        if category_id and category_id != "all":
            if category_id not in doc.get("applicable_categories", []):
                continue

        # 2. 元数据硬过滤：商业模式匹配
        if business_mode and business_mode != "all":
            if business_mode not in doc.get("applicable_modes", []):
                continue

        # 3. 关键词相关性评分
        score = 1.0  # 基础分
        if query and query.strip():
            q_lower = query.lower()
            # 提取中英文关键词片段
            tokens = [t for t in re.split(r"[\s,，。？?、;；:：/]+", q_lower) if len(t) >= 2]
            searchable_text = " ".join(
                [
                    doc.get("authority", ""),
                    doc.get("regulation_code", ""),
                    doc.get("title", ""),
                    doc.get("summary_cn", ""),
                    " ".join(doc.get("actionable_checklist", [])),
                    doc.get("boundary_note", ""),
                ]
            ).lower()

            for tok in tokens:
                if tok in searchable_text:
                    score += 2.0
            # 若整句包含关键监管词（如 anatel, lgpd, 关税, 退货, 电池），额外加权
            boost_terms = ["anatel", "lgpd", "anpd", "remessa", "icms", "cdc", "siscomex", "关税", "认证", "退货", "电池", "隐私", "网络安全"]
            for bt in boost_terms:
                if bt in q_lower and bt in searchable_text:
                    score += 3.0

        doc_copy = doc.copy()
        doc_copy["relevance_score"] = round(score, 2)
        filtered.append(doc_copy)

    # 按相关性得分降序排列
    filtered.sort(key=lambda x: x["relevance_score"], reverse=True)
    return filtered[:top_k]