# local_tdx：本地通达信数据封装（L1）

本目录把本地通达信（TdxW 安装目录、vipdoc、TQ-Local HTTP 服务）和少量东财补数封装成项目数据层。
厂商库（mootdx 等）只许在 `datasource/` import（`tests/test_architecture_layers.py` 钉死）；路径常量在 `core/paths.py`。
快照模式（`CUSTOS_DATA_SNAPSHOT`）下读到禁带日期的 K 线会当场报错（见 `governance/data/MINING_SNAPSHOT_DESIGN.md`）。

| 模块 | 职责 |
|---|---|
| `local_tdx_data.py` | 日线读取总入口：vipdoc 本地日线、`get_ohlcv_table`（默认前复权）、在线兜底、财务 Affair |
| `adjust_factors.py` | 前复权因子：按通达信权息（xdxr）本地计算并缓存 |
| `wdz_history.py` | 微盛 WDZ 历史五分钟线只读按需加载：纯 Python 解密/解压、点名证券、5 分钟合成 60 分钟；`scan_wdz_file` 只列证券不解价格；校验末块偏移尾标，块 / 段边界与段尾异常一律报错（v0.692）；密钥只从显式文件读取，不执行厂商转换程序、不写回 WDZ / TDX |
| `minute_bars.py` | 分钟线公共件（v0.693）：60 分钟时段划分 `session_of`（WDZ `to_60m` 同用）、5 分钟 → 60 分钟向量化合成与部分根合并、通达信 `.lc5` 只读解析 |
| `tq_http.py` | TQ-Local HTTP JSON-RPC 薄封装（`http://127.0.0.1:17709/`，需 TdxW 运行） |
| `tq_sector.py` | TQ 板块数据：板块成分、行业映射、板块名称表 |
| `tdx_block_files.py` | 通达信本地板块 / 行业文件解析（纯格式解析） |
| `stock_names.py` | 股票名称表：多源获取 + 带时效的缓存，ST 识别依据；残缺表不得覆盖完整缓存 |
| `compass_amv.py` | 指南针 0AMV 日线 `day.vdat` 解析（研究 / 回填，live 不用） |
| `fetch_sector_index_history.py` | 板块 / 行业指数（880xxx）日线收盘价缓存，与 `sector_members.json` 成分映射 |
| `fetch_market_cap.py` | 东财估值分析表 → 股本变动事件台账（point-in-time 市值） |
| `fetch_pit_financials.py` | 东财业绩报表 → 以公告日为可见日的财务台账 |
| `fetch_company_profile.py` | 东财 F10 公司概况 → 公司地位关键词台账 |

数据口径（复权、vipdoc 与在线源差异、已知坑）见 `governance/data/`。
