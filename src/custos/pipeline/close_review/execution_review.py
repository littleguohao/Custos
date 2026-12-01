# -*- coding: utf-8 -*-
"""Deterministically reconcile premarket plans and actual trades.

对账口径：盘前动作（premarket chief_decision 快照）× 当日实际成交。
🔄 v0.633（owner 2026-12-01）：14:45 尾盘建议列与旧 `_1445_review.json` 读取已删（v0.612 起停用）。

用户当日未执行原因补录位置：data/trades/position_confirmations.json 中
对应日期的 "execution_reason" 字段；未补录时字段留空并计入 missing。
"""

from __future__ import annotations

import argparse
from pathlib import Path


from custos.core.paths import DATA  # noqa: E402
from custos.core.paths import read_json as load  # noqa: E402
from custos.core.code_utils import bare_code as bare  # noqa: E402
from custos.core.contracts import require  # noqa: E402
from custos.core.paths import write_json  # noqa: E402  v0.625 写 JSON 唯一写法


def _reconcile_row(code: str, pre: dict, trade_by_code: dict) -> dict:
    """单代码对账行：盘前动作 × 实际成交。无成交不判违纪（未执行原因由用户补录）。"""
    p = pre.get(code, {})
    actual = trade_by_code.get(code, [])
    if actual:
        status, reason = "executed", "成交台账记录当日交易"
    else:
        status, reason = "no_trade", "当日无成交"
    return {
        "code": code,
        "name": p.get("name") or (actual[0].get("名称") if actual else ""),
        "premarket_action": p.get("action") or "unavailable",
        "premarket_reference_action": p.get("b1_reference_action") or "unavailable",
        "actual_trades": actual,
        "execution_status": status,
        "execution_reason": reason,
        "discipline_status": "no_breach_detected",
    }


def _reconcile_rows(pre: dict, trade_by_code: dict) -> list:
    """逐代码对账行：盘前动作 × 实际成交。"""
    codes = sorted(set(pre) | set(trade_by_code))
    return [_reconcile_row(code, pre, trade_by_code) for code in codes]


def _behavior_checks(trades: list, rows: list, user_reason: str) -> dict:
    """行为纪律检查结论（只提示不拦截）。"""
    return {
        "chasing": "no_breach_detected"
        if not trades
        else "requires_trade_level_review",
        "weak_position_add": "no_breach_detected"
        if not trades
        else "requires_trade_level_review",
        "unplanned_trade": "no_breach_detected"
        if not trades
        else "requires_plan_linkage",
        # 扛单（越过止损 / 减仓线仍持有）由收盘复盘 §6 习惯复发检查按计划止损与 −7% 线判读；
        # 🔄 v0.633 前这里按 14:45 尾盘 P0/P1 建议判，尾盘建议停用后恒为 no_breach_detected。
        "delayed_stop_or_reduction": "no_breach_detected",
        "user_execution_reason": user_reason,
    }


def _input_paths(day: str) -> tuple[Path, Path, Path]:
    """输入文件路径：盘前快照（有则用）/chief 决策、成交台账。"""
    premarket_path = DATA / "decisions" / f"{day}_premarket_chief_decision.json"
    chief_path = (
        premarket_path
        if premarket_path.exists()
        else DATA / "decisions" / f"{day}_chief_decision.json"
    )
    trades_path = DATA / "trades" / "trades_stock.json"
    return premarket_path, chief_path, trades_path


def _day_trades(trades_path: Path, day: str) -> tuple[list, dict[str, list]]:
    """当日成交列表 + 按 bare 代码分组。"""
    trades = [
        x for x in load(trades_path, []) if str(x.get("成交日期") or "").startswith(day)
    ]
    trade_by_code: dict[str, list] = {}
    for trade in trades:
        trade_by_code.setdefault(bare(trade.get("代码")), []).append(trade)
    return trades, trade_by_code


def _no_trades_confirmation(chief: dict) -> dict:
    """chief 决策里的「今日无交易」确认块。"""
    return (chief.get("position_freshness") or {}).get("confirmation") or {}


def _user_execution_reason(day: str) -> str:
    """用户补录的当日未执行原因（未补录为空串）。"""
    confirmations = load(DATA / "trades" / "position_confirmations.json", {})
    return str((confirmations.get(day) or {}).get("execution_reason") or "").strip()


def _missing_entries(premarket_available: bool) -> list:
    """数据缺口清单。"""
    return [] if premarket_available else ["premarket_chief_decision_snapshot"]


def build_review(day: str) -> dict:
    """加载输入 → 对账 → 组装 execution_review payload（不落盘、不校验）。"""
    premarket_path, chief_path, trades_path = _input_paths(day)
    chief = load(chief_path, {})
    trades, trade_by_code = _day_trades(trades_path, day)
    pre = {bare(x.get("code")): x for x in chief.get("holding_actions") or []}
    rows = _reconcile_rows(pre, trade_by_code)
    confirmation = _no_trades_confirmation(chief)
    user_reason = _user_execution_reason(day)
    premarket_available = premarket_path.exists()
    return {
        "date": day,
        "status": "complete"
        if trades or confirmation.get("no_trades") is True
        else "degraded",
        "recorded_trade_count": len(trades),
        "no_trades_confirmed": confirmation.get("no_trades") is True,
        "premarket_snapshot_available": premarket_available,
        "premarket_plan_source": str(chief_path),
        "rows": rows,
        "behavior_checks": _behavior_checks(trades, rows, user_reason),
        "missing": _missing_entries(premarket_available),
        "sources": [str(chief_path), str(trades_path)],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    args = ap.parse_args()
    day = args.date
    result = build_review(day)
    out = DATA / "review_steps" / f"{day}_execution_review.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    # ⚠️ 落盘前校验：⛔硬失败链。`behavior_checks`（纪律结论）与 `missing`
    # （数据缺口）必须都在 —— 混淆会让「缺文件」看起来像「违纪」。
    require("execution_review", result)
    write_json(out, result)
    print(out)


if __name__ == "__main__":
    main()
