#!/usr/bin/env python3
"""A股市场温度计 — 零依赖本地网页工具。

最近 N 个交易日的市场情绪一览：涨停 / 炸板 / 跌停家数、炸板率、
最高连板、两市成交额、上证指数涨跌幅，带走势图与明细表。

数据来源：东方财富涨停池/炸板池/跌停池公开接口（免 key、免登录）
与指数日 K 接口。仅供盘后复盘参考，不构成投资建议。

用法：python3 app.py [--port 8766]，浏览器打开 http://127.0.0.1:8766
"""
import argparse
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

UT = "7eea3edcaed734bea9cbfc24409ed989"
BASE = "https://push2ex.eastmoney.com"
HIS = "https://push2his.eastmoney.com"
STATIC = Path(__file__).parent / "static"
_cache = {}  # days -> (ts, payload)

HEADERS = {  # push2his 对请求头挑剔，用接近浏览器的头并配合重试
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/120.0 Safari/537.36"),
    "Accept": "*/*",
    "Referer": "https://quote.eastmoney.com/",
}


def fetch_json(url, timeout=8, retries=3):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # 东财接口偶发断连，重试几次
            last = e
            time.sleep(0.6 * (i + 1))
    raise last


def fetch_text(url, timeout=8, retries=2):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e
            time.sleep(0.6 * (i + 1))
    raise last


POOL_SORT = {  # 三个池子认的排序字段不一样，写错会返回空池
    "getTopicZTPool": "lbc:desc",
    "getTopicZBPool": "fbt:asc",
    "getTopicDTPool": "fund:asc",
}


def fetch_pool(kind, date_str):
    """返回 (count, pool)：count 优先取接口的 tc，没有时用池子长度。"""
    url = (f"{BASE}/{kind}?ut={UT}&dpt=wz.ztzt&Pageindex=0&pagesize=500"
           f"&sort={POOL_SORT[kind]}&date={date_str}")
    data = fetch_json(url)
    body = data.get("data") or {}
    pool = body.get("pool") or []
    tc = body.get("tc")
    return (tc if isinstance(tc, int) else len(pool)), pool


TX_SYMBOL = {"1.000001": "sh000001", "0.399001": "sz399001"}


def fetch_kline(secid, lmt):
    """指数日 K：返回 [{'date','close','amount'}]，amount 取不到时为 None。

    主源东方财富（带成交额，但 push2his 经常断连，给足重试）；
    兜底腾讯日 K（只有收盘价、无成交额）。两源都失败才抛错。
    """
    url = (f"{HIS}/api/qt/stock/kline/get?secid={secid}"
           "&fields1=f1,f2&fields2=f51,f52,f53,f54,f55,f56,f57"
           f"&klt=101&fqt=0&end=20500101&lmt={lmt}")
    try:
        data = fetch_json(url, retries=6)
        rows = ((data.get("data") or {}).get("klines")) or []
        if rows:
            out = []
            for row in rows:
                f = row.split(",")  # date,open,close,high,low,volume,amount
                out.append({"date": f[0], "close": float(f[2]),
                            "amount": float(f[6])})
            return out
    except Exception:
        pass
    sym = TX_SYMBOL[secid]  # 腾讯兜底：[date,open,close,high,low,volume]
    text = fetch_text(f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
                      f"?param={sym},day,,,{lmt},")
    rows = ((json.loads(text).get("data") or {}).get(sym) or {}).get("day") or []
    return [{"date": r[0], "close": float(r[2]), "amount": None} for r in rows]


def day_pools(date_str):
    """某交易日的涨停/炸板/跌停统计；任一池失败该项记 None，绝不编数。"""
    compact = date_str.replace("-", "")
    zt = zb = dt = zb_rate = max_lbc = None
    try:
        zt, zt_pool = fetch_pool("getTopicZTPool", compact)
        max_lbc = max((x.get("lbc") or 0 for x in zt_pool), default=0) or None
    except Exception:
        pass
    try:
        zb, _ = fetch_pool("getTopicZBPool", compact)
    except Exception:
        pass
    try:
        dt, _ = fetch_pool("getTopicDTPool", compact)
    except Exception:
        pass
    if zt is not None and zb is not None and (zt + zb) > 0:
        zb_rate = round(zb / (zt + zb) * 100, 1)
    return {"zt": zt, "zb": zb, "dt": dt, "zb_rate": zb_rate, "max_lbc": max_lbc}


def temp_payload(days):
    now = time.time()
    hit = _cache.get(days)
    if hit and now - hit[0] < 600:  # 历史数据不变，整表缓存 10 分钟
        return hit[1]
    # 多取几天：算最早一天的涨跌幅需要它的前一日收盘
    sh = fetch_kline("1.000001", days + 5)
    try:
        sz = fetch_kline("0.399001", days + 5)
    except Exception:
        sz = []
    sz_amount = {r["date"]: r["amount"] for r in sz}
    closes = [r["close"] for r in sh]
    rows = []
    for i, r in enumerate(sh):
        if i == 0:
            continue  # 没有前一日收盘，算不了涨跌幅，跳过
        sz_amt = sz_amount.get(r["date"])
        # 两市成交额要两个市场都有成交额才成立，缺一个就记 None（页面显示 -）
        amount_yi = None
        if r["amount"] is not None and sz_amt is not None:
            amount_yi = round((r["amount"] + sz_amt) / 1e8, 1)
        rows.append({
            "date": r["date"],
            "sh_pct": round((r["close"] / closes[i - 1] - 1) * 100, 2),
            "amount_yi": amount_yi,
        })
    rows = rows[-days:]  # K 线日期即交易日，取最近 days 天
    with ThreadPoolExecutor(max_workers=8) as ex:
        pools = list(ex.map(lambda r: day_pools(r["date"]), rows))
    out_days = []
    for r, p in zip(rows, pools):
        out_days.append({
            "date": r["date"],
            "zt": p["zt"], "zb": p["zb"], "dt": p["dt"],
            "zb_rate": p["zb_rate"], "max_lbc": p["max_lbc"],
            "amount_yi": r["amount_yi"], "sh_pct": r["sh_pct"],
        })
    payload = {"days": out_days, "fetched_at": datetime.now().strftime("%H:%M:%S")}
    _cache[days] = (now, payload)
    return payload


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/temp":
            q = parse_qs(u.query)
            try:
                days = int((q.get("days") or ["20"])[0])
            except ValueError:
                days = 20
            days = max(1, min(days, 60))
            try:
                payload = temp_payload(days)
                self._send(200, json.dumps(payload, ensure_ascii=False), "application/json")
            except Exception as e:
                self._send(502, json.dumps({"error": f"数据源暂时不可用: {e}"}, ensure_ascii=False),
                           "application/json")
            return
        path = STATIC / ("index.html" if u.path in ("/", "") else u.path.lstrip("/"))
        if path.is_file() and STATIC in path.parents:
            ctype = "text/html" if path.suffix == ".html" else "application/octet-stream"
            self._send(200, path.read_bytes(), ctype)
            return
        self._send(404, "not found", "text/plain")

    def _send(self, code, body, ctype):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8766)
    args = ap.parse_args()
    print(f"市场温度计已启动: http://127.0.0.1:{args.port}")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
