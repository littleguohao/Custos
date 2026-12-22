"""`final_close_review` 的渲染层 —— 17:00 盘后复盘报告的构件。

覆盖率清点（2026-08-07）：17%、157 语句未覆盖（`main` 占 124）。
它是 `run_1700` 的硬失败 stage：一挂，整份盘后复盘出不来。

这里补的是可独立测的渲染函数（`index_name` / `sector_for` / `render_news`）；
`main` 是 210 行的报告编排，测它需要铺十来份上游产物，
既有 `test_audit_p3_review.py` 已从事故回归的角度覆盖了它的关键分支。
"""

from __future__ import annotations

import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]

from custos.pipeline.close_review import final_close_review as fcr  # noqa: E402


class TestIndexName:
    """个股 → **市场风格代理指数**。用于「个股服从板块、板块服从大盘」的对照。"""

    @pytest.mark.parametrize(
        "code,want",
        [
            ("688111", "科创50"),
            ("300750", "创业板指"),
            ("301001", "创业板指"),
            ("920808", "北证50"),
            ("600000", "上证指数"),
            ("601398", "上证指数"),
            ("000001", "深证成指"),
            ("002415", "深证成指"),
        ],
    )
    def test_mapping(self, code, want):
        assert want in fcr.index_name(code)

    def test_all_labeled_as_proxy(self):
        """每个都标「市场风格代理」—— 提示读者这是**风格参照**而非该股所属指数。"""
        for code in ("688111", "300750", "920808", "600000", "000001"):
            assert "市场风格代理" in fcr.index_name(code)

    def test_689_falls_to_shanghai_not_star50(self):
        """⚠️ 如实记录**已知边界**：`689`（科创板 CDR）会落到「上证指数」而非科创50。

        `index_name` 只判 `688` 前缀，689 走 `market_of` → SH → 上证指数。
        风格代理选错会让「个股服从大盘」的对照参照错的指数。
        涨跌幅那条链已在 `code_utils.price_limit_pct` 修正 689，
        这里没改是因为它只影响报告里的一行参照文本、且 689 实际只有个别票；
        若将来 689 变多，改动点就在这里。
        """
        assert "上证指数" in fcr.index_name("689009")


class TestSectorFor:
    SECTORS = [
        {
            "sector": "半导体",
            "holding_related": ["600000.SH"],
            "representative_stocks": ["688111"],
        },
        {"sector": "银行", "representative_stocks": ["601398.SH"]},
    ]

    def test_matches_via_holding_related(self):
        assert fcr.sector_for("600000", self.SECTORS)["sector"] == "半导体"

    def test_matches_via_representative_stocks(self):
        assert fcr.sector_for("688111", self.SECTORS)["sector"] == "半导体"
        assert fcr.sector_for("601398", self.SECTORS)["sector"] == "银行"

    def test_suffix_normalized_on_both_sides(self):
        """两侧都过 `bare_code` —— 上游给带后缀码、持仓给裸码时仍能对上。"""
        assert fcr.sector_for("601398", self.SECTORS)["sector"] == "银行"

    def test_no_match_returns_empty_dict(self):
        """查不到返回 `{}` 而非 None —— 调用方直接 `.get()` 不必判空。"""
        assert fcr.sector_for("999999", self.SECTORS) == {}

    def test_tolerates_missing_keys(self):
        assert fcr.sector_for("600000", [{"sector": "x"}]) == {}

    def test_first_match_wins(self):
        dup = [
            {"sector": "A", "representative_stocks": ["600000"]},
            {"sector": "B", "representative_stocks": ["600000"]},
        ]
        assert fcr.sector_for("600000", dup)["sector"] == "A"


