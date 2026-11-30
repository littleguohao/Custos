# -*- coding: utf-8 -*-
"""投资账本账户权益快照：固定 queryStockPosition 工具，零 LLM。

快照供 1700 计算实际仓位。lastSyncTime 必须覆盖目标日 15:00，且不得晚于
下一交易日 09:30——否则当前账户状态可能已经包含后续交易日成交，不得贴回旧日期。
文件只含业务数据，不写 fundKey、OAuth 令牌或其他账户标识。
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from custos.core.code_utils import bare_code
from custos.core.contracts import require
from custos.core.paths import TRADES_DIR, cn_now, write_json
from custos.core.runtime_guards import trading_day_status
from custos.datasource.tzzb_trades import (
    OAUTH_FILE,
    TzzbError,
    mcp_call,
    resolve_account,
    validate_sync_time,
)

SOURCE = "tzzb_queryStockPosition"


def account_snapshot_path(day: str, trades_dir: Path | None = None) -> Path:
    datetime.strptime(day, "%Y-%m-%d")
    root = Path(trades_dir) if trades_dir is not None else TRADES_DIR
    return root / "account_snapshots" / f"{day}.json"


def _number(value: Any, label: str, *, positive: bool = False) -> float:
    if value is None or isinstance(value, bool):
        raise TzzbError(f"投资账本项目 {label} 非数值: {value!r}")
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise TzzbError(f"投资账本项目 {label} 非数值: {value!r}") from exc
    if not math.isfinite(number) or number < 0 or (positive and number <= 0):
        raise TzzbError(f"投资账本项目 {label} 超出有效范围: {value!r}")
    return number


def validate_snapshot_window(
    day: str,
    last_sync: str,
    *,
    calendar_fn: Callable[[str], dict[str, Any]] = trading_day_status,
) -> None:
    """目标日须为交易日；同步须覆盖收盘且早于下一交易日开盘。"""
    if calendar_fn(day).get("is_trading_day") is not True:
        raise TzzbError(f"账户权益快照目标日不是已确认交易日: {day}")
    validate_sync_time(last_sync, day)
    synced = datetime.strptime(last_sync, "%Y-%m-%d %H:%M:%S")
    cursor = datetime.strptime(day, "%Y-%m-%d") + timedelta(days=1)
    for _ in range(60):
        next_day = cursor.date().isoformat()
        status = calendar_fn(next_day).get("is_trading_day")
        if status is None:
            raise TzzbError(f"下一交易日历未知，拒绝确认权益快照日期: {next_day}")
        if status is True:
            next_open = datetime.strptime(next_day + " 09:30:00", "%Y-%m-%d %H:%M:%S")
            if synced >= next_open:
                raise TzzbError(
                    f"投资账本账户快照同步时间 {last_sync} 已到下一交易日 {next_day} "
                    f"开盘后，不得贴回 {day}"
                )
            return
        cursor += timedelta(days=1)
    raise TzzbError("60 天内未找到下一交易日，拒绝确认权益快照日期")


def normalize_account_snapshot(
    payload: dict[str, Any],
    day: str,
    last_sync: str,
    *,
    captured_at: str | None = None,
) -> dict[str, Any]:
    """把接口形状规范化；拒绝重复代码、非有限值与市值内部矛盾。"""
    if not isinstance(payload, dict):
        raise TzzbError("投资账本 queryStockPosition 响应不是对象")
    total_asset = _number(payload.get("totalAsset"), "totalAsset", positive=True)
    total_market_value = _number(payload.get("totalMarketValue"), "totalMarketValue")
    raw_holdings = payload.get("holdings")
    if not isinstance(raw_holdings, list):
        raise TzzbError("投资账本 queryStockPosition 缺少 holdings 数组")
    holdings: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in raw_holdings:
        if not isinstance(row, dict):
            raise TzzbError("投资账本持仓条目必须是对象")
        code = bare_code(row.get("stockCode"))
        if not code:
            raise TzzbError("投资账本持仓缺少股票代码")
        if code in seen:
            raise TzzbError(f"投资账本持仓代码重复: {code}")
        quantity = _number(row.get("holdQuantity"), f"{code}.holdQuantity")
        market_value = _number(row.get("marketValue"), f"{code}.marketValue")
        if quantity == 0:
            if market_value != 0:
                raise TzzbError(
                    f"投资账本持仓 {code} 数量为 0 但市值非 0: {market_value}"
                )
            continue  # 已清仓的历史记录不属于当前持仓对账宇宙
        seen.add(code)
        holdings.append(
            {"code": code, "quantity": quantity, "market_value": market_value}
        )
    holdings.sort(key=lambda row: row["code"])
    internal_mv = sum(row["market_value"] for row in holdings)
    tolerance = max(100.0, total_market_value * 0.01)
    if abs(internal_mv - total_market_value) > tolerance:
        raise TzzbError(
            "投资账本逐票市值与 totalMarketValue 不一致: "
            f"{internal_mv:.2f} != {total_market_value:.2f}"
        )
    return {
        "schema": "account_equity_snapshot/v1",
        "date": day,
        "source": SOURCE,
        "captured_at": captured_at or cn_now().isoformat(timespec="seconds"),
        "last_sync": last_sync,
        "total_asset": total_asset,
        "total_market_value": total_market_value,
        "holdings": holdings,
    }


def fetch_account_snapshot(
    day: str,
    *,
    path: Path = OAUTH_FILE,
    call_fn: Callable[..., Any] | None = None,
    account_fn: Callable[..., tuple[str, str]] | None = None,
    calendar_fn: Callable[[str], dict[str, Any]] = trading_day_status,
    captured_at: str | None = None,
) -> dict[str, Any]:
    account = account_fn or resolve_account
    call = call_fn or mcp_call
    fund_key, last_sync = account(path=path)
    validate_snapshot_window(day, last_sync, calendar_fn=calendar_fn)
    payload = call(
        "queryStockPosition",
        {"fundKey": fund_key, "rzrqFundKey": "", "manualId": ""},
        path=path,
    )
    return normalize_account_snapshot(payload, day, last_sync, captured_at=captured_at)


def write_account_snapshot(
    day: str,
    trades_dir: Path | None = None,
    *,
    out: Path | None = None,
    **fetch_kwargs: Any,
) -> dict[str, Any]:
    snapshot = fetch_account_snapshot(day, **fetch_kwargs)
    path = Path(out) if out is not None else account_snapshot_path(day, trades_dir)
    snapshot["output"] = str(path)
    require("account_equity_snapshot", snapshot)
    write_json(path, snapshot)
    return snapshot


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True)
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    snapshot = write_account_snapshot(
        args.date, out=Path(args.out) if args.out else None
    )
    print(
        json.dumps(
            {
                "date": args.date,
                "status": "ok",
                "holding_count": len(snapshot["holdings"]),
                "last_sync": snapshot["last_sync"],
                "output": snapshot["output"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
