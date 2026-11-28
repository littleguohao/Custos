# -*- coding: utf-8 -*-
"""`daily_report` —— 盘前日报（09:05 链，`daily_pipeline` 硬失败 stage）。

⚠️ 这是 owner **每天看的那份东西**，几行文案直接影响动作，所以测的是文案的
**层级关系**而不只是字符串存在：

    结构风控（N 型前低）  >  BBI 提醒  >  基础计划
    任何 BBI 派生建议都必须写「最终动作服从总控」—— `chief_decision` 是唯一输出层

BBI 在 B1 规则里是**预警而非权威**（`01_swing_rules.md` 原话），文案丢掉这层
限定，读者就会把它当买卖依据。
"""

from __future__ import annotations

import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]

from custos.pipeline import daily_report as dr  # noqa: E402


class TestBbiHoldingReminder:
    def test_missing_bbi_says_unconfirmed_not_a_decision(self):
        """⚠️ 缺 BBI 数据时必须说「不据此调整持仓」——
        不能给出任何方向性建议，否则「算不出」变成了「可以拿住」。"""
        state, rem = dr.bbi_holding_reminder({})
        assert state == "BBI待确认"
        assert "不据此调整持仓" in rem

    def test_above_bbi_keeps_holding_but_defers_to_risk(self):
        state, rem = dr.bbi_holding_reminder(
            {"bbi": 10.0, "above_bbi": True, "bbi_distance_pct": 3.2}
        )
        assert "上方" in state
        assert "继续拿住" in rem
        assert "更高优先级风控仍有效" in rem, (
            "⚠️ BBI 是预警不是权威 —— 必须写明风控优先，否则读者会把它当买卖依据"
        )

    def test_two_days_below_escalates_to_liquidation_review(self):
        _, rem = dr.bbi_holding_reminder(
            {"bbi": 10.0, "above_bbi": False, "consecutive_closes_below_bbi": 2}
        )
        assert "清仓评估" in rem and "硬风险优先" in rem

    def test_first_day_below_waits_for_recovery(self):
        """⚠️ **首日跌破先看次日能否收回**，不直接清仓 ——
        持仓手册：忽略普通盘中冲高回落、检查尾盘/次日修复。"""
        _, rem = dr.bbi_holding_reminder(
            {"bbi": 10.0, "above_bbi": False, "consecutive_closes_below_bbi": 1}
        )
        assert "首日" in rem and "次日" in rem

    def test_garbage_below_days_is_treated_as_zero_not_crash(self):
        """`consecutive_closes_below_bbi` 来自上游 JSON，可能是 'N/A' 之类。"""
        _, rem = dr.bbi_holding_reminder(
            {"bbi": 10.0, "above_bbi": False, "consecutive_closes_below_bbi": "N/A"}
        )
        assert "首日" in rem

    def test_above_none_is_unconfirmed_not_below(self):
        """⚠️ `above_bbi=None` 走「待确认」而不是「下方」——
        把「算不出」显示成「跌破」方向偏空，读者会据此减仓。"""
        state, _ = dr.bbi_holding_reminder({"bbi": 10.0, "above_bbi": None})
        assert state == "BBI待确认"


class TestTechnicalRelation:
    def test_lists_above_and_below_separately(self):
        out = dr.technical_relation(
            {
                "above_ma25": True,
                "above_ma60": True,
                "above_ma144": False,
                "above_ma240": False,
            }
        )
        assert "站上MA25/60" in out and "低于MA144/240" in out

    def test_all_none_says_unconfirmed_not_all_below(self):
        """⚠️⚠️ 四均线全 None 时必须说「待确认」而**不是**「低于MA25/60/144/240」。

        这正是 `ma_flag(None)` 曾把「算不出」显示成「在均线下方」的那类失真 ——
        方向偏空而读者会据此减仓。判据必须是 `is True` / `is False`，不是真值判断。
        """
        assert dr.technical_relation({}) == "四均线待确认"
        assert (
            dr.technical_relation({f"above_ma{n}": None for n in (25, 60, 144, 240)})
            == "四均线待确认"
        )

    def test_partial_data_only_reports_what_is_known(self):
        out = dr.technical_relation({"above_ma25": True, "above_ma240": None})
        assert "站上MA25" in out and "240" not in out


