# -*- coding: utf-8 -*-
"""港股持仓（v0.635，TODO #138）：识别不只靠 market 标记；1700 复盘港股行市值取投资账本快照、B1 不适用。

背景：补零后的 002158（医渡科技，港股 02158）与深市 002158（汉钟精机）同号。A 股链路若把港股当深市股票，
会静默取到汉钟精机的价格 / K 线。
"""

from __future__ import annotations

import json

import pytest

from custos.core import code_utils as cu
from custos.pipeline.close_review import final_close_review as fcr

DAY = "2026-11-30"


class TestIdentification:
    @pytest.mark.parametrize(
        "row,hk",
        [
            ({"代码": "002158", "名称": "医渡科技"}, True),  # 无标记：登记表代码 + 名称
            ({"代码": "002158"}, True),  # 名称缺失：按登记判港股（保守）
            ({"代码": "02158"}, True),  # 5 位原始码
            ({"代码": "02158.HK", "名称": "随便"}, True),  # .HK 后缀
            ({"代码": "002158", "market": "HK"}, True),  # 显式标记
            ({"code": "00981", "name": "中芯国际"}, True),  # code / name 键
            ({"代码": "002158", "名称": "汉钟精机"}, False),  # 同号 A 股
            (
                {"代码": "002158", "market": "SZ", "名称": "医渡科技"},
                False,
            ),  # 显式标记优先
            ({"代码": "688981", "名称": "中芯国际"}, False),  # 中芯 A 股
            ({"代码": "600000", "名称": "浦发银行"}, False),
            (None, False),
        ],
    )
    def test_is_hk_position(self, row, hk):
        assert cu.is_hk_position(row) is hk
        if isinstance(row, dict):
            assert cu.is_a_share_position(row) is (not hk)

    def test_trade_row_same_rule(self):
        for row in (
            {"代码": "002158", "名称": "医渡科技"},
            {"代码": "002158", "名称": "汉钟精机"},
            {"代码": "2158"},
            {"代码": "600000", "名称": "浦发银行"},
        ):
            assert cu.is_a_share_trade_row(row) is cu.is_a_share_position(row)

    def test_hk_display_code(self):
        assert cu.hk_display_code("002158") == "02158.HK"
        assert cu.hk_display_code("02158") == "02158.HK"
        assert cu.hk_display_code("000981") == "00981.HK"


def _account(hk_mv=8000.0):
    return {
        "date": DAY,
        "total_asset": 100000.0,
        "total_market_value": 10000.0 + (hk_mv or 0.0),
        "holdings": [
            {"code": "600000", "quantity": 1000, "market_value": 10000.0},
            {"code": "02158", "quantity": 2000, "market_value": hk_mv},
        ],
    }


POSITIONS = [
    {"代码": "600000", "名称": "浦发银行", "持有数量": 1000, "单位成本": 9.0},
    {"代码": "002158", "名称": "医渡科技", "持有数量": 2000, "单位成本": 5.0},
]
QUOTES = {"quotes": [{"code": "600000", "close": 10.0, "date": DAY, "available": True}]}


