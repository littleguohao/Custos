# -*- coding: utf-8 -*-
"""投资账本账户权益快照：固定 queryStockPosition 工具，零 LLM。

快照供 1700 计算实际仓位。lastSyncTime 必须覆盖目标日 15:00，且不得晚于
下一交易日 09:30——否则当前账户状态可能已经包含后续交易日成交，不得贴回旧日期。
v0.704：非空快照与更早快照的总资产、总市值和持仓完全重复时，视为陈旧缓存并拒绝写入；
lastSyncTime 变新不能证明业务数据变新。文件只含业务数据，不写 fundKey、OAuth 令牌或其他账户标识。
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
from custos.core.paths import TRADES_DIR, cn_now, read_json_or, write_json
from custos.core.runtime_guards import trading_day_status
from custos.datasource.tzzb_trades import (
    OAUTH_FILE,
    TzzbError,
    finite_number,
    mcp_call,
    resolve_account,
    validate_sync_time,
)

SOURCE = "tzzb_queryStockPosition"


def account_snapshot_path(day: str, trades_dir: Path | None = None) -> Path:
    datetime.strptime(day, "%Y-%m-%d")
    root = Path(trades_dir) if trades_dir is not None else TRADES_DIR
    return root / "account_snapshots" / f"{day}.json"


PNL_SOURCE = "tzzb_queryPnlSummary"


def account_daily_pnl_path(day: str, trades_dir: Path | None = None) -> Path:
    """投资账本日净值唯一落点（v0.709）。"""
    datetime.strptime(day, "%Y-%m-%d")
    root = Path(trades_dir) if trades_dir is not None else TRADES_DIR
    return root / "account_pnl" / f"{day}.json"


def _signed_pnl(value: Any, label: str) -> float:
    """日盈亏 / 日收益率允许负值；非有限数值一律拒绝。"""
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise TzzbError(f"投资账本{label} 非数值: {value!r}") from exc
    if not math.isfinite(number):
        raise TzzbError(f"投资账本{label} 超出有效范围: {value!r}")
    return number


def snapshot_business_key(snapshot: Any) -> str | None:
    """非空快照的业务指纹：总资产、总市值、持仓代码 / 数量 / 市值；忽略日期与时间戳。

    v0.704：投资账本曾连续三日返回完全相同的数据，lastSyncTime 却继续变新。
    空持仓重复可能是合法现金账户，不用这个指纹判陈旧。
    """
    if not isinstance(snapshot, dict):
        return None
    holdings = snapshot.get("holdings")
    if not isinstance(holdings, list) or not holdings:
        return None
    if any(not isinstance(row, dict) for row in holdings):
        return None
    rows = sorted(holdings, key=lambda row: str(row.get("code") or ""))
    return json.dumps(
        {
            "total_asset": snapshot.get("total_asset"),
            "total_market_value": snapshot.get("total_market_value"),
            "holdings": [
                {
                    "code": row.get("code"),
                    "quantity": row.get("quantity"),
                    "market_value": row.get("market_value"),
                }
                for row in rows
            ],
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def earlier_duplicate_snapshot(
    day: str, snapshot: dict, trades_dir: Path | None = None
) -> Path | None:
    """找业务数据与当前非空快照完全相同的更早快照；无重复返回 None。"""
    target = snapshot_business_key(snapshot)
    if target is None:
        return None
    root = account_snapshot_path(day, trades_dir).parent
    for path in sorted(root.glob("*.json")):
        try:
            datetime.strptime(path.stem, "%Y-%m-%d")
        except ValueError:
            continue
        if path.stem >= day:
            continue
        other = read_json_or(path, None)
        if snapshot_business_key(other) == target:
            return path
    return None


def _number(value: Any, label: str, *, positive: bool = False) -> float:
    return finite_number(
        value, f"项目 {label}", positive=positive
    )  # v0.621 唯一校验在 tzzb_trades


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


def normalize_daily_pnl(
    payload: dict[str, Any],
    day: str,
    last_sync: str,
    *,
    captured_at: str | None = None,
) -> dict[str, Any]:
    """queryPnlSummary.netValueTrend → account_daily_pnl/v1（v0.709）。

    历史序列按日期取数，不拿当前持仓倒贴旧日。日收益率保留接口原始小数，负值合法。
    """
    if not isinstance(payload, dict):
        raise TzzbError("投资账本 queryPnlSummary 响应不是对象")
    rows = payload.get("netValueTrend")
    if not isinstance(rows, list):
        raise TzzbError("投资账本 queryPnlSummary 缺 netValueTrend")
    compact = day.replace("-", "")
    row = next(
        (
            item
            for item in rows
            if isinstance(item, dict)
            and str(item.get("time") or "").replace("-", "") == compact
        ),
        None,
    )
    if row is None:
        raise TzzbError(f"投资账本日净值序列缺少目标日: {day}")
    return {
        "schema": "account_daily_pnl/v1",
        "date": day,
        "source": PNL_SOURCE,
        "captured_at": captured_at or cn_now().isoformat(timespec="seconds"),
        "last_sync": last_sync,
        "total_asset": _number(row.get("totalAsset"), "totalAsset", positive=True),
        "position_ratio": _number(row.get("positionRatio"), "positionRatio"),
        "daily_profit_loss": _signed_pnl(
            row.get("dailyProfitLoss"), "dailyProfitLoss"
        ),
        "daily_return_rate": _signed_pnl(
            row.get("dailyReturnRate"), "dailyReturnRate"
        ),
    }


def fetch_daily_pnl(
    day: str,
    *,
    path: Path = OAUTH_FILE,
    call_fn: Callable[..., Any] | None = None,
    account_fn: Callable[..., tuple[str, str]] | None = None,
    captured_at: str | None = None,
) -> dict[str, Any]:
    """读取目标日历史净值；同步时间只须覆盖当日收盘，允许后续回填。"""
    account = account_fn or resolve_account
    call = call_fn or mcp_call
    fund_key, last_sync = account(path=path)
    validate_sync_time(last_sync, day)
    compact = day.replace("-", "")
    # 插件单日区间可能返回空序列；多带前一天，再在 normalize 中精确取目标日。
    start = (datetime.strptime(day, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y%m%d")
    payload = call(
        "queryPnlSummary",
        {
            "startDate": start,
            "endDate": compact,
            "fundKey": fund_key,
            "rzrqFundKey": "",
            "manualId": "",
            "fundId": "",
            "custId": "",
        },
        path=path,
    )
    return normalize_daily_pnl(payload, day, last_sync, captured_at=captured_at)


def write_daily_pnl(
    day: str, trades_dir: Path | None = None, **fetch_kwargs: Any
) -> dict[str, Any]:
    """日净值唯一写入口：校验后落盘，供周 / 月报主收益源使用。"""
    snapshot = fetch_daily_pnl(day, **fetch_kwargs)
    path = account_daily_pnl_path(day, trades_dir)
    snapshot["output"] = str(path)
    require("account_daily_pnl", snapshot)
    write_json(path, snapshot)
    return snapshot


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
    duplicate = earlier_duplicate_snapshot(day, snapshot, trades_dir)
    if duplicate is not None:
        raise TzzbError(
            f"投资账本账户快照与 {duplicate.stem} 完全重复，疑似陈旧缓存，拒绝写入 {day}"
        )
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
