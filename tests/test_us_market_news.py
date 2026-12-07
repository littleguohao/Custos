"""0905 / 1700 美股重要动态（v0.640；v0.641 聚焦 AI 产业与 AI+，owner 2026-12-02）。"""

from __future__ import annotations

import inspect

import pytest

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


@pytest.mark.parametrize(
    "title",
    [
        "苹果期货主力合约涨超3%",  # 郑商所苹果
        "苹果概念股走强，立讯精密涨停",
        "英伟达概念股午后拉升",
        "特斯拉概念股集体走弱",
        "台积电股价涨2%，台股加权指数收涨",  # 台股
        "阿斯麦股价跌3%",  # 两地上市且无美股语境
        "苹果宣布iPhone涨价",  # 产品涨价、非 AI
        "苹果股价大涨5%",  # 苹果只认 AI 词
        "Meta被欧盟罚款8亿欧元",  # 平台巨头的非 AI 消息
        "特斯拉中国11月销量下跌12%",  # 销量涨跌不是股价
        "国产大模型发布新版本",  # 无美国语境
        "纳斯达克100指数涨幅扩大至2%",  # 纯指数涨跌不单列
        "美股收盘：三大股指涨跌不一",  # 收盘综述无 AI 信息
        "大摩上调英伟达目标价至250美元",  # 券商目标价
        "澳洲联储主席布洛克：通胀率已有五六年过高",  # 他国央行
        "美元兑日元跌破150",
    ],
)
def test_excluded(title):
    assert umn.classify(title) is None, title


@pytest.mark.parametrize(
    "title,category",
    [
        ("台积电美股盘前涨近4%", "AI 产业"),
        ("台积电11月营收同比增长30%", "AI 产业"),
        ("英伟达涨超3%", "AI 产业"),
        ("黄仁勋：Blackwell需求极其强劲", "AI 产业"),  # CEO 别名
        ("微软与OpenAI签署新协议", "AI 产业"),  # 标题含产业链公司即算
        ("Meta上调资本开支指引至700亿美元", "AI 产业"),
        ("谷歌发布Gemini 3大模型", "AI 产业"),
        ("美国商务部拟收紧对华AI芯片出口管制", "AI 产业"),  # 无公司名、有美国语境
        ("费城半导体指数涨超4%", "AI 产业"),
        ("特斯拉Robotaxi在奥斯汀扩大运营", "AI+"),
        ("特斯拉股价盘后大涨6%", "AI+"),
        ("Salesforce财报超预期", "AI+"),
        ("Palantir盘后大跌8%", "AI+"),
        ("美股收盘：三大指数集体收涨，存储股大涨，热门中概股普跌", "美股收盘"),
        ("美联储12月加息25个基点的概率为94.1%", "美联储"),
    ],
)
def test_included(title, category):
    hit = umn.classify(title)
    assert hit is not None and hit["category"] == category, (title, hit)


def test_openai_earnings_miss_from_summary_binds_openai_not_chip_stock():
    """owner 2026-12-06：标题只写半导体重挫时，也从摘要提取 OpenAI 业绩风险。"""
    title = "美股半导体板块集体重挫 SOX指数跌7% 英伟达、AMD、博通、英特尔跌幅均超过8%"
    summary = "财联社12月4日电，OpenAI的营收未达第四财季所设目标，全球AI股票应声下跌。"
    hit = umn.classify(title, summary)
    assert hit is not None
    assert hit["entity"] == "OpenAI" and hit["kind"] == umn.EARNINGS_MISS_KIND
    assert hit["score"] == umn.EARNINGS_MISS_SCORE

    lines: list[str] = []
    row = _row(title, "2026-12-01T10:00:00+08:00")
    row["summary"] = summary
    report = umn.build_us_market_report(DAY, "1700", rows=[row])
    umn.render_us_market_news(lines, DAY, session="1700", report=report)
    assert "OpenAI 营收／利润不达预期｜美股半导体板块集体重挫" in "\n".join(lines)


def test_earnings_miss_title_binds_cause_not_stock_mover():
    """甲骨文因 OpenAI 营收失速下跌：事件主体是 OpenAI，不是先出现的甲骨文。"""
    hit = umn.classify("甲骨文股价跌5.8% 因OpenAI据报未达第四季度内部营收目标")
    assert hit is not None and hit["entity"] == "OpenAI"
    assert hit["kind"] == umn.EARNINGS_MISS_KIND
    assert umn.classify("OpenAI营收超预期")["kind"] != umn.EARNINGS_MISS_KIND
    assert umn.classify("OpenAI概念股走弱", "OpenAI营收未达内部目标") is None


