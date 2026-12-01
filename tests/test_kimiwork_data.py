"""Kimi Work 内置数据源适配与生产链接入回归测试。"""

from __future__ import annotations

import json
import sys

import pytest

from custos.datasource import kimiwork_data as kd
from custos.datasource import overseas_market_collector as omc
from custos.datasource.collect import collect_incremental_market as cim
from custos.datasource.news import rss_collector as rc


def _csv_raw(content: str) -> dict:
    return {"is_success": True, "files": [{"name": "x.csv", "content": content}]}


def test_csv_adapters_parse_builtin_payloads(monkeypatch):
    monkeypatch.setattr(
        kd,
        "call_api",
        lambda *args, **kwargs: _csv_raw(
            "Date,Close,currency\n2026-10-28T04:00:00Z,100,USD\n"
            "2026-10-29T04:00:00Z,101,USD\n"
        ),
    )
    rows = kd.yahoo_daily("^GSPC")
    assert rows[-1]["Close"] == "101"

    seen = {}

    def wind(data_source, api_name, params, **kwargs):
        seen["params"] = params
        return _csv_raw("code,date,value\nM0290205,20261029,6.65699\n")

    monkeypatch.setattr(kd, "call_api", wind)
    assert kd.wind_cnh_daily()[0]["value"] == "6.65699"
    assert seen["params"]["file_path"].endswith("usdcnh.csv")


def test_cls_adapter_filters_hidden_and_deleted(monkeypatch):
    payload = {
        "code": 0,
        "result": [
            {"id": 1, "status": 1, "content": "正常"},
            {"id": 2, "status": 2, "content": "隐藏"},
            {"id": 3, "status": 3, "content": "删除"},
        ],
    }
    raw = {
        "is_success": True,
        "result": {"user": [{"type": "text", "text": json.dumps(payload)}]},
    }
    monkeypatch.setattr(kd, "call_api", lambda *args, **kwargs: raw)
    assert [x["id"] for x in kd.cls_telegraphs(limit=3)] == [1]


def test_cls_adapter_paginates_window_and_rejects_truncation(monkeypatch):
    calls = []

    def fake_call(data_source, api_name, params, **kwargs):
        calls.append(params)
        page = params["pageIndex"]
        payload = {
            "code": 0,
            "result": [{"id": page, "status": 1, "content": "正常"}],
            "splitInfo": {"totalPage": 2},
        }
        return {
            "is_success": True,
            "result": {"user": [{"type": "text", "text": json.dumps(payload)}]},
        }

    monkeypatch.setattr(kd, "call_api", fake_call)
    rows = kd.cls_telegraphs(limit=1, start=100, end=200, max_pages=2)
    assert [x["id"] for x in rows] == [1, 2]
    assert [(x["pageIndex"], x["start"], x["end"]) for x in calls] == [
        (1, 100, 200),
        (2, 100, 200),
    ]

    calls.clear()
    with pytest.raises(kd.KimiWorkDataError, match="拒绝静默截断"):
        kd.cls_telegraphs(limit=1, start=100, end=200, max_pages=1)


def test_cls_adapter_retries_rate_limit_with_bounded_backoff(monkeypatch):
    calls = []
    sleeps = []

    def fake_call(data_source, api_name, params, **kwargs):
        calls.append(params["pageIndex"])
        if len(calls) == 1:
            raise kd.KimiWorkDataError("cls.cls_telegraphs: code=26, 访问频率限制")
        payload = {
            "code": 0,
            "result": [{"id": 1, "status": 1, "content": "正常"}],
            "splitInfo": {"totalPage": 1},
        }
        return {
            "is_success": True,
            "result": {"user": [{"type": "text", "text": json.dumps(payload)}]},
        }

    monkeypatch.setattr(kd, "call_api", fake_call)
    monkeypatch.setattr(kd.time, "sleep", sleeps.append)
    assert [x["id"] for x in kd.cls_telegraphs(limit=1)] == [1]
    assert calls == [1, 1]
    assert sleeps == [20.0]


