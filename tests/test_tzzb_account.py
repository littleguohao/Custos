from __future__ import annotations

from pathlib import Path

import pytest

from custos.core.contracts import check
from custos.datasource import tzzb_account as ta
from custos.datasource.tzzb_trades import TzzbError

DAY = "2026-11-27"


def payload():
    return {
        "totalAsset": "1250.0",
        "totalMarketValue": "1000.0",
        "holdings": [
            {"stockCode": "600000.SH", "holdQuantity": "100", "marketValue": "600"},
            {"stockCode": "000001.SZ", "holdQuantity": "40", "marketValue": "400"},
            {"stockCode": "002366.SZ", "holdQuantity": "0", "marketValue": "0"},
        ],
    }


def calendar(day: str):
    return {"is_trading_day": day in {"2026-11-27", "2026-11-30"}}


def test_snapshot_normalizes_and_satisfies_contract(tmp_path: Path):
    out = ta.account_snapshot_path(DAY, tmp_path)
    result = ta.write_account_snapshot(
        DAY,
        tmp_path,
        account_fn=lambda **_kw: ("hidden", "2026-11-28 11:41:49"),
        call_fn=lambda *_args, **_kw: payload(),
        calendar_fn=calendar,
        captured_at="2026-11-28T11:41:49+08:00",
    )
    assert Path(result["output"]) == out
    saved = check("account_equity_snapshot", result)
    assert saved["valid"], saved["errors"]
    assert result["total_asset"] == 1250.0
    assert [x["code"] for x in result["holdings"]] == ["000001", "600000"]
    assert out.is_file()


def test_weekend_and_preopen_sync_allowed_but_next_open_rejected():
    for last_sync in ("2026-11-28 11:41:49", "2026-11-30 09:29:59"):
        ta.validate_snapshot_window(DAY, last_sync, calendar_fn=calendar)
    with pytest.raises(TzzbError, match="不得贴回"):
        ta.validate_snapshot_window(DAY, "2026-11-30 09:30:00", calendar_fn=calendar)


def test_sync_must_cover_target_close():
    with pytest.raises(TzzbError, match="未覆盖"):
        ta.validate_snapshot_window(DAY, "2026-11-27 14:59:59", calendar_fn=calendar)


def test_internal_market_value_mismatch_rejected():
    bad = payload()
    bad["totalMarketValue"] = "1200"
    with pytest.raises(TzzbError, match="不一致"):
        ta.normalize_account_snapshot(
            bad, DAY, "2026-11-28 11:41:49", captured_at="2026-11-28T12:00:00"
        )


def test_duplicate_holding_rejected():
    bad = payload()
    bad["holdings"].append(bad["holdings"][0])
    with pytest.raises(TzzbError, match="重复"):
        ta.normalize_account_snapshot(bad, DAY, "2026-11-28 11:41:49")


def test_non_positive_equity_rejected():
    bad = payload()
    bad["totalAsset"] = "0"
    with pytest.raises(TzzbError, match="有效范围"):
        ta.normalize_account_snapshot(bad, DAY, "2026-11-28 11:41:49")


def test_duplicate_business_snapshot_rejected_and_not_written(tmp_path: Path):
    """v0.704：lastSyncTime 变新但业务数据与更早快照逐字段相同 ⇒ 陈旧缓存，拒绝落盘。"""

    def calendar_all(day):
        return {"is_trading_day": day in {"2026-11-27", "2026-11-30", "2026-12-01"}}

    ta.write_account_snapshot(
        DAY,
        tmp_path,
        account_fn=lambda **_kw: ("hidden", "2026-11-28 11:41:49"),
        call_fn=lambda *_args, **_kw: payload(),
        calendar_fn=calendar_all,
        captured_at="2026-11-28T11:41:49+08:00",
    )
    with pytest.raises(TzzbError, match="完全重复.*陈旧缓存"):
        ta.write_account_snapshot(
            "2026-11-30",
            tmp_path,
            account_fn=lambda **_kw: ("hidden", "2026-11-30 16:12:39"),
            call_fn=lambda *_args, **_kw: payload(),
            calendar_fn=calendar_all,
            captured_at="2026-11-30T16:50:08+08:00",
        )
    assert not (tmp_path / "account_snapshots" / "2026-11-30.json").exists()


def test_empty_account_duplicate_is_not_called_stale(tmp_path: Path):
    empty = {"total_asset": 1000.0, "total_market_value": 0.0, "holdings": []}
    assert ta.snapshot_business_key(empty) is None
    assert ta.earlier_duplicate_snapshot(DAY, empty, tmp_path) is None


def pnl_payload(day=DAY):
    return {
        "netValueTrend": [
            {
                "time": day.replace("-", ""),
                "dailyProfitLoss": "-4884.85",
                "totalAsset": "1232385.43",
                "positionRatio": "0.0364",
                "dailyReturnRate": "-0.0039",
            }
        ]
    }


def test_daily_pnl_normalizes_negative_return_and_writes_contract(tmp_path: Path):
    out = ta.write_daily_pnl(
        DAY,
        tmp_path,
        account_fn=lambda **_kw: ("hidden", "2026-11-28 11:41:49"),
        call_fn=lambda *_args, **_kw: pnl_payload(),
        captured_at="2026-11-28T11:41:49+08:00",
    )
    assert Path(out["output"]) == ta.account_daily_pnl_path(DAY, tmp_path)
    assert out["daily_return_rate"] == pytest.approx(-0.0039)
    assert out["daily_profit_loss"] == pytest.approx(-4884.85)
    assert out["total_asset"] == pytest.approx(1232385.43)
    assert check("account_daily_pnl", out)["valid"]


def test_daily_pnl_requires_exact_day_and_finite_rate(tmp_path: Path):
    with pytest.raises(TzzbError, match="缺少目标日"):
        ta.normalize_daily_pnl(pnl_payload("2026-11-26"), DAY, "2026-11-28 11:41:49")
    bad = pnl_payload()
    bad["netValueTrend"][0]["dailyReturnRate"] = "NaN"
    with pytest.raises(TzzbError, match="超出有效范围"):
        ta.normalize_daily_pnl(bad, DAY, "2026-11-28 11:41:49")
