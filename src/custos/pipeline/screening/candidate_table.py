# -*- coding: utf-8 -*-
"""Screening 链第 4 段：渲染备选表格（candidate_table）。

读 ``data/stock_pool/{date}_stock_pool.json``，渲染
``artifacts/reports/daily/{date}/{date}_1800_candidate_table.md``
（2026-08-12 起按日期目录归档，废除 _supporting；2026-08-29 起文件名带 18:00 时点标记），
按 bucket 分组，供日报证据层引用。stock_pool 缺失时输出降级说明，
绝不报错、绝不阻塞主链。

CLI::

    uv run python src/custos/pipeline/screening/candidate_table.py --date YYYY-MM-DD
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Callable, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


from custos.core.paths import (  # noqa: E402
    read_json_or,
    PLANS,
    QUALITY_DIR,
    SCREEN_FORMULA_REGISTRY_FILE,
    STOCK_POOL_DIR,
    daily_report_dir,
)
from custos.core.runtime_guards import normalize_regime  # noqa: E402
from custos.core import report_audit  # noqa: E402
from custos.pipeline.market_timing import amv_context  # noqa: E402  L3 同层，只描述

PATTERN_LABELS = {
    "bbi_above": "BBI上",
    "j_low": "低J",
    "volume_contraction": "缩量",
    "reversal_k_candidate": "反转K",
    "relative_strength_strong": "强RS",
}

WAVE_LABELS = {"buildup": "建仓", "rally": "拉升", "sprint": "冲刺"}


def _cz_tags(c: dict) -> str:
    """CZ 标签：底部放量⭐⭐ / ⭐⭐⭐（v0.648，技术分 +6 / +10）。
    🔄 v0.648 前显示「龙头量」「底部巨量」（已并入底部放量、技术分归零）；v0.576 去掉「五日」与「撤退」。"""
    bv = c.get("base_volume") or {}
    return f"底部放量{bv.get('stars') or ''}" if bv.get("hit") else "-"


def _fmt(v: Any, suffix: str = "") -> str:
    if v is None:
        return "-"
    return f"{v}{suffix}"


_load_json = read_json_or  # v0.621 缺失 / 损坏返回 default 的唯一实现（core/paths）


def _sig_nm(c: dict) -> str:
    return f"{c.get('code')} {c.get('name') or ''}".strip()


def _signal_cell(cand: dict) -> str:
    """主表「标注」单元：`4/9 QG·RS·B2` + 负向 ⚠️（分母 = 正向标注总数）。"""
    sig = cand.get("signals")
    if not isinstance(sig, dict):
        return "-"
    sm = sig.get("summary") or {}
    parts = [str(sm.get("label") or "-")]
    if sm.get("abbrs"):
        parts.append("·".join(sm["abbrs"]))
    if sm.get("neg_abbrs"):
        parts.append("⚠️" + "·".join(sm["neg_abbrs"]))
    return " ".join(parts)


def _gate_missing_notice() -> list[str]:
    """门控结论缺失时的降级提示行。"""
    return [
        "> ⚠️ 运行门控结论缺失（未跑 runtime_gate）：无法评估当日数据可信度，"
        "本表候选仍为策略选股结果，请自行核实行情与 0AMV 新鲜度。",
        "",
    ]


def _position_gate_note(pg: dict) -> list[str]:
    """加仓授权提示：未授权时一行；已授权/无 position_gate 时为空。"""
    if pg and not pg.get("allow_position_increase"):
        reason = (
            "；".join(str(x) for x in (pg.get("limitations") or [])) or "门控未授权"
        )
        return [f"> 加仓授权：**未授予**（{reason}）"]
    return []


def _gate_advisory_lines(mq: dict, pg: dict) -> list[str]:
    """门控有受限项时的提示区块主体；数据齐全（pass 且无受限项）返回空。"""
    status = mq.get("status")
    limitations = list(mq.get("limitations") or [])
    if status in {"pass"} and not limitations:
        return []  # 数据齐全，不占版面

    lines = ["## 🚦 数据可信度提示（门控建议·不影响上方选股结果）", ""]
    lines.append(
        f"> 市场数据质量：**{status or '未知'}**"
        f"（score={mq.get('quality_score', 'NA')}）"
        f"；0AMV 新鲜：**{'是' if mq.get('amv_ok') else '否'}**"
    )
    if not mq.get("amv_ok"):
        lines.append(
            "> ⚠️ **0AMV 不新鲜 ⇒ 上方 0AMV/市场许可一栏的 regime 值可能来自过期数据**，"
            "据它判断的「空头不买」「待0AMV做多」分档相应不可全信。"
        )
    if limitations:
        lines.append("> 受限项：" + "；".join(str(x) for x in limitations))
    lines += _position_gate_note(pg)
    lines.append(
        "> 本区块只作提示：候选池的分层、next_step 与信号一览均为选股链原始输出，"
        "未被门控改写；执行力度请结合本提示自行裁量。"
    )
    lines.append("")
    return lines


def _gate_advisory_section(date: str, gate: Optional[dict] = None) -> list[str]:
    """运行门控**建议**区块（独立于选股结果）。

    设计边界（2026-08-03 定）：18:00 是纯粹的选股流程，门控**不得影响选股结果**——
    不改 bucket、不改 next_step、不改分层、不筛掉任何候选，只在表里单独给出建议。

    这样定的三个理由：
      ① 选股结果保持与回测同口径。若门控改写分层，live 选出的候选就无法与回测结果
         对照，"策略本身选出了什么"变得不可回溯。
      ② 职责分离：选股逻辑不混入运行时数据质量判断。
      ③ 可复现：同一天重跑，候选表不因数据新鲜度而变。

    门控通过时不占版面（返回空），只在有受限项时提示。
    """
    if gate is None:
        gate = _load_json(QUALITY_DIR / f"{date}_runtime_gate.json", {})
    if not isinstance(gate, dict) or not gate:
        return _gate_missing_notice()
    return _gate_advisory_lines(
        gate.get("market_quality") or {}, gate.get("position_gate") or {}
    )


def _rd_hit(c: dict) -> bool:
    """RD（RSI 深水区）证据命中判定——三态 fail-closed：只有 ``hit`` 亮灯，
    ``miss`` / ``unavailable``（数据不足）都不亮，绝不把「不知道」显示成「命中」。"""
    return ((c.get("signals") or {}).get("rsi_deep_oversold") or {}).get(
        "state"
    ) == "hit"


def _action_names_or_none(cands: list[dict]) -> str:
    """行动区名单（可买/观察价位）：RD 证据命中的候选名后亮 ⚡RD 灯。

    v0.229（TODO #64，owner 拍板接线方式=门内提醒）：只在**已过线进入行动
    视野**的候选上亮灯——不动分层、不动技术分、不动 gate 过滤；RD 标注层
    （signal_labels）保持现状。
    """
    return (
        "、".join(f"{_sig_nm(c)} ⚡RD" if _rd_hit(c) else _sig_nm(c) for c in cands)
        or "无"
    )


def _sector_of(c: dict) -> str:
    """板块列口径：TDX 细分行业优先，缺则主题族，再缺「未知」。"""
    return str(c.get("industry") or c.get("sector") or "未知")


def _ordered(candidates: list[dict]) -> list[dict]:
    """排序（v0.697，owner 2026-12-17）：状态一级 → 同状态内技术分降序 → 代码。
    🔄 v0.687 的板块分组撤销；技术分只影响阅读顺序。R56 的负证据仍是「按分选取」，
    不反对 owner 按分浏览，不恢复技术分的决策 / 分层作用。"""

    def st(c: dict) -> int:
        return STATUS_ORDER.get(str(c.get("b1_status") or ""), len(STATUS_ORDER))

    return sorted(
        candidates,
        key=lambda c: (
            st(c),
            -((c.get("score_detail") or {}).get("technical_score") or 0),
            str(c.get("code")),
        ),
    )


def _by_status(candidates: list[dict], status: str) -> list[dict]:
    """b1_status == status 的候选，排序同总表（状态 → 技术分降序）。"""
    return _ordered([c for c in candidates if c.get("b1_status") == status])


def _signal_overview(lines, is_bear, candidates):
    """⭐ 今日信号一览（v0.697，owner 2026-12-17）：按 B1 规则状态 ``b1_status`` 分组。

    可买 = 0AMV 做多 ∧ J<13 ∧ QSX>DKX ∧ 无风控否决；待0AMV做多 = 同技术条件，仅缺 0AMV；
    观察价位 = 其他 J<13 ∧ 无否决（含 QSX≤DKX）。⚠️ 空头 regime 先打禁买提示。
    """
    _buy = _by_status(candidates, "可买")
    _obs = _by_status(candidates, "观察价位")
    _wait = _by_status(candidates, "待0AMV做多")
    lines.append("## ⭐ 今日信号一览")
    lines.append("")
    if is_bear:
        lines.append(
            "> **0AMV 空头：今日无可买信号（纪律：空头不买）**。待 0AMV 转多后看升级。"
        )
        lines.append("")
    lines.append(
        f"- **可买（0AMV 做多 + J<13 + QSX>DKX + 无风控否决）**：{_action_names_or_none(_buy)}"
    )
    lines.append(
        f"- **观察价位（其他 J<13 + 无风控否决，含 QSX≤DKX）**：{len(_obs)} 只（明细见候选总表「状态」列）"
    )
    if (
        _wait
    ):  # v0.543（owner 2026-11-18）：名单常有大片，只给计数，明细看总表「状态」列
        lines.append(
            f"- **待0AMV做多（J<13 + QSX>DKX + 无否决，仅缺 0AMV）**：{len(_wait)} 只（明细见候选总表「状态」列）"
        )
    if any(_rd_hit(c) for c in [*_buy, *_obs]):
        # v0.678（TODO #132，owner 2026-12-10「压缩下」）：每日重复的长说明压成一句，R21 证据与止损口径移到文末「研究标注」列说明
        lines.append(
            "> ⚡RD = RSI 深水区（RSI14 < 25），**仅提示，不改判定**；依据见文末列含义「研究标注」。"
        )
    lines.append("")


def _pool_tags(c):
    # 未知 patterns 键（上游新增标签/脏数据）不得 KeyError 打挂整张表：
    # 用 .get 兜底并把原始键名留在表里，好让"多了个没登记的标签"看得见（审计）。
    return (
        "、".join(
            PATTERN_LABELS.get(t, str(t))
            for t, hit in (c.get("patterns") or {}).items()
            if hit
        )
        or "-"
    )


def _fq_disp(c):
    fq = c.get("fundamental_quality") or {}
    tier = fq.get("tier", "-") or "-"
    # v0.583（owner 2026-11-25）：好公司（优、非三无）∧ 三低量价（回撤 ≥40% + 近 5 根地量）⇒「优·三低」，只提醒
    if tier == "优" and not fq.get("sanwu") and (c.get("three_lows") or {}).get("hit"):
        return "优·三低"
    return tier + ("⚠三无" if fq.get("sanwu") else "")


_STATUS_DISP = {
    "可买": "✅",
    "观察价位": "👀",
    "待0AMV做多": "⏳",
    "受限": "🔍",
}


#: 候选总表一级排序：可买 → 待0AMV做多 → 观察价位 → 受限 → 其余
STATUS_ORDER: dict[str, int] = {"可买": 0, "待0AMV做多": 1, "观察价位": 2, "受限": 3}


def _status_of(c: dict) -> str:
    """单表「状态」列：直接显示 score_candidates 的 B1 规则状态 ``b1_status``（v0.529）。"""
    return _STATUS_DISP.get(str(c.get("b1_status") or ""), "-")


def _trigger_cell(c: dict) -> str:
    """触发：公式命中 · 模式标签 · CZ 标签 · 波浪（合成一格，空项不显示）。"""
    parts = [
        "、".join(c.get("formula_hits") or []),
        _pool_tags(c) if _pool_tags(c) != "-" else "",
        _cz_tags(c) if _cz_tags(c) != "-" else "",
        WAVE_LABELS.get(str((c.get("wave") or {}).get("wave_type")), ""),
    ]
    return " · ".join(p for p in parts if p) or "-"


def _evidence_cell(c: dict) -> str:
    """证据标记（只标注，不进判定）：命中才显示，未命中不占位。"""
    detail = c.get("score_detail") or {}
    fit = detail.get("factor_contrib", {}).get("perfect_b1_fit")
    sr = (c.get("s_reversal") or {}).get("s_reversal")
    pp = (c.get("platform_pullback") or {}).get("platform_high")
    sw = (c.get("swing_state") or {}).get("state")
    hg = c.get("hourglass_b1") or {}
    hg_ago = (hg.get("event") or {}).get("bars_ago") if hg.get("hit") else None
    tags = [
        sw or "",  # v0.561 走势三态 v4（只展示，后段约 2/3 准确）
        f"贴合{fit}" if fit else "",
        "ADX25" if c.get("adx25") else "",
        f"S反转{sr}" if sr is not None else "",
        f"沙漏后B1(前{hg_ago}根)"
        if hg_ago is not None
        else "",  # v0.681，owner 2026-12-11
        "W底" if (c.get("w_bottom") or {}).get("hit") else "",
        # v0.661：红肥绿瘦改看 v2（技术分 +7）；🔄 原近 10 根底部区的旧红肥绿瘦（red_fat_green_thin）不再展示
        "红肥绿瘦" if (c.get("red_green") or {}).get("status") == "red_fat" else "",
        f"平台回踩✓@{_fmt(pp)}" if pp else "",
    ]
    return "、".join(t for t in tags if t) or "-"


#: 单表列含义（v0.478 改版；口径以代码为准，改判定须同步本表）
COLUMN_LEGEND = [
    (
        "板块",
        "TDX 细分行业（缺则主题族）+ 板块状态（只提示不进分）；🔥N = 近 10 个交易日进细分行业当日涨幅前十 N 次",
    ),
    (
        "基本面",
        "公司品质档 优/中/差（当前快照，非 PIT；⚠三无=三无标记）",
    ),
    (
        "市值",
        "总市值（亿元）= 总股本 × 当日收盘价；仅展示，不进技术分或分层",
    ),
    (
        "技术分",
        "八段 patterns 累加分（score_candidates.technical_score）；**未校准启发式**，R6/R19/R42 证排序无效，R56 组合层按技术分从高往低取两段都差于随机取，只作参考；"
        "总表按状态排序，同状态内技术分降序；只决定阅读顺序，不恢复打分决策",
    ),
    (
        "状态",
        "B1 规则（v0.698）：状态栏只显示图标。✅可买 = 0AMV 做多 + J<13 + QSX>DKX + 无风控否决；⏳待0AMV做多 = J<13 + QSX>DKX + 无否决，仅缺 0AMV；👀观察价位 = 其他 J<13 + 无否决（含 QSX≤DKX）；🔍受限 = B1 点但被风控否决（出货 high / MACD 三打白骨精；冲刺波 v0.649 起、疑似一波流、出货 watch 只标记）",
    ),
    (
        "触发",
        "公式命中 · 模式标签（BBI上/低J/缩量/反转K/强RS）· CZ 标签（底部放量⭐⭐ / ⭐⭐⭐，v0.648 起取代龙头量 / 底部巨量）· 波浪（建仓/拉升/冲刺）",
    ),
    (
        "证据标记",
        "只标注不进判定：开头的走势（如「上涨转下跌」）=B1 前 120 根最近 1~2 段（震荡上涨 / 横盘震荡 / 震荡下跌，有转折记 X转Y；未校准完，约 2/3 准确）；贴合=完美 B1 贴合分；ADX25；S反转=S 型反转分；沙漏后B1(前N根)=N 根前出现过「先收敛、后放量突破」（突破前 10 根振幅、均量比再前 10 根缩到 0.75 倍、0.8 倍以内，突破日收盘站上前 20 根最高价、量 ≥20 日均量 1.2 倍），只看近 40 根，当根 J<13；W底；红肥绿瘦（v0.661 起为 120 根底部之后阳多量大、无放量阴，技术分 +7）；平台回踩✓@平台高（平台高即自然止损位）",
    ),
    (
        "研究标注",
        "研究标注（v0.529 只留 RD = RSI 深水区、SB = 异动后的 B1）：命中数/可评 + 缩写；只作观察记录，不进判定。"
        "SB（v0.680）= 近 40 根内有横盘 / 震荡里的放量异动（量 ≥3 倍、涨 ≥4%、不在前 120 根高位、异动前 60 根区间宽 ≤50%），当根 J<13。"
        "RD = RSI14 < 25（R21 跨窗证据：深水 RSI 四档出场压基底 +26~+42pp）；R21 显示深水配 12% 宽止损最优，"
        "与 live 现行 −7%/−10% 不同，是否联动另行拍板（现在不联动）。行动区名单里命中 RD 的票名后亮 ⚡RD",
    ),
    (
        "风险",
        "风控标记（中文显示）：带「否决」的会让状态变为受限；其余只是提醒（如出货观察、MACD 顶背离减分、量能退潮）",
    ),
]


#: 风险列中文（owner 2026-11-18；stock_pool 产物仍存英文键，只改展示）
RISK_ZH: dict[str, str] = {
    "distribution_high": "出货（高，否决）",
    "distribution_watch": "出货（观察）",
    "distribution_top_bear": "顶部放量阴（提醒）",
    "distribution_detected_cap_disabled": "出货（已检出，封顶关闭）",
    "macd_three_peaks": "MACD 三打白骨精（否决）",
    "macd_top_divergence": "MACD 顶背离（减分）",
    "macd_overextended": "MACD 乖离过大",
    "macd_divergence_detected_cap_disabled": "MACD 背离（已检出，封顶关闭）",
    "non_one_wave_revoked": "疑似一波流 / 出货（否决）",
    "non_one_wave_revoked_cap_disabled": "疑似一波流 / 出货（提醒）",  # 🔄 v0.665 起不再产生，留给历史候选文件显示
    "one_wave": "一波流（提醒）",
    "sprint_wave_first_b1_forbidden": "冲刺波首个 B1（否决）",
    "sprint_wave_detected_cap_disabled": "冲刺波（提醒）",  # v0.649 owner 2026-12-03：受限改提醒
    "main_force_retreat": "量能退潮",
    "main_force_retreat_cap_disabled": "量能退潮（仅标记）",
    "low_liquidity": "流动性偏低",
    "is_holding": "已持仓",
    "sector_score_unavailable": "板块分缺失",
}


def _risk_cell(c: dict) -> str:
    return (
        "、".join(RISK_ZH.get(str(f), str(f)) for f in (c.get("risk_flags") or []))
        or "-"
    )


def _unified_table(lines, candidates, is_bear, hot_hits=None):
    """v0.478（owner 2026-11-03）：去掉 A/B/C/D 分池与 Top5，全部候选一张表（技术分降序）。
    v0.529：状态列 = B1 规则状态；资金意图列去掉（TODO #124）。"""
    rows = _ordered(candidates)  # v0.697：状态 → 技术分降序（板块分组撤回）
    lines.append(f"## 📋 候选总表（{len(rows)} 只，按状态排序，同状态内按技术分降序）")
    lines.append("")
    if not rows:
        lines.append("（空）")
        lines.append("")
        return
    lines.append(
        "| 代码 | 名称 | 板块 | 基本面 | 市值 | 技术分 | 状态 | 触发 | 证据标记 | 研究标注 | 风险 |"
    )  # v0.668：基本面后新增总市值（亿元），只展示
    lines.append("|---|---|---|---|---:|---:|---|---|---|---|---|")
    for c in rows:
        sector = c.get("industry") or c.get("sector", "未知")
        if hot_hits and sector in hot_hits:
            sector = f"🔥{hot_hits[sector]} {sector}"  # v0.529：近 10 日进涨幅前十次数
        state = (c.get("sector_heat_filter") or {}).get("sector_state")
        lines.append(
            f"| {c.get('code')} | {c.get('name')}"
            f" | {sector}{f'（{state}）' if state else ''}"
            f" | {_fq_disp(c)}"
            f" | {_fmt((c.get('financials') or {}).get('market_cap_yi'), ' 亿')}"
            f" | {_fmt((c.get('score_detail') or {}).get('technical_score'))}"
            f" | {_status_of(c)}"
            f" | {_trigger_cell(c)}"
            f" | {_evidence_cell(c)}"
            f" | {_signal_cell(c)}"
            f" | {_risk_cell(c)} |"
        )
    lines.append("")