# ---------------------------------------------------------------------------
# v0.57：三份报告角色对齐（盘前=信息处理+预案确认，盘后=复盘纠错+预案主产地）
# ---------------------------------------------------------------------------


class TestHoldingsPlanSection:
    """v0.100（owner）：盘前 §4 合并节「持仓与预案确认」——原 §4 持仓状态与
    §6 预案确认本是同一份「盘后计划 vs 盘前动作」对照，拆开必重复。"""

    _PRIOR = {
        "date": "2026-08-12",
        "next_day_plan": {
            "total_position_range": "40%-60%",
            "new_position_permission": "允许",
            "holding_plans": [
                {
                    "code": "600000.SH",
                    "name": "浦发银行",
                    "priority": "P1",
                    "direction": "减仓",
                    "trigger": "跌破BBI",
                    "invalidation": "收复",
                }
            ],
        },
    }

    _CHIEF = {
        "market_state": "防守",
        "risk_level": "普通",
        "total_position_range": "40%-60%",
        "new_position_permission": "允许",
        "allowed_actions": ["仅观察"],
        "tomorrow_validation": ["量能确认"],
        "holding_actions": [{"code": "600000.SH", "priority": "P1", "action": "减仓"}],
    }

    def _render(self, chief=None, prior=None):
        return "\n".join(
            dr.holdings_plan_section(
                chief if chief is not None else self._CHIEF,
                {},
                {},
                {},
                prior if prior is not None else self._PRIOR,
                "2026-08-12",
            )
        )

    def test_reads_prior_plan_and_confirms(self):
        text = self._render()
        assert "持仓与预案确认" in text
        assert "预案来源：**2026-08-12** 盘后复盘" in text
        assert "✅ 确认（一致）" in text  # 总仓位/新开仓与盘前值一致
        assert "600000 浦发银行" in text and "跌破BBI" in text
        assert "✅ 确认（盘前动作在列）" in text

    def test_divergence_marked(self):
        chief = {**self._CHIEF, "new_position_permission": "禁止"}
        text = self._render(chief=chief)
        assert "⚠️ 变化：盘前为 禁止" in text, "盘后计划与盘前刷新值不一致必须标出来"

    def test_missing_plan_says_so_not_fabricated(self):
        """盘后预案缺失 ⇒ 如实报「无预案可确认」（fail-closed：不编一份）。"""
        text = self._render(prior={})
        assert "预案**缺失**" in text and "无预案可确认" in text
        assert "盘前信息刷新" in text, "缺失时仍给刷新值"

    def test_holding_plan_without_today_action_flagged(self):
        chief = {**self._CHIEF, "holding_actions": []}
        text = self._render(chief=chief)
        assert "盘前无该票动作条目" in text

    def test_role_line_distinguishes_active_reports(self):
        """盘前与盘后角色清晰；停用的 14:45 不再出现在现行报告角色行。"""
        import inspect

        daily_src = inspect.getsource(dr.main)
        assert "盘前=信息处理 + 核心结论" in daily_src
        assert "盘中14:45" not in daily_src
        from custos.pipeline.close_review import final_close_review as fcr

        final_src = inspect.getsource(fcr.main)
        assert "盘后=复盘纠错 + 条件化预案主产地" in final_src
        assert "盘中14:45" not in final_src

    def test_mainline_section_removed(self):
        """v0.100：§5「主线、机会与风险」整节下线（口径 TODO #26 待重设计，
        挂着「仅观察参考」不下决策的节是噪声）——main 里不得再渲染。"""
        import inspect

        src = inspect.getsource(dr.main)
        assert "主线、机会与风险" not in src
        assert "stock_pool_section" not in src, "公式选股备选池随 §5 一并下线"


class TestCoreConclusion:
    def test_only_direction_target_and_current_position(self):
        chief = {
            "market_state": "进攻",
            "total_position_range": "0%-80%",
            "new_position_permission": "禁止",
            "market_score": "75.47/93",
            "risk_level": "强风控",
        }
        text = "\n".join(
            dr._section_core_conclusion(
                chief,
                [{"仓位占比": 0.25}, {"仓位占比": 0.15}],
                {},
                True,
            )
        )
        assert "攻防方向：**进攻**" in text
        assert "总仓位建议：**0%-80%**" in text
        assert "现有仓位：**40.0%（当前持仓快照）**" in text
        assert "新开仓权限" not in text
        assert "择时评分" not in text and "风控等级" not in text

    def test_missing_equity_never_turns_null_positions_into_zero(self):
        text = dr.current_position_text(
            [{"代码": "600000"}],
            {
                "date": "2026-11-27",
                "reference_position_pct": 0,
                "revalued_positions": [{"code": "600000", "position_pct": None}],
            },
            True,
        )
        assert text.startswith("待确认")
        assert "1 只持仓" in text and "0.0%" not in text

    def test_available_empty_snapshot_means_zero_position(self):
        assert dr.current_position_text([], {}, True) == "0.0%（空仓）"


