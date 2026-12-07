"""`final_close_review.main` 编排层契约测试。

盘后终审是 17:00 硬失败 stage：强制输入缺失不得产出貌似完整的报告。

编排层最该测的不是文案，而是**契约**：
① 强制输入缺失必须硬失败（而不是产出一份缺内容的报告）
② 可选输入缺失必须降级并留痕
③ 产物落到约定路径
"""

from __future__ import annotations

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]

from custos.pipeline.close_review import final_close_review as fcr  # noqa: E402

DAY = "2026-08-07"

# ── final_close_review 的 8 个强制输入（缺任一即 SystemExit）
MANDATORY = {
    "decisions/2026-08-07_chief_decision.json": {
        "date": DAY,
        "total_position_range": "20%-40%",
        "new_position_permission": "禁止",
        "risk_level": "普通",
        "holding_actions": [],
        "forbidden_actions": [],
        "market_quality": {"status": "pass", "checks": []},
    },
    "market/2026-08-07_market_timing_input.json": {
        # ⚠️ 0AMV 必须 confirmed + 有 regime + 有数值 —— 见 TestZeroAmvGate
        "date": DAY,
        "amv_0": {
            "effective_state": "中性",
            "quality": "confirmed",
            "amv_change_pct": 0.5,
        },
        "a_share_indices": {},
        "breadth": {},
        "sentiment": {},
    },
    "quality/2026-08-07_runtime_gate.json": {
        "date": DAY,
        "market_quality": {"status": "pass"},
        "position_gate": {"allow_position_increase": True},
    },
    "holdings/2026-08-07_holding_technical_summary.json": [],
    "sectors/2026-08-07_sector_technical_summary.json": [],
    "market/2026-08-07_holding_quotes.json": {"date": DAY, "quotes": []},
    "review_steps/2026-08-07_execution_review.json": {
        "date": DAY,
        "status": "complete",
        "recorded_trade_count": 0,
        "no_trades_confirmed": True,
        "rows": [],
    },
    "review_steps/2026-08-07_review_enrichment.json": {
        "date": DAY,
        "theme_lifecycles": [],
        "holding_diagnoses": [],
        "next_day_plan": {"holding_plans": []},
        "rule_review": {},
    },
}


def _write(root, rel, obj):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


