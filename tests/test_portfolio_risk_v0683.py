"""v0.683（owner 2026-12-11「同意可以补上」）：1700 §5 在险资金 + 同细分行业持仓；月报 R 倍数。只展示不拦截。"""

from __future__ import annotations

import pytest

from custos.pipeline.close_review import final_close_review as fcr
from custos.pipeline.close_review import monthly_review as mr


def _rv(code, close, cost, qty=1000.0, pct=0.1, name=None):
    return {
        "code": code,
        "name": name or code,
        "close": close,
        "cost": cost,
        "quantity": qty,
        "position_pct": pct,
    }


def test_risk_sum_uses_first_stop_plan_stop_and_default():
    rows = [
        _rv("600001", 10.0, 10.0),  # 无计划：止损 = 成本 × 0.93 = 9.30 ⇒ 在险 700
        _rv("600002", 12.0, 10.0),  # 计划止损 9.30 ⇒ 在险 2700
        _rv("600003", 9.2, 9.5),  # 补过仓：首买止损 9.30，收盘已在下方 ⇒ 在险 0、单列
    ]
    plans = {
        "600002": {"stop": {"price": 9.3}},
        "600003": {
            "averaged": True,
            "stop": {"price": 8.835},
            "prev_stops": [{"price": 9.3}],
        },
    }
    text = "\n".join(fcr.portfolio_risk_lines(rows, plans, 100000.0, {}))
    assert "3,400 元，占权益 3.4%" in text
    assert "已在止损价下方：600003（收盘 9.20 ≤ 止损 9.30）" in text
    assert "行业映射不可用" in text


def test_industry_concentration_warns_at_three():
    rows = [
        _rv(c, 10.0, 10.0, name=n)
        for c, n in (
            ("600001", "甲"),
            ("600002", "乙"),
            ("600003", "丙"),
            ("600004", "丁"),
        )
    ]
    imap = {
        "600001": "半导体",
        "600002": "半导体",
        "600003": "半导体",
        "600004": "银行",
    }
    text = "\n".join(fcr.portfolio_risk_lines(rows, {}, None, imap))
    assert "半导体 3 只 ⚠️（甲、乙、丙，合计仓位 30.0%）" in text and "银行" not in text
    assert "缺账户权益" in text
    two = "\n".join(fcr.portfolio_risk_lines(rows[:2], {}, None, imap))
    assert "半导体 2 只（" in two and "2 只 ⚠️" not in two


def test_hk_rows_not_counted():
    rows = [
        _rv("600001", 10.0, 10.0),
        {"code": "00700", "name": "腾讯", "a_share": False},
    ]
    assert "港股 1 只未计" in "\n".join(
        fcr.portfolio_risk_lines(rows, {}, 100000.0, {})
    )


def test_monthly_r_multiple():
    valued = [
        {"avg_buy_cost": 10.0, "matched_qty": 1000.0, "net_pnl": 1400.0},  # +2R
        {"avg_buy_cost": 10.0, "matched_qty": 1000.0, "net_pnl": -1050.0},  # −1.5R
        {"avg_buy_cost": 10.0, "matched_qty": 1000.0, "net_pnl": 350.0},  # +0.5R
    ]
    r = mr._r_multiples(valued)
    assert r["n"] == 3 and r["n_ge_2"] == 1 and r["n_le_minus1"] == 1
    assert r["mean"] == pytest.approx(0.33) and r["median"] == 0.5 and r["max"] == 2.0
    assert "亏损超过 1R（止损偏慢或跳空）1 笔" in mr._r_line(r)
    assert mr._r_line(mr._r_multiples([])) == "- R 倍数：无有效配平单"