def _legend_section() -> list[str]:
    out = ["## 📖 列含义", ""]
    out += [f"- **{k}**：{v}" for k, v in COLUMN_LEGEND]
    out.append("")
    return out


def _header_lines(
    pool: dict,
    date: str,
    context_lines: Optional[Callable[[str, str], list[str]]] = None,
    breadth_lines: Optional[Callable[[str], list[str]]] = None,
) -> list[str]:
    """表头 + 可审计块 + 选股链状态行；背景由生产入口显式注入。"""
    # 可审计块（原待办 #29，已实现）：本表实际读过的输入（stock_pool 本体 + 门控结论）
    audit = report_audit.build(
        date,
        "candidate_table",
        [
            STOCK_POOL_DIR / f"{date}_stock_pool.json",
            QUALITY_DIR / f"{date}_runtime_gate.json",
        ],
    )
    amv_background = (
        context_lines(date, str(pool.get("amv_state") or ""))
        if context_lines is not None
        else []
    )
    return [
        f"# 公式选股备选池｜{date}",
        "",
        *report_audit.render_md(audit),
        f"> 选股链状态：{pool.get('status', '未知')}"
        + (f"（{pool['degraded_reason']}）" if pool.get("degraded_reason") else "")
        + f"；0AMV：{pool.get('amv_state', '未知')}；市场许可：{pool.get('market_permission', '未知')}",
        *amv_background,
        *(breadth_lines(date) if breadth_lines is not None else []),
        "> 本表为证据层候选，不构成买入计划；可买 / 观察价位亦须经总控与风控审批。列含义见文末。",
        "",
    ]