@pytest.fixture()
def fcr_env(tmp_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setattr(fcr, "DATA", data)
    monkeypatch.setattr(fcr, "REV", tmp_path / "artifacts/reports" / "daily")
    # .json 自 v0.179 落 data/review/（模块常量 REVIEW_JSON_DIR）——一并改道 tmp，
    # 漏 patch 会写进真实 data/，被 test_repo_hygiene「测试不得写仓库」抓到
    monkeypatch.setattr(fcr, "REVIEW_JSON_DIR", data / "review")
    for rel, obj in MANDATORY.items():
        _write(data, rel, obj)
    _write(data, "trades/current_positions.json", [])
    _write(data, "trades/trades_stock.json", [])
    return tmp_path


def _run_fcr(monkeypatch, extra=()):
    monkeypatch.setattr(sys, "argv", ["x", "--date", DAY, *extra])
    fcr.main()


class TestFinalCloseReviewInputContract:
    @pytest.mark.parametrize("rel", list(MANDATORY))
    def test_each_mandatory_input_is_enforced(self, fcr_env, monkeypatch, rel):
        """⚠️ 8 个强制输入**逐个**验证 —— 缺任一必须硬失败。

        为什么不能降级：这份报告是当日交易的最终留痕。缺 `chief_decision` 就没有
        当日权限、缺 `execution_review` 就不知道计划执行了没有 ——
        产出一份「看起来完整但少了一节」的报告，比明确失败更危险。
        """
        (fcr_env / "data" / rel).unlink()
        with pytest.raises(SystemExit) as e:
            _run_fcr(monkeypatch)
        assert "mandatory close-review input missing" in str(e.value)

    def test_news_is_optional_and_degrades(self, fcr_env, monkeypatch):
        """⚠️ 新闻**不在**强制清单里 —— 缺它降级并在报告里写「新闻数据缺失」。

        理由：新闻是证据层补充，缺它不影响「今天做了什么、权限是什么」这个核心。
        """
        _run_fcr(monkeypatch)
        body = (
            fcr_env
            / "artifacts/reports"
            / "daily"
            / DAY
            / f"{DAY}_1700_final_review.md"
        ).read_text(encoding="utf-8")
        assert "新闻数据缺失" in body and "postclose_news_digest" in body

    def test_writes_md_and_json(self, fcr_env, monkeypatch):
        _run_fcr(monkeypatch)
        rev = fcr_env / "artifacts/reports" / "daily" / DAY
        assert (rev / f"{DAY}_1700_final_review.md").exists()
        # v0.179 起 .json 改道 data/review/（机器接口与报告分层，名不带时点标记）；
        # 报告目录只留 .md，不再落 .json
        assert (fcr_env / "data" / "review" / f"{DAY}_final_review.json").exists()
        assert not (rev / f"{DAY}_1700_final_review.json").exists()

    def test_sections_7_to_9_removed_and_section_4_replaced(self, fcr_env, monkeypatch):
        """v0.136：§7 纪律偏差 / §8 数据时效 / §9 数据来源三节整删（审计块在报告头部）；
        §4 整节替换为「板块题材涨跌幅榜」（客观事实，非主线判定）。"""
        _run_fcr(monkeypatch)
        body = (
            fcr_env
            / "artifacts/reports"
            / "daily"
            / DAY
            / f"{DAY}_1700_final_review.md"
        ).read_text(encoding="utf-8")
        assert "## 4. 板块题材涨跌幅榜" in body
        for gone in (
            "## 7.",
            "## 8.",
            "## 9.",
            "纪律偏差、规则有效性",
            "数据时效、缺失项与风险提示",
            "主线、题材生命周期与持续性",
            "判定口径待重设计",
        ):
            assert gone not in body, gone

    def test_v0613_trade_review_replaces_plan_and_next_day_sections(
        self, fcr_env, monkeypatch
    ):
        _run_fcr(monkeypatch)
        body = (
            fcr_env
            / "artifacts/reports"
            / "daily"
            / DAY
            / f"{DAY}_1700_final_review.md"
        ).read_text(encoding="utf-8")
        assert "## 1. 当日交易记录 review" in body
        assert "今日计划与实际执行" not in body
        assert "今日计划、14:45建议与实际执行" not in body
        assert "### 今日纪律检查" not in body
        assert "## 6. 下一交易日条件化交易计划" not in body
        payload = json.loads(
            (fcr_env / "data" / "review" / f"{DAY}_final_review.json").read_text(
                encoding="utf-8"
            )
        )
        assert "next_day_plan" in payload, "正文删除不得删掉机器接口预案"

    def test_json_artifact_is_valid_json(self, fcr_env, monkeypatch):
        """产物必须是合法 JSON（NaN/Infinity 都不是）—— 下游要能解析。"""
        _run_fcr(monkeypatch)
        raw = (fcr_env / "data" / "review" / f"{DAY}_final_review.json").read_text(
            encoding="utf-8"
        )
        assert "NaN" not in raw and "Infinity" not in raw
        json.loads(raw)

    def test_no_trades_confirmed_flag_recorded(self, fcr_env, monkeypatch):
        """`--no-trades-confirmed` 是「当日确认无交易」，必须在报告里可辨识 ——
        否则「没有成交记录」与「没导入成交」分不开。"""
        _run_fcr(monkeypatch, extra=["--no-trades-confirmed"])
        body = (
            fcr_env
            / "artifacts/reports"
            / "daily"
            / DAY
            / f"{DAY}_1700_final_review.md"
        ).read_text(encoding="utf-8")
        plain = (fcr_env / "data" / "review" / f"{DAY}_final_review.json").read_text(
            encoding="utf-8"
        )
        assert "无交易" in body or "no_trades" in plain


class TestReportAuditBlock:
    """可审计块（原待办 #29，已实现）：`report_id` / 策略版本 / 数据截止 / 输入清单。

    原 MASTER_WORKFLOW §十二 第 8 条全仓零实现；出问题时无法定位
    「当时用的哪版规则、哪天的数据」（研究侧 R13 同类问题）。
    """

    def test_strategy_version_reads_latest_from_log(self):
        import re
        from custos.core import report_audit

        version = report_audit.strategy_version()
        assert re.fullmatch(r"v\d+\.\d+", version), (
            f"应取到版本日志最新版本号，得到 {version!r}"
        )

    def test_build_fields_and_missing_input_marker(self, tmp_path):
        from custos.core import report_audit

        present = tmp_path / "a.json"
        present.write_text("{}", encoding="utf-8")
        audit = report_audit.build(
            "2026-08-07", "1445", [present, tmp_path / "gone.json"]
        )
        assert audit["report_id"].startswith("2026-08-07_1445_")
        assert audit["strategy_version"] and audit["data_as_of"]
        assert audit["inputs"][0]["sha1"] and audit["inputs"][1]["sha1"] is None

    def test_render_md_include_inputs_flag(self, tmp_path):
        """输入清单默认不进 MD（v0.181 全部报告）；include_inputs=True 可排障要回。"""
        from custos.core import report_audit

        present = tmp_path / "a.json"
        present.write_text("{}", encoding="utf-8")
        audit = report_audit.build("2026-09-05", "close_review", [present])
        hidden = "\n".join(report_audit.render_md(audit))
        shown = "\n".join(report_audit.render_md(audit, include_inputs=True))
        assert "输入清单" not in hidden and "a.json" not in hidden
        assert "report_id" in hidden and "策略版本" in hidden
        assert "输入清单" in shown and "a.json" in shown

    def test_same_inputs_same_report_id(self, tmp_path):
        """同一天同一份输入重跑 → 同一个 report_id（简单确定，不掺随机/时钟）。"""
        from custos.core import report_audit

        present = tmp_path / "a.json"
        present.write_text("{}", encoding="utf-8")
        a1 = report_audit.build("2026-08-07", "1445", [present])
        a2 = report_audit.build("2026-08-07", "1445", [present])
        assert a1["report_id"] == a2["report_id"]
        present.write_text('{"x": 1}', encoding="utf-8")
        assert (
            report_audit.build("2026-08-07", "1445", [present])["report_id"]
            != a1["report_id"]
        )

    def test_final_review_md_and_json_carry_audit(self, fcr_env, monkeypatch):
        _run_fcr(monkeypatch)
        rev = fcr_env / "artifacts/reports" / "daily" / DAY
        body = (rev / f"{DAY}_1700_final_review.md").read_text(encoding="utf-8")
        # v0.181：md 隐去输入清单行（噪声），report_id/版本/数据截止保留
        assert "report_id" in body and "策略版本" in body and "输入清单" not in body
        payload = json.loads(
            (fcr_env / "data" / "review" / f"{DAY}_final_review.json").read_text(
                encoding="utf-8"
            )
        )
        audit = payload["audit"]
        assert audit["report_id"].startswith(f"{DAY}_close_review_")
        assert audit["strategy_version"] and audit["data_as_of"] and audit["inputs"]
        # 契约把 audit 钉住：四件齐全且 data_as_of 可 null 但存在
        from custos.core.contracts import check

        result = check("final_review", payload)
        assert result["valid"], result["errors"]


class TestAmvCrossingHint:
    """v0.378（TODO #96）：confirmed 0AMV 跨过状态机阈值 ⇒ 报告头部醒目提示核对
    （**不阻断**——报告照常产出）；manual 手工录入在 0AMV 行带来源标签。"""

    def _write_amv(self, fcr_env, amv):
        _write(
            fcr_env / "data",
            "market/2026-08-07_market_timing_input.json",
            {
                "date": DAY,
                "amv_0": amv,
                "a_share_indices": {},
                "breadth": {},
                "sentiment": {},
            },
        )

    def _body(self, fcr_env):
        return (
            fcr_env
            / "artifacts"
            / "reports"
            / "daily"
            / DAY
            / f"{DAY}_1700_final_review.md"
        ).read_text(encoding="utf-8")

    def test_crossing_value_gets_prominent_hint_and_manual_label(
        self, fcr_env, monkeypatch
    ):
        self._write_amv(
            fcr_env,
            {
                "effective_state": "做多",
                "quality": "confirmed",
                "amv_change_pct": 4.5,
                "source": "manual",
            },
        )
        _run_fcr(monkeypatch)  # 不阻断：报告照常产出
        body = self._body(fcr_env)
        assert "0AMV 越线提示" in body and "+4.50%" in body
        assert "不阻断" in body
        assert "manual 手工录入" in body, "manual 来源必须在 0AMV 行可辨"
        assert "有效状态：**做多**" in body

    def test_within_threshold_no_hint_no_label(self, fcr_env, monkeypatch):
        self._write_amv(
            fcr_env,
            {"effective_state": "中性", "quality": "confirmed", "amv_change_pct": 1.0},
        )
        _run_fcr(monkeypatch)
        body = self._body(fcr_env)
        assert "越线提示" not in body
        assert "manual 手工录入" not in body, "非 manual 来源不加标签"


class TestZeroAmvGate:
    """⚠️ 盘后复盘要求 **0AMV 必须是 confirmed 观测**，否则硬失败。

    这是文件存在性检查之外的**第 9 条强制要求**，且是语义级的 ——
    `market_timing_input.json` 存在但 0AMV 未确认，一样不放行。

    口径来自 v0.22：「0AMV regime 状态转移**显式 gate 在 `quality=='confirmed'`**
    —— 未确认的 0AMV 数值切换 regime 会让全链方向判断建立在猜测上」。
    盘后是当日 regime 的定稿时点，所以这里是硬闸而不是降级。
    """

    @pytest.mark.parametrize(
        "amv,why",
        [
            ({"effective_state": "中性", "quality": "confirmed"}, "缺数值"),
            (
                {
                    "effective_state": "中性",
                    "quality": "candidate",
                    "amv_change_pct": 0.5,
                },
                "非 confirmed",
            ),
            ({"effective_state": "中性", "amv_change_pct": 0.5}, "无 quality 字段"),
            (
                {"effective_state": "", "quality": "confirmed", "amv_change_pct": 0.5},
                "regime 为空串",
            ),
            ({"quality": "confirmed", "amv_change_pct": 0.5}, "无 regime"),
            ({}, "整块缺失"),
        ],
    )
    def test_unconfirmed_amv_is_refused(self, fcr_env, monkeypatch, amv, why):
        _write(
            fcr_env / "data",
            "market/2026-08-07_market_timing_input.json",
            {
                "date": DAY,
                "amv_0": amv,
                "a_share_indices": {},
                "breadth": {},
                "sentiment": {},
            },
        )
        with pytest.raises(SystemExit) as e:
            _run_fcr(monkeypatch)
        assert "0AMV" in str(e.value), f"{why} 应被拒"

    def test_confirmed_amv_passes(self, fcr_env, monkeypatch):
        _run_fcr(monkeypatch)
        assert (
            fcr_env
            / "artifacts/reports"
            / "daily"
            / DAY
            / f"{DAY}_1700_final_review.md"
        ).exists()


def test_account_snapshot_drives_main_position(fcr_env, monkeypatch):
    root = fcr_env / "account_root"
    snapshot_path = root / "account_snapshots" / f"{DAY}.json"
    monkeypatch.setattr(fcr, "TRADES_DIR", root)
    _write(
        fcr_env,
        f"account_root/account_snapshots/{DAY}.json",
        {
            "schema": "account_equity_snapshot/v1",
            "date": DAY,
            "source": "tzzb_queryStockPosition",
            "captured_at": "2026-08-08T12:00:00+08:00",
            "last_sync": "2026-08-08 11:41:49",
            "total_asset": 1000.0,
            "total_market_value": 0.0,
            "holdings": [],
            "output": str(snapshot_path),
        },
    )
    _run_fcr(monkeypatch)
    payload = json.loads(
        (fcr_env / "data" / "review" / f"{DAY}_final_review.json").read_text(
            encoding="utf-8"
        )
    )
    assert payload["reference_position_pct"] == 0.0
    assert payload["account_equity"]["status"] == "confirmed"
    assert payload["account_equity"]["total_asset"] == 1000.0
    body = (
        fcr_env / "artifacts/reports/daily" / DAY / f"{DAY}_1700_final_review.md"
    ).read_text(encoding="utf-8")
    assert "0.0%（投资账本权益）" in body
