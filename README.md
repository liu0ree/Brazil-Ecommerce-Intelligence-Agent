# 🇧🇷 Brazil E-commerce Intelligence Agent
**巴西跨境电商市场机会与合规智能分析系统（Data-Decoupled Commercial & Compliance Intelligence System）**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![DuckDB](https://img.shields.io/badge/Database-DuckDB-yellow.svg)](https://duckdb.org/)
[![Streamlit](https://img.shields.io/badge/Frontend-Streamlit-red.svg)](https://streamlit.io/)
[![Tests](https://img.shields.io/badge/Pytest-10%20Passed-brightgreen.svg)](#testing)

##  项目背景与商业目标 (Business Objective)
巴西拥有拉美最大的电商消费群体，但同时具备全球最复杂的关税阶梯（Remessa Conforme）与电信/数据准入壁垒（ANATEL、LGPD）。本项目面向中国消费电子出海企业与跨境投资研究团队，针对三大核心品类——**蓝牙耳机 (`NCM 85183000`)、智能手表 (`NCM 85176272`)、无线路由器 (`NCM 85176241`)**——提供从宏观海关需求测算、可解释机会评分、法规合规预审到单品单位经济（UE）模拟的全链路决策支持。

---

## 核心系统架构（确定性计算与大模型严格解耦）

为彻底消除大语言模型在财务、税率与统计分析中的“数字幻觉”，系统采用 **4 层解耦架构**：

```text
[一级官方数据源] Siscomex NCM API  +  UN Comtrade API  +  巴西官方现行法规库 (ANATEL/LGPD/RFB/CDC)
                                      │
                                      ▼
[数据清洗与存储] Parquet 列式存储  ──▶  本地 DuckDB 分析数据库 (brazil_intel.duckdb, 只读安全拦截)
                                      │
        ┌─────────────────────────────┼─────────────────────────────┐
        ▼                             ▼                             ▼
[Market Engine]                [Compliance RAG]              [Growth & UE Engine]
• YoY / CAGR / 中国份额        • 品类+模式元数据硬过滤       • Remessa Conforme $50税阶
• CR3 / CR5 / HHI 集中度       • 官方文号与核查清单溯源      • 本地仓复合税负与净利模拟
• 可解释 MOS 机会评分模型
        └─────────────────────────────┼─────────────────────────────┘
                                      ▼
[交互与研究助手] Streamlit 6页面交互工作台 + 工具调用轨迹可溯源 AI Research Agent + 一键报告导出