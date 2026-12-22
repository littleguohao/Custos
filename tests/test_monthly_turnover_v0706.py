# -*- coding: utf-8 -*-
"""v0.706（TODO #150，owner 选 A）：月报双边换手率 = 当月买卖成交额 ÷ 平均每日收盘权益。"""

from __future__ import annotations

import json
from pathlib import Path

from custos.pipeline.close_review import monthly_review as mr
from custos.pipeline.close_review import period_equity as pe

LEDGER_HEADER = "成交日期,成交时间,代码,名称,交易类别,成交数量,成交价格,成交金额,费用\n"


def _w(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def _snapshot(path: Path, day: str, total_asset: float, mv: float) -> Path:
    _w(
        path,
        {
            "date": day,
            "total_asset": total_asset,
            "total_market_value": mv,
            "holdings": [{"code": "600000", "quantity": 100.0, "market_value": mv}],
        },
    )
    return path


def _confirmed_review(path: Path, total_asset: float) -> dict:
    return {
        "revalued_positions": [
            {"code": "600000", "market_value": 500.0, "position_pct": 0.5}
        ],
        "reference_position_pct": 0.5,
        "account_equity": {
            "status": "confirmed",
            "total_asset": total_asset,
            "path": str(path),
        },
    }


def _legacy_review(mv: float, pos: float) -> dict:
    return {
        "revalued_positions": [
            {"code": "600000", "market_value": mv, "position_pct": pos}
        ],
        "reference_position_pct": pos,
        "account_equity": {"status": "unavailable", "total_asset": None},
    }


def test_average_equity_excludes_duplicates_and_labels_estimates(tmp_path):
    snaps = tmp_path / "trades" / "account_snapshots"
    days = ["2026-11-26", "2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02"]
    reviews = {
        # 快照出现前：市值 ÷ 仓位 估 = 1000
        "2026-11-26": _legacy_review(500.0, 0.5),
        "2026-11-27": _confirmed_review(
            _snapshot(snaps / "2026-11-27.json", "2026-11-27", 2000.0, 500.0), 2000.0
        ),
        # 11-30 与 11-27 完全重复 ⇒ 剔除，不退「市值 ÷ 仓位」（那还是旧快照的总资产）
        "2026-11-30": _confirmed_review(
            _snapshot(snaps / "2026-11-30.json", "2026-11-30", 2000.0, 500.0), 2000.0
        ),
        "2026-12-01": _confirmed_review(
            _snapshot(snaps / "2026-12-01.json", "2026-12-01", 3000.0, 600.0), 3000.0
        ),
        # 12-02 缺复盘
    }
    eq = pe.average_equity(days, reviews)
    assert eq["average_equity"] == 2000.0  # (1000 + 2000 + 3000) / 3
    assert (eq["valid_days"], eq["trading_days"]) == (3, 5)
    assert (eq["confirmed_days"], eq["estimated_days"]) == (2, 1)
    assert eq["estimated_dates"] == ["2026-11-26"]
    assert eq["duplicate_dates"] == ["2026-11-30"]
    assert eq["missing_dates"] == ["2026-12-02"]


def test_average_equity_reads_external_backfill_and_excludes_duplicates(tmp_path):
    """v0.707：不改旧复盘也能用补齐快照；重复外部快照仍剔除、不退旧复盘估算。"""
    trades = tmp_path / "trades"
    days = ["2026-11-27", "2026-11-30"]
    reviews = {day: _legacy_review(500.0, 0.5) for day in days}
    for day in days:
        path = trades / "account_snapshots" / f"{day}.json"
        _w(
            path,
            {
                "schema": "account_equity_snapshot/v1",
                "date": day,
                "source": "tzzb_queryPnlSummary_backfill",
                "captured_at": "2026-12-22T16:00:00+08:00",
                "last_sync": "2026-12-22 14:41:48",
                "total_asset": 1234.5,
                "total_market_value": 500.0,
                "holdings": [
                    {"code": "600000", "quantity": 100.0, "market_value": 500.0}
                ],
                "output": str(path),
            },
        )
    eq = pe.average_equity(days, reviews, trades)
    assert eq["average_equity"] == 1234.5  # 不是两份旧复盘各自估算的 1000
    assert (eq["valid_days"], eq["confirmed_days"], eq["estimated_days"]) == (1, 1, 0)
    assert eq["duplicate_dates"] == ["2026-11-30"]
    assert eq["missing_dates"] == []


def test_turnover_values_and_fail_closed():
    eq = {"average_equity": 2000.0, "valid_days": 3}
    assert pe.turnover(6000.0, eq)["turnover_rate_pct"] == 300.0
    assert pe.turnover(0.0, eq)["turnover_rate_pct"] == 0.0  # 台账在、零成交 ⇒ 0
    assert pe.turnover(None, eq)["turnover_rate_pct"] is None  # 台账缺失 ⇒ 不写 0
    assert pe.turnover(6000.0, {"average_equity": None})["turnover_rate_pct"] is None
    detail = pe.turnover(6000.0, eq)["turnover_detail"]
    assert detail["basis"] == "double_sided" and detail["annualized"] is False
    assert detail["numerator_amount"] == 6000.0


def _calendar(base: Path) -> None:
    _w(
        base / "governance" / "contracts" / "CN_TRADING_CALENDAR.json",
        {"official_years": {"2026": {"closed_ranges": []}}},
    )


def test_monthly_review_renders_turnover(tmp_path):
    _calendar(tmp_path)
    ledger = tmp_path / "data" / "trades" / "master_trade_ledger.csv"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(
        LEDGER_HEADER
        + "2026-07-01,09:31:00,600000,甲,买入,100,10.0,1000.0,1\n"
        + "2026-07-02,09:31:00,600000,甲,卖出,100,11.0,1100.0,1\n",
        encoding="utf-8",
    )
    for day, mv in (("2026-07-01", 500.0), ("2026-07-02", 600.0)):
        _w(
            tmp_path / "data" / "review" / f"{day}_final_review.json",
            _legacy_review(mv, 0.5),
        )
    r = mr.build_monthly_review(tmp_path, "2026-07")
    real = r["realized"]
    # 双边 2100 ÷ 平均权益 (1000 + 1200) / 2 = 1100 ⇒ 190.91%
    assert real["turnover_rate_pct"] == 190.91
    assert real["turnover_detail"]["valid_days"] == 2
    assert not any(str(u).startswith("换手率") for u in r["unavailable"])
    md = mr.render_markdown(r)
    assert "换手率 **190.91%**（双边；平均权益 1,100.00 元；权益覆盖 2/" in md
    assert "未年化，只描述" in md


def test_monthly_review_turnover_unavailable_paths(tmp_path):
    _calendar(tmp_path)
    r = mr.build_monthly_review(tmp_path, "2026-07")  # 台账缺失
    assert r["realized"]["turnover_rate_pct"] is None
    assert "换手率 unavailable（成交台账缺失）" in mr.render_markdown(r)

    ledger = tmp_path / "data" / "trades" / "master_trade_ledger.csv"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(LEDGER_HEADER, encoding="utf-8")  # 台账在、无复盘权益
    r = mr.build_monthly_review(tmp_path, "2026-07")
    assert r["realized"]["turnover_rate_pct"] is None
    assert any(
        str(u).startswith("换手率：本月无有效平均权益") for u in r["unavailable"]
    )
    assert "换手率 unavailable（无有效平均权益）" in mr.render_markdown(r)
