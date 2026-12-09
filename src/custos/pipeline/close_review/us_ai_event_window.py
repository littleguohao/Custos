# -*- coding: utf-8 -*-
"""美股 AI 事件 × A 股异动窗口（TODO #139，v0.676；owner 2026-12-02 / 2026-12-09 定口径）。

每个美股 AI 事件（``us_market_news.classify`` 判为「AI 产业」「AI+」的消息）看 A 股在消息前 50 根、消息后 5 根的表现，
不预设对应表，由市场选出对象（owner：对应由市场选出、原不相关的标的会突然变成对应，且消息常滞后）：

- **消息日**：消息发布后 A 股第一个能反应的交易日——交易日 15:00 前发布算当天，否则算下一个交易日。
- **对象**：消息日起 5 根内进过板块涨幅榜（行业 + 概念）前 10 的板块；这些板块的成分股里，同一窗口内出现异动的个股，
  按窗口涨幅取前 20 只。
- **异动**：涨停（``code_utils.is_limit_up``）、放量（通达信量比 ≥2，``indicators.vol_ratio``）、突破（收盘创 60 日新高）。
  板块指数只有收盘价，只看突破。
- **起点**：消息日前 50 根里最低收盘之后的第一根异动 K；``lead_bars`` = 起点 − 消息日（交易日数，负数 = 消息前已经在动）。
- **两段落台账**：消息日 1700 写 ``pre``（截至消息日）；消息日起第 5 根（含消息日）的 1700 写 ``post``（截至该日）。
  同一天的多个事件共用同一组对象（对象按市场选，不按事件选），所以台账分两类行：``event``（每个事件一行）与
  ``mover``（每个消息日 × 阶段 × 对象一行）；挖掘时按消息日关联。

纪律：只展示与留台账，**不影响交易权限，不进任何判定**；live 零 LLM；作证据须另立研究单元预注册。
台账 append-only（每日首写快照），唯一写入口 ``append_rows``；1700 报告里本节旁路隔离，任何异常只 WARN。

回填（owner 2026-12-09「可以补一些」）::

    uv run python -m custos.pipeline.close_review.us_ai_event_window --backfill --start 2026-10-01 --end 2026-12-08
    # 当天规范化新闻缺失时再补财联社快讯（经 Kimi Work 插件，耗 credits；最多 --max-fetch-days 个日历日）
    uv run python -m custos.pipeline.close_review.us_ai_event_window --backfill --start ... --end ... --fetch-cls

回填和 1700 走同一套代码：逐个交易日先写当日 ``pre``，再写 4 根前消息日的 ``post``，所有读数只用截至当日的 K 线。
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Callable, Optional

import numpy as np

from custos.core.code_utils import bare_code, is_ashare_stock, is_limit_up
from custos.core.contracts import require
from custos.core.indicators import pct_change, vol_ratio
from custos.core.paths import (
    CN_TZ,
    RSS_SOURCE_REGISTRY_FILE,
    SECTOR_DAILY_RANK_DIR,
    SECTOR_INDEX_DIR,
    SECTOR_MEMBERS_FILE,
    US_AI_EVENT_CACHE,
    US_AI_EVENT_LEDGER,
    append_jsonl,
    backup_ledger_daily,
    cn_now,
    iter_jsonl,
    read_json,
    read_json_or,
    write_json,
)

SCHEMA = "us_ai_event_window/v1"
PRE_BARS = 50  # 消息前 50 根（owner 2026-12-02）
POST_BARS = 5  # 消息后 5 根，含消息日（owner 2026-12-02）
TOP_SECTORS = 10  # 板块涨幅榜前 10（owner 2026-12-09「可以」）
TOP_STOCKS = 20  # 成分股异动按窗口涨幅前 20（同上）
VOL_SURGE = 2.0  # 放量 = 通达信量比 ≥2（同上）
BREAKOUT_BARS = 60  # 突破 = 收盘创 60 日新高（同上）
REACT_CUTOFF = "15:00"  # 交易日这之前发布 ⇒ 当天就是消息日
EVENT_CATEGORIES = ("AI 产业", "AI+")
NEWS_MAX_ITEMS = 50  # 台账收全部候选（报告节「美股重要动态」只展示 5 条）
SHOW_SECTORS = 10
SHOW_STOCKS = 10
SHOW_POST = 5
ENV_SKIP = "CUSTOS_SKIP_US_AI_EVENT"
LIVE_BARS = 400  # 1700 个股日线根数
LEDGER = US_AI_EVENT_LEDGER


# ---------------------------------------------------------------------------
# 数据面（测试注入合成数据；生产默认读本地）
# ---------------------------------------------------------------------------


@dataclass
class Data:
    """全部输入。``days`` = A 股交易日（上证日线日期，升序）；其余为按代码 / 日期取数的函数。"""

    days: list[str]
    news: Callable[
        [str, str], list[dict[str, Any]]
    ]  # (日历日, "0905"/"1700") → 已分类去重的美股消息
    rank: Callable[
        [str], list[dict[str, Any]]
    ]  # 交易日 → 板块涨幅榜 [{code, name, pct}]（缺 ⇒ []）
    members: dict[str, list[str]]  # 板块 → 成分股裸码
    stock_bars: Callable[
        [str], Optional[dict[str, Any]]
    ]  # 代码 → {dates, close, volume}（前复权）
    sector_closes: Callable[[str], list[tuple[str, float]]]  # 板块 → [(日期, 收盘)]
    stock_names: dict[str, str] = field(default_factory=dict)
    _cache: dict[str, Any] = field(default_factory=dict)

    def bars(self, code: str) -> Optional[dict[str, Any]]:
        if code not in self._cache:
            self._cache[code] = self.stock_bars(code)
        return self._cache[code]


def _default_news(fetch_cls: bool = False, max_fetch_days: int = 0) -> Callable:
    from custos.datasource.news.us_market_news import build_us_market_report  # noqa: PLC0415

    fetched: dict[str, Optional[list]] = {}
    budget = {"left": int(max_fetch_days)}

    def news(day: str, session: str) -> list[dict[str, Any]]:
        rep = build_us_market_report(day, session, max_items=NEWS_MAX_ITEMS)
        if (
            rep.get("status") == "unavailable"
            and rep.get("reason") == "normalized_news_unavailable"
            and fetch_cls
        ):
            if day not in fetched:
                fetched[day] = _cls_rows(day, budget)
            rows = fetched[day]
            if rows is not None:
                rep = build_us_market_report(
                    day, session, rows=rows, max_items=NEWS_MAX_ITEMS
                )
        return list(rep.get("items") or [])

    return news


def _cls_rows(day: str, budget: dict[str, int]) -> Optional[list[dict[str, Any]]]:
    """回填补数：取 ``day`` 的财联社快讯（上一交易日 15:00 ~ 当日 17:00，同采集器口径），转成规范化新闻行；缓存到
    ``US_AI_EVENT_CACHE``。超出补数天数预算 ⇒ None。只有财联社，没有 RSS 英文源。"""
    path = US_AI_EVENT_CACHE / f"cls_{day}.json"
    cached = read_json_or(path, None)
    if isinstance(cached, list):
        return cached
    if budget["left"] <= 0:
        return None
    budget["left"] -= 1
    from custos.core.runtime_guards import previous_confirmed_trading_day  # noqa: PLC0415
    from custos.datasource import kimiwork_data  # noqa: PLC0415
    from custos.datasource.news.rss_collector import parse_cls_telegraphs  # noqa: PLC0415

    prev = (
        previous_confirmed_trading_day(day)
        or (date.fromisoformat(day) - timedelta(days=3)).isoformat()
    )
    start = datetime.fromisoformat(f"{prev}T15:00:00").replace(tzinfo=CN_TZ)
    end = datetime.fromisoformat(f"{day}T17:00:00").replace(tzinfo=CN_TZ)
    reg = read_json(RSS_SOURCE_REGISTRY_FILE, {}) or {}
    srcs = reg.get("sources", reg) if isinstance(reg, dict) else reg
    src = next(
        (
            s
            for s in srcs or []
            if isinstance(s, dict) and s.get("type") == "kimiwork_cls"
        ),
        None,
    )
    if src is None:
        raise RuntimeError("RSS 源注册表里没有 kimiwork_cls 源，无法补财联社")
    entries = kimiwork_data.cls_telegraphs(
        limit=100, start=int(start.timestamp()), end=int(end.timestamp()), max_pages=30
    )
    rows = parse_cls_telegraphs(entries, src, cn_now().isoformat(timespec="seconds"))
    write_json(path, rows)
    return rows


def _default_rank(compute_missing: bool) -> Callable[[str], list[dict[str, Any]]]:
    ctx_box: dict[str, Any] = {}

    def rank(day: str) -> list[dict[str, Any]]:
        payload = read_json_or(SECTOR_DAILY_RANK_DIR / f"{day}.json", None)
        if not isinstance(payload, dict) and compute_missing:
            from custos.pipeline.market_timing import sector_daily_rank as sdr  # noqa: PLC0415

            if "ctx" not in ctx_box:
                ctx_box["ctx"] = sdr._default_ctx(
                    argparse.Namespace(
                        include_types=",".join(sdr.DEFAULT_INCLUDE_TYPES)
                    )
                )
            payload = sdr.build_day(day, ctx_box["ctx"], top=TOP_SECTORS)
        if not isinstance(payload, dict):
            return []
        return [r for r in payload.get("gainers_top") or [] if isinstance(r, dict)][
            :TOP_SECTORS
        ]

    return rank


def _default_members() -> dict[str, list[str]]:
    from custos.pipeline.market_timing.sector_daily_rank import normalize_member_keys  # noqa: PLC0415

    raw = normalize_member_keys(read_json(SECTOR_MEMBERS_FILE, {}) or {})
    return {k: sorted({bare_code(c) for c in (v or [])}) for k, v in raw.items()}


def _default_stock_bars(
    since: Optional[str],
) -> Callable[[str], Optional[dict[str, Any]]]:
    from custos.datasource.local_tdx import local_tdx_data  # noqa: PLC0415

    # 1700 只需近 400 根（前 50 根 + 60 日新高回看 + 后 5 根，留余量）；回填给 since 时取全历史再从 since 截
    count = LIVE_BARS if since is None else 100000

    def bars(code: str) -> Optional[dict[str, Any]]:
        try:
            df = local_tdx_data.get_ohlcv_table(code, count=count)
        except Exception:  # noqa: BLE001 —— 单票缺失不拖垮整节
            return None
        if df is None or df.empty:
            return None
        ds = [str(d)[:10] for d in df["date"]]
        k = 0 if since is None else bisect.bisect_left(ds, since)
        return {
            "dates": ds[k:],
            "close": df["close"].astype(float).to_numpy()[k:],
            "volume": df["volume"].astype(float).to_numpy()[k:],
        }

    return bars


def _default_sector_closes(code: str) -> list[tuple[str, float]]:
    from custos.pipeline.market_timing.sector_daily_rank import read_close_series  # noqa: PLC0415

    path = SECTOR_INDEX_DIR / f"{code}.csv"
    if not path.exists():
        alt = sorted(SECTOR_INDEX_DIR.glob(f"{code}.*.csv"))
        if not alt:
            return []
        path = alt[0]
    return read_close_series(path)


def default_data(
    *,
    since: Optional[str] = None,
    fetch_cls: bool = False,
    max_fetch_days: int = 0,
    compute_missing_rank: bool = True,
) -> Data:
    """生产数据面。``since`` = 个股日线只留该日起（回填控内存）；``fetch_cls`` = 规范化新闻缺失时补财联社。"""
    from custos.datasource.local_tdx import local_tdx_data, stock_names  # noqa: PLC0415

    idx = local_tdx_data.get_ohlcv_table("999999", count=100000)
    days = (
        sorted({str(d)[:10] for d in idx["date"]})
        if idx is not None and not idx.empty
        else []
    )
    names, _meta = stock_names.load_cache()
    return Data(
        days=days,
        news=_default_news(fetch_cls, max_fetch_days),
        rank=_default_rank(compute_missing_rank),
        members=_default_members(),
        stock_bars=_default_stock_bars(since),
        sector_closes=_default_sector_closes,
        stock_names={bare_code(k): str(v) for k, v in (names or {}).items()},
    )


# ---------------------------------------------------------------------------
# 事件与消息日
# ---------------------------------------------------------------------------


def message_day(published_at: str, days: list[str]) -> Optional[str]:
    """消息日：交易日 ``REACT_CUTOFF`` 前发布 ⇒ 当天；否则（含非交易日）⇒ 下一个交易日；下一个交易日还没有 K 线 ⇒ None。"""
    try:
        t = datetime.fromisoformat(str(published_at).replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=CN_TZ)
    t = t.astimezone(CN_TZ)
    d = t.date().isoformat()
    i = bisect.bisect_left(days, d)
    if i < len(days) and days[i] == d and t.strftime("%H:%M") < REACT_CUTOFF:
        return d
    j = bisect.bisect_right(days, d)
    return days[j] if j < len(days) else None


def _event_id(item: dict[str, Any]) -> str:
    """新闻行自带 item_id 就用它；没有 ⇒ 规范化标题的摘要。"""
    if item.get("item_id"):
        return str(item["item_id"])
    norm = re.sub(r"\W+", "", str(item.get("title") or "").lower())
    return hashlib.sha256(norm.encode()).hexdigest()[:16]


def events_for(day: str, data: Data) -> list[dict[str, Any]]:
    """消息日为 ``day`` 的美股 AI 事件（AI 产业 / AI+）。读上一交易日到当天每个日历日的 0905 与 1700 两个窗口。"""
    days = data.days
    i = days.index(day)
    first = date.fromisoformat(days[i - 1] if i else day)
    out: dict[str, dict[str, Any]] = {}
    d = first
    while d.isoformat() <= day:
        for session in ("0905", "1700"):
            for it in data.news(d.isoformat(), session):
                if it.get("category") not in EVENT_CATEGORIES:
                    continue
                if message_day(str(it.get("published_at") or ""), days) != day:
                    continue
                eid = _event_id(it)
                out.setdefault(
                    eid,
                    {
                        "event_id": eid,
                        "published_at": str(it.get("published_at") or ""),
                        "title": str(it.get("title") or ""),
                        "category": str(it.get("category") or ""),
                        "domain": str(it.get("domain") or ""),
                        "entity": str(it.get("entity") or ""),
                        "news_kind": str(it.get("kind") or ""),
                        "event_label": str(it.get("event_label") or ""),
                        "source_ids": [str(x) for x in it.get("source_ids") or []],
                    },
                )
        d += timedelta(days=1)
    return sorted(out.values(), key=lambda e: (e["published_at"], e["event_id"]))


# ---------------------------------------------------------------------------
# 异动与起点
# ---------------------------------------------------------------------------


def anomaly_kinds(code: str, close: Any, volume: Any, t: int) -> list[str]:
    """第 t 根的异动：涨停 / 放量（量比 ≥ VOL_SURGE）/ 突破（收盘 > 前 BREAKOUT_BARS 根最高收盘）。``volume=None`` ⇒ 不看量与涨停（板块指数）。"""
    ks: list[str] = []
    if volume is not None and t >= 1:
        chg = pct_change(float(close[t]), float(close[t - 1]), digits=2)
        if chg is not None and is_limit_up(code, chg):
            ks.append("涨停")
    if volume is not None and t >= 5:
        r = vol_ratio(volume, t, 5)
        if r is not None and r >= VOL_SURGE:
            ks.append("放量")
    if t >= BREAKOUT_BARS and float(close[t]) > float(
        np.max(close[t - BREAKOUT_BARS : t])
    ):
        ks.append("突破")
    return ks


def _reading(
    code: str,
    dates: list[str],
    close: Any,
    volume: Any,
    day: str,
    upto: str,
    pos: dict[str, int],
    *,
    need_reaction: bool,
) -> Optional[dict[str, Any]]:
    """单对象读数（只用截至 ``upto`` 的 K 线）。``need_reaction`` ⇒ 消息日起到 upto 没有异动就返回 None（个股的入选条件）。"""
    m = bisect.bisect_left(dates, day)
    e = bisect.bisect_right(dates, upto) - 1
    if m >= len(dates) or dates[m] > upto or m < 2 or e < m:
        return None
    reaction = sorted(
        {k for t in range(m, e + 1) for k in anomaly_kinds(code, close, volume, t)}
    )
    if need_reaction and not reaction:
        return None
    a = max(0, m - PRE_BARS)
    low = a + int(np.argmin(close[a:m]))
    start, start_kinds = None, []
    for t in range(low, e + 1):
        ks = anomaly_kinds(code, close, volume, t)
        if ks:
            start, start_kinds = t, ks
            break
    lead = None
    if start is not None:
        sd = dates[start]
        lead = (pos[sd] - pos[day]) if sd in pos and day in pos else start - m
    base = float(close[m - 1])
    pre_base = float(close[m - 1 - PRE_BARS]) if m - 1 - PRE_BARS >= 0 else None
    return {
        "reaction_kinds": reaction,
        "start_date": dates[start] if start is not None else None,
        "start_kinds": start_kinds,
        "lead_bars": lead,
        "low_date": dates[low],
        "ret_pre50": round(base / pre_base - 1, 4) if pre_base else None,
        "ret_window": round(float(close[e]) / base - 1, 4) if base else None,
    }


def movers(day: str, stage: str, data: Data) -> dict[str, Any]:
    """``stage``：``pre`` = 截至消息日；``post`` = 截至消息日起第 POST_BARS 根。返回 {as_of, sectors, stocks} 或 {reason}。"""
    days = data.days
    pos = {d: i for i, d in enumerate(days)}
    i = pos[day]
    j = i if stage == "pre" else i + POST_BARS - 1
    if j >= len(days):
        return {"reason": "window_not_complete"}
    upto = days[j]
    secs: dict[str, dict[str, Any]] = {}
    for d in days[i : j + 1]:
        for r in data.rank(d)[:TOP_SECTORS]:
            code = bare_code(str(r.get("code") or ""))
            if not code:
                continue
            s = secs.setdefault(
                code,
                {"code": code, "name": str(r.get("name") or code), "rank_days": []},
            )
            s["rank_days"].append(
                {"date": d, "rank": r.get("rank"), "pct": r.get("pct")}
            )
    if not secs:
        return {"as_of": upto, "reason": "no_sector_rank"}
    sectors = []
    for code, s in secs.items():
        cl = [(d, c) for d, c in data.sector_closes(code) if d <= upto]
        rd = (
            _reading(
                code,
                [d for d, _ in cl],
                np.asarray([c for _, c in cl], float),
                None,
                day,
                upto,
                pos,
                need_reaction=False,
            )
            if cl
            else None
        )
        sectors.append({**s, "sectors": [], **(rd or _empty_reading())})
    sectors.sort(
        key=lambda x: (
            -(x["ret_window"] if x["ret_window"] is not None else -9.0),
            x["code"],
        )
    )
    sec_of: dict[str, list[str]] = {}
    for code in secs:
        for c in data.members.get(code) or []:
            sec_of.setdefault(c, []).append(secs[code]["name"])
    stocks = []
    for c, names in sorted(sec_of.items()):
        if not is_ashare_stock(c):
            continue
        b = data.bars(c)
        if not b:
            continue
        rd = _reading(
            c,
            list(b["dates"]),
            b["close"],
            b["volume"],
            day,
            upto,
            pos,
            need_reaction=True,
        )
        if rd is None:
            continue
        stocks.append(
            {
                "code": c,
                "name": data.stock_names.get(c, c),
                "sectors": names,
                "rank_days": [],
                **rd,
            }
        )
    stocks.sort(
        key=lambda x: (
            -(x["ret_window"] if x["ret_window"] is not None else -9.0),
            x["code"],
        )
    )
    return {"as_of": upto, "sectors": sectors, "stocks": stocks[:TOP_STOCKS]}


def _empty_reading() -> dict[str, Any]:
    return {
        "reaction_kinds": [],
        "start_date": None,
        "start_kinds": [],
        "lead_bars": None,
        "low_date": None,
        "ret_pre50": None,
        "ret_window": None,
    }


# ---------------------------------------------------------------------------
# 台账（append-only，唯一写入口 append_rows）
# ---------------------------------------------------------------------------


def _key(row: dict[str, Any]) -> tuple[str, ...]:
    if row.get("row_type") == "event":
        return ("event", str(row.get("message_day")), str(row.get("event_id")))
    return (
        "mover",
        str(row.get("message_day")),
        str(row.get("stage")),
        str(row.get("obj_type")),
        str(row.get("code")),
    )


def ledger_rows() -> list[dict[str, Any]]:
    return (
        [r for r in iter_jsonl(LEDGER) if isinstance(r, dict)]
        if LEDGER.exists()
        else []
    )


def append_rows(rows: list[dict[str, Any]]) -> int:
    """逐行 ``contracts.require`` 后追加；同键已存在 ⇒ 跳过（幂等，1700 可能重跑）。返回本次写入行数。"""
    if not rows:
        return 0
    seen = {_key(r) for r in ledger_rows()}
    new = []
    for r in rows:
        require(
            "us_ai_event_row" if r.get("row_type") == "event" else "us_ai_mover_row", r
        )
        k = _key(r)
        if k in seen:
            continue
        seen.add(k)
        new.append(r)
    if new:
        backup_ledger_daily(LEDGER, "美股 AI 事件台账")
        append_jsonl(LEDGER, new)
    return len(new)


def _event_rows(
    day: str, events: list[dict[str, Any]], now: str
) -> list[dict[str, Any]]:
    return [
        {
            "schema": SCHEMA,
            "row_type": "event",
            "message_day": day,
            **e,
            "recorded_at": now,
        }
        for e in events
    ]


def _mover_rows(
    day: str, stage: str, mv: dict[str, Any], now: str
) -> list[dict[str, Any]]:
    out = []
    for obj_type, key in (("sector", "sectors"), ("stock", "stocks")):
        for x in mv.get(key) or []:
            out.append(
                {
                    "schema": SCHEMA,
                    "row_type": "mover",
                    "message_day": day,
                    "stage": stage,
                    "as_of": mv["as_of"],
                    "obj_type": obj_type,
                    "code": x["code"],
                    "name": x["name"],
                    "sectors": list(x.get("sectors") or []),
                    "rank_days": list(x.get("rank_days") or []),
                    "reaction_kinds": list(x.get("reaction_kinds") or []),
                    "start_date": x.get("start_date"),
                    "start_kinds": list(x.get("start_kinds") or []),
                    "lead_bars": x.get("lead_bars"),
                    "low_date": x.get("low_date"),
                    "ret_pre50": x.get("ret_pre50"),
                    "ret_window": x.get("ret_window"),
                    "recorded_at": now,
                }
            )
    return out


# ---------------------------------------------------------------------------
# 单日运行（1700 与回填共用）
# ---------------------------------------------------------------------------


def run_day(
    day: str, data: Optional[Data] = None, *, write: bool = True
) -> dict[str, Any]:
    """交易日 ``day``：写当日消息日的 ``event`` + ``pre``，再写 POST_BARS−1 根前消息日的 ``post``（该日在台账里有事件才写）。"""
    from custos.core import paths  # noqa: PLC0415

    data = data or default_data()
    write = write and paths.SNAPSHOT_ROOT is None  # 快照模式只读，不写台账
    if day not in data.days:
        return {"date": day, "status": "unavailable", "reason": "day_not_in_bars"}
    now = cn_now().isoformat(timespec="seconds")
    events = events_for(day, data)
    out: dict[str, Any] = {
        "date": day,
        "status": "ok",
        "events": events,
        "pre": None,
        "post": None,
        "written": 0,
    }
    rows: list[dict[str, Any]] = []
    if events:
        out["pre"] = movers(day, "pre", data)
        rows += _event_rows(day, events, now) + _mover_rows(day, "pre", out["pre"], now)
    i = data.days.index(day)
    if i >= POST_BARS - 1:
        md = data.days[i - (POST_BARS - 1)]
        led = ledger_rows()
        post_events = [
            r
            for r in led
            if r.get("row_type") == "event" and r.get("message_day") == md
        ]
        if post_events:
            mv = movers(md, "post", data)
            out.update(post=mv, post_day=md, post_events=post_events)
            rows += _mover_rows(md, "post", mv, now)
    if write:
        out["written"] = append_rows(rows)
    return out


def run_day_safe(day: str, data: Optional[Data] = None) -> dict[str, Any]:
    """1700 用：旁路隔离——任何异常只 WARN，返回 error 状态给渲染段写一行。``data`` 是测试注入缝。"""
    if os.environ.get(ENV_SKIP) == "1":
        return {"date": day, "status": "skipped"}
    try:
        return run_day(day, data)
    except Exception as exc:  # noqa: BLE001 —— 信息节旁路隔离
        print(f"[WARN] 美股 AI 事件窗口生成失败：{exc!r}", file=sys.stderr)
        return {"date": day, "status": "error", "error": type(exc).__name__}


# ---------------------------------------------------------------------------
# 1700 渲染
# ---------------------------------------------------------------------------


def _pct(x: Any) -> str:
    return "-" if x is None else f"{float(x) * 100:+.1f}%"


def _lead_text(x: dict[str, Any]) -> str:
    if not x.get("start_date"):
        return "起点未见异动"
    lb = x.get("lead_bars")
    when = (
        "当天"
        if lb == 0
        else (f"早 {-lb} 天" if lb is not None and lb < 0 else f"晚 {lb} 天")
    )
    return f"起点 {str(x['start_date'])[5:]}（{when}）"


def _event_text(e: dict[str, Any]) -> str:
    who = e.get("entity") or (
        f"AI+·{e['domain']}" if e.get("domain") else e.get("category")
    )
    kind = e.get("news_kind") or ""
    title = str(e.get("title") or "")
    title = title if len(title) <= 24 else title[:24] + "…"
    return (
        f"{who}·{kind}（{title}）" if kind and kind != "其他" else f"{who}（{title}）"
    )


def render(lines: list[str], report: dict[str, Any]) -> None:
    """就地追加「美股 AI 事件 × A 股异动」小节。"""
    st = report.get("status")
    if st == "skipped":
        return
    lines += [
        "",
        "### 美股 AI 事件 × A 股异动",
        "",
        "> 消息日 = 美股消息后 A 股第一个能反应的交易日（15:00 前发布算当天）。对象由市场选出：消息日起进过板块涨幅榜前 10 的板块，"
        "加上这些板块里出现涨停 / 放量（量比 ≥2）/ 突破（60 日收盘新高）的个股；不预设对应表，不代表因果。"
        "起点 = 消息日前 50 根最低收盘之后第一根异动 K，「早 N 天」= 起点比消息日早 N 个交易日。只展示并记台账，不影响交易权限。",
        "",
    ]
    if st == "error":
        lines.append(f"- 本节生成失败（{report.get('error')}），不影响报告其他部分。")
        return
    if st != "ok":
        lines.append("- 当日 A 股日线未就绪，本节不作推断。")
        return
    evs = report.get("events") or []
    if not evs:
        lines.append("- 今天没有以今天为消息日的美股 AI 事件（AI 产业 / AI+）。")
    else:
        shown = "；".join(_event_text(e) for e in evs[:5])
        more = f"等 {len(evs)} 条" if len(evs) > 5 else f"{len(evs)} 条"
        lines.append(f"- 今日消息日事件 {more}：{shown}")
        pre = report.get("pre") or {}
        if pre.get("reason"):
            lines.append("- 今日板块涨幅榜缺失，对象未选出。")
        else:
            secs = pre.get("sectors") or []
            lines.append(
                "- 板块（今日涨幅榜前 10）："
                + (
                    "；".join(
                        f"{s['name']} {_pct(s['ret_window'])}，{_lead_text(s)}"
                        for s in secs[:SHOW_SECTORS]
                    )
                    or "无"
                )
            )
            sts = pre.get("stocks") or []
            lines.append(
                f"- 个股（上述板块里今日异动，按涨幅前 {SHOW_STOCKS}）："
                + (
                    "；".join(
                        f"{x['name']} {x['code']} {_pct(x['ret_window'])} {'·'.join(x['reaction_kinds'])}，{_lead_text(x)}"
                        for x in sts[:SHOW_STOCKS]
                    )
                    or "无"
                )
            )
    post = report.get("post")
    if post and not post.get("reason"):
        pe = report.get("post_events") or []
        md = str(report.get("post_day") or "")
        secs = post.get("sectors") or []
        sts = post.get("stocks") or []
        lines.append(
            f"- 回看 {md[5:]} 消息日的 {len(pe)} 条事件（{'；'.join(str(e.get('entity') or e.get('category')) for e in pe[:5])}），后 5 根："
            + "板块 "
            + (
                "；".join(
                    f"{s['name']} {_pct(s['ret_window'])}（{_lead_text(s)}）"
                    for s in secs[:SHOW_POST]
                )
                or "无"
            )
            + "｜个股 "
            + (
                "；".join(
                    f"{x['name']} {_pct(x['ret_window'])}（{_lead_text(x)}）"
                    for x in sts[:SHOW_POST]
                )
                or "无"
            )
        )


def render_us_ai_event_window(
    lines: list[str], day: str, *, report: Optional[dict[str, Any]] = None
) -> None:
    """1700 入口：算 + 写台账 + 渲染；全程旁路隔离。"""
    try:
        render(lines, report or run_day_safe(day))
    except Exception as exc:  # noqa: BLE001
        print(f"[WARN] 美股 AI 事件窗口渲染失败：{exc!r}", file=sys.stderr)
        lines += [
            "",
            "### 美股 AI 事件 × A 股异动",
            "",
            f"- 本节生成失败（{type(exc).__name__}），不影响报告其他部分。",
        ]


# ---------------------------------------------------------------------------
# CLI：单日 / 回填
# ---------------------------------------------------------------------------


def backfill(start: str, end: str, data: Data) -> dict[str, Any]:
    """逐个交易日 run_day（先 pre 后 post，读数只用截至当日的 K 线）；返回 {days, events, written}。"""
    days = [d for d in data.days if start <= d <= end]
    n_ev = n_w = 0
    for d in days:
        r = run_day(d, data)
        n_ev += len(r.get("events") or [])
        n_w += int(r.get("written") or 0)
    return {"days": len(days), "events": n_ev, "written": n_w}


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="美股 AI 事件 × A 股异动窗口台账（TODO #139）：单日写台账或按区间回填"
    )
    ap.add_argument("--date", help="单日（交易日，默认今天）")
    ap.add_argument("--backfill", action="store_true", help="按 --start/--end 回填")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument(
        "--fetch-cls",
        action="store_true",
        help="规范化新闻缺失的日子补取财联社快讯（耗 Kimi Work credits）",
    )
    ap.add_argument(
        "--max-fetch-days",
        type=int,
        default=20,
        help="最多补取多少个日历日的财联社（默认 20）",
    )
    ap.add_argument(
        "--no-compute-rank", action="store_true", help="板块日榜文件缺失时不现算"
    )
    return ap


def main(argv: Optional[list[str]] = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    from custos.core import paths  # noqa: PLC0415

    a = _build_parser().parse_args(argv)
    if paths.SNAPSHOT_ROOT is not None:
        print("[FAIL] 快照模式不写美股 AI 事件台账（只在生产机跑）", file=sys.stderr)
        return 2
    if a.backfill:
        if not a.start or not a.end or a.start > a.end:
            print("[FAIL] 回填须给 --start ≤ --end", file=sys.stderr)
            return 2
        probe = default_data(compute_missing_rank=False)
        k = bisect.bisect_left(probe.days, a.start)
        since = (
            probe.days[max(0, k - (PRE_BARS + BREAKOUT_BARS + 20))]
            if probe.days
            else None
        )
        data = default_data(
            since=since,
            fetch_cls=a.fetch_cls,
            max_fetch_days=a.max_fetch_days,
            compute_missing_rank=not a.no_compute_rank,
        )
        res = backfill(a.start, a.end, data)
        print(
            f"[OK] 回填 {a.start}~{a.end}：交易日 {res['days']}，事件 {res['events']}，写入 {res['written']} 行 → {LEDGER}"
        )
        return 0
    day = a.date or cn_now().date().isoformat()
    r = run_day(day, default_data(compute_missing_rank=not a.no_compute_rank))
    print(
        f"[OK] {day}：{r.get('status')}，事件 {len(r.get('events') or [])}，写入 {r.get('written', 0)} 行"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
