"""v0.682（owner 2026-12-11「按你的建议来」）：补仓不动止损 + 加仓只加盈利单。

- 补过仓的持仓跌到首次买入时的计划止损价 ⇒ live P1「原止损位减仓评估」（averaged_stop_breach）；
- 1700 出场规则判读用 live 信号 averaged_stop_breach（v0.701 起按前一交易日已触发判）；当日交易 review 点名「向下补仓」（买入价低于持仓成本）。
"""

from __future__ import annotations

import inspect

from custos.pipeline.close_review import final_close_review as fcr
from custos.pipeline.holdings import b1_holding_state as bhs

_ROW = {
    "code": "600000",
    "trend_state": "横盘震荡",
    "box20_position": "箱体下半区",
    "above_bbi": False,
    "price_volume": {"available": True},
}
# 首买 10.00 ⇒ 止损 9.30；向下补仓后摊薄 9.50，v0.547 把 stop 改成 9.50×0.93=8.835、原值留 prev_stops
_AVERAGED = {
    "entry_price": 9.5,
    "averaged": True,
    "source": "default",
    "stop": {"rule_id": "loss_reduction", "price": 8.835},
    "prev_stops": [{"rule_id": "loss_reduction", "price": 9.3}],
}


def _sig(state):
    return {x["signal"] for x in state["signals"]}


def test_first_stop_price():
    assert bhs.first_stop_price(_AVERAGED) == 9.3
    assert (
        bhs.first_stop_price({**_AVERAGED, "prev_stops": []}) == 8.835
    )  # v0.547 前补仓、未迁移：stop 本就是原值
    assert bhs.first_stop_price({"stop": {"price": 9.3}}) is None  # 没补过仓
    assert bhs.first_stop_price(None) is None


def test_averaged_breach_is_live_p1():
    # 现价 9.20：摊薄成本口径只亏 −3.2%，没到 −7%；但已跌破首买止损 9.30
    st = bhs.evaluate(
        {**_ROW, "holding_pnl_pct": 9.2 / 9.5 - 1}, "做多", 9.2, plan=_AVERAGED
    )
    assert "averaged_stop_breach" in _sig(st) and "loss_reduction" not in _sig(st)
    assert st["final_priority"] == "P1" and st["final_action"] == "原止损位减仓评估"


def test_not_breached_or_not_averaged_no_signal():
    st = bhs.evaluate({**_ROW, "holding_pnl_pct": -0.01}, "做多", 9.4, plan=_AVERAGED)
    assert "averaged_stop_breach" not in _sig(st)
    plain = {"entry_price": 10.0, "stop": {"price": 9.3}, "source": "default"}
    st = bhs.evaluate({**_ROW, "holding_pnl_pct": -0.08}, "做多", 9.2, plan=plain)
    assert "averaged_stop_breach" not in _sig(st) and "loss_reduction" in _sig(st)


def test_no_duplicate_when_loss_reduction_fired():
    st = bhs.evaluate({**_ROW, "holding_pnl_pct": -0.08}, "做多", 8.7, plan=_AVERAGED)
    assert "loss_reduction" in _sig(st) and "averaged_stop_breach" not in _sig(st)


def test_main_passes_plan():
    src = inspect.getsource(bhs.main)
    assert "load_plans()" in src and "plan=plans.get(" in src


def _rv(code="600000", qty=200.0, cost=9.5, close=9.2):
    return {
        "code": code,
        "name": "甲",
        "quantity": qty,
        "cost": cost,
        "close": close,
        "pnl_pct": close / cost - 1,
        "b1_holding_state": {"signals": [], "shadow": {"signals": []}},
    }


def _buy(price, qty=100.0):
    return {"交易类别": "买入", "成交价格": price, "成交数量": qty}


def test_1700_overdue_averaged_stop_breach():
    """v0.701：1700 按 live 信号判——前一交易日收盘出现 averaged_stop_breach（补仓后跌破首次止损价）、今日未卖 ⇒ 点名。"""
    prev_row = {
        **_rv(),
        "b1_holding_state": {
            "signals": [{"signal": "averaged_stop_breach"}],
            "shadow": {"signals": []},
        },
    }
    prev = (
        {"revalued_positions": [prev_row], "execution_review": {"rows": []}},
        "2026-12-17",
    )
    lines: list[str] = []
    fcr.render_habit_check(
        lines,
        [_rv()],
        {"rows": []},
        plans={},
        regime="做多",
        tmap={},
        prev=prev,
        prev2=({}, "2026-12-16"),
    )
    text = "\n".join(lines)
    assert "出场规则已触发未执行" in text and "补仓后跌破首次买入时的止损价" in text


def test_down_add_called_out():
    ex = {"rows": [{"code": "600000", "actual_trades": [_buy(9.0)]}]}
    lines: list[str] = []
    fcr.render_habit_check(
        lines, [_rv()], ex, plans={}, regime="做多", tmap={"600000": {"daily_j": 5.0}}
    )
    text = "\n".join(lines)
    assert "向下补仓" in text and "买入均价 9.00 低于持仓成本 9.500" in text


def test_new_position_and_add_to_winner_not_called_out():
    new = {"rows": [{"code": "600000", "actual_trades": [_buy(9.0, 200.0)]}]}
    assert fcr._down_add_hits(new, [_rv(qty=200.0)]) == []  # 当日新开仓
    up = {"rows": [{"code": "600000", "actual_trades": [_buy(10.2)]}]}
    assert fcr._down_add_hits(up, [_rv(cost=9.8, close=10.3)]) == []  # 加在盈利单上
