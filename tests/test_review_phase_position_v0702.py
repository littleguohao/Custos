# -*- coding: utf-8 -*-
"""v0.702 复盘去失真第 2 步：市场阶段与仓位（1700 §3.3）、全市场 J<13（1800 表头）、周 / 月报逐日账户收益。"""

from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest

from custos.pipeline.close_review import final_close_review as fcr
from custos.pipeline.close_review import monthly_review as mr
from custos.pipeline.close_review import period_equity as pe
from custos.pipeline.close_review import phase_position as pp
from custos.pipeline.close_review import weekly_review as wr
from custos.pipeline.screening import candidate_table as ct
from custos.pipeline.screening import formula_screen as fs

WEEK = ["2026-07-13", "2026-07-14", "2026-07-15", "2026-07-16", "2026-07-17"]


def _w(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def _ledger_lines(entries):
    return [
        json.dumps({"date": d, "amv_change_pct": c, "quality": "confirmed"})
        for d, c in entries
    ]


def _hits(n_hits: int, universe: int = 5000, error=None, enabled=True) -> dict:
    return {
        "date": "x",
        "status": "ok",
        "universe_size": universe,
        "formulas": [
            {
                "id": fs.J_LOW_FORMULA_ID,
                "enabled": enabled,
                "error": error,
                "hits": [{"code": f"{600000 + i}"} for i in range(n_hits)],
            }
        ],
    }


# ---------------------------------------------------------------- phase_position


def test_cap_from_range():
    assert pp.cap_from_range("0%-80%") == 0.8
    assert pp.cap_from_range("0%-30%") == 0.3
    assert pp.cap_from_range("0%-20%") == 0.2
    assert pp.cap_from_range("待确认") is None
    assert pp.cap_from_range(None) is None


def test_amv_streak_counts_days_since_flip():
    lines = _ledger_lines(
        [
            ("2026-07-01", 1.0),
            ("2026-07-02", 5.0),
            ("2026-07-03", 1.0),
            ("2026-07-06", -1.0),
        ]
    )
    s = pp.amv_streak(lines, "2026-07-06")
    assert (s["state"], s["day_k"], s["since"], s["open_start"]) == (
        "做多",
        3,
        "2026-07-02",
        False,
    )
    head = pp.amv_streak(lines, "2026-07-01")
    assert head["state"] == "中性" and head["open_start"] is True
    assert pp.amv_streak(lines, "2026-06-30") is None


def _facts(**kw):
    base = dict(
        regime_prev="做多",
        cap_today=0.8,
        cap_next=0.8,
        position=0.3,
        buyable_prev=[{"code": "600000", "name": "甲"}],
        bought=set(),
    )
    base.update(kw)
    return pp.day_facts(**base)


def test_unbought_only_when_long_list_room_and_no_buy():
    assert _facts()["unbought"] is True
    assert _facts(regime_prev="空头", cap_today=0.3, position=0.1)["unbought"] is False
    assert _facts(buyable_prev=[])["unbought"] is False
    assert _facts(bought={"600001"})["unbought"] is False  # 名单外买入也算买了
    assert _facts(position=0.75)["unbought"] is False  # 离上限不足 10pp
    # 缺任何一项 ⇒ 不判（None），不冒充「没漏买」
    assert _facts(buyable_prev=None)["unbought"] is None
    assert _facts(bought=None)["unbought"] is None
    assert _facts(position=None)["unbought"] is None


def test_over_cap_today_and_next():
    f = _facts(position=0.5, cap_today=0.8, cap_next=0.3)
    assert (f["over_cap_today"], f["over_cap_next"]) == (False, True)
    f = _facts(position=0.84, cap_today=0.8)
    assert f["over_cap_today"] is True
    assert (
        _facts(position=0.803, cap_today=0.8)["over_cap_today"] is False
    )  # 容差 0.5pp


def test_buyable_and_bought_fail_closed():
    assert pp.buyable(None) is None
    assert pp.buyable({"candidates": "x"}) is None
    pool = {
        "candidates": [
            {"code": "600000.SH", "name": "甲", "b1_status": "可买"},
            {"code": "600001", "name": "乙", "b1_status": "观察价位"},
        ]
    }
    assert pp.buyable(pool) == [{"code": "600000", "name": "甲"}]
    assert pp.bought_codes({}) is None
    rows = [{"code": "600000", "actual_trades": [{"交易类别": "买入"}]}]
    assert pp.bought_codes({"rows": rows}) == {"600000"}


def test_render_phase_position_1700(tmp_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setattr(fcr, "DATA", data)
    ledger = data / "market" / "0amv_observations.jsonl"
    ledger.parent.mkdir(parents=True)
    ledger.write_text(
        "\n".join(
            _ledger_lines(
                [("2026-07-14", 1.0), ("2026-07-15", 5.0), ("2026-07-16", 1.0)]
            )
        ),
        encoding="utf-8",
    )
    _w(
        data / "stock_pool" / "2026-07-15_stock_pool.json",
        {"candidates": [{"code": "600000", "name": "甲", "b1_status": "可买"}]},
    )
    prev = (
        {
            "amv": {"effective_state": "做多"},
            "next_day_plan": {"total_position_range": "0%-80%"},
        },
        "2026-07-15",
    )
    lines: list[str] = []
    facts = fcr.render_phase_position(
        lines,
        "2026-07-16",
        "做多",
        {"total_position_range": "0%-80%"},
        prev,
        0.2,
        {"rows": []},
    )
    body = "\n".join(lines)
    assert "### 3.3 市场阶段与仓位（只描述，不进判定）" in body
    assert "0AMV 做多第 2 天（自 2026-07-15）" in body
    assert "今日适用上限 **80%**（2026-07-15 收盘 0AMV 做多 定）" in body
    assert "前一交易日 18:00 可买 1 只（甲）；今日买入其中 0 只" in body
    assert "⚪ **有可买未买**" in body and facts["unbought"] is True
    # 缺前一交易日候选产物 ⇒ unavailable，不判
    lines = []
    fcr.render_phase_position(
        lines, "2026-07-16", "做多", {}, (None, None), 0.2, {"rows": []}
    )
    assert "`unavailable`" in "\n".join(lines)


def test_1700_main_wires_phase_but_not_amv_background():
    src = inspect.getsource(fcr.main)
    assert "render_phase_position(" in src
    # v0.515 owner 定：R51 背景只在 18:00 候选表头
    assert "amv_context.context_lines(" not in src


# ---------------------------------------------------------------- 1800 全市场 J<13


def test_j_low_breadth_fail_closed():
    assert fs.j_low_breadth(_hits(100)) == {
        "count": 100,
        "universe": 5000,
        "ratio": 0.02,
    }
    assert fs.j_low_breadth(_hits(100, error="partial_chunks_failed")) is None
    assert fs.j_low_breadth(_hits(100, enabled=False)) is None
    assert fs.j_low_breadth(_hits(100, universe=0)) is None
    assert fs.j_low_breadth(None) is None


def test_breadth_rank_and_lines(tmp_path, monkeypatch):
    for day, n in [("2026-07-13", 300), ("2026-07-14", 100), ("2026-07-15", 200)]:
        _w(tmp_path / f"{day}_formula_hits.json", _hits(n))
    _w(tmp_path / "2026-07-16_formula_hits.json", _hits(999, error="x"))
    _w(tmp_path / "2026-07-17_formula_hits.json", _hits(50))  # 未来日不进名次
    b = fs.breadth_rank("2026-07-15", tmp_path)
    assert (b["count"], b["rank"], b["n"]) == (200, 2, 3)
    assert fs.breadth_rank("2026-07-16", tmp_path) is None
    monkeypatch.setattr(fs, "SCREENING_DIR", tmp_path)
    assert "第 2 高" in fs.breadth_lines("2026-07-15")[0]
    assert "`unavailable`" in fs.breadth_lines("2026-07-16")[0]


def test_candidate_table_header_breadth_injected():
    pool = {"status": "ok", "amv_state": "做多", "candidates": []}
    md = ct.render_table(
        pool,
        "2026-07-15",
        gate={"market_quality": {"status": "pass"}, "position_gate": {}},
        breadth_lines=lambda day: [f"> 全市场 J<13 {day}"],
    )
    assert "> 全市场 J<13 2026-07-15" in md
    assert md.index("> 全市场 J<13") < md.index("## ⭐ 今日信号一览")
    assert "breadth_lines=formula_screen.breadth_lines" in inspect.getsource(ct.main)


# ---------------------------------------------------------------- 周 / 月报逐日账户收益


def _review(
    mv_rows, *, pos=None, equity=None, status="confirmed", cap="0%-80%", regime="做多"
):
    r = {
        "revalued_positions": [
            {"code": c, "market_value": v, "position_pct": None} for c, v in mv_rows
        ],
        "next_day_plan": {"total_position_range": cap},
        "amv": {"effective_state": regime},
    }
    if pos is not None:
        r["reference_position_pct"] = pos
    if equity is not None:
        r["account_equity"] = {"status": status, "total_asset": equity}
    return r


def _trade(day, side, code, amount, fee=0.0):
    return {"date": day, "side": side, "code": code, "amount": amount, "fee": fee}


def _pnl(base: Path, day: str, asset: float, pnl: float, rate: float) -> None:
    _w(
        base / "data" / "trades" / "account_pnl" / f"{day}.json",
        {
            "schema": "account_daily_pnl/v1",
            "date": day,
            "source": "tzzb_queryPnlSummary",
            "captured_at": "2026-12-22T16:50:00+08:00",
            "last_sync": "2026-12-22 16:00:00",
            "total_asset": asset,
            "position_ratio": 0.5,
            "daily_profit_loss": pnl,
            "daily_return_rate": rate,
            "output": str(base / "data" / "trades" / "account_pnl" / f"{day}.json"),
        },
    )


def test_buying_is_not_profit_and_cash_counts():
    reviews = {
        "2026-07-14": _review([], pos=0.0, equity=1000.0),
        "2026-07-15": _review([("600000", 510.0)], pos=0.51, equity=1009.0),
    }
    rows = pe.equity_rows(
        ["2026-07-14", "2026-07-15"],
        reviews,
        (None, None),
        [_trade("2026-07-15", "买入", "600000", 500.0, 1.0)],
        {"2026-07-15": 1.0},
    )
    assert rows[0]["return_pct"] is None  # 无前一份复盘
    assert rows[1]["pnl"] == 9.0  # 510 − 0 − 500 − 1
    assert rows[1]["return_pct"] == 0.9
    assert rows[1]["cash_residual"] is None


def test_trusted_pnl_is_primary_and_fills_missing_review(tmp_path):
    """v0.709：日净值直接给收益，缺日报也能覆盖；本地回放只作交叉校验。"""
    days = ["2026-07-14", "2026-07-15"]
    _pnl(tmp_path, days[0], 100000.0, 1000.0, 0.01)
    _pnl(tmp_path, days[1], 102000.0, 2000.0, 0.02)
    reviews = {
        days[0]: _review([], pos=0.0, equity=1000.0)
    }  # 第二日 deliberately 无复盘
    rows = pe.equity_rows(days, reviews, (None, None), [], {}, base=tmp_path)
    assert [r["pnl"] for r in rows] == [1000.0, 2000.0]
    assert [r["return_pct"] for r in rows] == [1.0, 2.0]
    assert all(r["pnl_source"] == "tzzb_queryPnlSummary" for r in rows)
    assert rows[1]["span_days"] == [days[1]]
    summary = pe.summarize(rows, days)
    assert summary["return_pct"] == pytest.approx(3.02)
    assert summary["missing_days"] == []
    assert summary["pnl_sources"] == {"tzzb_queryPnlSummary": 2, "local_replay": 0}
    assert summary["cash_residuals"] == []
    text = "\n".join(pe.summary_lines(summary, pe.phase_summary(rows), "本周"))
    assert "投资账本日净值 2 天" in text


def test_unexplained_cash_change_flagged_but_not_return():
    reviews = {
        "2026-07-14": _review([("600000", 500.0)], pos=0.5, equity=1000.0),
        "2026-07-15": _review([("600000", 510.0)], pos=0.39, equity=1310.0),  # 转入 300
    }
    rows = pe.equity_rows(
        ["2026-07-14", "2026-07-15"], reviews, (None, None), [], {"2026-07-15": 2.0}
    )
    assert rows[1]["return_pct"] == 1.0
    assert rows[1]["cash_residual"] == 300.0
    summary = pe.summarize(rows, ["2026-07-15"])
    assert summary["cash_residuals"] == [{"date": "2026-07-15", "amount": 300.0}]
    # 仓位 × 上证 = 0.5 × 2% = 1pp；其余 = 1 − 1 = 0；上限差额 = (0.8 − 0.5) × 2 = 0.6pp
    assert summary["split"] == {"market_pp": 1.0, "other_pp": 0.0, "cap_gap_pp": 0.6}


def test_duplicate_snapshots_suppress_cash_residual_and_degrade(tmp_path):
    """v0.704：历史 confirmed 复盘引用的快照重复 ⇒ 收益照算，出入金改判无法判读。"""
    snapshots = {}
    reviews = {}
    for day, mv, pos in (("2026-07-14", 500.0, 0.5), ("2026-07-15", 700.0, 0.7)):
        path = tmp_path / f"{day}.json"
        snapshot = {
            "date": day,
            "total_asset": 1000.0,
            "total_market_value": 500.0,
            "holdings": [{"code": "600000", "quantity": 100.0, "market_value": 500.0}],
        }
        _w(path, snapshot)
        snapshots[day] = path
        reviews[day] = _review([("600000", mv)], pos=pos, equity=1000.0)
        reviews[day]["account_equity"]["path"] = str(path)
    rows = pe.equity_rows(
        ["2026-07-14", "2026-07-15"], reviews, (None, None), [], {"2026-07-15": 1.0}
    )
    assert rows[1]["pnl"] == 200.0 and rows[1]["return_pct"] == 20.0
    assert rows[1]["cash_residual"] is None
    assert rows[1]["duplicate_equity_snapshot"] is True
    summary = pe.summarize(rows, ["2026-07-15"])
    assert summary["cash_residuals"] == []
    assert summary["duplicate_equity_snapshots"] == [
        {"date": "2026-07-15", "base_date": "2026-07-14"}
    ]
    text = "\n".join(pe.summary_lines(summary, pe.phase_summary(rows), "本周"))
    assert "完全重复" in text and "出入金 / 分红无法判读" in text
    assert "疑似出入金 / 分红" not in text


def test_first_fresh_day_after_stale_run_not_flagged(tmp_path):
    """v0.705：重复段之后第一个新快照日，基准是旧快照，现金差额不得报成出入金；之后恢复核对。"""
    snapdir = tmp_path / "trades" / "account_snapshots"
    days = ["2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03"]
    # 账本快照：11-30 / 12-01 重复 11-27；12-02 恢复；12-03 另有转入 5000
    snaps = [
        (100000.0, 50000.0),
        (100000.0, 50000.0),
        (100000.0, 50000.0),
        (103000.0, 53000.0),
        (109000.0, 54000.0),
    ]
    reviews = {}
    for i, (day, (ta, mv)) in enumerate(zip(days, snaps)):
        path = snapdir / f"{day}.json"
        _w(
            path,
            {
                "date": day,
                "total_asset": ta,
                "total_market_value": mv,
                "holdings": [{"code": "600000", "quantity": 100.0, "market_value": mv}],
            },
        )
        reviews[day] = _review([("600000", 50000.0 + 1000.0 * i)], pos=0.5, equity=ta)
        reviews[day]["account_equity"]["path"] = str(path)
    rows = pe.equity_rows(days, reviews, (None, None), [], {})
    by = {r["date"]: r for r in rows}
    assert [by[d]["duplicate_equity_snapshot"] for d in days[1:]] == [
        True,
        True,
        True,
        False,
    ]
    assert by["2026-12-02"]["cash_residual"] is None  # v0.704 会报 +2000
    assert by["2026-12-03"]["cash_residual"] == 5000.0  # 两份新快照之间照常核对
    assert by["2026-12-02"]["pnl"] == 1000.0  # 收益照算


def test_weekly_integration_phase_columns_and_render(tmp_path):
    base = tmp_path
    _w(
        base / "governance" / "contracts" / "CN_TRADING_CALENDAR.json",
        {"official_years": {"2026": {"closed_ranges": []}}},
    )
    _w(
        base / "data" / "trades" / "position_confirmations.json",
        {d: {"confirmed_at": f"{d}T17:30:00", "no_trades": True} for d in WEEK},
    )
    ledger = base / "data" / "market" / "0amv_observations.jsonl"
    ledger.parent.mkdir(parents=True)
    ledger.write_text(
        "\n".join(
            _ledger_lines([(d, 5.0 if i == 0 else 0.5) for i, d in enumerate(WEEK)])
        ),
        encoding="utf-8",
    )
    for d in WEEK:
        rev = _review([("600000", 300.0)], pos=0.3, equity=1000.0)
        _w(base / "data" / "review" / f"{d}_final_review.json", rev)
        _w(
            base / "data" / "stock_pool" / f"{d}_stock_pool.json",
            {"candidates": [{"code": "600001", "name": "乙", "b1_status": "可买"}]},
        )
        _w(base / "data" / "screening" / f"{d}_formula_hits.json", _hits(250))
    review = wr.build_weekly_review(base, "2026-07-15")
    rows = review["portfolio"]["rows"]
    assert [r["amv_day_k"] for r in rows] == [1, 2, 3, 4, 5]
    assert rows[1]["cap_today"] == 0.8 and rows[1]["j_low"]["count"] == 250
    assert rows[1]["phase"]["unbought"] is True
    assert rows[0]["phase"]["buyable_n"] is None  # 周一无前一份复盘
    assert review["portfolio"]["phase"]["unbought_days"] == 4
    md = wr.render_markdown(review)
    assert "| 日期 | 0AMV（收盘） | 今日上限 | 收盘仓位 |" in md
    assert "做多第2天" in md and "1 / 0 ⚪" in md
    assert "本周账户收益（逐日盈亏复利" in md
    assert "持仓市值口径" not in md


def test_align_position_history_repairs_late_backfill():
    """v0.708 / TODO #151：迟到买入只纠正同票数量与市值，不改成本或原复盘对象。"""
    original = {
        "revalued_positions": [
            {
                "code": "688114",
                "quantity": 7963.0,
                "close": 59.05,
                "market_value": 470215.15,
                "position_pct": 0.3,
                "cost": 46.639,
            }
        ]
    }
    out = pe.align_position_history(original, [{"代码": "688114", "持有数量": 8977.0}])
    row = out["revalued_positions"][0]
    assert row["quantity"] == 8977.0
    assert row["market_value"] == pytest.approx(530091.85)
    assert row["position_pct"] == pytest.approx(0.3 * 8977 / 7963)
    assert row["cost"] == 46.639 and row["close"] == 59.05
    assert original["revalued_positions"][0]["quantity"] == 7963.0
    assert out["position_history_corrections"] == ["688114"]


def test_replay_position_history_applies_late_trade_from_trade_date(tmp_path):
    """补录前的基准也要包含该笔交易，避免幻影盈亏只是换到前一天。"""
    history = tmp_path / "data" / "trades" / "positions_history"
    _w(history / "2026-10-01.json", [{"代码": "688114", "持有数量": 7963.0}])
    ledger = tmp_path / "data" / "trades" / "master_trade_ledger.csv"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(
        "成交日期,成交时间,代码,名称,交易类别,成交数量,成交价格,成交金额,费用\n"
        "2026-10-30,,688114,华大智造,买入,1014.0,55.09,55861.26,9.8\n",
        encoding="utf-8",
    )
    for day in ("2026-11-09", "2026-11-10"):
        rows = pe.replay_position_history(tmp_path, day)
        assert rows is not None and rows[0]["持有数量"] == 8977.0


def test_weekly_loader_uses_exact_position_history(tmp_path):
    day = "2026-11-10"
    _w(
        tmp_path / "governance" / "contracts" / "CN_TRADING_CALENDAR.json",
        {"official_years": {"2026": {"closed_ranges": []}}},
    )
    _w(
        tmp_path / "data" / "review" / f"{day}_final_review.json",
        {
            "revalued_positions": [
                {
                    "code": "688114",
                    "quantity": 7963.0,
                    "close": 59.05,
                    "market_value": 470215.15,
                    "position_pct": 0.3,
                }
            ]
        },
    )
    _w(
        tmp_path / "data" / "trades" / "positions_history" / f"{day}.json",
        [{"代码": "688114", "持有数量": 8977.0}],
    )
    trading_days, reviews = wr._trading_days_and_reviews(tmp_path, [day], [])
    assert trading_days == [day]
    assert pe.review_mv(reviews[day]) == pytest.approx(530091.85)
    assert reviews[day]["position_history_corrections"] == ["688114"]


def test_monthly_uses_daily_equity_returns():
    traj = {
        "week_return_pct": 1.0,
        "max_drawdown_pct": -2.0,
        "daily": [{"total_position_pct": 50.0, "partial": False}],
        "summary": {"volatility_daily_pct": 0.7},
    }
    perf = mr._month_performance_stats(traj)
    assert perf["volatility_daily_pct"] == 0.7
    assert perf["return_drawdown_ratio"] == 0.5
    assert "持仓市值口径" not in inspect.getsource(mr.render_markdown)


@pytest.mark.parametrize("pos", [None])
def test_review_mv_empty_needs_explicit_zero(pos):
    assert (
        pe.review_mv({"revalued_positions": [], "reference_position_pct": pos}) is None
    )
    assert (
        pe.review_mv({"revalued_positions": [], "reference_position_pct": 0.0}) == 0.0
    )
