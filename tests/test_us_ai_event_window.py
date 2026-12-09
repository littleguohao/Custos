"""TODO #139（v0.676）：美股 AI 事件 × A 股异动窗口——合成数据全覆盖（不读真实行情 / 新闻）。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from custos.core.contracts import check
from custos.pipeline.close_review import us_ai_event_window as w

DAYS = [str(d)[:10] for d in pd.bdate_range("2025-01-02", periods=200)]
M = 150  # 消息日下标
D = DAYS[M]


def _flat(v=10.0):
    return np.full(len(DAYS), v, float)


def _stock_600001():
    c, vol = _flat(), np.full(len(DAYS), 1000.0)
    c[M - 40 : M - 20] = np.linspace(10.0, 9.0, 20)
    c[M - 20 : M - 6] = 9.0  # 最低收盘从 M-20 起
    c[M - 6] = 9.9  # 涨停 +10%（放量）⇒ 起点
    vol[M - 6] = 3000.0
    c[M - 5 : M - 3] = 10.0
    c[M - 3 : M] = 10.5  # M-3 突破 60 日新高
    c[M:] = 11.025  # 消息日 +5%、量比 2.5 ⇒ 放量 + 突破
    vol[M] = 2500.0
    return c, vol


def _stock_300001():
    c, vol = _flat(), np.full(len(DAYS), 1000.0)
    c[M + 2 :] = 12.0  # 消息后第 3 根 20cm 涨停
    vol[M + 2] = 3000.0
    return c, vol


def _sector_880001():
    c = _flat(1000.0)
    c[M - 40 : M - 20] = np.linspace(1000.0, 950.0, 20)
    c[M - 20 : M - 3] = 950.0
    c[M - 3 : M] = 1010.0  # 突破 ⇒ 起点 M-3
    c[M:] = 1020.0
    return c


def _news_item(
    pub,
    cat="AI 产业",
    entity="英伟达",
    item_id="e1",
    title="英伟达发布新一代 GPU 并上调指引",
):
    return {
        "published_at": pub,
        "category": cat,
        "entity": entity,
        "kind": "产品",
        "domain": "",
        "item_id": item_id,
        "title": title,
        "source_ids": ["cls_telegraphs"],
    }


NEWS = {
    (D, "0905"): [
        _news_item(f"{DAYS[M - 1]}T21:30:00+08:00"),
        _news_item(
            f"{DAYS[M - 1]}T22:00:00+08:00",
            cat="美联储",
            entity="美联储",
            item_id="fed",
        ),
    ],
    (D, "1700"): [
        _news_item(
            f"{D}T10:00:00+08:00", entity="美光", item_id="e3", title="美光盘前大涨"
        ),
        _news_item(
            f"{D}T16:10:00+08:00",
            cat="AI+",
            entity="礼来",
            item_id="e2",
            title="礼来与英伟达合作 AI 制药",
        ),
    ],
}
RANK = {
    D: [
        {"code": "880001", "name": "半导体", "rank": 1, "pct": 2.0},
        {"code": "880002", "name": "机器人", "rank": 2, "pct": 1.5},
    ],
    DAYS[M + 2]: [{"code": "880003", "name": "算力", "rank": 1, "pct": 3.0}],
}


def _data(overrides=None):
    bars = {
        "600001": _stock_600001(),
        "300001": _stock_300001(),
        "600002": (_flat(), np.full(len(DAYS), 1000.0)),
    }
    bars.update(overrides or {})
    secs = {"880001": _sector_880001()}
    return w.Data(
        days=list(DAYS),
        news=lambda day, session: list(NEWS.get((day, session), [])),
        rank=lambda day: list(RANK.get(day, [])),
        members={"880001": ["600001", "300001", "600002"], "880003": ["300001"]},
        stock_bars=lambda c: (
            {"dates": list(DAYS), "close": bars[c][0], "volume": bars[c][1]}
            if c in bars
            else None
        ),
        sector_closes=lambda c: list(zip(DAYS, secs[c].tolist())) if c in secs else [],
        stock_names={"600001": "甲科技", "300001": "乙光电", "600002": "丙股份"},
    )


def test_message_day_rules():
    assert w.message_day(f"{D}T14:59:00+08:00", DAYS) == D
    assert w.message_day(f"{D}T15:00:00+08:00", DAYS) == DAYS[M + 1]
    assert w.message_day(f"{DAYS[M - 1]}T21:30:00+08:00", DAYS) == D
    sat = "2025-01-04"  # 周六 ⇒ 下一个交易日（周一）
    assert w.message_day(f"{sat}T09:00:00+08:00", DAYS) == "2025-01-06"
    assert (
        w.message_day(f"{DAYS[-1]}T16:00:00+08:00", DAYS) is None
    )  # 下一交易日还没有 K 线
    assert (
        w.message_day("2025-01-02T23:00:00Z", DAYS) == "2025-01-03"
    )  # UTC ⇒ 北京时间 07:00


def test_events_filter_category_and_message_day():
    ev = w.events_for(D, _data())
    assert [e["event_id"] for e in ev] == [
        "e1",
        "e3",
    ]  # 美联储不收；16:10 的归下一交易日
    assert [e["event_id"] for e in w.events_for(DAYS[M + 1], _data())] == ["e2"]


def test_anomaly_kinds():
    c, v = _stock_600001()
    assert w.anomaly_kinds("600001", c, v, M - 6) == ["涨停", "放量"]
    assert w.anomaly_kinds("600001", c, v, M - 3) == ["突破"]
    assert w.anomaly_kinds("600001", c, v, M) == ["放量", "突破"]
    assert w.anomaly_kinds("600001", c, v, M - 10) == []
    c2, v2 = _stock_300001()
    assert "涨停" in w.anomaly_kinds("300001", c2, v2, M + 2)  # 20cm 按代码前缀
    assert w.anomaly_kinds("880001", _sector_880001(), None, M - 3) == [
        "突破"
    ]  # 板块只看突破


def test_pre_movers_market_selected_with_lead():
    mv = w.movers(D, "pre", _data())
    assert mv["as_of"] == D
    secs = {s["code"]: s for s in mv["sectors"]}
    assert set(secs) == {"880001", "880002"}
    assert (
        secs["880001"]["start_date"] == DAYS[M - 3]
        and secs["880001"]["lead_bars"] == -3
    )
    assert (
        secs["880002"]["start_date"] is None and secs["880002"]["ret_window"] is None
    )  # 无指数数据
    assert [x["code"] for x in mv["stocks"]] == [
        "600001"
    ]  # 300001 消息日未异动、600002 无异动
    s = mv["stocks"][0]
    assert (
        s["start_date"] == DAYS[M - 6]
        and s["lead_bars"] == -6
        and s["start_kinds"] == ["涨停", "放量"]
    )
    assert s["reaction_kinds"] == ["放量", "突破"] and s["sectors"] == ["半导体"]
    assert s["ret_window"] == pytest.approx(0.05) and s["ret_pre50"] == pytest.approx(
        0.05
    )


def test_post_movers_union_window_and_late_start():
    mv = w.movers(D, "post", _data())
    assert mv["as_of"] == DAYS[M + 4]
    assert {s["code"] for s in mv["sectors"]} == {"880001", "880002", "880003"}
    st = {x["code"]: x for x in mv["stocks"]}
    assert set(st) == {"600001", "300001"}
    assert st["300001"]["lead_bars"] == 2 and st["300001"][
        "ret_window"
    ] == pytest.approx(0.2)
    assert st["300001"]["sectors"] == ["半导体", "算力"]
    assert w.movers(DAYS[-2], "post", _data()) == {"reason": "window_not_complete"}


def test_no_lookahead_in_pre_stage():
    a = w.movers(D, "pre", _data())
    c, v = _stock_600001()
    c2 = c.copy()
    c2[M + 1 :] *= 3
    b = w.movers(D, "pre", _data({"600001": (c2, v)}))
    assert a == b


def test_run_day_writes_ledger_idempotent_and_post(monkeypatch):
    data = _data()
    r = w.run_day(D, data)
    assert r["status"] == "ok" and r["written"] == 2 + 2 + 1  # 2 事件 + 2 板块 + 1 个股
    assert w.run_day(D, data)["written"] == 0  # 重跑幂等
    r4 = w.run_day(DAYS[M + 4], data)
    assert r4["post_day"] == D and r4["written"] == 3 + 2
    rows = w.ledger_rows()
    assert len(rows) == 10
    for row in rows:
        name = "us_ai_event_row" if row["row_type"] == "event" else "us_ai_mover_row"
        assert check(name, row)["valid"], check(name, row)["errors"]
    assert {r["stage"] for r in rows if r["row_type"] == "mover"} == {"pre", "post"}
    assert (
        w.run_day(DAYS[M + 3], data)["post"] is None
    )  # 4 根前那天没有事件 ⇒ 不写 post


def test_render_section():
    data = _data()
    lines: list[str] = []
    w.render(lines, w.run_day(D, data))
    txt = "\n".join(lines)
    assert "### 美股 AI 事件 × A 股异动" in txt and "今日消息日事件 2 条" in txt
    assert (
        "半导体 +1.0%，起点 " in txt
        and "早 3 天" in txt
        and "甲科技 600001 +5.0% 放量·突破" in txt
        and "早 6 天" in txt
    )
    lines = []
    w.render(lines, w.run_day(DAYS[M + 4], data))
    txt = "\n".join(lines)
    assert (
        "今天没有以今天为消息日" in txt
        and f"回看 {D[5:]} 消息日的 2 条事件" in txt
        and "晚 2 天" in txt
    )


def test_safe_wrapper_isolates_errors_and_env_skip(monkeypatch):
    monkeypatch.delenv(w.ENV_SKIP, raising=False)
    bad = _data()
    bad.rank = lambda day: (_ for _ in ()).throw(OSError("disk"))
    rep = w.run_day_safe(D, bad)
    assert rep["status"] == "error"
    lines: list[str] = []
    w.render_us_ai_event_window(lines, D, report=rep)
    assert any("本节生成失败（OSError）" in x for x in lines)
    monkeypatch.setenv(w.ENV_SKIP, "1")
    lines = []
    w.render_us_ai_event_window(lines, D)
    assert lines == []


def test_snapshot_mode_never_writes(monkeypatch, tmp_path):
    from custos.core import paths

    monkeypatch.setattr(paths, "SNAPSHOT_ROOT", tmp_path)
    assert w.run_day(D, _data())["written"] == 0 and w.ledger_rows() == []
    assert w.main(["--date", D]) == 2


def test_backfill_writes_pre_and_post_in_order():
    res = w.backfill(DAYS[M - 2], DAYS[M + 5], _data())
    assert res["days"] == 8 and res["events"] == 3  # e1 / e3（D）+ e2（D+1）
    rows = w.ledger_rows()
    posts = {r["message_day"] for r in rows if r.get("stage") == "post"}
    assert posts == {D, DAYS[M + 1]}
