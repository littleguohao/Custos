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
