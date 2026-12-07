# -*- coding: utf-8 -*-
"""盘后成交对账：盘前动作 × 实际成交（v0.633 起不读 14:45 产物）。"""

from __future__ import annotations

import json

from custos.pipeline.close_review import execution_review as er


def test_sources_are_premarket_and_trades_only(tmp_path, monkeypatch):
    data = tmp_path / "data"
    decisions = data / "decisions"
    trades_dir = data / "trades"
    decisions.mkdir(parents=True)
    trades_dir.mkdir(parents=True)
    (decisions / "2026-11-30_chief_decision.json").write_text(
        json.dumps(
            {
                "holding_actions": [],
                "position_freshness": {"confirmation": {"no_trades": True}},
            }
        ),
        encoding="utf-8",
    )
    (trades_dir / "trades_stock.json").write_text("[]", encoding="utf-8")
    (trades_dir / "position_confirmations.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(er, "DATA", data)

    result = er.build_review("2026-11-30")

    assert result["status"] == "complete"
    assert result["recorded_trade_count"] == 0
    assert len(result["sources"]) == 2
    assert all("1445" not in source for source in result["sources"])
    assert all("tail_action" not in row for row in result["rows"])


def test_inherited_no_trades_confirmation_does_not_confirm_current_day(
    tmp_path, monkeypatch
):
    """2026-12-07 教训：11-30 的继承确认不得把 12-07 空台账标成已确认无交易。"""
    data = tmp_path / "data"
    decisions = data / "decisions"
    trades_dir = data / "trades"
    decisions.mkdir(parents=True)
    trades_dir.mkdir(parents=True)
    day = "2026-12-07"
    (decisions / f"{day}_chief_decision.json").write_text(
        json.dumps(
            {
                "holding_actions": [{"code": "600000", "name": "浦发银行"}],
                "position_freshness": {
                    "inherited": True,
                    "confirmation": {
                        "confirmed_at": "2026-11-30T15:15:04+08:00",
                        "no_trades": True,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    (trades_dir / "trades_stock.json").write_text("[]", encoding="utf-8")
    (trades_dir / "position_confirmations.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(er, "DATA", data)

    result = er.build_review(day)

    assert result["status"] == "degraded"
    assert result["no_trades_confirmed"] is False
    assert "trade_confirmation" in result["missing"]
    assert result["rows"][0]["execution_status"] == "unknown"
    assert result["rows"][0]["discipline_status"] == "unavailable"
    assert all(
        value == "unavailable"
        for key, value in result["behavior_checks"].items()
        if key != "user_execution_reason"
    )
