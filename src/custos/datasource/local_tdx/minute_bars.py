"""分钟线公共件（R55 / TODO #134）：60 分钟时段划分、5 分钟 → 60 分钟向量化合成、通达信 ``.lc5`` 读取。

- 时段：A 股每日 4 根 60 分钟线，收盘标签 10:30 / 11:30 / 14:00 / 15:00；5 分钟线按**收盘时刻**
  （当日分钟数）落段：≤630 → 1、≤690 → 2、≤840 → 3、≤900 → 4，其余（盘后等）不计。
  WDZ（``wdz_history.to_60m``）与本模块的 ``reduce_60m`` 共用 ``session_of``，切段口径只此一份。
- ``reduce_60m``：输入可以是 5 分钟线，也可以是已合成的 60 分钟部分根（跨段 / 跨块拆开的同一小时），
  同键 (日期, 时段) 内按时刻排序后取首开、末收、高低极值、量额与 5 分钟根数求和。
- ``read_lc5``：vipdoc ``{sh,sz}/fzline/*.lc5``，每根 32 字节 ``<HHfffffII``（日期 =
  (年 − 2004) × 2048 + 月 × 100 + 日，时刻 = 当日分钟数，价格未复权）。只读，不写回。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

#: 60 分钟时段收盘分钟数（10:30 / 11:30 / 14:00 / 15:00）
SESSION_END_MINUTES = (630, 690, 840, 900)

LC5_DTYPE = np.dtype(
    [
        ("date", "<u2"),
        ("time", "<u2"),
        ("open", "<f4"),
        ("high", "<f4"),
        ("low", "<f4"),
        ("close", "<f4"),
        ("amount", "<f4"),
        ("volume", "<u4"),
        ("reserved", "<u4"),
    ]
)

#: 60 分钟根的列（``reduce_60m`` 输出）
BAR60_FIELDS = (
    "date",
    "session",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "amount",
    "n5",
    "t_first",
    "t_last",
)


def session_of(minutes: Any) -> np.ndarray:
    """当日分钟数（5 分钟线收盘时刻）→ 60 分钟时段 1~4；时段外（负数 / 15:00 后）= 0。"""
    m = np.asarray(minutes, dtype=np.int64)
    out = np.searchsorted(np.asarray(SESSION_END_MINUTES), m, side="left") + 1
    out = np.where((m < 0) | (m > SESSION_END_MINUTES[-1]), 0, out)
    return out.astype(np.int8)


def reduce_60m(
    date: Any,
    minute: Any,
    open_: Any,
    high: Any,
    low: Any,
    close: Any,
    volume: Any,
    amount: Any,
    *,
    n5: Any = None,
    t_last: Any = None,
) -> dict[str, np.ndarray]:
    """5 分钟线（或 60 分钟部分根）→ 60 分钟根，按 (日期, 时段) 升序。

    ``date`` = YYYYMMDD 整数；``minute`` = 当日分钟数（部分根传其首根时刻）。
    ``n5`` / ``t_last`` 缺省 = 每行一根 5 分钟线（n5=1、t_last=minute）。时段外的行丢弃。"""
    d = np.asarray(date, dtype=np.int64)
    t = np.asarray(minute, dtype=np.int64)
    n = np.ones(len(d), dtype=np.int64) if n5 is None else np.asarray(n5, np.int64)
    tl = t if t_last is None else np.asarray(t_last, dtype=np.int64)
    sess = session_of(t)
    keep = sess > 0
    cols = [np.asarray(x, dtype=np.float64)[keep] for x in (open_, high, low, close)]
    vol = np.asarray(volume, dtype=np.float64)[keep]
    amt = np.asarray(amount, dtype=np.float64)[keep]
    d, t, n, tl, sess = d[keep], t[keep], n[keep], tl[keep], sess[keep]
    out: dict[str, np.ndarray] = {}
    if not len(d):
        for name in BAR60_FIELDS:
            out[name] = np.empty(0, dtype=np.float64)
        return out
    key = d * 10 + sess
    order = np.lexsort((t, key))
    key, t, tl, n, d, sess = (
        key[order],
        t[order],
        tl[order],
        n[order],
        d[order],
        sess[order],
    )
    o, h, lo, c = (x[order] for x in cols)
    vol, amt = vol[order], amt[order]
    starts = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    ends = np.r_[starts[1:], len(key)] - 1
    out["date"] = d[starts].astype(np.int32)
    out["session"] = sess[starts].astype(np.int8)
    out["open"] = o[starts]
    out["high"] = np.maximum.reduceat(h, starts)
    out["low"] = np.minimum.reduceat(lo, starts)
    out["close"] = c[ends]
    out["volume"] = np.add.reduceat(vol, starts)
    out["amount"] = np.add.reduceat(amt, starts)
    out["n5"] = np.add.reduceat(n, starts).astype(np.int16)
    out["t_first"] = t[starts].astype(np.int16)
    out["t_last"] = np.maximum.reduceat(tl, starts).astype(np.int16)
    return out


def concat_60m(parts: list[dict[str, np.ndarray]]) -> dict[str, np.ndarray]:
    """多份 60 分钟（部分）根合并：拼接后按 (日期, 时段, 首根时刻) 重新归并（拆开的同一小时合成一根）。"""
    parts = [p for p in parts if len(p.get("date", ()))]
    if not parts:
        return reduce_60m([], [], [], [], [], [], [], [])
    cat = {k: np.concatenate([p[k] for p in parts]) for k in BAR60_FIELDS}
    return reduce_60m(
        cat["date"],
        cat["t_first"],
        cat["open"],
        cat["high"],
        cat["low"],
        cat["close"],
        cat["volume"],
        cat["amount"],
        n5=cat["n5"],
        t_last=cat["t_last"],
    )


def read_lc5(path: Path) -> dict[str, np.ndarray]:
    """读一个 ``.lc5`` 文件 → 5 分钟列（date=YYYYMMDD 整数、minute、OHLC、volume、amount）。

    日期字段解不出合法月日（月 1~12、日 1~31）的行丢弃；不足 32 字节的尾段忽略。"""
    arr = np.fromfile(path, dtype=LC5_DTYPE)
    raw = arr["date"].astype(np.int64)
    year = raw // 2048 + 2004
    month = (raw % 2048) // 100
    day = (raw % 2048) % 100
    ok = (month >= 1) & (month <= 12) & (day >= 1) & (day <= 31)
    arr = arr[ok]
    return {
        "date": (year[ok] * 10000 + month[ok] * 100 + day[ok]).astype(np.int64),
        "minute": arr["time"].astype(np.int64),
        "open": arr["open"].astype(np.float64),
        "high": arr["high"].astype(np.float64),
        "low": arr["low"].astype(np.float64),
        "close": arr["close"].astype(np.float64),
        "volume": arr["volume"].astype(np.float64),
        "amount": arr["amount"].astype(np.float64),
    }


def lc5_path(tdx_root: Path, symbol: str) -> Path:
    """``SH600000`` → ``<通达信根>/vipdoc/sh/fzline/sh600000.lc5``。"""
    mkt = symbol[:2].lower()
    return Path(tdx_root) / "vipdoc" / mkt / "fzline" / f"{mkt}{symbol[2:]}.lc5"


__all__ = [
    "BAR60_FIELDS",
    "LC5_DTYPE",
    "SESSION_END_MINUTES",
    "concat_60m",
    "lc5_path",
    "read_lc5",
    "reduce_60m",
    "session_of",
]