@pytest.fixture
def ledger(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(
        fcr, "append_shadow_safe", lambda stage, day, code, *a, **k: seen.append(code)
    )
    return seen


def _revalue(account, positions=POSITIONS):
    tmap, pmap, qmap = fcr._code_maps([], positions, QUOTES)
    return fcr.revalue_positions(
        DAY, {}, {}, pmap, qmap, "中性", [], tmap, 100000.0, account=account
    )


class TestCloseReview:
    def test_hk_row_valued_from_account_and_b1_not_applicable(self, ledger):
        rev = _revalue(_account())
        hk = next(x for x in rev if x["code"] == "002158")
        assert hk["a_share"] is False and hk["market"] == "HK"
        assert hk["market_value"] == 8000.0 and hk["position_pct"] == pytest.approx(
            0.08
        )
        assert hk["close"] is None and hk["pnl_pct"] is None
        assert hk["b1_holding_state"]["final_action"] == "不适用"
        assert hk["index"].startswith("港股") and hk["display_code"] == "02158.HK"
        assert ledger == ["600000"], "港股不写影子台账"

    def test_position_total_includes_hk(self, ledger):
        rev = _revalue(_account())
        current, pos, text = fcr._position_summary(rev, DAY, account=_account())
        assert current is True and pos == pytest.approx(0.18) and text == "18.0%"

    def test_hk_without_account_snapshot_is_explicit(self, ledger):
        rev = _revalue(None)
        current, pos, text = fcr._position_summary(rev, DAY)
        assert current is False and pos is None
        assert "港股市值缺 16:50 投资账本快照" in text

    def test_a_share_quote_missing_still_reported(self, ledger):
        tmap, pmap, _ = fcr._code_maps([], POSITIONS, {"quotes": []})
        rev = fcr.revalue_positions(
            DAY, {}, {}, pmap, {}, "中性", [], tmap, 100000.0, account=_account()
        )
        assert "A 股持仓行情不完整" in fcr._position_summary(rev, DAY)[2]

    def test_unregistered_hk_detected_from_account_code(self, ledger, capsys):
        """未登记的新港股：投资账本快照里是 5 位码 ⇒ 1700 按港股处理并 WARN 提示补登记。"""
        positions = [
            {"代码": "009999", "名称": "某港股", "持有数量": 100, "单位成本": 1.0}
        ]
        account = {
            "total_asset": 1000.0,
            "total_market_value": 300.0,
            "holdings": [{"code": "09999", "quantity": 100, "market_value": 300.0}],
        }
        rev = _revalue(account, positions)
        assert rev[0]["a_share"] is False and rev[0]["market_value"] == 300.0
        assert "HK_LEDGER_CODES" in capsys.readouterr().err

    def test_render_hk_row(self, ledger):
        rev = _revalue(_account())
        lines = []
        fcr.render_holdings(lines, {}, rev, DAY, position_text="18.0%")
        text = "\n".join(lines)
        assert "| 02158.HK | 医渡科技 | 港股（市值 8,000.00） |" in text
        assert "港股持仓：A 股行情源与 B1 规则不覆盖" in text
        assert "医渡科技：无计划" not in text, "港股不出影子对比行"
        assert "深证成指" not in text

    def test_habit_check_skips_hk(self, ledger):
        rev = _revalue(_account())
        # v0.701：出场 / 止盈按 live 信号判；港股持仓不进任何名单（前一交易日同样有港股行也跳过）
        prev = (
            {"revalued_positions": rev, "execution_review": {"rows": []}},
            "2026-12-17",
        )
        out = fcr._habit_hits(
            rev, {"rows": []}, set(), "中性", {}, prev=prev, prev2=prev
        )
        listed = [x[0] for k in out for x in out[k]]
        assert "002158" not in listed and "02158" not in listed

    def test_account_reconcile_aligns_5_digit_hk_code(self, tmp_path, monkeypatch):
        """投资账本港股 02158 与本地 002158 必须对得上（此前两边代码口径不同 ⇒ 对账失败）。"""
        snap_dir = tmp_path / "account_snapshots"
        snap_dir.mkdir()
        snap = {
            "schema": "account_equity_snapshot/v1",
            "source": "tzzb_mcp",
            "captured_at": f"{DAY}T16:50:00+08:00",
            "last_sync": f"{DAY}T15:30:00+08:00",
            "output": str(snap_dir / f"{DAY}.json"),
            **_account(),
        }
        (snap_dir / f"{DAY}.json").write_text(json.dumps(snap), encoding="utf-8")
        monkeypatch.setattr(fcr, "TRADES_DIR", tmp_path)
        total, account, _path, err = fcr._account_equity(DAY, POSITIONS)
        assert err is None and total == 100000.0 and account is not None


def test_enrich_holding_codes_exclude_hk(monkeypatch):
    from custos.pipeline.screening import enrich_candidates as ec

    monkeypatch.setattr(ec, "_load_json", lambda *_a, **_k: POSITIONS)
    assert ec.load_holding_codes() == {"600000"}, (
        "港股 002158 不得把同号 A 股候选标成已持仓"
    )


def test_rss_entities_use_hk_code(monkeypatch):
    from custos.datasource.news import rss_filter as rf

    monkeypatch.setattr(
        rf.positions_history, "load_snapshot", lambda _d: (POSITIONS, DAY)
    )
    names, codes, _src = rf.entities(DAY)
    assert codes == {"600000", "02158.HK"} and "医渡科技" in names


def test_wind_query_uses_hk_code(tmp_path, monkeypatch):
    from custos.datasource.news import wind_announcement_collector as wac

    pos = tmp_path / "pos.json"
    pos.write_text(json.dumps(POSITIONS, ensure_ascii=False), encoding="utf-8")
    queries = []

    def fake_call(_src, _api, params, **_k):
        queries.append(params["query"])
        raise wac.KimiWorkDataError("stop")

    monkeypatch.setattr(wac, "call_api", fake_call)
    monkeypatch.setattr(wac, "KIMI_WORK_CACHE", tmp_path)
    try:
        wac.collect("2026-12-01", positions_path=pos, output_path=tmp_path / "o.json")
    except Exception:  # noqa: BLE001 — 只看发出的查询
        pass
    assert queries and "（600000）" in queries[0]
    doc = json.loads((tmp_path / "o.json").read_text(encoding="utf-8"))
    assert {h["code"] for h in doc["holdings"]} == {"600000", "02158.HK"}