class TestMarketNewsOrdering:
    def test_positive_neutral_negative_and_holdings_stay_separate(self):
        events = [
            {"title": "中性一", "direction": "neutral"},
            {"title": "利空一", "direction": "negative"},
            {"title": "利好一", "direction": "positive"},
            {"title": "分化一", "direction": "mixed"},
            {"title": "利好二", "direction": "利好"},
            {"title": "利空二", "direction": "bearish"},
        ]
        holding = {"code": "600000.SH", "title": "仅持仓公告", "direction": "neutral"}
        lines = dr._section_overnight_news(events, [holding], {"valid": True})
        titles = [
            events_title
            for events_title in (
                "利好一",
                "利好二",
                "中性一",
                "分化一",
                "利空一",
                "利空二",
            )
        ]
        rows = [
            line for line in lines if any(f"| {title} |" in line for title in titles)
        ]
        assert [row.split("|")[2].strip() for row in rows] == titles
        text = "\n".join(lines)
        market_part, holding_part = text.split("### 2.2 持仓相关消息与公告", 1)
        assert "仅持仓公告" not in market_part
        assert "600000" in holding_part and "仅持仓公告" in holding_part


class TestClsPrioritySection:
    def test_priority_articles_render_in_0905_formal_section(self):
        lines = dr._section_overnight_news(
            [],
            [],
            {"valid": True, "errors": [], "warnings": []},
            cls_priority_articles=[
                {
                    "published_at": "2026-11-25T08:48:35+08:00",
                    "title": "11月25日股市避雷针",
                    "summary": "减持、解禁与 ST 风险原文",
                    "cls_priority": "盘前避雷针",
                    "analysis_focus": "逐项映射持仓和候选风险",
                    "source_url": "https://www.cls.cn/detail/2543561",
                }
            ],
            cls_priority_available=True,
        )
        text = "\n".join(lines)
        assert "### 2.4 财联社重点栏目（文章链接）" in text
        assert "| 栏目 | 时间 | 文章链接 |" in text
        assert "[11月25日股市避雷针](https://www.cls.cn/detail/2543561)" in text
        assert "减持、解禁与 ST 风险原文" not in text
        assert "内容总结" not in text and "**解读**" not in text

    def test_missing_priority_material_is_explicit(self):
        lines = dr._section_cls_priority([], available=False)
        assert any("重点栏目材料缺失" in line for line in lines)