def test_earnings_miss_not_triggered_by_yield_beat_or_relief_v0655():
    """review 2026-12-07：美债收益率、超出预期、「低于预期的担忧缓解」都不是业绩风险；美股收盘综述不读摘要。"""
    risk = umn.EARNINGS_MISS_KIND
    close = umn.classify(
        "美股收盘：三大指数集体收涨，英伟达涨超2%",
        "英伟达涨超2%，10年期美债收益率低于预期回落至4.1%。",
    )
    assert close is not None and close["kind"] == "收盘"
    close2 = umn.classify(
        "美股收盘：纳指涨0.8%，科技股普涨", "OpenAI营收未达内部目标，甲骨文跌5%。"
    )
    assert close2 is not None and close2["kind"] == "收盘"
    for title, summary in (
        ("英伟达盘前涨超3%", "英伟达收入超出预期，此前市场担忧其指引低于华尔街目标。"),
        ("微软盘前涨1%", "微软云业务收入增速低于市场预期的担忧缓解。"),
        ("英伟达盘前涨超3%", "英伟达涨超3%，10年期美债收益率低于预期。"),
    ):
        hit = umn.classify(title, summary)
        assert hit is None or hit["kind"] != risk, (title, summary, hit)
    # 真的不及预期仍要识别：同句、或营收在前一句
    assert (
        umn.classify("微软盘后跌4%", "微软成本高于预期，利润低于预期。")["kind"] == risk
    )
    assert (
        umn.classify(
            "英伟达跌超8%",
            "截至11月底OpenAI年化营收指标为500亿美元，较第四季度内部预期低了近20%。",
        )["entity"]
        == "OpenAI"
    )


def test_earnings_risk_dedupes_across_times_and_survives_ai_plus_floor():
    """同一业绩风险跨时点只留一条；AI+ 保底替换普通条目，不替换业绩风险。"""
    rows = [
        _row("美股收盘：三大指数集体收跌，存储股大跌", "2026-12-01T09:00:00+08:00"),
        _row(
            "甲骨文盘前下跌，此前有报道称OpenAI第四季度营收未达内部目标",
            "2026-12-01T10:00:00+08:00",
        ),
        _row("费城半导体指数跌6.6%", "2026-12-01T10:30:00+08:00"),
        _row("OpenAI要求员工上市前要将营收作为核心目标", "2026-12-01T11:00:00+08:00"),
        _row("英伟达可能推迟提交季度财报", "2026-12-01T11:30:00+08:00"),
        _row("特斯拉Robotaxi在奥斯汀扩大运营", "2026-12-01T12:00:00+08:00"),
    ]
    later = _row(
        "美股半导体板块集体重挫，英伟达跌超8%",
        "2026-12-01T13:00:00+08:00",
        "jin10_flash",
    )
    later["summary"] = (
        "截至11月底OpenAI年化营收指标为500亿美元，较第四季度内部预期低了近20%。"
    )
    rows.append(later)

    report = umn.build_us_market_report(DAY, "1700", rows=rows)
    risks = [x for x in report["items"] if x["kind"] == umn.EARNINGS_MISS_KIND]
    assert len(risks) == 1 and risks[0]["entity"] == "OpenAI"
    assert risks[0]["source_count"] == 2
    assert any(x["category"] == "AI+" for x in report["items"])
    assert len(report["items"]) == 5


def test_bonus_only_counts_price_moves():
    """排序加分只认涨跌幅，不把加息概率之类的百分数当涨跌幅。"""
    assert umn._move_bonus("美联储12月加息25个基点的概率为94.1%") == 0.0
    assert umn._move_bonus("费城半导体指数涨超4%") == 4.0
    assert umn._move_bonus("英伟达涨幅扩大至6.5%") == 6.5


def test_0905_window_utc_and_order():
    rows = [
        _row("美股收盘：三大指数集体收涨，存储股大涨", "2026-11-30T21:00:35+00:00"),
        _row("费城半导体指数涨超4%", "2026-11-30T18:03:18+00:00"),
        _row("美联储12月加息25个基点的概率为94.1%", "2026-11-30T19:00:00+00:00"),
        _row("英伟达盘前涨超3%", "2026-12-01T08:51:00+08:00"),  # 窗口外
        _row("英伟达盘前涨超3%", "2026-11-30T16:59:00+08:00"),  # 窗口外
    ]
    report = umn.build_us_market_report(DAY, "0905", rows=rows)
    assert [x["category"] for x in report["items"]] == ["美股收盘", "AI 产业", "美联储"]
    assert report["items"][0]["published_at"].startswith("2026-12-01T05:00:35")
    assert report["window_start"] == "2026-11-30T17:00:00+08:00"
    assert report["window_end"] == "2026-12-01T08:50:00+08:00"


