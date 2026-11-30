# -*- coding: utf-8 -*-
"""回测板块族聚合分析——交易/候选的"板块合集"里,哪些是主流(资金共识),哪些是分散?

思路(不硬指派个股唯一板块):每只票带整个 TDX 板块族(多重归属),把回测交易的板块族倒进合集,
按"信号数/胜率/期望"聚合到板块,识别主流细分/概念;再检验**主流板块里的信号是否显著更赚**
(有≥1个主流板块归属的交易 vs 其余),回答"主流共振是否可交易"。

⚠️ 口径:一股多板块重复计(归属次数≠交易数);地区(3)/风格(5)板块默认排除,只看行业/概念/细分。
输入为 trade-sim 的 --out JSON(含逐笔 trades,即不带 --summary-only)。纯分析,绝不 raise。

用法::
    uv run python src/custos/core/factors/sector_mainstream.py --trades artifacts/logs/x.json [--top-k 10]
"""

from __future__ import annotations

import argparse
import statistics
import sys
from pathlib import Path
from typing import Any, Optional

FACTOR: dict[str, Any] = {
    "id": "sector_mainstream",
    "name": "主线板块族密度",
    "kind": "state",
    "status": "candidate",
    "evidence": "governance/research/R2_selection_price_volume.md",
    "research_ref": ["R2"],  # TODO #73 谱系回填（与 evidence 同源）
    "note": "R2：板块族+密度是准确的「窗口主线指纹」（归因工具），但「跟随主流」机械规则不成立",
    "min_bars": 1,
    "live_use": "none",  # v0.79：候选表主线指纹节删除（板块证据两次不稳+一次证伪），live 链不再引用
    "stage": "debug",  # v0.79：同 b1_pullback_fit 先例；研究侧 aggregate/CLI 仍可直接调
}


from custos.core.code_utils import bare_code  # noqa: E402  v0.622 去后缀唯一写法
from custos.core.paths import MARKET_DIR  # noqa: E402
from custos.core.paths import read_json_strict  # noqa: E402  v0.625 读 JSON 唯一写法
from custos.core.paths import write_json  # noqa: E402  v0.625 写 JSON 唯一写法

EXCLUDE_TDX_TYPES = {
    "3",
    "5",
}  # 地区/风格板块不进合集(江西板块、保险重仓之类无"主线"语义)


def invert_members(
    members: dict,
    exclude_types: bool = True,
    name_map: Optional[dict] = None,
    norm: Optional[Any] = None,
) -> dict[str, list[str]]:
    """{sector:[codes]} → code6 → [板块代码]。exclude_types=True 时剔除地区(3)/风格(5)板块。
    norm:code 归一函数(默认取前6位);sector_phase 传 _norm6 以统一口径。"""
    _n = norm or (lambda cc: str(cc)[:6])
    if exclude_types and name_map is None:
        try:
            from custos.datasource.local_tdx import tq_sector  # noqa: PLC0415

            name_map = tq_sector.load_sector_names()
        except Exception:  # noqa: BLE001
            name_map = {}
        if not name_map:
            print(
                "[WARN] sector_mainstream: 板块名称表(tdxzs.cfg)不可用,地区/风格剔除已关闭"
                "——板块族口径随环境漂移",
                file=sys.stderr,
            )
    code2secs: dict[str, list[str]] = {}
    for sec, codes in members.items():
        if exclude_types and name_map:
            t = name_map.get(bare_code(sec), {}).get("tdx_type")
            if t in EXCLUDE_TDX_TYPES:
                continue
        for cc in codes:
            code2secs.setdefault(_n(cc), []).append(sec)
    return code2secs


def load_code2secs(members_path, exclude_types: bool = True) -> dict[str, list[str]]:
    """sector_members.json 反转为 code6 → [板块代码](可选剔除地区/风格)。失败返回 {}。"""
    try:
        members = read_json_strict(Path(members_path))
        return invert_members(members, exclude_types=exclude_types)
    except Exception:  # noqa: BLE001
        return {}