class TestNonTradingDayReport:
    """--non-trading-day：数据口径回退最近已确认交易日；隔夜情报/海外行情仍按
    **日历日**取。v0.611 起交易日与休市日均不渲染持仓预案节。"""

    _CHIEF_0918 = {
        "market_state": "防守",
        "risk_level": "普通",
        "total_position_range": "40%-60%",
        "new_position_permission": "禁止",
        "market_score": 55,
        "market_quality": {"status": "pass", "quality_score": 0.9},
        "position_freshness": {"status": "confirmed", "reason": "x"},
        "position_gate": {"allow_precise_quantity": False},
        "holding_actions": [],
    }

    def _setup(self, tmp_path, monkeypatch):
        import json

        data = tmp_path / "data"
        for sub in ("decisions", "market", "holdings", "trades"):
            (data / sub).mkdir(parents=True)
        (data / "decisions" / "2026-09-18_chief_decision.json").write_text(
            json.dumps(self._CHIEF_0918, ensure_ascii=False), encoding="utf-8"
        )
        # 海外行情落在**日历日**（0919 周六）文件里——休市口径必须按日历日取它
        (data / "market" / "2026-09-19_market_timing_input.json").write_text(
            json.dumps(
                {"overseas_market": {"overall_signal": "偏多", "details": {}}},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        plans = tmp_path / "plans"
        monkeypatch.setattr(dr, "DATA", data)
        monkeypatch.setattr(dr, "PLAN", plans)
        monkeypatch.setattr(dr, "REVIEW_JSON_DIR", tmp_path / "review_json")
        monkeypatch.setattr(dr, "REVIEWS", tmp_path / "reviews")
        monkeypatch.setattr(
            dr, "previous_confirmed_trading_day", lambda d: "2026-09-18"
        )
        monkeypatch.setattr(dr, "load_premarket_intelligence", lambda day: {})
        monkeypatch.setattr(dr, "premarket_intelligence_path", lambda day: None)
        return plans / "2026-09-19" / "2026-09-19_0905_daily_report.md"

    def _render(self, monkeypatch, argv):
        import sys

        monkeypatch.setattr(sys, "argv", argv)
        dr.main()

    def test_closed_report_uses_prior_trading_day(self, tmp_path, monkeypatch):
        out = self._setup(tmp_path, monkeypatch)
        self._render(monkeypatch, ["x", "--date", "2026-09-19", "--non-trading-day"])
        text = out.read_text(encoding="utf-8")
        assert "非交易日（休市）" in text
        assert "持仓与预案确认" not in text
        assert "2026-09-18" in text, "数据时效区必须标明数据口径日"
        assert "防守" in text, "§1 结论应来自最近交易日 0918 的 ChiefDecision"
        assert "偏多" in text, "§3 海外行情必须按日历日 0919 取"
        assert "2026-09-18T17:00:00+08:00 至 2026-09-19T08:50:00+08:00" in text
        assert "## 4. 数据时效与声明" in text

    def test_trading_day_also_omits_holdings_plan(self, tmp_path, monkeypatch):
        out = self._setup(tmp_path, monkeypatch)
        self._render(
            monkeypatch,
            ["x", "--date", "2026-09-19", "--data-date", "2026-09-18"],
        )
        text = out.read_text(encoding="utf-8")
        assert "持仓与预案确认" not in text
        assert "## 4. 数据时效与声明" in text
        assert "非交易日（休市）" not in text

    def test_data_date_overrides_auto_fallback(self, tmp_path, monkeypatch):
        import json

        out = self._setup(tmp_path, monkeypatch)
        (tmp_path / "data" / "decisions" / "2026-09-17_chief_decision.json").write_text(
            json.dumps(
                {**self._CHIEF_0918, "market_state": "进攻"}, ensure_ascii=False
            ),
            encoding="utf-8",
        )
        self._render(
            monkeypatch,
            [
                "x",
                "--date",
                "2026-09-19",
                "--non-trading-day",
                "--data-date",
                "2026-09-17",
            ],
        )
        text = out.read_text(encoding="utf-8")
        assert "进攻" in text and "防守" not in text
        assert "## 4. 持仓与预案确认" not in text

    def test_unknown_calendar_fails_closed(self, tmp_path, monkeypatch):
        self._setup(tmp_path, monkeypatch)
        monkeypatch.setattr(dr, "previous_confirmed_trading_day", lambda d: None)
        with pytest.raises(SystemExit):
            self._render(
                monkeypatch, ["x", "--date", "2026-09-19", "--non-trading-day"]
            )


class TestAmvGuardAlert:
    """v0.378（TODO #96）：0AMV 手工录入状态的盘前报告顶部提示——**不阻断**：
    漏录（门控 0AMV=stale/missing）⇒ 告警行；manual candidate ⇒ 可用性提示行；
    confirmed ⇒ 无提示。判据读 chief.market_quality.checks（与门控单源）。"""

    DAY = "2026-10-15"

    def _chief(self, amv_quality):
        return {
            "market_state": "防守",
            "risk_level": "普通",
            "total_position_range": "40%-60%",
            "new_position_permission": "禁止",
            "market_score": 55,
            "market_quality": {
                "status": "degraded" if amv_quality != "confirmed" else "pass",
                "quality_score": 0.7,
                "checks": [
                    {"field": "0AMV", "quality": amv_quality, "as_of": "2026-10-14"}
                ],
            },
            "position_freshness": {"status": "confirmed", "reason": "x"},
            "position_gate": {"allow_precise_quantity": False},
            "holding_actions": [],
        }

    def _setup(self, tmp_path, monkeypatch, amv_quality):
        import json

        data = tmp_path / "data"
        for sub in ("decisions", "market", "holdings", "trades"):
            (data / sub).mkdir(parents=True)
        (data / "decisions" / f"{self.DAY}_chief_decision.json").write_text(
            json.dumps(self._chief(amv_quality), ensure_ascii=False), encoding="utf-8"
        )
        (data / "market" / f"{self.DAY}_market_timing_input.json").write_text(
            json.dumps({"overseas_market": {"details": {}}}, ensure_ascii=False),
            encoding="utf-8",
        )
        monkeypatch.setattr(dr, "DATA", data)
        monkeypatch.setattr(dr, "PLAN", tmp_path / "plans")
        monkeypatch.setattr(dr, "REVIEW_JSON_DIR", tmp_path / "review_json")
        monkeypatch.setattr(dr, "REVIEWS", tmp_path / "reviews")
        monkeypatch.setattr(dr, "load_premarket_intelligence", lambda day: {})
        monkeypatch.setattr(dr, "premarket_intelligence_path", lambda day: None)
        return tmp_path / "plans" / self.DAY / f"{self.DAY}_0905_daily_report.md"

    def _render(self, monkeypatch):
        import sys

        monkeypatch.setattr(sys, "argv", ["x", "--date", self.DAY])
        dr.main()  # 不抛异常 = 返回码不变（报告照常产出）

    def test_missing_entry_alert_at_top_not_blocking(self, tmp_path, monkeypatch):
        out = self._setup(tmp_path, monkeypatch, "stale")
        self._render(monkeypatch)
        text = out.read_text(encoding="utf-8")
        assert "0AMV 漏录告警" in text and "2026-10-14" in text
        assert "## 1. 今日核心结论" in text, "告警不得阻断报告主体"
        assert text.index("0AMV 漏录告警") < text.index("## 1."), "告警须在报告顶部"

    def test_manual_candidate_note(self, tmp_path, monkeypatch):
        out = self._setup(tmp_path, monkeypatch, "candidate")
        self._render(monkeypatch)
        text = out.read_text(encoding="utf-8")
        assert "manual 手工读数" in text and "漏录告警" not in text

    def test_confirmed_amv_no_alert(self, tmp_path, monkeypatch):
        out = self._setup(tmp_path, monkeypatch, "confirmed")
        self._render(monkeypatch)
        text = out.read_text(encoding="utf-8")
        assert "漏录告警" not in text and "manual 手工读数" not in text


class TestMarketOutlookSection:
    """§2.3 跨平台热点与A股刺激方向研判（v0.256）：market_outlook 在场才渲染；
    必须明文「仅供参考不进权限」——LLM 研判不是交易依据。"""

    _OUTLOOK = {
        "summary": "政策与产业共振偏多",
        "stimulus": [
            {
                "theme": "半导体",
                "sources": ["jin10_flash", "wscn_lives"],
                "direction": "利好",
                "beneficiaries": "芯片/设备",
                "strength": "中",
                "rationale": "两平台同日报道产能扩张",
            },
            {
                "theme": "宏观政策",
                "sources": ["gov_cn"],
                "direction": "分化",
                "beneficiaries": "基建",
                "strength": "弱",
                "rationale": "单源",
            },
        ],
        "risks": "情绪过热回落",
    }

    def test_renders_when_present(self):
        text = "\n".join(
            dr._section_overnight_news([], [], {"valid": True}, self._OUTLOOK)
        )
        assert "### 2.3 跨平台热点与A股刺激方向研判" in text
        assert "仅供参考" in text
        assert "总体研判：政策与产业共振偏多" in text
        assert "jin10_flash、wscn_lives" in text
        assert "分化" in text, "direction_label 须认「分化」"
        assert "风险提示：情绪过热回落" in text

    def test_omitted_when_absent(self):
        text = "\n".join(dr._section_overnight_news([], [], {"valid": True}))
        assert "2.3" not in text

    def test_empty_stimulus_says_none_found(self):
        text = "\n".join(
            dr._section_overnight_news([], [], {"valid": True}, {"stimulus": []})
        )
        assert "未发现值得标注的跨平台重叠热点" in text

    def test_malformed_items_skipped(self):
        text = "\n".join(
            dr._section_overnight_news(
                [], [], {"valid": True}, {"stimulus": ["junk", None, 42]}
            )
        )
        assert "未发现值得标注的跨平台重叠热点" in text