class TestRenderNews:
    """owner 2026-11-27：盘后 §2 改为新闻热度与重点行业影响。"""

    @staticmethod
    def _industry_row(title, **kw):
        row = {
            "title": title,
            "published_at": "2026-11-27T08:00:00+00:00",
            "source_name": "财联社-电报快讯",
            "source_url": "https://www.cls.cn/detail/2545404",
            "matched_industries": ["科技", "AI"],
            "heat_level": "高",
            "heat_score": 35,
            "industry_impact_level": "高",
            "industry_impact_score": 70,
            "impact_drivers": ["政策规划"],
            "relevance_score": 105,
        }
        row.update(kw)
        return row

    def test_section_title_is_industry_heat(self):
        lines = []
        fcr.render_news(lines, {})
        assert "## 2. 新闻热度与行业影响" in "\n".join(lines)

    def test_cls_priority_rendered_without_holding_intersection(self):
        lines = []
        fcr.render_news(
            lines,
            {
                "priority_events": [
                    {
                        "published_at": "2026-11-25T15:20",
                        "title": "11月25日涨停分析",
                        "summary": "涨停与连板结构原文",
                        "cls_priority": "涨停与舆情分析",
                        "source_url": "https://www.cls.cn/detail/1",
                    }
                ],
                "sections": {},
            },
            evidence=[],
        )
        text = "\n".join(lines)
        assert "财联社重点栏目（文章链接）" in text
        assert "| 栏目 | 时间 | 文章链接 |" in text
        assert "[11月25日涨停分析](https://www.cls.cn/detail/1)" in text
        assert "涨停与连板结构原文" not in text
        assert "内容总结" not in text and "**解读**" not in text

    def test_empty_section_says_unavailable_not_blank(self):
        lines = []
        fcr.render_news(lines, {"sections": {}})
        assert any("`unavailable`" in x and "时效和来源质量门" in x for x in lines)

    def test_cls_collection_failure_is_explicit(self, monkeypatch):
        monkeypatch.setattr(
            fcr,
            "cls_collection_issue",
            lambda _day: "财联社访问频率限制，当前窗口栏目不完整",
        )
        lines = []
        fcr.render_news(lines, {"date": "2026-11-30", "sections": {}})
        assert any("财联社访问频率限制" in line for line in lines)

    def test_cls_collection_issue_uses_report_day_when_digest_missing_v0634(
        self, monkeypatch
    ):
        """新闻摘要缺失时兜底 news 没有 date：提示必须按报告日取，不得因此漏掉。"""
        seen = []
        monkeypatch.setattr(
            fcr,
            "cls_collection_issue",
            lambda day: seen.append(day) or "财联社采集失败，当前窗口栏目不完整",
        )
        lines = []
        fcr.render_news(lines, {"status": "degraded", "sections": {}}, day="2026-11-30")
        assert seen == ["2026-11-30"]
        assert any("财联社采集失败" in line for line in lines)

    def test_industry_news_shown_without_holding_match(self):
        """广东算力规划没有持仓命中，也必须按行业影响进入正文。"""
        lines = []
        fcr.render_news(
            lines,
            {
                "sections": {
                    "信息": [
                        self._industry_row("广东算力发展十五五规划"),
                        self._industry_row(
                            "无关国际新闻", matched_industries=[], relevance_score=999
                        ),
                    ]
                }
            },
            evidence=[],
        )
        text = "\n".join(lines)
        assert "重点行业热度与影响" in text
        assert "[广东算力发展十五五规划](https://www.cls.cn/detail/2545404)" in text
        assert "政策驱动" in text and "高/35" in text and "高/70" in text
        assert "无关国际新闻" not in text
        assert "关联持仓" not in text and "与今日操作的交集" not in text

    def test_holding_code_alone_does_not_show_news(self):
        lines = []
        fcr.render_news(
            lines,
            {
                "sections": {
                    "信息": [
                        {
                            "title": "浦发银行公告",
                            "matched_holdings": ["浦发银行"],
                            "matched_codes": ["600000"],
                            "matched_industries": [],
                        }
                    ]
                }
            },
            evidence=[],
        )
        text = "\n".join(lines)
        assert "浦发银行公告" not in text
        assert "当前窗口无科技、AI、医疗医药、电力、电网" in text

    def test_caps_at_eight_rows(self):
        lines = []
        fcr.render_news(
            lines,
            {"sections": {"信息": [self._industry_row(f"第{i}条") for i in range(12)]}},
        )
        assert sum(1 for x in lines if "第" in x and "条" in x) == 8

    def test_missing_sources_listed(self):
        lines = []
        fcr.render_news(lines, {"missing": ["rss_filter", "postclose_digest"]})
        assert any("新闻数据缺失" in x and "rss_filter" in x for x in lines)

    def test_legacy_holding_filters_removed_from_render_interface(self):
        import inspect

        params = inspect.signature(fcr.render_news).parameters
        assert not {"hold_codes", "hold_sectors", "hold_keywords"} & params.keys()