def sector_name(sec: str, name_map: Optional[dict] = None) -> str:
    if name_map is None:
        try:
            from custos.datasource.local_tdx import tq_sector  # noqa: PLC0415

            name_map = tq_sector.load_sector_names()
        except Exception:  # noqa: BLE001
            name_map = {}
    return name_map.get(bare_code(sec), {}).get("name", sec)


def _tagged_trades(
    trades: list[dict], code2secs: dict[str, list[str]]
) -> tuple[list[tuple[dict, list[str]]], int]:
    """逐笔交易贴上板块族;返回 (tagged, 有归属笔数)。"""
    tagged = [(t, code2secs.get(str(t.get("code", ""))[:6], [])) for t in trades]
    classified = sum(1 for _, secs in tagged if secs)
    return tagged, classified


def _per_sector_rows(tagged: list[tuple[dict, list[str]]]) -> list[dict[str, Any]]:
    """板块维度聚合:信号数/胜率/期望/合计收益,按信号数降序。"""
    per_sec: dict[str, list[float]] = {}
    for t, secs in tagged:
        for s in secs:
            per_sec.setdefault(s, []).append(t["ret"])
    rows: list[dict[str, Any]] = []
    for s, rets in per_sec.items():
        wins = [r for r in rets if r > 0]
        rows.append(
            {
                "sector": s,
                "n": len(rets),
                "win_rate": round(len(wins) / len(rets), 3),
                "expectancy": round(statistics.mean(rets), 4),
                "total_ret": round(sum(rets), 3),
            }
        )
    rows.sort(key=lambda r: r["n"], reverse=True)
    return rows


def _stat(rets: list[float]) -> dict[str, Any]:
    """一组收益的基础统计(主流/分散对照用);空组只给 {"n": 0}。"""
    if not rets:
        return {"n": 0}
    wins = [r for r in rets if r > 0]
    return {
        "n": len(rets),
        "win_rate": round(len(wins) / len(rets), 3),
        "expectancy": round(statistics.mean(rets), 4),
        "median": round(statistics.median(rets), 4),
    }


def _mainstream_split(
    tagged: list[tuple[dict, list[str]]], mainstream: set
) -> tuple[list[float], list[float]]:
    """按是否含主流板块归属,把交易收益分成 主流内/分散 两组。"""
    in_main = [t["ret"] for t, secs in tagged if mainstream & set(secs)]
    out_main = [t["ret"] for t, secs in tagged if secs and not (mainstream & set(secs))]
    return in_main, out_main


def _render_text(
    out: dict[str, Any],
    trades: list[dict],
    classified: int,
    rows: list[dict[str, Any]],
    mainstream: set,
    lift: Optional[float],
) -> str:
    """渲染 aggregate 结果的 text 报告(键序/文案逐位保持原样)。"""
    top5_share, hhi, top_k = out["top5_share"], out["hhi"], out["top_k"]
    conc = (
        "集中"
        if (top5_share or 0) >= 0.5
        else "偏分散"
        if (top5_share or 0) < 0.3
        else "中等"
    )
    im, om = out["in_mainstream"], out["off_mainstream"]
    lines = [
        f"交易 {len(trades)} 笔(有板块归属 {classified}), 覆盖 {len(rows)} 个板块; "
        f"前5板块占归属次数 {(top5_share or 0) * 100:.0f}%({conc}), HHI {hhi}",
        f"主流(top{top_k}信号数)板块内交易: n={im.get('n')} 胜率 {(im.get('win_rate') or 0) * 100:.1f}% "
        f"期望 {(im.get('expectancy') or 0) * 100:+.2f}%/笔",
        f"分散(其余)交易:           n={om.get('n')} 胜率 {(om.get('win_rate') or 0) * 100:.1f}% "
        f"期望 {(om.get('expectancy') or 0) * 100:+.2f}%/笔",
        f"主流 vs 分散 期望差: {((lift or 0) * 100):+.2f}pp/笔 "
        f"({'主流更赚→跟随资金共识有效' if (lift or 0) > 0.003 else '≈无差/更差→主流不可直接跟随'})",
        "  主流板块: " + "、".join(sorted(mainstream)),
    ]
    lines.append(
        "  信号数 Top 板块: "
        + "; ".join(
            f"{r['sector']}({r['n']}笔,胜率{r['win_rate'] * 100:.0f}%,期望{r['expectancy'] * 100:+.2f}%)"
            for r in rows[:6]
        )
    )
    lines.append(
        "  期望 Top 板块(n≥20): "
        + (
            "; ".join(
                f"{r['sector']}({r['n']}笔,{r['expectancy'] * 100:+.2f}%)"
                for r in out["top_by_expectancy"][:6]
            )
            or "无"
        )
    )
    return "\n".join(lines)