def test_cls_adapter_rate_limit_has_two_retry_budget(monkeypatch):
    calls = []
    sleeps = []

    def always_limited(*args, **kwargs):
        calls.append(1)
        raise kd.KimiWorkDataError("cls.cls_telegraphs: code=26, 访问频率限制")

    monkeypatch.setattr(kd, "call_api", always_limited)
    monkeypatch.setattr(kd.time, "sleep", sleeps.append)
    with pytest.raises(kd.KimiWorkDataError, match="code=26"):
        kd.cls_telegraphs(limit=1)
    assert len(calls) == 3
    assert sleeps == [20.0, 40.0]


def test_cls_collection_issue_reads_failed_source_log(tmp_path):
    from custos.datasource.news import cls_priority as cp

    rss = tmp_path / "rss"
    rss.mkdir()
    path = rss / "2026-12-01_collection_log.json"
    path.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "source_id": "cls_telegraphs",
                        "status": "failed",
                        "error": "code=26, 访问频率限制",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    assert cp.cls_collection_issue("2026-12-01", tmp_path) == (
        "财联社访问频率限制，当前窗口栏目不完整"
    )
    path.write_text(
        json.dumps({"sources": [{"source_id": "cls_telegraphs", "status": "ok"}]}),
        encoding="utf-8",
    )
    assert cp.cls_collection_issue("2026-12-01", tmp_path) == ""


def test_yahoo_quote_adapter_reads_structured_row(monkeypatch):
    monkeypatch.setattr(
        kd,
        "call_api",
        lambda *args, **kwargs: _csv_raw(
            "regularMarketPrice,regularMarketPreviousClose,regularMarketTime\n"
            "101.5,100,1793667340\n"
        ),
    )
    row = kd.yahoo_quote("^KS11")
    assert row["regularMarketPrice"] == "101.5"
    assert row["regularMarketTime"] == "1793667340"


def test_overseas_chart_falls_back_to_daily_when_quote_fails(monkeypatch):
    monkeypatch.setattr(
        kd,
        "yahoo_quote",
        lambda symbol: (_ for _ in ()).throw(kd.KimiWorkDataError("quote down")),
    )
    monkeypatch.setattr(
        kd,
        "yahoo_daily",
        lambda symbol: [
            {"Date": "2026-10-28T04:00:00Z", "Close": "100", "currency": "USD"},
            {"Date": "2026-10-29T04:00:00Z", "Close": "101.5", "currency": "USD"},
        ],
    )
    out = omc._fetch_kimiwork_chart("NVDA")
    assert out["price"] == 101.5
    assert out["previous_close"] == 100
    assert out["change_pct"] == 1.5
    assert out["source"] == "Kimi Work / Yahoo Finance"
    assert out["source_api"] == "get_historical_stock_prices"
    assert out["data_kind"] == "收盘"
    assert out["last_time_local_hint"] == "2026-10-29"


def test_overseas_chart_prefers_fresh_structured_quote(monkeypatch):
    monkeypatch.setattr(
        kd,
        "yahoo_daily",
        lambda symbol: [
            {"Date": "2026-10-28T04:00:00Z", "Close": "100", "currency": "USD"},
            {"Date": "2026-10-29T04:00:00Z", "Close": "101.5", "currency": "USD"},
        ],
    )
    monkeypatch.setattr(
        kd,
        "yahoo_quote",
        lambda symbol: {
            "regularMarketPrice": "5653.79",
            "regularMarketPreviousClose": "5859.08",
            "regularMarketChangePercent": "-3.503793",
            "regularMarketTime": "1793667340",
            "marketState": "REGULAR",
            "currency": "KRW",
            "fullExchangeName": "KSE",
        },
    )
    out = omc._fetch_kimiwork_chart("^KS11", "kr")
    assert out["price"] == 5653.79
    assert out["previous_close"] == 5859.08
    assert out["source_api"] == "get_stock_info"
    assert out["data_kind"] == "最新"
    assert out["recent_closes"] == [100, 101.5]


