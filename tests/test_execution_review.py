# -*- coding: utf-8 -*-
"""14:45 停用后的盘后成交对账兼容性。"""

from __future__ import annotations

import json

from custos.pipeline.close_review import execution_review as er


def test_missing_1445_is_not_required_or_listed_as_source(tmp_path, monkeypatch):
    data = tmp_path / "data"
    logs = tmp_path / "logs"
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
    monkeypatch.setattr(er, "LOG", logs)

    result = er.build_review("2026-11-30")

    assert result["status"] == "complete"
    assert result["recorded_trade_count"] == 0
    assert not any(source.endswith("_1445_review.json") for source in result["sources"])
    assert not (logs / "2026-11-30_1445_review.json").exists()