def render_table(
    pool: dict,
    date: str,
    gate: Optional[dict] = None,
    context_lines: Optional[Callable[[str, str], list[str]]] = None,
    hot: Optional[dict] = None,
    breadth_lines: Optional[Callable[[str], list[str]]] = None,
) -> str:
    lines = _header_lines(
        pool, date, context_lines=context_lines, breadth_lines=breadth_lines
    )
    candidates = pool.get("candidates") or []
    # 与 score_candidates 共用同一套归一,避免"报告说空头不买、A池却仍生成买入计划"的自相矛盾
    is_bear = normalize_regime(pool.get("amv_state") or "") == "空头"
    # 🚦 门控建议:独立区块,置于信号一览之前(先知道数据可不可信,再看信号)。
    # **不改任何分层/next_step** —— 18:00 是纯粹选股流程,详见 _gate_advisory_section。
    lines += _gate_advisory_section(date, gate)
    # ⭐ 置顶:今日信号一览——可买/观察价位/待0AMV做多 三档,一眼看清"今天哪些是真信号"
    _signal_overview(lines, is_bear, candidates)
    # v0.478（owner 2026-11-03）：去掉 A/B/C/D 分池、Top5 与 🐂/🔍/📡 三个子区，全部候选并成一张总表，
    # 判定结果收进「状态」列；门内提醒保留；文末列含义。
    if hot is not None:  # v0.529（TODO #125）：热门细分行业，只作标注
        from custos.pipeline.screening import hot_sectors  # noqa: PLC0415

        lines += hot_sectors.render_lines(hot)
    hot_hits = {h["industry"]: h["hits"] for h in (hot or {}).get("hot") or []}
    _unified_table(lines, candidates, is_bear, hot_hits)
    # v0.580（owner）：RD / SB 已在总表「研究标注」列展示，撤去重复的信号标注一览。
    lines += _in_gate_reminder_section(candidates)
    lines += _legend_section()
    return "\n".join(lines)