def test_overseas_chart_does_not_replace_newer_daily_with_older_quote(monkeypatch):
    monkeypatch.setattr(
        kd,
        "yahoo_daily",
        lambda symbol: [
            {"Date": "2026-11-02T04:00:00Z", "Close": "100", "currency": "USD"},
            {"Date": "2026-11-03T04:00:00Z", "Close": "101.5", "currency": "USD"},
        ],
    )
    monkeypatch.setattr(
        kd,
        "yahoo_quote",
        lambda symbol: {
            "regularMarketPrice": "99",
            "regularMarketPreviousClose": "100",
            "regularMarketTime": "1000",
            "marketState": "CLOSED",
        },
    )
    out = omc._fetch_kimiwork_chart("^GSPC")
    assert out["price"] == 101.5
    assert out["source_api"] == "get_historical_stock_prices"
    assert out["last_time_local_hint"] == "2026-11-03"


def test_overseas_marks_stale_symbols_and_gate_and_report_expose_them():
    now = omc.datetime(2026, 11, 3, 9, 0, tzinfo=omc.CN_TZ)
    details = {
        "nikkei": {
            "name": "日经225",
            "change_pct": -2.12,
            "last_timestamp": 1793286000.0,
            "data_kind": "最新",
        },
        "kospi": {
            "name": "韩国KOSPI",
            "change_pct": -3.5,
            "last_timestamp": 1793667340.0,
            "data_kind": "最新",
        },
    }
    assert omc._mark_stale_details(details, now=now) == ["nikkei"]
    assert details["nikkei"]["stale"] is True
    assert "stale" not in details["kospi"]

    from custos.core import runtime_guards as rg
    from custos.pipeline import daily_report

    market = {
        "overseas_market": {
            "nikkei_change_pct": -2.12,
            "as_of": "2026-11-03T08:58:30+08:00",
            "stale_symbols": ["nikkei"],
            "details": details,
        }
    }
    check = rg._overseas_check(market)
    assert check["quality"] == "stale"
    assert check["stale_symbols"] == ["nikkei"]
    report = "\n".join(daily_report._section_overseas(market["overseas_market"]))
    assert "最新（陈旧）" in report
    assert "单项数据陈旧或时间异常：日经225" in report


def test_incremental_a50_and_cnh_from_builtin(monkeypatch):
    monkeypatch.setattr(
        kd,
        "wind_a50_daily",
        lambda: [
            {"date": "20261028", "value": "13000"},
            {"date": "20261029", "value": "13032.68"},
        ],
    )
    a50 = cim.fetch_a50_kimiwork("2026-10-29")
    assert a50["change_pct"] == pytest.approx(0.25)
    assert a50["as_of"] == "2026-10-29"
    assert a50["proxy"] is True
    assert "非A50期货" in a50["proxy_note"]
    assert a50["source"] == "Kimi Work / Wind EDB L5471360"

    monkeypatch.setattr(
        kd,
        "wind_cnh_daily",
        lambda: [
            {"date": "20261028", "value": "6.66158"},
            {"date": "20261029", "value": "6.65699"},
        ],
    )
    cnh = cim.fetch_cnh_kimiwork("2026-10-29")
    assert cnh["change_pct"] == pytest.approx(-0.07)
    assert cnh["source"] == "Kimi Work / Wind EDB M0290205"


def test_incremental_rejects_stale_date(monkeypatch):
    monkeypatch.setattr(
        kd,
        "wind_cnh_daily",
        lambda: [
            {"date": "20261028", "value": "6.66158"},
            {"date": "20261029", "value": "6.65699"},
        ],
    )
    with pytest.raises(Exception, match="陈旧|不匹配"):
        cim.fetch_cnh_kimiwork("2026-10-30")


def test_incremental_rejects_price_outlier(monkeypatch):
    monkeypatch.setattr(
        kd,
        "wind_a50_daily",
        lambda: [
            {"date": "20261028", "value": "13000"},
            {"date": "20261029", "value": "999999999"},
        ],
    )
    with pytest.raises(ValueError, match="合理区间"):
        cim.fetch_a50_kimiwork("2026-10-29")


