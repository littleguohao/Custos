"""0905 / 1700 美股重要动态：时间窗、重要性、去重与渲染（v0.640）。"""

from __future__ import annotations

from custos.datasource.news import us_market_news as umn

DAY = "2026-12-01"


def _row(title: str, published: str, source: str = "cls_telegraphs") -> dict:
    return {
        "title": title,
        "summary": "",
        "published_at": published,
        "source_id": source,
        "source_name": "财联社" if source == "cls_telegraphs" else "金十",
        "source_url": "https://www.cls.cn/detail/1",
        "category": "cn_financial_media",
    }


def test_0905_converts_utc_and_filters_noise():
    rows = [
        _row("美股收盘：三大指数集体收涨，存储股大涨", "2026-11-30T21:00:35+00:00"),
        _row("费城半导体指数涨超4%", "2026-11-30T18:03:18+00:00"),
        _row("标普中国A股大盘红利低波50指数昨日收跌0.73%", "2026-11-30T19:00:00+00:00"),
        _row("阿克曼：看好美股年底迎来一轮上涨行情", "2026-11-30T20:00:00+00:00"),
        _row("纳指期货涨0.5%", "2026-12-01T08:51:00+08:00"),
        _row("纳指期货涨0.5%", "2026-11-30T16:59:00+08:00"),
    ]
    report = umn.build_us_market_report(DAY, "0905", rows=rows)
    titles = [x["title"] for x in report["items"]]
    assert titles == [
        "美股收盘：三大指数集体收涨，存储股大涨",
        "费城半导体指数涨超4%",
    ]
    assert report["items"][0]["published_at"].startswith("2026-12-01T05:00:35")
    assert report["window_start"] == "2026-11-30T17:00:00+08:00"
    assert report["window_end"] == "2026-12-01T08:50:00+08:00"


def test_company_move_requires_same_clause():
    rows = [
        _row("台积电美股盘前涨近4%", "2026-12-01T08:00:00+00:00"),
        _row(
            "特斯拉计划现场演示第三代Optimus，南方基金旗下机器人ETF南方跟踪指数涨超3%",
            "2026-12-01T07:00:00+00:00",
        ),
    ]
    report = umn.build_us_market_report(DAY, "1700", rows=rows)
    assert [x["title"] for x in report["items"]] == ["台积电美股盘前涨近4%"]
    assert report["items"][0]["category"] == "科技巨头"


def test_1700_does_not_repeat_0905_and_dedupes_fed_event():
    rows = [
        _row("美股收盘：三大指数集体收涨", "2026-11-30T21:00:35+00:00"),
        _row("美联储12月加息25个基点的概率为94.1%", "2026-12-01T07:00:00+00:00"),
        _row(
            "【美联储12月加息25个基点的概率为94.1%】金十数据12月1日讯",
            "2026-12-01T07:01:00+00:00",
            "jin10_flash",
        ),
        _row("标普500指数预计明年上涨", "2026-12-01T08:00:00+00:00"),
        _row("澳洲联储主席布洛克：通胀率已有五六年过高", "2026-12-01T08:50:00+00:00"),
        _row("澳元兑美元AUD/USD一度上涨0.6%", "2026-12-01T08:39:00+00:00"),
    ]
    report = umn.build_us_market_report(DAY, "1700", rows=rows)
    assert report["candidate_count"] == 1
    assert len(report["items"]) == 1
    item = report["items"][0]
    assert item["category"] == "美联储与宏观"
    assert item["source_count"] == 2
    assert item["source_ids"] == ["cls_telegraphs", "jin10_flash"]
    assert "全球风险偏好" in item["impact"]


def test_empty_and_unavailable_are_different(tmp_path):
    empty = umn.build_us_market_report(DAY, "1700", rows=[])
    lines = []
    umn.render_us_market_news(lines, DAY, session="1700", report=empty)
    assert any("无符合重要性门槛" in line for line in lines)

    missing = umn.build_us_market_report(
        DAY, "1700", news_path=tmp_path / "missing.json"
    )
    assert missing["status"] == "unavailable"
    lines = []
    umn.render_us_market_news(lines, DAY, session="1700", report=missing)
    assert any("消息源不可用" in line for line in lines)


def test_renderer_caps_at_five_and_keeps_links():
    rows = [
        _row(f"纳斯达克100指数涨幅扩大至{i + 1}%", f"2026-12-01T0{i}:00:00+00:00")
        for i in range(1, 7)
    ]
    report = umn.build_us_market_report(DAY, "1700", rows=rows)
    assert len(report["items"]) == 5
    lines = []
    umn.render_us_market_news(lines, DAY, session="1700", report=report)
    text = "\n".join(lines)
    assert text.count("https://www.cls.cn/detail/1") == 5
    assert "财联社" in text
