# -*- coding: utf-8 -*-
"""市场阶段与仓位（v0.702，复盘去失真第 2 步）：**只描述，不进任何判定**，不改仓位规则。

口径：
- 仓位上限 = 0AMV 两档（做多 ≤80% / 其余 ≤30%，``market_timing_scorer.status_from_amv``；质量门 blocked 时 20%），
  从 chief / next_day_plan 的 ``total_position_range`` 文本取上限。**收盘定、下一交易日用**：今日适用的上限 =
  前一交易日复盘的 ``next_day_plan``；今日 chief 的上限给明日。
- 「有可买未买」：前一交易日 18:00 候选的「可买」名单非空、前一交易日 0AMV 为做多、收盘仓位比今日上限低
  ``UNDERWEIGHT_GAP`` 以上，且今日没有任何买入。B1 买入还要看开盘量比与盘中走势，所以只是「请写原因」的提醒，不算违规。
- 0AMV 段第几天：台账 confirmed 记录按粘滞状态机重放（``amv_context.ledger_confirmed`` / ``replay``，与 live 同口径）。
"""

from __future__ import annotations

import re
from typing import Any

from custos.core.code_utils import bare_code as bare
from custos.core.code_utils import fnum as optional_finite
from custos.core.runtime_guards import normalize_regime
from custos.pipeline.market_timing.amv_context import ledger_confirmed, replay

LONG = "做多"
#: 收盘仓位比上限低这么多才提示「有可买未买」（单票上限 20%，一笔 B1 常见 10%）。
UNDERWEIGHT_GAP = 0.10
#: 超上限的容差（行情 / 权益取数的舍入）。
OVER_CAP_EPS = 0.005

_PCT = re.compile(r"(\d+(?:\.\d+)?)\s*%")


def cap_from_range(text: Any) -> float | None:
    """「0%-80%」→ 0.8（取最后一个百分数）；解析不了返回 None。"""
    found = _PCT.findall(str(text or ""))
    return float(found[-1]) / 100.0 if found else None


def amv_streak(lines: list[str], day: str) -> dict | None:
    """截至 ``day`` 的 0AMV 状态与段内第几天（含翻转日）；台账无记录返回 None。

    ``open_start=True`` 表示当前段从台账第一条就开始了，真实段长不止 ``day_k``。"""
    return streak_of(replay(ledger_confirmed(lines)), day)


def streak_of(replayed: list[dict], day: str) -> dict | None:
    """同 ``amv_streak``，输入是已重放的 ``amv_context.replay`` 结果（周 / 月报逐日调用时只解析一次台账）。"""
    days = [r for r in replayed if r["date"] <= day]
    if not days:
        return None
    state = days[-1]["state"]
    k = 1
    while k < len(days) and days[-k - 1]["state"] == state:
        k += 1
    return {
        "state": state,
        "day_k": k,
        "since": days[-k]["date"],
        "ledger_last": days[-1]["date"],
        "open_start": k == len(days),
    }


def buyable(pool: Any) -> list[dict] | None:
    """18:00 stock_pool → 「可买」名单 [{code, name}]；产物缺失 / 形状不对返回 None（不等于名单为空）。"""
    if not isinstance(pool, dict) or not isinstance(pool.get("candidates"), list):
        return None
    out = []
    for c in pool["candidates"]:
        if isinstance(c, dict) and c.get("b1_status") == "可买":
            code = bare(c.get("code"))
            out.append({"code": code, "name": str(c.get("name") or code)})
    return out


def bought_codes(execution: Any) -> set[str] | None:
    """execution_review → 当日有买入成交的裸代码；缺 ``rows`` 返回 None（没核对 ≠ 没买）。"""
    rows = (execution or {}).get("rows") if isinstance(execution, dict) else None
    if not isinstance(rows, list):
        return None
    return {
        bare(row.get("code"))
        for row in rows
        for t in row.get("actual_trades") or []
        if t.get("交易类别") == "买入"
    }


def prev_regime(review: dict | None) -> str | None:
    """前一交易日复盘 JSON 里的 0AMV 有效状态（归一）；缺失返回 None。"""
    raw = ((review or {}).get("amv") or {}).get("effective_state")
    if not raw:
        return None
    s = normalize_regime(raw)
    return None if s == "未知" else s


