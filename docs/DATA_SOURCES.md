# 数据源注册表 (Data Source Registry)

| source_id | source_name | source_url | source_type | reliability_level | coverage | limitations |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `SISCOMEX_NCM_OFFICIAL` | 巴西 Siscomex 官方 NCM 分类接口 | `https://portalunico.siscomex.gov.br/classif/api/publico/nomenclatura/download/json` | 政府官方 API | 一级（政府官方） | 2022–2026 最新税则 | 85183000 未细分有线与无线耳机；85176272 含低速蓝牙 IoT 模组。 |
| `UN_COMTRADE_HS6_ANNUAL` | 联合国 UN Comtrade 6位 HS 年度贸易统计 | `https://comtradeapi.un.org/public/v1/preview/C/A/HS` | 国际组织官方 API | 一级（国际组织官方） | 2022–2025 全量国家 | HS 851762 同时包含智能穿戴与无线通信路由设备，需结合 8 位 NCM 拆分。 |
| `UN_COMTRADE_TARIFFLINE_8DIGIT_CN` | 联合国 UN Comtrade 8位国家税目明细 (中国) | `https://comtradeapi.un.org/public/v1/previewTariffline/C/A/HS` | 国际组织官方 API | 一级（国际组织官方） | 2022–2025 中国对巴西出口 | 公开预览接口单次上限 500 条，85183000 在 2022–2024 年因运输方式拆分触及 500 条上限，已与 HS6 口径交叉校准。 |