class TestExtractedUnits:
    """2026-08-07 `main`（210 行）按报告小节拆开后，这些单元**可以单测** ——
    此前要验证持仓重估或指数行，得先铺齐 8 份上游产物再读整份报告。

    重构用 AST 自由变量分析算出每个函数的签名（手写参数列表漏了 `sectors`，
    第一版直接 NameError），并以**归一化后逐字节比对** md+json 验证行为等价。
    """

    def test_index_rows_shape(self):
        rows = fcr.index_rows(
            {
                "a_share_indices": {
                    "上证指数": {
                        "latest_close": 3400.5,
                        "daily_change_pct": -1.2,
                        "above_ma25": True,
                        "above_ma60": False,
                        "above_ma144": None,
                        "above_ma240": None,
                    }
                }
            }
        )
        assert len(rows) == 1
        r = rows[0]
        assert r["name"] == "上证指数" and r["close"] == 3400.5
        assert r["change_pct"] == -1.2
        assert r["above_ma144"] is None, "缺 MA 必须保持 None，交给 ma_flag 渲染 ?"

    def test_index_rows_tolerates_non_dict(self):
        """上游给了非字典（例如只写了一个数）时**跳过该指数**而不是崩 ——
        指数块是可选证据层。"""
        assert fcr.index_rows({"a_share_indices": {"x": 3400}}) == []

    def test_daily_close_and_change_used(self):
        """v0.633：盘中快照整链删除，指数表只用日线收盘与涨跌幅（旧 intraday 字段不再读）。"""
        rows = fcr.index_rows(
            {
                "a_share_indices": {
                    "上证指数": {
                        "latest_close": 3400.0,
                        "daily_change_pct": -1.0,
                        "intraday": {"now": 3410.0, "intraday_change_pct": -0.7},
                    }
                }
            }
        )
        assert rows[0]["close"] == 3400.0 and rows[0]["change_pct"] == -1.0

    def test_unavailable_index_skipped(self):
        assert (
            fcr.index_rows(
                {"a_share_indices": {"x": {"available": False, "latest_close": 1.0}}}
            )
            == []
        )

    def test_index_rows_empty(self):
        assert fcr.index_rows({}) == []

    def test_revalue_positions_uses_live_quote_not_cost(self):
        """重估必须用**当日行情**，不是持仓快照里的价格。"""
        pmap = {
            "600000": {
                "代码": "600000",
                "名称": "浦发",
                "持有数量": 1000,
                "单位成本": 10.0,
                "持有金额": 8500,
                "仓位占比": 0.25,
            }
        }
        out = fcr.revalue_positions(
            day="2026-08-07",
            ff_map={},
            mfe_map={},
            pmap=pmap,
            qmap={
                "600000": {
                    "code": "600000",
                    "price": 8.5,
                    "change_pct": -3.2,
                    "date": "2026-08-07",
                }
            },
            regime="空头",
            sectors=[],
            tmap={
                "600000": {
                    "code": "600000",
                    "latest_date": "2026-08-07",
                    "trend_state": "下跌",
                }
            },
            total_assets=34000.0,
        )
        assert len(out) == 1
        r = out[0]
        assert r["close"] == 8.5
        assert r["pnl_pct"] == pytest.approx(-0.15), "(8.5/10 - 1) = -15%"

    def test_revalue_positions_without_quote_keeps_none(self):
        """⚠️ 没有当日行情时 `close` 必须留 None —— 不得回落到成本价，
        那会让一只没行情的票在报告里显示成「盈亏 0%」。"""
        pmap = {
            "600000": {
                "代码": "600000",
                "名称": "浦发",
                "持有数量": 1000,
                "单位成本": 10.0,
            }
        }
        out = fcr.revalue_positions(
            day="2026-08-07",
            ff_map={},
            mfe_map={},
            pmap=pmap,
            qmap={},
            regime="中性",
            sectors=[],
            tmap={},
            total_assets=None,
        )
        assert out[0]["close"] is None

    def test_render_helpers_append_to_lines(self):
        """render_* 沿用本文件既有约定 `render_news(lines, ...)`：**就地追加**。"""
        lines = []
        fcr.render_sector_board(
            lines,
            {
                "market_breadth": {
                    "up_count": 3000,
                    "down_count": 2000,
                    "as_of": "2026-08-28",
                }
            },
            {
                "gainers_top": [
                    {"rank": 1, "code": "880465", "name": "半导体", "pct": 2.5}
                ],
                "losers_top": [
                    {"rank": 1, "code": "880301", "name": "电力", "pct": -1.5}
                ],
            },
            "sector_daily_rank 采集器产物",
        )
        text = "\n".join(lines)
        assert "## 4. 板块题材涨跌幅榜" in text
        assert (
            "半导体" in text
            and "+2.50%" in text
            and "电力" in text
            and "-1.50%" in text
        )


def _revalued_row(code, b1=None, close=9.0, cost=10.0, pnl_pct=-0.01, quantity=100.0):
    """「当日交易记录 review」钉测用的最小 revalued 行（只带本节读取的字段）。

    默认 pnl_pct=-0.01（未越 −7% 线）且仍持有 100 股；清仓完成须显式传 quantity=0。"""
    return {
        "code": code,
        "name": f"测试{code}",
        "close": close,
        "cost": cost,
        "pnl_pct": pnl_pct,
        "quantity": quantity,
        "b1_holding_state": b1 or _b1(),
    }


def _b1(priority="P3", action="条件持有", signals=None, shadow_signals=None):
    return {
        "final_priority": priority,
        "final_action": action,
        "final_reason": "x",
        "signals": signals or [],
        "shadow": {"signals": shadow_signals or []},
    }


_PREV_DAY = "2026-12-17"


def _prev(*rows, sold=()):
    """前一交易日复盘（只带本节读取的键）：持仓状态 + 当日卖出。"""
    return (
        {
            "revalued_positions": list(rows),
            "execution_review": {
                "rows": [
                    {
                        "code": c,
                        "actual_trades": [{"交易类别": "卖出", "成交数量": 100}],
                    }
                    for c in sold
                ]
            },
        },
        _PREV_DAY,
    )


_EMPTY_PREV = _prev()


def _sig(*names):
    return _b1("P1", "评估", [{"signal": n} for n in names])


