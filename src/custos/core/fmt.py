"""报告文本格式化 —— 把数值渲染成人读的文本，缺数时给**明确的占位符**。

为什么单独一个模块：`_number` 与 `pct_text` 各有两份实现，而 `pct_text` 的两份
**同名不同行为**，其中一份修过一个另一份没修的 bug（见下）。

⚠️ 刻意**不**把项目里全部十几个一次性格式化助手（`_fmt_num` / `_pct` / `num` / `pct` …）
都搬进来：它们的占位文本各随所在报告的行文（`待确认` / `缺失` / `unavailable`），
强行统一会改报告措辞而收益有限。这里只收敛**真正重复**的那几个，
占位文本做成参数而不是写死。
"""

from __future__ import annotations

import math


def _finite_or_none(value) -> float | None:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def num_text(value, digits: int = 2, missing: str = "待确认") -> str:
    """定点小数文本；缺失 / 非有限值渲染 `missing`。

    🔄 v0.624（owner 2026-11-30「重复逻辑统一」）：`close_review/holding_bbi.py` 的 `_number` / `_signed_number`
    改为调用这里（原注「两个纯库故意不合并」作废）。带符号版本见 `signed_num_text`。
    """
    number = _finite_or_none(value)
    return missing if number is None else f"{number:.{digits}f}"


def signed_num_text(value, digits: int = 2, missing: str = "待确认") -> str:
    """带符号定点小数文本（``+1.23`` / ``-0.50``）；缺失 / 非有限值渲染 `missing`（v0.624）。"""
    number = _finite_or_none(value)
    return missing if number is None else f"{number:+.{digits}f}"


def pct_text(value, digits: int = 2, missing: str = "unavailable") -> str:
    """带符号百分比文本；缺失 / 非有限值渲染 `missing`。

    不得用默认 0 参与格式化：那会把「不知道」伪装成「平盘」。占位文本由调用方
    按所在报告语境选择，数值有限性判断统一由本模块负责。
    """
    number = _finite_or_none(value)
    return missing if number is None else f"{number:+.{digits}f}%"