def test_window_boundaries_are_half_open_and_do_not_overlap(monkeypatch):
    """08:50 只归当日 1700；17:00 只归下一交易日 0905，端点不重复也不遗漏。"""
    monkeypatch.setattr(
        umn,
        "previous_confirmed_trading_day",
        lambda day: {"2026-12-01": "2026-11-30", "2026-12-02": "2026-12-01"}[day],
    )
    at_0850 = [_row("英伟达盘前涨超3%", "2026-12-01T08:50:00+08:00")]
    assert umn.build_us_market_report(DAY, "0905", rows=at_0850)["items"] == []
    assert len(umn.build_us_market_report(DAY, "1700", rows=at_0850)["items"]) == 1

    at_1700 = [_row("英伟达发布新一代GPU", "2026-12-01T17:00:00+08:00")]
    assert umn.build_us_market_report(DAY, "1700", rows=at_1700)["items"] == []
    next_0905 = umn.build_us_market_report("2026-12-02", "0905", rows=at_1700)
    assert len(next_0905["items"]) == 1


def test_fed_yields_to_ai_items_when_full():
    rows = [_row("美联储12月加息25个基点的概率为94.1%", "2026-12-01T01:00:00+00:00")]
    rows += [
        _row(f"{name}盘前涨超{i + 2}%", f"2026-12-01T0{i + 2}:00:00+00:00")
        for i, name in enumerate(["英伟达", "AMD", "博通", "美光", "迈威尔", "高通"])
    ]
    report = umn.build_us_market_report(DAY, "1700", rows=rows)
    cats = [x["category"] for x in report["items"]]
    assert len(cats) == 5 and "美联储" not in cats


def test_cross_source_dedupe_same_event_within_30_min():
    rows = [
        _row("英伟达盘前涨超3%", "2026-12-01T07:00:00+00:00"),
        _row("英伟达美股盘前涨3.2%", "2026-12-01T07:10:00+00:00", "jin10_flash"),
        _row("英伟达发布新一代GPU", "2026-12-01T07:15:00+00:00"),  # 不同类：不合并
        _row(
            "英伟达盘前涨幅扩大至5%", "2026-12-01T08:20:00+00:00"
        ),  # 超 30 分钟：不合并
        _row("【美联储12月加息25个基点的概率为94.1%】", "2026-12-01T06:00:00+00:00"),
        _row(
            "美联储12月加息25个基点的概率为94.1%",
            "2026-12-01T06:01:00+00:00",
            "jin10_flash",
        ),
    ]
    report = umn.build_us_market_report(DAY, "1700", rows=rows)
    assert report["candidate_count"] == 4
    merged = next(x for x in report["items"] if x["title"] == "英伟达盘前涨超3%")
    assert merged["source_ids"] == ["cls_telegraphs", "jin10_flash"]
    assert merged["source_count"] == 2
    fed = next(x for x in report["items"] if x["category"] == "美联储")
    assert fed["source_count"] == 2


def test_window_unknown_is_unavailable(monkeypatch):
    """日历取不到上一交易日：窗口待确认，不写成「无新增」。"""
    monkeypatch.setattr(umn, "previous_confirmed_trading_day", lambda d: None)
    report = umn.build_us_market_report(
        DAY, "0905", rows=[_row("英伟达涨超3%", "2026-11-30T21:00:00+00:00")]
    )
    assert report["status"] == "unavailable" and report["reason"] == "window_unknown"
    lines: list[str] = []
    umn.render_us_market_news(lines, DAY, session="0905", report=report)
    text = "\n".join(lines)
    assert "窗口待确认" in text and "无符合条件" not in text


def test_empty_unavailable_and_degraded_differ(tmp_path, monkeypatch):
    lines: list[str] = []
    umn.render_us_market_news(
        lines,
        DAY,
        session="1700",
        report=umn.build_us_market_report(DAY, "1700", rows=[]),
    )
    assert any("无符合条件的 AI 相关美股动态" in x for x in lines)

    missing = umn.build_us_market_report(
        DAY, "1700", news_path=tmp_path / "missing.json"
    )
    assert missing["status"] == "unavailable"
    lines = []
    umn.render_us_market_news(lines, DAY, session="1700", report=missing)
    assert any("消息源不可用" in x for x in lines)

    issue = "财联社电报采集失败：code=26 限流，当前窗口栏目不完整"
    monkeypatch.setattr(umn, "cls_collection_issue", lambda d: issue)
    degraded = umn.build_us_market_report(DAY, "1700", rows=[])
    assert degraded["status"] == "degraded"
    lines = []
    umn.render_us_market_news(lines, DAY, session="1700", report=degraded)
    text = "\n".join(lines)
    assert issue not in text, "采集异常全文已在上方消息节，本节只留指引"
    assert "采集不完整" in text and "不能据此判断无新增" in text