def aggregate(
    trades: list[dict], code2secs: dict[str, list[str]], top_k: int = 10
) -> dict[str, Any]:
    """交易板块族聚合:板块维度信号数/胜率/期望 + 集中度 + 主流(top_k) vs 分散 对照。"""
    tagged, classified = _tagged_trades(trades, code2secs)
    rows = _per_sector_rows(tagged)
    total_attr = sum(r["n"] for r in rows)  # 归属次数(一股多板块重复计)
    top5_share = (
        round(sum(r["n"] for r in rows[:5]) / total_attr, 3) if total_attr else None
    )
    hhi = (
        round(sum((r["n"] / total_attr) ** 2 for r in rows), 4) if total_attr else None
    )

    mainstream = {r["sector"] for r in rows[:top_k]}
    in_main, out_main = _mainstream_split(tagged, mainstream)

    out: dict[str, Any] = {
        "n_trades": len(trades),
        "n_classified": classified,
        "distinct_sectors": len(rows),
        "attr_total": total_attr,
        "top5_share": top5_share,
        "hhi": hhi,
        "top_k": top_k,
        "mainstream_sectors": sorted(mainstream),
        "in_mainstream": _stat(in_main),
        "off_mainstream": _stat(out_main),
        "top_sectors": rows[:top_k],
        "rows": rows,
        "top_by_expectancy": sorted(
            (r for r in rows if r["n"] >= 20),
            key=lambda r: r["expectancy"],
            reverse=True,
        )[:top_k],
    }
    im, om = out["in_mainstream"], out["off_mainstream"]
    lift = (
        (im.get("expectancy", 0) - om.get("expectancy", 0))
        if im.get("n") and om.get("n")
        else None
    )
    out["mainstream_lift"] = round(lift, 4) if lift is not None else None
    out["text"] = _render_text(out, trades, classified, rows, mainstream, lift)
    return out


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description="回测交易的板块族聚合:主流 vs 分散")
    ap.add_argument(
        "--trades", required=True, help="trade-sim --out JSON(含逐笔 trades)"
    )
    ap.add_argument("--sector-members", default=str(MARKET_DIR / "sector_members.json"))
    ap.add_argument("--top-k", type=int, default=10)
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)
    try:
        payload = read_json_strict(Path(args.trades))
        trades = payload.get("trades") or []
        if not trades:
            print(
                "[ERR] JSON 中无逐笔 trades(是否用了 --summary-only?)", file=sys.stderr
            )
            return 1
        code2secs = load_code2secs(args.sector_members)
        res = aggregate(trades, code2secs, top_k=args.top_k)
        # 附上板块中文名便于阅读
        for r in res["top_sectors"] + res["top_by_expectancy"]:
            r["name"] = sector_name(r["sector"])
        res["mainstream_named"] = {s: sector_name(s) for s in res["mainstream_sectors"]}
        print("\n=== 板块族聚合(主流 vs 分散) ===")
        print(res["text"])
        if args.out:
            write_json(Path(args.out), res)
            print(f"[OK] 写出 {args.out}")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"[ERR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())


# v0.227（TODO #76③ ctx 输入域专项）：本模块输入域是**板块成员文件/成员表**
# （非个股判定器），detect(df/ctx) 形态不适用 —— 记录在案，不设裸槽别名；
# 消费面（sector_daily_rank 等）继续走成员表函数直调。
