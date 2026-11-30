# -*- coding: utf-8 -*-
"""Validate final review artifacts before delivery."""

from __future__ import annotations

import argparse
import json


from custos.core.paths import REVIEW_DIR, REVIEWS, daily_report_dir  # noqa: E402
from custos.core.paths import read_json_strict  # noqa: E402  v0.625 读 JSON 唯一写法

REV = REVIEWS / "daily"
# .json 自 v0.179 落 data/review/（.md 人读报告仍留 REV 下）——模块常量供测试
# monkeypatch 改道 tmp，理由同 final_close_review.REVIEW_JSON_DIR。
REVIEW_JSON_DIR = REVIEW_DIR
REQUIRED_SECTIONS = [
    # v0.613 现行正文：交易复核 + 新闻 + 大盘 + 板块榜 + 持仓诊断。
    # 计划/执行对账表与次日预案正文已删除；next_day_plan 仍由下方 JSON 键硬校验。
    "当日交易记录 review",
    "新闻热度与行业影响",
    "大盘、资金与市场许可",
    "板块题材涨跌幅榜",
    "持仓逐只诊断与仓位审计",
]
REQUIRED_JSON_KEYS = [
    "date",
    "report_quality",
    "news_digest",
    "execution_review",
    "theme_lifecycles",
    "market_quality_checks",
    "revalued_positions",
    "next_day_plan",
    "rule_review",
    "unavailable",
]


def validate(day: str, markdown: str, payload: dict) -> list[str]:
    errors = []
    for section in REQUIRED_SECTIONS:
        if section not in markdown:
            errors.append(f"markdown section missing: {section}")
    for key in REQUIRED_JSON_KEYS:
        if key not in payload:
            errors.append(f"json key missing: {key}")
    if payload.get("date") != day:
        errors.append("json date mismatch")
    if payload.get("report_quality") not in {"complete", "degraded"}:
        errors.append("invalid report_quality")
    news = payload.get("news_digest") or {}
    if "cannot directly increase trading permissions" not in str(
        news.get("permission_rule")
    ):
        errors.append("news permission rule missing")
    execution = payload.get("execution_review") or {}
    if not isinstance(execution.get("rows"), list):
        errors.append("execution rows missing")
    plan = payload.get("next_day_plan") or {}
    if not isinstance(plan.get("holding_plans"), list):
        errors.append("next-day holding plans missing")
    if not isinstance(payload.get("unavailable"), list):
        errors.append("unavailable must be a list")
    if payload.get("report_quality") == "complete" and payload.get("unavailable"):
        errors.append("complete report cannot contain unavailable inputs")
    return errors


def _resolve_artifact(day: str, suffix: str):
    """定位某日 final_review 产物：.json 自 v0.179 改道 data/review/（机器接口
    与报告分层，名不带时点标记）为第一候选；reports/daily/ 下新名（v0.141 起
    带 1700 时点标记）、旧名（同日目录无标记）与旧平铺布局（2026-08-12 目录
    重构前）依次回退 —— 与 weekly_review._load_daily_review_json 同口径：
    历史产物不搬，校验历史日期不该直接报缺。.md 不落 data/review/，
    候选保持 reports/ 三路径。"""
    daily = daily_report_dir(day, REV)
    candidates = []
    if suffix == "json":
        candidates.append(REVIEW_JSON_DIR / f"{day}_final_review.json")
    candidates += [
        daily / f"{day}_1700_final_review.{suffix}",
        daily / f"{day}_final_review.{suffix}",
        REV / f"{day}_final_review.{suffix}",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    args = ap.parse_args()
    md_path = _resolve_artifact(args.date, "md")
    json_path = _resolve_artifact(args.date, "json")
    if md_path is None or json_path is None:
        raise SystemExit("final review artifact missing")
    markdown = md_path.read_text(encoding="utf-8")
    payload = read_json_strict(json_path)
    errors = validate(args.date, markdown, payload)
    result = {
        "date": args.date,
        "status": "ok" if not errors else "failed",
        "errors": errors,
        "markdown": str(md_path),
        "json": str(json_path),
    }
    print(json.dumps(result, ensure_ascii=True))
    if errors:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