def day_facts(
    *,
    regime_prev: str | None,
    cap_today: float | None,
    cap_next: float | None,
    position: Any,
    buyable_prev: list[dict] | None,
    bought: set[str] | None,
) -> dict:
    """一天的阶段 / 仓位事实（1700 与周报共用的纯函数）。缺数据的项为 None，不猜。"""
    pos = optional_finite(position)
    codes = None if buyable_prev is None else {c["code"] for c in buyable_prev}
    in_list = (
        sorted(bought & codes) if bought is not None and codes is not None else None
    )
    off_list = (
        sorted(bought - codes) if bought is not None and codes is not None else None
    )
    over_today = (
        None if pos is None or cap_today is None else pos > cap_today + OVER_CAP_EPS
    )
    over_next = (
        None if pos is None or cap_next is None else pos > cap_next + OVER_CAP_EPS
    )
    unbought = None
    if (
        regime_prev is not None
        and buyable_prev is not None
        and bought is not None
        and pos is not None
        and cap_today is not None
    ):
        unbought = (
            regime_prev == LONG
            and bool(buyable_prev)
            and not bought
            and cap_today - pos >= UNDERWEIGHT_GAP
        )
    return {
        "regime_prev": regime_prev,
        "cap_today": cap_today,
        "cap_next": cap_next,
        "position": pos,
        "buyable_n": None if buyable_prev is None else len(buyable_prev),
        "bought_in_list": in_list,
        "bought_off_list": off_list,
        "over_cap_today": over_today,
        "over_cap_next": over_next,
        "unbought": unbought,
    }


def _pct(x: float | None) -> str:
    return "待确认" if x is None else f"{x:.1%}"


def _cap(x: float | None) -> str:
    return "待确认" if x is None else f"{x:.0%}"


def _streak_text(streak: dict | None, regime: str) -> str:
    if streak is None:
        return f"0AMV {regime}（台账无记录，段内天数未知）"
    more = "以上" if streak.get("open_start") else ""
    text = (
        f"0AMV {streak['state']}第 {streak['day_k']} 天{more}（自 {streak['since']}）"
    )
    if streak["state"] != regime:
        text += f"；⚠ 台账重放状态与报告有效状态（{regime}）不一致"
    return text


def render_lines(
    facts: dict,
    *,
    prev_day: str | None,
    streak: dict | None,
    regime: str,
    buyable_prev: list[dict] | None,
) -> list[str]:
    """§3.3 正文（markdown 行）。"""
    out = [
        "",
        "### 3.3 市场阶段与仓位（只描述，不进判定）",
        "",
        f"- 阶段：{_streak_text(streak, regime)}。",
        f"- 仓位：收盘 **{_pct(facts['position'])}**；今日适用上限 **{_cap(facts['cap_today'])}**"
        + (
            f"（{prev_day} 收盘 0AMV {facts['regime_prev'] or '未知'} 定）"
            if prev_day
            else "（缺前一交易日复盘）"
        )
        + f"；明日上限 **{_cap(facts['cap_next'])}**（今日 0AMV {regime}）。",
    ]
    pos, cap_t, cap_n = facts["position"], facts["cap_today"], facts["cap_next"]
    if facts["over_cap_today"]:
        out.append(f"- ⚠ 收盘仓位高于今日适用上限 {(pos - cap_t) * 100:.1f} 个百分点。")
    if facts["over_cap_next"] and not facts["over_cap_today"]:
        out.append(
            f"- 📌 明日上限降到 {_cap(cap_n)}，收盘仓位高出 {(pos - cap_n) * 100:.1f} 个百分点。"
        )
    if buyable_prev is None:
        out.append(
            f"- 可买名单：`unavailable`（{prev_day or '前一交易日'} 18:00 候选产物缺失），有可买未买未判读。"
        )
        return out
    name_of = {c["code"]: c["name"] for c in buyable_prev}
    names = "、".join(name_of.values()) or "无"
    in_list, off_list = facts["bought_in_list"], facts["bought_off_list"]
    if in_list is None:
        bought_text = "今日买入未核对（execution_review 缺 rows）"
    else:
        bought_text = f"今日买入其中 {len(in_list)} 只" + (
            f"（{'、'.join(name_of[c] for c in in_list)}）" if in_list else ""
        )
        if off_list:
            bought_text += f"，名单外买入 {len(off_list)} 只（{'、'.join(off_list)}）"
    out.append(
        f"- 前一交易日 18:00 可买 {len(buyable_prev)} 只（{names}）；{bought_text}。"
    )
    if facts["unbought"]:
        out.append(
            f"- ⚪ **有可买未买**：0AMV 做多、名单非空、仓位比上限低 {UNDERWEIGHT_GAP * 100:.0f} 个百分点以上，今日无买入——"
            "请在交易记录里写原因（开盘量比 / 盘中走势 / 其他），不算违规。"
        )
    return out