class TestHabitCheck:
    """§1「当日交易记录 review」（v0.703 修正执行判定；v0.701 改口径）：

    - 出场规则（−10% 止损、连续 2 日跌破 BBI 清仓、−7% 减仓、补仓后跌破首次止损价）按收盘触发、下一交易日执行——
      前一交易日已触发、今日仍未执行才点名；清仓看剩余持仓，今日新触发只作明日提醒；
    - 减仓 / 止盈类只在首次触发的下一交易日判，有一次卖出即算执行（之后状态持续不重复点名）；
    - 买入不符合策略买点 = 空头期买入 / 买入日 J≥13 / 向下补仓；
    - 数据缺失 fail-closed 降级（「没查」≠「查了没有」≠「无复发」）。
    """

    def _render(
        self, revalued, execution=None, prev=_EMPTY_PREV, prev2=_EMPTY_PREV, **kw
    ):
        lines = []
        fcr.render_habit_check(
            lines,
            revalued,
            execution if execution is not None else {"rows": []},
            plans={},
            regime=kw.pop("regime", "中性"),
            tmap=kw.pop("tmap", {}),
            prev=prev,
            prev2=prev2,
            **kw,
        )
        return "\n".join(lines)

    # ── 出场规则已触发未执行 ──

    def test_full_exit_triggered_yesterday_not_sold_is_called_out(self):
        text = self._render(
            [_revalued_row("600000")],
            prev=_prev(_revalued_row("600000", _sig("hard_loss"))),
        )
        assert "出场规则已触发未执行" in text and "−10% 止损" in text
        assert _PREV_DAY in text and "今日无复发" not in text

    def test_bbi_two_close_breach_overdue(self):
        text = self._render(
            [_revalued_row("600000")],
            prev=_prev(_revalued_row("600000", _sig("bbi_two_close_breach"))),
        )
        assert "出场规则已触发未执行" in text and "连续 2 日收盘跌破 BBI 清仓" in text

    def test_today_new_trigger_is_reminder_not_violation(self):
        """今日收盘才越线 ⇒ 明日执行提醒，不算扛单（🔄 v0.136 口径当天就点名）。"""
        text = self._render([_revalued_row("600000", _sig("hard_loss"), pnl_pct=-0.11)])
        assert "出场规则已触发未执行" not in text
        assert "📌 明日执行" in text and "今日无复发" in text

    def test_fully_sold_today_is_not_called_out(self):
        text = self._render(
            [_revalued_row("600000", quantity=0.0)],
            {
                "rows": [
                    {
                        "code": "600000",
                        "actual_trades": [{"交易类别": "卖出", "成交数量": 100}],
                    }
                ]
            },
            prev=_prev(_revalued_row("600000", _sig("hard_loss"))),
        )
        assert "出场规则已触发未执行" not in text and "今日无复发" in text

    def test_partial_sale_with_remaining_quantity_is_still_overdue(self):
        """v0.703：清仓规则不能因任意一笔卖出就消失；仍有持仓即未执行。"""
        text = self._render(
            [_revalued_row("600000", quantity=50.0)],
            {
                "rows": [
                    {
                        "code": "600000",
                        "actual_trades": [{"交易类别": "卖出", "成交数量": 50}],
                    }
                ]
            },
            prev=_prev(_revalued_row("600000", _sig("hard_loss"))),
        )
        assert "出场规则已触发未执行" in text and "仍未清完" in text
        assert "今日无复发" not in text

    def test_today_new_full_exit_after_partial_sale_remains_reminder(self):
        """今日新触发全清且只卖了一部分：不算昨日违规，但仍须保留明日执行提醒。"""
        text = self._render(
            [_revalued_row("600000", _sig("hard_loss"), quantity=50.0)],
            {
                "rows": [
                    {
                        "code": "600000",
                        "actual_trades": [{"交易类别": "卖出", "成交数量": 50}],
                    }
                ]
            },
        )
        assert "出场规则已触发未执行" not in text
        assert "📌 明日执行" in text and "−10% 止损" in text

    def test_partial_first_trigger_overdue(self):
        text = self._render(
            [_revalued_row("600000")],
            prev=_prev(_revalued_row("600000", _sig("loss_reduction"))),
            prev2=_EMPTY_PREV,
        )
        assert "出场规则已触发未执行" in text and "−7% 减仓" in text

    def test_partial_exit_sold_today_is_executed(self):
        """减仓类与全清不同：今日有一次卖出即算执行，不要求数量归零。"""
        text = self._render(
            [_revalued_row("600000", quantity=50.0)],
            {
                "rows": [
                    {
                        "code": "600000",
                        "actual_trades": [{"交易类别": "卖出", "成交数量": 50}],
                    }
                ]
            },
            prev=_prev(_revalued_row("600000", _sig("loss_reduction"))),
            prev2=_EMPTY_PREV,
        )
        assert "出场规则已触发未执行" not in text and "今日无复发" in text

    def test_partial_ongoing_not_repeated(self):
        """−7% 减仓已触发多日（再前一份复盘也有）⇒ 不重复点名。"""
        row = _revalued_row("600000", _sig("loss_reduction"))
        text = self._render(
            [_revalued_row("600000")], prev=_prev(row), prev2=_prev(row)
        )
        assert "出场规则已触发未执行" not in text and "今日无复发" in text

    def test_partial_reduced_on_prev_day_not_overdue(self):
        text = self._render(
            [_revalued_row("600000")],
            prev=_prev(
                _revalued_row("600000", _sig("loss_reduction")), sold=("600000",)
            ),
        )
        assert "出场规则已触发未执行" not in text

    def test_partial_without_prev2_is_unjudged(self):
        text = self._render(
            [_revalued_row("600000")],
            prev=_prev(_revalued_row("600000", _sig("loss_reduction"))),
            prev2=(None, None),
        )
        assert "无法判读" in text and "今日无复发" not in text

    def test_partial_with_prev_sold_rows_missing_is_unjudged(self):
        """v0.703：前一日卖出明细缺失 ≠ 无卖出，不得误报首次减仓未执行。"""
        prev = _prev(_revalued_row("600000", _sig("loss_reduction")))
        prev[0]["execution_review"] = {}
        text = self._render([_revalued_row("600000")], prev=prev, prev2=_EMPTY_PREV)
        assert "unavailable" in text and "前一日卖出明细缺失" in text
        assert "出场规则已触发未执行" not in text and "今日无复发" not in text

    def test_missing_prev_review_degrades(self):
        text = self._render(
            [_revalued_row("600000", _sig("hard_loss"))],
            prev=(None, None),
            prev2=(None, None),
        )
        assert "找不到前一交易日复盘" in text and "今日无复发" not in text
        assert "📌 明日执行" in text

    def test_prev_review_lookup(self, tmp_path, monkeypatch):
        monkeypatch.setattr(fcr, "REVIEW_JSON_DIR", tmp_path)
        (tmp_path / "2026-12-15_final_review.json").write_text(
            '{"date": "2026-12-15"}', encoding="utf-8"
        )
        review, day = fcr._prev_review("2026-12-18")
        assert day == "2026-12-15" and review["date"] == "2026-12-15"
        assert fcr._prev_review("2026-12-15") == (None, None)

    # ── 买入不符合策略买点 ──

    def test_buy_in_bear_regime_is_called_out(self):
        """0AMV 空头期买入 ⇒「空头期买入，违反纪律（空头不买）」。"""
        lines = []
        fcr.render_habit_check(
            lines,
            [],
            {
                "rows": [
                    {
                        "code": "600000",
                        "name": "测试买入",
                        "actual_trades": [{"交易类别": "买入", "成交数量": 100}],
                    }
                ]
            },
            plans={},
            regime="空头",
            tmap={"600000": {"daily_j": 5.0}},
        )
        text = "\n".join(lines)
        assert (
            "买入不符合策略买点" in text and "空头期买入，违反纪律（空头不买）" in text
        )

    def test_buy_with_j_above_13_is_called_out(self):
        """买入日 J≥13 ⇒「非 B1 买点买入」（J<13 是硬门槛）。"""
        lines = []
        fcr.render_habit_check(
            lines,
            [],
            {
                "rows": [
                    {
                        "code": "600000",
                        "actual_trades": [{"交易类别": "买入", "成交数量": 100}],
                    }
                ]
            },
            plans={},
            regime="中性",
            tmap={"600000": {"daily_j": 27.1}},
        )
        text = "\n".join(lines)
        assert "买入不符合策略买点" in text and "非 B1 买点买入" in text
        assert "J=27.1" in text

    def test_buy_with_j_below_13_in_neutral_is_clean(self):
        """J<13 且非空头期 ⇒ 买点合规，不报。"""
        lines = []
        fcr.render_habit_check(
            lines,
            [],
            {
                "rows": [
                    {
                        "code": "600000",
                        "actual_trades": [{"交易类别": "买入", "成交数量": 100}],
                    }
                ]
            },
            plans={},
            regime="中性",
            tmap={"600000": {"daily_j": 4.4}},
            prev=_EMPTY_PREV,
            prev2=_EMPTY_PREV,
        )
        text = "\n".join(lines)
        assert "买入不符合策略买点" not in text and "今日无复发" in text

    def test_buy_with_missing_j_degrades(self):
        """买入票缺 daily_j ⇒ 买点判读未执行，如实降级（不冒充无复发）。"""
        lines = []
        fcr.render_habit_check(
            lines,
            [],
            {
                "rows": [
                    {
                        "code": "600000",
                        "actual_trades": [{"交易类别": "买入", "成交数量": 100}],
                    }
                ]
            },
            plans={},
            regime="中性",
            tmap={},
        )
        text = "\n".join(lines)
        assert "买入不符合策略买点" not in text
        assert "unavailable" in text and "今日无复发" not in text

    # ── 应止盈未止盈 ──

    def test_profit_take_signal_overdue_is_called_out(self):
        """前一交易日首次出现双中大阳 / 影子计划止盈、今日未卖 ⇒ 点名。"""
        text = self._render(
            [_revalued_row("600000"), _revalued_row("688111")],
            prev=_prev(
                _revalued_row(
                    "600000",
                    _b1("P2", "分批止盈", [{"signal": "two_bull_profit_take"}]),
                ),
                _revalued_row(
                    "688111", _b1(shadow_signals=[{"signal": "plan_tp_scale_out"}])
                ),
            ),
        )
        assert text.count("应止盈未止盈") >= 2 and "600000" in text and "688111" in text

    def test_profit_take_today_is_reminder(self):
        text = self._render(
            [
                _revalued_row(
                    "600000",
                    _b1("P2", "分批止盈", [{"signal": "two_bull_profit_take"}]),
                )
            ]
        )
        assert "应止盈未止盈" not in text and "📌 明日执行" in text

    # ── 通用 ──

    def test_no_signal_says_no_relapse(self):
        """都无命中 ⇒ 如实写「今日无复发」（查了没有，不是没查）。"""
        assert "今日无复发" in self._render([_revalued_row("600000")])

    def test_missing_rows_degrades_fail_closed(self):
        """⚠️ execution_review 缺 `rows` ⇒ 降级如实报「未执行检查」，
        **不得**写成「今日无复发」—— 那会把「没查」显示成「查了没有」。"""
        lines = []
        fcr.render_habit_check(lines, [_revalued_row("600000")], {})
        text = "\n".join(lines)
        assert "unavailable" in text and "未执行检查" in text
        assert "今日无复发" not in text

    def test_trade_unknown_skips_deterministic_discipline_checks(self):
        """空台账但未确认无交易：不得报扛单、买入违规或无复发。"""
        lines = []
        fcr.render_habit_check(
            lines,
            [_revalued_row("600000", close=9.0, pnl_pct=-0.10)],
            {
                "status": "degraded",
                "recorded_trade_count": 0,
                "no_trades_confirmed": False,
                "rows": [{"code": "600000", "actual_trades": []}],
            },
            plans={"600000": {"stop": {"price": 9.5}}},
            trade_data_unknown=True,
        )
        text = "\n".join(lines)
        assert "unavailable" in text and "当日成交待确认" in text
        assert "出场规则已触发未执行" not in text and "今日无复发" not in text

    def test_trade_status_text_distinguishes_unknown_from_confirmed_no_trade(self):
        assert fcr._trade_status_text([], {"no_trades_confirmed": False}).startswith(
            "待确认"
        )
        assert (
            fcr._trade_status_text([], {"no_trades_confirmed": True})
            == "无交易动作（已确认）"
        )
        assert fcr._trade_status_text([{}, {}], {}) == "2笔"

    def test_trade_ledger_gate_rejects_unknown_and_allows_known_states(self):
        with pytest.raises(SystemExit, match="refusing to generate 1700 report"):
            fcr._check_trade_ledger_gate([], {"no_trades_confirmed": False})
        fcr._check_trade_ledger_gate([{}], {})
        fcr._check_trade_ledger_gate([], {"no_trades_confirmed": True})
        fcr._check_trade_ledger_gate([], {}, no_trades_confirmed=True)

    def test_main_refuses_before_report_generation_when_ledger_unknown(
        self, monkeypatch
    ):
        """主入口硬失败：不得落到后面的 Markdown / JSON 写盘。"""
        execution = {"status": "degraded", "no_trades_confirmed": False}
        monkeypatch.setattr(fcr, "_input_paths", lambda day: {})
        monkeypatch.setattr(fcr, "_check_mandatory", lambda paths: None)
        monkeypatch.setattr(
            fcr,
            "_load_inputs",
            lambda paths: ({}, {}, {}, [], [], {}, {}, execution, {}),
        )
        monkeypatch.setattr(fcr, "load", lambda path, default: [])
        monkeypatch.setattr(
            "sys.argv", ["final_close_review.py", "--date", "2026-12-07"]
        )
        with pytest.raises(SystemExit, match="refusing to generate 1700 report"):
            fcr.main()


