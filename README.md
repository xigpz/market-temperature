# 🌡️ A股市场温度计

一个**零依赖、免 key、一条命令跑起来**的本地小工具：把最近 N 个交易日的市场情绪
拉成一条曲线——涨停、炸板、跌停、成交额哪天升温哪天退潮，一眼看完。

![Python](https://img.shields.io/badge/Python-3.8+-blue) ![License](https://img.shields.io/badge/License-MIT-green) ![Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)

## 功能

- **最新情绪卡片**：最近交易日的涨停 / 跌停家数、炸板率、最高连板、两市成交额、上证涨跌
- **情绪走势图**：涨停家数（红）与炸板率（橙）双线走势，悬停圆点看当日数值
- **每日明细表**：逐日列出涨停、炸板、跌停、炸板率、最高连板、两市成交额、上证涨跌幅
- **天数可切换**：近 10 / 20 / 30 / 60 个交易日
- **交易日口径可靠**：日期直接取自上证指数日 K（K 线里有的日子才是交易日），不猜节假日
- **缺数据不编数**：某个池子接口失败时该项显示 “-”，不拿别的数据冒充

## 快速开始

```bash
git clone https://github.com/xigpz/market-temperature.git
cd market-temperature
python3 app.py
```

浏览器打开 http://127.0.0.1:8766 即可。就这么简单——**不需要 pip install 任何东西**，只用 Python 标准库。

可选参数：`python3 app.py --port 9000` 换端口。

## 数据来源

| 数据 | 来源 |
|---|---|
| 涨停池 / 炸板池 / 跌停池（按日） | 东方财富公开接口 |
| 指数日 K（交易日、收盘、成交额） | 东方财富公开接口（腾讯日 K 兜底） |

均为公开接口，免注册、免 key。历史数据不变，整表缓存 10 分钟，避免频繁请求。
两市成交额 = 上证指数成交额 + 深证成指成交额（取自指数日 K）；兜底源没有成交额时该项显示 “-”。

## 项目结构

```
market-temperature/
├── app.py            # 后端：数据拉取 + 接口 + 静态服务（仅标准库）
├── static/
│   └── index.html    # 前端单页（原生 JS + 手写 SVG 图表，无框架）
├── LICENSE
└── README.md
```

## 路线图

- [ ] 情绪温度评分（把多项指标合成 0–100 的温度值）
- [ ] 昨日涨停今日表现（晋级率）
- [ ] 明细表导出 CSV
- [ ] Docker 一键部署

姊妹项目：[涨停板复盘助手 limit-up-board](https://github.com/xigpz/limit-up-board)——看单日梯队明细。

有想要的功能欢迎提 Issue，也欢迎 PR。

## 免责声明

本工具仅作盘后复盘与数据整理，数据来自第三方公开接口，不保证实时性与准确性，
**不构成任何投资建议**。股市有风险，入市需谨慎。

## License

MIT