# 门内提醒单行上限：异动强命中在池内可能有数百只，只列日 J 最低的前 N 只
_IN_GATE_REMINDER_TOP_N = 20


def _enabled_manual_pools() -> dict[str, str]:
    """门内提醒与初筛共用注册表口径：只取当前启用的自选池。"""
    registry = _load_json(SCREEN_FORMULA_REGISTRY_FILE, {})
    return {
        str(p["id"]): str(p.get("block_name") or p["id"])
        for p in registry.get("manual_pools") or []
        if p.get("enabled", True) and p.get("id")
    }


def _in_gate_reminder_section(candidates: list) -> list[str]:
    """已启用自选池内 J≤13 的票，仅提醒，不改变判定与排序。

    v0.160 起不再要求异动强；v0.581 起池清单直接读注册表 ``manual_pools``，
    当前为老登 / 科技 / 医药，不再绑定已撤销的震荡池。
    """
    pools = _enabled_manual_pools()
    pool_names = " / ".join(pools.values()) or "未配置自选池"
    out = [
        f"## 📌 门内提醒（{pool_names} · J≤13）",
        "",
        f"> 已启用自选池（{pool_names}）内、J≤13 的票（不再要求异动强）。"
        "**仅提醒**，不改变判定与排序；按日 J 从小到大最多列前 "
        f"{_IN_GATE_REMINDER_TOP_N} 只。",
        "",
    ]
    hits = [
        c
        for c in candidates
        if set(c.get("formula_hits") or []) & pools.keys()
        and (c.get("daily_j") is not None and c.get("daily_j") <= 13)
    ]
    if not hits:
        out.append("（今日无）")
        out.append("")
        return out
    out.append("| 代码 | 名称 | 日J | 涨跌幅 | 异动判据 | 技术分 |")
    out.append("|---|---|---:|---:|---|---:|")
    hits.sort(key=lambda c: c.get("daily_j"))
    for c in hits[:_IN_GATE_REMINDER_TOP_N]:
        triggers = "、".join(
            t
            for t, hit in (
                ("底部巨量", (c.get("bottom_volume") or {}).get("hit")),
                ("放量点火", (c.get("ignition") or {}).get("hit")),
            )
            if hit
        )
        out.append(
            f"| {c.get('code')} | {c.get('name')}"
            f" | {_fmt(c.get('daily_j'))}"
            f" | {_fmt(c.get('change_pct'))}"
            f" | {triggers or '-'}"
            f" | {_fmt((c.get('score_detail') or {}).get('technical_score'))} |"
        )
    if len(hits) > _IN_GATE_REMINDER_TOP_N:
        out.append(f"\n> 共 {len(hits)} 只命中，仅列前 {_IN_GATE_REMINDER_TOP_N} 只。")
    out.append("")
    return out


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        description="screening 链第 4 段：渲染备选表格（证据层）"
    )
    parser.add_argument("--date", required=True, help="交易日期 YYYY-MM-DD")
    args = parser.parse_args(argv)

    pool_path = STOCK_POOL_DIR / f"{args.date}_stock_pool.json"
    pool = read_json_or(pool_path, None)

    if pool is None:
        audit_lines = report_audit.render_md(
            report_audit.build(args.date, "candidate_table", [pool_path])
        )
        text = (
            f"# 公式选股备选池｜{args.date}\n\n" + "\n".join(audit_lines) + "\n"
            "> 当日未运行选股链（stock_pool.json 缺失或不可解析）。\n"
        )
        status = "missing_pool"
    else:
        from custos.pipeline.screening import formula_screen  # noqa: PLC0415
        from custos.pipeline.screening import hot_sectors  # noqa: PLC0415

        text = render_table(
            pool,
            args.date,
            context_lines=amv_context.context_lines,
            hot=hot_sectors.hot_for(args.date),
            breadth_lines=formula_screen.breadth_lines,
        )  # 真正的 18:00 候选表头部（v0.515）；热门细分行业（v0.529）；全市场 J<13（v0.702）
        status = pool.get("status", "ok")

    # 归到**目标交易日**的目录（candidate_table 的 --date 就是 target）：
    # 它是「为 target 日准备的候选表」，盘前查当日报告时自然在 target 目录下找。
    out_dir = daily_report_dir(args.date, PLANS)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{args.date}_1800_candidate_table.md"
    out_path.write_text(text, encoding="utf-8")

    print(
        json.dumps(
            {"date": args.date, "status": status, "output": str(out_path)},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