def test_legacy_ext_is_not_called_by_default(monkeypatch, tmp_path):
    monkeypatch.delenv("CUSTOS_LEGACY_OVERSEAS", raising=False)
    monkeypatch.setattr(
        omc,
        "SYMBOLS",
        {"nvda": {"symbol": "NVDA", "name": "英伟达", "group": "ai_leader"}},
    )
    monkeypatch.setattr(omc, "FIELD_MAP", {"nvda": "nvda_change_pct"})
    monkeypatch.setattr(omc, "MARKET_DIR", tmp_path)
    monkeypatch.setattr(
        omc, "fetch_chart", lambda *args: (_ for _ in ()).throw(OSError("down"))
    )
    from custos.datasource import tdx_ext_quotes as ext

    called = []
    monkeypatch.setattr(
        ext, "fetch_ext_change", lambda *args, **kwargs: called.append(args)
    )
    out = tmp_path / "out.json"
    monkeypatch.setattr(sys, "argv", ["x", "--date", "2026-10-30", "--input", str(out)])
    omc.main()
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["overseas_market"]["nvda_change_pct"] is None
    assert called == []


def test_cls_normalization_keeps_evidence_contract():
    src = {
        "id": "cls_telegraphs",
        "name": "财联社-电报快讯",
        "tier": "B",
        "category": "cn_financial_media",
        "url": "https://www.cls.cn/telegraph",
    }
    entries = [
        {"id": 1, "status": 1, "ctime": 1793342565, "title": "正常", "content": "正文"},
        {"id": 2, "status": 3, "ctime": 1793342565, "content": "已删除"},
    ]
    items = rc.parse_cls_telegraphs(entries, src, "2026-10-30T14:30:00+08:00")
    assert len(items) == 1
    item = items[0]
    assert item["quality"] == "candidate" and item["confirmed"] is False
    assert item["title"] == "正常" and item["summary"] == "正文"
    assert item["published_at"].startswith("2026-10-30T")


def test_cls_priority_columns_and_metadata():
    src = {
        "id": "cls_telegraphs",
        "name": "财联社-电报快讯",
        "tier": "B",
        "category": "cn_financial_media",
        "url": "https://www.cls.cn/telegraph",
    }
    entries = [
        {"id": 1, "status": 1, "ctime": 1793342565, "title": "11月25日股市避雷针"},
        {"id": 2, "status": 1, "ctime": 1793342565, "title": "11月24日连板股分析"},
        {"id": 3, "status": 1, "ctime": 1793342565, "title": "11月24日涨停分析"},
        {"id": 4, "status": 1, "ctime": 1793342565, "title": "今日投资舆情热点"},
        {"id": 5, "status": 1, "ctime": 1793342565, "title": "市场主线分析"},
        {"id": 6, "status": 1, "ctime": 1793342565, "title": "收评：热门板块复盘"},
        {"id": 7, "status": 1, "ctime": 1793342565, "title": "普通快讯"},
    ]
    items = rc.parse_cls_telegraphs(entries, src, "2026-11-25T08:50:00+08:00")
    assert [x["cls_priority"] for x in items[:-1]] == [
        "盘前避雷针",
        "连板股分析",
        "涨停与舆情分析",
        "涨停与舆情分析",
        "盘中主线板块分析",
        "盘后热门板块与逻辑",
    ]
    assert "cls_priority" not in items[-1]
    assert items[0]["source_url"] == "https://www.cls.cn/detail/1"
    assert items[0]["analysis_focus"]
    assert "recommend" in items[0] and "stocks" in items[0]


def test_cls_rate_limited_single_source_v0634():
    """限流识别只有一份：采集端（异常）与报告端（日志里的错误文本）同一函数、同一结论。"""
    from custos.datasource.news import cls_priority as cp

    assert cp.cls_rate_limited is kd.cls_rate_limited
    for text, want in (
        ('KimiWorkDataError: {"code": 26, "msg": "x"}', True),
        ("code=26 访问过快", True),
        ("访问频率限制", True),
        ("code=260", False),
        ("timeout", False),
        (None, False),
    ):
        assert kd.cls_rate_limited(text) is want, text