def test_renderer_caps_readable_window_and_links():
    rows = [
        _row(f"{name}盘前涨超{i + 2}%", f"2026-12-01T0{i + 1}:00:00+00:00")
        for i, name in enumerate(["英伟达", "AMD", "博通", "美光", "迈威尔", "高通"])
    ]
    report = umn.build_us_market_report(DAY, "1700", rows=rows)
    assert len(report["items"]) == 5
    lines: list[str] = []
    umn.render_us_market_news(lines, DAY, session="1700", report=report)
    text = "\n".join(lines)
    assert "窗口：12-01 08:50～12-01 17:00（北京时间）" in text
    assert "| 时间 | 类别 | 动态 | 行业影响 |" in text
    assert text.count("https://www.cls.cn/detail/1") == 5
    assert "财联社" in text


def test_render_isolates_exceptions(monkeypatch, capsys):
    def boom(*_a, **_k):
        raise RuntimeError("坏数据")

    monkeypatch.setattr(umn, "build_us_market_report", boom)
    lines: list[str] = []
    umn.render_us_market_news(lines, DAY, session="1700")
    assert any("本节生成失败（RuntimeError）" in x for x in lines)
    assert "美股重要动态生成失败" in capsys.readouterr().err


def test_0905_passes_calendar_date():
    """休市日 0905 的 day 是上一交易日；美股节必须按日历日读新闻、算窗口（否则周六漏掉周五夜盘的美股收盘）。"""
    from custos.pipeline import daily_report

    src = inspect.getsource(daily_report.main)
    assert 'render_us_market_news(lines, a.date, session="0905")' in src


@pytest.mark.parametrize(
    "title,domain",
    [
        (
            "礼来与英伟达合作建设AI超算加速新药研发",
            "医疗医药",
        ),  # 赋能领域优先于 AI 产业
        ("FDA批准首款AI病理诊断系统", "医疗医药"),
        ("美国药企加速引入AI做临床试验", "医疗医药"),
        ("Recursion公布AI发现药物临床数据", "医疗医药"),
        ("微软发布AI医疗助手Dragon Copilot", "医疗医药"),
        ("谷歌DeepMind用AI预测蛋白质相互作用取得突破", "生物"),
        ("美国能源部启动AI加速核聚变研究计划", "科学研究"),
        ("通用电气用AI优化燃气轮机运维", "能源与制造"),
        ("摩根大通推出生成式AI投顾工具", "金融"),
        ("迪士尼与OpenAI合作生成式AI视频", "消费与传媒"),
        ("英伟达发布物理AI平台Cosmos", "机器人与自动驾驶"),
        ("Salesforce财报超预期", "AI 软件"),
    ],
)
def test_ai_plus_empowered_industries_v0642(title, domain):
    """owner 2026-12-02：AI+ 包含 AI 赋能的传统行业（医疗 / 医药 / 物理 / 生物等）。"""
    hit = umn.classify(title)
    assert hit is not None and hit["category"] == "AI+" and hit["domain"] == domain, (
        title,
        hit,
    )


@pytest.mark.parametrize(
    "title",
    [
        "礼来减肥药临床三期结果积极",  # 传统企业的非 AI 消息
        "沃尔玛三季度营收超预期",
        "恒瑞医药发布AI新药研发平台",  # 无美国语境
        "高盛：AI投资热潮将持续",  # 机构观点、无美国语境
    ],
)
def test_ai_plus_needs_ai_and_us_context(title):
    assert umn.classify(title) is None, title


def test_ai_infra_power_stays_ai_industry():
    hit = umn.classify("美国AI数据中心电力需求激增，电网承压")
    assert hit is not None and hit["category"] == "AI 产业"


def test_each_ai_category_keeps_one_slot():
    """AI 产业分数普遍高：有 AI+ 候选时至少留 1 条（反之亦然）。"""
    rows = [
        _row(f"{name}盘前涨超{i + 2}%", f"2026-12-01T0{i + 1}:00:00+00:00")
        for i, name in enumerate(["英伟达", "AMD", "博通", "美光", "迈威尔"])
    ]
    rows.append(_row("FDA批准首款AI病理诊断系统", "2026-12-01T07:00:00+00:00"))
    report = umn.build_us_market_report(DAY, "1700", rows=rows)
    cats = [x["category"] for x in report["items"]]
    assert len(cats) == 5 and cats.count("AI+") == 1
    lines: list[str] = []
    umn.render_us_market_news(lines, DAY, session="1700", report=report)
    assert any("| AI+·医疗医药 |" in x for x in lines)
