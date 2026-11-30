# ROADMAP.md

## 当前所处阶段
- **Current Phase**: Phase 3（市场可视化工作台 Streamlit MVP）[进行中]
- **Last Updated**: 2026-11-30

## 阶段规划与验收标准

### Phase 0: 环境搭建 [已完成]
- [x] 确定技术架构与目录结构
- [x] 创建 `brazil_agent` Conda 环境（Python 3.11）并安装基础依赖
- [x] 初始化 Git 仓库与持久化交接文档
- **验收标准**: Python 环境正常运行，基础依赖导入无报错。（已验收）

### Phase 1: 官方数据获取与商品分类 [已完成]
- [x] 接入 Siscomex 官方 NCM 分类 JSON 接口并落盘全量 8 位编码表
- [x] 建立三大品类的 NCM 候选映射表并完成人工分级审核（锁定 `85183000`、`85176272`、`85176241` 为 `approved`）
- [x] 接入 UN Comtrade 官方 API 拉取 2022–2025 年巴西进口数据与国家字典并建立数据源注册表 `docs/DATA_SOURCES.md`
- **验收标准**: 能够基于审核通过的 NCM 编码查询真实进口记录，所有编码具有来源与审核状态。（已验收）

### Phase 2: 数据清洗与市场分析引擎 [已完成]
- [x] 清洗原始贸易数据并转换为 Parquet + 本地 DuckDB 数据库（`brazil_intel.duckdb`）
- [x] 实现进口规模、YoY/CAGR、中国份额、CR3/CR5/HHI 及单位价值确定性计算引擎（`market_engine/import_analysis.py`）
- [x] 实现可解释 MOS 市场机会评分模型（`market_engine/opportunity_score.py`），支持缺失维度重归一化
- [x] 编写 `pytest` 单元测试并全部通过（5 passed）
- **验收标准**: 输入商品品类及时间范围，返回可复现的市场指标与可解释评分。（已验收）

### Phase 3: 市场可视化工作台 (Streamlit MVP) [进行中]
- [ ] 安装 `streamlit` 与 `plotly` 并更新 `requirements.txt`
- [ ] 构建 Overview 首页（`app/Home.py`）、Market Trends 趋势页（`app/pages/1_Market_Trends.py`）与 Opportunity Comparison 评分模拟页（`app/pages/2_Opportunity_Comparison.py`）
- [ ] 本地浏览器启动验证交互筛选、权重滑块与 CSV 导出功能
- **验收标准**: 用户无需修改代码即可完成市场趋势分析与权重敏感性模拟，前端展示与后台计算结果一致。

### Phase 4: 商品与竞品数据 (电商数据接入) [下一步]
- [ ] 调研并接入 Mercado Livre 官方 API / 合法商品样本，清洗商品名称、品牌与价格
- [ ] 分析真实价格带分布、品牌定位与功能卖点，补全 MOS 评分中的竞争吸引力 `K` 维

### Phase 5: 法规知识库与 RAG
- [ ] 采集 ANATEL、LGPD/ANPD、Siscomex、CDC 等官方文件并记录版本与生效日期
- [ ] 搭建本地文本切分与向量检索库，实现带官方来源链接与适用条件的合规预审清单

### Phase 6: 增长分析与 AI Research Agent
- [ ] 实现单位经济模型（UE）、增长情景模拟与小规模市场验证（A/B 测试）设计模板
- [ ] 建立多供应商 LLM 抽象层（`LLMProvider`），开发调用本地计算工具与法规检索的自然语言研究助手

### Phase 7: 报告导出、测试与 GitHub 发布
- [ ] 自动化生成结构化商业研究报告（支持网页预览、Markdown / PDF / CSV 导出）
- [ ] 完善 `README.md`、数据字典、系统架构文档，脱敏检查后发布至 GitHub