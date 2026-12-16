"""微盛 WDZ 历史五分钟线的只读、按需加载器（TODO #134 / R55）。

设计约束：
- 纯 Python 标准库 + pandas，不安装 .NET，不执行厂商转换程序，不写回 WDZ / TDX 数据。
- 每次只解出调用方点名的证券；时间戳按文件内的交易所本地墙上时间保存，不做时区换算。
- 密钥只从显式 ``sky_file`` 或 ``CUSTOS_WDZ_SKY_FILE`` 读取，不进源码、日志或产物。
- WDZ 与当前 TDX 不保证同版本；调用方必须保留 ``source='wdz'`` 的溯源信息。
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import os
import struct
import zlib
from pathlib import Path
from typing import Iterable, Optional

import pandas as pd

_MAGIC_HEADER = -1315
_SKY_ENV = "CUSTOS_WDZ_SKY_FILE"


class WdzError(ValueError):
    """WDZ 文件、密钥或解码结果不符合约定。"""


def _md5_upper(data: bytes | bytearray) -> str:
    return hashlib.md5(data).hexdigest().upper()


def _xor_bytes(data: bytes, key: bytes) -> bytes:
    return bytes(value ^ key[index % len(key)] for index, value in enumerate(data))


def _uncompress(data: bytes) -> bytes:
    try:
        return zlib.decompress(data)
    except zlib.error:
        return zlib.decompress(data, -15)


def _block_key(password: str, packed_length: int, original_length: int) -> bytes:
    password_bytes = bytearray(password.encode("gbk")[:10])
    password_bytes.extend(b"\0" * (10 - len(password_bytes)))
    material = bytearray(18)
    material[:6] = password_bytes[:6]
    struct.pack_into("<i", material, 6, packed_length)
    struct.pack_into("<i", material, 10, original_length)
    material[14:18] = password_bytes[6:10]
    parts = [_md5_upper(material)]
    for index in (6, 8, 10):
        material[index] = 88
        parts.append(_md5_upper(material))
    return "".join(parts).encode("ascii")


def _normalize_symbol(data: bytes) -> str:
    text = data.decode("gb18030", errors="replace").strip().upper()
    return text.split("\0", 1)[0]


def _sky_text(sky_file: Optional[os.PathLike[str] | str]) -> str:
    configured = str(sky_file or os.environ.get(_SKY_ENV, "")).strip()
    if not configured:
        raise WdzError(f"WDZ 密钥文件未指定：请传 sky_file 或设置 {_SKY_ENV}")
    path = Path(configured)
    if not path.is_file():
        raise WdzError(f"WDZ 密钥文件不存在: {path}")
    value = path.read_text(encoding="utf-8").strip()
    if not value:
        raise WdzError(f"WDZ 密钥文件为空: {path}")
    return value


class _WddDecoder:
    def __init__(self) -> None:
        self.version = 0
        self.unknown = 0
        self.min_flag = 0
        self.rate1 = 100
        self.rate2 = 1000
        self.rate3 = 10000

    def decode(
        self,
        data: bytes,
        first_block: bool,
        file_length: int,
        wanted: set[str],
    ) -> list[dict[str, float | int | str]]:
        if first_block:
            if len(data) < 36 or struct.unpack_from("<i", data, 0)[0] != _MAGIC_HEADER:
                raise WdzError("WDZ 首块头或魔数不正确")
            self.version = struct.unpack_from("<i", data, 4)[0]
            self.unknown = struct.unpack_from("<i", data, 32)[0]
            self.min_flag = struct.unpack_from("<i", data, 12)[0]
            self.rate1 = struct.unpack_from("<i", data, 20)[0] or 100
            self.rate2 = struct.unpack_from("<i", data, 24)[0] or 1000
            self.rate3 = struct.unpack_from("<i", data, 28)[0] or 10000
        pos = 36 if first_block else 0
        previous_date = 0
        bars: list[dict[str, float | int | str]] = []
        while pos + 32 <= len(data):
            symbol = _normalize_symbol(data[pos : pos + 12])
            process = (
                self.version == 256 and file_length < 1024000
            ) or symbol in wanted
            if not process:
                pos += 28
                if pos + 4 > len(data):
                    break
                section_length = struct.unpack_from("<i", data, pos)[0]
                pos += 4 + section_length
                continue
            pos += 28
            if pos + 4 > len(data):
                raise WdzError("WDZ 段长度截断")
            section_length = struct.unpack_from("<i", data, pos)[0]
            pos += 4
            if section_length < 0 or pos + section_length > len(data):
                raise WdzError(f"WDZ 段长度非法: {section_length}")
            end = pos + section_length
            while pos < end and pos < len(data):
                flag = data[pos]
                pos += 1
                if flag & 128:
                    if pos >= end:
                        raise WdzError("WDZ 日期增量截断")
                    previous_date += data[pos] * 60
                    pos += 1
                else:
                    if pos + 4 > end:
                        raise WdzError("WDZ 日期截断")
                    previous_date = struct.unpack_from("<i", data, pos)[0]
                    pos += 4
                bar: dict[str, float | int | str] = {
                    "date": previous_date,
                    "symbol": symbol,
                }
                price_mode = flag & 96
                low_raw = 0
                if price_mode == 0:
                    if pos + 16 > end:
                        raise WdzError("WDZ 浮点价格截断")
                    bar["low"], bar["open"], bar["high"], bar["close"] = (
                        struct.unpack_from("<ffff", data, pos)
                    )
                    pos += 16
                else:
                    rate = (
                        self.rate1
                        if price_mode == 32
                        else self.rate2
                        if price_mode == 64
                        else self.rate3
                    )
                    if flag & 1:
                        if pos + 2 > end:
                            raise WdzError("WDZ 紧凑最低价截断")
                        low_raw = struct.unpack_from("<H", data, pos)[0]
                        pos += 2
                        bar["low"] = low_raw / rate
                    else:
                        if pos + 4 > end:
                            raise WdzError("WDZ 最低价截断")
                        bar["low"] = struct.unpack_from("<f", data, pos)[0]
                        pos += 4
                        low_raw = int(bar["low"] * rate)
                    if pos + 3 > end:
                        raise WdzError("WDZ 紧凑价格截断")
                    bar["open"] = (low_raw + data[pos]) / rate
                    bar["high"] = (low_raw + data[pos + 1]) / rate
                    bar["close"] = (low_raw + data[pos + 2]) / rate
                    pos += 3
                volume_mode = flag & 24
                if volume_mode == 0:
                    if pos + 4 > end:
                        raise WdzError("WDZ 成交量截断")
                    bar["volume"] = struct.unpack_from("<f", data, pos)[0]
                    pos += 4
                elif volume_mode == 8:
                    if pos + 1 > end:
                        raise WdzError("WDZ 字节成交量截断")
                    bar["volume"] = float(data[pos])
                    pos += 1
                elif volume_mode == 16:
                    if pos + 2 > end:
                        raise WdzError("WDZ 字成交量截断")
                    bar["volume"] = float(struct.unpack_from("<H", data, pos)[0])
                    pos += 2
                else:
                    bar["volume"] = 0.0
                if flag & 4:
                    if pos + 2 > end:
                        raise WdzError("WDZ 紧凑成交额截断")
                    amount_delta = struct.unpack_from("<H", data, pos)[0]
                    pos += 2
                    bar["amount"] = low_raw * bar["volume"] + amount_delta
                else:
                    if pos + 4 > end:
                        raise WdzError("WDZ 成交额截断")
                    bar["amount"] = struct.unpack_from("<f", data, pos)[0]
                    pos += 4
                if self.rate1 == 100:
                    if flag & 2:
                        bar["oi"] = 0.0
                    else:
                        if pos + 4 > end:
                            raise WdzError("WDZ 持仓字段截断")
                        bar["oi"] = struct.unpack_from("<f", data, pos)[0]
                        pos += 4
                else:
                    if flag & 2:
                        if pos + 2 > end:
                            raise WdzError("WDZ 紧凑持仓字段截断")
                        bar["oi"] = float(struct.unpack_from("<H", data, pos)[0])
                        pos += 2
                    else:
                        if pos + 4 > end:
                            raise WdzError("WDZ 持仓字段截断")
                        bar["oi"] = struct.unpack_from("<f", data, pos)[0]
                        pos += 4
                bars.append(bar)
            pos = end
        return bars


def load_wdz_month(
    path: os.PathLike[str] | str,
    symbols: Iterable[str],
    *,
    sky_file: Optional[os.PathLike[str] | str] = None,
    start: str = "",
    end: str = "",
) -> dict[str, pd.DataFrame]:
    """解码一个 WDZ 文件并返回 ``{完整代码: 五分钟 DataFrame}``。

    ``start`` / ``end`` 为可选 YYYY-MM-DD 闭区间；任何截取都在解码后发生，不修改源文件。
    空标的集合、空结果、长度不符或块边界异常均 fail-closed。
    """
    wanted = {str(item).strip().upper() for item in symbols if str(item).strip()}
    if not wanted:
        raise WdzError("WDZ 标的集合为空")
    sample = Path(path)
    if not sample.is_file():
        raise WdzError(f"WDZ 文件不存在: {sample}")
    raw = sample.read_bytes()
    sky = _sky_text(sky_file)
    decoder = _WddDecoder()
    bars_by_symbol: dict[str, list[dict[str, float | int | str]]] = {
        symbol: [] for symbol in wanted
    }
    pos = 1
    first_block = True
    block_index = 0
    while pos < len(raw):
        start_pos = pos - 1
        if start_pos + 8 > len(raw):
            break
        packed_length, original_length = struct.unpack_from("<ii", raw, start_pos)
        payload_length = packed_length - 4
        if original_length <= 0 or payload_length <= 0:
            break
        if start_pos + 8 + payload_length > len(raw):
            raise WdzError(f"WDZ 块载荷截断: {start_pos}")
        payload = raw[start_pos + 8 : start_pos + 8 + payload_length]
        next_pos = pos + packed_length + 4
        if next_pos <= pos:
            raise WdzError("WDZ 块游标未前进")
        block_index += 1
        key = _block_key(sky, packed_length, original_length)
        plain = _uncompress(_xor_bytes(payload, key))
        if len(plain) != original_length:
            raise WdzError(
                f"WDZ 第 {block_index} 块解压长度不符: {len(plain)} != {original_length}"
            )
        decoded = decoder.decode(plain, first_block, len(raw), wanted)
        for bar in decoded:
            bar["block"] = block_index
            bars_by_symbol[str(bar["symbol"])].append(bar)
        first_block = False
        pos = next_pos
    result: dict[str, pd.DataFrame] = {}
    for symbol in sorted(wanted):
        rows = bars_by_symbol[symbol]
        if not rows:
            raise WdzError(f"WDZ 无 {symbol} 记录: {sample.name}")
        frame = pd.DataFrame(rows)
        frame["datetime"] = frame["date"].map(
            lambda value: _dt.datetime.fromtimestamp(
                int(value), _dt.timezone.utc
            ).replace(tzinfo=None)
        )
        frame["date"] = frame["datetime"].dt.strftime("%Y-%m-%d")
        if start:
            frame = frame[frame["date"] >= str(start)[:10]]
        if end:
            frame = frame[frame["date"] <= str(end)[:10]]
        if frame.empty:
            raise WdzError(f"WDZ {symbol} 在 {start or '最早'}~{end or '最晚'} 无记录")
        frame = frame[
            [
                "date",
                "datetime",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "amount",
                "oi",
                "block",
            ]
        ].copy()
        frame["source"] = "wdz"
        result[symbol] = frame.reset_index(drop=True)
    return result


def to_60m(frame: pd.DataFrame) -> pd.DataFrame:
    """把交易所标准五分钟标签合成每日 4 根 60 分钟线（10:30/11:30/14:00/15:00）。"""
    if frame is None or frame.empty:
        raise WdzError("60 分钟合成输入为空")
    work = frame.copy()
    minutes = work["datetime"].dt.hour * 60 + work["datetime"].dt.minute
    work["session"] = pd.cut(
        minutes,
        bins=[-1, 630, 690, 840, 900],
        labels=[1, 2, 3, 4],
        include_lowest=True,
    )
    work = work[work["session"].notna()].copy()
    if work.empty:
        raise WdzError("60 分钟合成后无有效交易时段记录")
    grouped = work.groupby(["date", "session"], observed=True, sort=True)
    out = grouped.agg(
        datetime=("datetime", "last"),
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
        amount=("amount", "sum"),
        oi=("oi", "last"),
        block=("block", "last"),
        source=("source", "first"),
        bars_5m=("close", "size"),
    ).reset_index()
    out["session"] = out["session"].astype(int)
    return out.sort_values("datetime").reset_index(drop=True)


__all__ = ["WdzError", "load_wdz_month", "to_60m"]