class TestSectorBoard:
    """§4 v0.136：板块题材涨跌幅榜（客观事实展示，非主线判定）。"""

    def test_collector_product_rendered(self):
        """采集器当日榜在 ⇒ 直接用其 TOP10 涨/跌幅（#26 口径复用；v0.166 起 TOP5→TOP10）。"""
        rank = {
            "gainers_top": [
                {
                    "rank": i + 1,
                    "code": f"8804{i:02d}",
                    "name": f"涨板块{i}",
                    "pct": 3.0 - i * 0.1,
                }
                for i in range(12)
            ],
            "losers_top": [{"rank": 1, "code": "880301", "name": "电力", "pct": -2.0}],
        }
        lines = []
        fcr.render_sector_board(lines, {}, rank, "sector_daily_rank 采集器产物")
        text = "\n".join(lines)
        assert "板块题材涨跌幅榜" in text
        assert "客观事实展示，非主线判定" in text
        assert "涨幅 TOP10" in text and "跌幅 TOP10" in text
        assert "涨板块0" in text and "电力" in text and "-2.00%" in text
        assert "涨板块9" in text, "第 10 名应显示"
        assert "涨板块10" not in text, "第 11 名起应截断"
        assert "待重设计" not in text, "#26 待重设计标注必须随旧节删掉"

    def test_both_missing_is_unavailable_with_chain_note(self):
        """榜不可得 ⇒ unavailable 并注明链路现状：sector_daily_rank 已接入
        17:00 链（两个 best-effort stage，v0.158），unavailable = 当日均未产出。"""
        lines = []
        fcr.render_sector_board(lines, {}, None, None)
        text = "\n".join(lines)
        assert "unavailable" in text and "已接入 17:00 链" in text
        assert "未接入日链" not in text, "sector_daily_rank 已接入日链，旧文案不得复活"

    def test_fallback_computes_from_sector_index_cache(self, tmp_path, monkeypatch):
        """采集器榜缺失 ⇒ 用板块指数缓存自算当日涨跌幅（run_1800 每日更新的兜底）。"""
        index_dir = tmp_path / "sector_index"
        index_dir.mkdir()
        (index_dir / "880001.SH.csv").write_text(
            "date,close\n2026-08-27,100\n2026-08-28,103\n", encoding="utf-8"
        )
        (index_dir / "880002.SH.csv").write_text(
            "date,close\n2026-08-27,200\n2026-08-28,196\n", encoding="utf-8"
        )
        (index_dir / "880003.SH.csv").write_text(
            "date,close\n2026-08-27,300\n",
            encoding="utf-8",  # 无当日数据
        )
        monkeypatch.setattr(fcr, "_sector_name_map", lambda: {})
        rank = fcr._sector_rank_fallback("2026-08-28", index_dir)
        assert rank["gainers_top"][0]["code"] == "880001"
        assert rank["gainers_top"][0]["pct"] == pytest.approx(3.0)
        assert rank["losers_top"][0]["code"] == "880002"
        assert rank["losers_top"][0]["pct"] == pytest.approx(-2.0)
        assert all(
            e["code"] != "880003" for e in rank["gainers_top"] + rank["losers_top"]
        )

    def test_fallback_none_when_no_data(self, tmp_path, monkeypatch):
        monkeypatch.setattr(fcr, "_sector_name_map", lambda: {})
        assert fcr._sector_rank_fallback("2026-08-28", tmp_path) is None

    def test_collector_product_preferred_when_present(self, tmp_path, monkeypatch):
        """主路径真命中：采集器当日榜存在 ⇒ 直接用它，**不走**缓存自算兜底。

        此前采集器未接入日链，data/sectors/daily_rank/{day}.json 在生产上永不
        存在，主路径恒走兜底 —— 本测钉住「产物在 ⇒ 主路径生效」（接线钉测见
        test_sector_daily_rank.py::TestWiredIntoDailyChain）。
        """
        rank_dir = tmp_path / "sectors" / "daily_rank"
        rank_dir.mkdir(parents=True)
        payload = {
            "date": "2026-08-28",
            "gainers_top": [
                {"rank": 1, "code": "880465", "name": "半导体", "pct": 2.5}
            ],
            "losers_top": [{"rank": 1, "code": "880301", "name": "电力", "pct": -1.5}],
        }
        (rank_dir / "2026-08-28.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        monkeypatch.setattr(fcr, "DATA", tmp_path)
        monkeypatch.setattr(
            fcr,
            "_sector_rank_fallback",
            lambda *a, **k: pytest.fail("主路径命中时不该走缓存自算兜底"),
        )
        rank, source = fcr._sector_rank("2026-08-28")
        assert source == "sector_daily_rank 采集器产物"
        assert rank["gainers_top"][0]["code"] == "880465"

    @pytest.mark.parametrize(
        "pct,want",
        [
            (-5.0, "冰点"),
            (30.0, "不达标"),
            (64.9, "不达标"),
            (65.0, "及格"),
            (85.0, "强势"),
            (140.0, "较佳"),
            (151.0, "警惕冲顶"),
        ],
    )
    def test_temperature_six_tiers(self, pct, want):
        """市场温度六档判定（CZ 波段战法 §三）：<0 冰点 / 0~65% 不达标 / 65%+ 及格 /
        80%+ 强势 / 130~150% 较佳 / >150% 警惕冲顶。"""
        assert want in fcr._temperature_verdict(pct)

    def test_temperature_formula_and_render(self):
        """温度 = (涨−跌)÷跌×100%：(3000−2000)/2000 = +50% ⇒ 不达标。"""
        lines = []
        fcr.render_market_temperature(
            lines,
            {
                "market_breadth": {
                    "up_count": 3000,
                    "down_count": 2000,
                    "as_of": "2026-08-28",
                }
            },
        )
        text = "\n".join(lines)
        assert "市场温度（CZ 波段战法口径）" in text
        assert (
            "+50.0%" in text and "不达标" in text and "涨 3000 家 / 跌 2000 家" in text
        )

    def test_temperature_missing_down_count_degrades(self):
        """⚠️ 880005 只给涨家数、跌家数无真实来源 ⇒ 温度 unavailable，不编造、不冒充冰点。"""
        lines = []
        fcr.render_market_temperature(
            lines,
            {"market_breadth": {"up_count": 3013, "down_count": None}},
        )
        text = "\n".join(lines)
        assert "unavailable" in text and "不编造" in text
        assert "温度 **" not in text, "缺跌家数不得给出温度读数"


class TestMarketFacts:
    def test_real_values_replace_auto_quality_labels(self):
        lines = []
        fcr.render_market(
            lines,
            {
                field: {"quality": "auto", "as_of": "2026-11-27"}
                for field in ("market_breadth", "turnover", "sentiment")
            },
            {"new_position_permission": "禁止", "total_position_range": "0%-30%"},
            [],
            market={
                "market_breadth": {
                    "up_count": 5382,
                    "down_count": 182,
                    "flat_count": 13,
                    "suspended_count": 11,
                    "up_down_ratio": 29.5714,
                    "as_of": "2026-11-27",
                },
                "turnover": {
                    "total_turnover": 2017282228224.0,
                    "turnover_change_pct": 52.1344,
                    "as_of": "2026-11-27",
                },
                "sentiment": {
                    "limit_up_count": 426,
                    "once_limit_up_count": 436,
                    "limit_down_count": 1,
                    "blowup_rate": 0.0229,
                    "as_of": "2026-11-27",
                },
            },
        )
        text = "\n".join(lines)
        assert "上涨 5382 家 / 下跌 182 家 / 平盘 13 家 / 停牌 11 家" in text
        assert "涨跌比 29.57" in text
        assert "2.0173 万亿元，环比 +52.13%" in text
        assert "涨停 426 家 / 跌停 1 家 / 盘中曾涨停 436 家；炸板率 2.29%" in text
        assert "**auto**" not in text
        assert "### 3.2 宽度、成交与情绪（含市场温度）" in text


class TestPositionSummary:
    def test_null_weights_never_sum_to_zero(self):
        quotes_current, actual, text = fcr._position_summary(
            [{"close": 10.0, "price_date": "2026-11-27", "position_pct": None}],
            "2026-11-27",
        )
        assert quotes_current is True and actual is None
        assert text.startswith("待确认") and "0.0%" not in text

    def test_complete_weights_sum_normally(self):
        _, actual, text = fcr._position_summary(
            [
                {"close": 10.0, "price_date": "2026-11-27", "position_pct": 0.2},
                {"close": 8.0, "price_date": "2026-11-27", "position_pct": 0.3},
            ],
            "2026-11-27",
        )
        assert actual == pytest.approx(0.5) and text == "50.0%"

    def test_pending_snapshot_old_fields_cannot_estimate_equity(self):
        pending = {
            "snapshot_status": "pending_close_revaluation",
            "持有金额": 1000.0,
            "仓位占比": 0.1,
        }
        assert fcr._total_assets([pending]) is None
        assert fcr._total_assets([{"持有金额": 1000.0, "仓位占比": 0.1}]) == 10000.0


class TestAccountEquityInput:
    def test_valid_snapshot_matches_local_quantity(self, tmp_path, monkeypatch):
        monkeypatch.setattr(fcr, "TRADES_DIR", tmp_path)
        path = tmp_path / "account_snapshots" / "2026-11-27.json"
        path.parent.mkdir(parents=True)
        path.write_text(
            __import__("json").dumps(
                {
                    "schema": "account_equity_snapshot/v1",
                    "date": "2026-11-27",
                    "source": "tzzb_queryStockPosition",
                    "captured_at": "2026-11-28T12:00:00+08:00",
                    "last_sync": "2026-11-28 11:41:49",
                    "total_asset": 1250.0,
                    "total_market_value": 1000.0,
                    "holdings": [
                        {"code": "600000", "quantity": 100.0, "market_value": 1000.0}
                    ],
                    "output": str(path),
                }
            ),
            encoding="utf-8",
        )
        total, snapshot, _, error = fcr._account_equity(
            "2026-11-27", [{"代码": "600000.SH", "持有数量": 100.0}]
        )
        assert total == 1250.0 and snapshot is not None and error is None

        total, snapshot, _, error = fcr._account_equity(
            "2026-11-27", [{"代码": "600000.SH", "持有数量": 99.0}]
        )
        assert total is None and snapshot is None and "数量不一致" in error

    def test_duplicate_snapshot_is_unavailable(self, tmp_path, monkeypatch):
        """v0.704：历史非空快照逐字段重复时，即使数量对得上也不得确认权益。"""
        monkeypatch.setattr(fcr, "TRADES_DIR", tmp_path)
        root = tmp_path / "account_snapshots"
        root.mkdir(parents=True)
        snapshot = {
            "schema": "account_equity_snapshot/v1",
            "date": "2026-11-27",
            "source": "tzzb_queryStockPosition",
            "captured_at": "2026-11-28T12:00:00+08:00",
            "last_sync": "2026-11-28 11:41:49",
            "total_asset": 1250.0,
            "total_market_value": 1000.0,
            "holdings": [{"code": "600000", "quantity": 100.0, "market_value": 1000.0}],
            "output": str(root / "2026-11-27.json"),
        }
        (root / "2026-11-27.json").write_text(json.dumps(snapshot), encoding="utf-8")
        earlier = {
            **snapshot,
            "date": "2026-11-26",
            "output": str(root / "2026-11-26.json"),
        }
        (root / "2026-11-26.json").write_text(json.dumps(earlier), encoding="utf-8")
        total, current, _, error = fcr._account_equity(
            "2026-11-27", [{"代码": "600000.SH", "持有数量": 100.0}]
        )
        assert total is None and current is None
        assert "完全重复" in error and "陈旧缓存" in error


def test_empty_confirmed_account_means_zero_position():
    quotes_current, actual, text = fcr._position_summary(
        [],
        "2026-11-27",
        account={"holdings": [], "total_market_value": 0.0},
    )
    assert quotes_current is True and actual == 0.0 and text == "0.0%"


def test_account_market_value_mismatch_blocks_position():
    _, actual, text = fcr._position_summary(
        [
            {
                "close": 10.0,
                "price_date": "2026-11-27",
                "position_pct": 0.2,
                "market_value": 1000.0,
            }
        ],
        "2026-11-27",
        account={"total_market_value": 2000.0, "holdings": [{}]},
    )
    assert actual is None and "市值" in text and "不一致" in text


class TestNextDayPlanSection:
    """§6 明日计划（v0.701）：next_day_plan 摘要回到正文；只列有动作的持仓。"""

    def test_renders_actions_and_counts_rest(self):
        lines: list[str] = []
        fcr.render_next_day_plan(
            lines,
            {
                "total_position_range": "60%-80%",
                "new_position_permission": "允许",
                "forbidden_actions": ["空头期买入"],
                "holding_plans": [
                    {
                        "code": "600000",
                        "name": "甲",
                        "priority": "P0",
                        "direction": "止损/清仓评估",
                        "reduction_pct_of_holding": [100, 100],
                        "trigger": "持有盈亏 -10.5% 达到 -10% 硬风控阈值",
                    },
                    {
                        "code": "600001",
                        "name": "乙",
                        "priority": "P3",
                        "direction": "条件持有",
                    },
                ],
            },
        )
        text = "\n".join(lines)
        assert "## 6. 明日计划" in text and "60%-80%" in text and "允许" in text
        assert "禁止动作：空头期买入" in text
        assert "P0 600000 甲：止损/清仓评估，建议减仓 100%" in text
        assert "其余 1 只持仓" in text and "600001" not in text

    def test_missing_plan_degrades(self):
        lines: list[str] = []
        fcr.render_next_day_plan(lines, {})
        assert any("unavailable" in x for x in lines)
